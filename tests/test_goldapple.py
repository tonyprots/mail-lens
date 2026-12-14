"""Искусственные письма магазина и оператора касс, без персональных данных."""
import unittest

from mail_lens import engine, insights, orders, retail, standalone


STORE='Золотое Яблоко'


def notice(host,subject,text='',number=1):
    return dict(sender='notice@'+host,subject=subject,text=text,id=str(77000+number),date='2026-04-04')


def report(*rows):
    return standalone.snapshot(insights.decorate(engine.report(rows,today='2026-04-11'),rows))


class GoldApple(unittest.TestCase):
    def test_numeric_and_alphanumeric_orders_across_statuses(self):
        examples=[
            'Ваш заказ в «Золотом Яблоке» № GA-456712 принят',
            'Заказ из Золотого Яблока № GA-456712 оформлен',
            'Заказ в интернет-магазине «Золотое Яблоко» № GA-456712 в пути',
            'Ваш заказ принят: № GA-456712',
            'Заказ Gold Apple #GA-456712 готов к выдаче',
            'Gold Apple. Your order #GA-456712 has been delivered',
        ]
        rows=[notice('mail.goldapple.ru',s,number=i) for i,s in enumerate(examples)]
        data=report(*rows)
        self.assertEqual(data['order_count'],1)
        entry,=data['shopRecords']
        self.assertEqual((entry['title'],entry['status'],len(entry['sources'])),(STORE,'delivered',len(rows)))
        self.assertFalse(data['operations'])
        self.assertNotIn('456712',str(entry))

    def test_storefront_and_cashbox_agree(self):
        first=notice('goldapple.ru','Заказ в Золотом Яблоке № 345612 готов к выдаче',
                     'Сумма заказа: 1 990,50 ₽\nРекомендуем товары на 300 ₽')
        entry,=report(first)['shopRecords']
        self.assertEqual((entry['checkoutRUB'],entry['amount']),(199050,None))
        receipt=notice('checkkontur.ru','Электронный чек',
                       'Кассовый чек\nПриход\nООО «Екатеринбург Яблоко»\nЗаказ № 345612\n'
                       '1. Парфюмерная вода Тестовый аромат 1 шт.\nИтого 1990,50 ₽. ФН 22441 ФД 15555',2)
        data=report(first,receipt)
        self.assertEqual(data['order_count'],1)
        entry,=data['shopRecords']
        self.assertEqual((entry['title'],entry['amount'],entry['currency'],len(entry['sources'])),(STORE,199050,'RUB',2))
        self.assertNotIn('checkoutRUB',entry)
        self.assertEqual(entry['summary'],'Парфюмерия')
        self.assertNotIn('Тестовый аромат',str(entry))
        op,=[o for o in data['operations'] if o['status']=='confirmed']
        self.assertEqual((op['title'],op['category'],op['amount']),(STORE,'Покупки',199050))

    def test_seller_fields_and_receipt_not_an_order(self):
        for field in ('Продавец: ООО «Екатеринбург Яблоко»','Организация: ЕКАТЕРИНБУРГ ЯБЛОКО',
                      'ООО "ЕКАТЕРИНБУРГ ЯБЛОКО"','ЕКАТЕРИНБУРГ ЯБЛОКО',
                      'Интернет-магазин: Gold Apple','Магазин: Золотое Яблоко',
                      'Адрес сайта продавца: https://www.goldapple.ru/',
                      'Сайт: https://goldapple.ru/checkout','Место расчетов: goldapple.ru'):
            with self.subTest(field=field):
                row=notice('receipt.platformaofd.ru','Кассовый чек № 657331',f'Приход\n{field}\nИтого 999 ₽')
                self.assertEqual(orders.market(row),STORE)
                self.assertIsNone(orders.order_fact(row))
                entry,=report(row)['shopRecords']
                self.assertEqual((entry['title'],entry['kind'],entry['summary']),(STORE,'receipt',''))
        for seller in ('Золотого Яблока','ООО «Екатеринбург Яблоко»','Gold Apple','goldapple.ru'):
            self.assertEqual(retail.receipt_shop('ofd.ru','Чек от '+seller+' на 1490 ₽'),STORE)
        self.assertEqual(retail.receipt_shop('ofd.ru','Чек на 890 ₽ от ЕКАТЕРИНБУРГ ЯБЛОКО'),STORE)

    def test_false_sellers(self):
        for field in ('Продавец: ООО «Другой»\n1. Золотое яблоко 1 шт.',
                      'Покупатель: ООО «Екатеринбург Яблоко»','Адрес: Екатеринбург, Яблоко',
                      'Реклама: магазин Золотое Яблоко','Сайт: https://goldapple.ru.example/',
                      'Продавец: Gold Apple\nМагазин: Лента','Продавец: ООО «Другой»\nТовар: Gold Apple',
                      'Клиент: Золотое Яблоко','Магазин: Екатеринбург Яблоко Сервис'):
            with self.subTest(field=field):
                self.assertFalse(retail.receipt_shop('ofd.ru','Кассовый чек',field))
        for header in ['Реклама. Чек от Gold Apple','Подарочная карта Золотого Яблока за чек',
                       'Чек. Покупатель: ООО «Екатеринбург Яблоко»',
                       'Скидка за чек в Золотом Яблоке','Чек за товар «Золотое яблоко»']:
            self.assertFalse(retail.receipt_shop('ofd.ru',header))

    def test_payment_error_is_neither_a_purchase_nor_a_charge(self):
        order='Заказ в Золотом Яблоке № GA-345612'
        for subject,body in ((f'Ошибка оплаты. {order}','Сумма платежа: 1 990 ₽'),
                             (order,'Ошибка при оплате. Сумма платежа: 1 990 ₽')):
            with self.subTest(subject=subject):
                row=notice('mail.goldapple.ru',subject,body)
                self.assertIsNone(orders.order_fact(row))
                data=report(row)
                self.assertEqual(data['order_count'],0)
                self.assertFalse(data.get('shopRecords'))
                self.assertFalse(data['operations'])

    def test_cancelled_and_promotional_orders(self):
        first=notice('goldapple.ru','Ваш заказ в Золотом Яблоке № 765432 оформлен')
        for subject in ('Заказ из Золотого Яблока № 765432 отменён','Отмена заказа Gold Apple № 765432',
                        'Ваш заказ отменён: № 765432','Gold Apple. Your order #765432 has been cancelled'):
            with self.subTest(subject=subject):
                data=report(first,notice('goldapple.ru',subject,number=2))
                self.assertEqual(data['order_count'],0)
                self.assertFalse(data.get('shopRecords'))
        for subject in ('Подарок за заказ № 765432','Подарок к заказу № 765432','Ваш промокод на заказ № 765432',
                        'Ваш заказ № 765432 будет отменён','Выгода на первый заказ № 765432',
                        'Скидка на заказ № 765432','Завершите заказ № 765432',
                        'Повторите заказ в Золотом Яблоке № 765432','Ваш заказ № 765432 не оплачен',
                        'Заказ в Золотом Яблоке № 2026-04-04','Gold Apple. Order now #765432'):
            with self.subTest(subject=subject):
                self.assertIsNone(orders.order_fact(notice('goldapple.ru',subject)))
        self.assertIsNone(orders.order_fact(notice('goldapple.ru.example',first['subject'])))
