"""Выдуманные подтверждения, типы станций и консервативное дополнение старой записи."""

import json
import unittest

from mail_lens import billing, engine, standalone
from mail_lens.life import analyze
from mail_lens.life.read import refine_event


def message(domain,subject,text):
    return dict(id='sample',sender='notice@'+domain,date='2026-01-03',subject=subject,text=text)


def booked(row):
    data=analyze([row])
    if len(data['trips'])!=1:raise AssertionError(data)
    event,=data['events']
    return event


class Lodging(unittest.TestCase):
    def test_city_prefix_does_not_compete_with_the_property_name(self):
        for label in ('г. Тула','г.Тула','городе Туле'):
            with self.subTest(label=label):
                row=message('trip.com','Подтверждение проживания',
                            f'Бронирование в {label} подтверждено.\n'
                            'Тихий сад — ваше проживание (заезд: 12.06.2026, выезд: 14.06.2026)\nГород: Тула')
                self.assertEqual(booked(row)['title'],'Тихий сад')

    def test_cancelled_stay_keeps_its_payment_and_refund_request_but_not_a_trip(self):
        number='37'*8
        booking=message('trip.com','Подтверждение проживания',
                        f'Номер бронирования {number}\nБронирование в г. Тула подтверждено.\n'
                        'Тихий сад — ваше проживание (заезд: 12.06.2026, выезд: 14.06.2026)\n'
                        'Город: Тула\nОплачено 7 125 ₽')
        cancel=dict(message('trip.com','Бронирование отеля отменено',''),id='cancel',date='2026-03-04')
        for ref,price,matched in [(number,'7 125',True),('42'*8,'7 125',False),(number,'2 000',False)]:
            with self.subTest(matched=matched):
                rows=[booking,dict(cancel,text=f'Номер бронирования {ref}\nСервис запросил возврат средств.\n'
                                               f'Сумма возврата: {price} ₽\nВозврат оформлен по двум картам.')]
                result=billing.enhance(engine.report(rows,today='2026-04-04'),rows)
                paid,=[op for op in result['operations'] if op['amount']>0]
                self.assertEqual((paid['status'],paid['amount']),('confirmed',712500))
                self.assertIn('Тихий сад',paid['title'])
                self.assertEqual('возврат' in paid['reason'].lower(),matched)
                self.assertNotIn(number,str(result))
                if matched:
                    self.assertFalse(result['trips'] or paid['event_date'])
                    self.assertEqual(result['events'][0]['status'],'cancelled')
                    refund,=[op for op in result['operations'] if op['amount']<0]
                    self.assertEqual((refund['status'],refund['refund_of']),('pending',paid['id']))

    def test_guest_label_and_hypothetical_refund_are_not_payment_details(self):
        booking=message('trip.com','Подтверждение проживания',
                        'Номер бронирования 10435\nИмя гостя: СЕКРЕТ\n'
                        'Заезд: 12.06.2026\nВыезд: 14.06.2026\nГород: Тула\nОплачено 500 ₽')
        for clause in ('Если сервис запросил возврат средств','Сервис не запросил возврат средств'):
            with self.subTest(clause=clause):
                cancel=message('trip.com','Бронирование отеля отменено',
                               f'Номер бронирования 10435\n{clause}.\nСумма возврата: 500 ₽\nВозврат оформлен?')
                rows=[booking,dict(cancel,id='cancel',date='2026-03-04')]
                result=billing.enhance(engine.report(rows,today='2026-04-04'),rows)
                paid,=[op for op in result['operations'] if op['amount']>0]
                self.assertNotIn('СЕКРЕТ',str(result['operations']))
                self.assertNotIn('возврат',paid['reason'].lower())

    def test_explicit_name_in_subject_beats_generic_heading(self):
        body=('Информация об объекте размещения\nГород: Казань\nЗаезд: 12.06.2026\nВыезд: 14.06.2026\n'
              'Имя гостя: ТОЧНО_НЕ_ОТЕЛЬ\nТелефон: 0000000000')
        row=message('mailer.booking.com','Бронирование в Northern River Hotel подтверждено',body)
        event=booked(row)
        self.assertEqual((event['title'],event['city'],event['provider']),('Northern River Hotel','Казань','Booking.com'))
        self.assertNotIn('ТОЧНО_НЕ_ОТЕЛЬ',str(event))
        old={**event,'title':'Информация об объекте размещения'}
        self.assertEqual(refine_event(old,row),event)
        self.assertNotEqual(old,event)
        self.assertEqual(refine_event(old,dict(row,text=body.replace('12.06','13.06'))),old)

    def test_confirmations_from_different_booking_services(self):
        for domain,provider in [('travel.yandex.ru','Яндекс Путешествия'),('ostrovok.ru','Островок'),
                                ('trip.com','Trip.com'),('otello.ru','Отелло'),('avito.ru','Авито'),
                                ('travel.tbank.ru','Т-Путешествия'),('emails.tinkoff.ru','Т-Путешествия'),
                                ('sutochno.ru','Суточно.ру'),('bronevik.com','Bronevik'),('101hotels.com','101Hotels')]:
            with self.subTest(domain=domain):
                row=message(domain,'Бронирование жилья подтверждено',
                            'Информация об объекте размещения\nТихая гавань ★★★★\n'
                            'Адрес объекта размещения: Россия, Казань, ул. Садовая\n'
                            'Дата и время заезда: 12.06.2026 14:30\nДата и время выезда: 14.06.2026')
                item=booked(row)
                self.assertEqual((item['title'],item['city'],item['provider'],item['time']),
                                 ('Тихая гавань','Казань',provider,'14:30'))
                self.assertNotIn('Садовая',str(item))

    def test_multiple_fields_on_one_line_and_explicit_duration(self):
        for dates in ['Заезд: 12.06.2026 Выезд: 14.06.2026','Даты проживания: с 12 июня 2026 по 14 июня 2026',
                      'Stay dates: June 12, 2026 – June 14, 2026']:
            with self.subTest(dates=dates):
                item=booked(message('booking.com','Бронирование в Казани подтверждено',
                                    'Информация об объекте размещения\nНазвание объекта: Летний сад\n'+dates))
                self.assertEqual((item['title'],item['date'],item['end']),('Летний сад','2026-06-12','2026-06-14'))

    def test_guest_and_lookup_fields_are_not_property_names(self):
        for value in ('Имя гостя: Такого отеля нет','Гость: Такого отеля нет','Такого отеля нет #12345',
                      'Телефон 00000000','Guest name Example','Адрес: ул. Садовая','Hotel information'):
            with self.subTest(value=value):
                row=message('booking.com','Ваша бронь подтверждена',
                            'Информация об объекте размещения\n'+value+'\nГород: Казань\nЗаезд: 12.06.2026\nВыезд: 14.06.2026')
                item=booked(row)
                self.assertEqual(item['title'],'Проживание · Казань')

    def test_flattened_stays_and_standalone_hotel_above_checkin(self):
        examples=[
            'Информация об объекте размещения Northern River Hotel Номер 1 room',
            'Информация о бронировании в Northern River Hotel Номер заказа 123456 Информация об объекте размещения Northern River Hotel Номер 1 room',
            'Номер 123456 Бронирование проживания в Казани подтверждено Northern River Hotel',
            'Номер 123456\nБронирование проживания в Казани подтверждено\nNorthern River Hotel',
        ]
        for intro in examples:
            with self.subTest(intro=intro):
                row=message('trip.com','Бронирование подтверждено',intro+
                            ' Заезд 12.06.2026 Выезд 14.06.2026 Стоимость заказа 5000 ₽\nГород: Казань')
                item=booked(row)
                self.assertEqual((item['title'],item['end']),('Northern River Hotel','2026-06-14'))
                old={'title':'Информация об объекте размещения','kind':'hotel','city':'Казань','date':'2026-06-12'}
                self.assertEqual(refine_event(old,row)['title'],'Northern River Hotel')

    def test_no_date_from_billing_implicit_year_or_wrong_fields(self):
        for date in ['Даты проживания: 12 июня — 14 июня','Дата оплаты: 12.06.2026 — 14.06.2026',
                     'Период проживания: 12.06.2026 — 11.06.2026','Заезд: 12.06.2026']:
            row=message('otello.ru','Бронирование в Hill Hotel подтверждено','Город: Казань\n'+date)
            self.assertFalse(analyze([row])['trips'])


