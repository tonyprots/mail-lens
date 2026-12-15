"""Выдуманные билеты от первичного отбора писем до карточки поездки."""

from itertools import permutations
import unittest

from mail_lens import mailbox
from mail_lens.life import analyze, postcards
from mail_lens.life.international import normalize
from mail_lens.life.read import refine_event


def notice(domain, subject, body, date='2026-03-01'):
    return dict(id='sample',sender='tickets@'+domain,date=date,subject=subject,text=body,is_read=True)


class Tickets(unittest.TestCase):
    def test_single_train_ticket_uses_labels_in_any_order(self):
        fields = ('From: Amsterdam Centraal', 'To: Brussels Midi', 'Date: May 18, 2026', 'Time: 09:30')
        for layout in permutations(fields):
            with self.subTest(layout=layout):
                row = notice('rail.example', 'Your train tickets', '\n'.join(layout))
                event, = analyze([row])['events']
                self.assertEqual((event['kind'], event['title'], event['date'], event['time'], event['status']),
                                 ('train', 'Амстердам → Брюссель', '2026-05-18', '09:30', 'planned'))

    def test_reverse_train_fields_do_not_borrow_date_from_another_leg(self):
        for text in ('Date: May 18, 2026\nTo: Paris\nFrom: Amsterdam\nTo: Brussels\nDate: May 20, 2026',
                     'Date: May 18, 2026\nTo: Paris\nTo: Brussels\nFrom: Amsterdam',
                     'Payment date: May 18, 2026\nTo: Brussels\nFrom: Amsterdam'):
            with self.subTest(text=text):
                row = notice('rail.example', 'Your train tickets', text)
                self.assertFalse(any(e['status']=='planned' and e['date']=='2026-05-18'
                                     for e in analyze([row])['events']))

    def test_promoted_fare_does_not_make_an_unresolved_flight(self):
        row=notice('uralairlines.ru','Выгодные авиабилеты на май','Москва — Сочи, 20 мая 2026')
        self.assertFalse(mailbox.category(row))
        self.assertFalse(analyze([row])['events'])
        self.assertEqual(mailbox.category(dict(row,subject='Ваш электронный билет по выгодному тарифу')),'trips')

    def journey(self,row):
        self.assertEqual(mailbox.category(row),'trips')
        self.assertEqual(mailbox.shortlist([row,dict(row,id='skip',is_read=False)],2),[row])
        single,=analyze([row])['events']
        self.assertEqual(single['status'],'planned')
        extracted,=postcards.extract(row)['events']
        for field in ('kind','title','date','time'):
            self.assertEqual(extracted[field],single[field])
        return single

    def test_domestic_and_international_sncb(self):
        forms=[
            ('b-rail.be','Your SNCB purchase',
             'From: Gent-Sint-Pieters\nTO: Bruxelles-Midi / Brussel-Zuid\nTravel date: 05/03/2026',
             'Гент → Брюссель','2026-03-05',''),
            ('belgiantrain.be','Purchase confirmation',
             'De: Bruxelles-Midi\nA: Liège-Guillemins\nDate du voyage: 06/04/2026',
             'Брюссель → Льеж','2026-04-06',''),
            ('b-europe.com','Your SNCB tickets',
             '06/03/2026 10:15 Bruxelles-Midi -> 10:46 Gent-Sint-Pieters IC 1234 1 4',
             'Брюссель → Гент','2026-03-06','10:15'),
            ('belgiantrain.be','Your rail journey',
             'From Brussels-South to Leuven\nValid on: 05/03/2026',
             'Брюссель → Лёвен','2026-03-05',''),
            ('belgiantrain.be','Your NMBS tickets',
             'Van: Antwerpen-Centraal\nNaar: Brugge\nReisdatum: 31/03/2026',
             'Антверпен → Брюгге','2026-03-31',''),
        ]
        for domain,subject,text,title,day,time in forms:
            with self.subTest(subject=subject):
                row=notice(domain,subject,text+'\nFirstname: Placeholder\nLastname: Guest\nClass: 2')
                item=self.journey(row)
                self.assertEqual((item['kind'],item['title'],item['date'],item['time'],item['provider']),
                                 ('train',title,day,time,'SNCB'))
                self.assertNotRegex(str(item),'Placeholder|Guest')
        self.assertEqual(normalize('05/03/2026'),'[?]')

    def test_sncb_transfer_with_times_in_separate_cells(self):
        row=notice('b-europe.com','Your travel documents','Journey: Monday 16 March 2026\n'
                   '12:00\nBruxelles-Midi / Brussel-Zuid\n13:30\nLille Europe\nTGV\n'
                   '13:45 Lille Europe\n14:50 Paris Nord\nTGV')
        for result in (postcards.extract(row),analyze([row])):
            self.assertEqual([(e['title'],e['time']) for e in result['events']],
                             [('Брюссель → Лилль','12:00'),('Лилль → Париж','13:45')])

    def test_bilingual_rail_table_keeps_each_departure_and_overnight_arrival(self):
        body=('Тула — Курск / Tula — Kursk\n'
              '5 марта, Чт\n/ 5 March, Thu\n6 марта, Пт\n/ 6 March, Fri\n'
              '22:10\n5ч 25м\n/ 5h 25m\n03:35\n'
              'Курск — Тула / Kursk — Tula\n'
              '8 марта, Вс\n/ 8 March, Sun\n8 марта, Вс\n/ 8 March, Sun\n'
              '11:20\n5ч 10м\n/ 5h 10m\n16:30')
        row=notice('rzd.ru','РЖД. Информация о заказе',body)
        for result in (postcards.extract(row),analyze([row])):
            self.assertEqual([(e['title'],e['date'],e['end'],e['time']) for e in result['events']],
                             [('Тула → Курск','2026-03-05','2026-03-06','22:10'),
                              ('Курск → Тула','2026-03-08','2026-03-08','11:20')])
        for bad in (body.replace('5 March','7 March'), body.replace('22:10','25:10'),
                    body.replace('6 марта, Пт','4 марта, Ср')):
            result=analyze([dict(row,text=bad)])
            self.assertEqual([e['origin'] for e in result['events'] if e['status']=='planned'],['Курск'])

    def test_rzd_and_tripcom_station_times(self):
        forms=[
            ('rzd.ru','РЖД: Покупка проездных документов',
             'Отправление\nМОСКВА-ОКТ\n05.03.2026 10:00\nПрибытие\n05.03.2026 17:00\nС-ПЕТЕРБ-ГЛ',
             'Москва → Санкт-Петербург','2026-03-05','10:00','РЖД'),
            ('rzd.ru','РЖД. Информация о заказе',
             'С-ПЕТЕРБ-ГЛ — Н.НОВГОРОД-МОСК\nДата и время отправления: 05.03.2026 09:00',
             'Санкт-Петербург → Нижний Новгород','2026-03-05','09:00','РЖД'),
            ('trip.com','Train booking successful',
             'Train No. G123\nDeparture\nBeijingnan\nMar 12, 2026 8:00 AM\nArrival\n'
             'Shanghai Hongqiao\nMar 12, 2026 1:15 PM',
             'Пекин → Шанхай','2026-03-12','08:00',None),
            ('trip.com','Train Tickets Issued',
             'Boarding station: Charleroi-Central\nAlighting station: Brussels Airport-Zaventem\n'
             'Departure date & time: Mar 12, 2026 1:15 PM\nOperated by: NMBS',
             'Шарлеруа → Брюссель','2026-03-12','13:15','SNCB'),
        ]
        for domain,subject,text,title,day,time,provider in forms:
            with self.subTest(subject=subject):
                item=self.journey(notice(domain,subject,text))
                self.assertEqual((item['kind'],item['title'],item['date'],item['time'],item.get('provider')),
                                 ('train',title,day,time,provider))

    def test_unknown_issuer_needs_explicit_ticket_and_has_no_operator(self):
        body='From: Mechelen\nTo: Leuven\nDate of travel: 18 March 2026'
        item=self.journey(notice('unlisted.example','Train ticket',body))
        self.assertEqual(item['title'],'Мехелен → Лёвен')
        self.assertNotIn('provider',item)
        self.assertFalse(analyze([notice('unlisted.example','Покупка',body)])['trips'])

    def test_dates_of_payment_and_unconfirmed_orders_never_create_a_journey(self):
        body='From: Gent-Sint-Pieters\nTo: Bruxelles-Midi\n'
        for subject,detail in [('Your SNCB tickets',x) for x in [
                'Purchase date: 05/03/2026','Travel date: 04/15/2026','Travel date: 31/04/2026',
                'Date of birth: 02/03/2026','Date: 16 March']] + [
                (x,'Travel date: 05/03/2026') for x in ('SNCB tickets cancelled','Your tickets refunded',
                 'SNCB tickets not issued','Book your SNCB tickets','SNCB tickets pending')]:
            with self.subTest(subject=subject,detail=detail):
                row=notice('belgiantrain.be',subject,body+detail)
                self.assertFalse(analyze([row])['trips'])
                self.assertFalse(postcards.extract(row)['events'])

    def test_airline_pass_at_the_start_or_inside_the_letter(self):
        cases=[
            ('s7.ru','Посадочный талон на рейс S7 123',
             'Откуда / From: AER\nКуда / To: DME\nДата / Date: 02MAR\n'
             'Вылет / Departure: 10:30\nПосадка / Boarding: 10:00','S7 Airlines'),
            ('flypobeda.ru','Boarding card','DP 123\nAER VKO\nДата: 02.03.2026\n'
             'Посадка: 10:00\nВылет: 10:30','Победа'),
            ('aeroflot.ru','Online check-in successful',
             'BOARDING PASS\nSU 123\nAER\nSVO\n02MAR\nBoarding: 10:00\nDeparture: 10:30','Аэрофлот'),
            ('u6.ru','Успешная регистрация',
             'Посадочный талон / Boarding pass\nРейс U6 123\nAER DME\n02 MAR 10:30\nПосадка до 10:00',
             'Уральские авиалинии'),
        ]
        for domain,subject,text,name in cases:
            with self.subTest(domain=domain):
                row=notice(domain,subject,text+'\nPassenger: Jane Example\nSeat: 8B')
                item=self.journey(row)
                self.assertEqual((item['kind'],item['title'],item['date'],item['time'],item['provider']),
                                 ('flight','Сочи → Москва','2026-03-02','10:30',name))
                self.assertTrue(item.get('boarding'))
                self.assertNotRegex(str(item),'Jane Example|8B')
                old=dict(kind='flight',date=item['date'],id='preserved',status='review')
                refined=refine_event(old,row)
                self.assertEqual((refined['id'],refined['status'],refined['title'],refined['boarding']),
                                 ('preserved','review',item['title'],True))
                wrong=dict(old,city='Казань')
                self.assertEqual(refine_event(wrong,row),wrong)

    def test_named_airports_and_tabular_boarding_headers(self):
        for body in [
                'Сочи (AER) Москва (DME)\nДата вылета: 02.03.2026 12:45',
                'Сочи (AER)\nМосква (DME)\nДата вылета: 02.03.2026 12:45',
                'Вылет из AER в DME 02.03.2026 12:45',
                'FROM TO\nAER DME\nFLIGHT DATE DEPARTURE\nU6 123 02MAR 12:45',
                'РЕЙС/FLIGHT ДАТА/DATE ОТПРАВЛЕНИЕ/DEPARTURE\nU6 123 02MAR 12:45\nAER DME',
                '12:45\nU6-123\n14:00\nAER DME\n02.03.2026\n02.03.2026']:
            with self.subTest(body=body):
                item=self.journey(notice('uralairlines.ru','Посадочный талон на рейс U6-123',body))
                self.assertEqual((item['title'],item['date'],item['time']),
                                 ('Сочи → Москва','2026-03-02','12:45'))

    def test_short_boarding_dates_are_local_and_may_cross_new_year(self):
        self.assertEqual(normalize('02 MAR 10:30'),'02 MAR 10:30')
        row=notice('s7.ru','Boarding pass','S7 1234\nLED DME\n01JAN 10:30','2026-12-31')
        self.assertEqual(self.journey(row)['date'],'2027-01-01')
        for other in (dict(row,date='2026-03-01'),dict(row,subject='Your flight ticket')):
            self.assertFalse(analyze([other])['trips'])

    def test_boarding_is_not_departure_and_reminder_is_not_a_pass(self):
        text='LED → VKO\nДата: 02.03.2026\nПосадка до: 10:00\nВыход на посадку: 10:30'
        item=self.journey(notice('pobeda.aero','Посадочный талон',text))
        self.assertEqual(item['time'],'')
        info=notice('aeroflot.ru','Открыта регистрация на рейс',
                    'SVO → LED\nВылет: 05.03.2026 08:15\nПолучите посадочный талон')
        self.assertNotIn('boarding',self.journey(info))
        self.assertFalse(analyze([dict(info,subject='Как получить посадочный талон')])['trips'])

    def test_person_names_are_not_a_route(self):
        for domain,subject in [('trip.com','Train Tickets Issued'),('pobeda.aero','Your boarding pass')]:
            for fields in ('From: Jane Sample\nTo: John Example','Jane Sample - John Example'):
                data=analyze([notice(domain,subject,fields+'\nDeparture: 05.03.2026 08:15')])
                self.assertNotRegex(str(data),'Sample|Example')
                self.assertFalse(data['trips'])
