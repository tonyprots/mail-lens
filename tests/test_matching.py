"""Синтетические проверки связи уже распознанных событий с отдельными чеками."""
import unittest

from mail_lens import billing, engine, insights
from mail_lens.finance import matching
from mail_lens.intake import key


def message(i,host,text,day='2025-03-09'):
    return dict(id=str(i),date=day,sender='billing@'+host,subject='Кассовый чек' if host=='ofd.ru' else 'Билет',text=text)


def event(kind,i=1,**changes):
    result=dict(id=str(i),sources=[key('mail','1')],kind=kind,status='planned',
                date='2025-05-04',time='19:30',title='Медная комета',ticket=True,
                specific=True,origin='',city='',provider='Ticketscloud')
    return dict(result,**changes)


def reconcile(rows,events):
    sources={key('mail',r['id']):dict(date=r['date'],domain=r['sender'].split('@')[1]) for r in rows}
    ledger=[dict(id=r['id'],title='Чек',event='',event_date='',date=r['date'],status='confirmed',
                 category='Без категории',amount=53000,sources=[key('mail',r['id'])]) for r in rows if r['sender'].endswith('@ofd.ru')]
    report=dict(events=events,operations=ledger,sources=sources)
    matching.link_receipts(report,rows)
    billing.describe_operations(report)
    return ledger


