"""Проверки на искусственных письмах. ИНН относятся только к публичным организациям."""
import unittest
from mail_lens import orders, retail


def notice(subject,text='',host='avito.ru',mid=1):
    return dict(subject=subject,text=text,sender='notify@'+host,date='2026-03-01',id=str(71000+mid))


def report(*rows):
    data={'asof':'2026-04-04'}
    orders.attach(data,rows)
    return data


class ShopsByEvidence(unittest.TestCase):
    def test_prepayment_in_subject(self):
        pre=notice('Кассовый чек на предоплату','Итого 150 ₽',host='vkusvill.ru')
        final=notice('Кассовый чек. Полный расчёт','Итого 150 ₽. Наличными 0.00 Безналичными 0.00 Зачёт предоплаты 150.00',host='vkusvill.ru',mid=2)
        self.assertEqual([x['status'] for x in report(pre,final)['shopRecords']],['advance','settled'])

    def test_receipt_identity(self):
        examples={'ИНН пользователя (1018): 7734443270':'ВкусВилл',
                  'ИНН: 7814148471':'Лента','ИНН ККТ: 9714053621':'Wildberries',
                  'Торговая точка: ГиперЛента':'Лента',
                  'Пользователь ККТ: ООО «Умный Ритейл»':'Самокат',
                  'ИТОГ 710 ₽\nАО ТД Перекресток\nИНН 0000000000':'Перекрёсток',
                  'Место осуществления расчётов: https://lavka.yandex.ru/':'Яндекс Лавка'}
        for field,title in examples.items():
            with self.subTest(field=field):
                self.assertEqual(retail.receipt_shop('ofd.ru','Кассовый чек',field),title)
        for field in ['ИНН покупателя 7734443270','ИНН: 781414847111','Реклама. ИНН 7814148471',
                      'ИНН: 9714053621\nПродавец: ВкусВилл','Ссылка: https://lenta.ru/']:
            self.assertFalse(retail.receipt_shop('ofd.ru','Кассовый чек',field))

    def test_order_not_seller_alert(self):
        for host,description in [('wb.ru','Заказ в WB № WB-334411'),('vkusvill.ru','Заказ во ВкусВилле № 334411'),
                                 ('lenta.com','Заказ в Лента Онлайн № 334411'),('eda.yandex.ru','Заказ в Яндекс Еде № 334411'),
                                 ('perekrestok.ru','Заказ с номером 334411'),('samokat.ru','Заказ в Самокате № 334411')]:
            with self.subTest(host=host):
                msg=notice(description+' оформлен',host=host)
                self.assertIsNotNone(orders.order_fact(msg))
                self.assertFalse(report(msg,notice(description+' отменён',host=host,mid=2))['marketOrders'])
        self.assertIsNone(orders.order_fact(notice('Заказ № 334411 принят',host='suppliers.wildberries.ru')))

    def test_avito_role(self):
        for lead,kind,status in [('Покупатель получил товар','sale','sale'),
                                 ('Продавец отправил ваш заказ','order','delivered'),
                                 ('Заберите посылку','order','ready'),
                                 ('','delivery','dispatch')]:
            with self.subTest(lead=lead):
                data=report(notice('Заказ № 556677 доставлен',lead))
                entry,=data['shopRecords']
                self.assertEqual((entry['kind'],entry['status']),(kind,status))
                self.assertEqual(data['order_count'],int(kind=='order'))
        data=report(notice('Вы забрали заказ'))
        self.assertEqual(data['shopRecords'][0]['status'],'collected')
        self.assertEqual(data['order_count'],0)

    def test_avito_merge_and_exclusions(self):
        ambiguous=notice('Заказ № 557788 доставлен')
        sale=notice('Покупатель забрал заказ № 557788',mid=2)
        entry,=report(ambiguous,sale)['shopRecords']
        self.assertEqual((entry['kind'],len(entry['sources'])),('sale',2))
        for text in ['Покупатель оплатил заказ № 557788','Вы отправили товар','Передайте заказ курьеру',
                     'Когда покупатель забрал заказ?', 'Отправьте посылку покупателю']:
            self.assertFalse(report(notice(text))['shopRecords'])
        data=report(notice('Ваш заказ № 556677 принят'),notice('Заказ № 556677 отменён',mid=2))
        self.assertFalse(data['shopRecords'])

    def test_avito_seller_stages(self):
        examples=[
            ('У вас новый заказ № 990021','','seller_new'),
            ('Заказ в пути','Заказ отправлен покупателю. Если покупатель получил товар, заберите деньги.','seller_sent'),
            ('Вы отправили заказ № 990021','','seller_sent'),
            ('Тестовая посылка уже прибыла в пункт выдачи','Если покупатель примет учебный заказ, появится отметка.','seller_ready'),
            ('Получите оплату за заказ № 990021','','seller_payout'),
            ('Покупатель отменил заказ № 990021','','seller_cancelled'),
            ('Покупатель вернул заказ № 990021','','seller_return'),
            ('Продавец отправил вашу посылку','','buyer_sent'),
            ('Вы вернули заказ продавцу','','buyer_return'),
        ]
        for title,body,status in examples:
            with self.subTest(status=status):
                result=report(notice(title,body))
                item,=result['shopRecords']
                self.assertEqual((item['kind'],item['status'],item['amount']),('delivery',status,None))
                self.assertFalse(result['marketOrders'])
                self.assertNotIn('990021',str(result))

    def test_avito_same_number_once(self):
        rows=[
            notice('У вас новый заказ № 990031'),
            notice('Заказ № 990031 в пути','Вы отправили заказ покупателю',mid=2),
            notice('Покупатель забрал заказ № 990031',mid=3),
            notice('Получите оплату за заказ № 990031',mid=4),
        ]
        for data in [report(*rows),report(*reversed(rows),rows[0])]:
            item,=data['shopRecords']
            self.assertEqual((item['kind'],item['status'],len(item['sources'])),('sale','sale',4))
            self.assertEqual([u['source'] for u in item['updates']],item['sources'])
            self.assertEqual({u['status'] for u in item['updates']},{'seller_new','seller_sent','sale','seller_payout'})
            self.assertFalse(data['marketOrders'])
        returned,=report(*rows,notice('Покупатель вернул заказ № 990031',mid=5))['shopRecords']
        self.assertEqual((returned['status'],len(returned['sources'])),('seller_return',5))
        self.assertEqual(len(report(*rows,notice('Покупатель забрал заказ № 990032',mid=6))['shopRecords']),2)

    def test_avito_buyer_returns_and_isolated_alerts(self):
        order=notice('Ваш заказ № 990041 принят')
        sent=notice('Продавец отправил заказ № 990041',mid=2)
        refund=notice('Вы вернули заказ № 990041 продавцу',mid=3)
        self.assertEqual(report(order,sent)['order_count'],1)
        for data in (report(order,sent,refund),report(refund,sent,order)):
            self.assertEqual(data['order_count'],0)
            returned,=data['shopRecords']
            self.assertEqual(returned['status'],'buyer_return')
            self.assertEqual({u['status'] for u in returned['updates']},{'ordered','buyer_sent','buyer_return'})
        data=report(notice('Покупатель выбрал самовывоз'),notice('К вам едет покупатель',mid=2))
        self.assertEqual(len(data['shopRecords']),2)
        self.assertFalse(data['marketOrders'])

    def test_avito_no_hypothetical_sales(self):
        for title in ['Заказ № 990042 не доставлен покупателю','Заказ будет отправлен покупателю',
                      'Если покупатель получил заказ, ждите выплаты','Покупатель забрал тестовый заказ?',
                      'Получите оплату быстрее со скидкой','Как отправить заказ покупателю',
                      'Покупатель не забрал заказ','Вы не вернули заказ продавцу']:
            with self.subTest(title=title):
                self.assertFalse(report(notice(title))['shopRecords'])
        self.assertFalse(report(notice('Покупатель забрал товар № 990046',host='avito.ru.example'))['shopRecords'])
        for title in ('Не получилось продать', 'Пример уведомления о продаже', 'Продажа не состоялась',
                      'Сделка сорвалась', 'Не удалось подтвердить продажу'):
            with self.subTest(title=title):
                self.assertFalse(report(notice(title,'Поздравляем с продажей учебного образца'))['shopRecords'])
        for body in ('Если отправили товар, дождитесь оплаты.', 'Когда покупатель забрал заказ, нажмите кнопку.',
                     'Памятка. Если покупатель получил заказ, деньги поступят позднее.'):
            with self.subTest(body=body):
                self.assertFalse(report(notice('Справка',body))['shopRecords'])

    def test_avito_events_use_source_date(self):
        first=notice('Продавец отправил заказ № 990055')
        second=dict(notice('Ваш заказ № 990055 готов к выдаче',mid=2),date='2026-03-06')
        last=dict(notice('Вы забрали заказ № 990055',mid=3),date='2026-03-07')
        data=report(last,first,second)
        item,=data['shopRecords']
        self.assertEqual(data['order_count'],1)
        self.assertEqual([u['date'] for u in item['updates']],[r['date'] for r in (first,second,last)])
        self.assertEqual([u['status'] for u in item['updates']],['buyer_sent','ready','collected'])
        for source,update in zip(item['sources'],item['updates']):
            self.assertEqual(set(update),{'date','source','status'})
            self.assertEqual(update['date'],data['sources'][source]['date'])
            self.assertEqual(update['source'],source)
        self.assertNotIn('updates',report(first,dict(first,id='445777'))['shopRecords'][0])

    def test_avito_body_order_number(self):
        body='Номер заказа: 990051'
        sent=notice('Продавец отправил ваш заказ',body)
        self.assertEqual(report(sent)['order_count'],1)
        for title in ('Вы получили заказ № 990052','Покупатель забрал заказ № 990052'):
            data=report(notice(title,body))
            self.assertFalse(data['shopRecords'] or data['marketOrders'])
        self.assertFalse(report(notice('Статус заказа','Ваш заказ № 990051 не доставлен'))['shopRecords'])
        data=report(notice('Статус заказа','Поздравляем с продажей учебного образца.'))
        self.assertEqual(data['shopRecords'][0]['kind'],'sale')