class Rail(unittest.TestCase):
    def test_tripcom_station_grid(self):
        cases=[
            ('Train Tickets Issued: Kyoto Station to Shin-Osaka','Departure Time: Sep 14, 2026 9:20 AM',
             'Киото → Осака','2026-09-14','09:20'),
            ('[Trip.com] Train Tickets Issued','From: Kyoto Station To: Shin-Osaka Departure: Oct 23, 2026 11:00 Arrival: Oct 23, 2026 11:25',
             'Киото → Осака','2026-10-23','11:00'),
            ('Train tickets issued','Departure Station: Beijingnan\nArrival Station: Shanghai Hongqiao\n'
             'Departure Time: Oct 2, 2026 8:40 AM\nArrival Time: Oct 2, 2026 12:45 PM',
             'Пекин → Шанхай','2026-10-02','08:40'),
            ('Train tickets issued','Beijing South 10 Nov, 2026 09:00\nShanghai Hongqiao 10 Nov, 2026 13:10',
             'Пекин → Шанхай','2026-11-10','09:00'),
            ('Your train booking confirmed','London Kings Cross → Edinburgh Waverley\nDate of travel: November 1, 2026 9:12 AM',
             'Лондон → Эдинбург','2026-11-01','09:12'),
        ]
        for subject,text,title,day,time in cases:
            with self.subTest(title=title,subject=subject):
                item=booked(message('mail.trip.com',subject,text))
                self.assertEqual((item['kind'],item['title'],item['date'],item['time']),('train',title,day,time))
                self.assertNotIn('provider',item)

    def test_russian_railway_abbreviations_and_operator(self):
        row=message('rzd.ru','Контрольный купон. Электронный билет на поезд № 123',
                    'МОСКВА ОКТ — СТ-ПЕТЕРБУРГ ГЛАВН.\nДата отправления: 12.06.2026\n'
                    'Время отправления: 12:00\nПеревозчик: АО «ФПК»')
        item=booked(row)
        self.assertEqual((item['title'],item['provider']),('Москва → Санкт-Петербург','ФПК'))
        row['text']='МОСКВА ОКТ 12.06.2026 11:00 СТ-ПЕТЕРБУРГ ГЛАВН. 12.06.2026 17:00'
        item=booked(row)
        self.assertEqual((item['title'],item['time']),('Москва → Санкт-Петербург','11:00'))

    def test_historical_rail_event_preserves_status_and_identity(self):
        row=message('trip.com','Your train ticket','London Kings Cross → Edinburgh Waverley\n'
                    'Date of travel: November 1, 2026 9:12 AM\nOperated by: LNER')
        old=dict(kind='train',id='retained',status='review',title='Билет на поезд',sources=['example'])
        event=refine_event(old,row)
        self.assertEqual((event['title'],event['provider']),('Лондон → Эдинбург','LNER'))
        self.assertEqual((event['status'],event['id'],event['sources']),('review','retained',['example']))
        for bad in [dict(old,date='2025-11-01'),dict(old,city='Берлин'),dict(old,status='cancelled')]:
            self.assertEqual(refine_event(bad,row),bad)

    def test_marketing_cancellations_and_billing_dates(self):
        text='Beijing South 10 Nov, 2026 09:00\nShanghai Hongqiao 10 Nov, 2026 13:10'
        for subject in ['Train tickets cancelled','Train tickets pending','Train tickets not issued','Book your train tickets']:
            self.assertFalse(analyze([message('trip.com',subject,text)])['trips'])
        row=message('trip.com','Train tickets issued','Tokyo to Shin-Osaka\nPayment date: July 24, 2026')
        self.assertFalse(analyze([row])['trips'])


