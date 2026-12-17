"""Проверка общего разбора без учётных данных, сети и содержимого настоящей почты."""
import json
import unittest
from unittest.mock import patch

from mail_lens import mailbox
from mail_lens.intake import InputError
from mail_lens.yandex import _FOLDERS, _LIST, _READ, _Schema, _TextUnavailable, YandexError


DAY = '2026-12-13'
STRING = {'type':'string'}


def mail(key, subject='Заказ № 312 оплачен', sender='shop@store.example', day=DAY, **extra):
    return dict(id=str(key), subject=subject, sender=sender, date=day, text='', is_read=True) | extra


class Fixture:
    """Только папки, их содержимое и явно разрешённые ответы на чтение."""
    def __init__(self, *, folders=(), pages=None, texts=None):
        self.calls = []
        self.folders = folders
        self.pages = pages or {}
        self.texts = texts or {}

    def _schema(self, name):
        specs = {
            _FOLDERS:{},
            _LIST:{'min_received_at':STRING,'max_received_at':STRING,'folder_id':STRING,
                   'limit':{'type':'integer'},'cursor':STRING},
            _READ:{'message_id':STRING,'mark_as_read':{'type':'boolean'},'peek':{'type':'boolean'}},
        }
        return _Schema({'type':'object','properties':specs[name]})

    def _call(self, name, args):
        self.calls.append((name,args))
        if name == _FOLDERS:
            return {'items':list(self.folders)}
        if name == _LIST:
            return self.pages[args.get('cursor') or args['folder_id']]
        if name == _READ:
            data = self.texts[args['message_id']]
            if isinstance(data, Exception):
                raise data
            return {'items':[{'body':data, 'message_id':args['message_id']}]}
        raise AssertionError('Вызов за пределами чтения.')


