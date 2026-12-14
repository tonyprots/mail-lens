"""Вымышленные подтверждения. Проверяем итоговый отчёт и отсутствие лишних полей."""
from email.message import EmailMessage
import json
import unittest

from mail_lens import admissions, engine, insights, intake, shows, standalone, yandex
from mail_lens.life.read import _clock


def markup(doc):
    return '<script type="application/ld+json">' + json.dumps(doc) + '</script>'


def message(host, subject, text, mid='12345'):
    return dict(id=mid, sender='tickets@' + host, subject=subject, date='2026-01-01', text=text)


def report(*rows):
    return insights.decorate(engine.report(rows, today='2026-12-01'), rows)


def train(status='ReservationConfirmed'):
    return {'@type': ['Reservation', 'https://schema.org/TrainReservation'],
            'reservationStatus': {'@id': 'https://schema.org/' + status},
            'reservationNumber': 'TEST970', 'underName': {'name': 'TEST_GUEST'},
            'reservationFor': {'@type': 'TrainTrip', 'departureStation': {'name': 'Москва'},
                               'arrivalStation': {'name': 'Новосибирск'},
                               'departureTime': '2026-02-01T22:30:00+03:00',
                               'arrivalTime': '2026-02-03T19:30:00+07:00'}}


class Bookings(unittest.TestCase):
    def test_graph_and_local_time_from_mcp(self):
        row = message('rzd.ru', 'Электронный билет на поезд', '')
        reply = {'id': row['id'], 'html_body': markup({'@graph': [{'@graph': [train(), train()]}]})}
        row['text'] = yandex._body(reply, row['id'], item=row)
        snapshot = standalone.snapshot(report(row))
        segment, = snapshot['events']
        self.assertEqual((segment['origin'], segment['city'], segment['date'], segment['end'], segment['time']),
                         ('Москва', 'Новосибирск', '2026-02-01', '2026-02-03', '22:30'))
        self.assertNotRegex(json.dumps([row, snapshot]), 'TEST_GUEST|TEST970')
        self.assertNotIn('_schema_org', json.dumps(snapshot))

    def test_cancellation_by_number_and_conflicting_status(self):
        original = message('rzd.ru', 'Билет на поезд', markup(train()))
        cancellation = message('rzd.ru', 'Ваш билет отменён', 'Номер заказа: TEST970', '54321')
        self.assertFalse(report(original, cancellation)['trips'])
        self.assertFalse(report(message('rzd.ru', 'Билет на поезд', markup(
            [train(), train('ReservationCancelled')])))['trips'])
        self.assertFalse(report(message('rzd.ru', 'Билет на поезд', markup(train('ReservationPending'))))['trips'])
        self.assertFalse(report(message('rzd.ru', 'Билет на поезд отменён', markup(train())))['trips'])
        self.assertFalse(report(message('rzd.ru.invalid', 'Электронный билет', markup(train())))['trips'])
        only_number = train('ReservationCancelled')
        only_number.pop('reservationFor')
        self.assertFalse(report(original, message('rzd.ru', 'Билет на поезд', markup(only_number), '54321'))['trips'])

    def test_promotions_and_external_links_are_not_bookings(self):
        body = markup(train())
        self.assertFalse(report(message('rzd.ru', 'Скидки на билеты', body))['trips'])
        self.assertFalse(report(message('rzd.ru', 'Билет на поезд', '<p>Реклама</p>' + body))['trips'])
        linked = '<script type="application/ld+json" src="https://example.org/TrainReservation"></script>'
        self.assertFalse(report(message('rzd.ru', 'Билет на поезд', linked))['trips'])

    def test_reversed_timestamps_and_bad_data(self):
        ticket = train()
        ticket['reservationFor']['arrivalTime'] = '2026-02-02T00:01:00+07:00'
        for data in (ticket, {'@type': 'TrainReservation', 'reservationFor': [1, {}, None]},
                     {'@type': 'Order', 'orderNumber': {'id': '12345'}}):
            self.assertFalse(report(message('rzd.ru', 'Билет на поезд', markup(data)))['trips'])

    def test_hotel_microdata_in_alternative_html(self):
        email = EmailMessage()
        email['Subject'] = 'Hotel reservation confirmed'
        email['From'] = 'confirmation@booking.com'
        email['Date'] = 'Thu, 01 Jan 2026 10:30:00 +0000'
        email.set_content('Your reservation')
        email.add_alternative("""
          <div itemscope itemtype="http://schema.org/LodgingReservation">
            <link itemprop="reservationStatus" href="https://schema.org/ReservationConfirmed">
            <time itemprop="checkinTime" datetime="2026-02-02T14:00:00+01:00"></time>
            <meta itemprop="checkoutDate" content="2026-02-05">
            <div itemprop="reservationFor" itemscope itemtype="https://schema.org/Hotel">
              <span itemprop="name">New Garden Inn</span>
              <div itemprop="address" itemscope itemtype="https://schema.org/PostalAddress">
                <meta itemprop="addressLocality" content="Paris">
              </div>
            </div>
          </div>""", subtype='html')
        hotel, = report(*intake.read_local(email.as_bytes(), 'eml'))['events']
        self.assertEqual((hotel['title'], hotel['city'], hotel['time']), ('New Garden Inn', 'Париж', '14:00'))

    def test_event_requires_a_booking(self):
        event = {'@type': 'Event', 'name': 'Вечер музыки', 'startDate': '2026-02-01T19:00',
                 'location': {'name': 'Зал на горе', 'address': {'addressLocality': 'Казань'}}}
        booking = {'@type': 'EventReservation', 'reservationStatus': 'ReservationConfirmed',
                   'reservationNumber': 'TEST328', 'reservationFor': event}
        row = message('ticketland.ru', 'Ваши билеты', markup([booking, booking]))
        entry, = report(row)['events']
        self.assertEqual((entry['title'], entry['venue'], entry['time']), ('Вечер музыки', 'Зал на горе', '19:00'))
        cancel = dict(row, id='12346', text=markup(dict(booking, reservationStatus='ReservationCancelled')))
        self.assertFalse(report(row, cancel)['events'])
        self.assertFalse(report(dict(row, text=markup(event), subject='Афиша на неделю'))['events'])
        self.assertFalse(report(dict(row, text=markup(event)))['events'])

    def test_external_json_drops_private_fields(self):
        row = message('rzd.ru', 'Билет', '')
        row['_schema_org'] = [train()]
        parsed, = intake.read_local(json.dumps([row]).encode(), 'json')
        self.assertNotIn('_schema_org', parsed)
        self.assertFalse(report(parsed)['trips'])


