"""Старые чеки без знака валюты. Все примеры составлены для тестов."""
import unittest
from mail_lens import engine, insights
from mail_lens.finance.renewals import receipt_total


def review(body,host):
    row=dict(id='50021',sender='receipt@'+host,subject='Кассовый чек',date='2024-01-21',text=body)
    return insights.decorate(engine.report([row]),[row])


class LegacyFiscal(unittest.TestCase):
    def test_attachment_notice_is_not_an_order_or_charge(self):
        row=dict(id='50001',sender='notice@crpo.su',date='2026-03-04',subject='Documents for order #456789',attachment=True)
        for r,expected in [(row,1),(dict(row,sender='notice@crpo.su.example'),0),(dict(row,attachment=False),0),
                           (dict(row,subject='Order cancelled'),0),(dict(row,subject='Order now!'),0)]:
            data=insights.decorate(engine.report([r]),[r,r],link=True)
            self.assertEqual(len(data['shopRecords']),expected)
            self.assertFalse(data['operations'])
            self.assertFalse(data['order_count'])
            if expected:
                entry,=data['shopRecords']
                self.assertIsNone(entry['amount'])
                self.assertIn(entry['sources'][0],data['mailLinks'])

    def test_equal_amounts_keep_distinct_fiscal_documents(self):
        body='Кассовый чек. Приход\nПоказ контента\nИтого 40\nБезналичными 40\nФН: 222000333\nФД: '
        rows=[dict(id=str(n),sender='receipt@kinopoisk.ru',subject='Чек',date='2024-01-21',
                   text=body+fd) for n,fd in enumerate(('441','442','441'),1)]
        result=insights.decorate(engine.report(rows),rows)
        self.assertEqual(len(result['operations']),2)
        self.assertEqual(sum(op['amount'] for op in result['operations'] if op['status']=='confirmed'),8000)
        self.assertEqual(sorted(len(op['sources']) for op in result['operations']),[1,2])

    def test_content_is_not_a_subscription_or_admission_ticket(self):
        body='Кассовый чек. Приход\nПоказ контента\nИтого 40\nБезналичными 40\nФД: 345\nФН: 222000333\nФП: 999111'
        result=review(body,'kinopoisk.ru')
        op,=result['operations']
        self.assertEqual((op['amount'],op['status'],op['title']),(4000,'confirmed','Кинопоиск · Показ контента'))
        self.assertFalse(result['subscriptions'])
        self.assertFalse(result['events'])
        for variant in (body.replace('Безналичными 40','Безналичными 4'),body.replace('ФН:','Идентификатор:'),
                        body.replace('Итого 40','Итого 40 USD'),body+' \nЭлектронными 40'):
            self.assertIsNone(receipt_total(variant))

    def test_full_fiscal_labels_and_electronic_payment(self):
        body=('Приход\nИТОГ\n1200.50\nНаличными\n0.00\nЭлектронными\n1200.50\n'
              'Номер фискального накопителя\n100001000\nНомер фискального документа\n441\n'
              'Фискальный признак документа\n777789')
        op,=review(body,'platformaofd.ru')['operations']
        self.assertEqual((op['amount'],op['currency'],op['status']),(120050,'RUB','confirmed'))
        self.assertIsNone(receipt_total(body.replace('Наличными\n0.00','Наличными\n12.50')))