class SelectionTests(unittest.TestCase):
    def test_generic_rail_tickets_belong_in_travel(self):
        for subject in ('Your train tickets', 'Rail tickets', 'Your railway tickets'):
            self.assertEqual(mailbox.category(mail(85000,subject,'tickets@train.example')), 'trips')

    def test_new_formats_get_a_sample_even_among_prioritized_receipts(self):
        cash = [mail(i, 'Кассовый чек', 'checks@ofd.ru') for i in range(10,30)]
        ride = mail(101,'Аренда завершена','notice@rent.example',day='2026-03-01')
        order = mail(102,'Статус заказа','orders@different-shop.example',day='2026-03-01')
        queue = cash + [ride,dict(ride,id='103'),order,dict(order,id='104')]
        plan = mailbox.shortlist(queue,3,focus={m['id']:m['id'] for m in cash})
        self.assertEqual([m['id'] for m in plan], ['101','102','10'])

    def test_new_services_share_the_budget_and_reuse_the_mask_not_the_event(self):
        from mail_lens import standalone, templates
        rows = [mail(51001, 'Ваш заказ № 813271 доставлен', 'orders@orchard.example'),
                mail(51002, 'Ваш заказ № 813271 доставлен', 'orders@orchard.example'),
                mail(51003, 'Ваш заказ № 813272 доставлен', 'orders@orchard.example'),
                mail(51004, 'Отчёт о поездке', 'rides@local-car.example'),
                mail(51005, 'Отчёт о поездке', 'rides@local-car.example', is_read=False),
                mail(51006, 'Статус заказа', 'delivery@other-shop.example')]
        api = Fixture(texts={
            '51004':'Каршеринг. Аренда № 92301. Пробег 9 км. Длительность 30 мин. Итого 540 ₽',
            '51006':'Заказ № 813273 подтверждён',
        })
        audit = []
        folder = dict(kind='inbox',count=len(rows),unread=1)
        with patch.object(mailbox, 'inventory', return_value=[folder]), \
                patch.object(mailbox, 'pages', return_value=[(rows,False,False)]):
            report = mailbox.scan(api, today=DAY, max_bodies=2, template_counts=audit, pause=lambda _:None)
        self.assertEqual([call[1]['message_id'] for call in api.calls], ['51004','51006'])
        result = standalone.snapshot(report)
        self.assertEqual([r['mode'] for r in result['cityRides']], ['car'])
        self.assertEqual(result['order_count'], 3)
        self.assertEqual(sum(sum(o['months']) for o in result['marketOrders']), 3)
        self.assertEqual(len(result['shopRecords']), 3)
        self.assertEqual({r['category']: (r['templates'], r['linked']) for r in audit},
                         {'Заказы':(2,4), 'Городской транспорт':(1,1)})
        self.assertEqual({r['service'] for r in audit}, {'Другой отправитель'})
        encoded = templates.encode(audit).decode()
        for token in ('@', '.example', '81327', '92301', 'Каршеринг'):
            self.assertNotIn(token, encoded)

    def test_header_only_run_does_not_infer_facts_from_similar_mail(self):
        rows = [mail(51101, 'Ваш заказ № 813271 доставлен', 'orders@orchard.example'),
                mail(51102, 'Ваш заказ № 813273', 'orders@orchard.example'),
                mail(51103, 'Отчёт о поездке', 'billing@rental.example')]
        api = Fixture()
        with patch.object(mailbox, 'inventory', return_value=[dict(kind='inbox',count=len(rows),unread=0)]), \
                patch.object(mailbox, 'pages', return_value=[(rows,False,False)]):
            result = mailbox.scan(api, today=DAY, max_bodies=0, pause=lambda _:None)
        self.assertFalse(api.calls)
        self.assertEqual(result['order_count'], 1)
        self.assertFalse(result.get('cityRides'))

    def test_priority_search_polls_progress_before_each_request(self):
        api = Fixture()
        api._tools = {mailbox._SEARCH: True}
        api._schema = lambda _: _Schema({'type':'object','properties':dict(body_query=STRING,date_from=STRING,
                                             date_to=STRING,limit={'type':'integer'})})
        rows = [mail(i, 'Кассовый чек', sender='checks@eats.yandex.com') for i in range(6)]
        api._call = lambda method, params: api.calls.append(method) or {'items': []}
        pauses = []
        def progress(stats):
            if stats['priority_searches']:
                raise InterruptedError
        with self.assertRaises(InterruptedError):
            mailbox._focus(api, rows, 12, DAY, {}, progress, pauses.append)
        self.assertEqual(api.calls, [mailbox._SEARCH])
        self.assertEqual(len(pauses), 1)

    def test_quota_is_explicit_and_checked_before_network(self):
        api = Fixture()
        for n in (False, -1, '500', 2.5):
            with self.assertRaises(InputError):
                mailbox.scan(api,max_bodies=n)
        self.assertFalse(api.calls)

    def test_shortlist_excludes_sensitive_and_ordinary_mail(self):
        rows = [mail(1,is_read=False), mail(2,is_read=None), mail(3,sent=True),
                mail(4,medical=True), mail(5,sender='name@googlemail.com'), mail(6,sender='name@yandex.kz'),
                mail(7,'Билет в кино. Код подтверждения 232345'),
                mail(8,'Re: Бронирование'), mail(9,'Скидка на билет в кино'),
                mail(10,'Оплата услуг клиники'), mail(11,'Чек с результатами анализов'),
                mail(12,'Чек и выписка по счёту'), mail(13,sender='friend@my-home.example')]
        self.assertEqual(mailbox.shortlist(rows,20),[])
        self.assertEqual(mailbox.shortlist([mail(14)],0),[])

    def test_booking_address_and_confirmation_allow_a_lookup_but_do_not_prove_a_stay(self):
        notice=mail(1,'Reservation confirmed','booking@new-lodge.example')
        other=mail(2,'Your reservation is confirmed!','booking@second-inn.example')
        self.assertEqual(mailbox.shortlist([notice,other],2),[notice,other])
        self.assertEqual(mailbox.category(notice),'trips')
        self.assertFalse(mailbox.detailed([notice],DAY,{})['events'])
        api=Fixture(texts={'1':'Table for two at the restaurant on 18 December 2026.'})
        mailbox.read_selected(api,[notice])
        self.assertTrue(notice['text'])
        self.assertFalse(mailbox.detailed([notice],DAY,{})['events'])

    def test_unknown_reservation_requires_a_safe_transactional_header(self):
        notice=mail(1,'Reservation confirmed','booking@new-lodge.example')
        rows=[dict(notice,subject=subject) for subject in (
            'Restaurant reservation confirmed','Reservation confirmed for a table',
            'Reservation confirmed? Get a discount','Reservation not confirmed',
            'Re: Reservation confirmed','Reservation confirmed. PIN 456789')]
        rows.extend(dict(notice,sender=sender) for sender in (
            'friend@new-lodge.example','newsletter@new-lodge.example','booking@sample.outlook.com'))
        rows.extend(dict(notice,**flags) for flags in (
            {'sent':True},{'medical':True},{'private':True},{'is_read':False}))
        self.assertEqual(mailbox.shortlist(rows,20),[])

    def test_diverse_sections_and_different_senders_get_a_chance(self):
        many = [mail(i, f'Заказ № {i} оплачен') for i in range(50)]
        other = [mail(51,'Ваш билет на поезд','ticket@rzd.ru'),
                 mail(52,'Ваш билет в кино','ticket@afisha.yandex.ru'),
                 mail(53,'Продление подписки','news@plus.yandex.ru'),
                 mail(54,'Заказ № 54 оплачен','order@ozon.ru',day='2026-11-15')]
        plan = mailbox.shortlist(many + other,4)
        self.assertEqual(len(plan),4)
        self.assertEqual(set(map(mailbox.category,plan)),{'trips','film','subs','money'})
        self.assertIn('54',{r['id'] for r in mailbox.shortlist(many+other,7)})

    def test_first_copy_of_each_mask_comes_before_repeats_without_dropping_them(self):
        rows = [mail(i, f'Заказ № {i} оплачен') for i in range(10,15)]
        rows.append(mail(15,'Возврат по заказу № 793',day='2026-03-15'))
        self.assertEqual([r['id'] for r in mailbox.shortlist(rows,2)], ['10','15'])
        plan = mailbox.shortlist(rows,6,focus={'10':'A','11':'A','12':'B'})
        self.assertEqual([r['id'] for r in plan], ['10','12','13','15','11','14'])

    def test_global_dedup_keeps_the_first_row_and_ignores_missing_identifiers(self):
        first = mail(1)
        rows = [first, mail(1,sender='other@another.example'), mail(2), mail('')]
        self.assertEqual(list(mailbox.unique(rows)),[first,rows[2]])

    def test_yandex_eats_alias_receipts_receive_lavka_priority(self):
        rows = [mail(i, 'Кассовый чек', sender='checks@eats.yandex.com') for i in range(6)]
        api = Fixture()
        api._tools = {mailbox._SEARCH:True}
        api._schema = lambda _: _Schema({'type':'object','properties':dict(body_query=STRING,date_from=STRING,
                                             date_to=STRING,limit={'type':'integer'})})
        api._call = lambda _, params: {'items':rows if params['body_query']=='Яндекс Лавка' else []}
        stats = {}
        self.assertEqual(mailbox._focus(api,rows,12,DAY,stats),{r['id']:'Яндекс Лавка' for r in rows})
        self.assertEqual(stats['priority_searches'],1)

    def test_detail_analysis_includes_all_candidates_and_old_selected_texts(self):
        items = [mail(i) for i in range(5001)]
        items.append(mail(6000,day='2011-06-05',text='Оплачено 200 ₽'))
        with patch.object(mailbox,'report',return_value={}) as build:
            mailbox.detailed(items,DAY,{})
        selected = build.call_args.args[0]
        self.assertEqual(len(selected),5002)
        self.assertIn(items[-1],selected)
        stats = build.call_args.kwargs['coverage']
        self.assertEqual(stats['detail_candidates'],5002)
        self.assertFalse(stats['detail_limited'])


