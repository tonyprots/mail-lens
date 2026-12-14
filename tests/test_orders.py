import unittest

from mail_lens.intake import key
from mail_lens.orders import market, order_fact, orders_by_year, summary


def mail(subject, uid=1, domain='ozon.ru', day='2026-04-15', text='', **fields):
    return dict(id=str(uid),subject=subject,sender='orders@'+domain,date=day,text=text,**fields)


ASOF='2026-12-14'


class OrdersTest(unittest.TestCase):
    def test_shop_and_order_define_identity(self):
        rows=[mail('Заказ № 12345678 оформлен',1,'mail.market.yandex.ru'),
              mail('Заказ 12345678 доставлен',2,'market.yandex.ru'),
              mail('Заказ №12345678 принят',3,'wb.ru'),
              mail('Заказ №12345678 готов к выдаче',4,'wildberries.ru')]
        self.assertEqual(orders_by_year(rows,ASOF),[
            dict(year='2026',title='Wildberries',count=1,receipts=0),
            dict(year='2026',title='Яндекс Маркет',count=1,receipts=0)])
        self.assertNotIn('12345678',str(order_fact(rows[0])))

    def test_ozon_split_parcels_and_earliest_year(self):
        rows=[mail('В пути заказ 12345678-0012-1',day='2025-12-30'),
              mail('Заказ №12345678-0012-2 доставлен',2),
              mail('Чек к заказу № 12345678-0012',3),
              mail('Заказ собран',4,text='Заказ 12345678-0012-2 и заказ 12345678-0012-3'),
              mail('Заказ 12345678-0013-1 оформлен',5)]
        self.assertEqual(order_fact(rows[0])['code'],order_fact(rows[3])['code'])
        self.assertEqual(orders_by_year(reversed(rows),ASOF),[
            dict(year='2025',title='Ozon',count=1,receipts=0),
            dict(year='2026',title='Ozon',count=1,receipts=1)])

    def test_cancellation_and_future(self):
        ordered=mail('Заказ №12345678 оформлен')
        for label in ('Заказ №12345678 отменён','Отменили заказ №12345678','Отмена заказа 12345678'):
            with self.subTest(label=label):
                self.assertEqual(orders_by_year([mail(label,2),ordered],ASOF),[])
        future=mail('Заказ 12345678 отменён',2,day='2027-01-01')
        self.assertEqual(summary([order_fact(future),order_fact(ordered)],ASOF)[0]['count'],1)
        self.assertEqual(orders_by_year([ordered,mail('Изменение заказа',2,text='Заказ №12345678 отменен')],ASOF),[])

    def test_months_follow_first_confirmation_and_exclude_cancelled(self):
        rows=[
            mail('Заказ 12345678-0012-1 принят',1,day='2025-12-29'),
            mail('Заказ 12345678-0012-2 доставлен',2,day='2026-01-03'),
            mail('Заказ №12345678-0013 принят',3,day='2026-03-19'),
            mail('Заказ №12345678-0013 получен',4,day='2026-04-04'),
            mail('Кассовый чек',5,day='2026-05-02'),
            mail('Заказ №12345678-0014 принят',6,day='2026-06-05'),
            mail('Заказ №12345678-0014 отменён',7,day='2026-07-14'),
            mail('Заказ №12345678-0015 оформлен',8,day='2026-03-20'),
            mail('Заказ №12345678-0015 отменён',9,day='2027-01-05')]
        result=orders_by_year(reversed(rows),ASOF,monthly=True)
        self.assertEqual(result,[
            dict(year='2025',title='Ozon',count=1,receipts=0,months=[0]*11+[1]),
            dict(year='2026',title='Ozon',count=2,receipts=1,months=[0,0,2]+[0]*9)])
        self.assertEqual(orders_by_year(rows,ASOF),[{k:v for k,v in item.items() if k!='months'} for item in result])

    def test_receipt_only_shop_is_absent_for_that_year(self):
        first=mail('Ваш чек',1,'wb.ru','2026-01-05')
        rows=[first,first,mail('Чек',2,'wb.ru','2026-12-03'),mail('Чек возврата',3,'wb.ru','2026-05-01'),
              mail('Заказ №123456 получен',4,'wb.ru','2025-10-04'),
              mail('Заказ №234567 принят',5,'market.yandex.ru','2026-08-03'),
              mail('Заказ №345678 принят',6,'wb.ru','2026-10-10'),
              mail('Заказ №345678 отменён',7,'wb.ru','2026-10-25')]
        result=orders_by_year(rows,ASOF,monthly=True)
        self.assertEqual([(o['year'],o['title']) for o in result],[('2025','Wildberries'),('2026','Яндекс Маркет')])
        for item in result:
            self.assertEqual(len(item['months']),12)
            self.assertTrue(all(type(v) is int and v>=0 for v in item['months']))
            self.assertEqual(sum(item['months']),item['count'])

    def test_receipts_are_messages_not_orders(self):
        first=mail('Электронный чек № 123456')
        second=mail('Ваш чек',2,text='Чек к заказу № 234567.')
        self.assertEqual(orders_by_year([first,first,second,second],ASOF),[
            dict(year='2026',title='Ozon',count=1,receipts=2)])
        self.assertIsNone(order_fact(first))
        self.assertIsNone(order_fact(mail('Чек № 123456-123')))
        self.assertEqual(orders_by_year([mail('Чек-лист покупок')],ASOF),[])

    def test_ignored_messages(self):
        for label in ('Промокод на заказ 123456','Скидки на заказ 123456','Заказ 123456 не оплачен',
                      'Выгода на заказ 123456','Заказ 123456 оплата не прошла','Ваш заказ 123456 не удалось доставить',
                      'Ошибка оплаты заказа №123456','Возврат по заказу 123456','Чек коррекции к заказу №123456',
                      'Чек на возврат по заказу №123456','Re: Заказ №123456','Заказ №123456 можно отменить',
                      'Заказ 123456 не отменен','Заказ 12345 руб.','Заказ 12345,00 ₽','Заказ 12345.50',
                      'Заказ 12345 бонусов','Заказ 12345 USD','Заказ 12345%','Заказ 2026-02-20',
                      'Заказ 2026/12/14','Заказ 10.12.2026','Заказ №123456 и заказ №567890'):
            with self.subTest(label=label):
                self.assertIsNone(order_fact(mail(label)))
                self.assertEqual(orders_by_year([mail(label)],ASOF),[])

    def test_safety_and_sources(self):
        for row in (mail('Заказ №123456',medical=True),mail('Заказ №123456',sent=True),
                    mail('Заказ №123456',text='Анализы из клиники'),mail('Заказ №123456',domain='ozon.ru.example'),
                    mail('Заказ №123456',domain='bank.ozon.ru'),mail('Заказ №123456',domain='travel.ozon.ru')):
            self.assertFalse(market(row))
            self.assertEqual(orders_by_year([row],ASOF),[])
        self.assertIsNone(order_fact(mail('Заказ №123456',day='2026-02-31')))

    def test_cached_facts_do_not_override_exclusions(self):
        src=key('mail','1')
        row=mail('Ваш чек')
        fact=order_fact(mail('Заказ №123456'))
        self.assertEqual(orders_by_year([row],ASOF,{src:{'fact':fact}})[0]['count'],1)
        self.assertEqual(orders_by_year([row],ASOF,{src:{'fact':fact,'return':True}}),[])
        self.assertEqual(orders_by_year([mail('Чек на возврат')],ASOF,{src:{'fact':fact}}),[])
        self.assertEqual(orders_by_year([mail('Ваш чек',text='Возврат прихода по заказу №123456')],ASOF),[])
        self.assertEqual(orders_by_year([row],ASOF,{src:{'fact':dict(fact,title='Wildberries')}}),[])
