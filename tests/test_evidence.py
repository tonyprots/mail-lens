"""Локальная сверка на вымышленных оригиналах пользовательских документов."""
import unittest
from unittest.mock import patch

from mail_lens import engine, evidence, insights
from mail_lens.finance.receipts import FiscalQR
from mail_lens.intake import key

if __package__:
    from .test_full_scan import Inbox, header
else:
    from test_full_scan import Inbox, header


def message(text, mid='source', subject='Кассовый чек', **fields):
    return dict(id=mid, sender='receipts@store.example', date='2026-03-04', subject=subject, text=text, **fields)


def payment(*ids, amount=123456, currency='RUB', status='confirmed'):
    return dict(amount=amount, currency=currency, status=status, sources=[key('mail', i) for i in ids])


class PaymentChecks(unittest.TestCase):
    def test_snapshot_compares_the_original_before_template_recovery_and_discards_order_codes(self):
        rows = [header(90801, subject='Заказ № 876543 оформлен', sender='shop@market.yandex.ru'),
                header(90802, subject='Кассовый чек', sender='check@shop.example')]
        api = Inbox(rows, {'90801': 'Заказ № 876543', '90802': 'Итого 1234,56 ₽'})

        def recover(candidates):
            return {r['id']: dict(r, text='Итого 999 ₽') for r, _ in candidates if r['id'] == '90802'}

        with patch('mail_lens.template_checks.recover_rows', side_effect=recover):
            report = api.scan(None)
        coverage = report['coverage']
        self.assertNotIn('evidence_failed', coverage)
        self.assertEqual((coverage['amounts_conflict'], coverage['orders_matched']), (1, 1))
        operation, = report['operations']
        self.assertEqual(operation['amount'], 99900)
        self.assertTrue(operation['evidence_conflict'])
        self.assertNotIn(key('purchase', 'Яндекс Маркет', '876543'), str(report))
        self.assertNotIn('876543', str(report))
        self.assertCountEqual(api.read, ['90801', '90802'])

    def test_explicit_total_checked_once_for_operation_even_with_two_receipts(self):
        rows = [message('Скидка 80 ₽\nИтого: 1\u202f234,56 ₽'), message('Оплачено | 1234.56 RUB', 'copy')]
        report = {'operations': [payment('source', 'copy')]}
        counts = evidence.verify(report, rows, {})
        self.assertEqual(counts, {'amounts_matched': 1, 'amounts_unknown': 0, 'amounts_conflict': 0,
                                  'orders_matched': 0, 'orders_unknown': 0, 'orders_conflict': 0})
        self.assertEqual(report, {'operations': [payment('source', 'copy')]})

    def test_differing_currency_sign_or_amount_flags_the_operation_without_changing_money(self):
        for field in ('Amount paid: USD 1234.56', 'Возвращено: 1 234,56 руб.', 'Итого 1250 ₽'):
            with self.subTest(field=field):
                op = payment('source')
                counts = evidence.verify({'operations': [op]}, [message(field)], {})
                self.assertEqual(counts['amounts_conflict'], 1)
                self.assertEqual(op, dict(payment('source'), evidence_conflict=True))

    def test_return_qr_confirms_only_a_real_refund_in_the_receipt_currency(self):
        check = FiscalQR('1111111111', '120', '347', 123456, 2)
        row = message('Возврат прихода', _fiscal_qr=frozenset({check}))
        op = payment('source', amount=-123456)
        report = {'operations': [op]}
        self.assertEqual(evidence.verify(report, [row], {})['amounts_matched'], 1)
        op['amount'] *= -1
        self.assertEqual(evidence.verify(report, [row], {})['amounts_conflict'], 1)
        op['amount'] *= -1
        self.assertEqual(evidence.verify(report, [row], {})['amounts_matched'], 1)
        self.assertNotIn('evidence_conflict', op)

    def test_ambiguous_documents_and_promises_do_not_confirm_a_payment(self):
        for row in (message('Стоимость 1 234,56 ₽'), message('Оплата не прошла\nОплачено 1 234,56 ₽'),
                    message('Итого 100 ₽\nИтого 1234,56 ₽'), message('Итого: 1234,56'),
                    message('Оплачено −1234,56 ₽'), message('Итого 1,234 ₽'),
                    message('Скидка. К оплате 1234,56 ₽'), message('Итого 1234,56 ₽', medical=True),
                    message('Итого 1234,56 ₽', mid='other'), message('Итого 1234,56 ₽', sent=True),
                    message('Пример чека', _fiscal_qr=frozenset({FiscalQR('1111111111','1','2',123456,1)})),
                    message('Название', _fiscal_qr=frozenset({FiscalQR('1111111111','1','2',123456,0)}))):
            with self.subTest(row=row):
                counts = evidence.verify({'operations': [payment('source')]}, [row], {})
                self.assertEqual(counts['amounts_unknown'], 1)

    def test_unsettled_or_shared_records_stay_unverified(self):
        ops = [payment('source', status='review'), payment('source', status='pending'),
               payment('shared'), payment('shared')]
        rows = [message('Оплачено 1234,56 ₽'), message('Итого 1234,56 ₽', mid='shared')]
        self.assertEqual(evidence.verify({'operations': ops}, rows, {})['amounts_unknown'], 4)

    def test_receipt_requires_consistent_direction_and_no_unpaid_or_ambiguous_values(self):
        sale = FiscalQR('1111111111', '120', '347', 123456, 1)
        refund = FiscalQR('1111111111', '121', '348', 123456, 2)
        for row in (message('Возврат прихода\nИтого: 1234,56 ₽', _fiscal_qr=frozenset({sale})),
                    message('Итого: 1234,56 ₽', _fiscal_qr=frozenset({sale, refund})),
                    message('Платёж отменён\nИтого: 1234,56 ₽'),
                    message('Итого: 1234,56 ₽', subject='Предварительный расчёт'),
                    message('Сумма возврата: 1234,56 ₽', subject='Возврат в обработке')):
            with self.subTest(row=row):
                counts = evidence.verify({'operations': [payment('source')]}, [row], {})
                self.assertEqual(counts['amounts_unknown'], 1)

    def test_attachments_and_multiple_receipts_must_agree(self):
        op = payment('source', 'copy', amount=-7299, currency='EUR')
        rows = [message('См. вложение', _attachment_texts=('Amount refunded:\n€ 72.99',))]
        self.assertEqual(evidence.verify({'operations': [op]}, rows, {})['amounts_matched'], 1)
        rows.append(message('Возврат прихода\nИтого: 73 EUR', 'copy'))
        self.assertEqual(evidence.verify({'operations': [op]}, rows, {})['amounts_conflict'], 1)


