"""Вымышленные идентификаторы. Проверяем разбор ссылок без перехода к продавцу."""
import json
import unittest
from email.message import EmailMessage
from unittest.mock import patch

from mail_lens import mailbox, yandex
from mail_lens.intake import key, normalize, read_local
from mail_lens.ozon import capture, dispatch_ref, dispatch_status, receipt_ref, valid_order, valid_ref


_DOCUMENT = '01234567-abcd-4567-89ab-0123456789ab'
_ORDER = '12345678-0001'


def link(identity=_ORDER, document=_DOCUMENT):
    return f'https://ozon.ru/my/e-check/download/A1b2-{identity}-{document}-1-0'


class ReceiptReference(unittest.TestCase):
    def test_html_keeps_only_keys_matching_the_order_counter(self):
        body = f'<a title="Чек" href="{link()}?utm_source=example&amp;utm_medium=email">Скачать</a>'
        ref = receipt_ref(body)
        self.assertEqual(ref, dict(kind='order', code=key('purchase', 'Ozon', _ORDER),
                                   receipt=key('ozon-receipt', _DOCUMENT)))
        self.assertTrue(valid_ref(ref))
        for value in (dict(ref, url=link()), dict(ref, kind='other'), dict(ref, code=_ORDER),
                      dict(ref, receipt=_DOCUMENT), dict(ref, code=None), {}, None, []):
            self.assertFalse(valid_ref(value))

    def test_premium_variants_cannot_be_taken_for_orders(self):
        for identity in ('PREM-1234567-8-123456789', 'PREM-1234567-8-1234567890'):
            ref = receipt_ref(f'[Посмотреть чек]({link(identity)}?utm_source=test)')
            self.assertEqual(ref, dict(kind='premium', code=key('ozon-premium', identity),
                                       receipt=key('ozon-receipt', _DOCUMENT)))

    def test_direct_and_repeated_links(self):
        for identity in ('123456-001', '123456789012-1234567'):
            url = link(identity)
            alias = link(identity, _DOCUMENT.upper()).replace('ozon.ru', 'www.ozon.ru')
            expected = key('purchase', 'Ozon', identity)
            for body in (url, f'<{url}>', f'Чек\n{url}\n', f'[Чек]({url} "Скачать")',
                         f'<a href="{url}">Чек</a> [Чек]({alias})',
                         f'<a href="{alias}?utm_source=abc">Чек</a>'):
                self.assertEqual(receipt_ref(body)['code'], expected)

    def test_multiple_documents_or_contradictory_references(self):
        for other in (link(document='abcdef01-2345-6789-0123-456789abcdef'),
                      link('12345678-0002'), link('PREM-1234567-8-123456789')):
            self.assertIsNone(receipt_ref(f'<a href="{link()}">A</a> [Б]({other})'))

    def test_no_indirect_or_deceptive_destinations(self):
        for url in (link().replace('https:', 'http:'), link().replace('ozon.ru', 'ozon.ru.example'),
                    link().replace('ozon.ru', 'other.ozon.ru'), link().replace('ozon.ru', 'ozon.ru@evil.example'),
                    link().replace('ozon.ru', 'evil.example@ozon.ru'), link().replace('ozon.ru', 'ozon.ru:443'),
                    'https://other.example/?next='+link(), link()+'/extra', link().replace('A1b2', 'A1b'),
                    link().replace('A1b2', 'А1b2'), link().replace('/my/', '/MY/'),
                    link('12345-001'), link('123456-12'), link('123456-001-1'),
                    link('PREM-1234567-8-12345678'), link(document='z'+_DOCUMENT[1:]),
                    link(document=_DOCUMENT.replace('-', '')), link()+'0'):
            with self.subTest(url=url):
                for body in (url, f'<a href="{url}">{link()}</a>', f'[Чек]({url})'):
                    self.assertIsNone(receipt_ref(body))

    def test_no_match_outside_visible_mail(self):
        for value in (None, '', False, [], _ORDER, f'<img src="{link()}">',
                      f'<script>{link()}</script>', f'<!-- {link()} -->',
                      f'<a href="{link()}" href="https://other.example/">Чек</a>',
                      f'[{link()}](https://other.example/)',
                      f'[На сайт {link()} ](https://other.example/)'):
            self.assertIsNone(receipt_ref(value))


