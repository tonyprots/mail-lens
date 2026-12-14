"""Связь чека с покупкой или Premium проверяется до подсчёта заказов."""
import unittest

from mail_lens import orders
from mail_lens.intake import key
from mail_lens.ozon import receipt_ref


_ASOF = '2026-12-14'
_ORDER = '12345678-0001'
_PLAN = 'PREM-1234567-8-123456789'


def receipt(uid=1, code=_ORDER, **fields):
    doc = f'abcdef01-2345-6789-0123-{uid:012d}'
    ref = receipt_ref(f'https://ozon.ru/my/e-check/download/A1b2-{code}-{doc}-1-0')
    row = dict(sender='shop@info.ozon.ru', id=str(uid), date='2026-10-02',
               subject='Ваш электронный чек', text='Скачать чек', ozon_ref=ref)
    return row | fields


class OzonOrders(unittest.TestCase):
    def test_receipt_pair_and_shipment_share_one_order(self):
        first = receipt(date='2026-09-30')
        second = receipt(2, text=f'Заказ №{_ORDER}-2 выдан')
        delivery = receipt(3, subject=f'Заказ №{_ORDER}-1 в пути')
        del delivery['ozon_ref']
        self.assertEqual(orders.ozon_receipt(first), first['ozon_ref'])
        self.assertEqual(orders.order_fact(first)['code'], orders.order_fact(delivery)['code'])
        rows = [second, first, delivery, first, receipt(4, '12345678-0002')]
        self.assertEqual(orders.orders_by_year(rows, _ASOF, monthly=True), [
            dict(title='Ozon', year='2026', count=2, receipts=3, months=[0]*8+[1, 1, 0, 0])])
        cancelled = dict(delivery, id='5', subject=f'Заказ №{_ORDER} отменён')
        self.assertFalse(orders.orders_by_year([cancelled, first, second], _ASOF))

    def test_premium_stays_out_of_order_and_receipt_totals_even_with_cached_fact(self):
        plan = receipt(2, _PLAN)
        renewal = receipt(3, _PLAN, text='Оплата подписки Ozon Premium')
        for row in (plan, renewal):
            self.assertEqual(orders.ozon_receipt(row), row['ozon_ref'])
            self.assertIsNone(orders.order_fact(row))
        old = orders.order_fact(receipt(4, '12345678-0002'))
        totals = orders.orders_by_year([receipt(), plan, renewal], _ASOF,
                                      {key('mail', '2'): {'fact': old}})
        self.assertEqual(totals, [dict(title='Ozon', year='2026', count=1, receipts=1)])

    def test_conflicts_cannot_fall_back_to_cached_or_printed_order(self):
        other = '12345678-0002'
        old = orders.order_fact(receipt(ozon_ref=None, subject='Заказ №123456 принят'))
        for row in [receipt(subject=f'Чек по заказу {other}'), receipt(text=f'Ваш заказ {other}'),
                    receipt(subject=f'Чек по заказу {_ORDER}', text=f'Заказ №{other}'),
                    receipt(text=f'Заказ №{_ORDER} и {other}'), receipt(code=_PLAN, text=f'Заказ №{_ORDER}'),
                    receipt(text='Оплата подписки Ozon Premium')]:
            self.assertIsNone(orders.ozon_receipt(row))
            self.assertIsNone(orders.order_fact(row))
            self.assertFalse(orders.orders_by_year([row], _ASOF, {key('mail', '1'): {'fact': old}}))

    def test_link_does_not_override_sender_date_or_receipt_checks(self):
        for code in (_ORDER, _PLAN):
            for fields in [dict(sender='shop@ozon.ru.example'), dict(sender='orders@bank.ozon.ru'),
                           dict(sender='bill@wb.ru'), dict(sent=True), dict(medical=True),
                           dict(date='2026-02-31'), dict(subject='Запрос на вход'),
                           dict(subject='Код подтверждения — чек'), dict(text='Мы вернули деньги'),
                           dict(text='Деньги возвращены на карту'), dict(text='Заказ отменён'),
                           dict(text='Скачать чек. '+'Описание '*90+'Возврат прихода'),
                           dict(subject='Ваш чек на возврат'), dict(text='Возврат прихода'),
                           dict(subject='Чек и промокод на скидку'), dict(subject='Fwd: Ваш чек'),
                           dict(subject='Чек-лист подарков'), dict(subject='Чек коррекции'),
                           dict(ozon_ref='bad'), dict(ozon_ref={'kind':'order','code':91})]:
                with self.subTest(code=code, fields=fields):
                    row = receipt(code=code, **fields)
                    self.assertIsNone(orders.ozon_receipt(row))
                    self.assertIsNone(orders.order_fact(row))
                    self.assertFalse(orders.orders_by_year([row], _ASOF))

    def test_extra_exclusions_and_cutoff_still_win(self):
        for tag in ('return', 'subscription'):
            self.assertFalse(orders.orders_by_year([receipt()], _ASOF, {key('mail', '1'): {tag: True}}))
        self.assertFalse(orders.orders_by_year([receipt(date='2026-12-31')], _ASOF))
