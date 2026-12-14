"""Искусственные примеры чеков нескольких продавцов у одной кассы."""
import json
import unittest

from mail_lens import engine, insights, orders, retail, standalone


def notice(host,subject='Кассовый чек',text='',mid=1):
    return dict(sender='orders@'+host,subject=subject,text=text,id=str(77000+mid),date='2026-03-01')


def analyze(*rows):
    return standalone.snapshot(insights.decorate(engine.report(rows,today='2026-03-08'),rows,link=True))


class ReceiptFormats(unittest.TestCase):
    def test_registered_shops_and_unrelated_suffixes(self):
        for shop,domain in (('Чиббис','chibbis.ru'),('Деливери','market-delivery.yandex.ru'),
                            ('FARFOR','farfor.ru'),('Много лосося','mnogolososya.ru'),
                            ('Штолле','stolle.ru'),('Технопарк','technopark.ru')):
            with self.subTest(shop=shop):
                subject='Заказ № 730245 принят'
                self.assertEqual(orders.order_fact(notice('mail.'+domain,subject))['title'],shop)
                self.assertIsNone(orders.order_fact(notice(domain+'.example',subject)))

    def test_lavka_needs_specific_evidence(self):
        for h in ('ofd.yandex.net','mail.ofd.yandex.ru','cp.ru','eda.yandex.ru','go.yandex.ru'):
            for clue in ['Наименование поставщика (1225): ООО «Яндекс.Лавка»',
                         'Место расчётов\nhttps://lavka.yandex.ru/',
                         'Адрес (место) расчётов: lavka.yandex.ru',
                         'Наименование пользователя: ООО «Яндекс Еда»\nМесто расчёта: lavka.yandex.ru',
                         '<tr><td>Магазин</td><td>ООО Яндекс.Лавка</td></tr>']:
                with self.subTest(h=h,clue=clue):
                    self.assertEqual(orders.market(notice(h,text=clue)),'Яндекс Лавка')
        for text in ['Наименование пользователя: ООО «Яндекс Еда»',
                     'Рекомендуем доставку из Лавки',
                     'Кассовый чек\n1. Молоко «Из Лавки» 2 шт',
                     'Место расчётов: https://lavka.yandex.ru.example/',
                     'Место расчётов: https://example.org/lavka.yandex.ru/',
                     'Место расчётов: eda.yandex.ru\n1. Пакет Яндекс Лавки',
                     'Ваш код для магазина. Получите скидку\nМагазин: Яндекс Лавка']:
            with self.subTest(text=text):
                self.assertNotEqual(orders.market(notice('ofd.yandex.net',text=text)),'Яндекс Лавка')
        self.assertFalse(orders.market(notice('yandex.ru','Заказ из Лавки № 998778 принят')))
        self.assertFalse(orders.market(notice('go.yandex.ru','Чек за такси','Узнайте о Лавке')))

    def test_lavka_product_brand_is_not_the_merchant(self):
        basket='1. Товар\nПолный расчёт\nМолоко «Из Лавки» 1 шт × 80 ₽\nИтого 80 ₽'
        for seller,expected in [('', ''),('ООО «Яндекс Еда»','Яндекс Еда'),('ООО «ВкусВилл»','ВкусВилл')]:
            with self.subTest(seller=seller):
                row=notice('ofd.yandex.ru',text=('Продавец: '+seller+'\n' if seller else '')+basket)
                self.assertEqual(orders.market(row),expected)
                report=analyze(row)
                self.assertEqual(report['order_count'],0)
                self.assertEqual([r['title'] for r in report['shopRecords']],[expected] if expected else [])

    def test_eda_lavka_checkout_is_ordered_only(self):
        body=('Заказ №123-456 будет доставлен в указанное место.\nЗаказ\n№ 123-456\n'
              'Яндекс.Лавка Пример 2\nВ ближайшее время\nБлюдо\nМолоко 1 шт\nИтого: 123.45 ₽')
        row=notice('eda.yandex.ru','Заказ №123-456 будет доставлен',body)
        entry,=analyze(row)['shopRecords']
        self.assertEqual(entry['checkoutRUB'],12345)
        self.assertIsNone(entry['amount'])
        other,=analyze(dict(row,text=body+'\nИтого: 500 ₽'))['shopRecords']
        self.assertNotIn('checkoutRUB',other)
        for text in [body,body.replace('Яндекс.Лавка','Яндекс Лавка').replace('В ближайшее время','15.02.2026 12:45'),
                     'Заказ\n№ 123-456\nЯндекс-Лавка Пример 2\n16:00\nБлюдо\nМолоко\nИтог 123 ₽']:
            with self.subTest(text=text):
                entry,=analyze(dict(row,text=text,subject='Ваш заказ'))['shopRecords']
                self.assertEqual((entry['title'],entry['status'],entry['amount']),('Яндекс Лавка','ordered',None))
        report=analyze(row)
        entry,=report['shopRecords']
        self.assertEqual((entry['status'],report['order_count']),('ordered',1))
        self.assertEqual(entry['summary'],'Молочные продукты')
        self.assertNotIn('123-456',json.dumps(entry))
        self.assertNotIn('Пример',json.dumps(entry,ensure_ascii=False))
        for text in [body.replace('Яндекс.Лавка Пример 2','Другой магазин')+'\nРеклама Яндекс.Лавка',
                     body.replace('Яндекс.Лавка Пример 2','Другой магазин').replace('Молоко','Яндекс.Лавка'),
                     body.replace('Блюдо','Товар')]:
            self.assertEqual(orders.market(dict(row,text=text)),'Яндекс Еда')
        self.assertIsNone(orders.order_fact(dict(row,sender='notice@eda.yandex.ru.example')))
        self.assertIsNone(orders.order_fact(dict(row,subject='Ваш заказ',text=body.replace('123-456',''))))
        self.assertIsNone(orders.order_fact(dict(row,subject='Подтверждение заказа №333-777')))
        followup=notice('eda.yandex.ru','Заказ №123-456 доставлен',mid=2)
        delivered=analyze(followup,row)
        entry,=delivered['shopRecords']
        self.assertEqual((delivered['order_count'],entry['status'],len(entry['sources'])),(1,'delivered',2))
        cancel=notice('eda.yandex.ru','Заказ №123-456 отменён',mid=3)
        self.assertFalse(analyze(row,cancel)['marketOrders'])
        self.assertFalse(analyze(cancel,row)['marketOrders'])
        self.assertEqual(analyze(dict(cancel,sender='notice@eats.yandex.com'),row)['order_count'],1)
        receipt=notice('eda.yandex.ru','Чек по заказу №123-456',mid=4)
        self.assertEqual(orders.orders_by_year([receipt,row],'2026-03-08'),
                         [dict(year='2026',title='Яндекс Лавка',count=1,receipts=1)])

    def test_shop_and_platform_order_collapse(self):
        direct=notice('lavka.yandex.ru','Ваш заказ № 687671 принят')
        platform=notice('eda.yandex.ru','Заказ из Яндекс Лавки № 687671 доставлен',mid=2)
        daily=analyze(direct,platform)
        self.assertEqual(daily['order_count'],1)
        entry,=daily['shopRecords']
        self.assertEqual(entry['title'],'Яндекс Лавка')
        self.assertEqual(len(entry['sources']),2)
        self.assertNotIn('687671',json.dumps(daily))
        cancel=notice('go.yandex.ru','Заказ из Лавки № 687671 отменён',mid=3)
        self.assertFalse(analyze(direct,platform,cancel)['marketOrders'])

    def test_labels_and_unsupported_combinations(self):
        for shop,field in (('М.Видео','Место расчётов: www.mvideo.ru'),
                           ('М.Видео','Продавец: М.Видео'),
                           ('Впрок','Наименование поставщика: АО ТД «Перекресток»\nМесто расчётов: vprok.ru'),
                           ('Перекрёсток','Наименование пользователя\nАО «ТД ПЕРЕКРЁСТОК»'),
                           ('Самокат','Поставщик: ООО «Умный Ретейл»'),
                           ('Купер','Место расчета: https://kuper.ru/'),
                           ('Wildberries','Наименование поставщика: ООО «РВБ»')):
            with self.subTest(shop=shop):
                self.assertEqual(retail.receipt_shop('ofd.ru','Кассовый чек',field),shop)
        for field in ('Продавец: ООО «МВМ»','Место расчета: example.org',
                      'Место расчётов: улица Перекрёсток 4',
                      'Наименование пользователя: ВкусВилл\nПоставщик: ООО «РВБ»',
                      'Инструкция. Пример чека\nСостав заказа\n1. Самокат 2 шт.'):
            self.assertFalse(retail.receipt_shop('ofd.ru','Чек',field))

    def test_public_layout_shapes_and_categories_only(self):
        for products in ['*Печенье «Пример»* 80,00 × 1\n*Сок* 70,00 × 1',
                         '1. Печенье «Пример», шт 80,00 1 80,00\n2. Сок, шт 70,00 1 70,00']:
            row=notice('ofd.ru',text='*Кассовый чек / Приход*\nАКЦИОНЕРНОЕ ОБЩЕСТВО «ВКУСВИЛЛ»\n'+products+
                       '\nИтого 150 ₽\nРекомендуем хлеб')
            entry,=analyze(row)['shopRecords']
            self.assertEqual((entry['title'],entry['summary']),('ВкусВилл','Напитки, Сладости'))
            self.assertEqual(entry['amount'],15000)
            self.assertNotIn('Пример',json.dumps(entry,ensure_ascii=False))

    def test_ozon_cashbox_requires_fiscal_identity(self):
        row=notice('ofd.ru','Кассовый чек от ООО «Интернет Решения»','ФН 654323 ФД 3221. Итого 230 ₽')
        self.assertEqual(analyze(row)['shopRecords'][0]['title'],'Ozon')
        for body in ('Итого 230 ₽','Оплата подписки Ozon Premium. ФН 654323 ФД 3221. Итого 230 ₽'):
            self.assertFalse(analyze(dict(row,text=body))['shopRecords'])
        self.assertFalse(analyze(notice('ofd.ru','Кассовый чек от Ozon Банк',row['text']))['shopRecords'])

    def test_receipt_is_not_proof_of_transport_or_order_number(self):
        for subject in ('Кассовый чек за аренду. Самокат № 123456',
                        'Чек за Самокат. Прокат на 25 минут', 'Чек от Wildberries Банк'):
            self.assertFalse(orders.market(notice('ofd.ru',subject)))
        for field in ('ФД','ФН','РН ККТ','Артикул','ИНН'):
            self.assertFalse(orders.order_fact(notice('ozon.ru',text=field+': 12345678-100')))

    def test_number_with_shop_and_markdown(self):
        for h,title,subject in [('mvideo.ru','М.Видео','Заказ М.Видео № 111234 выдан'),
                                ('wb.ru','Wildberries','Заказ на Wildberries № 111234 доставлен'),
                                ('ozon.ru','Ozon','Заказ на Ozon № 111234 принят'),
                                ('samokat.ru','Самокат','Заказ **№** 111234 принят')]:
            with self.subTest(h=h):
                self.assertEqual(orders.order_fact(notice(h,subject))['title'],title)
                self.assertEqual(orders.order_fact(notice(h,subject))['code'],
                                 orders.order_fact(notice(h,'Заказ №111234 принят'))['code'])
        for subject in ('Повторите заказ на Wildberries № 123456','Заказ №123456 доставлен?',
                        'Заказ № 123456 будет отменён', 'Заказ на Wildberries № 123456 ₽'):
            self.assertIsNone(orders.order_fact(notice('wb.ru',subject)))
