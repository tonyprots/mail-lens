"""Статусы, цены корзины и привязка групповых уведомлений на учебных данных."""
import json
import unittest

from mail_lens import insights, mailbox, orders, standalone
from mail_lens.intake import key


DAY='2026-07-18'


def notice(domain,head,body='',i=1):
    return dict(sender='notify-orders@'+domain,subject=head,text=body,id=str(82300+i),
                date=f'2026-05-{i:02}',is_read=True)


def collect(*rows):
    chosen=[row for row in rows if mailbox.category(dict(row,text=''))]
    chosen_ids={row['id'] for row in chosen}
    loaded=[row if row['id'] in chosen_ids else dict(row,text='') for row in rows]
    data=mailbox._detail_report(chosen,DAY,{})
    return standalone.snapshot(insights.decorate(data,loaded,link=True))


class StoreChains(unittest.TestCase):
    def test_receipt_word_order_and_negation(self):
        for domain in ('sela.ru','other-store.example'):
            for head in ('Выдан заказ №238732','Вы получили заказ №238732',
                         'Заказ №238732 выдан','Вы забрали свой заказ №238732'):
                with self.subTest(head=head,domain=domain):
                    item,=collect(notice(domain,head))['shopRecords']
                    self.assertEqual(item['status'],'delivered')
            for head in ('Ваш заказ №238732 не выдан','Не выдан заказ №238732',
                         'Вы не получили заказ №238732','Будет выдан заказ №238732',
                         'Вы получили заказ №238732?', 'Получите заказ №238732 со скидкой',
                         'Заказ №238732 будет доставлен', 'Заказ №238732 не готов к выдаче'):
                with self.subTest(head=head,domain=domain):
                    self.assertIsNone(orders.order_fact(notice(domain,head)))

    def test_paid_and_delivered_follow_one_number_and_a_reminder_is_not_a_purchase(self):
        for paid in ('Оплачен заказ №238732','Ваш заказ №238732 оплачен'):
            row=notice('periodica.press',paid,'Доставка. Итого 630 ₽.',2)
            order,=collect(row)['shopRecords']
            self.assertEqual((order['title'],order['status'],order['amount']),('Periodica','paid',63000))
            result=collect(notice('periodica.press','Доставлен заказ №238732',i=4),
                           row,notice('periodica.press','Заказ №238732 принят'),
                           notice('periodica.press','Оплатите заказ №238733','Итого 730 ₽.',3))
            self.assertEqual(result['order_count'],1)
            order,=result['shopRecords']
            self.assertEqual((order['status'],order['amount'],len(order['sources'])),('delivered',63000,3))
            self.assertEqual([o['amount'] for o in result['operations'] if o['status']=='confirmed'],[63000])

    def test_clothing_order_matches_a_receipt_by_seller_and_number_only(self):
        for shop,domain in (('ZARINA','zarina.ru'),('befree','befree.ru'),('SELA','sela.ru')):
            with self.subTest(shop=shop):
                placed=notice(domain,'Принят ваш заказ №238732')
                ready=notice(domain,'Заказ готов к выдаче','Номер заказа 238732. Итоговая стоимость 980 ₽.',2)
                item,=collect(ready,placed)['shopRecords']
                self.assertEqual((item['title'],item['status'],item['amount'],item['checkoutRUB']),
                                 (shop,'ready',None,98000))
                receipt=notice('ofd.ru','Кассовый чек','Продавец: '+shop+'\nНомер заказа 238732. Итого 980 ₽.',3)
                item,=collect(ready,receipt,placed)['shopRecords']
                self.assertEqual((len(item['sources']),item['amount'],item['status']),(3,98000,'ready'))
                other=dict(receipt,text=receipt['text'].replace('Номер заказа 238732. ',''))
                result=collect(ready,other,placed)
                self.assertEqual({r['kind']:r['amount'] for r in result['shopRecords']},
                                 {'receipt':98000,'order':None})
                self.assertFalse(collect(placed,ready,notice(domain,'Отменён заказ №238732',i=3))['order_count'])

    def test_explicit_stage_and_payment_can_arrive_in_separate_notices(self):
        paid=notice('zarina.ru','Оплата прошла','Номер заказа 238732. Итого 390 ₽.')
        for update in (notice('zarina.ru','Заказ готов к выдаче №238732',i=2),
                       notice('zarina.ru','Заказ №238732 доставлен в пункт выдачи',i=2),
                       notice('zarina.ru','Ваш заказ №238732','Статус: готов к выдаче.',2)):
            item,=collect(paid,update)['shopRecords']
            self.assertEqual((item['status'],item['amount'],len(item['sources'])),('ready',39000,2))
        receipt=notice('sela.ru','Кассовый чек','Возврат прихода по заказу №238731. Итого 390 ₽.')
        result=collect(receipt)
        self.assertFalse(result['order_count'])
        record,=result['shopRecords']
        self.assertEqual((record['kind'],record['amount']),('return',-39000))

    def test_gateway_only_enriches_a_known_order_with_matching_references(self):
        order=notice('zarina.ru','Заказ №823612 готов к выдаче',i=2)
        body='Продавец: ZARINA\nНомер заказа 823612. Оплата прошла. Итого 610 ₽.'
        paid=notice('pay.yandex.ru','Платёж прошёл',body)
        self.assertFalse(collect(paid)['order_count'])
        for rows in [(order,paid),(paid,order)]:
            item,=collect(*rows)['shopRecords']
            self.assertEqual((item['amount'],item['status'],len(item['sources'])),(61000,'ready',2))
        for other in (body.replace('823612','823613'),body.replace('ZARINA','SELA')):
            item,=collect(order,dict(paid,text=other))['shopRecords']
            self.assertIsNone(item['amount'])
        conflict,=collect(dict(order,text='Итого 420 ₽.'),paid)['shopRecords']
        self.assertIsNone(conflict['amount'])

    def test_purchase_confirmation_needs_a_number_but_not_a_price(self):
        for domain in ('airalo.com','data-service.example'):
            confirmation=notice(domain,'Thank you for your purchase','Order number 481237. Total USD 12.00')
            self.assertEqual(mailbox.category(dict(confirmation,text='')),'money')
            for body in ('Order number 481237.',confirmation['text']):
                item,=collect(dict(confirmation,text=body))['shopRecords']
                self.assertEqual(item['kind'],'order')
                self.assertNotIn('481237',json.dumps(item))
                if domain=='airalo.com' and 'Total' in body:
                    self.assertEqual((item['status'],item['amount'],item['currency']),('paid',1200,'USD'))
            for row in (dict(confirmation,text='Total USD 12.00'),
                        dict(confirmation,subject='Your order information'),
                        dict(confirmation,text='Order number 481237. Payment failed.'),
                        dict(confirmation,text='Order number 481237. Payment was declined.'),
                        dict(confirmation,text='Order number 481237. Order number 481238.')):
                self.assertFalse(collect(row)['order_count'])
            self.assertFalse(collect(confirmation,notice(domain,'Order #481237 canceled',i=2))['order_count'])

    def test_confirmed_refund_is_not_an_additional_order(self):
        purchase=notice('airalo.com','Thank you for your purchase','Order number 481237. Amount paid USD 12.00')
        refund=notice('airalo.com','Your refund from Airalo','Order number 481237. Amount refunded USD 4.00',2)
        result=collect(purchase,refund)
        self.assertEqual(result['order_count'],1)
        self.assertEqual({r['kind']:r['amount'] for r in result['shopRecords']},{'order':1200,'return':-400})

    def test_partial_refund_for_numbered_order_keeps_original_purchase(self):
        for domain in ('airalo.com','data-service.example','sela.ru'):
            purchase=notice(domain,'Thank you for your purchase','Order number 481237. Amount paid USD 12.00')
            refund=notice(domain,'Refund issued for order #481237','Order number 481237. Amount refunded USD 4.00',2)
            for rows in [(purchase,refund),(refund,purchase)]:
                with self.subTest(domain=domain,first=rows[0]['subject']):
                    result=collect(*rows)
                    self.assertEqual(result['order_count'],1)
                    self.assertCountEqual([(r['kind'],r['amount']) for r in result['shopRecords']],
                                          [('order',1200),('return',-400)])
            rest=notice(domain,'Refund issued for order #481237','Order number 481237. Amount refunded USD 8.00',3)
            self.assertFalse(collect(purchase,refund,rest)['order_count'])
            self.assertFalse(collect(purchase,refund,notice(domain,'Order #481237 cancelled',i=4))['order_count'])

    def test_promotion_cannot_supply_a_status_or_hide_a_confirmed_purchase(self):
        body='Итого 630 ₽. Реклама. Подписка на новости. Выдан заказ №238799.'
        row=notice('periodica.press','Оплачен заказ №238732',body)
        item,=collect(row)['shopRecords']
        self.assertEqual(item['status'],'paid')
        self.assertFalse(collect(dict(row,subject='Информация о заказе №238732'))['order_count'])

    def test_group_notice_affects_only_existing_market_orders(self):
        rows=[notice('market.yandex.ru',f'Заказ №{n} принят',i=i)
              for n,i in ((983120,2),(983125,3))]
        for head,text in [('Заказы №983120 и №983125 подтверждены',''),
                          ('Оплата прошла','Заказ №983120. Заказ №983125. Итого 3900 ₽.'),
                          ('Заказы оформлены','Заказ №983120. Заказ №983125. Итого 470 ₽.'),
                          ('Заказ №983120 принят','Заказ №983125 принят.')]:
            grouped=notice('market.yandex.ru',head,text)
            with self.subTest(head=head):
                self.assertFalse(collect(grouped)['order_count'])
                result=collect(rows[1],grouped,rows[0])
                self.assertEqual(result['order_count'],2)
                self.assertEqual(len(result['shopRecords']),2)
                for item in result['shopRecords']:
                    self.assertEqual(len(item['sources']),2)
                    self.assertIn(key('mail',grouped['id']),item['sources'])
                    self.assertIsNone(item['amount'])
                self.assertNotIn('983120',json.dumps(result))
                self.assertEqual(collect(grouped,rows[0])['order_count'],1)
