"""Искусственные позиции чека без персональных данных и реквизитов продавца."""
import unittest

from mail_lens import billing, engine, insights, retail, standalone
from mail_lens.finance.receipts import line_items


class ReceiptItems(unittest.TestCase):
    def test_price_as_the_end_of_an_item(self):
        for line in ('1. Наушники 350 ₽', '1) Наушники — 350,00 руб.',
                     'Наименование товара\nНаушники\nЦена 350,00',
                     'Кассовый чек\nНаушники\n1 × 350.00', 'Наушники\n1 шт. х 350,00 ₽'):
            with self.subTest(line=line):
                self.assertEqual(billing.receipt_hint('ofd.ru','Чек + (1) подарок',line),
                                 ('Электроника','Техника'))

    def test_mixed_positions_and_service_fee(self):
        for first,second in (('Молоко','Наушники'),('Наушники','Молоко')):
            body=f'1. {first} 95,00 ₽\n2. {second} 300 ₽\nИтого 395 ₽'
            self.assertEqual(line_items(body),('',''))
        self.assertEqual(line_items('1. Кроссовки 300 ₽\n2. Доставка 20 ₽\nИтого 320 ₽'),
                         ('Одежда и обувь','Одежда'))

    def test_cosmetics_are_not_food(self):
        for label in ('Шампунь', 'Парфюмерная вода', 'Крем для лица', 'Молочко для тела'):
            self.assertEqual(line_items('Наименование товара\n'+label+'\nКоличество 1\nЦена 250 ₽'),
                             ('Косметика','Косметика'))

    def test_supplier_and_footer_are_not_items(self):
        for body in ('Наименование товара\nИНН\n22222222\nПоставщик\nООО Театр\nИтого 750 ₽',
                     'Наименование поставщика: Театр\nИтого 100 ₽',
                     'Кассовый чек\nИтого 100 ₽\n1. Оплата проезда 1 шт.',
                     'ИНН\n22222222\nПоставщик\nООО Театр\n1 х 500,00',
                     'Наименование товара\nПоставщик\nТеатр\nИНН\n2222222\nИтого 250 ₽'):
            with self.subTest(body=body):
                self.assertEqual(line_items(body),('',''))
        body='Наименование товара\nНаушники\nПоставщик\nООО Театр\nИНН\n2222222\nИтого 750 ₽'
        self.assertEqual(line_items(body),('Электроника','Техника'))


def device_receipt(i, product, amount, order=''):
    return dict(id=str(75000+i),sender='billing@ofd.ru',date='2026-03-0'+str(i),
                subject='Кассовый чек'+order,
                text=f'Продавец: ДНС Ритейл\n1. {product} 1 шт. {amount} ₽\nИтого {amount} ₽')


def records(*rows):
    data=insights.decorate(engine.report(rows,today='2026-06-02'),rows)
    return standalone.snapshot(data)['shopRecords']


class SafeDeviceSummary(unittest.TestCase):
    def test_only_the_device_type_leaves_the_receipt(self):
        names=('Ноутбук','Пылесос','Наушники','Смартфон','Планшет','Монитор','Телевизор',
               'Электронная книга','Холодильник','Стиральная машина','Микроволновая печь','Кофемашина')
        for name in names:
            with self.subTest(name=name):
                row=device_receipt(1,name+' Sample-T9 SN-9876543210',1500)
                item,=records(row)
                self.assertEqual(item['summary'],name)
                self.assertNotRegex(str(item),'Sample|9876543210')
        self.assertEqual(retail._summary('наименование товара: беспроводные наушники xyz 1 × 2500.00'),
                         'Наушники')

    def test_no_device_guesses_for_accessories_or_promos(self):
        for line in ('1. Чехол для смартфона 1 шт.', '1. Ноутбук — услуга настройки 1 шт.',
                     '1. Наушники case 1 шт.', '1. Пылесос фильтр запасной 1 шт.',
                     'Рекомендуем 1. Ноутбук 100 ₽','Итого 100 ₽. 1. Наушники в подарок 1 шт.',
                     '1. Ноутбук и наушники 1 шт.', '1. Наушники 1 шт. 2. Ноутбук 1 шт.',
                     '1. Наушники','1. Планшет + чехол 1 шт.'):
            self.assertIn(retail._summary(retail._words(line)),('','Электроника','Бытовая техника'),line)

    def test_an_order_with_two_receipts_does_not_inherit_the_first_device(self):
        order=' за заказ № 1999988'
        first=device_receipt(1,'Наушники',450,order)
        second=device_receipt(2,'Пылесос',7000,order)
        for rows in ((first,second),(second,first)):
            item,=records(*rows)
            self.assertEqual(item['kind'],'order')
            self.assertFalse(item['summary'])
