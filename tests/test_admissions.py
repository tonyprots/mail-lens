"""Проверки от отбора заголовка до автономного отчёта. Все письма вымышлены."""
import unittest
from unittest.mock import patch

from mail_lens import admissions, culture, insights, mailbox, standalone, templates


def letter(subject,body,host='basalt.example',local='tickets',**extra):
    assert not culture.provider(host)[0]
    return dict(sender=local+'@'+host,subject=subject,text=body,date='2026-03-19',
                is_read=True,attachment=False) | extra


def summary(*letters):
    rows=[dict(row,id=str(i),text='') for i,row in enumerate(letters,10001)]
    for row in mailbox.shortlist(rows,100):
        row['text']=letters[int(row['id'])-10001]['text']
    allowed=[r for r in rows if templates.safe_header(r)]
    data=mailbox.detailed(allowed,'2026-12-01',{})
    return standalone.snapshot(insights.decorate(data,allowed,link=True))


def entry(order='X2591',host='basalt.example'):
    return letter('Your museum tickets','Venue: Lake Museum\nVisit date: 27 May 2026 10:30\n'
                  'Order #'+order+'\nQuantity: 2',host)


def payment(order='X2591',host='basalt.example'):
    return letter('Receipt for order #'+order,'Amount paid: AED 94.50',host,local='receipts')


