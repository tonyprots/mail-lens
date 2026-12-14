"""Проверки на искусственных квитанциях без данных владельца."""
import unittest
from mail_lens.life import analyze
from mail_lens.life.fares import quote,attach_quotes
from mail_lens.life.timetable import grid,segments


class ConfirmationTests(unittest.TestCase):
    def test_summary_wins_over_components_and_does_not_count_refunds(self):
        self.assertEqual(quote('Цена 100 ₽\nСбор 10 ₽\nИтого 110 ₽\nНДС 20 ₽'),(11000,'RUB'))
        self.assertEqual(quote('Сумма заказа\n12 345,67 ₽'),(1234567,'RUB'))
        self.assertIsNone(quote('Итого 10 €\nИтого 11 €'))
        self.assertIsNone(quote('Сумма возврата 100 ₽\nСбор 10 ₽\nЦена за ночь 5 €'))

    def test_connection_price_attaches_once(self):
        first=dict(id='a',date='2026-03-05',time='07:10',kind='train',status='planned',sources=['one','two'])
        second=dict(first,id='b',time='11:00')
        attach_quotes([second,first],{'one':(5000,'EUR'),'two':(5000,'EUR')})
        self.assertNotIn('quote',second)
        self.assertEqual(first['quote']['amount'],5000)
        self.assertEqual(set(first['quote']['segments']),{'a','b'})

    def test_train_changes_do_not_become_a_through_train(self):
        raw='Booking confirmation\n2026-04-04\n07:40 London\n10:33 Bruxelles\nChange\n11:05 Bruxelles\n13:07 Rotterdam\nTotal 45 €'
        report=analyze([dict(id='x',subject='Your ticket',sender='post@int.belgiantrain.be',date='2026-03-31',text=raw)])
        self.assertEqual([(e['origin'],e['city']) for e in report['events']],[('Лондон','Брюссель'),('Брюссель','Роттердам')])
        self.assertEqual(report['events'][0]['quote']['currency'],'EUR')
        self.assertNotIn('quote',report['events'][1])

    def test_airport_codes_without_a_nearby_date_are_not_enough(self):
        text='CDG VIE\n12:40 3APR 15:10'
        for ref,expected in [('2026-04-02',1),('2026-01-03',0)]:
            elements=grid(text,ref,airline=True)
            rows=list(segments(elements,'turkishairlines.com',ref))
            self.assertEqual(len(rows),expected)
            if rows:self.assertEqual(rows[0][:3],('Париж','Вена','2026-04-03'))

    def test_bus_schedule_and_no_city_from_terms(self):
        raw='2026-05-01\n10:00 Gent\n12:00 Amsterdam\nFor services to London see terms'
        record=list(segments(grid(raw,'2026-03-02'),'flixbus.com','2026-03-02'))
        self.assertEqual(record,[('Гент','Амстердам','2026-05-01','2026-05-01','10:00')])


if __name__=='__main__':unittest.main()
