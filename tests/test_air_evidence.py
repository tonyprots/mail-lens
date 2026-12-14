"""Искусственные примеры сегментов из кассовой таблицы и машиночитаемого письма."""

import json
import unittest
from email.message import EmailMessage

from mail_lens import engine, insights, intake, standalone, yandex
from mail_lens.life import analyze, air
from mail_lens.life.providers import service


def ticket(origin='KZN',destination='SVO',status='ReservationConfirmed',
           start='2026-03-03T23:15:00+03:00',end='2026-03-04T00:45:00+03:00'):
    return {'@context':'https://schema.org','@type':'FlightReservation',
            'reservationStatus':'https://schema.org/'+status,
            'reservationNumber':'TEST516', 'underName':{'name':'TEST_PERSON'},
            'reservationFor':{'@type':'Flight', 'flightNumber':'1234',
                'departureAirport':{'@type':'Airport','iataCode':origin}, 'departureTime':start,
                'arrivalAirport':{'@type':'Airport','iataCode':destination}, 'arrivalTime':end}}


def html(t):
    return '<script type="application/ld+json">'+json.dumps(t)+'</script><p>Билет оформлен</p>'


def row(text,sender='notice@aeroflot.ru',subject='Маршрутная квитанция',mid='82001'):
    return dict(sender=sender,subject=subject,id=mid,date='2026-01-03',text=text)


def overview(*messages):
    return insights.decorate(engine.report(messages,today='2026-04-04'),messages,link=True)


class StructuredTickets(unittest.TestCase):
    def test_from_public_response_through_analysis_and_snapshot(self):
        message=row('')
        reply={'id':message['id'],'body_html':html(ticket()),'plain':'Данные о рейсе'}
        message['text']=yandex._body(reply,message['id'],item=message)
        self.assertIn('_air_segments',message)
        self.assertNotRegex(json.dumps(message),'TEST_PERSON|TEST516')
        data=standalone.snapshot(overview(message))
        event,=data['events']
        self.assertEqual((event['title'],event['time'],event['date'],event['end']),
                         ('Казань → Москва','23:15','2026-03-03','2026-03-04'))
        self.assertEqual(data['mailLinks'][event['sources'][0]],message['id'])
        self.assertNotRegex(json.dumps(data),'_air_segments|TEST_PERSON|TEST516|<script|schema.org')

    def test_eml_plain_text_does_not_hide_the_html_sibling(self):
        email=EmailMessage()
        email['Subject']='Your e-ticket'
        email['From']='tickets@airfrance.fr'
        email['Date']='Sat, 03 Jan 2026 04:01:00 +0000'
        email.set_content('Your ticket is attached')
        email.add_alternative(html(ticket()),subtype='html')
        parsed=intake.read_local(email.as_bytes(),'eml')
        item,=overview(*parsed)['events']
        self.assertEqual((item['origin'],item['city']),('Казань','Москва'))

    def test_duplicate_graph_and_connecting_flights(self):
        a=ticket()
        b=ticket('SVO','GYD',start='2026-03-04T13:40:00+03:00',end='2026-03-04T17:10:00+03:00')
        msg=row(html({'@context':'https://schema.org','@graph':[a,a,b]}))
        self.assertEqual([(e['city'],e['time']) for e in overview(msg)['events']],
                         [('Москва','23:15'),('Баку','13:40')])
        a['reservationFor']=[a['reservationFor'],b['reservationFor']]
        self.assertEqual(len(overview(row(html(a)))['events']),2)

    def test_unverified_status_never_becomes_a_trip(self):
        for status in ('ReservationPending','ReservationCancelled','ReservationHold','unknown'):
            with self.subTest(status=status):
                self.assertFalse(overview(row(html(ticket(status=status))))['trips'])
        self.assertFalse(overview(row(html([ticket(),ticket(status='ReservationCancelled')])))['trips'])
        self.assertFalse(overview(row(html(ticket()),subject='Ваш рейс отменён'))['trips'])

    def test_external_file_cannot_supply_a_ready_internal_link(self):
        original=row('Маршрут')
        air.capture(original,html(ticket()))
        loaded,=intake.read_local(json.dumps([original]).encode(),'json')
        self.assertNotIn('_air_segments',loaded)
        original['html']=html(ticket())
        loaded,=intake.read_local(json.dumps([original]).encode(),'json')
        self.assertEqual(len(overview(loaded)['trips']),1)

    def test_irrelevant_messages_and_invalid_data(self):
        for sender in ('person@example.org','test@aeroflot.ru.invalid','mail@kupitrip.com','train@rzd.ru'):
            self.assertFalse(overview(row(html(ticket()),sender))['trips'])
        for t in (ticket('ZZZ'),ticket('KZN','KZN'),ticket({'iataCode':'SVO'}),ticket(start='no date'),
                  ticket(end='2026-03-03T20:45:00+03:00'),ticket(end='2026-03-12T11:40:00+03:00'),
                  {'@type':'FlightReservation','reservationFor':None}):
            self.assertFalse(overview(row(html(t)))['trips'])
        self.assertFalse(overview(row(html(ticket()),subject='Забронируйте по акции'))['trips'])
        self.assertFalse(overview(row(html(ticket()).replace('application/ld+json','text/javascript')))['trips'])
        self.assertFalse(overview(row(html(ticket()).replace('{"@context"','{bad')))['trips'])


