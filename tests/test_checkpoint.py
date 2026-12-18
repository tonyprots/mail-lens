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
from mail_lens.yandex import (YandexMail, YandexError, TemporaryError, RateLimitError, CertificateError,
                              _TextUnavailable, _READ, _LIST, _GET, _FOLDERS, _Schema, _ACCESS, _SCHEMA)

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
    def test_quota_recovery_does_not_return_to_successful_messages_or_restart_the_plan(self):
        client=Client(failure={'31002':[RateLimitError()]})
        pauses=[]
        usage=client.scan(pause=pauses.append)['coverage']
        self.assertEqual([p for p in pauses if p>1],[60])
        self.assertEqual(client.read,['31001','31002','31002','31003','31004'])
        self.assertEqual((usage['body_processed'],usage['body_planned']),(4,4))
        self.assertFalse(usage['partial'])
        self.assertNotIn('retry_after',usage)

    def test_long_wait_is_passed_to_the_owner_without_retrying(self):
        error=RateLimitError('PRIVATE_MARKER',retry_after=905)
        client=Client(failure={'31002':[error]})
        usage=client.scan()['coverage']
        self.assertEqual(client.read,['31001','31002'])
        self.assertEqual(usage['retry_after'],905)
        self.assertEqual(mailbox.pause_reason(usage),'rate_limited')
        self.assertNotIn('PRIVATE_MARKER',str(usage))

    def test_deferred_read_retried_before_preview_and_history_errors_still_pause(self):
        rows = [header(34001),header(34002),header(34003,date='2016-10-12')]
        client = Client(rows=rows, failure={'34001':[TemporaryError()]*3,'34003':[RateLimitError()]*3})
        shown = []
        result = mailbox.scan(client,today=DAY,max_bodies=None,pause=lambda _:None,
                              year_preview=lambda r:shown.append((list(client.read),len(r['cityRides']))))
        self.assertEqual(shown,[(['34001']*3+['34002','34001'],2)])
        self.assertEqual(client.read[-1],'34003')
        c = result['coverage']
        self.assertEqual((c['body_processed'],c['body_planned'],c['body_requests']),(2,3,4))
        self.assertEqual(mailbox.pause_reason(c),'rate_limited')

    def test_restored_year_can_open_before_any_new_requests(self):
        rows = [header(34101),header(34102,date='2016-10-12'),header(34103,date='2015-10-12')]
        client = Client(rows=rows)
        def restore(row,known):
            if row['id'] == '34102':return False
            row['text'] = receipt(row['id'])
            return True
        from unittest.mock import Mock
        cache = Mock(restore=restore)
        shown = []
        result = mailbox.scan(client,today=DAY,max_bodies=None,pause=lambda _:None,checkpoint=cache,
                              year_preview=lambda r:shown.append((list(client.read),len(r['cityRides']))))
        self.assertEqual(shown,[([],1)])
        self.assertEqual(client.read,['34102'])
        self.assertEqual(len(result['cityRides']),3)
        c=result['coverage']
        self.assertEqual((c['body_processed'],c['resumed'],c['body_requests']),(3,2,1))

    def test_isolated_outage_retries_after_the_rest_even_for_the_last_message(self):
        for mid in ('31002','31004'):
            with self.subTest(mid=mid):
                client=Client(failure={mid:[TemporaryError()]*3})
                report=client.scan()
                usage=report['coverage']
                self.assertEqual(client.read[-1],mid)
                self.assertEqual(client.read.count(mid),4)
                self.assertEqual((usage['body_processed'],usage['bodies'],len(report['cityRides'])),(4,4,4))
                self.assertEqual((usage['body_requests'],usage['read_errors']),(5,0))
                self.assertFalse(usage['partial'] or usage['reading_stopped'])

    def test_persistent_outage_on_one_message_does_not_pollute_cache_or_block_other_messages(self):
        from unittest.mock import Mock
        checkpoint=Mock()
        checkpoint.restore.return_value=False
        client=Client(failure={'31002':[TemporaryError()]*20})
        usage=client.scan(checkpoint)['coverage']
        self.assertEqual(len(client.read),9)
        self.assertEqual((usage['body_processed'],usage['bodies'],usage['read_errors']),(4,3,1))
        self.assertTrue(usage['partial'])
        self.assertFalse(usage['reading_stopped'])
        self.assertEqual(usage['connection_skipped'],1)
        self.assertCountEqual([c.args[0]['id'] for c in checkpoint.record.call_args_list],['31001','31003','31004'])

    def test_independent_failures_do_not_become_an_outage_in_the_retry_queue(self):
        for failed in ((2, 6), (2, 8), (2, 4, 6)):
            with self.subTest(failed=failed):
                client=Client(rows=[header(31000+n) for n in range(1,9)],
                              failure={str(31000+n):[TemporaryError()]*20 for n in failed})
                report=client.scan()
                usage=report['coverage']
                self.assertIsNone(mailbox.pause_reason(usage))
                self.assertEqual((usage['body_processed'],usage['body_planned']),(8,8))
                self.assertEqual(usage['connection_skipped'],len(failed))
                self.assertEqual(len(report['cityRides']),8-len(failed))
                for n in set(range(1,9))-set(failed):
                    self.assertEqual(client.read.count(str(31000+n)),1)

    def test_recovery_continues_the_plan_without_repeating_successes(self):
        client=Client(failure={'31002':[TemporaryError()]*3,'31003':[TemporaryError()]*4})
        waits=[]
        usage=client.scan(pause=waits.append)['coverage']
        self.assertFalse(usage['partial'])
        self.assertEqual((usage['body_processed'],usage['bodies']),(4,4))
        self.assertEqual(client.read,['31001']+['31002']*3+['31003']*5+['31004','31002'])
        self.assertEqual([v for v in waits if v>1],[2,5,2,5,15,45])

    def test_consecutive_outages_stop_before_the_next_message(self):
        client=Client(failure={mid:[TemporaryError()]*10 for mid in ('31002','31003')})
        waits=[]
        usage=client.scan(pause=waits.append)['coverage']
        self.assertEqual(client.read,['31001']+['31002']*3+['31003']*6)
        self.assertEqual([v for v in waits if v>1],[2,5,2,5,15,45,120])
        self.assertTrue(usage['partial'] and usage['connection_failed'] and usage['reading_stopped'])
        self.assertEqual((usage['body_processed'],usage['body_planned']),(1,4))

    def test_persistent_failure_is_not_retried_again_for_newsletter_links(self):
        rows=[header(31000+n,subject='Your flight ticket',sender='news@shop.example',
                     date=f'2026-03-1{n}',is_read=n==1) for n in range(1,7)]
        client=Client(rows=rows,failure={'31001':[TemporaryError()]*20})
        usage=client.scan()['coverage']
        self.assertEqual((len(client.read),usage['read_errors'],usage['body_processed']),(9,1,1))
        self.assertFalse(usage['reading_stopped'])

    def test_attachment_skip_and_available_files_survive_a_later_quota_pause(self):
        from unittest.mock import Mock
        class Ticket(Client):
            def _schema(self,name):
                return super()._schema(_READ if name==_GET else name)

            def _call(self,name,args):
                if name==_GET:raise TemporaryError()
                result=super()._call(name,args)
                if name==_READ:
                    result['attachments']=[dict(content_type='text/plain',text='Билет на поезд'),
                                           dict(content_type='application/pdf',file_name='unavailable.pdf')]
                return result

        rows=[header(i,subject='Ваш билет на поезд',sender='notice@rzd.ru') for i in (31001,31002)]
        client=Ticket(rows=rows,failure={'31002':[RateLimitError(retry_after=601)]})
        client._tools={_GET:True}
        cache=Mock(index={1:1})
        cache.restore.return_value=False
        report=mailbox.scan(client,today=DAY,max_bodies=None,pause=lambda _:None,
                            checkpoint=cache,skip_paused_report=True)
        usage=report['coverage']
        self.assertEqual(mailbox.pause_reason(usage),'rate_limited')
        self.assertEqual(cache.record.call_args.args[0]['_attachment_texts'],('Билет на поезд',))
        self.assertEqual(usage['attachment_connection_skipped'],1)

    def test_only_safe_stop_reasons_and_finished_bodies_are_reported(self):
        for error,code,attempts in ((YandexError(_ACCESS),'access_denied',1),
                                    (YandexError(_SCHEMA),'schema_failed',1),
                                    (CertificateError(),'certificate_failed',1),
                                    (RateLimitError(),'rate_limited',3),
                                    (YandexError('PRIVATE_MARKER'),'mail_failed',1)):
            with self.subTest(code=code):
                client=Client(failure={'31002':[error]*attempts})
                usage=client.scan()['coverage']
                self.assertEqual(client.read,['31001']+['31002']*attempts)
                self.assertTrue(usage[code] and usage['partial'] and usage['reading_stopped'])
                self.assertEqual((usage['body_processed'],usage['body_planned']),(1,4))
                self.assertNotIn('PRIVATE_MARKER',str(usage))

    def test_header_interruption_disables_later_requests(self):
        def partial(*args,**kwargs):
            yield [header(31001)],{'cursor':'next'},False
            raise YandexError(_ACCESS)
        client=Client()
        with patch.object(mailbox,'pages',partial):
            report=client.scan()
        self.assertFalse(client.read)
        self.assertFalse(report['profile']['complete'])
        usage=report['coverage']
        self.assertTrue(usage['interrupted'] and usage['access_denied'])
        self.assertEqual(usage['body_processed'],0)

    def test_retry_only_the_failed_request_and_never_repeat_ambiguous_or_access_errors(self):
        pauses=[]
        client=Client(failure={'31002':[TemporaryError(),TemporaryError()]})
        data=client.scan(pause=pauses.append)
        self.assertEqual(client.read,['31001','31002','31002','31002','31003','31004'])
        self.assertEqual([v for v in pauses if v>1],[2,5])
        self.assertFalse(data['coverage']['partial'])
        for error in (RateLimitError(retryable=False),YandexError()):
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
        self.assertEqual(data['coverage']['body_processed'],4)
        self.assertEqual(len(data['cityRides']),1)

    def test_no_page_cutoff_and_no_empty_loop(self):
        def many(*args,**kwargs):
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
        first=Client(failure={'31003':[RateLimitError()]*3})
        cache=self.open(first)
        self.assertEqual(len(first.scan(cache)['cityRides']),2)
        cache.close()
        contents=cache.path.read_bytes()
        for part in ('Каршеринг','cars.example','Аренда','fixtureA','31001'):
            self.assertNotIn(part.encode(),contents)
        if os.name=='posix':
            self.assertEqual(cache.path.stat().st_mode & 0o777,0o600)
        second=Client(rows=[header(31000),*first.rows],failure={'31000':[RateLimitError(retry_after=601)]})
        cache=self.open(second)
        partial=second.scan(cache)
        self.assertEqual(len(partial['cityRides']),2)
        self.assertEqual(second.read,['31000'])
        self.assertEqual(partial['coverage']['body_processed'],2)
        cache.close()
        third=Client()
        cache=self.open(third)
        data=third.scan(cache)
        self.assertEqual(third.read,['31003','31004'])
        self.assertEqual(data['coverage']['resumed'],2)
        self.assertEqual(data['coverage']['body_processed'],4)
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
        row=header(77777,text='Проверочные данные',_attachment_texts=('Билет на поезд','Информация о месте'),
                   _attachment_missing=True,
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
        latest=dict(release,id='88889')
        new=key('mail',latest['id'])
        summary.update(mailLinks={new:latest['id'],ref:release['id']},
                       sources={r:dict(domain='shop.example') for r in (ref,new)})
        summary['lists'][0]['sources']=[new,ref]
        unsubscribe.enrich(c,[latest,release],summary,None,checkpoint=self.open(c))
        self.assertFalse(c.read)
        self.assertEqual(summary['coverage']['resumed_lists'],1)
        self.assertEqual(summary['optOut']['digest'],'https://shop.example/unsubscribe')

    def test_reject_invalid_attachments_without_modifying_other_fields(self):
        cache=self.open(Client())
        row=header(31001)
        for values in (['x']*5,['x'*120001],[3],['Код подтверждения 123456'],'attachment'):
            cache._save(row,'body',[{'text':'Старый текст','_attachment_texts':values},None])
            self.assertFalse(cache.restore(row,None))
            self.assertEqual(row,header(31001))
        self.assertFalse(cache.index)

    def test_unreachable_attachment_keeps_the_body_and_allows_later_reads_and_resume(self):
        class Ticket(Client):
            def _schema(self,name):
                return super()._schema(_READ if name==_GET else name)

            def _call(self,name,args):
                if name==_GET:
                    self.metadata_calls+=1
                    raise TemporaryError('PRIVATE_MARKER')
                return super()._call(name,args)

        rows=[header(i,subject='Ваш билет на поезд',sender='notice@rzd.ru',
                     attachments_count=int(i==31003)) for i in range(31001,31005)]
        client=Ticket(rows=rows)
        client._tools={_GET:True}
        client.metadata_calls=0
        for expected in (0,4):
            cache=self.open(client)
            usage=client.scan(cache)['coverage']
            cache.close()
            self.assertIsNone(mailbox.pause_reason(usage))
            self.assertEqual(usage.get('resumed',0),expected)
            self.assertEqual((usage['body_processed'],usage['bodies'],usage['read_errors']),(4,4,0))
            self.assertEqual((usage['attachment_connection_skipped'],usage['attachments_missing']),(1,1))
            self.assertNotIn('PRIVATE_MARKER',str(usage))
        self.assertEqual(client.metadata_calls,12)
        self.assertEqual(client.read,['31001','31002','31003','31004'])

    def test_attachments_resume_metadata_without_repeating_the_body(self):
        class Ticket(Client):
            def __init__(self):
                super().__init__(rows=[header(31001,subject='Ваш билет на поезд',sender='notice@rzd.ru',
                                             attachments_count=1)])
                self._tools={_GET:True}
                self.fetched=0
            def _schema(self,name):
                return super()._schema(_READ if name==_GET else name)
            def _call(self,name,args):
                if name==_GET:
                    self.fetched+=1
                    if self.fetched==1:raise RateLimitError(retry_after=601)
                    return dict(message_id='31001',is_read=True,
                                attachments=[dict(content_type='text/plain',text='Билет на поезд')])
                return super()._call(name,args)
        client=Ticket()
        cache=self.open(client)
        first=client.scan(cache)['coverage']
        self.assertTrue(first['reading_stopped'] and first['rate_limited'])
        self.assertEqual((first['body_processed'],first['attachments_missing']),(1,1))
        cache.close()
        cache=self.open(client)
        updates=[]
        again=mailbox.scan(client,today=DAY,max_bodies=None,link=True,pause=lambda _:None,
                           checkpoint=cache,progress=updates.append)['coverage']
        self.assertEqual([(u['files_processed'],u['files_planned']) for u in updates
                          if 'files_planned' in u],[(0,1)])
        self.assertNotIn('files_planned',again)
        self.assertFalse(again['partial'])
        self.assertEqual((again['resumed'],again['attachment_messages']),(1,1))
        self.assertNotIn('Билет на поезд'.encode(),cache.path.read_bytes())
        self.assertEqual(client.scan(cache)['coverage']['attachment_messages'],1)
        seen=[]
        mailbox.scan(client,today=DAY,max_bodies=None,attachments=False,pause=lambda _:None,
                     checkpoint=cache,refine_rows=lambda rows:seen.extend(rows))
        self.assertNotIn('_attachment_texts',seen[0])
        self.assertEqual((client.read,client.fetched),(['31001'],2))

    def test_resume_remembers_a_ticket_discovered_only_in_the_body_response(self):
        class Ticket(Client):
            def _schema(self, name):
                return super()._schema(_READ if name == _GET else name)

            def _call(self, name, args):
                if name == _GET:
                    if self.failures.pop('metadata', False):
                        raise RateLimitError(retry_after=601)
                    return dict(id='31001', is_read=True,
                                attachments=[dict(content_type='text/plain', text='Билет на поезд')])
                result = super()._call(name, args)
                if name == _READ:
                    result['attachments_count'] = 1
                return result

        client = Ticket(rows=[header(31001, subject='Ваш билет на поезд', sender='notice@rzd.ru')],
                        failure={'metadata': True})
        client._tools = {_GET: True}
        cache = self.open(client)
        first = client.scan(cache)['coverage']
        self.assertTrue(first['rate_limited'])
        cache.close()
        second = client.scan(self.open(client))['coverage']
        self.assertEqual((second['resumed'], second['attachment_messages']), (1, 1))
        self.assertEqual(client.read, ['31001'])

    def test_resume_retries_missing_text_without_losing_verified_attachments(self):
        class Ticket(Client):
            def _call(self,name,args):
                result=super()._call(name,args)
                if name==_READ and len(self.read)==1:
                    return dict(message_id='31001',body=None,
                                attachments=[dict(content_type='text/plain',text='Билет на поезд')])
                return result
        client=Ticket(rows=[header(31001,subject='Ваш билет на поезд',sender='notice@rzd.ru')])
        cache=self.open(client)
        self.assertEqual(client.scan(cache)['coverage']['read_errors'],1)
        cache.close()
        cache=self.open(client)
        usage=client.scan(cache)['coverage']
        self.assertEqual((usage['read_errors'],usage['attachment_messages'],usage['bodies']),(0,1,1))
        self.assertFalse(usage['partial'])
        self.assertEqual(client.scan(cache)['coverage']['resumed'],1)
        self.assertEqual(client.read,['31001','31001'])

    def test_attachment_without_body_retains_unavailable_text_warning(self):
        class Ticket(Client):
            def _call(self,name,args):
                result=super()._call(name,args)
                if name==_READ:
                    return dict(message_id='31001',body=None,
                                attachments=[dict(content_type='text/plain',text='Билет на поезд')])
                return result
        client=Ticket(rows=[header(31001,subject='Ваш билет на поезд',sender='notice@rzd.ru')])
        cache=self.open(client)
        for result in (client.scan(cache),client.scan(cache)):
            usage=result['coverage']
            self.assertEqual((usage['read_errors'],usage['attachment_messages']),(1,1))
            self.assertTrue(usage['partial'])
        self.assertEqual(client.read,['31001'])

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
            self.assertTrue(cache.limited)
            cache.close()
            data=client.scan(self.open(client))
            self.assertEqual(cache.path.stat().st_size,limit)
        self.assertEqual(client.read,['31002','31003','31004'])
        self.assertEqual(data['coverage']['resumed'],1)
        self.assertEqual(len(data['cityRides']),4)

    def test_failed_flush_rolls_back_only_the_last_record(self):
        cache=self.open(Client())
        cache.record(header(31001,text='Первая запись'),None)
        before=cache.path.read_bytes()
        with patch.object(checkpoint.os,'fsync',side_effect=OSError):
            cache.record(header(31002,text='Вторая запись'),None)
        self.assertTrue(cache.failed and cache.limited)
        self.assertEqual(cache.path.read_bytes(),before)
        self.assertTrue(cache.restore(header(31001),None))
        self.assertFalse(cache.restore(header(31002),None))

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

    def test_long_outage_does_not_build_a_report_and_resumes_with_the_same_output(self):
        first=Client(failure={mid:[TemporaryError()]*10 for mid in ('31002','31003')})
        second=Client()
        output=self.home/'Обзор.html'
        stdout,stderr=StringIO(),StringIO()
        with patch.object(agent,'agent_connection',side_effect=[first,second]), \
                patch.object(agent,'scan',side_effect=lambda *a, **kw: mailbox.scan(*a,today=DAY,**kw)), \
                patch.object(mailbox.time,'sleep'),redirect_stdout(stdout),redirect_stderr(stderr):
            with patch.object(mailbox,'assemble',wraps=mailbox.assemble) as assemble, self.assertRaises(SystemExit) as exc:
                agent.run(None,output,open_browser=False)
            self.assertEqual(exc.exception.code,3)
            self.assertIn('MAIL_LENS_PAUSED connection_failed resume',stderr.getvalue())
            self.assertFalse(stdout.getvalue() or output.exists())
            assemble.assert_not_called()
            agent.run(None,output,open_browser=False)
        self.assertTrue(output.exists())
        self.assertEqual(stdout.getvalue().strip(),str(output))
        self.assertEqual(second.read,['31002','31003','31004'])
        self.assertFalse([p for p in self.home.rglob('*.part') if p.stat().st_size])

    def test_agent_waits_for_explicit_resume_before_publishing_the_complete_result(self):
        first=Client(failure={'31003':[RateLimitError('PRIVATE_MARKER')]*3})
        second=Client()
        reports=[]
        stdout,stderr=StringIO(),StringIO()
        with patch.object(agent,'agent_connection',side_effect=[first,second]) as connect, \
                patch.object(agent,'scan',side_effect=lambda *a, **kw: mailbox.scan(*a,today=DAY,**kw)), \
                patch.object(mailbox.time,'sleep'),redirect_stdout(stdout),redirect_stderr(stderr), \
                patch.object(agent.webbrowser,'open',return_value=True) as browser, \
                patch.object(agent,'save_report',side_effect=lambda r,output: reports.append(r) or output):
            with self.assertRaises(SystemExit) as exc:agent.run(None,None,open_browser=True,progress=True)
            self.assertEqual(exc.exception.code,3)
            connect.assert_called_once_with()
            self.assertFalse(reports)
            browser.assert_not_called()
            self.assertIn('MAIL_LENS_PAUSED rate_limited resume',stderr.getvalue())
            self.assertEqual([line for line in stderr.getvalue().splitlines() if line.startswith('MAIL_LENS_WAIT')],
                             ['MAIL_LENS_WAIT rate_limited 60','MAIL_LENS_WAIT rate_limited 120'])
            self.assertIn('2 из 4',stderr.getvalue())
            self.assertIn('Осталось обработать — 2',stderr.getvalue())
            self.assertNotIn('PRIVATE_MARKER',stderr.getvalue())
            self.assertFalse(stdout.getvalue())
            self.assertTrue([p for p in self.home.rglob('*.part') if p.stat().st_size])
            agent.run(None,None,open_browser=True)
            browser.assert_called_once()
            self.assertTrue(stdout.getvalue().strip().endswith('.html'))
        self.assertEqual(second.read,['31003','31004'])
        self.assertEqual(len(reports),1)
        self.assertEqual(len(reports[0]['cityRides']),4)
        self.assertFalse([p for p in self.home.rglob('*.part') if p.stat().st_size])