_DAY = '2026-03-01'
_MAIL = dict(sender='Покупки <order@ozon.ru>', subject='Ваш электронный чек', date=_DAY, id='123456')
_HTML = f'<a href="{link()}?utm_source=example">Скачать</a>'


_DETAILS = f'https://www.ozon.ru/my/orderdetails/?order={_ORDER}'
_CODE = key('purchase', 'Ozon', _ORDER)
_NOTICE = dict(_MAIL, subject='Информация о заказе')
_STATUS = '\ufeff \u200e\u200b\u200c\u2060Заказ\u2009\u00a0доставлен!'
_DETAILS_HTML = f'<a href="{_DETAILS}&amp;utm_source=test">Подробнее</a>'


class DispatchLinks(unittest.TestCase):
    def test_details_direct_repeated_and_html(self):
        for raw in (_DETAILS, f'<{_DETAILS}>', _DETAILS_HTML, f'[Заказ]({_DETAILS})',
                    _DETAILS.replace('www.', '')+'&utm_medium=mail', _DETAILS_HTML*2):
            self.assertEqual(dispatch_ref(raw), _CODE)
            self.assertEqual(dispatch_ref(raw, _DETAILS_HTML), _CODE)
        self.assertTrue(valid_order(_CODE))
        for bad in (None, {}, _ORDER, 'f'*25, 'x'*24):
            self.assertFalse(valid_order(bad))

    def test_details_untrusted_or_ambiguous(self):
        for bad in (_DETAILS.replace('https:', 'http:'), _DETAILS.replace('ozon.ru', 'ozon.ru.example'),
                    _DETAILS.replace('ozon.ru', 'ozon.ru@evil.example'), _DETAILS.replace('www.', 'shop.'),
                    'https://other.example/?next='+_DETAILS, _DETAILS+'&order='+_ORDER,
                    _DETAILS+'&%6frder=12345678-9999', _DETAILS+'#x', _DETAILS+'-1',
                    _DETAILS.replace(_ORDER, '123-123'), _DETAILS.replace(_ORDER, '12345678-1'),
                    _DETAILS.replace(_ORDER, 'PREM-1234567-8-123456789'), link()):
            with self.subTest(bad=bad):
                for raw in (bad, f'<a href="{bad}">{_DETAILS}</a>', f'[Заказ]({bad})'):
                    self.assertIsNone(dispatch_ref(raw))
        other = _DETAILS.replace('0001', '9999')
        self.assertIsNone(dispatch_ref(_DETAILS_HTML, other))
        self.assertIsNone(dispatch_ref(f'{_DETAILS_HTML} {other}'))
        self.assertIsNone(dispatch_ref(f'<img src="{_DETAILS}">'))

    def test_statuses(self):
        for heading, expected in (('Заказ принят', 'accepted'), (_STATUS, 'delivered'),
                                  ('Товары доставлены', 'delivered'), ('Доставка перенесена', 'delayed')):
            for fields in (dict(subject=heading), dict(text=heading)):
                row = _NOTICE | fields
                self.assertEqual(dispatch_status(row), expected)
                capture(row, row.get('text', ''), _DETAILS_HTML)
                self.assertEqual(row.get('ozon_order'), _CODE)
                self.assertEqual(normalize(row).get('ozon_order'), _CODE)
                self.assertNotIn('ozon_ref', row)

    def test_without_merchant_or_clear_status_and_without_evidence(self):
        for fields in (dict(sender='ozon.ru@other.example'), dict(sender='a@bank.ozon.ru'),
                       dict(subject='Скидка за заказ'), dict(subject='Чек'), dict(subject='Re: Заказ доставлен'),
                       dict(sent=True), dict(medical=True), dict(text='Ответ. Заказ доставлен!'),
                       dict(text='Заказ доставляется'), dict(text='Заказ не доставлен'),
                       dict(text='Заказ принят?'), dict(text='Заказ отменён'), dict(text=''),
                       dict(subject='Заказ принят'), dict(text='Заказ принят. Промокод на скидку')):
            row = _NOTICE | dict(text=_STATUS) | fields
            with self.subTest(override=fields):
                self.assertEqual(dispatch_status(row), '')
                capture(row, row['text'], _DETAILS_HTML)
                self.assertNotIn('ozon_order', row)
        for visible, body in ((_STATUS, ''), (_STATUS+' 12345678-9999', _DETAILS_HTML),
                              (_STATUS, link()), (_STATUS, _DETAILS_HTML+' '+link())):
            row = _NOTICE.copy()
            capture(row, visible, body)
            self.assertNotIn('ozon_order', row)

    def test_delivery_after_pickup_preheader(self):
        prefix = 'Заберите до воскресенья, 18 января, до 22:00' + '\u2800'*156 + 'Мои баллы\n'
        row = dict(_NOTICE, subject='Товар в пункте выдачи')
        for warning in ('Заберите до 18 января, иначе заказ отменится.',
                        'Успейте забрать товары до конца недели.',
                        'Если не успеете забрать, заказ отменится.'):
            text = prefix + 'Товары доставлены\n' + warning
            row['text'] = text
            self.assertEqual(dispatch_status(row), 'delivered')
            capture(row, text, text, _DETAILS_HTML)
            self.assertEqual(row.get('ozon_order'), _CODE)
        for text in (prefix + 'Товары доставлены. Заказ отменён.',
                     prefix + 'Акция! Товары доставлены',
                     prefix + 'Доставка перенесена',
                     'Рекламный текст\nМои баллы\nТовары доставлены'):
            self.assertEqual(dispatch_status(dict(row, text=text)), '')

    def test_inputs(self):
        row = dict(_NOTICE, text=_STATUS, html=_DETAILS_HTML)
        imported, = read_local(json.dumps(row).encode(), 'json')
        self.assertEqual(normalize(imported)['ozon_order'], _CODE)
        self.assertTrue(imported['id'])
        self.assertNotIn(_ORDER, str(imported))
        fake, = read_local(json.dumps(dict(_NOTICE, text=_STATUS, ozon_order=_CODE)).encode(), 'json')
        self.assertNotIn('ozon_order', fake)
        for body in (_STATUS+' '+_DETAILS, f'<p>{_STATUS}</p>{_DETAILS_HTML}'):
            normalized = normalize(dict(_NOTICE, text=body))
            self.assertEqual(normalized.get('ozon_order'), _CODE)
            self.assertNotIn(_ORDER, str(normalized))
        m = EmailMessage()
        m['Date'] = 'Sun, 01 Mar 2026 10:00:00 +0300'
        m['From'], m['Subject'] = _NOTICE['sender'], _NOTICE['subject']
        m.set_content(_STATUS)
        m.add_alternative(_DETAILS_HTML, subtype='html')
        imported, = read_local(m.as_bytes(), 'eml')
        self.assertEqual(normalize(imported)['ozon_order'], _CODE)
        self.assertTrue(imported['id'])
        self.assertNotIn(_ORDER, str(imported))
        raw = {'text':_STATUS, 'html':f'<p>{_STATUS}</p>{_DETAILS_HTML}'}
        item = _NOTICE.copy()
        item['text'] = yandex._body(raw, item['id'], item=item)
        self.assertEqual(normalize(item)['ozon_order'], _CODE)
        self.assertNotIn(_ORDER, str(item))


