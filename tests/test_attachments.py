"""Вложения проверяются на вымышленных билетах. Ни одного запроса в сеть."""
import unittest
import json
from unittest.mock import patch
from email.message import EmailMessage

from mail_lens import attachments, intake


def ticket():
    letter = EmailMessage()
    letter['From'] = 'tickets@venue.example'
    letter['Date'] = 'Thu, 19 Mar 2026 10:00:00 +0000'
    letter['Subject'] = 'Your museum tickets'
    letter.set_content('Your tickets are attached.')
    return letter


class LocalFiles(unittest.TestCase):
    def test_attachment_stays_separate_from_body_and_payment(self):
        message = ticket()
        message.add_attachment('Visit date: 27 May 2026\nVenue: Wind Museum', filename='ticket.txt')
        message.add_attachment('Patient lab results', filename='private.txt')
        message.add_attachment(b'ignored', maintype='application', subtype='zip', filename='file.zip')
        row, = intake.read_local(message.as_bytes(), 'eml')
        item = intake.normalize(row)
        self.assertEqual(item['text'], 'Your tickets are attached.')
        self.assertEqual(item.get('_attachment_texts'), ('Visit date: 27 May 2026\nVenue: Wind Museum',))

    def test_pdf_is_read_locally_and_invalid_pdf_is_ignored(self):
        message = ticket()
        message.add_attachment(b'%PDF-1.6\nexample', maintype='application', subtype='pdf', filename='ticket.pdf')
        message.add_attachment(b'not pdf', maintype='application', subtype='pdf', filename='wrong.pdf')
        with patch.object(attachments, '_extract_pdf', return_value='Flight on 5 May') as extract:
            row = intake.eml(message.as_bytes())
        extract.assert_called_once_with(b'%PDF-1.6\nexample')
        self.assertEqual(row['_attachment_texts'], ('Flight on 5 May',))

    def test_import_never_accepts_preparsed_attachment_fields(self):
        data = json.dumps([dict(sender='tickets@venue.example', subject='Tickets', date='2026-03-19',
                                _attachment_texts=['Visit date: 27 May 2026'])])
        row, = intake.read_local(data.encode(), 'json')
        self.assertNotIn('_attachment_texts', row)

    def test_different_attachments_without_message_id_are_not_duplicates(self):
        ids = []
        for day in (27, 28):
            message = ticket()
            message.add_attachment(f'Visit date: {day} May 2026', filename='ticket.txt')
            row, = intake.read_local(message.as_bytes(), 'eml')
            ids.append(intake.normalize(row)['id'])
        self.assertNotEqual(*ids)


