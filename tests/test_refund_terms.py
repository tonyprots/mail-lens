"""Искусственные примеры условий возврата в чеке."""
import unittest

from mail_lens import engine, evidence


class RefundTerms(unittest.TestCase):
    def test_refund_conditions_do_not_reverse_a_paid_receipt(self):
        for terms in ('Fees cannot be refunded.', 'Taxes may be refunded separately.',
                      'If refunded, funds return to your card.', 'This order has not been refunded.',
                      'Tickets will not be refunded.', 'Fees that cannot be refunded: EUR 9.40'):
            with self.subTest(terms=terms):
                row = dict(id='one', date='2026-03-04', sender='receipts@store.example',
                           subject='Receipt', text='Amount paid: EUR 47.36\n' + terms)
                report = engine.report([row])
                op, = report['operations']
                self.assertEqual((op['amount'], op['status']), (4736, 'confirmed'))
                self.assertEqual(evidence.verify(report, [row], {})['amounts_matched'], 1)

    def test_confirmed_partial_refund_is_preserved_alongside_terms(self):
        row = dict(id='two', date='2026-03-04', sender='receipts@store.example',
                   subject='Receipt', text='Fees cannot be refunded.\nAmount paid: EUR 47.36\nAmount refunded: EUR 3.40')
        op, = engine.report([row])['operations']
        self.assertEqual((op['amount'], op['status']), (-340, 'confirmed'))