class Carriers(unittest.TestCase):
    def test_code_or_text_with_a_verified_brand_only(self):
        for label,name in [('Flight: MU592','China Eastern Airlines'),('Рейс SU 234','Аэрофлот'),
                           ('Авиакомпания: S7 Airlines','S7 Airlines'),('Airline: Air China','Air China'),
                           ('Flight: AF123\nOperated by KLM','KLM'),('Carrier: No such carrier',None),
                           ('Booking reference: BA333',None),('Flight: SU 123 / TK 456',None)]:
            with self.subTest(label=label):
                row=message('trip.com','Your flight tickets',label+'\nLED → SVO\nDeparture: 14 June 2026 14:31')
                self.assertEqual(booked(row).get('provider'),name)

    def test_structured_airline_and_direct_domain(self):
        ticket={'@type':'FlightReservation','reservationStatus':'ReservationConfirmed','reservationFor':
                {'@type':'Flight','airline':{'iataCode':'MU','name':'UNTRUSTED_LABEL'},
                 'departureAirport':{'iataCode':'KIX'},'arrivalAirport':{'iataCode':'PVG'},
                 'departureTime':'2026-03-03T07:15:00+09:00'}}
        row=message('trip.com','Your flight tickets','<script type="application/ld+json">'+json.dumps(ticket)+'</script>')
        data=standalone.snapshot(engine.report([row],today='2026-06-10'))
        self.assertEqual(data['events'][0]['provider'],'China Eastern Airlines')
        self.assertNotIn('UNTRUSTED_LABEL',str(data))
        event={'kind':'flight','title':'Москва → Казань','date':'2026-03-03'}
        self.assertEqual(refine_event(event,{'domain':'mail.aeroflot.ru'})['provider'],'Аэрофлот')
        self.assertEqual(refine_event(event,{'domain':'aeroflot.ru.invalid'}),event)
