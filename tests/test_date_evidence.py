"""Дата покупки, день письма и дата события требуют разных оснований."""
import unittest
from mail_lens import date_evidence
from mail_lens.intake import key


def record(kind, day, *numbers, **fields):
    return dict(kind=kind, status='planned', date=day, sources=[key('mail',str(n)) for n in numbers], **fields)


def check(events, *texts):
    rows = [dict(id=str(n), text=s, subject='Билеты',date='2026-03-08') if isinstance(s,str)
            else dict(s,id=str(n)) for n,s in enumerate(texts,1)]
    return date_evidence.verify({'events':events}, rows)


class EvidenceDates(unittest.TestCase):
    def test_only_explicit_dates_of_corresponding_kind_count(self):
        flight = record('flight','2026-03-08',1)
        movie = record('cinema','2026-03-08',2)
        stay = record('hotel','2026-03-08',3,end='2026-03-11')
        result = check([flight,movie,stay], 'Дата покупки: 08.03.2026\nВылет: 10.03.2026',
                       'Дата продажи: 08.03.2026', dict(text='Бронь',_attachment_texts=[
                           'Заезд: 8 марта 2026\nВыезд: 11 марта 2026']))
        self.assertEqual(result,dict(dates_matched=2,dates_unknown=1,dates_conflict=1))
        self.assertTrue(flight['evidence_conflict'])
        self.assertEqual(flight['date'],'2026-03-08')
        self.assertNotIn('evidence_conflict',movie)

    def test_multiple_legs_rebooking_and_ambiguous_dates_require_review(self):
        one=record('flight','2026-06-05',1)
        two=record('flight','2026-06-06',1)
        moved=record('culture','2026-06-07',2)
        unknown=record('train','2026-06-07',3)
        former=record('hotel','2026-06-06',4)
        former['status']='cancelled'
        result=check([one,two,moved,unknown,former],
                     'Departure: 5 Jun 2026', 'Сеанс: 05.06.2026\nСеанс: 07.06.2026',
                     'Отправление: 04/06/2026', 'Check-in: 2026-06-08')
        self.assertEqual(result,dict(dates_matched=0,dates_unknown=4,dates_conflict=0))

    def test_receipt_date_in_a_different_letter_never_verifies_the_ticket(self):
        item=record('culture','2026-01-05',2)
        result=check([item],'Дата мероприятия: 05.01.2026','Сеанс: 30.02.2026')
        self.assertEqual(result['dates_unknown'],1)
        self.assertFalse(result['dates_conflict'])