class MatchReceipts(unittest.TestCase):
    def test_cinema_receipt_counts_seats_once_and_omits_ticket_details(self):
        film='1: 08.04.2025 20:45 к/ф Воздушный замок 3D,12+, з.2 синий, р.8, м.3,987654'
        other=film.replace('м.3','м.4')
        row=message(7,'ofd.ru','\n'.join([film,other,film])+'\nИтого 800 ₽\nБезналичными 800 ₽')
        data=insights.decorate(engine.report([row],today='2025-06-08'),[row])
        event,=data['events']
        op,=data['operations']
        self.assertEqual((event['title'],event['date'],event['ticket_count']),('Воздушный замок','2025-04-08',2))
        self.assertEqual((op['event'],op['category']),(event['id'],'Кино'))
        self.assertNotIn('987654',str(data))
        for extra in [film.replace('20:45','21:15'),film.replace('08.04','31.02')]:
            changed=dict(row,text=extra+'\n'+row['text'])
            self.assertFalse(insights.decorate(engine.report([changed]),[changed])['events'])

    def test_data_plan_is_connectivity_without_assuming_renewal(self):
        r=message(7,'ofd.ru','1: Пакет интернет-трафика 7 ГБ\n1 x 420.00\nИтого 420 ₽')
        result=insights.decorate(engine.report([r]),[r])
        self.assertEqual(result['operations'][0]['category'],'Связь')
        self.assertFalse(result['subscriptions'])

    def test_explicit_show_order_resolves_collisions_or_blocks_weaker_match(self):
        a=dict(message(1,'ticketscloud.org',''),subject='Оплачен заказ 347161')
        b=dict(a,id='2',subject='Оплачен заказ 928123')
        receipt=message(7,'ofd.ru','ООО Тикетсклауд\n928123. Билет: Медная комета, балкон')
        sessions=[event('culture'),event('culture',2,sources=[key('mail','2')],time='11:00')]
        self.assertEqual(reconcile([a,b,receipt],sessions)[0]['event'],'2')
        self.assertFalse(reconcile([a,receipt],sessions[:1])[0]['event'])

    def test_receipt_without_ticket_is_an_expense_only(self):
        receipt=message(7,'ofd.ru','ООО Тикетсклауд\n1. Билет: Линия горизонта, сектор 1')
        op,=reconcile([receipt],[])
        self.assertEqual((op['title'],op['category'],op['event']),('Ticketscloud · Билеты','Культура',''))
        self.assertNotIn('горизонта',str(op))

    def test_booking_site_does_not_invent_performance(self):
        row=message(7,'eventobot.net','Покупка билетов. Ваш заказ № 4721. Оплачено 650 ₽')
        row['subject']='Электронные билеты'
        data=insights.decorate(engine.report([row]),[row])
        op,=data['operations']
        self.assertEqual((op['title'],op['category']),('Eventobot · Билеты','Культура'))
        self.assertFalse(any(e['status']=='planned' for e in data['events']))

    def test_explicit_merchant_and_item_title(self):
        ticket=message(1,'ticketscloud.org','Ваш билет')
        receipt=message(2,'ofd.ru','ООО Тикетсклауд\n9381. Билет: Медная комета, балкон\n1 x 530.00','2025-03-10')
        for rows in ([ticket,receipt],[receipt,ticket]):
            op,=reconcile(rows,[event('culture')])
            self.assertEqual((op['title'],op['event'],op['category']),('Медная комета','1','Культура'))
        for ambiguity in ([event('culture'),event('culture',2)], [event('culture',status='cancelled')]):
            self.assertFalse(reconcile([ticket,receipt],ambiguity)[0]['event'])
        for wrong in ('Чужая касса\nБилет: Медная комета','Ticketscloud\nБилет: Медная комета 2',
                      'Ticketscloud\nБилет: Медная комета\nБилет: Южный порт'):
            self.assertFalse(reconcile([ticket,dict(receipt,text=wrong)],[event('culture')])[0]['event'])
        self.assertFalse(reconcile([ticket,dict(receipt,date='2025-04-04')],[event('culture')])[0]['event'])

    def test_travel_reference_and_service_are_both_required(self):
        for kind,words in [('flight','Авиабилет'),('train','Железнодорожный билет'),('hotel','Оплата проживания')]:
            e=event(kind,origin='Томск',city='Омск')
            confirmation=message(1,'trip.com','Booking reference: TST104')
            for desc,code,match in [(words,'TST104',True),(words,'TST105',False),('Книга','TST104',False)]:
                rows=[confirmation,message(2,'ofd.ru',desc+'\nЗаказ № '+code)]
                op,=reconcile(rows,[e])
                self.assertEqual(bool(op['event']),match)
                if match:
                    self.assertEqual(op['category'],'Проживание' if kind=='hotel' else 'Дорога')
                    self.assertNotIn(code,str(op))
            other=event(kind,2)
            receipt=message(2,'ofd.ru',words+' Заказ № TST104')
            self.assertFalse(reconcile([confirmation,receipt],[e,other])[0]['event'])

    def test_round_trip_has_one_amount_and_no_arbitrary_leg(self):
        rows=[message(1,'rzd.ru','Документы\n11111111111111\n22222222222222'),
              message(2,'ofd.ru','Билет РЖД документ №11111111111111\nБилет РЖД документ №22222222222222')]
        legs=[event('train',origin='Омск',city='Томск'),event('train',2,origin='Томск',city='Омск',date='2025-05-11')]
        op,=reconcile(rows,legs)
        self.assertEqual((op['title'],op['event'],op['event_date']),('Поезд · Омск → Томск → Омск','',''))
        self.assertFalse(reconcile([rows[0],dict(rows[1],text='Билет РЖД документ №33333333333333')],legs)[0]['event'])
        self.assertEqual(reconcile(rows,legs[:1])[0]['event'],'1')

    def test_merchant_and_receipt_in_full_report(self):
        a=message(1,'ticketscloud.com','Билеты на спектакль\nМедная комета\n04.05.2025 19:30')
        a['subject']='Ваши билеты на спектакль «Медная комета»'
        b=message(2,'ofd.ru','ООО Тикетсклауд\n9381. Билет: Медная комета, балкон\n1 x 530.00\nИтого 530 ₽')
        data=insights.decorate(engine.report([a,b],today='2025-06-08'),[a,b])
        self.assertEqual(len(data['events']),1)
        op,=data['operations']
        self.assertEqual(op['event'],data['events'][0]['id'])
        self.assertEqual((op['category'],op['amount']),('Театр',53000))
