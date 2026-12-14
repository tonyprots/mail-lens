"""Искусственные примеры проката и уведомлений. В письмах нет реальных поездок."""
import unittest

from mail_lens import engine, insights, mailbox, orders, retail, standalone
from mail_lens.finance import city


DAY='2026-04-04'
WARNING='Parking warning about your recent Lime trip'


def notice(host,subject,body='',mid=1):
    return dict(sender='notice@'+host,subject=subject,text=body,id=str(76000+mid),date=DAY,is_read=True)


def report(*rows):
    return insights.decorate(engine.report(rows,today=DAY),rows,link=True)


class InternationalRides(unittest.TestCase):
    def test_parking_is_separate_from_rides(self):
        body='During your recent Lime ride, your bike was parked improperly. Route Street. Amount paid $42.'
        row=notice('notice.li.me',WARNING,body)
        self.assertEqual(mailbox.category(row),'money')
        data=report(row,row,dict(row,id='76002'))
        city.enhance(data,[row],link=True)
        safe=standalone.snapshot(data)
        self.assertEqual(len(safe['cityMentions']),1)
        self.assertFalse(safe.get('taxiRides') or safe.get('cityRides') or safe['operations'])
        self.assertNotIn('Street',str(safe))
        for item in safe['cityMentions']:
            self.assertEqual(set(item),{'provider','mode','source'})
            self.assertEqual((item['provider'],item['mode']),('Lime','bike'))
            self.assertEqual(safe['sources'][item['source']]['date'],DAY)
            self.assertIn(item['source'],safe['mailLinks'])

    def test_notice_dedup_needs_same_day_domain_subject_and_body(self):
        body='During your recent Lime ride your scooter was incorrectly parked.'
        row=notice('li.me',WARNING,body)
        rows=[row,dict(row,id='76002'),dict(row,id='76003',date='2026-04-03'),
              dict(row,id='76004',text=body+' Zone 2'),dict(row,id='76005',sender='no@notice.li.me'),
              dict(row,id='76006',subject=WARNING+' (2)')]
        data=report(*rows)
        city.enhance(data,list(reversed(rows)),link=True)
        self.assertEqual(len(data['cityMentions']),5)

    def test_temporary_access_and_overage_are_not_rides_or_receipts(self):
        host='velib-metropole.fr'
        access=notice(host,'Your 24-hour pass is activated','Pass number 77711')
        extra=notice(host,'Excess time fee for a rental',
                     'Balance for the test pass. We charge €8,2 to the card on file. '
                     'For longer rentals we charge additional fees according to the rates.',2)
        rows=[access,extra,dict(access,id='76003'),dict(extra,id='76004')]
        for row in rows:self.assertEqual(mailbox.category(row),'money')
        data=report(*rows)
        for item in data['cityMentions']:item.update(title='Private',address='Example',text='Secret')
        safe=standalone.snapshot(data)
        self.assertEqual(len(safe['cityMentions']),2)
        self.assertFalse(safe.get('taxiRides') or safe.get('cityRides') or safe['operations'] or safe['subscriptions'])
        self.assertNotIn('77711',str(safe))
        self.assertNotIn('card on file',str(safe))
        for item in safe['cityMentions']:
            expected=dict(provider='Vélib',mode='bike',source=item['source'],kind=item['kind'])
            if item['kind']=='overage':expected.update(amount=820,currency='EUR')
            self.assertEqual(item,expected)
            self.assertEqual(safe['mailLinks'][item['source']],{'pass':'76001','overage':'76002'}[item['kind']])

    def test_bike_access_templates_generalize_and_exclude_guides_and_rates(self):
        access=notice('nextbike.de','Your day pass confirmation')
        charge=notice('donkey.bike','Overage charge for bicycle rental','We charge 4,25 EUR for bike use.',2)
        data=report(access,charge)
        self.assertEqual({(m['provider'],m['kind'],m.get('amount')) for m in data['cityMentions']},
                         {('nextbike','pass',None),('Donkey Republic','overage',425)})
        self.assertFalse(data['operations'] or data['subscriptions'] or data.get('cityRides'))
        for row in [notice('graoulib-eurometropolemetz.eu',head,'Votre vélo a bien été restitué.') for head in
                    ['Nos points de retrait','Guide des vélos en libre-service']]+[
                dict(access,sender='notice@nextbike.de.example'),dict(access,subject='Re: '+access['subject']),
                dict(access,text='Your pass has been cancelled.'),dict(access,subject='Day pass discount'),
                dict(charge,text='If you exceed the time, we charge €5.'),
                dict(charge,text='We charge €6 per minute.'),dict(charge,text='We charge €4. We charge €6.'),
                dict(charge,text='We charge $8.'),dict(charge,text='Your payment failed. We charge €5.'),
                dict(charge,text='€5'),dict(charge,text='We charge €0.'),dict(charge,text='')]:
            with self.subTest(subject=row['subject'],body=row['text']):
                data=report(row)
                self.assertFalse(data.get('cityRides') or data.get('taxiRides') or data.get('cityMentions'))

    def test_warning_requires_specific_body_and_domain(self):
        template='During your recent Lime ride your {} was incorrectly parked.'
        for word,mode in [('e-bike','bike'),('electric bicycle','bike'),('e-scooter','scooter'),('vehicle','rental')]:
            with self.subTest(word=word):
                row=notice('li.me',WARNING,template.format(word))
                self.assertEqual(report(row)['cityMentions'][0]['mode'],mode)
        row=notice('notice.li.me',WARNING,template.format('bike'))
        for changes in [dict(sender='notify@li.me.example'),dict(sender='notice@bolt.eu'),dict(medical=True),
                        dict(subject='Re: '+WARNING),dict(text='Park your bike correctly.'),dict(sent=True),
                        dict(text=''),dict(date='2027-01-01')]:
            with self.subTest(changes=changes):
                data=report(dict(row,**changes))
                self.assertFalse(data.get('cityMentions') or data.get('cityRides') or data.get('taxiRides'))

    def test_bolt_uses_actual_duration_and_trip_total(self):
        row=notice('bolt.eu','Ваша поездка на электровелосипеде',
                   'Бронирование 0,23 € 2 мин. Поездка 3,19 €. Итого 3,42 € Информация о поездке. Электровелосипед 4,21 км 15 мин')
        data=report(row)
        ride,=data['cityRides']
        self.assertEqual((ride['mode'],ride['provider'],ride['currency'],ride['amount'],ride['minutes'],ride['meters']),
                         ('bike','Bolt','EUR',342,15,4210))
        self.assertFalse(data.get('taxiRides') or data['operations'])
        taxi=notice('bolt.eu','Your trip with Bolt','Driver: Example. Distance 8.5 km. Duration 25 min. Total €16.50')
        taxi_data=report(taxi)
        self.assertFalse(taxi_data.get('cityRides'))
        self.assertEqual(taxi_data['taxiRides'][0]['amount'],1650)

    def test_bolt_route_after_discount(self):
        row=notice('bolt.eu','Ваша поездка на электровелосипеде',
                   'Итого 3,60 € Скидка 1,20 € Списано 2,40 € Информация о поездке. Электровелосипед 3,17 км 13 мин')
        ride,=report(row)['cityRides']
        self.assertEqual((ride['amount'],ride['minutes'],ride['meters']),(240,13,3170))

    def test_receipt_metrics_and_deduplication(self):
        body='Your e-bike. Ride ID: abc123. Duration: 12 min. Distance: 2.45 km. Total: $4.25. Amount paid: $4.25. Receipt ID: ABCDE'
        row=notice('li.me','Your Lime ride receipt',body)
        data=report(row,dict(row,id='76002'))
        ride,=data['cityRides']
        self.assertEqual((ride['mode'],ride['currency'],ride['amount'],ride['minutes'],ride['meters']),
                         ('bike','USD',425,12,2450))
        self.assertEqual([o['amount'] for o in data['operations']],[425])
        self.assertNotIn('abc123',str(standalone.snapshot(data)))
        for host,mode,label in [('tier.app','scooter','Vehicle type: E-scooter'),
                                ('ridedott.com','bike','Vehicle: electric bike'),('voi.com','scooter','Scooter'),
                                ('bird.co','rental','Vehicle'),('nextbike.de','bike',''),
                                ('donkey.bike','bike',''),('spin.app','rental',''),('beryl.cc','rental','')]:
            with self.subTest(host=host):
                row=notice('mail.'+host,'Your receipt',label+' 12 min · 3.65 km. Total EUR 4.12')
                item,=report(row)['cityRides']
                self.assertEqual((item['mode'],item['minutes'],item['meters'],item['amount']),(mode,12,3650,412))

    def test_no_pass_invitation_or_reservation(self):
        self.assertEqual(mailbox.category(notice('li.me','Your LimePass receipt')),'subs')
        self.assertEqual(mailbox.category(notice('li.me','Monthly LimePass renewal')),'subs')
        self.assertNotEqual(mailbox.category(notice('li.me','Wallet top-up receipt')),'subs')
        for host,subject,body in [
            ('li.me','LimePass receipt','30 minutes, total $19'),
            ('li.me','Your Lime receipt','LimePass 30 minutes. Total $19'),
            ('li.me','You are invited to ride with Lime','Your bike. 30 min. Total $12'),
            ('li.me','Thanks for riding this year!','Your total this year $119'),
            ('li.me','Your ride receipt','Your ride was cancelled'),
            ('bolt.eu','Your receipt','Bolt Food. Driver Example. Total €24.99. Duration: 30 minutes.'),
            ('bolt.eu','Your receipt','Reservation 0,30 € 3 minutes Total €0,30'),
            ('bolt.eu','Чек','Бронирование 0,30 € 3 мин Итого 0,30 € 3 км 21 мин'),
            ('li.me.example','Your ride receipt','Duration 12 min. Total $6')]:
            with self.subTest(subject=subject):
                data=report(notice(host,subject,body))
                self.assertFalse(data.get('cityRides') or data.get('taxiRides') or data.get('cityMentions'))

    def test_avito_status_in_body(self):
        transit=notice('avito.ru','Заказ в пути','Номер заказа: 123451')
        pickup=notice('avito.ru','Заберите заказ','Получите заказ в пункте выдачи. Заберите свой заказ № 123451',2)
        self.assertEqual(retail.avito_side(transit),'delivery')
        self.assertEqual(retail.avito_side(pickup),'buyer')
        for rows in [(transit,pickup),(pickup,transit)]:
            data={'asof':DAY}
            orders.attach(data,rows)
            entry,=data['shopRecords']
            self.assertEqual((entry['status'],len(entry['sources']),data['order_count']),('ready',2,1))
        self.assertEqual(retail.avito_side(dict(transit,text='Покупатель выбрал доставку. Покупатель получит заказ.')),'seller')
        self.assertEqual(retail.avito_side(dict(transit,text='Вы отправили товар.')),'seller')
