"""Искусственные примеры чеков, заказов и самовывоза. Реальные только домены и ИНН магазинов."""
import unittest
from mail_lens import engine, insights, orders, retail, standalone


def notice(host,subject,text='',mid=1):
    return dict(sender='notice@'+host,subject=subject,text=text,id=str(83000+mid),date='2026-03-01')


def report(*rows):
    return standalone.snapshot(insights.decorate(engine.report(rows,today='2026-04-04'),rows,link=True))


class SpecialtyStores(unittest.TestCase):
    def test_directions_in_checkout_are_not_a_travel_expense(self):
        order=notice('pitergsm.ru','Новый заказ в магазине',
                     'Ваш заказ № 552277 от 12.02.2026 на сумму 35 000 ₽. Заказ оформлен. '
                     'Как доехать до пункта выдачи на автобусе.')
        data=report(order)
        purchase,=data['shopRecords']
        op,=data['operations']
        self.assertFalse(data['events'])
        self.assertEqual(purchase['checkoutRUB'],3500000)
        self.assertEqual((op['status'],op['category'],op['amount']),('pending','Покупки',3500000))

    def test_checkout_is_order_information_only(self):
        examples=[
            ('pitergsm.ru','Ваш заказ № 994433 оформлен',
             'Ваш заказ принят\n№ 994433 от 12.02.2026 10:11:12\nна сумму 20 500 ₽.','PiterGSM',2050000),
            ('pitergsm.ru','Новый заказ в магазине',
             'Ваш заказ № 1234 от 12.02.2026 10:20:30 на сумму 20 500 ₽. Ваш заказ успешно оформлен.',
             'PiterGSM',2050000),
            ('mirkubikov.ru','Ваш заказ № 2-777-0001 принят',
             '<div>Ваш заказ</div><div>Итого</div><div>1&nbsp;200 руб.</div>','Мир Кубиков',120000),
            ('simplewine.ru','Заказ № 111224 готов к выдаче','Итого 12 300 руб.','SimpleWine',1230000),
            ('simplewine.ru','Ваш заказ № 111224 оформлен','Сумма заказа: 12\u202f300,50 ₽','SimpleWine',1230050),
        ]
        for host,subject,body,shop,total in examples:
            with self.subTest(subject=subject):
                row=notice(host,subject,body+'\nСостав заказа\nТовар «Тестовое название»')
                data=report(row,dict(row,id='copy'))
                entry,=data['shopRecords']
                self.assertEqual((entry['title'],entry['kind'],entry['checkoutRUB']),(shop,'order',total))
                self.assertEqual((entry['amount'],entry['currency'],len(entry['sources'])),(None,'',2))
                self.assertNotIn('Тестовое название',str(entry))
                self.assertFalse(any(o['status']=='confirmed' for o in data['operations']))

    def test_ambiguous_prices_offers_receipts_and_unrelated_stores(self):
        first=notice('simplewine.ru','Заказ № 556677 оформлен','Сумма заказа 890 ₽')
        for rows in [(first,dict(first,id='second',text='Итого 910 руб.')),
                     (dict(first,text='Сумма заказа 890 ₽. Итого 910 ₽'),),
                     (dict(first,text='Сумма заказа 100 USD'),),
                     (dict(first,text='Рекомендуем ещё. Итого 890 ₽'),),
                     (dict(first,text='Сумма заказа 0 ₽'),),
                     (dict(first,text='Итого -199 ₽'),),
                     (dict(first,text='Итого 12 3 400 руб.'),),
                     (notice('pitergsm.ru','Ваш заказ № 112233 принят','Доставка при покупке на сумму 5000 ₽'),),
                     (notice('book24.ru','Заказ № 111224 оформлен','Итого 12 300 руб.'),),
                     (notice('simplewine.ru','Оплачен заказ № 111224','Итого 12 300 руб.'),)]:
            with self.subTest(rows=rows):
                entry,=report(*rows)['shopRecords']
                self.assertNotIn('checkoutRUB',entry)
        cancel=notice('simplewine.ru','Заказ № 556677 отменён',mid=3)
        self.assertFalse(report(first,cancel)['shopRecords'])

    def test_domain_and_number(self):
        examples=[('mirkubikov.ru','Мир Кубиков'),('mir-kubikov.ru','Мир Кубиков'),
                  ('podpisnie.ru','Подписные издания'),('pitergsm.ru','PiterGSM'),
                  ('zoloto585.ru','585 GOLD'),('585gold.ru','585 Золотой'),('585zolotoy.ru','585 Золотой'),
                  ('simplewine.ru','SimpleWine'),('hobbygames.ru','Hobby Games'),('mosigra.ru','Мосигра'),
                  ('book24.ru','Book24'),('sunlight.net','SUNLIGHT'),('sokolov.ru','SOKOLOV')]
        for host,shop in examples:
            with self.subTest(host=host):
                row=notice(host,'Заказ № 444222 оформлен')
                self.assertEqual(orders.order_fact(row)['title'],shop)
                self.assertIsNone(orders.order_fact(notice(host+'.example',row['subject'])))
                for subject in ['Заказ ждёт оплаты','Оцените ваш заказ № 444222','Оплатите заказ № 444222','Скидка на заказ № 444222']:
                    self.assertIsNone(orders.order_fact(notice(host,subject)))

    def test_piter_confirmation_is_one_unpaid_order(self):
        first=notice('pitergsm.ru','Новый заказ в магазине',
                     'Ваш заказ № 113355 от 12.02.2026 10:20:30 на сумму 20 000 ₽. Заказ оформлен. Оплата при получении.')
        second=notice('pitergsm.ru','Изменение заказа',
                      'Ваш заказ принят в обработку № 113355. Дата 12.02.2026. Сумма 20 000 ₽',2)
        third=notice('pitergsm.ru','Ваш заказ №113355',mid=3)
        data=report(first,second,third)
        self.assertEqual(data['order_count'],1)
        order,=data['shopRecords']
        self.assertEqual((order['title'],order['amount'],len(order['sources'])),('PiterGSM',None,3))
        self.assertFalse(any(op['status']=='confirmed' for op in data['operations']))
        self.assertNotIn('113355',str(order))
        self.assertIsNone(orders.order_fact(dict(second,text='Ваш заказ принят. Чек № 555331')))

    def test_cubes_scoped_format_and_duplicate(self):
        first=notice('mirkubikov.ru','Ваш заказ № 2-777-0001 принят')
        second=notice('mir-kubikov.ru','Новый заказ','Ваш заказ № 2‑777‑0001 на сумму 8 100 ₽',2)
        data=report(first,second)
        order,=data['shopRecords']
        self.assertEqual((order['title'],order['amount'],len(order['sources'])),('Мир Кубиков',None,2))
        self.assertEqual(data['order_count'],1)
        cancel=notice('mirkubikov.ru','Заказ № 2-777-0001 отменён',mid=3)
        self.assertFalse(report(first,cancel)['marketOrders'])
        self.assertIsNone(orders.order_fact(dict(first,sender='notice@book24.ru')))
        for value in ('2-03-2026','2-777-00019','2.03.2026','2-777-0001 ₽'):
            self.assertIsNone(orders.order_fact(dict(first,subject='Ваш заказ № '+value)))

    def test_shop_identified_by_receipt_only(self):
        sellers={'ООО «Комплект-Подписные издания»':'Подписные издания','ООО «Икстрим»':'Мир Кубиков',
                 '585*ЗОЛОТОЙ':'585 Золотой','585GOLD':'585 GOLD','PiterGSM':'PiterGSM',
                 'ВКонтакте Магазин':'Магазин ВКонтакте','SimpleWine':'SimpleWine','Симпл Вайн':'SimpleWine',
                 'www.mirkubikov.ru':'Мир Кубиков','www.zoloto585.ru':'585 GOLD'}
        for merchant,title in sellers.items():
            for host in ['ofd.kontur.ru','receipt.platformaofd.ru','yookassa.ru','yoomoney.ru']:
                with self.subTest(merchant=merchant,host=host):
                    row=notice(host,'Кассовый чек','Продавец: '+merchant+'\nИтого 250 ₽')
                    self.assertEqual(orders.market(row),title)
                    self.assertIsNone(orders.order_fact(row))
                    self.assertFalse(orders.market(dict(row,sender='mail@'+host+'.example')))
        for inn,title in [('7841330634','Подписные издания'),('7723875857','Мир Кубиков')]:
            self.assertEqual(retail.receipt_shop('ofd.kontur.ru','Ваш чек','ИНН пользователя: '+inn),title)
        for host in ('yookassa.ru','yoomoney.ru','money.yandex.ru'):
            payment=notice(host,'Платёж прошёл','Кассовый чек\nПолучатель платежа: Подписные издания\nИтого 250 ₽')
            entry,=report(payment)['shopRecords']
            self.assertEqual((entry['kind'],entry['title']),('receipt','Подписные издания'))
            for body in ['Получатель платежа: Подписные издания','Кассовый чек\nТовар: LEGO Мир Кубиков',
                         'Реклама. Кассовый чек\nМагазин: Буквоед']:
                self.assertFalse(orders.market(dict(payment,text=body)))

    def test_vk_only_store(self):
        for host,subject in [('vk.com','Ваш заказ в магазине ВКонтакте № 124589 оформлен'),
                             ('store.vk.com','Ваш заказ № 124589 принят'),('vk.ru','VK Store. Заказ №124589 принят')]:
            self.assertEqual(orders.order_fact(notice(host,subject))['title'],'Магазин ВКонтакте')
        for subject in ['Заказ №124589 принят','VK Музыка. Ваш чек','Сообщение. VK Store. Заказ №124589 принят']:
            self.assertFalse(orders.order_fact(notice('vk.com',subject)))

    def test_avito_alerts_are_not_transactions(self):
        for text,kind in [('Покупатель оформил самовывоз','seller_pickup'),
                          ('Скоро к вам приедет покупатель. Узнать, как принять покупку','seller_visit'),
                          ('К вам едет покупатель. Как передать покупку','seller_visit')]:
            item,=report(notice('avito.ru',text))['shopRecords']
            self.assertEqual(item['status'],kind)
        rows=[notice('avito.ru','Заказ в пути','Получите посылку в пункте выдачи. Заберите товар в среду.'),
              notice('avito.ru','Покупатель выбрал самовывоз','',2),
              notice('avito.ru','Встреча с покупателем','Дождитесь покупателя. К вам едет покупатель.',3)]
        data=report(*rows)
        self.assertFalse(data['marketOrders'] or data['order_count'] or data['operations'])
        self.assertEqual({e['status'] for e in data['shopRecords']},{'pickup','seller_pickup','seller_visit'})
        self.assertTrue(all(e['kind']=='delivery' and e['amount'] is None for e in data['shopRecords']))
        for subject in ('Как узнать, что к вам едет покупатель?', 'Покупатель выбрал самовывоз и отменил заказ',
                        'Покупатель оплатил заказ', 'Вы отправили товар'):
            self.assertFalse(report(notice('avito.ru',subject))['shopRecords'])
