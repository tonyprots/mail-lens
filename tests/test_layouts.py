"""Восстановление однострочных таблиц на вымышленных документах."""
import unittest

from mail_lens import engine, insights, layouts, orders
from mail_lens.finance.extract import extract
from mail_lens.finance.taxi import details
from mail_lens.intake import text_only


DAY='2026-03-11'


class TableFields(unittest.TestCase):
    def test_taxi_columns_do_not_depend_on_their_order_or_earlier_values(self):
        examples=[
            ('Длительность поездки | Расстояние\n23 мин | 9,5 км',23,9500),
            ('Длительность поездки | Расстояние\n17 мин | 940 м',17,940),
            ('| Пробег | Время в пути |\n| 12 км | 1 ч 15 мин |',75,12000),
            (text_only('<table><tr><th>Время в пути</th><th>Пробег</th></tr>'
                       '<tr><td>12 мин</td><td>5,2 км</td></tr></table>'),12,5200),
        ]
        for body,minutes,meters in examples:
            with self.subTest(body=body):
                result=layouts.recover('Тариф: Эконом\n'+body+'\nСпасибо!','money')
                self.assertTrue(result.startswith('Тариф: Эконом\n'))
                self.assertTrue(result.endswith('\nСпасибо!'))
                self.assertEqual(layouts.recover(result,'money'),result)
                ride=details('test',DAY,result)
                self.assertEqual((ride['minutes'],ride['meters']),(minutes,meters))

    def test_rental_table_has_one_fare_and_does_not_create_an_extra_payment(self):
        for raw in ('Rental duration | Distance | Total\n35 minutes | 1.4 km | USD 5.60',
                    'Пробег Длительность аренды Итого\n1.4 км 35 мин USD 5.60'):
            text=layouts.recover(raw,'money')
            self.assertEqual(text.count('USD 5.60'),1)
            msg=dict(id='10001',date=DAY,sender='notice@citydrive.ru',subject='Аренда завершена',text=text)
            result=insights.decorate(engine.report([msg],today=DAY),[msg])
            ride,=result['cityRides']
            self.assertEqual((ride['minutes'],ride['meters'],ride['amount'],ride['currency']),(35,1400,560,'USD'))
            self.assertEqual(result['operations'],[])

    def test_receipt_keeps_exact_total_and_order_number(self):
        for raw,currency,amount in [('Order number | Amount paid\nAB12345 | USD 120.80','USD',12080),
                                    ('Оплачено Номер заказа\n1 270,55 ₽ AB12345','RUB',127055)]:
            doc=extract(dict(id='10002',date=DAY,sender='checks@ofd.ru',subject='Кассовый чек',
                             text=layouts.recover(raw,'money')))
            self.assertEqual((doc.order,doc.status,doc.amount,doc.currency),('AB12345','confirmed',amount,currency))

    def test_order_number_disambiguates_purchases_with_same_layout(self):
        rows=[dict(id=str(n),date=DAY,sender='orders@wildberries.ru',subject='Заказ оформлен',
                   text=layouts.recover(f'Номер заказа | Статус\n{code} | Оформлен','money'))
              for n,code in enumerate(['AB12345','AB12345','AB12346'],start=1)]
        shop,=orders.orders_by_year(rows,DAY)
        self.assertEqual(shop['count'],2)

    def test_refuse_ambiguous_misordered_or_promotional_data(self):
        table='Длительность поездки | Расстояние\n23 мин | 9,5 км'
        for raw in (table+'\n37 мин | 10 км',table+'\nВремя в пути 12 минут',
                    table+'\nВозврат выполнен',table+'\nОтмена поездки',table.replace('23 мин','13:87'),
                    table.replace('23 мин','00:23')+'\n(мин:сек)',
                    'Стоимость ожидания\n'+table,'Реклама\n'+table,'Пробег 1 км\n'+table,
                    'Длительность поездки | Расстояние\n9,5 км | 23 мин',
                    'Длительность поездки | Расстояние\n| 23 мин | 9,5 км',
                    'Пробег | Пробег\n10 км | 20 км','Время в пути Расстояние\n23 м 34 м',
                    'Номер заказа | Итого\nAB23005 | 100 ₽\nИтого 110 ₽',
                    'Номер чека Итого\n123456 42','Номер заказа Итого\nAB23005 USD 10/month',
                    'Номер заказа | Статус\nAB23005 | Отменён'):
            with self.subTest(raw=raw):
                self.assertEqual(layouts.recover(raw,'money'),raw)
        self.assertEqual(layouts.recover(table,'health'),table)
