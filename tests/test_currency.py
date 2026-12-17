"""Искусственные примеры зарубежных билетов и оплат."""
import unittest

from mail_lens import engine, insights
from mail_lens.finance import analyze
from mail_lens.finance.extract import extract
from mail_lens.finance.renewals import receipt_total
from mail_lens.life.fares import quote


def notice(text,subject='Your museum tickets'):
    return dict(id='10008',subject=subject,sender='tickets@museum.example',text=text,date='2026-03-04')


class Currencies(unittest.TestCase):
    def test_one_operation_per_reference_not_per_email_or_price(self):
        labels=('Booking #', 'Order No. ', 'Order ', 'N° de commande ', 'Nº de commande : ', 'Order #')
        for label in labels:
            with self.subTest(label=label):
                rows=[]
                for uid,number,day in [('1','AB321','04'),('2','AB322','04'),('3','AB321','05')]:
                    row=notice(f'{label}{number}. Amount paid: EUR 22.00','Museum receipt')
                    rows.append(dict(row,id=uid,date='2026-03-'+day))
                ops=analyze(rows,today='2026-03-06')['operations']
                self.assertCountEqual([(o['order'],o['status'],sorted(o['sources'])) for o in ops],
                                      [('AB321','confirmed',['1','3']),('AB322','confirmed',['2'])])

    def test_no_payment_or_misleading_reference(self):
        for label in ('Booking #AB321','N° de commande AB321','Order No. AB321','Order AB321',
                      'Order 2026-03-04','Order','Order 22.00 EUR'):
            with self.subTest(label=label):
                row=notice(f'{label}. Total: EUR 22.00','Booking confirmation')
                self.assertFalse(engine.report([row])['operations'])
        for label in ('Order 2026-03-04','Order 03/04/2026','Order 22.00 EUR','Order confirmation',
                      'Order No. 22.00 EUR','Order #2026-03-04','Order ID 03/04/2026'):
            with self.subTest(label=label):
                row=notice(f'{label}. Amount paid: EUR 22.00','Museum receipt')
                self.assertEqual(extract(row).order,'')

    def test_receipt_subject_does_not_consume_order_label(self):
        labels=('Номер заказа: ', 'ID de la commande ', 'Order ID is ', 'Билет №375 Заказ №')
        for label in labels:
            with self.subTest(label=label):
                rows=[dict(notice(f'{label}{n}\nAmount paid: EUR 22.00','Museum admission receipt'),
                           id=str(n),sender='sales@granite.example') for n in (551234,551235)]
                ops=analyze(rows,today='2026-03-06')['operations']
                self.assertCountEqual([(o['order'],o['status']) for o in ops],
                                      [('551234','confirmed'),('551235','confirmed')])
                self.assertTrue(all(not extract(row).receipt for row in rows))

    def test_cancelled_payment_overrides_receipt(self):
        for status in ('Payment has been cancelled','Payment was canceled','Payment is cancelled',
                       'Payment voided','Payment was voided','Voided','Отмена платежа','Отменён платёж'):
            with self.subTest(status=status):
                row=notice(f'Order #AB321. Amount paid: EUR 22.00. {status}','Museum receipt')
                self.assertFalse(engine.report([row])['operations'])

    def test_paid_totals(self):
        examples=(
            ('Amount paid: AED 63.00','AED',6300),
            ('Tax AED 5.00 Total paid: AED 126.00','AED',12600),
            ('Payment confirmed. Total: 63,25 AED','AED',6325),
            ('Оплачено 120 дирхамов ОАЭ','AED',12000),
            ('You paid AED1,239.50','AED',123950),
            ('Payment received: د.إ.‏ 84.50','AED',8450),
            ('Payment successful. Total: 1 200 GBP','GBP',120000),
            ('Paid £23.50','GBP',2350),
            ('Amount paid: GBP20','GBP',2000),
            ('Amount paid: £1,500','GBP',150000),
            ('Montant payé : 45,00 €','EUR',4500),
            ('Amount paid: €1.234,56','EUR',123456),
            ('Montant payé : 1.234.567,89 EUR','EUR',123456789),
            ('Paiement accepté. Total payé 27,50 EUR','EUR',2750),
            ('Paiement confirmé. Total 25 €','EUR',2500),
        )
        for text,iso,value in examples:
            with self.subTest(text=text):
                row=notice(text)
                data=insights.decorate(engine.report([row]),[row])
                op,=data['operations']
                self.assertEqual((op['amount'],op['currency'],op['status']),(value,iso,'confirmed'))

    def test_minus_needs_a_reason_to_count_as_a_refund(self):
        for value in ('−1 500 ₽','-1500 ₽','−€1.234,56','€-1.234,56'):
            with self.subTest(value=value):
                row=notice('Операция: '+value,'Электронный чек')
                op,=insights.decorate(engine.report([row]),[row])['operations']
                self.assertEqual(op['status'],'review')
                self.assertIsNone(quote('Итого '+value))
        refund=notice('Итого −1 500 ₽','Чек возврата')
        op,=engine.report([refund])['operations']
        self.assertEqual((op['status'],op['amount']),('confirmed',-150000))
        self.assertEqual(quote('Total €1.234,56'),(123456,'EUR'))

    def test_quotes_alone_are_not_charges(self):
        for label,price,iso in [('Total','GBP 125.00','GBP'),('Price','125 AED','AED')]:
            text=f'{label}: {price}'
            self.assertEqual(quote(text),(12500,iso))
            self.assertFalse(extract(notice(text)).status)
        for invalid in ('Paid 123 AEDx','Total paid 400 GBPX','Payment received 120 фунтов',
                        'Total paid: 125 dirhams','Payment received: AED 1.2345'):
            self.assertFalse(extract(notice(invalid)).status)

    def test_negative_signals_override_receipt(self):
        for text in ('Invoice not paid','Payment pending','Payment was declined','Payment unsuccessful',
                     'Платёж не прошёл','Не оплачено','Оплата отклонена','Paiement refusé',
                     'Paiement en attente','Paiement non confirmé','Non payé','Montant non payé'):
            with self.subTest(text=text):
                row=notice(f'{text}. Total: AED 63.00. ФН 123456 ФД 123','Ticket receipt')
                self.assertFalse(extract(row).status)
                self.assertFalse(insights.decorate(engine.report([row]),[row])['operations'])
        for code in ('AED','GBP','£'):
            self.assertIsNone(receipt_total(f'Валюта {code}\nИтого 60\nБезналичными 60\nФН 123456\nФД 123'))

    def test_refund_preserves_currency(self):
        op,=engine.report([notice('Total refunded: £12.50')])['operations']
        self.assertEqual((op['amount'],op['currency']),(-1250,'GBP'))
