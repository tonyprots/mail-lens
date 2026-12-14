"""Искусственные примеры чеков, счетов и уведомлений. Внешние сервисы не вызываются."""
import unittest

from mail_lens import billing, engine, insights
from mail_lens.finance.extract import extract


def notice(subject, text='', *, domain='stripe.com', ident='a', day='2026-11-02'):
    return dict(id=ident, date=day, sender='billing@'+domain, subject=subject, text=text)


def report(*rows, sparse=False):
    base=engine.report([] if sparse else rows, today='2026-11-26')
    return billing.enhance(base,rows) if sparse else insights.decorate(base,rows)


class InternationalPayments(unittest.TestCase):
    def test_paid_invoices(self):
        cases=[
            ('stripe.com','Your receipt from OpenAI, LLC [#1223-8821]',
             'ChatGPT Plus subscription (monthly). Subtotal $25.00 Discount $5.00 Total $20.00 Amount paid $20.00',
             'ChatGPT Plus',2000,'month'),
            ('stripe.com','Invoice paid from Anthropic',
             'Claude Pro — Annual plan Amount paid $240.00 Next billing date: January 15, 2027',
             'Claude Pro',24000,'year'),
            ('elevenlabs.io','Your invoice #B00-1001 was paid',
             'ElevenLabs Creator Plan (Monthly). Total: $22.00','ElevenLabs',2200,'month'),
            ('stripe.com','Your receipt from Eleven Labs','Annual subscription, total: $99.99','ElevenLabs',9999,'year'),
            ('x.com','Payment successful','X API Basic $100/month','X API',10000,'month'),
            ('stripe.com','Receipt from X Corp.','Twitter API Pro monthly plan, total $500.00','X API',50000,'month'),
            ('stripe.com','Your receipt from Notion','Annual plan. Amount paid €42.50','Notion',4250,'year'),
        ]
        for domain,subject,text,title,amount,cycle in cases:
            for sparse in (True,False):
                with self.subTest(title=title,sparse=sparse):
                    data=report(notice(subject,text,domain=domain),sparse=sparse)
                    op,=data['operations']
                    plan,=data['subscriptions']
                    self.assertEqual((op['title'],op['category'],op['amount'],op['status']),
                                     (title,'Подписки',amount,'confirmed'))
                    self.assertEqual((plan['title'],plan['amount'],plan['cycle']),(title,amount,cycle))
                    self.assertEqual(len(plan['renewals']),1)
                    if title=='Claude Pro':
                        self.assertEqual(plan['next_date'],'2027-01-15')
                        self.assertFalse(plan['next_estimated'])

    def test_service_payment_is_not_necessarily_recurring(self):
        cases=[
            ('stripe.com','Your receipt from OpenAI','OpenAI API credits $10.00. Manage your subscription','OpenAI API'),
            ('stripe.com','Your receipt from X Corp.','Twitter API pay-as-you-go. Amount paid $10.00','X API'),
            ('anthropic.com','Payment successful','Claude API credit purchase $10.00','Anthropic API'),
            ('stripe.com','Invoice paid from ElevenLabs','Amount paid $10.00','ElevenLabs'),
            ('openai.com','Payment received','Amount paid USD 10.00. Manage your subscription preferences','OpenAI'),
            ('stripe.com','Your receipt from Anthropic','Amount paid $10.00','Claude'),
        ]
        for domain,subject,text,title in cases:
            with self.subTest(title=title):
                data=report(notice(subject,text,domain=domain))
                op,=data['operations']
                self.assertEqual((op['title'],op['amount'],op['category']),(title,1000,'Онлайн-сервисы'))
                self.assertFalse(data['subscriptions'])

    def test_pending_and_failed_not_paid(self):
        for subject in ['Upcoming invoice','Your invoice from OpenAI','Payment failed',
                        'Your card was declined','Payment reminder','Your subscription will renew',
                        'Your invoice is overdue','Upgrade to a paid plan','Your invoice is not paid']:
            with self.subTest(subject=subject):
                data=report(notice(subject,'ChatGPT Plus subscription $20.00'))
                self.assertFalse([op for op in data['operations'] if op['status']=='confirmed'])
                self.assertFalse([p for p in data['subscriptions'] if p.get('renewals') or p['status']=='active'])

    def test_receipt_and_invoice_from_different_domains_form_one_charge(self):
        row=notice('Your receipt from OpenAI [#1234-5678]',
                   'ChatGPT Plus subscription, monthly. Invoice number INV-X1002. Amount paid $20.00')
        copy=notice('Invoice #INV-X1002 paid','Amount paid $20.00',domain='openai.com',ident='b',day='2026-11-03')
        refund=notice('Your refund from OpenAI','Invoice number INV-X1002. Amount paid $20.00. Amount refunded $4.99.',
                      ident='c',day='2026-11-04')
        for sparse in (False,True):
            with self.subTest(sparse=sparse):
                data=report(refund,copy,row,sparse=sparse)
                credit,paid=data['operations']
                self.assertEqual(len(paid['sources']),2)
                self.assertEqual((paid['title'],paid['amount']),('ChatGPT Plus',2000))
                self.assertEqual((credit['amount'],credit['refund_of']),(-499,paid['id']))
                plan,=data['subscriptions']
                self.assertEqual(len(plan['renewals']),1)
                self.assertNotIn('INV-X1002',str(plan))

    def test_duplicate_receipt_and_two_distinct_partial_refunds(self):
        paid=notice('Your receipt from Anthropic [#1234-5946]','Invoice number BH-321. Amount paid $20.00')
        credit=lambda i:notice('Refund issued by Anthropic',f'Invoice number BH-321. Refund ID re_{i}. Amount refunded $4.50',
                               ident=i,day='2026-11-03')
        data=report(paid,dict(paid,id='q'),credit('c'),credit('d'))
        self.assertEqual(sorted(o['amount'] for o in data['operations'] if o['status']=='confirmed'),[-450,-450,2000])
        self.assertEqual(len({o['refund_of'] for o in data['operations'] if o['amount']<0}),1)
        pending=extract(notice('Refund pending','Your refund of $5.00 will be processed.'))
        self.assertEqual((pending.status,pending.amount),('pending',-500))

    def test_conflicting_versions_and_independent_merchants(self):
        first=notice('Invoice #LAB-421 paid','Your receipt from ElevenLabs, amount paid $11')
        copy=notice('Invoice #LAB-421 paid','Your receipt from ElevenLabs, amount paid $12',ident='b')
        other=notice('Invoice #LAB-421 paid','Your receipt from Notion, amount paid $11',ident='c')
        records=report(first,copy,other)['operations']
        self.assertEqual({o['title']:o['status'] for o in records},{'ElevenLabs':'review','Notion':'confirmed'})

    def test_cancel_stops_forecast_and_keeps_history(self):
        paid=notice('Your receipt from Anthropic','Claude Pro monthly subscription $20.00. Next payment: 2 Dec 2026')
        stop=notice('Your Claude Pro subscription has been cancelled',
                    'Access until December 2nd, 2026',ident='b',domain='anthropic.com',day='2026-11-18')
        data=report(paid,stop)
        plan,=data['subscriptions']
        self.assertEqual((plan['status'],plan['next_date'],plan['access_until']),('cancelled','','2026-12-02'))
        self.assertEqual(len(plan['renewals']),1)
        self.assertEqual(len(data['operations']),1)

    def test_generic_cancellation_for_a_single_paid_tier(self):
        paid=notice('Your receipt from OpenAI','ChatGPT Plus subscription $20.00. Next payment: 2 Dec 2026')
        stop=notice('Your subscription has been cancelled',ident='b',domain='openai.com',day='2026-11-18')
        plan,=report(paid,stop)['subscriptions']
        self.assertEqual((plan['title'],plan['status'],plan['next_date']),('ChatGPT Plus','cancelled',''))

    def test_local_services(self):
        for domain,title in [('plus.yandex.ru','Яндекс Плюс'),('ivi.ru','Иви'),('zvuk.com','Звук'),
                             ('start.ru','START'),('kion.ru','KION'),('okko.tv','Okko'),
                             ('sberprime.ru','СберПрайм'),('ozon.ru','Ozon Premium')]:
            with self.subTest(title=title):
                data=report(notice(f'Подписка {title} продлена на месяц','Списано 399 ₽',domain=domain))
                plan,=data['subscriptions']
                self.assertEqual((plan['title'],plan['amount'],plan['cycle']),(title,39900,'month'))
                self.assertFalse(data['marketOrders'])
        movie=report(notice('Покупка фильма','Чек Иви. Оплачено 390 ₽',domain='ivi.ru'))
        self.assertFalse(movie['subscriptions'])
        self.assertEqual(movie['operations'][0]['category'],'Кино')
