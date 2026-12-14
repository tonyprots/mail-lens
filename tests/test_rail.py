"""Контрольные купоны с вымышленными номерами и датами."""
import json
import unittest

from mail_lens import engine, insights
from mail_lens.life.rail import coupon


OLD = """Электронный билет (номер) 10123456789012
Номер заказа 10234567890123
Поезд 056ЫА
Вагон 09 Плацкартный
Место 044 Верхнее
Отправление: Москва 05.02.2026 22:00 (МСК)
Прибытие: Новосибирск 07.02.2026 23:00 (МСК+4)
Время отправления (по московскому времени) 05.02.2026 22:00(МСК)
Время прибытия (по московскому времени) 07.02.2026 19:00(МСК)"""

NEW = """ЭЛЕКТРОННЫЙ БИЛЕТ. КОНТРОЛЬНЫЙ КУПОН № 10 123 456 789 012
ПОЕЗД ВАГОН МЕСТО
137 14 025
Отправление
МОСКВА
05.02.2026 ЧТ
22:00 UTC+3, МСК
Прибытие
ЕКАТЕРИНБУРГ
06.02.2026 ПТ
23:00 UTC+5, МСК+2
Возврат онлайн возможен до 05.02.2026 21:00"""


def row(text, subject='Электронный билет на поезд', mid='14567'):
    return dict(id=mid, sender='fixture-coupon@rzd.ru', subject=subject, date='2026-01-03', text=text)


def report(*rows):
    return insights.decorate(engine.report(rows, today='2026-12-01'), rows)


class CouponTests(unittest.TestCase):
    def test_old_local_time_and_separate_moscow_lines_agree(self):
        stub = coupon(OLD)
        self.assertEqual((stub.train, stub.coach, stub.seat), ('056ЫА', '09', '044'))
        self.assertNotEqual(stub.order, stub.ticket)
        self.assertEqual(stub.arrival.utcoffset().total_seconds(), 7 * 3600)
        data = report(row(OLD))
        segment, = data['events']
        self.assertEqual((segment['city'], segment['time'], segment['end'], segment['status']),
                         ('Новосибирск', '22:00', '2026-02-07', 'planned'))
        self.assertNotRegex(json.dumps(data), '10123456789012|10234567890123|Плацкартный')
        self.assertFalse(report(row(OLD.replace('19:00(МСК)', '20:00(МСК)')))['trips'])

    def test_grouped_number_matches_return_but_not_its_deadline(self):
        stub = coupon(NEW)
        self.assertEqual((stub.train, stub.coach, stub.seat, stub.ticket), ('137', '14', '025', '10123456789012'))
        first = row(NEW)
        event, = report(first)['events']
        self.assertEqual((event['status'], event['city'], event['date']), ('planned', 'Екатеринбург', '2026-02-05'))
        refund = row('Номер ЭБ: 10123456789012', 'Вынужденный возврат билета оформлен', '24567')
        self.assertFalse(report(first, refund)['trips'])
        self.assertFalse(report(row(NEW.replace('UTC+5', 'UTC+6')))['trips'])

    def test_waitlist_is_not_a_trip_and_reissue_replaces_old_route(self):
        details = 'Номер заказа: TEST862\nМосква → Казань\nОтправление: 03.02.2026 18:00'
        self.assertFalse(report(row(details, 'Билет на поезд в листе ожидания'))['trips'])
        updated = 'Москва → Тверь\nОтправление: 04.02.2026 9:20 PM'
        replacement = row(f'Старые данные\n{details}\nНовые данные\n{updated}', 'Билет переоформлен', '24567')
        event, = report(row(details), replacement)['events']
        self.assertEqual((event['city'], event['date'], event['time'], event['status']),
                         ('Тверь', '2026-02-04', '21:20', 'changed'))
