"""Независимые синтетические сценарии подтверждений подписок и строк чека."""
import unittest
from mail_lens.finance.renewals import history, plan, receipt_description, receipt_total
from mail_lens.finance.extract import extract


def letter(src,day,amount=60000,**kw):
    return dict(source=src,date=day,confirmed=True,amount=amount,currency='RUB' if amount else '',**kw)


class RenewalHistoryTests(unittest.TestCase):
    def test_receipt_and_notification_belong_to_one_payment(self):
        rows=[letter('message','2024-06-02'),letter('receipt','2024-06-02',fiscal=True),
              letter('offer','2024-09-10',offer=True),letter('notice','2025-05-22',reminder=True),
              letter('failure','2025-06-02',failed=True),letter('cancel','2025-06-03',cancelled=True)]
        strongest,=history(rows)
        self.assertEqual(strongest['source'],'receipt')
        self.assertEqual(strongest['amount'],60000)
        self.assertEqual(history(rows),history(rows[::-1]))

    def test_annual_access_not_converted_to_automatic_charge(self):
        rows=[letter('a','2022-10-12'),letter('b','2023-10-12'),letter('c','2024-10-12',70000)]
        item=plan('Издание',rows,'2026-10-13')
        self.assertEqual(item['cycle'],'year')
        self.assertEqual(item['next_date'],'')
        self.assertTrue(item['history_only'])
        self.assertEqual([x['amount'] for x in item['renewals']],[60000,60000,70000])
        current=plan('Музей',[letter('x','2026-07-14',None,access_until='2027-07-13')],'2026-12-01',cycle='year')
        self.assertFalse(current['history_only'])
        self.assertIsNone(current['amount'])
        self.assertFalse(current['next_date'])
        self.assertEqual(current['access_until'],'2027-07-13')

    def test_conflict_requires_verification(self):
        rows=[letter('a','2025-01-21'),letter('b','2025-01-21',60100)]
        self.assertIsNone(history(rows)[0]['amount'])
        rows.append(letter('correction','2025-01-21',64000,manual=True,review=True))
        item,=history(rows)
        self.assertTrue(item['manual'] and item['review'])
        self.assertEqual(item['amount'],64000)

    def test_confirmation_does_not_assign_a_price_to_other_dates(self):
        rows=[letter('a','2025-05-02',None),letter('b','2025-06-02',80000,manual=True),
              letter('future','2027-01-12')]
        item=plan('Клуб',rows,'2025-06-02')
        self.assertEqual(item['sources'],['b','a'])
        self.assertEqual([x['amount'] for x in item['renewals']],[None,80000])

    def test_explicit_total_is_stronger_than_a_price_in_a_column_heading(self):
        body='Наименование  Цена за ед., ₽  Кол.  Сумма, ₽\n1. Продление подписки\nИТОГО\n1 520.40\nИтого без НДС 1520.40'
        self.assertEqual(receipt_total(body),152040)
        item=extract(dict(id='row',date='2026-01-22',subject='Кассовый чек',text=body,sender='receipt@example.org'))
        self.assertEqual((item.status,item.amount,item.currency),('confirmed',152040,'RUB'))
        self.assertIsNone(receipt_total(body+'\nИтого\n1900.00'))
        self.assertIsNone(receipt_total('Итого\n810.40'))

    def test_product_name_is_controlled(self):
        self.assertEqual(receipt_description('Оптимальная подписка на кофе. Получатель Тест Пример'),
                         'Оптимальная подписка на кофе')
        self.assertEqual(receipt_description('Подписка на кофе. Адрес test@example.org'),'Подписка на кофе')
        self.assertEqual(receipt_description('Кассовый чек от ИП. Секретная строка'),'')
