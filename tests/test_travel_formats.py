"""Искусственные расписания. Проверяем признаки, границы и сборку целого заказа."""

from collections import Counter
import unittest

from mail_lens.life import analyze
from mail_lens.life.airport_codes import AIRFIELDS
from mail_lens.life.international import normalize
from mail_lens.life.providers import BRANDS, DOMAINS, service
from mail_lens.life.fares import quote


def letter(domain,subject,body='',key='a',posted='2026-01-02'):
    return dict(sender='notice@'+domain,subject=subject,text=body,id=key,date=posted)


def journey(domain,subject,body):
    data=analyze([letter(domain,subject,body)])
    if len(data['trips'])!=1: raise AssertionError(data)
    event,=data['events']
    return event


class ProviderRegistry(unittest.TestCase):
    def test_domain_determines_form_only_when_there_is_a_ticket(self):
        forms={
            'flight':('Your e-ticket','LHR - JFK\nDeparture: 28 April 2026 10:00'),
            'train':('Your ticket','Madrid → Barcelona\nDeparture: 28 April 2026 10:00'),
            'transport':('Your ticket','Madrid → Barcelona\nDeparture: 28 April 2026 10:00'),
            'hotel':('Reservation confirmed','Hotel: The View\nCity: Paris\nCheck-in: 28 April 2026\nCheck-out: 30 April 2026'),
            '':('Your flight ticket','LHR - JFK\nDeparture: 28 April 2026 10:00'),
        }
        seen=set()
        for mode,(subject,text) in forms.items():
            for domain in DOMAINS[mode]:
                with self.subTest(domain=domain):
                    self.assertNotIn(domain,seen)
                    seen.add(domain)
                    result=journey('mail.'+domain,subject,text)
                    self.assertEqual(result['kind'],mode or 'flight')
                    offer=letter(domain,'Book now! Special offer',text)
                    self.assertFalse(analyze([offer])['events'])
        self.assertGreaterEqual(len(seen),220)

    def test_host_boundaries_and_preferred_subdomain(self):
        self.assertEqual(service('mail.bus.tutu.ru'),('bus.tutu.ru','transport'))
        self.assertEqual(service('mail.tutu.ru'),('tutu.ru',''))
        self.assertEqual(service('tutu.ru.example.net'),('tutu.ru.example.net',''))
        self.assertEqual(service('notairfrance.com')[1],'')
        self.assertNotIn('kupitrip.com',' '.join(BRANDS.values()))
        domains=Counter(name for raw in BRANDS.values() for name in raw.split())
        self.assertEqual(set(domains.values()),{1})

    def test_airfields_resolve_both_types_of_code(self):
        self.assertEqual(AIRFIELDS['EGLL'],AIRFIELDS['LHR'])
        self.assertEqual(AIRFIELDS['UUEE'],AIRFIELDS['SVO'])
        self.assertEqual(AIRFIELDS['YYZ'],'Торонто')
        self.assertEqual(AIRFIELDS['YVR'],'Ванкувер')
        self.assertGreaterEqual(len(AIRFIELDS),7400)
        self.assertTrue(all(c.isalpha() and c.isupper() and len(c) in (3,4) for c in AIRFIELDS))


