"""Подтверждения на синтетических примерах. Заказ и дата входа — разные факты."""
import unittest

from mail_lens import engine, shows


DISNEY='disneylandparis.com'
LOUVRE='ticket.louvre.fr'
AFISHA='afisha.yandex.ru'


def mail(i,domain,subject,body='',attachment=False):
    return dict(id=str(i),date='2026-03-01',sender='tickets@'+domain,
                subject=subject,text=body,attachment=attachment)


def report(*rows):
    return shows.enhance(engine.report(rows,today='2026-12-14'),rows)


class TicketConfirmations(unittest.TestCase):
    def test_disney_four_messages_one_day(self):
        examples=[
            mail(1,DISNEY,'Your payment was successful','Dated 1 Day 2 Park Ticket. Valid on 3 July 2026'),
            mail(2,'mail.'+DISNEY,'Your order D12345 confirmed','Thank you for your booking. Valid on Friday, 3 July 2026'),
        ]
        rows=examples+[dict(r,id='copy'+r['id']) for r in examples]
        for order in (rows,rows[::-1]):
            data=report(*order)
            e,=data['events']
            self.assertEqual((e['date'],e['city'],e['show_kind']),('2026-07-03','Марн-ла-Валле','Парки развлечений'))
            self.assertEqual(len(e['sources']),4)
            self.assertNotIn('ticket_count',e)
            self.assertNotIn('D12345',str(data['sources']))
        later=mail(5,DISNEY,'Your booking is confirmed','Valid on 4 July 2026')
        self.assertEqual(len(report(*rows,later)['events']),2)

    def test_louvre_order_date_is_not_visit_date(self):
        row=mail(1,LOUVRE,'Musée du Louvre','Thank you for your ticket order of 1 March 2026. Louvre museum.',True)
        self.assertEqual(shows.priority(row),4)
        event,=report(row,dict(row,id='copy'))['events']
        self.assertTrue(event['specific'] and event['ticket'])
        self.assertEqual((event['title'],event['date'],event['booked'],event['status']),('Лувр','','2026-03-01','review'))
        self.assertEqual(len(event['sources']),2)
        for when in ['Date de visite : 14 juillet 2026','Visit date: 14/07/2026']:
            with self.subTest(when=when):
                dated,=report(dict(row,text=row['text']+' '+when))['events']
                self.assertEqual((dated['date'],dated['status'],dated['city']),('2026-07-14','planned','Париж'))
        for extra in ['Valid until 30 April 2026','Visit date: 31 June 2026','Visit date: 14/07/2026. Valid on 13 July 2026']:
            uncertain,=report(dict(row,text=row['text']+' '+extra))['events']
            self.assertEqual((uncertain['date'],uncertain['status']),('','review'))

    def test_cancellation_scoped_to_issuer_and_order(self):
        paid=mail(1,DISNEY,'Your order D12345 confirmed','Thank you for your booking. Valid on 3 July 2026.')
        stop=mail(2,DISNEY,'Your order D12345 has been cancelled')
        other=mail(3,LOUVRE,'Order number D12345','Thank you for your ticket order of 1 March 2026.')
        for rows in [(paid,stop,other),(other,stop,paid)]:
            e,=report(*rows)['events']
            self.assertEqual(e['title'],'Лувр')
        copy=mail(4,DISNEY,'Your payment was successful','Dated 1 Day 2 Park Ticket. Valid on 3 July 2026')
        self.assertFalse(report(copy,paid,stop)['events'])
        separate=dict(paid,id='5',subject='Your order D99999 confirmed')
        remaining,=report(copy,paid,stop,separate)['events']
        self.assertEqual(len(remaining['sources']),1)
        rejected=mail(4,LOUVRE,'Commande annulée','N° de commande : D12345')
        self.assertFalse(report(other,rejected)['events'])

    def test_promotions_similar_domains_and_failed_orders(self):
        for row in [
                mail(1,DISNEY+'.example','Your payment was successful','Dated 1 Day 2 Park Ticket Valid on 3 July 2026'),
                mail(2,'notlouvre.fr','Your admission tickets','Thank you for your ticket order of 1 March 2026'),
                mail(3,LOUVRE,'Special offer. Your tickets!','Thank you for your ticket order of 1 March 2026',True),
                mail(4,DISNEY,'Book now','Dated 1 Day 2 Park Ticket Valid on 3 July 2026'),
                mail(5,DISNEY,'Payment failed','Dated 1 Day 2 Park Ticket Valid on 3 July 2026'),
                mail(6,DISNEY,'Your order is not confirmed','Dated Park Ticket. Valid on 3 July 2026.'),
                mail(7,DISNEY,'Your hotel booking','Thank you for your booking. Valid on 3 July 2026.'),
                mail(8,LOUVRE,'Newsletter','Your museum tickets',True),
                mail(9,AFISHA+'.example','Ваши билеты в киноклуб','Фильм: Полдень\nСеанс: 14.07.2026 18:00')]:
            with self.subTest(subject=row['subject']):
                self.assertFalse([e for e in report(row)['events'] if e.get('ticket')])

    def test_afisha_club_and_cancellation(self):
        ticket=mail(1,AFISHA,'Ваш билет в киноклуб. Заказ № 421',
                    'Фильм: Полдень\nКиноклуб\nКруг\nСеанс: 14.07.2026 18:00\nПохожие фильмы\nФильм: Второй')
        e,=report(ticket,dict(ticket,id='copy'))['events']
        self.assertEqual((e['title'],e['provider'],e['venue'],e['kind']),('Полдень','Яндекс Афиша','Круг','cinema'))
        self.assertEqual((e['time'],e['date']),('18:00','2026-07-14'))
        stop=mail(2,AFISHA,'Заказ № 421 отменён')
        self.assertFalse(report(ticket,stop)['events'])
        promo=mail(3,AFISHA,'Приглашаем в киноклуб. Купите билеты на показ','Фильм: Полдень')
        self.assertFalse(report(promo)['events'])