class ReceiptInputs(unittest.TestCase):
    def assert_receipt(self, row):
        self.assertEqual(row.get('ozon_ref'), receipt_ref(_HTML))
        self.assertEqual(normalize(row).get('ozon_ref'), row['ozon_ref'])
        self.assertNotIn(_DOCUMENT, str(row))
        self.assertNotIn(_ORDER, str(row))

    def test_json_recomputes_reference_even_if_supplied_hash_looks_valid(self):
        fake = receipt_ref(link('PREM-1234567-8-123456789'))
        rows = [dict(_MAIL, text=text, ozon_ref=fake) for text in ('Нет ссылки', _HTML, link())]
        rows.append(dict(_MAIL, text='Скачать', html=_HTML))
        first, *found = read_local(json.dumps(rows).encode(), 'json')
        self.assertNotIn('ozon_ref', first)
        for row in found:
            self.assert_receipt(row)

    def test_merchant_and_subject_are_checked(self):
        for fields in (dict(sender='order@ozon.ru.example'), dict(sender='report@bank.ozon.ru'),
                       dict(sender='sender@other.example'), dict(sender='Ozon <admin@other.example>'),
                       dict(subject='Скидка за чек'), dict(subject='Чек-лист'), dict(subject='Re: Чек'),
                       dict(subject='Заказ доставлен'), dict(medical=True), dict(sent=True)):
            row = _MAIL | fields | dict(text=_HTML)
            self.assertNotIn('ozon_ref', normalize(row))
            imported, = read_local(json.dumps(row).encode(), 'json')
            self.assertNotIn('ozon_ref', imported)
            self.assertNotIn('ozon_ref', normalize(imported))

    def test_unrelated_json_is_unchanged(self):
        row = dict(_MAIL, sender='other@example.test', html='<p>Текст</p>')
        self.assertEqual(read_local(json.dumps(row).encode(), 'json'), [row])

    def test_plain_mcp_body(self):
        for field in ('text_body', 'plain'):
            row = _MAIL.copy()
            row['text'] = yandex._body({field:link()}, row['id'], item=row)
            self.assert_receipt(row)

    def test_html_alternative_is_checked_without_reading_attachments(self):
        def message(plain, html):
            m = EmailMessage()
            m['Date'] = 'Sun, 01 Mar 2026 10:00:00 +0300'
            m['From'], m['Subject'] = _MAIL['sender'], _MAIL['subject']
            m.set_content(plain)
            m.add_alternative(html, subtype='html')
            m.add_attachment(link('12345678-9999'), subtype='html', filename='ignore.html')
            return m.as_bytes()
        row, = read_local(message('Текст письма', _HTML), 'eml')
        self.assert_receipt(row)
        self.assertEqual(row['text'].strip(), 'Текст письма')
        self.assertTrue(row['id'])
        box = b'From test@example.invalid Sun Mar 01 10:00:00 2026\n'
        row, = read_local(box + message(link(), _HTML), 'mbox')
        self.assert_receipt(row)
        row, = read_local(message(link('12345678-9999'), _HTML), 'eml')
        self.assertNotIn('ozon_ref', row)

    def test_both_mail_paths_read_html_and_plain_without_extra_requests(self):
        field = {'type':'string'}
        api = yandex.YandexMail('test')
        api._tools = {yandex._READ: {'type':'object','properties':{'message_id':field}},
                      yandex._SEARCH: {'type':'object','properties':{'query':field,'date_from':field,'date_to':field}}}
        for html, text in [(_HTML, 'Чек'), ('<p>Чек</p>', link()), (_HTML, link())]:
            row = dict(_MAIL, text='', is_read=True)
            raw = {'items':[dict(message_id=row['id'], html=html, text=text)]}
            with patch.object(api, '_call', return_value=raw) as call:
                mailbox.read_selected(api, [row])
                self.assertEqual(call.call_count, 1)
                self.assert_receipt(row)
            with patch.object(api, '_call', side_effect=[{'messages':[dict(_MAIL,is_read=True)]},raw]) as call:
                found = api.collect(_DAY, _DAY, ['чек'], max_messages=1, max_bodies=1)
                self.assertEqual(call.call_count, 2)
                self.assert_receipt(found['messages'][0])

    def test_disagreeing_mcp_bodies_are_ambiguous(self):
        item = dict(_MAIL, text='', is_read=True)
        raw = {'html':_HTML, 'body':link('12345678-9999')}
        yandex._body(raw, item['id'], item=item)
        self.assertNotIn('ozon_ref', item)
