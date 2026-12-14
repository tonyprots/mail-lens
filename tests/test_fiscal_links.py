"""Синтетические чеки. Сети и данных почтового ящика не требуется."""

import json
import unittest
from html import escape

from mail_lens import engine, insights, yandex
from mail_lens.finance.extract import _prices
from mail_lens.intake import read_local


PARAMS = 'fp=1000&fn=9999999999999999&i=44&n=1&s=455.00'
TEXT = 'Итого 455 ₽\nФН: 9999999999999999\nФД: 44\nФП: 1000'


def link(params=PARAMS, site='https://check.ofd.ru/'):
    return f'<a href="{site}?{escape(params)}">Посмотреть</a>'


def row(text, mid='50021', host='platformaofd.ru', subject='Кассовый чек'):
    return dict(id=mid, sender='synthetic@'+host, subject=subject, date='2026-03-05', text=text)


def report(*rows):
    return insights.decorate(engine.report(list(rows)), list(rows))


def totals(*rows):
    return sorted((op['amount'],op['status']) for op in report(*rows)['operations'])


class FiscalLinks(unittest.TestCase):
    def test_explicit_calculation_kinds_and_qr(self):
        labels = ('Приход', 'Возврат прихода', 'Расход', 'Возврат расхода')
        for n, label in enumerate(labels, 1):
            expected = {1:[(45500,'confirmed')], 2:[(-45500,'confirmed')]}.get(n, [])
            for body in (f'Признак расчёта: {label}\n{TEXT}', f'Кассовый чек / {label}\n{TEXT}',
                         label+'\n'+TEXT, link(PARAMS.replace('n=1', f'n={n}'))):
                with self.subTest(n=n, body=body):
                    self.assertEqual(totals(row(body)),expected)

    def test_cross_provider_copies_with_or_without_fd(self):
        partial = row('Итого 455 ₽\nФН: 09999999999999999\nФП: 0001000', '50022', 'ofd.ru')
        padded = row(TEXT.replace('ФД: 44','ФД: 00044'), '50023')
        rows = [row(link()), partial, padded, row(TEXT,'50024')]
        for letters in (rows, rows[::-1]):
            op, = report(*letters)['operations']
            self.assertEqual((op['status'],op['amount'],len(op['sources'])),('confirmed',45500,4))
        other = row(TEXT.replace('ФД: 44', 'ФД: 45'),'50025')
        self.assertEqual(totals(other,partial,padded),[(45500,'confirmed')]*2+[(45500,'review')])
        conflict = row(TEXT.replace('ФП: 1000','ФП: 1001'),'50026')
        self.assertEqual(totals(conflict,padded),[(45500,'review')])

    def test_document_format_is_not_a_second_document_number(self):
        for label in ('Версия формата ФД: 2', 'Код формы ФД 3', 'Номер версии формата ФД: 4',
                      'Код формы фискального документа: 3', 'Версия\nФД: 1.05'):
            with self.subTest(label=label):
                self.assertEqual(totals(row(label+'\n'+TEXT)), [(45500,'confirmed')])
                self.assertEqual(totals(row(TEXT+'\n'+label),row(link(),'50031')), [(45500,'confirmed')])
        # У второго настоящего документа номер тоже может быть однозначным.
        self.assertEqual(totals(row(TEXT+'\nФД: 3')), [(45500,'review')])

    def test_ambiguous_receipt_is_not_confirmed(self):
        for text in ('Итого 456 ₽', 'ФД: 45. Итого 455 ₽', 'ФП: 1001. Итого 455 ₽',
                     'Признак расчёта: Возврат прихода. Итого 455 ₽'):
            with self.subTest(text=text):
                op, = report(row(f'<p>{text}</p>'+link()))['operations']
                self.assertEqual(op['status'],'review')

    def test_no_arbitrary_links_or_ambiguous_params(self):
        for site in ('http://check.ofd.ru/', 'https://check.ofd.ru.example.org/',
                     'https://check.ofd.ru/offer', 'https://example.org/'):
            self.assertFalse(totals(row(link(site=site))))
        for query in (PARAMS+'&n=2', PARAMS.replace('n=1','n=7'), PARAMS.replace('s=455.00','s=1e3'),
                      PARAMS.replace('n=1&',''), PARAMS.replace('fp=1000&','')):
            self.assertFalse(totals(row(link(query))))
        self.assertFalse(totals(row(link(),host='ofd.ru.example.org')))
        self.assertFalse(totals(row(link(),subject='Специальное предложение учебного магазина')))
        self.assertFalse(totals(row('Оплата не прошла. '+link())))
        self.assertFalse(totals(row('Ошибка оплаты. '+link(PARAMS.replace('n=1','n=2')))))
        self.assertFalse(totals(row('Пример чека. '+link())))

    def test_html_in_local_import_and_mcp_plain_text_qr(self):
        letter = row('Чек во вложении')
        local, = read_local(json.dumps(dict(letter,html=link())).encode(), 'json')
        remote = letter.copy()
        remote['text'] = yandex._body({'html':link()},letter['id'],item=remote)
        plain = row('QR: t=20260305T1200&'+PARAMS.replace('i=44&',''))
        for message in (local, remote, plain):
            self.assertEqual(totals(message),[(45500,'confirmed')])
            output = json.dumps(report(message))
            self.assertNotIn('check.ofd.ru',output)
            self.assertNotIn('9999999999999999',output)
        forged, = read_local(json.dumps(dict(letter,_fiscal_qr=[PARAMS])).encode(),'json')
        self.assertFalse(totals(forged))

    def test_two_receipts_without_message_ids(self):
        other = PARAMS.replace('i=44', 'i=45').replace('fp=1000','fp=1001')
        self.assertEqual(totals(row(link(),''),row(link(other),'')),[(45500,'confirmed')]*2)

    def test_non_personal_and_credit(self):
        for method in ('Оплачено Пушкинской картой', 'Возврат на Пушкинскую карту',
                       'Способ расчёта: Передача в кредит', 'Тег 1214: 6'):
            self.assertFalse(totals(row(method+'\n'+TEXT)))
        for method in ('Возможна оплата Пушкинской картой', 'Способ расчёта: Оплата кредита', 'Тег: 6'):
            self.assertEqual(totals(row(method+'\n'+TEXT)), [(45500,'confirmed')])

    def test_amount_spaces(self):
        for space in ('\u00a0','\u202f','\u2009'):
            amount, = _prices(f'итого 1{space}234,50 ₽')
            self.assertEqual(amount.amount,123450)
            self.assertEqual(totals(row(f'Итого 1{space}234,50 ₽')),[(123450,'confirmed')])

    def test_future_price_is_not_a_completed_charge(self):
        for template in ('стоимость подписки изменится и составит', 'стоимость будет составлять',
                         'подписка продолжится по новой цене', 'с 1 апреля стоимость'):
            price, = _prices(template+' 1 999 ₸ за 30 дней')
            self.assertTrue(price.future)
            msg = row('Оплата прошла. '+template+' 1 999 ₽ за 30 дней', host='example.org',subject='Подписка')
            self.assertFalse(totals(msg))
            msg['text'] = 'Списано 200 ₽. '+msg['text']
            self.assertEqual(totals(msg),[(20000,'confirmed')])