class Languages(unittest.TestCase):
    def test_schedule_update_wraps_just_the_arrival_airport(self):
        body=('Новое время вылета рейса\n'
              '23:50 19 авг. 2026 Москва Шереметьево, SVO — 01:10 20 авг. 2026\n'
              'Казань Международный, KZN')
        for domain in ('emails.tbank.ru','emails.tinkoff.ru'):
            with self.subTest(domain=domain):
                subject='Изменение расписания рейса по заказу TST101'
                event=journey(domain,subject,body)
                self.assertEqual((event['origin'],event['city'],event['status']),('Москва','Казань','changed'))
                self.assertEqual((event['date'],event['end'],event['time']),('2026-08-19','2026-08-20','23:50'))
                self.assertEqual(event['order'],'TST101')
                self.assertFalse(event.get('provider'))
                for bad in (body.rsplit('\n',1)[0],body.replace('KZN','XXX'),body.replace('KZN','SVO'),
                            body.replace('20 авг.', '12 авг.'),body.replace('Казань','Пассажир')):
                    self.assertFalse(analyze([letter(domain,subject,bad)])['trips'])

    def test_month_names_and_calendar_forms(self):
        for day in ['14Jan26','14 januari invalid','14 janvier 2026','14. Januar 2026','January 14th, 2026',
                    '14 gennaio 2026','14 de enero de 2026','14 de janeiro de 2026','14 Ocak 2026',
                    '14 stycznia 2026','2026年1月14日']:
            with self.subTest(day=day):
                expected=day if 'invalid' in day else '2026-01-14'
                self.assertEqual(normalize(day),expected)
        self.assertEqual(normalize('31Feb26'),'31Feb26')
        self.assertEqual(normalize('12:15 AM 12:45 PM 6:45 pm 19h05'),'00:15 12:45 18:45 19:05')

    def test_compact_airport_pair_and_icao(self):
        ticket=journey('airfrance.fr','Your e-ticket','CDG-LAX | 27MAR26 | 14:25')
        self.assertEqual((ticket['origin'],ticket['city'],ticket['time'],ticket['date']),
                         ('Париж','Лос-Анджелес','14:25','2026-03-27'))
        flight=journey('emirates.com','Your itinerary','From: DXB\nTo: UUEE\nDeparture: 2026-03-16 08:22')
        self.assertEqual((flight['origin'],flight['city']),('Дубай','Москва'))

    def test_numeric_date_requires_a_distinguishable_format(self):
        self.assertEqual(normalize('2026/04/27'),'2026-04-27')
        self.assertEqual(normalize('04/27/2026'),'2026-04-27')
        self.assertEqual(normalize('27/04/2026'),'2026-04-27')
        self.assertEqual(normalize('MM/DD/YYYY 03/04/2026'),'MM/DD/YYYY 2026-03-04')
        self.assertEqual(normalize('Вылет 03/04/2026'),'Вылет 2026-04-03')
        ticket=letter('aa.com','Your flight ticket','JFK → SFO\nDeparture: 03/04/2026')
        self.assertFalse(analyze([ticket])['trips'])

    def test_both_airports_and_times_on_one_line(self):
        event=journey('klm.com','Your e-ticket','KL1234 CDG 12:45 AMS 14:05 28APR26')
        self.assertEqual((event['origin'],event['city'],event['time'],event['date']),
                         ('Париж','Амстердам','12:45','2026-04-28'))

    def test_named_airports_and_ampm(self):
        row=journey('lufthansa.com','Your flight booking confirmation',
            'From: London Heathrow (LHR)\nTo: Frankfurt (FRA)\nDeparture: 10 March 2026 9:40 PM\nArrival: 11 March 2026 12:15 AM')
        self.assertEqual((row['origin'],row['city'],row['time'],row['end']),
                         ('Лондон','Франкфурт-на-Майне','21:40','2026-03-11'))

    def test_independent_legs_do_not_create_a_direct_flight(self):
        body=('Booking reference: ABC123\nLHR → JFK\nDeparture: April 5, 2026 11:15 AM\n'
              'Arrival: April 5, 2026 1:15 PM\nJFK → SFO\nDeparture: April 5, 2026 4:10 PM\n'
              'Arrival: April 5, 2026 8:10 PM\nTotal USD 530.00')
        rows=analyze([letter('aa.com','Your flight ticket',body)])['events']
        self.assertEqual([(e['origin'],e['city'],e['time']) for e in rows],
                         [('Лондон','Нью-Йорк','11:15'),('Нью-Йорк','Сан-Франциско','16:10')])
        self.assertEqual(len([e for e in rows if e.get('quote')]),1)
        self.assertEqual(len(rows[0]['quote']['segments']),2)

    def test_summary_does_not_duplicate_a_flight_across_an_overnight_transfer(self):
        body=('LHR → JFK 2026-03-04 18:20\nLHR → CDG 2026-03-04 18:20\nCDG → JFK 2026-03-05 13:15')
        trips=analyze([letter('airfrance.com','Your boarding pass',body)])
        self.assertEqual([(e['origin'],e['city']) for e in trips['events']],
                         [('Лондон','Париж'),('Париж','Нью-Йорк')])
        self.assertTrue(all(e['boarding'] for e in trips['events']))

    def test_later_separate_nonstop_is_retained(self):
        body=('LHR → JFK 2026-03-08 10:15\nLHR → CDG 2026-03-04 18:20\nCDG → JFK 2026-03-05 13:15')
        trips=analyze([letter('airfrance.com','Your e-ticket',body)])
        self.assertEqual(len(trips['events']),3)

    def test_railway_stops_in_a_column(self):
        event=journey('bahn.de','Buchungsbestätigung','2026-06-08\n10:00 Berlin\n15:50 Munich')
        self.assertEqual((event['origin'],event['city'],event['time']),('Берлин','Мюнхен','10:00'))

    def test_international_rails(self):
        cases=[
            ('bahn.de','Ihre Buchungsbestätigung','Berlin Hbf → München Hbf\nAbfahrt: 11. März 2026 11:52\nAnkunft: 11. März 2026 16:00',
             'Берлин','Мюнхен','2026-03-11','11:52'),
            ('italotreno.it','Conferma prenotazione','Partenza: Roma Termini 24 agosto 2026 08:15\nArrivo: Firenze SMN 24 agosto 2026 10:15',
             'Рим','Флоренция','2026-08-24','08:15'),
            ('omio.com','Your train tickets','From: Amsterdam Centraal\nTo: Brussels Midi\nDate: July 4, 2026\nTime: 9:30 PM',
             'Амстердам','Брюссель','2026-07-04','21:30'),
            ('renfe.com','Billetes','Salida: Madrid 11 de mayo de 2026 13:15\nLlegada: Barcelona 11 de mayo de 2026 16:30',
             'Мадрид','Барселона','2026-05-11','13:15'),
        ]
        for domain,subject,text,a,b,date,clock in cases:
            with self.subTest(domain=domain):
                event=journey(domain,subject,text)
                self.assertEqual((event['kind'],event['origin'],event['city'],event['date'],event['time']),('train',a,b,date,clock))

    def test_bus_and_connection_across_midnight(self):
        bus=journey('flixbus.fr','Votre billet',
            'Départ : Paris Bercy 7 décembre 2026 07h15\nArrivée : Bruxelles-Midi 7 décembre 2026 11h30')
        self.assertEqual((bus['kind'],bus['origin'],bus['city'],bus['time']),('transport','Париж','Брюссель','07:15'))
        night=journey('unitiki.com','Ваш билет на автобус',
            'Откуда: Москва\nКуда: Тамбов\nОтправление: 22.09.2026 21:00\nПрибытие: 23.09.2026 08:00')
        self.assertEqual((night['kind'],night['end']),('transport','2026-09-23'))

    def test_lodging_dates_and_guest_privacy(self):
        room=journey('booking.com','Confirmation de réservation',
            'Hôtel: Grand Rivage\nVille: Paris\nArrivée: 7 décembre 2026\nDépart: 10 décembre 2026\nGuest name: Guest Example\nPassport: 0000009999')
        self.assertEqual((room['kind'],room['city'],room['title'],room['end']),('hotel','Париж','Grand Rivage','2026-12-10'))
        self.assertNotIn('112233',str(room))
        self.assertNotIn('Guest Example',str(room))
        room=journey('hilton.com','Reservation confirmed',
            'Hotel name: Sea View\nCity: Tokyo\nCheck-in: May 30, 2026\nCheck-out: June 3, 2026')
        self.assertEqual((room['date'],room['end']),('2026-05-30','2026-06-03'))

    def test_airport_and_different_city_spelling_match(self):
        flight=letter('airfrance.com','Your flight ticket','LHR → CDG\nDeparture: March 6, 2026 11:00 AM')
        room=letter('hilton.com','Reservation confirmed','Hotel: City Inn\nCity: Paris\nCheck-in: March 6, 2026\nCheck-out: March 8, 2026',key='b')
        trip,=analyze([flight,room])['trips']
        self.assertEqual(len(trip['events']),2)

    def test_localized_totals(self):
        self.assertEqual(quote('Gesamtpreis: 1.099,50 €'),(109950,'EUR'))
        self.assertEqual(quote('Totale: EUR 340,00'),(34000,'EUR'))
        for label in ('Price per person','Total refund','Deposit amount','Total tax','Preis pro Nacht'):
            self.assertIsNone(quote(label+': EUR 20'))


