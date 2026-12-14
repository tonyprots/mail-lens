"""Регрессии на синтетических подтверждениях."""
import json
import unittest
from datetime import date

from mail_lens import billing,engine


def letter(ident,day,subject,sender='billing@boosty.to',text=''):
    return dict(id=str(ident),date='2026-'+day,subject=subject,sender=sender,text=text)


def analyze(rows,day='2026-12-13'):
    result=engine.report(rows,today=day)
    return billing.enhance(result,rows)


class BillingTests(unittest.TestCase):
    def test_plans_never_become_price_change(self):
        rows=[letter(f'{m}-{v}',f'{m:02d}-{d}','Подписка продлена. Оплачено '+str(v)+' ₽')
              for v,d in [(650,26),(350,21)] for m in (8,9,10,11)]
        report=analyze(rows)
        plans=report['subscriptions']
        self.assertEqual(len(plans),2)
        self.assertEqual([(x['title'],x['amount'],x['next_date']) for x in plans],
                         [('Boosty',35000,'2026-12-21'),('Boosty',65000,'2026-12-26')])
        self.assertTrue(all(x['next_estimated'] and x['previous_amount'] is None for x in plans))
        self.assertTrue(all(o['category']=='Подписки' for o in report['operations']))
        self.assertNotIn('billing@',json.dumps(report))

    def test_month_end(self):
        self.assertEqual(billing._forecast([date.fromisoformat('2026-'+d) for d in ['01-31','02-28','03-31']]),('2026-04-30',3))

    def test_ivi_without_amount(self):
        rows=[letter(m,f'{m:02d}-14','Твоя подписка Ivi успешно продлена','notify@notify.ivi.ru') for m in (9,10,11)]
        x,=analyze(rows)['subscriptions']
        self.assertEqual((x['title'],x['next_date'],x['amount']),('Иви','2026-12-14',None))
        self.assertFalse(any(o['next_date'] for o in analyze(rows[:2])['subscriptions']))
        stop=letter('last','12-02','Подписка Иви отменена','notify@notify.ivi.ru')
        self.assertFalse(any(o['next_date'] for o in analyze(rows+[stop])['subscriptions']))

    def test_no_invented_or_stale_prediction(self):
        for days in (['08-21','09-21','11-21'],['09-21','10-22','11-26'],['08-05','09-05','10-05']):
            rows=[letter(m,d,'Подписка продлена. Оплачено 350 ₽') for m,d in enumerate(days)]
            self.assertFalse(any(o['next_date'] for o in analyze(rows)['subscriptions']))

    def test_simultaneous_unnamed_plans_without_amount(self):
        rows=[letter(f'{m}-{d}',f'{m:02d}-{d}','Подписка на материалы продлена')
              for d in (17,26) for m in (9,10,11)]
        plans=analyze(rows)['subscriptions']
        self.assertEqual([x['next_date'] for x in plans],['2026-12-17','2026-12-26'])
        self.assertTrue(all(x['next_estimated'] and x['amount'] is None for x in plans))

    def test_thirty_day_renewal(self):
        self.assertEqual(billing._forecast([date.fromisoformat('2026-'+d) for d in ['07-16','08-15','09-14','10-14']]),('2026-11-13',4))

    def test_explicit_over_prediction(self):
        rows=[letter(m,f'{m:02d}-16','Подписка Иви продлена на месяц','notify@notify.ivi.ru') for m in (9,10,11)]
        rows[-1]['text']='Следующее списание 19 декабря 2026'
        x,=analyze(rows)['subscriptions']
        self.assertEqual((x['next_date'],x['next_estimated']),('2026-12-19',False))

    def test_merchant_and_noise(self):
        rows=[letter(1,'12-01','Электронный чек на 800 ₽','receipt@ofd.ru','ВкусВилл\nИтого 800 ₽'),
              letter(2,'12-04','Вернём 500 рублей за первую покупку','news@shop.example'),
              letter(3,'12-07','Подписка на рассылку. Бесплатный период','notify@notify.ivi.ru')]
        r=analyze(rows)
        self.assertFalse(r['subscriptions'])
        self.assertFalse(any(x['status']=='pending' for x in r['operations']))
        self.assertEqual((r['operations'][0]['title'],r['operations'][0]['category']),('ВкусВилл','Продукты'))

    def test_prior_receipts_and_unrelated_mail(self):
        rows=[letter(1,'09-01','Кассовый чек на 800 ₽','receipt@ofd.ru'),
              letter(2,'11-01','Кассовый чек на 500 ₽','friend@private.example'),
              letter(3,'11-02','Кассовый чек на 500 ₽','receipt@clinic.example')]
        r=billing.enhance(engine.report([],today='2026-12-13'),rows)
        self.assertEqual(len(r['operations']),1)
        self.assertEqual(r['operations'][0]['title'],'Кассовый чек')
        self.assertEqual(r['operations'][0]['category'],'Продавец не определён')
        self.assertEqual(len(r['sources']),1)


if __name__=='__main__':unittest.main()
