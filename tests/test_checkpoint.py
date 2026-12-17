"""Возобновление общего сбора без настоящих писем и сети."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mail_lens import agent, checkpoint, mailbox, sealing, unsubscribe
from mail_lens.checkpoint import Checkpoint
from mail_lens.finance.receipts import FiscalQR
from mail_lens.intake import key
from mail_lens.life.schema_org import Purchase, Reservation
from mail_lens.yandex import (YandexMail, YandexError, TemporaryError, RateLimitError,
                              _TextUnavailable, _READ, _LIST, _FOLDERS, _Schema)

DAY = '2026-03-20'


def header(n, **overrides):
    return dict(id=str(n), subject='Аренда завершена', sender='rides@cars.example',
                date=DAY, text='', is_read=True) | overrides


def receipt(mid):
    return f'Каршеринг. Аренда № {mid}. Длительность 41 мин. Пробег 9 км. Итого 540 ₽.'


class Client(YandexMail):
    def __init__(self, *, account='fixtureA', rows=None, failure=None):
        super().__init__(account,transport=object())
        self.rows = rows if rows is not None else [header(i) for i in range(31001,31005)]
        self.failures = failure or {}
        self.read = []

    def _schema(self, name):
        fields = {_LIST:('folder_id','limit','min_received_at','max_received_at'),
                  _FOLDERS:(),_READ:('message_id','mark_as_read','peek')}[name]
        return _Schema({'type':'object','properties':{
            k:{'type':'boolean' if k in ('mark_as_read','peek') else 'integer' if k=='limit' else 'string'}
            for k in fields}})

    def _call(self,name,args):
        if name==_FOLDERS:return {'items':[dict(id=1,name='inbox',messages_count=len(self.rows))]}
        if name==_LIST:return {'items':self.rows}
        assert name==_READ and args['peek'] and not args['mark_as_read']
        mid=args['message_id']
        self.read.append(mid)
        if self.failures.get(mid):
            raise self.failures[mid].pop(0)
        return {'body':receipt(mid)}

    def scan(self, checkpoint=None, pause=lambda _:None):
        return mailbox.scan(self,today=DAY,max_bodies=None,link=True,checkpoint=checkpoint,pause=pause)


class NetworkTests(unittest.TestCase):
    def test_retry_only_the_failed_request_and_never_repeat_quota_or_access_errors(self):
        pauses=[]
        client=Client(failure={'31002':[TemporaryError(),TemporaryError()]})
        data=client.scan(pause=pauses.append)
        self.assertEqual(client.read,['31001','31002','31002','31002','31003','31004'])
        self.assertEqual([v for v in pauses if v>1],[2,5])
        self.assertFalse(data['coverage']['partial'])
        for error in (RateLimitError(),YandexError()):
            client=Client(failure={'31002':[error]})
            data=client.scan()
            self.assertEqual(client.read,['31001','31002'])
            self.assertTrue(data['coverage']['partial'] and data['coverage']['reading_stopped'])
            self.assertEqual(bool(data['coverage'].get('rate_limited')),isinstance(error,RateLimitError))
            self.assertEqual(data['coverage']['body_requests'],2)
            self.assertTrue(data['profile']['complete'])

    def test_unavailable_messages_do_not_hide_later_successes(self):
        client=Client(failure={str(i):[_TextUnavailable()] for i in range(31001,31004)})
        data=client.scan()
        self.assertTrue(data['coverage']['partial'])
        self.assertFalse(data['coverage']['reading_stopped'])
        self.assertEqual(data['coverage']['read_errors'],3)
        self.assertEqual(len(data['cityRides']),1)

    def test_no_page_cutoff_and_no_empty_loop(self):
        def many(*args):
            for i in range(5002):
                yield [header(30000+i,subject='Новости',is_read=False)],{'cursor':str(i)},False
            yield [header(30000,subject='Новости',is_read=False)],{'cursor':'again'},False
            self.fail('Повторяющуюся выдачу надо остановить.')
        with patch.object(mailbox,'pages',many):
            data=Client().scan()
        self.assertEqual(data['coverage']['pages'],5003)
        self.assertEqual(data['profile']['received'],5002)

    def test_no_plaintext_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path,'home',return_value=Path(tmp)), \
                patch.object(sealing,'available',return_value=False):
            c=Client()
            cache=Checkpoint(c)
            self.assertFalse(cache)
            self.assertEqual(len(c.scan(cache)['cityRides']),4)
            self.assertFalse(list(Path(tmp).iterdir()))


@unittest.skipUnless(sealing.available(),'Системное шифрование недоступно')
class RestartTests(unittest.TestCase):
    def setUp(self):
        home=tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home=Path(home.name)
        self.enterContext(patch.object(Path,'home',return_value=self.home))

    def open(self,client):
        cache=Checkpoint(client)
        self.addCleanup(cache.close)
        self.assertTrue(cache)
        return cache

    def test_resume_only_missing_after_quota_and_restore_even_when_new_request_fails(self):
        first=Client(failure={'31003':[RateLimitError()]})
        cache=self.open(first)
        self.assertEqual(len(first.scan(cache)['cityRides']),2)
        cache.close()
        contents=cache.path.read_bytes()
        for part in ('Каршеринг','cars.example','Аренда','fixtureA','31001'):
            self.assertNotIn(part.encode(),contents)
        if os.name=='posix':
            self.assertEqual(cache.path.stat().st_mode & 0o777,0o600)
        second=Client(rows=[header(31000),*first.rows],failure={'31000':[RateLimitError()]})
        cache=self.open(second)
        partial=second.scan(cache)
        self.assertEqual(len(partial['cityRides']),2)
        self.assertEqual(second.read,['31000'])
        cache.close()
        third=Client()
        cache=self.open(third)
        data=third.scan(cache)
        self.assertEqual(third.read,['31003','31004'])
        self.assertEqual(data['coverage']['resumed'],2)
        self.assertEqual(data['coverage']['bodies'],4)
        self.assertEqual(data['cityRides'],Client().scan()['cityRides'])
        cache.close(complete=True)
        self.assertFalse(cache.path.exists() and cache.path.stat().st_size)

    def test_new_headers_unread_messages_and_another_account_do_not_reuse_records(self):
        first=Client()
        cache=self.open(first)
        first.scan(cache)
        cache.close()
        other=Client(account='fixtureB')
        other_cache=self.open(other)
        self.assertNotEqual(other_cache.path,cache.path)
        self.assertNotIn('resumed',other.scan(other_cache)['coverage'])
        client=Client(rows=[header(31001,is_read=False),header(31002,subject='Отчёт о поездке'),
                            header(31003,sender='billing@other.example'),header(31004)])
        restored=client.scan(self.open(client))
        self.assertEqual(restored['coverage']['resumed'],1)
        self.assertCountEqual(client.read,['31002','31003'])
        self.assertEqual(len(restored['cityRides']),3)

    def test_fields_and_validated_links_survive_without_storing_headers(self):
        c=Client()
        row=header(77777,text='Проверочные данные',
                   _schema_org=(Purchase('shop.example','key','OrderDelivered',1200),
                                Reservation('train','booked','ref','','A','B',DAY,'','10:00')),
                   _air_segments=[('AAA','BBB',DAY,'','15:00','booked')],
                   _fiscal_qr=frozenset({FiscalQR('10','20','30',240,1)}))
        cache=self.open(c)
        cache.record(row,None)
        self.assertTrue(cache.restore(target:=header(77777),None))
        self.assertEqual(target,row)
        release=header(88888,sender='news@shop.example',subject='Новости недели')
        cache.record_links(release,'https://shop.example/unsubscribe','')
        cache.close()
        summary=dict(mode='general',coverage={},lists=[dict(id='digest',sources=['one'])])
        ref=key('mail',release['id'])
        summary.update(mailLinks={ref:release['id']},sources={ref:dict(domain='shop.example')})
        summary['lists'][0]['sources']=[ref]
        unsubscribe.enrich(c,[release],summary,None,checkpoint=self.open(c))
        self.assertFalse(c.read)
        self.assertEqual(summary['optOut']['digest'],'https://shop.example/unsubscribe')

    def test_incompatible_entries_are_reloaded_individually(self):
        client=Client()
        cache=self.open(client)
        for mid,fields in (
            (31001,{'_schema_org':[['Purchase',['shop.example','key','OrderDelivered']]]}),
            (31002,{'_schema_org':[['Unknown',[]]]}),
            (31003,{'_fiscal_qr':[['10','20','30']]}),
        ):
            cache._save(header(mid,attachment=False),'body',[dict(text='Старый текст',**fields),None])
        cache.record(header(31004,text=receipt(31004),attachment=False),None)
        cache.close()
        data=client.scan(self.open(client))
        self.assertEqual(client.read,['31001','31002','31003'])
        self.assertEqual(data['coverage']['resumed'],1)
        self.assertEqual(len(data['cityRides']),4)

    def test_incompatible_links_never_partially_restore_a_row(self):
        cache=self.open(Client())
        row=header(31001)
        cache._save(row,'body',[{'text':'Старый текст'},['не хватает поля']])
        cache._save(row,'links',['не хватает поля'])
        known={}
        self.assertFalse(cache.restore(row,known))
        self.assertEqual(row,header(31001))
        self.assertFalse(known)
        self.assertIsNone(cache.links(row))

    def test_full_checkpoint_keeps_saved_entries_and_allows_collection(self):
        client=Client()
        cache=self.open(client)
        cache.record(header(31001,text=receipt(31001),attachment=False),None)
        limit=cache.path.stat().st_size
        with patch.object(checkpoint,'_MAX_FILE',limit):
            cache.record_links(header(31001),'https://site.example/unsubscribe','')
            cache.close()
            data=client.scan(self.open(client))
            self.assertEqual(cache.path.stat().st_size,limit)
        self.assertEqual(client.read,['31002','31003','31004'])
        self.assertEqual(data['coverage']['resumed'],1)
        self.assertEqual(len(data['cityRides']),4)

    def test_corruption_and_expiration_never_restore_invalid_data(self):
        c=Client()
        cache=self.open(c)
        cache.record(header(31001,text='Первая запись'),None)
        cache.record(header(31002,text='Вторая запись'),None)
        cache.close()
        data=cache.path.read_bytes()
        cache.path.write_bytes(data[:-1]+bytes([data[-1]^1])+b'partial')
        read=self.open(c)
        self.assertTrue(read.restore(header(31001),None))
        self.assertFalse(read.restore(header(31002),None))
        read.close()
        os.utime(cache.path,(1,1))
        clean=self.open(c)
        self.assertFalse(clean.restore(header(31001),None))

    def test_same_account_cannot_race_or_follow_a_link(self):
        c=Client()
        cache=self.open(c)
        self.assertFalse(Checkpoint(c))
        cache.close()
        if os.name=='posix':
            dest=self.home/'target'
            cache.path.rename(dest)
            saved=dest.read_bytes()
            cache.path.symlink_to(dest)
            self.assertFalse(Checkpoint(c))
            self.assertEqual(dest.read_bytes(),saved)

    def test_agent_restart_retains_only_unfinished_work(self):
        first=Client(failure={'31003':[KeyboardInterrupt()]})
        second=Client()
        calls=[]
        output=StringIO()
        with patch.object(agent,'agent_connection',side_effect=[first,second]), \
                patch.object(agent,'scan',side_effect=lambda *a, **kw: mailbox.scan(*a,today=DAY,**kw)), \
                patch.object(mailbox.time,'sleep'),redirect_stdout(output),redirect_stderr(output), \
                patch.object(agent,'save_report',side_effect=lambda r,output: calls.append(r) or output):
            with self.assertRaises(SystemExit) as exc:agent.run(None,None,open_browser=False)
            self.assertEqual(exc.exception.code,130)
            self.assertEqual(len(list(self.home.rglob('*.part'))),1)
            agent.run(None,None,open_browser=False)
        self.assertEqual(second.read,['31003','31004'])
        self.assertEqual(len(calls[0]['cityRides']),4)
        self.assertFalse([p for p in self.home.rglob('*.part') if p.stat().st_size])
        self.assertNotIn('Каршеринг',output.getvalue())
        self.assertNotIn('fixtureA',output.getvalue())