class PrintedTickets(unittest.TestCase):
    def test_new_provider_groups(self):
        for host in 'severstal-avia.ru iraero.ru rusline.aero yamal.aero uvtaero.ru flyone.am flykhiva.uz aeronomad.kg centrum-air.ru vietravelairlines.com'.split():
            with self.subTest(domain=host):
                self.assertEqual(service('letters.'+host)[1],'flight')
                self.assertFalse(service(host+'.example')[1])
        self.assertEqual(service('yamal.aero'),service('yamalaero.ru'))

    def test_timetable_compact_fields_and_sold_together(self):
        flights='FV 5432 10JAN26 LEDVKO HK1 1230 1350\nSU 1234 Y 30JUN26 SVODXB HK1 2300 0430+1'
        first,second=analyze([row(flights+'\n'+flights)])['events']
        self.assertEqual((first['origin'],first['city'],first['time']),('Санкт-Петербург','Москва','12:30'))
        self.assertEqual((second['city'],second['date'],second['end'],second['time']),
                         ('Дубай','2026-06-30','2026-07-01','23:00'))
        a,=analyze([row('S7 1234 12.06.2026 SVO LED 0645 0825')])['events']
        self.assertEqual((a['origin'],a['city'],a['date'],a['time']),('Москва','Санкт-Петербург','2026-06-12','06:45'))

    def test_invalid_flights_and_promos(self):
        for text in ('SU 1577 12.06.2026 SVO LED 2561 0825','SU 123 31.02.2026 SVODXB HK1 1730 1800',
                     'Пассажир SU 123 12.06.2026 SVODXB HK1 1730 1800','SU 123 12.06.2026 ABCZZZ 0645 0825',
                     'SU 123 12.06.2026 DMEVKO 0645 0825','SU 123 12.06.2026 LEDVKO 0645'):
            with self.subTest(text=text):
                self.assertIsNone(air.timetable_line(text,'2026-01-02'))
        self.assertFalse(analyze([row('SU 1234 Y 30JUN26 SVODXB HK1 2300 0430+1',subject='Купите билеты со скидкой')])['trips'])

    def test_wait_list_and_stale_segments(self):
        for status in ('HL','HN','HX','UN','UC'):
            old=f'FV 5432 10JAN26 LED-VKO {status}1 1230 1350'
            self.assertFalse(analyze([row(old)])['trips'])
            current,=analyze([row(old+'\nFV 5433 10JAN26 LEDVKO HK1 1300 1420')])['events']
            self.assertEqual(current['time'],'13:00')
