"""Незнакомые службы городского транспорта. Все примеры вымышлены."""
import unittest

from mail_lens import engine, insights, standalone
from mail_lens.finance import city


DAY='2026-03-26'
CAR=dict(sender='billing@rolling.example',subject='Аренда завершена',
         text='Каршеринг. Аренда № 8123. Пробег 9 км. Длительность 31 мин. Итого 540 ₽')
BIKE=dict(sender='receipts@notice.duowheel.example',subject='Your bike ride receipt',
          text='Ride ID 5678. Vehicle type: bike. Duration 12 min. Distance 3 km. Total 2 EUR.')
SCOOTER=dict(sender='notify@everyride.example',subject='Отчёт о поездке',
             text='Поездка № 1211. Транспорт: электросамокат. Длительность 8 мин. Расстояние 2 км. Итого 64 ₽')


def report(*rows):
    rows=[dict(row,id=str(i),date=DAY,is_read=True) for i,row in enumerate(rows,10001)]
    data=insights.decorate(engine.report(rows,today=DAY),rows,link=True)
    return standalone.snapshot(data)


class NewCityTests(unittest.TestCase):
    def test_strong_subject_only_selects_a_candidate(self):
        for row in (CAR,BIKE,SCOOTER):
            header=dict(row,text='')
            self.assertTrue(city.new_candidate(header))
            self.assertFalse(report(header).get('cityRides'))
        for changes in (dict(sender='alex@rolling.example'),dict(sender='billing@fixture.gmail.com'),
                        dict(sender='billing@citydrive.ru.example'),dict(sender='billing@citydrive.ru'),
                        dict(subject='Re: Аренда завершена'),dict(subject='Скидка. Аренда завершена'),
                        dict(subject='Кассовый чек'),dict(sent=True),dict(private=True),dict(medical=True)):
            with self.subTest(changes=changes):
                self.assertFalse(city.new_candidate(dict(CAR,**changes)))

    def test_provider_metrics_and_dedup_without_a_known_brand(self):
        data=report(CAR,BIKE,SCOOTER,dict(BIKE,sender='billing@duowheel.example'))
        self.assertEqual(sorted((r['mode'],r['provider'],r['minutes'],r['meters'],r['amount'])
                                for r in data['cityRides']),[
            ('bike','duowheel.example',12,3000,200),
            ('car','rolling.example',31,9000,54000),
            ('scooter','everyride.example',8,2000,6400)])
        self.assertFalse(data.get('taxiRides') or data['operations'])
        for r in data['cityRides']:
            self.assertIn(r['source'],data['mailLinks'])
            self.assertEqual(data['sources'][r['source']]['domain'],r['provider'])
        self.assertNotIn('Ride ID',str(data))
        self.assertNotIn('Your bike ride receipt',str(data))
        another=report(BIKE,dict(BIKE,sender='receipts@second.example'),
                       dict(BIKE,text=BIKE['text'].replace('5678','5680')))
        self.assertEqual(len(another['cityRides']),3)

    def test_separate_paid_receipt_and_report_count_once_in_either_order(self):
        receipt=dict(BIKE,text='Ride ID 5678. Duration 12 min. Amount paid: 2 EUR. Receipt ID: ABCDE.')
        for rows in [(BIKE,receipt,receipt),(receipt,receipt,BIKE)]:
            data=report(*rows)
            ride,=data['cityRides']
            self.assertEqual(ride['meters'],3000)
            op,=data['operations']
            self.assertEqual((op['amount'],op['status'],op['category']),(200,'confirmed','Транспорт'))

    def test_generic_receipt_only_with_an_already_available_report(self):
        car=dict(CAR,subject='Кассовый чек')
        bike=dict(BIKE,subject='Your receipt',text='Ride completed. Vehicle: bike. Distance 2 km. Total $3.')
        for row in (car,bike):
            self.assertFalse(city.new_candidate(row))
            self.assertFalse(city.new_candidate(dict(row,text='')))
        data=report(car,bike)
        self.assertEqual(sorted(r['mode'] for r in data['cityRides']),['bike','car'])
        for row in (dict(car,text=''),dict(car,subject='Скидка. Кассовый чек'),
                    dict(car,subject='Чек за отмену аренды'),dict(car,subject='Re: Кассовый чек'),
                    dict(car,text='Промокод. '+car['text']),dict(car,text=car['text'].replace('Аренда','Заказ')),
                    dict(bike,text='Vehicle: bike. Distance 10 km. Total $300.')):
            with self.subTest(row=row):
                self.assertFalse(report(row).get('cityRides'))

    def test_fiscal_id_also_deduplicates_an_unbranded_ride_without_a_trip_id(self):
        body='Приход. Аренда завершена. Каршеринг. Пробег 9 км. Итого 540 ₽. ФН 1122 ФД 3456 ФП 7323'
        row=dict(CAR,subject='Кассовый чек',text=body)
        data=report(row,dict(row,text=body+' Длительность 31 мин.'))
        ride,=data['cityRides']
        self.assertEqual(ride['minutes'],31)
        payment,=data['operations']
        self.assertEqual(payment['amount'],54000)

    def test_explicit_taxi_not_the_default(self):
        taxi=dict(CAR,subject='Your taxi trip receipt',text='Duration 18 min. Total $8.')
        data=report(taxi)
        ride,=data['taxiRides']
        self.assertEqual((ride['provider'],ride['minutes'],ride['amount']),('rolling.example',18,800))
        self.assertFalse(data.get('cityRides'))

    def test_ambiguous_or_unrelated_messages_are_not_trips(self):
        rows=[dict(CAR,text='Аренда автомобиля отменена. '+CAR['text']),
              dict(CAR,subject='Аренда автомобиля не была завершена'),
              dict(CAR,text='Аренда зала. Пробег 1 км. Длительность 15 мин. Итого 50 ₽'),
              dict(CAR,text='Аренда автомобиля. Итого 90 ₽'),
              dict(CAR,text='Каршеринг. Длительность 15 мин. Стоимость 9 ₽ за минуту'),
              dict(BIKE,subject='Your ride receipt',text='E-bike. Duration 12 min. Total $4.'),
              dict(BIKE,sender='alex@duowheel.example'),dict(SCOOTER,text='Доставка. '+SCOOTER['text'])]
        for prefix in ('Ride was cancelled.', 'Your payment failed.', 'Ride ID 6677.',
                       'Receipt for monthly membership.', 'Refund.', 'Penalty.', 'Vehicle: scooter.'):
            rows.append(dict(BIKE,text=prefix+' '+BIKE['text']))
        for row in rows:
            with self.subTest(row=row):
                data=report(row)
                self.assertFalse(data.get('cityRides') or data.get('taxiRides'))