class OrderChecks(unittest.TestCase):
    def test_numeric_order_in_a_subject_without_a_number_sign_needs_a_status(self):
        order = dict(title='Магазин', kind='order', sources=[key('mail', 'source')])
        report = {'shopRecords': [order]}
        codes = {id(order): key('purchase', 'Магазин', '12345678901')}
        for header in ['Заказ 12345678901 принят', 'Ваш заказ 12345678901 готов к выдаче',
                       'Доставили заказ 12345678901', 'Подтверждение заказа 12345678901',
                       'Заказ 12345678901 ждёт в пункте выдачи', 'Вы забрали заказ 12345678901']:
            counts = evidence.verify(report, [message('',subject=header)], codes)
            self.assertEqual(counts['orders_matched'], 1, header)
        for header in ['Оплачен заказ 12345678901 ₽', 'Заказ 12345678901 и 12345678902 принят',
                       'Заказ 12345678901', 'Мы приняли заказ 12345678901 рублей']:
            counts = evidence.verify(report, [message('',subject=header)], codes)
            self.assertEqual(counts['orders_unknown'], 1, header)

    def test_ignore_unrelated_numbers_one_source_for_several_orders_and_orders_without_a_key(self):
        order = dict(title='Магазин', kind='order', sources=[key('mail', 'source')])
        report = {'shopRecords': [order, dict(kind='receipt'), dict(kind='return')]}
        codes = {id(order): key('purchase', 'Магазин', '123456')}
        for sample in ['Чек № 123456', 'Номер заказа: 123456 ₽', 'Заказ № 123456 и № 654321',
                       'Номер заказа: 123456\nЗаказ №654321', 'Заказ № 2026-03-16', 'Order notice123456']:
            with self.subTest(sample=sample):
                counts = evidence.verify(report, [message(sample)], codes)
                self.assertEqual(counts['orders_unknown'], 1)
                self.assertNotIn('evidence_conflict', order)
        row = message('Order number: 123456')
        self.assertEqual(evidence.verify(report, [row], {})['orders_unknown'], 1)
        other = dict(order)
        report['shopRecords'].append(other)
        codes[id(other)] = key('purchase', 'Магазин', '654321')
        self.assertEqual(evidence.verify(report, [row], codes)['orders_unknown'], 2)

    def test_original_order_number_compared_to_group_key_without_exposing_either(self):
        rows = [dict(message('', subject='Заказ № 876543 оформлен'), sender='shop@market.yandex.ru')]
        codes = {}
        report = insights.decorate(engine.report(rows, today='2026-03-05'), rows, order_codes=codes)
        order, = report['shopRecords']
        self.assertEqual(codes[id(order)], key('purchase', 'Яндекс Маркет', '876543'))
        self.assertNotIn(codes[id(order)], str(report))
        self.assertNotIn('876543', str(report))
        self.assertEqual(evidence.verify(report, rows, codes)['orders_matched'], 1)
        rows[0]['subject'] = 'Заказ № 765432 оформлен'
        self.assertEqual(evidence.verify(report, rows, codes)['orders_conflict'], 1)
        self.assertTrue(order['evidence_conflict'])

    def test_ozon_checks_visible_numbers_even_when_the_receipt_has_a_hidden_key(self):
        row = dict(message('Заказ № 12345678-0001-2', subject='Ваш электронный чек'),
                   sender='order@ozon.ru', ozon_ref=dict(kind='order', receipt=key('receipt'),
                       code=key('purchase', 'Ozon', '12345678-0001')))
        codes = {}
        report = insights.decorate(engine.report([row], today='2026-03-05'), [row], order_codes=codes)
        order, = report['ozonOrders']
        self.assertEqual(codes, {id(order): row['ozon_ref']['code']})
        self.assertNotIn(row['ozon_ref']['code'], str(report))
        self.assertEqual(evidence.verify(report, [row], codes)['orders_matched'], 1)
        row['text'] = 'Чек во вложении'
        self.assertEqual(evidence.verify(report, [row], codes)['orders_unknown'], 1)
