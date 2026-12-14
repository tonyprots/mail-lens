"""Один номер заказа может встречаться в нескольких чеках магазина."""
import json
import unittest

from mail_lens import engine, insights, ozon
from mail_lens.ozon import receipt_ref


def notice(n, day, *, premium=False, serial=1, doc=None):
    number = f'PREM-1234567-8-{123456789 + serial}' if premium else f'12345678-{serial:04d}'
    uuid = f'{doc or n:08x}-abcd-4567-89ab-0123456789ab'
    link = f'https://ozon.ru/my/e-check/download/Xy01-{number}-{uuid}-1-0'
    return dict(sender='shop@ozon.ru', subject='Электронный чек', date=day, id=str(100000+n),
                text='Скачать чек', is_read=True, ozon_ref=receipt_ref(link))


def report(*rows, today='2026-03-31', link=True):
    return insights.decorate(engine.report(rows, today=today), rows, link=link)


class ReceiptGroups(unittest.TestCase):
    def test_tariff_options_are_not_personal_payments(self):
        terms = dict(sender='shop@ozon.ru', subject='Новая цена Premium', id='101010', date='2026-03-20',
                     text='Ozon Premium. Новая цена. Стоимость подписки — 245 ₽ в месяц (345 ₽ в семейной подписке)')
        self.assertFalse(report(terms)['subscriptions'])
        data = report(terms,notice(7,'2026-03-21',premium=True))
        plan, = data['subscriptions']
        offer = plan['tariff_notice']
        self.assertEqual((offer['single'],offer['family']),(24500,34500))
        self.assertIn(offer['source'],data['mailLinks'])
        self.assertFalse(plan['amount'] or plan['renewals'] or plan['next_date'] or data['operations'])
        spoof = dict(terms,sender='fake@ozon.ru.example')
        self.assertNotIn('tariff_notice',report(spoof,notice(7,'2026-03-21',premium=True))['subscriptions'][0])

    def test_delivery_notices_link_to_order_without_becoming_new_orders_or_receipts(self):
        messages = []
        for n, status in enumerate(('Заказ принят','Доставка перенесена','Заказ доставлен')):
            row = dict(id=str(200030+n),date=f'2026-03-1{n}',sender='shop@ozon.ru',subject=status,text=status)
            ozon.capture(row,status,'<a href="https://www.ozon.ru/my/orderdetails/?order=12345678-0001">Заказ</a>')
            messages.append(row)
        data = report(*messages,notice(8,'2026-03-10'),notice(9,'2026-03-13'))
        self.assertEqual((data['order_count'],data['marketOrders'][0]['receipts']), (1,2))
        group, = data['ozonOrders']
        self.assertEqual([u['status'] for u in group['updates']],['accepted','delayed','delivered'])
        self.assertTrue(all(u['source'] in data['mailLinks'] for u in group['updates']))
        self.assertFalse(report(messages[1])['order_count'])

    def test_orders_and_premium_from_the_same_shop(self):
        data = report(notice(2,'2026-03-19'), notice(1,'2026-03-04'),
                      notice(3,'2026-03-25',serial=2), notice(4,'2026-03-26',serial=2,doc=3),
                      notice(5,'2026-02-26',premium=True), notice(6,'2026-02-26',premium=True),
                      notice(7,'2026-03-28',premium=True,serial=2))
        plan, = data['subscriptions']
        self.assertEqual((data['order_count'], data['marketOrders'][0]['receipts']), (2,4))
        self.assertEqual([(g['date'],len(g['sources'])) for g in data['ozonOrders']],
                         [('2026-03-25',1),('2026-03-04',2)])
        self.assertEqual((plan['title'],plan['status'],plan['history_only']),('Ozon Premium','possible',False))
        self.assertEqual([len(g['sources']) for g in plan['receipt_groups']],[1,2])
        self.assertFalse(plan['amount'] or plan['next_date'] or plan['renewals'] or data['operations'])
        refs = plan['sources'] + [s for group in data['ozonOrders'] for s in group['sources']]
        self.assertEqual(len(set(refs)),6)
        self.assertTrue(set(refs) <= data['mailLinks'].keys() <= data['sources'].keys())
        self.assertNotRegex(json.dumps(data),r'12345678-|PREM-|/my/e-check|ozon_ref|0123456789ab')

    def test_cancelled_and_future_orders_have_no_details(self):
        stop = dict(sender='shop@ozon.ru',date='2026-03-07',subject='Заказ 12345678-0001 отменён',id='200004')
        data = report(notice(1,'2026-03-04'),stop,notice(2,'2026-04-04',serial=2))
        self.assertFalse(data.get('ozonOrders') or data['order_count'])

    def test_old_receipts_do_not_make_a_subscription_active(self):
        data = report(notice(7,'2024-01-05',premium=True),link=False)
        plan, = data['subscriptions']
        self.assertTrue(plan['history_only'])
        self.assertFalse(plan['amount'] or data.get('mailLinks') or data['order_count'])

    def test_does_not_replace_an_explicit_charge_or_change_its_date(self):
        paid = dict(sender='shop@ozon.ru',date='2026-03-12',id='100021',
                    subject='Подписка Ozon Premium продлена на месяц',text='Списано 399 ₽')
        data = report(paid,notice(1,'2026-03-12',premium=True))
        plan, = data['subscriptions']
        self.assertEqual((plan['amount'],len(plan['renewals']),len(plan['receipt_groups'])),(39900,1,1))
        self.assertEqual(len(data['operations']),1)
