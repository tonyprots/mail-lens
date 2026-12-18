"""Полный проход от списка папок до данных автономной сводки. Только синтетика."""
import json
import unittest
from unittest.mock import patch

from mail_lens import mailbox, standalone
from mail_lens.yandex import _FOLDERS, _LIST, _READ, _Schema


DAY='2026-12-15'
OLD='2014-02-11'


def header(mid,day=DAY,subject='Отчёт о поездке',sender='rides@rolling.example',read=True):
    return dict(id=str(mid),date=day,sender=sender,subject=subject,is_read=read)


def ride(number):
    return f'Каршеринг. Аренда № {number}. Пробег 9 км. Длительность 30 мин. Итого 540 ₽'


class Inbox:
    """Каждый запрос текста обязан сохранять статус прочтения и входить в белый список."""
    def __init__(self,rows,allowed):
        self.rows=rows
        self.allowed=allowed
        self.read=[]

    def _schema(self,name):
        text={'type':'string'}
        flag={'type':'boolean'}
        props={
            _FOLDERS:{},
            _LIST:dict(folder_id=text,min_received_at=text,max_received_at=text,cursor=text,
                       limit={'type':'integer','maximum':80}),
            _READ:dict(message_id=text,mark_as_read=flag,peek=flag),
        }
        return _Schema({'type':'object','properties':props[name]})

    def _call(self,name,args):
        if name==_FOLDERS:
            count=len({row['id'] for row in self.rows})
            return {'items':[dict(name='inbox',id=1,messages_count=count)]}
        if name==_LIST:
            start=int(args.get('cursor','0'))
            end=start+80
            page={'items':self.rows[start:end]}
            if end<len(self.rows):page['next_cursor']=str(end)
            return page
        if name!=_READ or args.get('mark_as_read') is not False or args.get('peek') is not True:
            raise AssertionError('Для чтения нужна защита от изменения статуса.')
        mid=args['message_id']
        self.read.append(mid)
        return {'message_id':mid,'body':self.allowed[mid]}

    def scan(self,limit):
        result=mailbox.scan(self,today=DAY,max_bodies=limit,link=True,pause=lambda _:None)
        return standalone.snapshot(result)