class Orders(unittest.TestCase):
    def order(self, status, mid='12345', host='goldapple.ru'):
        doc = {'@type': 'Order', 'orderNumber': '1234567', 'orderStatus': 'https://schema.org/' + status,
               'price': '350.50', 'priceCurrency': 'RUB',
               'acceptedOffer': [{'price': 350.50, 'itemOffered': {'name': 'TEST_ITEM'}}]}
        return message(host, 'Статус заказа', markup(doc), mid)

    def test_quote_not_payment_or_double_count(self):
        row = self.order('OrderProcessing')
        data = report(row, dict(row, id='23456', text='Заказ № 1234567 принят'))
        self.assertEqual(data['order_count'], 1)
        purchase, = data['shopRecords']
        self.assertEqual(purchase['checkoutRUB'], 35050)
        self.assertIsNone(purchase['amount'])
        self.assertNotIn('TEST_ITEM', json.dumps(data))
        self.assertFalse(data['operations'])
        delivered, = report(self.order('OrderDelivered', host='wildberries.ru'))['shopRecords']
        self.assertEqual(delivered['status'], 'delivered')

    def test_unpaid_cancelled_and_mismatching_orders(self):
        for status in ('OrderPaymentDue', 'OrderCancelled', 'OrderReturned', 'OrderProblem'):
            data = report(self.order(status))
            self.assertFalse(data['order_count'])
            self.assertFalse(data['operations'])
        self.assertFalse(report(self.order('OrderProcessing'), self.order('OrderReturned', '23456'))['order_count'])
        row = dict(self.order('OrderDelivered'), subject='Заказ № 9876543 доставлен')
        self.assertFalse(report(row)['order_count'])

    def test_membership_is_not_merchandise(self):
        doc = {'@type': 'Order', 'orderNumber': '1234567', 'orderStatus': 'OrderProcessing',
               'acceptedOffer': {'itemOffered': {'name': 'Ozon Premium'}}}
        self.assertFalse(report(message('ozon.ru', 'Ваш заказ', markup(doc)))['order_count'])


class LocalTimes(unittest.TestCase):
    def test_noon_midnight_and_meridiem(self):
        for raw, expected in (('12:00 AM', '00:00'), ('12:00 PM', '12:00'), ('7:12p.m.', '19:12'),
                              ('5:15 pm', '17:15'), ('13:25 PM', '')):
            self.assertEqual(_clock(raw), expected)
            self.assertEqual(admissions.visit('Visit Date: 2026-03-09 at ' + raw, '2026-01-01')[1], expected)

    def test_doors_and_start_time(self):
        self.assertEqual(admissions.visit('Event date: 2026-04-04 Entry time: 6:00 PM Show starts at 7:30 PM',
                                          '2026-01-01'), ('2026-04-04', '19:30'))
        self.assertEqual(shows._datetime('Дата мероприятия: 04.04.2026\nВход: 18:00\nНачало концерта: 19:30',
                                         'Билет', '2026-01-01'), ('2026-04-04', '19:30'))