class MailAttachments(unittest.TestCase):
    def setUp(self):
        self.item = dict(id='57012', sender='tickets@venue.example', subject='Your museum tickets',
                         text='Tickets attached', is_read=True, attachment=True)
        self.file = dict(content_type='application/pdf', file_name='ticket.pdf',
                         extracted_text='Visit date: 27 May 2026')
        self.reply = dict(items=[dict(id='57012', body='Tickets', attachments=[self.file])])

    def test_metadata_can_supply_text_without_an_extra_request(self):
        from unittest.mock import Mock
        api = Mock()
        attachments.attach_available(self.item, self.reply, api=api)
        api._call.assert_not_called()
        self.assertEqual(self.item['_attachment_texts'], ('Visit date: 27 May 2026',))

    def test_only_confirmed_read_messages_can_use_metadata(self):
        from unittest.mock import Mock
        from mail_lens.yandex import _GET
        for read in (False, None, True):
            api = Mock(_tools={_GET: {}})
            api._call.return_value = dict(id='57012', is_read=read, attachments=[self.file])
            item = self.item.copy()
            attachments.attach_available(item, {'body': 'Tickets'}, api=api)
            self.assertEqual('_attachment_texts' in item, read is True)
            self.assertEqual(api._call.call_count, 1)
        for flag in ({'is_read': False}, {'medical': True}, {'sent': True}):
            item = self.item | flag
            attachments.attach_available(item, self.reply, api=api)
            self.assertNotIn('_attachment_texts', item)

    def test_unread_flags_even_in_wrappers_prevent_follow_up_requests(self):
        from unittest.mock import Mock
        from mail_lens.yandex import _GET
        api = Mock(_tools={_GET: {}})
        for reply in ({'is_read': False}, {'message': {'unread': True}},
                      {'read': False, 'metadata': {'read': True, 'attachments': [self.file]}},
                      {'unread': True, 'items': self.reply['items']}):
            item = self.item.copy()
            attachments.attach_available(item, reply, api=api)
            self.assertNotIn('_attachment_texts', item)
        api._call.assert_not_called()

    def test_inconsistent_metadata_stops_before_downloading(self):
        from mail_lens.yandex import YandexError
        for reply in ({'id': '57013'}, {'metadata': {'mid': '57013'}},
                      {'items': [{'id': '57012'}, {'id': '57013'}]}):
            with self.assertRaises(YandexError):
                attachments.attach_available(self.item, reply)
        self.assertNotIn('_attachment_texts', self.item)

    def test_missing_source_has_no_file_details_and_clears_after_retry(self):
        stub = dict(content_type='application/pdf', file_name='ticket.pdf')
        for files in ([], [stub], [dict(stub, text='   ', download_link=None)]):
            with self.subTest(files=files):
                item = self.item.copy()
                attachments.attach_available(item, dict(attachments=files))
                self.assertEqual(item, dict(self.item, _attachment_missing=True, _attachment_no_source=True))
                attachments.attach_available(item, dict(attachments=files),
                                            meta=dict(is_read=True, attachments=[self.file]))
                self.assertEqual(item, dict(self.item, _attachment_texts=(self.file['extracted_text'],)))
        attachments.attach_available(self.item, dict(attachments=[dict(content_type='image/png')]))
        self.assertNotIn('_attachment_missing', self.item)

    def test_missing_reader_only_for_usable_pdf_sources(self):
        pdf = dict(content_type='application/pdf', size=12, file_name='ticket.pdf')
        link = dict(method='GET', href='https://'+attachments._HOST+'/ticket?sig=test')
        with patch.object(attachments, '_pdftotext', return_value=None), \
                patch.object(attachments, 'HTTPSConnection') as connect:
            for file in (dict(pdf, download_link=link), dict(pdf, content_base64='JVBERi0xLjQK')):
                item = self.item.copy()
                attachments.attach_available(item, dict(attachments=[file]))
                self.assertEqual(item, dict(self.item, _attachment_missing=True, _attachment_no_reader=True))
                attachments.attach_available(item, self.reply)
                self.assertEqual(item, dict(self.item, _attachment_texts=(self.file['extracted_text'],)))
            for file in (dict(pdf, download_link=dict(link, method='POST')),
                         dict(pdf, content_base64='bad!'), dict(pdf, content_base64='YWJj')):
                item = self.item.copy()
                attachments.attach_available(item, dict(attachments=[file]))
                self.assertEqual(item, dict(self.item, _attachment_missing=True, _attachment_unavailable=True))
            connect.assert_not_called()

    def test_incomplete_descriptors_share_sources_only_for_the_same_file(self):
        from unittest.mock import Mock
        from mail_lens.yandex import _GET
        stub = dict(content_type='application/pdf', file_name='ticket.pdf', hid='1.1')
        api = Mock(_tools={_GET: {}})
        api._call.return_value = dict(is_read=True, attachments=[dict(self.file, hid='1.1')])
        initial = dict(stub, download_link=dict(method='GET'))
        attachments.attach_available(self.item, dict(attachments=[initial, stub]), api=api)
        api._call.assert_called_once()
        self.assertEqual(self.item['_attachment_texts'], (self.file['extracted_text'],))
        self.assertNotIn('_attachment_missing', self.item)
        other = dict(stub, hid='1.2')
        attachments.attach_available(self.item, dict(attachments=[stub, other]), api=api)
        self.assertTrue(self.item['_attachment_missing'] and self.item['_attachment_no_source'])

    def test_failed_or_empty_pdf_is_separate_from_a_missing_source(self):
        file = dict(content_type='application/pdf', file_name='empty.pdf', content_base64='JVBERi0xLjQK')
        missing = dict(content_type='application/pdf', file_name='other.pdf')
        with patch.object(attachments, '_pdftotext', return_value='test'), \
                patch.object(attachments, '_extract_pdf', return_value='  \n') as extract:
            item = self.item.copy()
            attachments.attach_available(item, dict(attachments=[file, file, missing, self.file]))
            extract.assert_called_once()
            self.assertEqual(item, dict(self.item, _attachment_texts=(self.file['extracted_text'],),
                                        _attachment_missing=True, _attachment_unavailable=True,
                                        _attachment_no_source=True))
            attachments.attach_available(item, self.reply)
            self.assertEqual(item, dict(self.item, _attachment_texts=(self.file['extracted_text'],)))

    def test_prefer_text_over_a_duplicate_link_and_keep_distinct_tickets(self):
        stub = dict(content_type='application/pdf', file_name='ticket.pdf')
        linked = dict(stub, hid='1.1', size=12, download_link=dict(
            method='GET', href='https://'+attachments._HOST+'/ticket?sig=test'))
        extra = dict(is_read=True, attachments=[dict(self.file, hid='1.1'), dict(self.file, hid='1.2',
                                                              extracted_text='Visit date: 28 May 2026')])
        with patch.object(attachments, '_download', return_value=b'') as download:
            attachments.attach_available(self.item, dict(attachments=[stub, linked]), meta=extra)
            download.assert_not_called()
        self.assertNotIn('_attachment_missing', self.item)
        self.assertEqual(self.item['_attachment_texts'], ('Visit date: 27 May 2026', 'Visit date: 28 May 2026'))

    def test_only_the_mail_service_can_supply_a_pdf_download(self):
        from http.client import HTTPSConnection
        data = b'%PDF-1.6\nexample'
        self.file.pop('extracted_text')
        self.file['size'] = len(data)
        base = 'https://' + attachments._HOST
        with patch.object(HTTPSConnection, 'request') as request, patch.object(attachments, '_pdftotext', return_value='test'):
            for url in (base+'.example/p?sig=test', base+'/no-query', base+'//p?sig=x',
                        base+'@outside.example/f?x=y', base+':444/p?x=y', base+'/p?x=y#frag',
                        'http://' + attachments._HOST + '/p?x=y', 'https://outside.example/?x=y'):
                self.file['download_link'] = dict(method='GET', href=url)
                attachments.attach_available(self.item, self.reply)
                self.assertNotIn('_attachment_texts', self.item)
            request.assert_not_called()
        self.file['download_link'] = dict(method='GET', href=base+'/ticket?sig=test')
        with patch('mail_lens.attachments.HTTPSConnection') as connect, patch.object(attachments, '_pdftotext', return_value='test'), \
                patch.object(attachments, '_extract_pdf', return_value='Your museum ticket') as extract:
            conn = connect.return_value
            response = conn.getresponse.return_value
            response.status = 302
            attachments.attach_available(self.item, self.reply)
            self.assertNotIn('_attachment_texts', self.item)
            self.assertTrue(self.item['_attachment_unavailable'])
            self.assertEqual(conn.request.call_count, 1)
            response.status = 200
            response.getheader.side_effect = lambda name, *args: {'Content-Type': 'application/pdf'}.get(name)
            response.length = len(data)
            response.read1.side_effect = [data[:7], data[7:], b'']
            response.isclosed.return_value = False
            attachments.attach_available(self.item, self.reply)
            extract.assert_called_once_with(data)
            self.assertEqual(conn.request.call_args.args, ('GET', '/ticket?sig=test'))
            self.assertEqual(conn.request.call_args.kwargs['headers'], {'Accept': 'application/pdf'})
            self.assertEqual(self.item['_attachment_texts'], ('Your museum ticket',))
            self.assertNotIn('_attachment_missing', self.item)
            self.assertNotIn('_attachment_unavailable', self.item)


class SupplementTests(unittest.TestCase):
    def test_only_unique_matching_tickets_are_supplemented(self):
        from pathlib import Path
        import tempfile
        from mail_lens.supplements import load_supplements
        message = ticket()
        message.add_attachment('Visit date: 27 May 2026', filename='ticket.txt')
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / 'ticket.eml'
            source.write_bytes(message.as_bytes())
            refine = load_supplements(source)
        base = dict(id='57012', sender='tickets@venue.example', subject='Your museum tickets',
                    text='Book now', date='2026-03-19', is_read=True)
        for flag in ({'is_read': False}, {'medical': True}, {'sender': 'tickets@other.example'},
                     {'date': '2026-03-20'}, {'subject': 'Another ticket'}):
            other = base | flag
            refine([other])
            self.assertNotIn('_attachment_texts', other)
        pair = [base.copy(), base | {'id': '57013'}]
        refine(pair)
        self.assertTrue(all('_attachment_texts' not in row for row in pair))
        refine([base])
        self.assertEqual(base['_attachment_texts'], ('Visit date: 27 May 2026',))
        self.assertEqual(base['text'], 'Book now')
