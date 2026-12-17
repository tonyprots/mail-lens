"""Подтверждения и ваучеры из вымышленных вложений."""
import unittest

from mail_lens import engine, insights, standalone


def overview(domain, subject, body, *documents):
    row = dict(id='78150', date='2026-03-01', sender='tickets@'+domain,
               subject=subject, text=body, _attachment_texts=documents)
    data = engine.report([row], today='2026-06-30')
    return standalone.snapshot(insights.decorate(data, [row], link=True))


class TravelDocuments(unittest.TestCase):
    def test_boarding_dates_stay_with_their_own_leg(self):
        first = 'Boarding pass\nKZN SVO\nKazan\nMoscow\n07:20 09:50\n02MAR 02MAR'
        second = 'Boarding pass\nSVO AER\nMoscow\n03 MAR 03 MAR\nSochi\n13:10 16:40'
        report = overview('mail.turkishairlines.com', 'Ваш посадочный талон',
                          'Посадочные талоны во вложении', first, second)
        self.assertEqual([(e['origin'], e['city'], e['date'], e['time']) for e in report['events']],
                         [('Казань', 'Москва', '2026-03-02', '07:20'),
                          ('Москва', 'Сочи', '2026-03-03', '13:10')])
        self.assertTrue(all(e['boarding'] for e in report['events']))
        for repeated in ('02MAR\n02MAR', '02MAR\n12 HOURS'):
            with self.subTest(repeated=repeated):
                result = overview('mail.turkishairlines.com', 'Ваш посадочный талон',
                                  'Талон во вложении', first.replace('02MAR 02MAR', repeated))
                self.assertEqual([(e['date'], e['time']) for e in result['events']],
                                 [('2026-03-02', '07:20')])
        for invalid in ('04MAR 04MAR', '03MAR 02MAR', 'Date of birth: 02MAR', 'Issued: 02MAR',
                        'Date of birth:\n02MAR', 'Issued:\n02MAR', 'Issue date\n02MAR', 'Gate:\n02MAR',
                        'Issued:\n02 MAR 2026', 'Issue date\n2026-03-02',
                        '02MAR\n03MAR', '02MAR\n04MAR'):
            with self.subTest(invalid=invalid):
                result = overview('mail.turkishairlines.com', 'Ваш посадочный талон',
                                  'Талон во вложении', first.replace('02MAR 02MAR', invalid))
                self.assertFalse(result['trips'])

    def test_voucher_address_following_property_supplies_only_the_town(self):
        body = 'Отель: Круглая башня\nЗаезд: 12.06.2026\nВыезд: 15.06.2026'
        document = 'Ваучер\nОтель: Круглая башня\n{}\nПроживание\nЗаезд\n12.06.2026\nВыезд\n15.06.2026'

        def stay(address, doc=document):
            return overview('travel.yandex.ru', 'Подтверждение бронирования отеля. Заказ №76543',
                            body, doc.format(address))

        for address, city in (('Россия, Самара, Площадь 12', 'Самара'),
                              ('Fiktive Strasse 3, 10115 Berlin, Germany', 'Берлин'),
                              ('Fiktive Straße 5, 50667 Köln, Germany', 'Кёльн')):
            data = stay(address)
            trip, = data['trips']
            self.assertEqual((trip['city'], trip['date'], trip['end']), (city, '2026-06-12', '2026-06-15'))
            self.assertNotIn(address, str(data))
        for invalid in ('Гость: Самара, Россия', 'Платёж: Самара, Россия', 'Самара, Москва, Россия',
                        'Офис, Самара', 'Самара, support@example.com', 'Улица Москвы, 23', 'Гость\nСамара'):
            with self.subTest(invalid=invalid):
                self.assertFalse(stay(invalid)['trips'])
        self.assertFalse(stay('Самара, Россия', document.replace('12.06', '11.06'))['trips'])