class IgnoresMisleadingData(unittest.TestCase):
    def test_guest_and_passenger_labels_do_not_become_a_city_or_hotel(self):
        room=letter('booking.com','Reservation confirmed',
            'Hotel: Guest name Placeholder\nCity: Berlin\nCheck-in: 2026-03-20\nCheck-out: 2026-03-23')
        flight=letter('klm.com','Your boarding pass',
            'Passenger Placeholder - Guest Placeholder\nDeparture: 03.04.2026 10:50',key='b')
        self.assertNotIn('Placeholder',str(analyze([room,flight])))

    def test_advertising_or_previous_search_are_not_a_ticket(self):
        text='LHR → JFK\nDeparture: 8 May 2026 19:45\nBooking reference: TST102'
        for subject in ['Price alert for your flight','Book your flight today','Discount flights',
                        'Your booking request','Your flight is not confirmed','Complete your booking','Special offer']:
            with self.subTest(subject=subject):
                self.assertEqual(analyze([letter('ba.example',subject,text)])['trips'],[])

    def test_cancellation_request_keeps_order_out_of_active_trips(self):
        order=letter('united.com','Flight confirmation. Booking reference: TST103','LHR → JFK\nDeparture: 8 May 2026 19:45')
        for action,result in [('Your flight was cancelled','cancelled'),('Cancellation request','review'),('Partially refunded','review')]:
            update=letter('tickets.united.com',action+'. Booking reference: TST103',key='b',posted='2026-01-04')
            with self.subTest(action=action):
                event,=analyze([order,update])['events']
                self.assertEqual(event['status'],result)
                self.assertFalse(analyze([order,update])['trips'])

    def test_conditions_not_a_cancellation(self):
        for statement in ['If your flight is cancelled, contact the airline','Your flight has not been cancelled']:
            item=journey('united.com','Flight confirmation','LHR → JFK\nDeparture: 8 May 2026 19:45\n'+statement)
            self.assertEqual(item['status'],'planned')

    def test_absence_of_date_and_invalid_dates(self):
        for detail in ['Date of booking: 18 May 2026','Departure: 31 February 2026','Departure: 7 November','Birth: 1 April 2000']:
            with self.subTest(detail=detail):
                row=letter('klm.com','Your flight ticket','AMS → CDG\n'+detail)
                self.assertFalse(analyze([row])['trips'])


if __name__=='__main__':unittest.main()