class BodyTests(unittest.TestCase):
    def test_second_check_before_read_and_minimal_requested_fields(self):
        api = Fixture(texts={'1':'<p>Оплачено 100 ₽</p><script>лишнее</script>'})
        rows = [mail(1),mail(2,is_read=False),mail(3,sender='name@googlemail.com'),mail(4,sent=True)]
        stats = mailbox.read_selected(api,rows)
        self.assertEqual(api.calls,[(_READ,{'message_id':'1','mark_as_read':False,'peek':True})])
        self.assertEqual(rows[0]['text'],'Оплачено 100 ₽')
        self.assertEqual(stats['body_requests'],1)
        self.assertEqual(stats['bodies'],1)

    def test_hidden_medical_body_is_removed_but_the_message_is_counted(self):
        api = Fixture(texts={'1':'Дата исследования. Результаты анализов пациента'})
        row = mail(1)
        stats = mailbox.read_selected(api,[row])
        self.assertTrue(row['medical'])
        self.assertFalse(row['text'] or row['subject'] or row['sender'])
        self.assertEqual((stats['body_requests'],stats['bodies']), (1,0))
        data = mailbox.assemble([row],DAY,mailbox.detailed([row],DAY,stats),{},True)
        self.assertEqual(data['profile']['received'],1)
        self.assertFalse(data['operations'] or data['sources'] or data['profile']['services'])
        self.assertNotIn('пациента',json.dumps(data,ensure_ascii=False))

    def test_three_consecutive_read_errors_stop_further_reads(self):
        rows = [mail(i) for i in range(7)]
        missing = {str(i):_TextUnavailable('недоступно') for i in (0,1,3,4,5)}
        api = Fixture(texts=missing | {'2':'Недавняя покупка'})
        progress = []
        stats = mailbox.read_selected(api,rows,progress.append)
        self.assertEqual((stats['body_requests'],stats['read_errors'],stats['bodies']),(6,5,1))
        self.assertTrue(stats['reading_stopped'])
        self.assertEqual(len(api.calls),6)
        self.assertTrue(progress and all(type(v) in (bool,int) for state in progress for v in state.values()))
        with self.assertRaises(YandexError):
            mailbox.read_selected(Fixture(texts={'1':YandexError('нет доступа')}),[mail(1)])


