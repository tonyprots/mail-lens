"""Проверки на искусственном сервере от объявления возможностей до итоговой карточки."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mail_lens import mailbox, standalone, sealing
from mail_lens.checkpoint import Checkpoint
from mail_lens.yandex import YandexMail, _FOLDERS, _LIST, _GET, _READ
from test_yandex import Fake, TOKEN, tool, TEXT, BOOL, INT, structured, content


SAFE = 'Возвращает текст. Не отмечает письмо как прочитанное.'
FORMAT = ('Если is_markdown=true, содержимое каждой части возвращается в формате Markdown. '
          'Если параметр не передан или равен false, содержимое возвращается в формате HTML.')
NOTICE = dict(id='80455', date='2026-03-01', is_read=False,
              sender='notice@airfrance.com', subject='Your flight ticket. Booking reference: ZPK119')
META = dict(id='80455', is_read=False)
TICKET = dict(id='80455', body='LHR → CDG\nDeparture: 9 June 2026 11:35')


def collect(rows, answers=(), *, description=SAFE, metadata=True, limit=None, **options):
    read = tool(_READ, message_id=TEXT, mark_as_read=BOOL, peek=BOOL)
    read['description'] = description
    tools = [tool(_FOLDERS), tool(_LIST, folder_id=TEXT, min_received_at=TEXT,
                                  max_received_at=TEXT, limit=INT, cursor=TEXT), read]
    if metadata:
        tools.append(tool(_GET, message_id=TEXT))
    fake = Fake(tools, [structured({'items':[dict(name='inbox',id=1,messages_count=len(rows))]}),
                        structured({'items':rows}), *(a if a.get('isError') else structured(a) for a in answers)])
    report = mailbox.scan(YandexMail(TOKEN, transport=fake), today='2026-12-03', max_bodies=limit,
                          link=True, unsubscribe=False, pause=options.pop('pause',lambda _:None), **options)
    return standalone.snapshot(report), fake.calls[2:]


class UnreadTests(unittest.TestCase):
    def test_explicit_limit_keeps_hard_request_budget_even_on_quota(self):
        refused=dict(content('429 Too many requests'),isError=True)
        data,calls=collect([dict(NOTICE,is_read=True)],[refused],limit=1)
        self.assertEqual([name for name,_ in calls],[_READ])
        self.assertTrue(data['coverage']['rate_limited'])

    def test_quota_retry_checks_status_before_reading_again(self):
        refused=dict(content('429 Too many requests'),isError=True)
        pauses=[]
        report,calls=collect([NOTICE],[META,refused,META,TICKET,META],pause=pauses.append)
        self.assertEqual([name for name,_ in calls],[_GET,_READ,_GET,_READ,_GET])
        self.assertEqual([p for p in pauses if p>1],[60])
        self.assertEqual(report['coverage']['unread_checked'],1)
        self.assertEqual(report['coverage']['body_processed'],1)
        self.assertTrue(report['trips'])

    def test_quota_retry_never_reads_an_unconfirmed_message(self):
        refused=dict(content('429 Too many requests'),isError=True)
        report,calls=collect([NOTICE],[META,refused,dict(META,is_read=True)])
        self.assertEqual([name for name,_ in calls],[_GET,_READ,_GET])
        self.assertTrue(report['coverage']['unread_stopped'])
        self.assertFalse(report['trips'])

    def test_quota_during_postcheck_repeats_only_the_metadata(self):
        refused=dict(content('429 Too many requests'),isError=True)
        report,calls=collect([NOTICE],[META,TICKET,refused,META])
        self.assertEqual([name for name,_ in calls],[_GET,_READ,_GET,_GET])
        self.assertTrue(report['trips'])
        self.assertEqual(report['coverage']['body_requests'],1)

    def test_format_options_do_not_change_unread_contract(self):
        for description in (SAFE+' '+FORMAT, FORMAT+'\n'+SAFE):
            with self.subTest(description=description):
                data,calls=collect([NOTICE],[META,TICKET,META],description=description)
                self.assertEqual([name for name,_ in calls],[_GET,_READ,_GET])
                self.assertEqual(data['coverage']['unread_checked'],1)
                self.assertEqual(data['profile']['unread'],1)
                self.assertTrue(data['trips'])

    def test_format_example_never_substitutes_for_the_guarantee(self):
        for description in (FORMAT, SAFE+' '+FORMAT+' Только если задан peek.',
                            SAFE+' '+FORMAT.replace('в формате HTML.', 'в формате HTML при наличии доступа.'),
                            SAFE+' '+FORMAT+' Иначе помечает письмо как прочитанное.',
                            SAFE+' '+FORMAT.replace('is_markdown', 'mark_as_read'),
                            'Не отмечает письмо как прочитанное, если is_markdown=true. '+FORMAT):
            with self.subTest(description=description):
                data,calls=collect([NOTICE],description=description)
                self.assertFalse(calls)
                self.assertEqual(data['coverage']['unread_skipped'],1)

    @unittest.skipUnless(sealing.available(), 'Системное шифрование недоступно')
    def test_resume_respects_mode_guarantee_and_changed_status(self):
        with TemporaryDirectory() as folder, patch.object(Path,'home',return_value=Path(folder)):
            cache=Checkpoint(YandexMail(TOKEN,transport=object()))
            self.addCleanup(cache.close)
            self.assertTrue(cache)
            collect([NOTICE],[META,TICKET,META],checkpoint=cache)
            for options in [{'skip_unread':True},{'description':''}]:
                data,calls=collect([NOTICE],checkpoint=cache,**options)
                self.assertFalse(calls)
                self.assertFalse(data['trips'])
            data,calls=collect([NOTICE],checkpoint=cache)
            self.assertFalse(calls)
            self.assertEqual(data['coverage']['resumed'],1)
            self.assertTrue(data['trips'])
            data,calls=collect([dict(NOTICE,is_read=True)],[TICKET],checkpoint=cache)
            self.assertEqual([name for name,_ in calls],[_READ])
            self.assertFalse(data['coverage'].get('resumed'))
            cache.close()

    def test_no_blind_retry_if_the_server_disconnects_during_read(self):
        failure=dict(content('503 Service unavailable'), isError=True)
        data,calls=collect([NOTICE],[META,failure,META,META,TICKET,META])
        self.assertEqual([name for name,_ in calls],[_GET,_READ,_GET]*2)
        self.assertTrue(all(args['message_id']==NOTICE['id'] for _,args in calls))
        self.assertTrue(all(args['peek'] and not args['mark_as_read'] for name,args in calls if name==_READ))
        usage=data['coverage']
        self.assertEqual((usage['body_requests'],usage['unread_checked'],usage['body_processed']),(2,1,1))
        self.assertFalse(usage['partial'])
        self.assertTrue(data['trips'])

    def test_disconnect_with_unverified_postcheck_blocks_unread_only(self):
        failure=dict(content('503 Service unavailable'), isError=True)
        other=dict(NOTICE,id='80454',date='2026-02-27')
        seen=dict(NOTICE,id='80453',is_read=True,date='2026-02-26')
        for check in ([dict(META,is_read=True)],[failure]*6):
            data,calls=collect([NOTICE,other,seen],[META,failure,*check,dict(id='80453',body='Ticket attached')])
            self.assertEqual([name for name,_ in calls],[_GET,_READ]+[_GET]*len(check)+[_READ])
            self.assertEqual(calls[-1][1]['message_id'],seen['id'])
            usage=data['coverage']
            self.assertTrue(usage['unread_stopped'] and usage['partial'])
            self.assertFalse(usage['reading_stopped'])
            self.assertEqual((usage['unread_skipped'],usage['bodies'],usage['body_processed']),(2,1,3))

    def test_deferred_unread_cannot_use_an_old_status_or_a_different_identity(self):
        failure=dict(content('503 Service unavailable'), isError=True)
        for check,flag in ((dict(META,is_read=True),'read_status_unknown'),
                           (dict(META,id='99999'),'schema_reason_id_conflict')):
            data,calls=collect([NOTICE],[META,failure,META,check])
            self.assertEqual([name for name,_ in calls],[_GET,_READ,_GET,_GET])
            self.assertTrue(data['coverage'][flag] and data['coverage']['partial'])
            self.assertFalse(data['trips'])

    def test_postcheck_outage_cannot_hide_a_conflicting_id(self):
        failure=dict(content('503 Service unavailable'), isError=True)
        data,calls=collect([NOTICE],[META,dict(TICKET,id='99999'),*[failure]*6])
        self.assertEqual([name for name,_ in calls],[_GET,_READ]+[_GET]*6)
        self.assertTrue(data['coverage']['reading_stopped'] and data['coverage']['schema_reason_id_conflict'])
        self.assertFalse(data['trips'])

    def test_explicit_guarantee_and_two_status_checks_preserve_unread_header(self):
        data, calls = collect([NOTICE], [META,TICKET,META])
        self.assertEqual(calls, [
            (_GET, {'message_id':'80455'}),
            (_READ, {'message_id':'80455','mark_as_read':False,'peek':True}),
            (_GET, {'message_id':'80455'})])
        self.assertEqual(data['profile']['unread'], 1)
        self.assertEqual(data['events'][0]['date'], '2026-06-09')
        self.assertEqual(data['coverage']['unread_checked'], 1)
        self.assertFalse(data['coverage']['partial'])

    def test_incomplete_guarantee_and_unknown_or_conflicting_flags_never_authorize(self):
        unknown = dict(NOTICE)
        del unknown['is_read']
        for header, options in [
                (NOTICE, {'limit':0}), (NOTICE, {'limit':1}), (NOTICE, {'skip_unread':True}),
                (NOTICE, {'metadata':False}), (NOTICE, {'description':'Поддерживает peek.'}),
                (NOTICE, {'description':SAFE + ' Иногда отмечает письмо как прочитанное.'}),
                (NOTICE, {'description':'Не отмечает письмо как прочитанное при наличии прав.'}),
                (dict(NOTICE, is_read='false'), {}), (unknown, {}),
                (dict(NOTICE, seen=True), {}), (dict(NOTICE, is_read=True, unread=True), {}),
                (dict(is_read=True, unread=True, metadata=dict(NOTICE, is_read=True)), {}),
                (dict(is_read=False, metadata=dict(NOTICE, is_read=True)), {}),
                (dict(NOTICE, mail_id='80999'), {}),
                (dict(NOTICE, subject='Re: Your flight ticket'), {}),
                (dict(NOTICE, subject='Результаты анализов крови'), {})]:
            with self.subTest(header=header, options=options):
                _, calls = collect([header], **options)
                self.assertFalse(calls)

    def test_on_change_discard_response_and_stop_only_unread(self):
        read = dict(NOTICE, id='80453', is_read=True, date='2026-02-26')
        next_unread = dict(NOTICE, id='80454', date='2026-02-27')
        for last in [dict(META,is_read=True), dict(id=META['id']), dict(is_read=False)]:
            data,calls=collect([NOTICE,next_unread,read],
                               [META,TICKET,last,dict(id='80453',body='Ticket attached')])
            self.assertEqual([name for name,_ in calls], [_GET,_READ,_GET,_READ])
            self.assertEqual(calls[-1][1]['message_id'],'80453')
            self.assertTrue(data['coverage']['unread_stopped'])
            self.assertTrue(data['coverage']['partial'])
            self.assertFalse(data['trips'])
            self.assertEqual(data['coverage']['unread_skipped'], 2)

    def test_skip_after_status_change_does_not_wait_for_a_nonexistent_request(self):
        from unittest.mock import patch
        pauses=[]
        other=dict(NOTICE,id='80454',date='2026-02-27')
        with patch.object(mailbox.time,'monotonic',return_value=0):
            data,calls=collect([NOTICE,other],[META,TICKET,dict(META,is_read=True)],pause=pauses.append)
        self.assertEqual([name for name,_ in calls],[_GET,_READ,_GET])
        # Между списком папок, страницей заголовков и тремя вызовами для письма.
        self.assertEqual(pauses,[.65]*4)
        self.assertTrue(data['coverage']['unread_stopped'])
        self.assertEqual(data['coverage']['body_processed'],2)

    def test_invalid_wrapped_read_rechecks_status_and_keeps_identity_error(self):
        data,calls=collect([NOTICE],[META,dict(id='80455',data=dict(id='80454',body='invalid')),META])
        self.assertEqual([name for name,_ in calls],[_GET,_READ,_GET])
        self.assertTrue(data['coverage']['reading_stopped'])
        self.assertTrue(data['coverage']['schema_reason_id_conflict'])
        self.assertFalse(data['trips'])

    def test_ambiguous_unread_body_still_gets_its_postcheck_but_no_record(self):
        from unittest.mock import Mock
        for value in ({'items':[{'text':'first'},{'text':'second'}]},
                      {'data':{'items':[{'id':'80455'},{'id':'80455'}]}}):
            cache=Mock()
            cache.restore.return_value=False
            data,calls=collect([NOTICE],[META,value,META],checkpoint=cache)
            self.assertEqual([name for name,_ in calls],[_GET,_READ,_GET])
            self.assertFalse(data['coverage']['reading_stopped'])
            self.assertNotIn('unread_stopped',data['coverage'])
            self.assertEqual(data['coverage']['schema_skipped'],1)
            cache.record.assert_not_called()
            self.assertFalse(data['trips'])

    def test_ambiguous_metadata_or_wrong_identity_must_stop_reading(self):
        ambiguous={'items':[META,META]}
        for answers in ([ambiguous],[META,TICKET,ambiguous],
                        [META,{'data':{'items':[{'id':'999'},{'id':'999'}]}},META],
                        [META,{'items':[{'is_read':True},{'is_read':True}]},META]):
            data,calls=collect([NOTICE],answers)
            self.assertTrue(data['coverage']['reading_stopped'] and data['coverage']['schema_failed'])
            self.assertNotIn('schema_skipped',data['coverage'])
            self.assertFalse(data['trips'])

    def test_errors_in_pre_or_postcheck_cannot_be_ignored(self):
        for raw,reason in [({'items':[dict(META,status=403)]},'access_denied'),
                           (dict(META,metadata={'code':429}),'rate_limited')]:
            for answers in ([raw],[META,TICKET,raw]):
                with self.subTest(reason=reason,after=len(answers)>1):
                    data,calls=collect([NOTICE],answers)
                    self.assertEqual(len(calls),len(answers))
                    self.assertTrue(data['coverage'][reason] and data['coverage']['reading_stopped'])
                    self.assertFalse(data['trips'])

    def test_fatal_error_cannot_be_lost_by_merging_or_retrying_read(self):
        for bad,reason in [({'id':'99999'},'schema_reason_id_conflict'),
                           ({'status':403},'access_denied'),({'code':429},'rate_limited')]:
            timeout={'error':'timeout'}
            for raw in ({'data':{'items':[timeout,bad]}},{'data':{'items':[bad,timeout]}},
                        {'metadata':bad,'data':{'metadata':{},'body':TICKET['body']}}):
                with self.subTest(reason=reason):
                    data,calls=collect([dict(NOTICE,is_read=True)],[raw,TICKET])
                    self.assertEqual(len(calls),1)
                    self.assertTrue(data['coverage'][reason] and data['coverage']['reading_stopped'])
                    self.assertFalse(data['trips'])

    def test_missing_body_error_cannot_hide_a_mismatched_message(self):
        raw={'error':'message not found','items':[{'body':'A'},{'id':'99999'}]}
        data,_=collect([dict(NOTICE,is_read=True)],[raw])
        self.assertTrue(data['coverage']['schema_reason_id_conflict'])
        self.assertTrue(data['coverage']['reading_stopped'])

    def test_unavailable_body_still_checks_status_after_reading(self):
        data,calls=collect([NOTICE], [META,dict(id='80455',body=''),dict(META,is_read=True)])
        self.assertTrue(data['coverage']['unread_stopped'])
        self.assertEqual([name for name,_ in calls], [_GET,_READ,_GET])

    def test_unavailable_body_can_still_provide_the_verified_ticket(self):
        error = dict(content('Message body unavailable'), isError=True)
        file = dict(content_type='application/pdf', extracted_text=TICKET['body'])
        data,calls=collect([NOTICE],[META,error,dict(META,attachments=[file])])
        self.assertEqual([name for name,_ in calls], [_GET,_READ,_GET])
        self.assertEqual(data['coverage']['read_errors'],1)
        self.assertEqual(data['coverage']['attachment_messages'],1)
        self.assertEqual(data['events'][0]['date'],'2026-06-09')
        data,calls=collect([NOTICE],[META,error,dict(META,is_read=True,attachments=[file])])
        self.assertTrue(data['coverage']['unread_stopped'])
        self.assertEqual(data['coverage']['attachment_messages'],0)

    def test_nested_flag_in_body_prevents_use(self):
        data,_=collect([NOTICE],[META,dict(id=NOTICE['id'],body=dict(is_read=True,text=TICKET['body'])),META])
        self.assertTrue(data['coverage']['unread_stopped'])
        self.assertFalse(data['trips'])

    def test_reuse_verified_metadata_for_attachments(self):
        file=dict(file_name='flight.pdf',content_type='application/pdf',extracted_text=TICKET['body'])
        data,calls=collect([dict(NOTICE,attachments_count=1)], [
            META,dict(id='80455',body='Ticket attached'),dict(META,attachments=[file])])
        self.assertEqual([name for name,_ in calls], [_GET,_READ,_GET])
        self.assertEqual(data['coverage']['attachment_messages'], 1)

    def test_read_ticket_can_recover_an_incomplete_pdf_missing_from_header(self):
        notice = dict(NOTICE, is_read=True)
        stub = dict(content_type='application/pdf', file_name='flight.pdf')
        body = dict(id=notice['id'], body='Ticket attached', attachments=[stub])
        meta = dict(id=notice['id'], is_read=True, attachments=[dict(stub, extracted_text=TICKET['body'])])
        data, calls = collect([notice], [body, meta])
        self.assertEqual([name for name, _ in calls], [_READ, _GET])
        self.assertEqual(data['coverage']['attachment_messages'], 1)
        self.assertEqual(data['coverage']['attachments_missing'], 0)
        self.assertTrue(data['trips'])

    def test_attachment_count_in_body_and_unavailable_text_can_lead_to_a_ticket(self):
        notice = dict(NOTICE, is_read=True)
        file = dict(content_type='application/pdf', extracted_text=TICKET['body'])
        meta = dict(id=notice['id'], is_read=True, attachments=[file])
        error = dict(content('Message body unavailable'), isError=True)
        for header, body in [(notice, dict(id=notice['id'], attachments_count=1)),
                             (dict(notice, attachments_count=1), error)]:
            with self.subTest(header=header):
                data, calls = collect([header], [body, meta])
                self.assertEqual([name for name, _ in calls], [_READ, _GET])
                self.assertEqual(data['coverage']['attachment_messages'], 1)
                self.assertEqual(data['events'][0]['date'], '2026-06-09')
                self.assertEqual(data['coverage']['read_errors'], 1)
        for options in ({'attachments': False}, {'limit': 1}):
            data, calls = collect([dict(notice, attachments_count=1)], [error], **options)
            self.assertEqual([name for name, _ in calls], [_READ])
            self.assertFalse(data['trips'])

    def test_metadata_fills_missing_or_incomplete_file_lists(self):
        file=dict(file_name='flight.pdf',content_type='application/pdf',extracted_text=TICKET['body'])
        for raw in ([], [dict(content_type='image/png')],
                    [dict(file_name='flight.pdf',content_type='application/pdf')], [file]):
            data,calls=collect([NOTICE], [META,dict(id='80455',body='Ticket attached',attachments=raw),
                                          dict(META,attachments=[file])])
            self.assertEqual([name for name,_ in calls], [_GET,_READ,_GET])
            self.assertEqual(data['coverage']['attachment_messages'], 1)
            self.assertEqual(data['coverage']['attachments_missing'], 0)

    def test_nested_metadata_requires_matching_unread_status_and_id(self):
        meta={'items':[dict(message=META)]}
        data,_=collect([NOTICE],[meta,TICKET,meta])
        self.assertEqual(data['coverage']['unread_checked'],1)
        for bad in [dict(META,mail_id='80451'),dict(META,metadata={'is_read':True})]:
            data,calls=collect([NOTICE],[bad])
            self.assertEqual([name for name,_ in calls], [_GET])
            self.assertTrue(data['coverage']['partial'])

    def test_status_unknown_before_query_skips_without_fetching_text(self):
        data,calls=collect([NOTICE], [dict(id=META['id'])])
        self.assertEqual([name for name,_ in calls], [_GET])
        self.assertEqual(data['coverage']['body_requests'],0)
        self.assertEqual(data['coverage']['read_status_unknown'],1)
        self.assertTrue(data['coverage']['partial'])
        self.assertNotIn('unread_stopped',data['coverage'])

    def test_scan_checks_the_original_document_without_exposing_its_contents(self):
        notice = dict(NOTICE, is_read=True)
        body = dict(TICKET,body=TICKET['body']+'\nINTERNAL_TEST_ONLY')
        data,_=collect([notice],[body])
        self.assertEqual(data['coverage']['dates_matched'],1)
        self.assertEqual(data['coverage']['amounts_matched'],0)
        self.assertNotIn('INTERNAL_TEST_ONLY',str(data))
        order = dict(notice,subject='Заказ № 876543 оформлен',sender='shop@market.yandex.ru')
        data,_=collect([order],[dict(id=order['id'],body='Подтверждение заказа')])
        self.assertEqual(data['coverage']['orders_matched'],1)
        self.assertNotIn('876543',str(data))
