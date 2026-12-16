"""Регрессии на вымышленных документах. Личные письма для запуска не нужны."""
import json
import unittest

from mail_lens import billing,engine
from mail_lens.finance.extract import extract
from mail_lens.finance.receipts import line_items,settled_by_advance
from mail_lens.finance.subscriptions import renewal_terms
from mail_lens.finance.taxi import details, report_subject, unique_rides


def row(subject,text='',host='ofd.ru',mid='one'):
    return dict(id=mid,sender='notify@'+host,date='2024-06-11',subject=subject,text=text)


def report(*rows):
    return billing.enhance(engine.report(rows,today='2026-07-21'),rows)


class Documents(unittest.TestCase):
    def test_auto_renewal_is_not_a_payment(self):
        message=row('Подписка на сервис','Mail Space. Подписка действует до 11-06-2025, '
                    'затем продлится на год за 1 990 ₽.','cloud.mail.ru')
        data=report(message)
        self.assertEqual(data['operations'],[])
        item,=data['subscriptions']
        self.assertEqual((item['title'],item['status'],item['amount'],item['cycle']),
                         ('Mail Space','possible',None,'year'))
        self.assertTrue(item['history_only'])
        self.assertFalse(item['next_date'])
        self.assertEqual((item['renewal_amount'],item['renewal_currency'],item['access_until']),
                         (199000,'RUB','2025-06-11'))
        self.assertIn(item['renewal_source'],item['sources'])

    def test_actual_amount_and_terms_are_independent(self):
        x=extract(row('Подписка продлена. Списано 130 ₽.',
                    'Доступ до 2025-06-01. Подписка продлится на год за 1330 руб.'))
        self.assertEqual((x.amount,x.status),(13000,'confirmed'))
        self.assertEqual(renewal_terms(x),dict(access_until='2025-06-01',renewal_amount=133000,renewal_currency='RUB'))
        x=extract(row('Подписка не продлится на год за 950 ₽.'))
        self.assertEqual(renewal_terms(x),{})

    def test_payment_for_service_is_not_a_ticket(self):
        result=report(row('Оплата прошла. Кассовый чек 540 ₽',host='kupitrip.ru'))
        op,=result['operations']
        self.assertEqual((op['title'],op['category'],op['event'],op['amount']),
                         ('Услуги KupiTrip','Услуги','',54000))
        op.update(title='Покупка билета · Купи Трип',event='example')
        billing.describe_operations(result)
        self.assertNotIn('билет',op['title'])
        self.assertFalse(op['event'])

    def test_details_without_address(self):
        text=('от улицы Неизвестной 12:52 до Вымышленного переулка 13:06 Оплата. '
              'Стоимость 1 270 ₽ Поездка 1 170 ₽ Чаевые 100 ₽ Тариф Комфорт+ '
              'Дата 11 июня 2024 года. Время в пути 14 мин 8,5 км Чек поездки')
        def ride(mid,body):
            return row('Отчёт о поездке',body,'taxi.yandex.ru',mid)
        data=report(ride('a',text),ride('b',text),ride('c',text.replace('12:52','12:51')),
                    ride('d',''),ride('e','Заказ отменён.'),row('Чек за чаевые',host='taxi.yandex.ru',mid='f'))
        self.assertEqual(data['operations'],[])
        self.assertEqual(len(data['taxiRides']),3)
        priced=[r for r in data['taxiRides'] if r['amount']]
        self.assertEqual(len(priced),2)
        for r in priced:
            self.assertEqual((r['hour'],r['amount'],r['currency'],r['type'],r['minutes'],r['meters']),
                             (12,127000,'RUB','Комфорт+',14,8500))
            self.assertIn(r['source'],data['sources'])
        self.assertNotIn('Вымышленного',json.dumps(data,ensure_ascii=False))
        self.assertNotIn('12:52',json.dumps(data))

    def test_taxi_metrics_are_independent_of_order_and_format(self):
        examples=[
            ('Время в пути 1 час 12 минут. Расстояние 12 км',72,12000),
            ('Время в пути 1 час и 12 минут 35 секунд, 31 км',72,31000),
            ('Время в пути 1ч12мин 9км',72,9000),
            ('Время в пути 1 ч 30 м (15,2 км)',90,15200),
            ('Время в пути 14 мин (8,5 км)',14,8500),
            ('Расстояние 18,5 км. Длительность поездки: 25 минут',25,18500),
            ('9,8 км · Время поездки 22 мин',22,9800),
            ('До подачи 9 км. Время в пути 5 мин',5,0),
            ('Время в поездке 2 ч. 5 мин. · 30.75 км',125,30750),
            ('Продолжительность поездки — 01:02:45. Длина маршрута 22 км',62,22000),
            ('Время в пути 00:25',25,0),
            ('Расстояние поездки: 740 м',0,740),
            ('Пробег 1,4 км. Время ожидания 4 мин',0,1400),
            ('Тариф Эконом. Время в пути 1 час. Скидка на следующие 15 км',60,0),
        ]
        for text,minutes,meters in examples:
            with self.subTest(text=text):
                ride=details('test','2024-06-11',text)
                self.assertEqual((ride['minutes'],ride['meters']),(minutes,meters))

    def test_taxi_metrics_ignore_ambiguous_values_and_advertising(self):
        for text in ('Время начала поездки 10:25. Ожидание 3 мин. До подачи 5 км',
                     'Время поездки 15:10. Длительность ожидания 6 минут',
                     'Время в пути 11:35 — 11:55', 'Время в пути 00:25:99',
                     'Длительность 15:06 (мин:сек)', 'Время в пути 1 ч 95 мин',
                     'Время в пути 250 метров', 'Расстояние 12 минут', 'Время в пути 12 м',
                     'Скидка на следующую поездку. Первые 5 км бесплатно',
                     'Реклама: время в пути 15 минут, расстояние 9 км',
                     'Расстояние 5 км. Расстояние 4 км. Время в пути 3 мин. Длительность 4 мин'):
            with self.subTest(text=text):
                ride=details('test','2024-06-11',text)
                self.assertEqual((ride['minutes'],ride['meters']),(0,0))

    def test_duration_clock_is_not_a_departure_or_arrival(self):
        body='Дата 11 июня 2024 года. Длительность 00:30. Время подачи 12:00. Стоимость 900 ₽'
        ride=details('test','2024-06-11',body)
        self.assertEqual((ride['minutes'],ride['hour'],ride['fingerprint']),(30,None,'test'))
        route=body.replace('12:00','12:00 – 12:30')
        self.assertEqual(details('test','2024-06-11',route)['hour'],12)
        self.assertIsNone(details('test','2024-06-11',body+' Время оплаты 00:30')['hour'])

    def test_uncertain_sources_and_other_services(self):
        for host in ('taxi.yandex.ru.example.com','example.org'):
            self.assertFalse(report(row('Отчёт о поездке',host=host)).get('taxiRides'))
        data=report(row('Отчёт о поездке','Тариф Курьер','taxi.yandex.ru'))
        self.assertFalse(data.get('taxiRides'))

    def test_explicit_ride_class_labels(self):
        labels={
            'Комфорт+':('Тариф «Комфорт+»', 'Тариф поездки: Комфорт +', 'Тариф — Комфорт-плюс',
                        'Класс обслуживания: «Комфорт‑плюс»', 'Класс машины\nКомфорт плюс',
                        'Service class: Comfort Plus', 'Ride class: Comfort +', 'Trip type: Comfort-plus',
                        'Class of service — “Comfort+”', 'Tariff: ComfortPlus'),
            'Комфорт':('Тариф «Комфорт»','Класс автомобиля: Комфорт','Service class: Comfort'),
            'Комфорт для бизнеса':('Тариф Комфорт для бизнеса','Ride type: Comfort for Business'),
            'Комфорт+ для бизнеса':('Тариф «Комфорт плюс для бизнеса»','Service Class: Comfort+ for business'),
            'Бизнес':('Тариф: Ultima Business','Тариф поездки — Бизнес'),
            'Business XL':('Тариф «Ultima Business XL»', 'Класс обслуживания: Бизнес-XL', 'Тариф Ultima «Business XL»'),
            'Премиум':('Тариф Премиум', 'Service class: Premium'),
            'Premier':('Класс поездки: Премьер', 'Fare class: Premier'),
        }
        for expected,examples in labels.items():
            for label in examples:
                with self.subTest(label=label):
                    self.assertEqual(details('test','2024-06-11',label)['type'],expected)

    def test_ride_class_does_not_infer_ads_or_unknown_variants(self):
        for label in ('Попробуйте тариф «Комфорт+»', 'Предлагаем тариф Бизнес', 'Тариф «Эконом» со скидкой 20%',
                      'Скидка на тариф Комфорт', 'Комфорт плюс', 'Комфорт+ для бизнеса', 'Тариф Комфорт XL',
                      'Тариф «Бизнес Лайт»','Тариф Бизнес Лайт','Тариф Эконом / Комфорт',
                      'Тариф Комфорт++','Тариф: Эконом. Класс обслуживания: Комфорт+',
                      'Try service class: Comfort', 'Service class: Economy from 99'):
            with self.subTest(label=label):
                self.assertEqual(details('test','2024-06-11',label)['type'],'')
        self.assertFalse(report_subject('taxi.yandex.ru','Отчёт о поездке. Попробуйте новый тариф'))
        self.assertEqual(details('test','2024-06-11','Тариф Эконом. Попробуйте тариф Комфорт+')['type'],'Эконом')
        for label in ('Класс обслуживания: Курьер','Тариф поездки «Доставка»','Service class: Delivery'):
            self.assertIsNone(details('test','2024-06-11',label))

    def test_ride_fingerprint_uses_canonical_class(self):
        text='12:52 13:06 Стоимость 450 ₽ Дата 11 июня 2024 года. Время в пути 14 мин 8,5 км '
        rows=[details(str(i),'2024-06-11',text+label) for i,label in enumerate(
            ('Тариф Комфорт+', 'Service class: Comfort plus', 'Тариф «Комфорт»', 'Тариф Комфорт + для бизнеса'))]
        self.assertCountEqual([row['type'] for row in unique_rides(rows)],
                              ['Комфорт+','Комфорт','Комфорт+ для бизнеса'])

    def test_receipt_classification_stays_within_line_items(self):
        self.assertEqual(line_items('Адрес расчётов: проезд Условный. Номер для доставки чека.'),('',''))
        self.assertEqual(line_items('Кассовый чек 1: Услуги доставки 1 шт. стоимость 290 руб.'),('Доставка','Доставка'))
        self.assertEqual(line_items('1. Билет на спектакль 1 шт. 300 ₽.'),('Билет в театр','Театр'))
        self.assertEqual(line_items('1. Билет на перформанс в театре 1 шт. 300 ₽.'),
                         ('Билет на перформанс','Перформансы'))
        self.assertEqual(line_items('1. Сувенир «Перформанс» 1 шт. 300 ₽.'),('',''))

    def test_full_advance_without_new_payment(self):
        body='Кассовый чек Полный расчёт. Наличными 0.00 Безналичными 0.00 Зачёт предоплаты (аванса) 420.00'
        self.assertTrue(settled_by_advance(body))
        self.assertFalse(settled_by_advance(body.replace('Безналичными 0.00','Безналичными 20.00')))
        self.assertFalse(settled_by_advance(body.replace('Наличными 0.00','')))
        op,=report(row('Кассовый чек 420 ₽',body))['operations']
        self.assertEqual(op['status'],'review')
        self.assertEqual(extract(row('Кассовый чек 420 ₽',body)).status,'review')


if __name__=='__main__':unittest.main()
