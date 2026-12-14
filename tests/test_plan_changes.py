"""Подтверждения тарифа и деньги проверяем раздельно, на искусственных письмах."""
import unittest

from mail_lens import billing, engine, mailbox, standalone


def notice(number, day, subject, body='', domain='notify.ivi.ru'):
    return dict(id=str(number), date='2026-'+day, sender='billing@'+domain,
                subject=subject, text=body, is_read=True)


def analyze(*rows, sparse=False):
    base=engine.report([] if sparse else rows, today='2026-12-14')
    return billing.enhance(base,rows)


class PlanChanges(unittest.TestCase):
    def test_explicit_update_not_billed(self):
        row=notice(1,'12-03','Подписка Иви успешно продлена',
            'Подписка продлена на 1 месяц. Следующее продление: 2 января 2027. Стоимость: 440 руб. Получить чек')
        for sparse in (True,False):
            report=analyze(row,sparse=sparse)
            p,=report['subscriptions']
            self.assertEqual((p['next_date'],p['next_estimated'],p['cycle']),('2027-01-02',False,'month'))
            self.assertFalse(report['operations'])
            self.assertEqual(p['amount'],44000)

    def test_one_confirmed_term_but_no_unlimited_projection(self):
        for day,body,due,cycle in [
                ('11-30','на месяц','2026-12-30','month'),
                ('08-31','на полгода','2027-02-28','halfyear'),
                ('08-31','на 6 месяцев','2027-02-28','halfyear'),
                ('08-31','for 6 months','2027-02-28','halfyear'),
                ('11-06','на месяц','','month'),
                ('12-05','на месяц без автопродления','','month')]:
            with self.subTest(day=day,body=body):
                auto='' if 'без авто' in body else ' Автопродление включено.'
                row=notice(1,day,'Подписка Иви продлена',body+'. Оплачено 460 рублей.'+auto)
                p,=analyze(row)['subscriptions']
                self.assertEqual((p['next_date'],p['cycle'],p['next_estimated']),(due,cycle,bool(due)))
        stop=notice(2,'12-11','Подписка Иви отменена')
        self.assertFalse(any(p['next_date'] for p in analyze(row,stop)['subscriptions']))

    def test_new_term_beats_old_charge_frequency(self):
        for sparse in (True,False):
            rows=[notice(month,f'{month}-03','Подписка Иви продлена','Оплачено 460 рублей.') for month in (10,11,12)]
            for conditions in ('на месяц без автопродления',
                               'на месяц. Автопродление не включено. Как отменить продление?'):
                new=dict(rows[-1],text=conditions+' Оплачено 460 рублей.')
                p,=analyze(*rows[:-1],new,sparse=sparse)['subscriptions']
                self.assertFalse(p['next_date'])
            new=dict(rows[-1],text='на полгода. Автопродление включено. Оплачено 460 рублей.')
            p,=analyze(*rows[:-1],new,sparse=sparse)['subscriptions']
            self.assertEqual((p['cycle'],p['next_date'],p['next_estimated']),('halfyear','2027-06-03',True))
            for condition in ('Если включить автопродление, подписка продлится автоматически.',
                              'Как отменить продление?', 'Автопродление не включено.'):
                p,=analyze(dict(new,text='на месяц. '+condition+' Оплачено 460 рублей.'),sparse=sparse)['subscriptions']
                self.assertFalse(p['next_date'])

    def test_access_and_advance_notice(self):
        a=notice(1,'03-16','Абонемент успешно продлён','Доступ до 16.09.2026.', 'erarta.com')
        b=notice(2,'09-02','Автоматическое продление абонемента',
            'Автопродление на 6 месяцев. Стоимость 2710 руб. Дата списания: 16.09.2026.', 'erarta.com')
        c=notice(3,'09-16','Абонемент успешно продлён','Доступ до 16.03.2027.', 'erarta.com')
        for sparse in (True,False):
            report=analyze(a,b,c,sparse=sparse)
            p,=report['subscriptions']
            self.assertEqual((p['cycle'],p['access_until'],p['next_date'],p['next_estimated']),
                             ('halfyear','2027-03-16','2027-03-16',True))
            self.assertEqual(p['confirmations'],['2026-03-16','2026-09-16'])
            self.assertIsNone(p['amount'])
            self.assertEqual(p['renewal_amount'],271000)
            self.assertFalse(report['operations'])
        for signals in ((a,c),(c,),(a,dict(b,text=b['text'].replace('16.09','15.09')),c)):
            p,=analyze(*signals)['subscriptions']
            self.assertEqual(p['access_until'],'2027-03-16')
            self.assertFalse(p['history_only'] or p['next_date'])
        self.assertFalse(any(p['next_date'] for p in analyze(a,b)['subscriptions']))
        blocked=dict(c,text=c['text']+' Без автопродления.')
        self.assertFalse(any(p['next_date'] for p in analyze(a,b,blocked)['subscriptions']))

    def test_change_of_tier_without_price(self):
        row=notice(1,'12-02','Your plan has changed',
            'Your plan was switched from ChatGPT Plus to ChatGPT Pro. '
            'Auto-renewal is enabled.','test.openai.com')
        self.assertEqual(mailbox.category(row),'subs')
        self.assertEqual(mailbox.shortlist([row],1),[row])
        initial=notice(2,'11-01','Your new plan',
            "You have subscribed to ChatGPT Plus. Auto-renewal is on.",'openai.com')
        result=analyze(initial,row)
        plus,pro=result['subscriptions']
        self.assertTrue(plus['history_only'])
        self.assertEqual((pro['title'],pro['next_date'],pro['status'],pro['amount']),('ChatGPT Pro','','possible',None))
        self.assertFalse(pro['history_only'] or pro['renewals'] or result['operations'])
        self.assertEqual(pro['activations'][0]['date'],row['date'])
        for bad in [dict(row,sender='billing@notopenai.com'),dict(row,text='If '+row['text']),
                    dict(row,text='Upgrade to ChatGPT Pro now. Your subscription will renew automatically.'),
                    dict(row,text='Your subscription has been upgraded to ChatGPT Pro. API credits.'),
                    dict(row,text='Upgrade to ChatGPT Pro. Free trial. Only $12 per month.')]:
            self.assertFalse(any(p['title']=='ChatGPT Pro' and p.get('activations') for p in analyze(bad)['subscriptions']))
        stop=notice(3,'12-07','ChatGPT Pro subscription cancelled',domain='openai.com')
        pro,=analyze(row,stop)['subscriptions']
        self.assertEqual(pro['status'],'cancelled')

    def test_number_in_plan_name_is_not_a_charge(self):
        change=notice(1,'12-02','Your new plan',
            'Your subscription has been upgraded to ChatGPT Pro 75. '
            'Auto-renewal is enabled. View your invoice.','openai.com')
        receipt=notice(2,'12-03','Your receipt from OpenAI',
            'ChatGPT Pro 75. Amount paid €42.50','stripe.com')
        for sparse in (False,True):
            before=analyze(change,sparse=sparse)
            plan,=before['subscriptions']
            self.assertEqual((plan['title'],plan['amount'],plan['currency']),('ChatGPT Pro',None,''))
            self.assertFalse(before['operations'] or plan['renewals'] or plan.get('renewal_amount'))
            after=analyze(receipt,change,sparse=sparse)
            plan,=after['subscriptions']
            paid,=after['operations']
            self.assertEqual((plan['title'],plan['amount'],plan['currency']),('ChatGPT Pro',4250,'EUR'))
            self.assertEqual((paid['date'],paid['amount'],paid['currency']),('2026-12-03',4250,'EUR'))
            self.assertEqual(len(plan['renewals']),1)

    def test_rebranding_needs_agreement_between_notice_and_payments(self):
        def receipt(n,day,tier,cost=87):
            return notice(n,day,'Anthropic payment receipt',
                f'{tier} Qty 1. Amount paid €{cost}.00','mail.anthropic.com')
        old=receipt(1,'10-11','Claude Max 5x')
        rename=notice(2,'10-21','Your Max 5x plan is now called Ultra','Price remains the same.','plans.anthropic.com')
        nov=receipt(3,'11-11','Claude Ultra')
        dec=receipt(4,'12-11','Claude Ultra')
        self.assertEqual(mailbox.category(rename),'subs')
        for sparse in (False,True):
            report=analyze(old,dec,rename,nov,sparse=sparse)
            p,=report['subscriptions']
            self.assertEqual((p['title'],p['plan_name']),('Claude Ultra','Раньше Claude Max 5x'))
            self.assertEqual((p['next_date'],p['next_estimated']),('2027-01-11',True))
            self.assertEqual(len(p['renewals']),3)
            self.assertIn(p['rename_source'],standalone.snapshot(report)['subscriptions'][0]['sources'])
            self.assertEqual([o['category'] for o in report['operations']],['Подписки']*3)
        p,=analyze(old,rename,nov,dict(dec,text=dec['text']+' No auto-renewal.'))['subscriptions']
        self.assertFalse(p['next_date'])
        for rows in [(old,nov,dec),(old,rename,receipt(3,'11-11','Claude Ultra',70)),
                     (old,dict(rename,subject='If '+rename['subject']),nov),
                     (old,rename,dec),(old,dict(rename,sender='billing@notanthropic.com'),nov)]:
            self.assertEqual(len(analyze(*rows)['subscriptions']),2)