class UnknownVenues(unittest.TestCase):
    def test_mailbox_scan_respects_read_limit_and_does_not_export_ids(self):
        from test_mailbox import Fixture
        rows=[entry(),payment(),dict(entry('Z6338'),is_read=False),
              letter('Код доступа к билетам 123456','Скрыто')]
        samples=[dict(r,id=str(i),text='') for i,r in enumerate(rows,10001)]
        api=Fixture(folders=[dict(name='inbox',id=1,messages_count=4,unread_messages_count=1)],
                    pages={'1':dict(items=samples)},texts={str(i):r['text'] for i,r in enumerate(rows,10001)})
        counts=[]
        with patch.object(mailbox.time,'sleep'):
            data=mailbox.scan(api,today='2026-12-01',max_bodies=4,link=True,unsubscribe=False,template_counts=counts)
        report=standalone.snapshot(data)
        self.assertEqual(report['coverage']['body_requests'],2)
        self.assertEqual(sum(r['bodies'] for r in counts),2)
        self.assertNotIn('X2591',str(report))
        self.assertNotIn('Z6338',str(report))
        self.assertEqual(report['events'][0]['id'],report['operations'][0]['event'])

    def test_languages_and_document_fields(self):
        variants=[
            ('Ваши билеты в музей','Музей «Сад звёзд»\nДата посещения: 27 мая 2026\nОплачено 650 ₽',
             'Сад звёзд','Выставки','RUB',65000),
            ('Your admission ticket','<div>Venue: Cloud Gallery</div><div>Entry date: May 27, 2026</div>'
             '<div>Amount paid AED 75</div>','Cloud Gallery','Выставки','AED',7500),
            ('Vos billets pour le parc d’attractions','Lieu: Parc d’attractions du Nord\n'
             'Date de visite : 27 mai 2026\nMontant payé : 25 EUR','Parc d’attractions du Nord','Парки развлечений','EUR',2500),
            ('Your tickets','Venue: Lake Aquarium\nDate of admission: 2026-05-27\nTotal paid: £24.75',
             'Lake Aquarium','Развлечения','GBP',2475),
        ]
        for i,(subject,body,title,kind,currency,amount) in enumerate(variants):
            with self.subTest(subject=subject):
                msg=letter(subject,body,f'place-{i}.example','billetterie' if i==2 else 'noreply')
                self.assertEqual(mailbox.category(dict(msg,text='')),'film')
                data=summary(msg)
                e,=data['events']
                op,=data['operations']
                self.assertEqual((e['date'],e['title'],e['show_kind']),('2026-05-27',title,kind))
                self.assertEqual((op['event'],op['currency'],op['amount'],op['category']),
                                 (e['id'],currency,amount,'Культура'))
                self.assertEqual(op['event_date'],e['date'])

    def test_structured_entries_need_no_known_name(self):
        for subject,text,kind in [
            ('Your entry tickets','Venue: Delta\nDate of entry: 27 May 2026','Без категории'),
            ('Sus entradas','Museo del Lago\nFecha de visita: 27 de mayo de 2026','Выставки'),
            ('Ihre Eintrittskarten','Museum der Zeit\nBesuchsdatum: 27. Mai 2026','Выставки'),
            ('Your tickets','Event: Blue Sky\nVenue: Bright Theatre\nEvent date: 27 May 2026','Театр'),
            ('Your admission ticket','Venue: Shore Zoo\nCity: Bay Town\nAdmission date: 27 May 2026','Развлечения')]:
            with self.subTest(subject=subject):
                e,=summary(letter(subject,text))['events']
                self.assertEqual((e['date'],e['show_kind']),('2026-05-27',kind))
                self.assertEqual(e['city'],'Bay Town' if 'City:' in text else '')

    def test_payment_alone_does_not_create_visit(self):
        for msg in [letter('Кассовый чек','Приход\nВходной билет в музей\nОплачено 400 ₽','mint.example','checks'),
                    letter('Receipt','Museum admission\nAmount paid: GBP 42.00','mint.example','receipts')]:
            with self.subTest(subject=msg['subject']):
                data=summary(msg)
                self.assertFalse(data['events'])
                op,=data['operations']
                self.assertEqual((op['category'],op['status'],op['event']),('Культура','confirmed',''))

    def test_generic_admission_does_not_guess_venue_or_city(self):
        msg=letter('Your admission ticket','Visit date: 27 May 2026\nAmount paid: 40 EUR')
        data=summary(msg)
        e,=data['events']
        self.assertEqual((e['venue'],e['city'],e['title']),('','','Входной билет'))
        self.assertEqual(data['operations'][0]['category'],'Культура')

    def test_same_order_in_separate_messages(self):
        for rows in [(entry(),payment()),(payment(),entry(),entry(),payment())]:
            report=summary(*rows)
            e,=report['events']
            op,=report['operations']
            self.assertEqual((e['ticket_count'],e['time']),(2,'10:30'))
            self.assertEqual((op['event'],op['event_date'],op['title']),(e['id'],'2026-05-27','Lake Museum'))
            self.assertNotIn('X2591',str(report))

    def test_same_price_or_different_host_is_not_a_match(self):
        for receipt in [payment('X2592'),payment(host='cliff.example')]:
            report=summary(entry(),receipt)
            op,=report['operations']
            self.assertFalse(op['event'])
        other=dict(entry(),text=entry()['text'].replace('Lake Museum','Hill Museum'))
        report=summary(entry(),other,payment())
        self.assertEqual(len(report['events']),2)
        self.assertFalse(report['operations'][0]['event'])

    def test_identical_visits_with_distinct_orders_and_cancellation(self):
        for other in (entry('X2592'),entry(host='cliff.example')):
            self.assertEqual(len(summary(other,entry(),entry())['events']),2)
            cancel=letter('Your order X2591 has been cancelled','')
            e,=summary(other,entry(),cancel)['events']
            self.assertEqual(len(e['sources']),1)

    def test_only_a_valid_unambiguous_admission_date(self):
        for label in ('Order date: 27 May 2026','Visit date: 31 June 2026','Valid until 27 May 2026',
                      'Visit date: 27 May 2026\nEntry: 28 May 2026'):
            with self.subTest(label=label):
                msg=letter('Your museum tickets','Venue: Old Town Museum\n'+label)
                e,=summary(msg)['events']
                self.assertEqual((e['status'],e['date'],e['time']),('review','',''))

    def test_receipt_class_and_sender_do_not_prove_admission(self):
        for text in ['Museum shop','Museum membership','Museum restaurant','Gift card','Souvenirs',
                     'Payment failed','Awaiting payment','Support ticket','Your train tickets']:
            with self.subTest(text=text):
                msg=letter('Your museum tickets',text+'\nVenue: Bay Museum\nEntry date: 27 May 2026')
                self.assertFalse(summary(msg)['events'])
                self.assertFalse(admissions.payment_hint('Museum admission receipt '+text))
        for msg in [dict(entry(),subject='Buy tickets to the museum'),dict(entry(),sender='friend@basalt.example'),
                    dict(entry(),subject='Код доступа к билетам 123456'),dict(entry(),is_read=False)]:
            self.assertFalse(mailbox.shortlist([dict(msg,text='')],1))

    def test_totals_and_personal_details(self):
        msg=letter('Your booking confirmation','Venue: Planetarium\nCity: Bay Town\nVisit date: 27 May 2026\n'
                   'Ticket holder: Zeta Person\nOrder #X2591\nTotal: GBP 24',attachment=True)
        report=summary(msg)
        self.assertFalse([op for op in report['operations'] if op['status']=='confirmed'])
        self.assertNotIn('Zeta Person',str(report))
        self.assertNotIn('X2591',str(report))
        self.assertEqual(report['events'][0]['city'],'Bay Town')

    def test_skip_greetings_and_personal_metadata_in_names(self):
        for line in ['Dear Zeta Person, welcome to the museum','Venue: Lake Museum / Customer: Zeta Person',
                     'Venue: Lake Museum / Ref: ABC-123','Musée du Lac – Mme Zeta Person',
                     'Уважаемый Zeta Person, спасибо за посещение музея','Место проведения: Музей Сад. Клиент Zeta Person',
                     'Временная выставка. Имя: Zeta Person','Музей «Сад» — гость Zeta Person']:
            with self.subTest(line=line):
                msg=letter('Your museum tickets',line+'\nVisit date: 27 May 2026\nAmount paid: EUR 40')
                report=summary(msg)
                self.assertEqual(len(report['events']),1)
                self.assertNotIn('Zeta',str(report))
                self.assertNotIn('ABC-123',str(report))

    def test_actual_cancellation_and_terms_are_distinct(self):
        for status in ['Your museum tickets were cancelled','Waiting for payment','Payment was not received',
                       'Your booking was declined','Please complete payment now','You left these tickets in your cart',
                       'Платёж не прошёл','Бронь отменена','Бронирование не подтверждено']:
            with self.subTest(status=status):
                self.assertFalse(summary(dict(entry(),text=entry()['text']+'\n'+status))['events'])
        rules='\nIf your booking is cancelled, we will issue a refund.'
        self.assertEqual(len(summary(dict(entry(),text=entry()['text']+rules))['events']),1)
