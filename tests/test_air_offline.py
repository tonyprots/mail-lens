"""Проверка дат в уведомлениях о перелёте на вымышленных билетах."""
import unittest

from mail_lens.life import analyze


def itinerary(subject, text):
    return analyze([dict(id='91002', date='2026-03-01', sender='info@airfrance.fr',
                         subject=subject, text='Flight confirmed\n'+text)])


class FlightNotices(unittest.TestCase):
    def test_conflicting_day_does_not_create_an_extra_flight(self):
        notice = 'Details of your flight to Kazan (03/04/2026)'
        result = itinerary(notice, 'SVO → KZN\nDeparture: 2026-03-02 10:30')
        event, = result['events']
        self.assertEqual(event['status'], 'review')
        self.assertFalse(result['trips'])

    def test_notice_does_not_override_a_possible_day_or_another_leg(self):
        notice = 'Your flight to Kazan (03/04/2026)'
        for day in ('2026-03-04', '2026-04-03'):
            event, = itinerary(notice, f'SVO → KZN\nDeparture: {day} 10:30')['events']
            self.assertEqual((event['status'], event['date']), ('planned', day))
        route = 'SVO → KZN\nDeparture: 2026-03-02 10:30'
        for other in ('Your flight to Sochi (03/04/2026)', 'Check-in for '+notice):
            self.assertTrue(itinerary(other, route)['trips'])
        connecting = route+'\nKZN → AER\nDeparture: 2026-03-03 10:30'
        self.assertEqual([e['status'] for e in itinerary(notice, connecting)['events']],
                         ['planned', 'planned'])
