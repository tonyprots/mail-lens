"""Проверка покупок на синтетических письмах магазинов и касс."""
import json
import unittest

from mail_lens import engine, insights, mailbox, orders, retail, standalone
from mail_lens.finance.extract import extract
from mail_lens.finance.receipts import settled_by_advance
from mail_lens.intake import key, normalize


def msg(domain, subject, text='', mid=1, **fields):
    return dict(id=str(90000+mid), subject=subject, text=text,
                sender='billing@'+domain, date=f'2026-03-{mid:02}', **fields)


def analyze(*rows):
    return insights.decorate(engine.report(rows,today='2026-04-04'),rows,link=True)


class Shops(unittest.TestCase):
    def test_receipt_is_not_an_order(self):
        for domain, seller, title in (
                ('chek.pofd.ru','ООО «Умный Ритейл»','Самокат'),
                ('beeline.ru','АО ТД Перекресток','Перекрёсток'),
                ('ofd.ru','ООО «РВБ»','Wildberries'),
                ('cp.ru','ВкусВилл','ВкусВилл'),
                ('ofd.taxcom.ru','Яндекс Лавка','Яндекс Лавка'),
                ('1-ofd.ru','Красное & Белое','Красное&Белое'),
                ('ofd.ru','ООО «Симпл»','SimpleWine')):
            with self.subTest(seller=seller):
                row=msg(domain,'Чек на 890 ₽ от '+seller)
                self.assertEqual(mailbox.category(row),'money')
                r=analyze(row)
                self.assertEqual(r['order_count'],0)
                x,=r['shopRecords']
                self.assertEqual((x['title'],x['kind'],x['amount']),(title,'receipt',89000))
                self.assertEqual(r['operations'][0]['title'],title)
                self.assertEqual(r['mailLinks'][x['sources'][0]],row['id'])

    def test_receipt_with_bonus_before_seller(self):
        row=msg('chek.pofd.ru','Ваш чек + подарок • ООО «Умный ритейл»',
                'Кассовый чек. 1. Томаты 1 шт. 2. Хлеб 1 шт. Итого 390 ₽. Рекомендуем вино')
        x,=analyze(row)['shopRecords']
        self.assertEqual(x['summary'],'Овощи и фрукты, Выпечка')
        self.assertEqual(x['amount'],39000)

    def test_no_tentative_sellers(self):
        for row in [
            msg('ofd.ru.example','Чек от ООО РВБ на 120 ₽'),
            msg('ofd.ru','Чек от ООО «Другое»','Состав заказа. Самокат 1 шт. Итого 120 ₽'),
            msg('ofd.ru','Чек Перекрёсток и ВкусВилл на 120 ₽'),
            msg('samokat.ru','Скидка за каждый чек. Кассовый чек на 121 ₽'),
            msg('wb.ru','Чек за WB Клуб, продление подписки на 121 ₽'),
            msg('ozon.ru','Чек за подписку Ozon Premium. Итого 121 ₽'),
            msg('bank.wb.ru','Заказ № 123456 выдан'),
            msg('ofd.ru','Кассовый чек от АО ТД Перекрёсток',medical=True),
            msg('ofd.ru','Кассовый чек от АО ТД Перекрёсток',sent=True),
        ]:
            with self.subTest(sender=row['sender']):
                result={'asof':'2026-04-04'}
                orders.attach(result,[row])
                self.assertFalse(result['shopRecords'] or result['marketOrders'])
        self.assertEqual(retail.receipt_shop('ofd.ru','Кассовый чек','Продавец: ООО «Тандер»'),'Магнит')

    def test_avito(self):
        subjects=['У вас новый заказ № 123456', 'Оформлен новый заказ № 123456',
                  'Заказ № 234567 принят. Отправьте товар', 'Заказ доставили',
                  'Покупатель забрал заказ № 234567', 'Ваш заказ № 879645 готов к выдаче']
        r=analyze(*(msg('avito.ru',s,mid=i+1) for i,s in enumerate(subjects)))
        self.assertEqual(r['order_count'],1)
        self.assertEqual([x['status'] for x in r['shopRecords']],['ready','sale','dispatch','seller_new'])
        self.assertEqual(len(r['shopRecords'][-1]['sources']),2)
        self.assertTrue(all(x['amount'] is None for x in r['shopRecords']))

    def test_seller_receives_money(self):
        text='Покупатель забрал заказ № 112233. Оплачено 500 ₽'
        r=analyze(msg('avito.ru',text),msg('avito.ru',text,mid=2),
                  msg('avito.ru','У вас новый заказ № 564789. Оплачено 550 ₽',mid=3),
                  msg('avito.ru','Оплачено размещение объявления 340 ₽',mid=4))
        self.assertEqual([x['status'] for x in r['shopRecords']],['seller_new','sale'])
        self.assertTrue(all(x['amount'] is None for x in r['shopRecords']))
        self.assertEqual([o['amount'] for o in r['operations']],[34000])
        self.assertFalse(r['order_count'])

    def test_order_paid_and_closed_by_advance(self):
        a='Кассовый чек по заказу № 575789. Итого 590 ₽. ФН 23456 ФД 773'
        b='Кассовый чек по заказу № 575789. Итого 590 ₽. ФН 23456 ФД 774'
        r=analyze(msg('samokat.ru',a,'Предоплата. Безналичными 590.00'),
                  msg('samokat.ru',b,'Полный расчёт. Наличными 0.00 Безналичными 0.00 Зачёт предоплаты 590.00',mid=2))
        self.assertEqual(r['order_count'],1)
        self.assertEqual(r['shopRecords'][0]['amount'],59000)
        self.assertEqual(len(r['shopRecords'][0]['sources']),2)

    def test_reservation_and_cancel(self):
        row=msg('e.simplewine.ru','Ваш заказ ждёт в магазине','Заказ № 550612, Итого 1 800')
        record,=analyze(row)['shopRecords']
        self.assertEqual(record['status'],'ready')
        self.assertIsNone(record['amount'])
        r=analyze(row,msg('simplewine.ru','Заказ № 550612 отменён',mid=3))
        self.assertFalse(r['shopRecords'] or r['marketOrders'])

    def test_updates_have_one_number_and_no_personal_content(self):
        rows=[msg('wb.ru','Заказ № WB-347552 принят','Состав заказа. 1. testitem 2 шт. Итого 1800',mid=2),
              msg('wildberries.ru','Заказ № WB-347552 выдан',mid=4)]
        r=standalone.snapshot(analyze(rows[1],rows[0],rows[1]))
        entry,=r['shopRecords']
        self.assertEqual((entry['status'],entry['date']),('delivered',rows[0]['date']))
        self.assertEqual(entry['sources'],[key('mail',v['id']) for v in rows])
        self.assertEqual(r['order_count'],1)
        self.assertNotRegex(json.dumps(r),'347552|testitem')

    def test_fiscal_duplicates_and_return(self):
        first='Чек от ООО «Умный Ритейл»'
        body='Кассовый чек. Итого 350 ₽. ФН 78901 ФД 12345'
        r=analyze(msg('ofd.ru',first,body),msg('ofd.ru',first,body,mid=2),
                  msg('ofd.ru',first,'Возврат прихода. Итого 350 ₽. ФН 78901 ФД 12346',mid=3))
        refund,receipt=r['shopRecords']
        self.assertEqual(refund['status'],'refund')
        self.assertEqual(len(receipt['sources']),2)
        self.assertEqual(receipt['amount'],35000)
        self.assertFalse(r['marketOrders'])

    def test_advance_total_in_table(self):
        table='Наименование товара Сумма, ₽\n1. Услуги связи\nИтого\n820.00\nАванс 820.00 НДС 20%'
        receipt='Кассовый чек от ООО «Рег.ру Домены Хостинг»'
        self.assertTrue(settled_by_advance(table))
        self.assertFalse(settled_by_advance(table.replace('Аванс 820','Аванс 700')))
        self.assertFalse(settled_by_advance(table.replace('Аванс','Безналичными')))
        self.assertFalse(settled_by_advance(table+' Наличными 12.00'))
        x=extract(normalize(msg('checkkontur.ru',receipt,table)))
        self.assertEqual((x.status,x.amount),('review',82000))
        self.assertEqual([p.amount for p in x.prices],[82000])
        y=extract(normalize(msg('checkkontur.ru',receipt,table.replace('Аванс','Безналичными'))))
        self.assertEqual((y.status,y.amount),('confirmed',82000))
        closed,=analyze(msg('ofd.ru','Кассовый чек от ООО «Умный ритейл»',table))['shopRecords']
        self.assertEqual((closed['status'],closed['amount']),('settled',None))