class EndToEndTests(unittest.TestCase):
    def test_missing_folder_counts_do_not_create_a_false_progress_total(self):
        api=Fixture(folders=[dict(name='inbox',id=1,messages_count=1),dict(name='shop',id=2)],
                    pages={'1':dict(items=[mail(90201)]),'2':dict(items=[mail(90202)])})
        progress=[]
        result=mailbox.scan(api,today=DAY,progress=progress.append,pause=lambda _:None)
        self.assertTrue(all(p['total_unknown'] and not p['total'] for p in progress))
        self.assertEqual(result['profile']['received'],2)
        self.assertFalse(result['coverage']['partial'])

    def test_unknown_read_status_is_visible_without_reading_or_losing_headers(self):
        items=[mail(90201),mail(90202,is_read=False),mail(90203,is_read='да')]
        del items[0]['is_read']
        items[0]['isRead']=True
        for limit in (None,1,0):
            api=Fixture(folders=[dict(name='inbox',id=1,messages_count=3)],pages={'1':dict(items=items)})
            data=mailbox.scan(api,today=DAY,max_bodies=limit,pause=lambda _:None)
            self.assertFalse(any(name==_READ for name,_ in api.calls))
            self.assertTrue(data['profile']['complete'])
            self.assertEqual(data['coverage'].get('read_status_unknown',0),2 if limit!=0 else 0)
            self.assertEqual(data['coverage']['partial'],limit!=0)

    def test_operator_receipts_with_same_heading_need_independent_evidence(self):
        head='Чек + (1) подарок. ООО «Кех Екоммерц», 150 ₽'
        rows=[mail(90201+i,head,'checks@checks.pofd.ru',day=f'2026-03-0{i+1}',is_read=i<2)
              for i in range(3)]
        api=Fixture(folders=[dict(name='inbox',id=1,messages_count=3)],pages={'1':dict(items=rows)},
                    texts={'90201':{'html':'<div hidden>Чек</div>','text':'1. Доставка 1 шт.\nИтого 150 ₽'},
                           '90202':{'html':'','plain':'Назначение платежа: Продвижение объявления\nИтого 150 ₽'}})
        report=mailbox.scan(api,today=DAY,max_bodies=None,pause=lambda _:None)
        self.assertCountEqual([args['message_id'] for name,args in api.calls if name==_READ],['90201','90202'])
        self.assertEqual(report['coverage']['bodies'],2)
        self.assertCountEqual([op['category'] for op in report['operations']],
                              ['Доставка','Реклама','Платежи на Авито'])
        self.assertFalse(report.get('marketOrders'))
        self.assertEqual(sum(op['amount'] for op in report['operations']),45000)

    def test_unread_header_opt_out_requires_no_message_read(self):
        url='https://post.example/unsubscribe/weekly'
        def scan(link,enabled,target,limit=None):
            items=[mail(90201+i,'Новости недели. Дайджест','news@post.example',is_read=False,
                        headers={'List-Unsubscribe':'<'+target+'>'}) for i in range(3)]
            items.append(mail(90210,'Заказ № 312 оплачен','news@post.example',is_read=False,
                              headers={'List-Unsubscribe':'<https://post.example/unsubscribe/private>'}))
            api=Fixture(folders=[dict(name='inbox',id=1,messages_count=len(items))],pages={'1':dict(items=items)})
            result=mailbox.scan(api,today=DAY,max_bodies=limit,link=link,unsubscribe=enabled,pause=lambda _:None)
            self.assertNotIn(_READ,[name for name,args in api.calls])
            self.assertEqual(result['profile']['unread'],4)
            self.assertNotIn('private',json.dumps(result))
            return result
        report=scan(True,True,url)
        self.assertEqual(report.get('optOut'),{report['lists'][0]['id']:url})
        self.assertEqual(report['coverage']['body_requests'],0)
        self.assertEqual(report['coverage']['newsletter_headers'],1)
        self.assertEqual(json.dumps(report).count(url),1)
        for args in ((False,True,url),(True,False,url),(True,True,url,0),(True,True,'https://other.example/unsubscribe')):
            result=scan(*args)
            self.assertNotIn('optOut',result)
            self.assertNotIn('/unsubscribe/',json.dumps(result))

    def test_header_does_not_cross_duplicate_ids_or_trigger_body_read(self):
        items=[mail(90201+i,'Новости недели. Дайджест','news@post.example') for i in range(3)]
        items.append(mail(90201,'Новости недели. Дайджест','alerts@post.example',
                          list_unsubscribe='<https://post.example/unsubscribe/other>'))
        items[1]['message_headers']=[{'name':'List-Unsubscribe','value':'<https://post.example/unsubscribe/right>'}]
        api=Fixture(folders=[dict(name='inbox',id=1,messages_count=4)],pages={'1':dict(items=items)})
        result=mailbox.scan(api,today=DAY,max_bodies=None,link=True,unsubscribe=True,pause=lambda _:None)
        self.assertNotIn(_READ,[name for name,args in api.calls])
        self.assertEqual(result['optOut'],{result['lists'][0]['id']:'https://post.example/unsubscribe/right'})
        self.assertNotIn('/unsubscribe/other',json.dumps(result))

    def test_priority_search_only_if_it_can_change_selection(self):
        class SearchFixture(Fixture):
            _tools={mailbox._SEARCH:True}
            def _schema(self,name):
                if name==mailbox._SEARCH:
                    return _Schema({'type':'object','properties':dict(body_query=STRING,date_from=STRING,
                                   date_to=STRING,limit={'type':'integer'})})
                return super()._schema(name)
            def _call(self,name,args):
                if name==mailbox._SEARCH:
                    self.calls.append((name,args))
                    return {'items':items[-1:] if args['body_query']=='Яндекс Лавка' else []}
                return super()._call(name,args)
        items=[mail(10000+i,'Кассовый чек','checks@eats.yandex.com') for i in range(32)]
        for limit in (120,40,15):
            with self.subTest(limit=limit):
                api=SearchFixture(folders=[dict(name='inbox',id=1,messages_count=len(items))],
                    pages={'1':dict(items=items)},texts={r['id']:'Итого 455 ₽' for r in items})
                result=mailbox.scan(api,today=DAY,max_bodies=limit,link=True,pause=lambda _:None)
                calls=[args['message_id'] for name,args in api.calls if name==_READ]
                self.assertEqual(len(calls),len(set(calls)))
                self.assertEqual(result['coverage']['body_requests'],len(calls))
                if limit==15:
                    self.assertEqual(len(calls),12)
                    self.assertIn(items[-1]['id'],calls)
                    self.assertTrue(any(name==mailbox._SEARCH for name,_ in api.calls))
                else:
                    self.assertEqual(set(calls),{r['id'] for r in items})
                    self.assertEqual(len(api.calls),2+len(items))

    def test_reuse_read_newsletter_without_extra_request_or_raw_content(self):
        items=[mail(10000+i,'Ваш абонемент','news@theinformation.com',day=f'2026-12-1{i}') for i in range(3)]
        url='https://theinformation.com/unsubscribe/test'
        for body in ('[Unsubscribe]('+url+')','Без ссылки'):
            with self.subTest(body=body):
                api=Fixture(folders=[dict(name='inbox',id=1,messages_count=3)],pages={'1':dict(items=items)},
                            texts={r['id']:body+'\nPRIVATE_BODY_SENTINEL' for r in items})
                data=mailbox.scan(api,today=DAY,max_bodies=5,link=True,pause=lambda _:None)
                self.assertEqual([args['message_id'] for name,args in api.calls if name==_READ],
                                 ['10002','10001','10000'])
                self.assertEqual(data['coverage']['body_requests'],3)
                self.assertEqual(data['coverage']['newsletters_checked'],1)
                self.assertEqual(list(data.get('optOut',{}).values()),[url] if url in body else [])
                self.assertNotIn('PRIVATE_BODY_SENTINEL',json.dumps(data,ensure_ascii=False))

    def fixture(self):
        items = [mail('a','Скидка 10%',day='2026-08-03'),mail('b','Скидка 20%'),
                 mail('payment'), mail('unread',is_read=False),
                 mail('private','Встреча в пятницу','name@googlemail.com'), mail('medical','Клиника')]
        return Fixture(
            folders=[{'name':'inbox','id':1,'messages_count':6,'unread_messages_count':1},
                     {'name':'sent','id':2,'messages_count':1},
                     {'name':'spam','id':3,'messages_count':300}],
            pages={'2':{'items':[mail('sent-key','Личное письмо','name@example.org',
                                     sent_at='2026-10-12T10:00:00+03:00')]},
                   '1':{'items':items[:2],'next_cursor':'next-A'},
                   'next-A':{'items':items[2:]}},
            texts={'payment':'Итого 3 240,50 ₽. ФН 123456, ФД 312, ФП 3199. Секретная строка.'},
        )

    def test_optional_template_audit_is_local_and_separate_from_report(self):
        counts = []
        a, b = self.fixture(), self.fixture()
        with patch.object(mailbox.time,'sleep'):
            baseline = mailbox.scan(a,today=DAY)
            report = mailbox.scan(b,today=DAY,template_counts=counts)
        self.assertEqual(a.calls,b.calls)
        self.assertEqual(baseline,report)
        self.assertEqual(sum(r['candidates'] for r in counts), 2)
        self.assertEqual(sum(r['bodies'] for r in counts), 0)

    def test_general_statistics_and_detail_have_independent_coverage(self):
        api = self.fixture()
        progress = []
        res = mailbox.scan(api,today=DAY,max_bodies=2,progress=progress.append)
        p = res['profile']
        self.assertEqual(p['totals'],dict(incoming=6,outgoing=1,unread=1,folders=2))
        self.assertEqual((p['received'],p['sent'],p['last_sent']),(6,1,'2026-10-12'))
        self.assertTrue(p['complete'])
        self.assertEqual((p['list_count'],p['list_messages']),(1,2))
        self.assertEqual([args['message_id'] for name,args in api.calls if name==_READ],['payment'])
        self.assertEqual(res['coverage']['bodies'],1)
        self.assertEqual(res['operations'][0]['amount'],324050)
        self.assertEqual(len(res['lists']),1)
        stream = res['lists'][0]
        self.assertEqual((stream['templates'],stream['protected']), (1,2))
        self.assertEqual((stream['recent'],stream['previous']), (1,0))
        self.assertEqual(len(stream['daily']),30)
        self.assertEqual(stream['daily'][-1],1)
        self.assertEqual(res['coverage']['stream_days'],30)
        self.assertEqual(len(stream['sources']),2)
        self.assertTrue(all(k in res['sources'] for k in stream['sources']))
        packed = json.dumps(res,ensure_ascii=False)
        for forbidden in ('Секретная строка','name@googlemail.com','Личное письмо','Клиника','sent-key'):
            self.assertNotIn(forbidden,packed)
        self.assertTrue(progress and all(type(v) in (bool,int) for state in progress for v in state.values()))

    def test_html_keeps_letter_links_but_skips_unsubscribe_lookups(self):
        api = self.fixture()
        with patch('mail_lens.unsubscribe.enrich') as enrich, patch('mail_lens.mailbox.time.sleep'):
            result = mailbox.scan(api, today=DAY, max_bodies=120, link=True, unsubscribe=False)
        enrich.assert_not_called()
        self.assertIn('mailLinks', result)
        self.assertNotIn('optOut', result)
        self.assertEqual([args['message_id'] for action,args in api.calls if action==_READ], ['payment'])

    def test_no_body_requests_by_default(self):
        api = self.fixture()
        result = mailbox.scan(api,today=DAY)
        self.assertEqual(result['profile']['received'],6)
        self.assertFalse(any(name == _READ for name,_ in api.calls))
        self.assertFalse(result['coverage']['bodies'])

    def test_page_without_new_ids_stops_and_does_not_count_twice(self):
        api = self.fixture()
        api.pages['next-A'] = {'items':api.pages['1']['items'],'next_cursor':'next-B'}
        result = mailbox.scan(api,today=DAY)
        self.assertEqual(result['profile']['received'],2)
        self.assertEqual(sum(result['profile']['yearActivity']['daily']),2)
        self.assertFalse(result['profile']['complete'])
        self.assertTrue(result['coverage']['partial'])

    def test_disagreement_with_folder_totals_is_visible(self):
        api = self.fixture()
        api.folders[0]['messages_count'] = 7
        result = mailbox.scan(api,today=DAY)
        self.assertEqual(result['profile']['totals']['incoming'],7)
        self.assertEqual(result['profile']['received'],6)
        self.assertFalse(result['profile']['complete'])


if __name__ == '__main__':
    unittest.main()
