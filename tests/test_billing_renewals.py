"""Синтетические проверки регулярных оплат и расшифровок квитанций."""
from datetime import date, timedelta
import unittest

from mail_lens import billing,engine
from mail_lens.finance.extract import extract


class RenewalsTest(unittest.TestCase):
    def test_quarter_is_not_a_month_or_a_price_increase(self):
        rows=[]
        for amount,span in ((490,30),(890,90)):
            for n in range(3):
                day=date(2026,11,27)-timedelta(days=n*span)
                rows.append(dict(id=f'{amount}-{n}',date=day.isoformat(),sender='notify@boosty.to',
                    subject=f'Подписка продлена. Списано {amount} ₽'))
        data=billing.enhance(engine.report(rows,today='2026-12-01'),rows)
        a,b=data['subscriptions']
        self.assertEqual((a['amount'],a['cycle'],a['next_date']),(49000,'month','2026-12-27'))
        self.assertEqual((b['amount'],b['cycle'],b['next_date']),(89000,'quarter','2027-02-25'))
        self.assertIn('90 дней',b['reason'])
        self.assertTrue(all(x['next_estimated'] for x in (a,b)))
        self.assertTrue(all(len(x['renewal_sources'])==3 for x in (a,b)))
        self.assertFalse(set(a['renewal_sources']) & set(b['renewal_sources']))

    def test_cancel_instructions_are_not_cancellation(self):
        rows=[dict(id='x',date='2026-11-02',sender='notify@notify.ivi.ru',
                   subject='Отмена подписки. Как управлять продлением?')]
        data=billing.enhance(engine.report(rows,today='2026-11-18'),rows)
        self.assertEqual(data['subscriptions'],[])

    def test_only_confirmed_sources_feed_history(self):
        rows=[dict(id=str(n),date=f'2026-{n:02}-24',sender='notify@boosty.to',
                   subject='Подписка продлена. Списано 220 ₽') for n in range(2,9)]
        rows.append(dict(id='future',date='2026-09-10',sender='notify@boosty.to',
                         subject='Подписка. Следующее списание 24 сентября 2026'))
        data=billing.enhance(engine.report(rows,today='2026-09-11'),rows)
        plan,=data['subscriptions']
        self.assertEqual(len(plan['renewal_sources']),7)
        self.assertEqual(len(plan['confirmations']),4)
        self.assertNotIn('2026-09-10',{data['sources'][src]['date'] for src in plan['renewal_sources']})
        self.assertFalse(plan['next_estimated'])

    def test_archive_has_all_sources_and_no_forecast(self):
        rows=[dict(id=str(n),date=(date(2019,1,1)+timedelta(days=n*30)).isoformat(),
                   sender='notify@boosty.to',subject='Подписка продлена. Списано 250 ₽') for n in range(55)]
        data=billing.enhance(engine.report(rows,today='2026-09-11'),rows)
        p,=data['subscriptions']
        self.assertTrue(p['history_only'])
        self.assertFalse(p['next_date'])
        self.assertEqual(len(p['renewals']),55)
        for renewal in p['renewals']:
            self.assertEqual(data['sources'][renewal['source']]['date'],renewal['date'])

    def test_yearly_payment_without_a_future_date(self):
        for term in ('на год','на 12 месяцев','на 365 дней'):
            rows=[dict(id='x',sender='notify@epicgrowth.io',date='2026-02-01',
                       subject='Подписка Epic Growth продлена '+term+'. Списано 7100 ₽')]
            data=billing.enhance(engine.report(rows,today='2026-12-01'),rows)
            p,=data['subscriptions']
            self.assertEqual((p['title'],p['cycle'],p['status']),('Epic Growth','year','possible'))
            self.assertFalse(p['history_only'] or p['next_date'])
            self.assertEqual(p['renewals'][0]['amount'],710000)

    def test_upcoming_renewal_is_not_payment(self):
        rows=[dict(id='x',sender='notify@erarta.com',date='2026-02-01',
                   subject='Подписка будет продлена на год через неделю. Цена 2600 ₽')]
        data=billing.enhance(engine.report(rows,today='2026-02-02'),rows)
        self.assertFalse([x for p in data['subscriptions'] for x in p['renewals']])
        self.assertFalse(data['operations'])

    def test_coffee_receipt_keeps_product_label(self):
        rows=[dict(id='x',sender='billing@ofd.ru',date='2026-04-04',subject='Кассовый чек',
                   text='Оптимальная подписка на кофе. Итого 499 ₽')]
        data=billing.enhance(engine.report(rows,today='2026-04-05'),rows)
        self.assertEqual(data['operations'][0]['title'],'Оптимальная подписка на кофе')
        self.assertEqual(data['subscriptions'][0]['title'],'Оптимальная подписка на кофе')

    def test_numbers_and_prices(self):
        for value,expected in [('Клуб2 456 ₽',45600), ('Клуб 2 456 ₽',245600), ('Итого 3 499,70 ₽',349970)]:
            e=extract(dict(id='e',date='2026-10-19',subject='Оплачено. '+value,sender='billing@example.org'))
            self.assertEqual(e.amount,expected)

    def test_specific_travel_titles_require_a_linked_event(self):
        data=dict(events=[
           dict(id='hotel',city='Тула',kind='hotel',title='Отель Сосны',status='planned'),
           dict(id='flight',origin='Омск',city='Томск',kind='flight',status='changed'),
           dict(id='old',city='Тула',kind='hotel',title='Отель Сосны',status='cancelled'),
        ],operations=[
            dict(title='example.com',category='Проживание',event='hotel'),
            dict(title='Поставщик',category='Дорога',event='flight'),
            dict(title='example.com',category='Проживание',event='old'),
            dict(title='Кассовый чек',category='Книги',event=''),
            dict(title='1-OFD',category='Кино',event=''),
        ])
        billing.describe_operations(data)
        self.assertEqual([o['title'] for o in data['operations']],
                         ['Отель Сосны · Тула','Перелёт · Омск → Томск','Бронь отеля','Покупка книг','Билет в кино'])