class FullScanTests(unittest.TestCase):
    def test_year_before_history_without_repeating_reads_or_changing_the_final_report(self):
        rows = [header(77010, OLD), header(77011), header(77012, '2024-06-02'),
                header(77013, '2025-11-30', 'Ваш билет на поезд', 'notice@rzd.ru'),
                header(77014, OLD, 'Отмена бронирования', 'notice@booking.com'),
                header(77015, '2025-03-26', 'Кассовый чек', 'kassa@ofd.ru'),
                header(77016, OLD, 'Подписка продлена', 'billing@shop.example')]
        texts = {r['id']:ride(r['id']) for r in rows}
        expected = Inbox(rows,texts).scan(None)
        api = Inbox(rows,texts)
        shown, ticks = [], []
        def display(report):
            shown.append((api.read.copy(),standalone.year_snapshot(report)))
            report['cityRides'].clear()
        answer = mailbox.scan(api,today=DAY,max_bodies=None,link=True,pause=lambda _:None,
                              year_preview=display,progress=ticks.append)
        (before, year), = shown
        self.assertCountEqual(before, ['77011','77013','77014','77015','77016'])
        self.assertEqual(api.read[len(before):], ['77012','77010'])
        self.assertTrue(year['coverage']['year_preview'])
        self.assertFalse({'mailLinks','optOut','optOutReview'} & year.keys())
        self.assertTrue(all(not s['subject'] for s in year['sources'].values()))
        self.assertEqual(year['profile']['months'],expected['profile']['months'])
        self.assertEqual([r['date'] for r in year['cityRides']], [DAY])
        self.assertEqual(standalone.snapshot(answer),expected)
        self.assertEqual([(t['reading_history'],t['stage_processed'],t['stage_planned'])
                          for t in ticks if 'stage_planned' in t],
                         [(False,n,5) for n in range(5)]+[(True,n,2) for n in range(2)])
        self.assertEqual(answer['coverage']['body_processed'],len(rows))

    def test_missing_year_or_failed_reads_do_not_open_a_partial_story(self):
        for days, limit, content in [([DAY],None,'ok'), ([OLD,OLD],None,'ok'),
                                     ([DAY,OLD],1,'ok'), ([DAY,OLD],None,{'unexpected':True})]:
            with self.subTest(days=days,limit=limit):
                rows = [header(78000+i,d) for i,d in enumerate(days)]
                api = Inbox(rows,{r['id']:content for r in rows})
                shown = []
                mailbox.scan(api,today=DAY,max_bodies=limit,pause=lambda _:None,year_preview=shown.append)
                self.assertFalse(shown)

    def test_failed_display_cannot_abort_history(self):
        calls = []
        def display(report):
            calls.append(True)
            raise OSError('synthetic')
        api = Inbox([header(78501),header(78502,OLD)],{'78501':ride(1),'78502':ride(2)})
        result = mailbox.scan(api,today=DAY,max_bodies=None,pause=lambda _:None,year_preview=display)
        self.assertEqual(calls,[True])
        self.assertEqual(api.read,['78501','78502'])
        self.assertFalse(result['coverage']['partial'])
        self.assertNotIn('synthetic',str(result))

    def test_one_missing_cancellation_blocks_early_stories_but_not_the_rest_of_the_scan(self):
        sender = 'notice@airfrance.com'
        rows = [header(78111,subject='Your flight ticket. Booking reference: JKL271',sender=sender),
                header(78112,subject='Оповещение об отмене',sender=sender),
                header(78113),header(78114,OLD)]
        for unavailable in (None, {'unexpected':True}, '  '):
            shown = []
            api = Inbox(rows,{'78111':'LHR → CDG\nDeparture: 8 May 2026 19:45',
                              '78112':unavailable,'78113':ride(401),'78114':ride(402)})
            result = mailbox.scan(api,today=DAY,max_bodies=None,pause=lambda _:None,year_preview=shown.append)
            self.assertFalse(shown)
            self.assertEqual(api.read[-1],'78114')
            self.assertEqual(result['coverage']['body_processed'],4)

    def test_incomplete_folder_without_cursor_cannot_produce_a_final_report(self):
        from mail_lens.completion import pause_reason
        class Cut(Inbox):
            def _call(self,name,args):
                result=super()._call(name,args)
                if name==_LIST:
                    result.pop('next_cursor',None)
                    result['has_more']=True
                return result
        rows=[header(70000+i) for i in range(81)]
        api=Cut(rows,{r['id']:ride(r['id']) for r in rows})
        c=api.scan(None)['coverage']
        self.assertEqual(pause_reason(c),'headers_missing')
        self.assertFalse(api.read)

    def test_outage_resumes_at_same_cursor_and_shares_recovery_budget(self):
        from mail_lens.yandex import TemporaryError
        pages=[]
        waits=[]
        class Offline(Inbox):
            def _call(self,name,args):
                if name==_LIST:
                    cursor=args.get('cursor')
                    pages.append(cursor)
                    if cursor and pages.count(cursor)<=4:
                        raise TemporaryError()
                return super()._call(name,args)
        rows=[header(71000+i) for i in range(161)]
        api=Offline(rows,{})
        c=mailbox.scan(api,today=DAY,max_bodies=None,pause=waits.append)['coverage']
        self.assertEqual(pages,[None]+['80']*5+['160']*4)
        self.assertEqual([v for v in waits if v>5],[15,45,120])
        self.assertTrue(c['connection_failed'] and c['interrupted'])
        self.assertEqual(c['headers_unique'],160)
        self.assertFalse(api.read)

    def test_repeated_page_cannot_be_mistaken_for_a_complete_scan(self):
        from mail_lens.completion import pause_reason
        page=[header(71100+i) for i in range(80)]
        api=Inbox(page+page+[header(72000)],{r['id']:ride(r['id']) for r in page})
        usage=api.scan(None)['coverage']
        self.assertEqual(pause_reason(usage),'headers_stopped')
        self.assertFalse(api.read)

    def test_header_selection_overlaps_the_next_page_but_never_reads_early(self):
        from threading import Event
        from mail_lens.yandex import TemporaryError
        classified=Event()
        second=Event()
        original=mailbox._category
        def category(row,address):
            classified.set()
            self.assertTrue(second.wait(2))
            return original(row,address)
        class TwoPages(Inbox):
            def _call(self,name,args):
                if name==_LIST and args.get('cursor'):
                    second.set()
                    self.test.assertTrue(classified.wait(2))
                    self.test.assertFalse(self.read)
                    raise TemporaryError()
                return super()._call(name,args)
        rows=[header(62000+i) for i in range(81)]
        api=TwoPages(rows,{})
        api.test=self
        with patch.object(mailbox,'_category',category):
            data=api.scan(None)
        self.assertTrue(data['coverage']['interrupted'])
        self.assertEqual(data['coverage']['body_planned'],80)
        self.assertEqual(data['coverage']['headers_unique'],80)
        self.assertFalse(api.read)

    def test_full_scan_counts_response_time_against_request_spacing(self):
        now=0.
        started=[]
        durations=iter([.45,.7,.4,.8,.2])
        def wait(seconds):
            nonlocal now
            now+=seconds
        class Delayed(Inbox):
            def _call(self,name,args):
                started.append(round(now,3))
                wait(next(durations))
                return super()._call(name,args)
        rows=[header(i) for i in range(61000,61003)]
        api=Delayed(rows,{r['id']:ride(r['id']) for r in rows})
        with patch.object(mailbox.time,'monotonic',side_effect=lambda:now):
            data=mailbox.scan(api,today=DAY,max_bodies=None,pause=wait)
        self.assertEqual(started,[0,.65,1.35,2.,2.8])
        self.assertEqual(data['coverage']['bodies'],3)

    def test_recurring_ride_reports_advance_alongside_receipts_without_delaying_tickets(self):
        rides=[header(41000+i,sender='sample+taxi@taxi.yandex.ru') for i in range(4)]
        receipts=[header(42000+i,OLD,'Кассовый чек '+word,'kassa@ofd.ru')
                  for i,word in enumerate('альфа бета гамма дельта йота сигма омега каппа тета дзета'.split())]
        tickets=[header(43000,DAY,'Ваш билет на поезд','notice@rzd.ru'),
                 header(43001,OLD,'Отмена бронирования','notice@booking.com')]
        rows=receipts+rides+tickets
        texts={r['id']:'Документ' for r in rows}
        for i,row in enumerate(rides):
            texts[row['id']]=(f'От 0{i}:05 до 0{i}:25. Стоимость 710 ₽. Тариф Эконом. '
                             'Дата 15 декабря 2026 года. Время в пути 20 мин.')
        api=Inbox(rows,texts)
        data=api.scan(None)
        self.assertEqual(api.read[:2],['43001','43000'])
        self.assertCountEqual(api.read,texts)
        self.assertIn('41001',api.read[:8])
        self.assertTrue(any(r['id'] in api.read[:5] for r in receipts))
        self.assertCountEqual([(t['hour'],t['type']) for t in data['taxiRides']],[(i,'Эконом') for i in range(4)])
        self.assertNotIn('41001',[r['id'] for r in mailbox.shortlist(rows,8)])

    def test_full_scan_reads_recent_repeat_tickets_before_old_unique_templates(self):
        rows = [header(32001, DAY, 'Ваш билет на поезд', 'notice@rzd.ru'),
                header(32002, '2026-12-10', 'Ваш билет на поезд', 'notice@rzd.ru'),
                header(32003, OLD, 'Маршрутная квитанция', 'notice@airfrance.com'),
                header(32004, OLD, 'Отмена бронирования', 'notice@booking.com')]
        api = Inbox(rows, {row['id']: 'Документ' for row in rows})
        api.scan(None)
        self.assertEqual(api.read, ['32004', '32001', '32002', '32003'])
        self.assertEqual([row['id'] for row in mailbox.shortlist(rows, 3)],
                         ['32004', '32001', '32003'])

    def test_selection_counts_headers_including_excluded_messages(self):
        rows=[header(i,sender='person@gmail.example') for i in range(31001,32002)]
        progress=[]
        mailbox.scan(Inbox(rows,{}),today=DAY,max_bodies=0,progress=progress.append,pause=lambda _:None)
        ticks=[(s['selection_processed'],s['selection_total']) for s in progress if 'selection_processed' in s]
        self.assertGreater(len(ticks),2)
        self.assertEqual(ticks[0],(0,len(rows)))
        self.assertEqual(ticks[-1],(len(rows),len(rows)))
        self.assertEqual(ticks,sorted(set(ticks)))

    def test_one_unfamiliar_body_does_not_stop_the_rest_or_pollute_the_report(self):
        rows=[header(i) for i in range(31001,31005)]
        inbox=Inbox(rows,{'31001':ride(87001),'31002':{'unknown':'UNTRUSTED_DATA'},
                          '31003':ride(87003),'31004':ride(87004)})
        data=inbox.scan(None)
        self.assertEqual(len(inbox.read),4)
        self.assertEqual(len(data['cityRides']),3)
        self.assertNotIn('UNTRUSTED_DATA',str(data))
        c=data['coverage']
        self.assertEqual((c['body_processed'],c['read_errors'],c['schema_skipped']),(4,1,1))
        self.assertTrue(c['partial'] and c['schema_at_body_shape'])
        self.assertFalse(c['reading_stopped'])

    def test_repeated_unknown_shapes_stop_before_wasting_quota(self):
        rows=[header(i) for i in range(31001,31005)]
        inbox=Inbox(rows,{r['id']:{'unexpected':True} for r in rows})
        c=inbox.scan(None)['coverage']
        self.assertEqual(len(inbox.read),3)
        self.assertTrue(c['reading_stopped'] and c['schema_failed'])
        self.assertEqual(c['schema_skipped'],3)

    def test_text_parts_are_not_separate_messages_or_a_reason_to_accept_partial_text(self):
        rows=[header(i) for i in (31001,31002)]
        for parts in (['a','b'],[{'type':'text','text':'a'},{'type':'text','text':'b'}]):
            inbox=Inbox(rows,{'31001':parts,'31002':ride(81002)})
            c=inbox.scan(None)['coverage']
            self.assertEqual(inbox.read,['31001','31002'])
            self.assertFalse(c['reading_stopped'])
            self.assertTrue(c['partial'])
            self.assertEqual((c['bodies'],c['schema_skipped']),(1,1))
        for parts in (['a',{'id':31002,'text':'b'}], [{'id':31001},{'id':31002}]):
            inbox=Inbox(rows,{'31001':parts,'31002':ride(81002)})
            c=inbox.scan(None)['coverage']
            self.assertTrue(c['reading_stopped'] and c['schema_at_identity'])
            self.assertEqual(inbox.read,['31001'])

    def test_multiple_read_items_are_discarded_without_losing_the_queue(self):
        rows=[header(i) for i in range(31001,31007)]
        ambiguous={'items':[{'text':'PRIVATE_A'},{'text':'PRIVATE_B'}]}
        inbox=Inbox(rows,{r['id']:ambiguous for r in rows})
        c=inbox.scan(None)['coverage']
        self.assertEqual((len(inbox.read),c['body_processed'],c['schema_skipped']),(3,3,3))
        self.assertTrue(c['reading_stopped'] and c['schema_failed'])
        inbox=Inbox(rows,{r['id']:ride(81001) if i in (2,5) else ambiguous for i,r in enumerate(rows)})
        data=inbox.scan(None)
        c=data['coverage']
        self.assertEqual((c['body_processed'],c['schema_skipped'],c['bodies']),(6,4,2))
        self.assertFalse(c['reading_stopped'])
        self.assertTrue(c['partial'] and c['schema_reason_items_multiple'])
        self.assertNotIn('PRIVATE',json.dumps(data))

    def test_multiple_items_cannot_hide_bad_identity_status_access_or_quota(self):
        rows=[header(i) for i in (31001,31002)]
        for value,flag in [({'id':'31002'},'schema_reason_id_conflict'),
                           ({'metadata':{'mail_id':None}},'schema_reason_id_invalid'),
                           ({'seen':False},'schema_reason_status_conflict'),
                           ({'code':403},'access_denied'),({'result':{'status':429}},'rate_limited')]:
            with self.subTest(value=value):
                inbox=Inbox(rows,{'31001':{'items':[{'text':'first'},value]},'31002':ride(81002)})
                c=inbox.scan(None)['coverage']
                self.assertEqual(inbox.read,['31001'])
                self.assertTrue(c['reading_stopped'] and c[flag])
                self.assertNotIn('schema_skipped',c)

    def test_a_wrong_message_id_remains_fatal(self):
        rows=[header(i) for i in (31001,31002)]
        inbox=Inbox(rows,{'31001':{'id':31002,'text':ride(81001)},'31002':ride(81002)})
        c=inbox.scan(None)['coverage']
        self.assertEqual(len(inbox.read),1)
        self.assertTrue(c['reading_stopped'] and c['schema_failed'] and c['schema_at_identity'])

    def test_header_progress_counts_unique_ids_and_preserves_folder_snapshot(self):
        class ChangingInbox(Inbox):
            def _call(self,name,args):
                if name==_FOLDERS:
                    return {'items':[dict(name='inbox',id=1,messages_count=estimate)]}
                return super()._call(name,args)
        rows=[header(i) for i in range(31000,31082)]
        rows.insert(80,rows[79].copy())
        for estimate,partial in ((81,False),(82,False),(83,True)):
            with self.subTest(estimate=estimate):
                progress=[]
                report=mailbox.scan(ChangingInbox(rows,{}),today=DAY,max_bodies=0,
                                    progress=progress.append,pause=lambda _:None)
                usage=report['coverage']
                self.assertEqual((usage['examined'],usage['headers_unique'],usage['total']),(83,82,estimate))
                self.assertIn((80,80),[(s['examined'],s['headers_unique']) for s in progress])
                self.assertEqual(progress[-1]['headers_unique'],82)
                self.assertEqual(usage['partial'],partial)
                self.assertEqual(report['profile']['complete'],estimate==82)
                if estimate==81:self.assertTrue(usage['header_count_changed'])
        estimate=81
        # Пропуск записи с некорректной датой не исчезает из-за роста числа писем.
        bad=header(32000,day='invalid')
        self.assertTrue(ChangingInbox(rows+[bad],{}).scan(0)['coverage']['partial'])

    def test_confirmed_seats_are_read_only_for_airlines_and_trip_com(self):
        rows=[header(26001,subject='Места подтверждены',sender='updates@trip.com'),
              header(26002,subject='МЕСТА ПОДТВЕРЖДЕНЫ!',sender='booking@notice.trip.com'),
              header(26003,subject='Места подтверждены.',sender='info@airfrance.com'),
              header(26004,subject='Места подтверждены',sender='notice@trip.com.example'),
              header(26005,subject='Места подтверждены',sender='updates@trip.com',read=False),
              header(26006,subject='Re: Места подтверждены',sender='info@airfrance.com'),
              header(26007,subject='Места подтверждены',sender='updates@booking.com')]
        api=Inbox(rows,{row['id']:'Подтверждение выбора места' for row in rows[:3]})
        api.scan(None)
        self.assertCountEqual(api.read,['26001','26002','26003'])
        self.assertEqual([mailbox.category(row) for row in rows[:3]],['trips']*3)

    def test_generic_cancellation_notice_precedes_flight_and_uses_verified_text(self):
        sender='notice@airfrance.com'
        rows=[header(20001,subject='Your flight ticket. Booking reference: FIK772',sender=sender),
              header(20002,subject='Оповещение об отмене',sender=sender),
              header(20003,subject='Бесплатная отмена',sender=sender),
              header(20004,subject='Отмена вашего путешествия',sender=sender,read=False),
              header(20005,subject='Оповещение об отмене',sender='friend@example.org'),
              header(20006,subject='Условия отмены',sender=sender),
              header(20007,subject='Re: Оповещение об отмене',sender=sender),
              header(20008,subject='Отмена. Код подтверждения 625413',sender=sender)]
        api=Inbox(rows,{'20001':'LHR → CDG\nDeparture: 8 May 2026 19:45',
                        '20002':'Your flight was cancelled. Booking reference: FIK772'})
        data=api.scan(None)
        self.assertEqual(api.read,['20002','20001'])
        event,=data['events']
        self.assertEqual(event['status'],'cancelled')
        self.assertEqual(len(event['sources']),2)
        self.assertFalse(data['trips'])

    def test_cancellation_prioritizes_matching_order_and_keeps_completed_free_cancellation(self):
        rows=[header(21001,subject='Ваш билет на поезд. Заказ №76544',sender='notice@rzd.ru'),
              header(21002,subject='Маршрутная квитанция. Заказ №76543',sender='notice@rzd.ru'),
              header(21003,subject='Отмена заказа №76543',sender='notice@rzd.ru'),
              header(21004,subject='Ваш билет на поезд. Заказ №76543',sender='notice@tutu.ru')]
        self.assertEqual([r['id'] for r in mailbox.shortlist(rows,2)],['21003','21002'])
        for subject in ('Ваша бронь отменена бесплатно','Подтверждение проживания. Бронь №99999',
                        'Отмена бронирования №99999','Подтверждение заказа №76543',
                        'Подтверждение. Билет во вложении'):
            with self.subTest(subject=subject):
                row=header(21005,subject=subject,sender='notice@booking.com')
                self.assertEqual(mailbox.category(row),'trips')
        self.assertEqual(mailbox.category(header(21006,subject='Ваши билеты. Заказ №76543',
                                                 sender='tickets@afisha.yandex.ru')),'film')

    def test_local_refinement_receives_only_read_candidates_without_medical_messages(self):
        rows=[header(22001),header(22002,read=False),header(22003),header(22004,subject='Re: Отчёт о поездке')]
        api=Inbox(rows,{'22001':ride(22001),'22003':'Результаты анализов крови'})
        seen=[]
        def refine(eligible):
            seen.extend(r['id'] for r in eligible)
            eligible[0]['text']=ride(22001).replace('9 км','15 км')
            eligible[0]['_supplemented']=True
        data=mailbox.scan(api,today=DAY,max_bodies=None,refine_rows=refine,pause=lambda _:None)
        self.assertEqual(seen,['22001'])
        self.assertEqual(data['coverage']['supplemented_messages'],1)
        self.assertEqual(data['cityRides'][0]['meters'],15000)
        mailbox.scan(api,today=DAY,max_bodies=0,refine_rows=refine,pause=lambda _:None)
        self.assertEqual(seen,['22001'])

    def test_extra_checks_cannot_discard_the_scan_or_return_raw_errors(self):
        for stage in ('recover_rows','discover'):
            api=Inbox([header(80000,sender='notify@taxi.yandex.ru')],
                      {'80000':'Время в пути 23 мин. Расстояние 9 км'})
            with self.subTest(stage=stage),patch('mail_lens.template_checks.'+stage,
                                                  side_effect=ValueError('PRIVATE_MARKER')):
                hints=set()
                data=mailbox.scan(api,today=DAY,max_bodies=None,template_hints=hints,pause=lambda _:None)
                self.assertEqual(api.read,['80000'])
                self.assertTrue(data['coverage']['template_check_failed'])
                self.assertEqual(data['taxiRides'][0]['minutes'],23)
                self.assertNotIn('PRIVATE_MARKER',json.dumps(data))
                self.assertFalse(hints)

    def test_column_rules_work_in_one_pass_even_without_an_agent(self):
        body='Длительность поездки | Расстояние\n{} мин | 9,5 км'
        rows=[header(45000+i,sender='notify@taxi.yandex.ru') for i in range(10)]
        bodies={r['id']:body.format(i+15) for i,r in enumerate(rows)}
        bodies['45000']=('<table><tr><th>Расстояние</th><th>Время в пути</th></tr>'
                         '<tr><td>9,5 км</td><td>15 мин</td></tr></table>')
        api=Inbox(rows,bodies)
        hints=set()
        counts=[]
        report=mailbox.scan(api,today=DAY,max_bodies=None,link=True,pause=lambda _:None,
                            template_hints=hints,template_counts=counts)
        self.assertCountEqual(api.read,bodies)
        self.assertEqual(hints,{'taxi-ru+columns'})
        self.assertEqual(counts[0]['taxi_with_time'],10)
        self.assertEqual(counts[0]['taxi_with_distance'],10)
        result=standalone.snapshot(report)
        self.assertEqual(sorted(r['minutes'] for r in result['taxiRides']),list(range(15,25)))
        self.assertTrue(all(r['meters']==9500 for r in result['taxiRides']))
        self.assertNotIn('taxi-ru',json.dumps(result))
        self.assertEqual(result,Inbox(rows,bodies).scan(None))

    def test_a_missing_body_is_not_a_new_format(self):
        rows=[header(46000+i,sender='notify@taxi.yandex.ru',read=i==0) for i in range(3)]
        api=Inbox(rows,{'46000':'Время в пути 20 мин. Расстояние 8 км'})
        hints=set()
        mailbox.scan(api,today=DAY,max_bodies=None,template_hints=hints,pause=lambda _:None)
        self.assertFalse(hints)
        self.assertEqual(api.read,['46000'])

    def test_ride_table_with_footer_and_duration_clock(self):
        rows=[header(47000+i,sender='notify@taxi.yandex.ru') for i in range(3)]
        table='Длительность поездки | Расстояние\n00:23 | 9,5 км\n'
        bodies={'47000':table,'47001':table+'Скидка на следующую поездку','47002':table+'Условия возврата'}
        hints=set()
        report=mailbox.scan(Inbox(rows,bodies),today=DAY,max_bodies=None,template_hints=hints,pause=lambda _:None)
        self.assertEqual([(t['minutes'],t['meters']) for t in report['taxiRides']],[(23,9500)]*3)
        self.assertEqual(hints,{'taxi-ru+columns+clock'})

    def test_taxi_links_are_not_a_measure_of_field_coverage(self):
        rows=[header(30000+i,sender='notify@taxi.yandex.ru',read=i<5) for i in range(157)]
        bodies={r['id']:'Время в пути 23 мин. Расстояние 12 км' for r in rows[:5]}
        api=Inbox(rows,bodies)
        counts=[]
        result=mailbox.scan(api,today=DAY,max_bodies=None,link=True,template_counts=counts,pause=lambda _:None)
        self.assertCountEqual(api.read,bodies)
        self.assertEqual(len(result['taxiRides']),157)
        row,=counts
        self.assertEqual((row['linked'],row['bodies'],row['unlinked']),(157,5,0))
        self.assertEqual((row['taxi_reports'],row['taxi_with_time'],row['taxi_with_distance']),(157,5,5))
        self.assertEqual((row['taxi_missing_time_with_text'],row['taxi_missing_distance_with_text']),(0,0))

    def test_all_eligible_years_and_repeated_templates_survive_the_snapshot(self):
        rows=[header(i,DAY if i<10500 else OLD) for i in range(10000,10503)]
        bodies={r['id']:ride(r['id']) for r in rows}
        # Повтор того же заголовка на следующей странице и отдельное уведомление
        # о той же аренде. Первое не требует чтения, второе не добавляет поездку.
        rows.insert(80,rows[79].copy())
        rows.append(header(11000,OLD))
        bodies['11000']=bodies['10502']
        rows.extend([header(11001,read=False),header(11002,read=None),
                     header(11003,subject='Кассовый чек из клиники'),
                     header(11004,sender='billing@invitro.ru'),
                     header(11005,sender='friend@fixture.gmail.com'),
                     header(11006,subject='Кассовый чек',sender='billing@unknown.example')])
        bodies['11006']='Результаты анализов. PRIVATE_BODY_SENTINEL'
        api=Inbox(rows,bodies)
        result=api.scan(None)
        self.assertCountEqual(api.read,bodies.keys())
        self.assertEqual(result['coverage']['body_requests'],len(bodies))
        self.assertTrue(result['coverage']['unlimited'])
        self.assertTrue(result['coverage']['partial'])
        self.assertEqual(result['coverage']['read_status_unknown'],1)
        self.assertTrue(result['profile']['complete'])
        self.assertEqual(result['profile']['received'],len(rows)-1)
        self.assertEqual(len(result['cityRides']),503)
        self.assertEqual(sum(r['date']==OLD for r in result['cityRides']),3)
        self.assertEqual(sum(r['date']==DAY for r in result['cityRides']),500)
        self.assertTrue(all(r['mode']=='car' and r['amount']==54000 for r in result['cityRides']))
        self.assertFalse(result['documents'] or result['operations'])
        self.assertNotIn('11006',result['mailLinks'].values())
        self.assertNotIn('PRIVATE_BODY_SENTINEL',json.dumps(result))

    def test_more_than_sixty_lists_use_one_read_issue_each(self):
        rows=[]
        allowed={}
        urls=set()
        for i in range(65):
            domain=f'digest{i}.example'
            sender='news@'+domain
            url=f'https://{domain}/unsubscribe/example'
            urls.add(url)
            mid=20000+3*i
            for offset,day in enumerate([DAY,'2026-12-14','2026-12-13']):
                rows.append(header(mid+offset,day,'Дайджест недели',sender,read=offset!=0))
            allowed[str(mid+1)]=f'[Отписаться]({url})'
        api=Inbox(rows,allowed)
        result=api.scan(None)
        self.assertCountEqual(api.read,allowed.keys())
        self.assertEqual(len(result['lists']),65)
        self.assertEqual(result['coverage']['newsletters_checked'],65)
        self.assertEqual(result['coverage']['body_requests'],65)
        self.assertCountEqual(result['optOut'].values(),urls)

    def test_price_alerts_are_newsletters_and_use_an_older_read_issue(self):
        sender='news@freshmail.example'
        url='https://freshmail.example/unsubscribe/link'
        rows=[
            header(52000,OLD,'Нашли авиабилеты по подписке на рейс',sender),
            header(52001,'2026-12-10','Билет Москва — Казань за 9 800 ₽',sender,False),
            header(52002,'2026-12-11','Дешёвые авиабилеты: Москва — Сочи, 10.12.2026',sender,False),
            header(52003,'2026-12-12','Авиабилеты подешевели',sender,False),
            header(52004,DAY,'Flight price alert: London — Paris from £20',sender,False),
        ]
        api=Inbox(rows,{'52000':f'[Отписаться от всех писем]({url})'})
        result=api.scan(None)
        self.assertEqual(api.read,['52000'])
        stream,=result['lists']
        self.assertEqual((stream['kind'],stream['count']),('Акции',5))
        self.assertEqual(result['optOut'],{stream['id']:url})
        for field in ('events','travelHints','trips','subscriptions'):
            self.assertFalse(result[field])

    def test_price_alert_does_not_add_routes_even_if_body_lists_several_destinations(self):
        from mail_lens.life import analyze
        from mail_lens import newsletters
        row=header(52005,DAY,'Авиабилеты подешевели','news@aviasales.ru')
        api=Inbox([row],{})
        self.assertFalse(api.scan(None)['trips'])
        self.assertFalse(api.read)
        row['text']='Москва — Казань 10.12.2026\nМосква — Сочи 11.12.2026\nКазань — Пермь 12.12.2026'
        self.assertFalse(analyze([row])['events'])
        for title in ('Билет № 111111 за 1200 ₽','Чек за авиабилет за 20 000 ₽',
                      'Ваш билет за 1250 ₽','Регистрация на рейс за 20 €',
                      'Your flight from London to Paris','Flight confirmation for $600',
                      'Билеты в кино по подписке. Сеанс 15.12.2026 в 19:00',
                      'Билеты на спектакль «Мы нашли друг друга»','Flight e-ticket for $200',
                      'Flight itinerary for $300','Flight PNR ABCDEF for $250',
                      'Авторизация. Билет за 100 ₽','Билет в музей куплен за 800 ₽'):
            self.assertFalse(newsletters.travel_offer(title),title)
            self.assertFalse(newsletters.ticket_offer(title),title)

    def test_ticket_subject_and_body_describe_one_leg_and_the_time_is_kept(self):
        row=header(52006,DAY,'Авиабилеты: Москва — Казань 10.12.2026','news@aviasales.ru')
        api=Inbox([row],{'52006':'Москва — Казань\nВылет: 10.12.2026 10:00'})
        result=api.scan(None)
        event,=result['events']
        self.assertEqual((event['kind'],event['status'],event['time']),('flight','planned','10:00'))
        self.assertEqual(len(result['trips']),1)

    def test_one_list_per_address_when_display_name_changes_or_disappears(self):
        address='news@freshmail.example'
        url='https://freshmail.example/unsubscribe/example'
        # Имя в последнем выпуске пропало. Порядок выдачи не задаёт название рассылки.
        rows=[
            header(30000,'2026-11-08','Дайджест недели',dict(email=address,name='FRESHMAIL')),
            header(30001,'2026-11-09','Дайджест недели',dict(email=address,name='FRESHMAIL')),
            header(30002,'2026-12-12','Дайджест недели',address),
            header(30003,'2026-12-13','Дайджест недели',dict(email=address,name='FreshMail')),
            header(30004,'2026-12-14','Дайджест недели',dict(email=address,name='FreshMail')),
            header(30005,DAY,'Дайджест недели',address,read=False),
            header(30006,DAY,'Дайджест недели','other@freshmail.example'),
        ]
        api=Inbox(rows,{'30001':'Старый выпуск','30002':'Без ссылки','30004':f'[Отписаться]({url})'})
        result=api.scan(None)
        self.assertEqual(len(result['lists']),1)
        stream,=result['lists']
        self.assertEqual(stream['title'],'FreshMail')
        self.assertEqual((stream['count'],stream['recent'],stream['previous'],stream['unread']),(6,4,2,1))
        self.assertEqual((stream['first'],stream['last']),('2026-11-08',DAY))
        self.assertEqual(stream['daily'],[0]*26+[1]*4)
        self.assertEqual([result['mailLinks'][ref] for ref in stream['sources']],['30005','30004','30003'])
        self.assertEqual(api.read,['30004'])
        self.assertEqual(result['optOut'],{stream['id']:url})

    def test_zero_skips_all_texts_and_large_explicit_limit_is_accepted(self):
        rows=[header(31000,OLD),header(31001,DAY),
              header(31002,DAY,'Дайджест за декабрь','news@topic.example'),
              header(31003,'2026-12-01','Дайджест за ноябрь','news@topic.example')]
        api=Inbox(rows,{})
        result=api.scan(0)
        self.assertEqual(api.read,[])
        self.assertEqual(result['coverage']['body_requests'],0)
        self.assertFalse(result.get('cityRides') or result.get('optOut'))
        self.assertEqual(len(result['lists']),1)
        allowed={'31000':ride(81001),'31001':ride(81002),'31002':'Без ссылки'}
        api=Inbox(rows,allowed)
        result=api.scan(100_000)
        self.assertCountEqual(api.read,allowed.keys())
        self.assertEqual(result['coverage']['body_max'],100_000)
        self.assertCountEqual([r['date'] for r in result['cityRides']],[OLD,DAY])
