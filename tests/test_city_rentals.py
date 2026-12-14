"""Искусственные отчёты о городском прокате на нескольких языках."""
import unittest

from mail_lens import engine, insights, mailbox, standalone


def notice(host,subject,text='',number=1):
    return dict(sender='notice@'+host,subject=subject,text=text,id=str(75100+number),
                date='2026-07-12',is_read=True)


def report(*rows):
    data=insights.decorate(engine.report(rows,today='2026-07-13'),rows,link=True)
    return standalone.snapshot(data)


class RentalReceipts(unittest.TestCase):
    def test_return_and_ride_receipts(self):
        examples=[
            ('mail.veloh.lu','Confirmation de retour de votre vélo',
             'Date du trajet : 11/07/2026. Durée de location : 00:17:35. Distance : 3200 m. Montant payé 1,50 €',
             'velOH','bike',17,3200,150,'2026-07-11'),
            ('mail.jcdecaux.com',"vel’OH! Luxembourg - Votre trajet",
             'Trajet n° 101302. Durée du trajet : 16 min. Distance : 2,7 km. Montant total : 2 €',
             'velOH','bike',16,2700,200,'2026-07-12'),
            ('mail.jcdecaux.be','Villo! Retour de votre vélo confirmé',
             'Durée : 13 min. Départ : Station Exemple. Vélo n° 00123.',
             'Villo','bike',13,0,0,'2026-07-12'),
            ('villo.be','Je fiets is teruggebracht','Ritduur: 18 minuten. Afstand: 3,03 km.',
             'Villo','bike',18,3030,0,'2026-07-12'),
            ('graoulib-eurometropolemetz.eu','Votre vélo a bien été restitué','Durée de la location : 17 min. Distance parcourue : 1,4 km.',
             'GRAOULIB','bike',17,1400,0,'2026-07-12'),
            ('velo-antwerpen.be','Uw rit is beëindigd','Duur van de rit: 16 minuten. Afstand 2,42 km. Ritprijs: €1,50.',
             'Velo Antwerpen','bike',16,2420,150,'2026-07-12'),
            ('nextbike.de','Deine Fahrt mit nextbike','Fahrt-ID: X654. Mietdauer: 1 Std. 12 Min. Strecke: 16,2 km. Gesamtbetrag: 4,25 €',
             'nextbike','bike',72,16200,425,'2026-07-12'),
            ('nextbike.at','Fahrrad erfolgreich zurückgegeben','Mietdauer: 13 Minuten.',
             'nextbike','bike',13,0,0,'2026-07-12'),
            ('li.me','Your Lime e-bike ride','Ride ID: test89. Ride duration: 13m 05s. Distance: 1.5 mi. Total $3.50',
             'Lime','bike',13,2414,350,'2026-07-12'),
            ('limebike.com','Your Lime ride receipt','Your scooter. Duration: 12 min. Distance: 1.7 km. Ride total $5.25. Discount $1.00. Amount paid $4.25',
             'Lime','scooter',12,1700,425,'2026-07-12'),
            ('bolt.eu','Votre reçu de trajet','Trottinette électrique. Durée : 14 min. Distance : 2,3 km. Total TTC : 4,15 €',
             'Bolt','scooter',14,2300,415,'2026-07-12'),
            ('bolt.eu','Your Bolt ride receipt','Your e-bike. Reservation duration: 2 min. Ride duration: 19 min. Distance: 2.6 km. Total €5.25',
             'Bolt','bike',19,2600,525,'2026-07-12'),
            ('bolt.eu','Bolt Drive rental receipt','Car sharing. Distance 8.5 km. Duration 17 min. Amount paid €9.20',
             'Bolt','car',17,8500,920,'2026-07-12'),
            ('citydrive.ru','Отчёт о завершённой аренде','Длительность поездки: 00:26:00. Пробег 9 км. Списано 517 ₽',
             'Ситидрайв','car',26,9000,51700,'2026-07-12'),
        ]
        for host,subject,body,provider,mode,minutes,meters,amount,day in examples:
            with self.subTest(subject=subject):
                row=notice(host,subject,body)
                self.assertEqual(mailbox.category(row),'money')
                data=report(row)
                ride,=data['cityRides']
                self.assertEqual((ride['provider'],ride['mode'],ride['minutes'],ride['meters'],ride['amount'],ride['date']),
                                 (provider,mode,minutes,meters,amount,day))
                self.assertEqual(ride['currency'],('USD' if provider=='Lime' else 'RUB' if host=='citydrive.ru' else 'EUR') if amount else '')
                self.assertFalse(data.get('taxiRides'))
                self.assertNotIn('Station Exemple',str(data))

    def test_ambiguous_modalities_and_unit_price(self):
        for body in ('Vehicle type: scooter or bike. Duration 10 min. Price $0.30/min.',
                     'Vehicle type: scooter. Vehicle: e-bike. Duration 10 min. Total $0.30 per minute.',
                     'Duration 10 min. https://example.com/scooter/ Total $0.30 per minute.',
                     'Duration 10 min. Total $3.00. Total $4.00.'):
            with self.subTest(body=body):
                ride,=report(notice('li.me','Your Lime ride receipt',body))['cityRides']
                self.assertEqual((ride['mode'],ride['minutes'],ride['amount'],ride['currency']),('rental',10,0,''))

    def test_no_pass_promo_or_other_seller(self):
        for host,subject,body in [
            ('li.me','Your ride receipt','Wallet top-up $10. Duration 12 min.'),
            ('li.me','Your ride receipt','Your payment failed. Total 2 €. Ride duration: 14 min.'),
            ('lime-shop.com','Your ride receipt','E-bike. Duration 12 min. Total $4.'),
            ('li.me.example','Ride completed','Ride duration: 29 min.'),
            ('veloh.lu','Votre reçu','Abonnement annuel. 30 min. Total 18 €.'),
            ('veloh.lu','Votre trajet','Recharge de votre compte. Durée 15 min. Total 10 €.'),
            ('veloh.lu','Vélo non restitué','Pénalité. Durée 26 min. Total 10 €.'),
            ('jcdecaux.com','Your receipt','Advertising. Duration 18 min. Total €150.'),
            ('nextbike.de','Rechnung','Monatsabo. 30 Minuten. Gesamtbetrag 9,00 €'),
            ('graoulib-eurometropolemetz.eu','Votre facture','Forfait mensuel. Durée 30 min. Total 12 €.'),
            ('velo-antwerpen.be','Uw rit','Weekpas. 30 minuten. Totaal €11,00.'),
            ('citydrive.ru','Аренда завершена','Пополнение баланса. Итого 500 ₽'),
            ('citydrive.ru','Аренда завершена','Проездной на 30 минут. Итого 700 ₽'),
            ('bolt.eu','Your receipt','Bolt Plus. Duration 20 min. Total €4.99.'),
            ('li.me','Your Lime ride receipt','LimePass for 30 minutes. Total $20.'),
            ('li.me','Your receipt','Your 30 minute ride pass. Total $20.'),
            ('li.me','Your ride receipt','Your ride was not completed. Duration: 0 min.'),
            ('li.me','Your ride receipt','Upgrade to LimePass and get 30 minutes per day.'),
            ('bolt.eu','Your Bolt ride receipt','Duration 12 min. Distance 2 km. Total $3.50'),
            ('li.me','Your receipt','Ride ID: AB231. Ride ID: AB232. 30 min. Total $20.'),
        ]:
            with self.subTest(subject=subject,body=body):
                data=report(notice(host,subject,body))
                self.assertFalse(data.get('cityRides') or data.get('taxiRides'))

    def test_explicit_vehicle_precedes_unspecified_fiscal_line(self):
        body='Приход. Вуш. Начало поездки с Whoosh. Поминутный тариф Whoosh. Арендная плата. Аренда электросамоката. Итого 82 ₽. ФН 2345 ФД 1234.'
        ride,=report(notice('ofd.ru','Кассовый чек',body))['cityRides']
        self.assertEqual((ride['provider'],ride['mode']),('Whoosh','scooter'))

    def test_bike_number_is_not_a_ride_number(self):
        body='Vélo n° 554. Trajet n° {}. Durée : 19 min.'
        rows=[notice('villo.be','Retour de votre vélo confirmé',body.format(n),i)
              for i,n in enumerate([9001,9001,9002])]
        rides=report(*rows)['cityRides']
        self.assertEqual(len(rides),2)
        self.assertNotIn('9001',str(rides))

    def test_receipt_notices_without_identifiers_remain_distinct(self):
        body='Receipt notice. Duration: 12 min. Distance: 2 km. Total $2.'
        rows=[notice('li.me','Your Lime ride receipt',body,i) for i in (1,2)]
        self.assertEqual(len(report(*rows)['cityRides']),2)
