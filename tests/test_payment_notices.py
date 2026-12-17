"""Оплата и фискальный чек в вымышленных уведомлениях разных отправителей."""
import unittest
from itertools import permutations

from mail_lens import engine, insights
from mail_lens.finance.extract import extract
from mail_lens.intake import normalize
if __package__:
    from .test_notice_coverage import scan
else:
    from test_notice_coverage import scan


def notice(host, subject, body, number=1, day=2):
    return dict(id=str(84210+number), sender='synthetic-post@'+host, subject=subject, text=body,
                date=f'2026-04-{day:02d}', is_read=True)


def payments(*rows):
    report=engine.report(list(rows), today='2026-05-01')
    return insights.decorate(report,list(rows))['operations']


class PaymentNotices(unittest.TestCase):
    def test_receipt_without_order_requires_a_check_against_the_shop(self):
        order=notice('vkusvill.ru','Заказ №323307 оплачен','Итого 1000 ₽.')
        receipt=notice('taxcom.ru','Кассовый чек','Продавец: ВкусВилл\nИтого 1000 ₽.',2)
        document=dict(receipt,text=receipt['text']+'\nФН: 334517\nФД: 4401')
        for check in (receipt,document):
            for rows in permutations((order,check)):
                ops=payments(*rows)
                self.assertCountEqual([o['status'] for o in ops],['confirmed','review'])
                self.assertTrue(all(len(o['sources'])==1 for o in ops))
            initial=engine.report([check],today='2026-05-01')
            amended=insights.decorate(initial,[order,check])['operations']
            self.assertCountEqual([o['status'] for o in amended],['confirmed','review'])
        other=dict(document,id='88433',text=document['text'].replace('4401','4402'))
        second=dict(order,id='88434',subject='Заказ №323308 оплачен')
        for extra in (other,second):
            self.assertCountEqual([o['status'] for o in payments(order,document,extra)],
                                  ['confirmed','confirmed','review'])
        refund=notice('vkusvill.ru','Чек возврата по заказу №323307','Вернули 200 ₽.',3,3)
        initial=engine.report([order,refund],today='2026-05-01')
        amended=insights.decorate(initial,[order,refund,document,other])['operations']
        returned,=[o for o in amended if o['amount']<0]
        self.assertFalse(returned['refund_of'])
        for different in (dict(document,text=document['text']+'\nЗаказ №323308'),
                          dict(document,text=document['text'].replace('ВкусВилл','Лента')),
                          dict(document,date='2026-04-03')):
            self.assertEqual([o['status'] for o in payments(order,different)],['confirmed']*2)

    def test_refund_reference_distinguishes_copies_and_partial_refunds(self):
        order=notice('vkusvill.ru','Заказ №323307 оплачен','Итого 1000 ₽.')
        refund=notice('vkusvill.ru','Возврат по заказу №323307 выполнен','Вернули 200 ₽.',2,3)
        first=dict(refund,text=refund['text']+' Номер возврата: 55127')
        copy=dict(refund,id='88123',date='2026-04-04',text=refund['text']+' ID возврата: 55127')
        other=dict(refund,id='88124',text=refund['text']+' Возврат №55128')
        ops=payments(order,first,copy,other)
        self.assertCountEqual([(o['amount'],len(o['sources'])) for o in ops],
                              [(100000,1),(-20000,2),(-20000,1)])
        self.assertTrue(all(o['status']=='confirmed' for o in ops))
        repeated=dict(refund,id='88125',date='2026-04-05')
        ops=payments(order,refund,repeated)
        self.assertCountEqual([(o['status'],o['amount']) for o in ops],
                              [('confirmed',100000),('confirmed',-20000),('review',-20000)])
        independent=dict(repeated,text='Вернули 200 ₽. Вторая часть заказа.')
        self.assertEqual(sum(o['amount'] for o in payments(order,refund,independent)
                             if o['status']=='confirmed'),60000)

    def test_market_group_confirmation_cannot_double_individual_payments(self):
        market='market.yandex.ru'
        first=(market,'Заказ №833550 оплачен','Итого 1100 ₽.')
        second=(market,'Заказ №833660 оплачен','Итого 2100 ₽.')
        for head,body in [('Заказы №833550 и №833660 оплачены','Итого 3200 ₽.'),
                          ('Оплата прошла','Заказ №833550. Заказ №833660. Итого 3200 ₽.')]:
            group=(market,head,body)
            for rows in [(first,second,group),(group,first,second)]:
                report=scan(*rows)
                self.assertEqual(sorted(o['amount'] for o in report['operations']),[110000,210000])
                self.assertEqual([len(o['sources']) for o in report['shopRecords']],[2,2])
            op,=scan(group)['operations']
            self.assertEqual((op['amount'],op['status']),(320000,'confirmed'))
            partial=scan(first,group)['operations']
            self.assertEqual({o['amount']:o['status'] for o in partial},{110000:'confirmed',320000:'review'})
            differing=scan(first,second,(market,head,body.replace('3200','3300')))['operations']
            self.assertEqual({o['amount']:o['status'] for o in differing},
                             {110000:'confirmed',210000:'confirmed',330000:'review'})
            separate=scan(group,(market,'Заказ №833770 оплачен','Итого 3200 ₽.'))['operations']
            self.assertEqual([(o['amount'],o['status']) for o in separate],[(320000,'confirmed')]*2)

    def test_gateway_copy_without_seller_cannot_merge_different_stores(self):
        for reference in ('Номер заказа 662890','Чек № 662890'):
            for names in permutations(['','SELA','ZARINA']):
                rows=[('pay.yandex.ru','Платёж прошёл',('Продавец: '+name+'\n' if name else '')+
                       reference+'. Оплата прошла. Итого 770 ₽.') for name in names]
                ops=scan(*rows)['operations']
                self.assertEqual(sorted((o['status'],len(o['sources'])) for o in ops),
                                 [('confirmed',1),('confirmed',2)],names)
                self.assertCountEqual([o['title'] for o in ops],['SELA','ZARINA'],names)

    def test_bill_then_receipt_has_one_payment_on_the_payment_date(self):
        bill=notice('invoicebox.ru','Счёт на оплату заказа №523801','Сумма платежа 763 ₽. Оплатите заказ.')
        paid=notice('invoicebox.ru','Квитанция об оплате','Номер заказа 523801. Сумма платежа 763 ₽. Оплата прошла.',2,4)
        self.assertFalse(any(o['status']=='confirmed' for o in payments(bill)))
        for rows in [(bill,paid),(paid,bill)]:
            op,=payments(*rows)
            self.assertEqual((op['amount'],op['date'],op['status']),(76300,paid['date'],'confirmed'))
            self.assertEqual(len(op['sources']),2)
        other=notice('invoicebox.ru','Счёт на оплату заказа №523802','Сумма платежа 763 ₽.')
        self.assertFalse(any(o['status']=='confirmed' for o in payments(other)))
        self.assertTrue(all(len(o['sources'])==1 for o in payments(other,paid)))

    def test_payment_before_an_advertising_footer(self):
        head='Оплата заказа'
        body='Заказ №338501 оплачен. Итого 1840 ₽.'
        footer=' Получите скидку на следующий заказ. Оплатите заказ №660051. Итого 950 ₽.'
        op,=payments(notice('pay.yandex.ru',head,body+footer))
        self.assertEqual((op['amount'],op['status']),(184000,'confirmed'))
        for text in [body.replace('оплачен','не оплачен')+footer,
                     'Реклама. '+body, 'Платёж не прошёл. '+body, 'Сумма платежа 1840 ₽.']:
            with self.subTest(text=text):
                self.assertFalse(any(o['status']=='confirmed' for o in payments(notice('pay.yandex.ru',head,text))))

    def test_delivery_amount_is_not_a_payment_receipt(self):
        for host in ('cdek.ru','cdek.com','boxberry.ru','pochta.ru','delivery.yandex.ru'):
            for body in ('Наложенный платёж. Сумма платежа 339 ₽.','Итого к оплате при получении 339 ₽.',
                         'Заказ оплачен магазином. Итого 339 ₽. Скачать чек.',
                         'Сумма платежа 339 ₽. Электронный чек придёт отдельно.'):
                self.assertFalse(payments(notice(host,'Заказ № 454501 доставлен',body)))
            purchase=('sela.ru','Заказ №332144 оплачен','Итого 480 ₽.')
            delivered=(host,'Заказ №332144 доставлен','Заказ оплачен магазином. Итого 480 ₽.')
            report=scan(purchase,delivered)
            op,=report['operations']
            self.assertEqual((op['title'],op['amount']),('SELA',48000))
            self.assertCountEqual([item['kind'] for item in report['shopRecords']],['order','shipment'])
        op,=payments(notice('cdek.ru','Кассовый чек','Доставка оплачена. Итого 339 ₽.'))
        self.assertEqual((op['amount'],op['status']),(33900,'confirmed'))

    def test_payment_gateway_needs_a_common_seller_and_key(self):
        store=notice('vkusvill.ru','Заказ №323307 оплачен','Итого 1390 ₽.',day=4)
        check=notice('pay.yandex.ru','Платёж прошёл','Продавец: ВкусВилл\nЗаказ №323307 оплачен. Итого 1390 ₽.',2,2)
        for rows in [(store,check),(check,store)]:
            op,=payments(*rows)
            self.assertEqual((op['amount'],op['status'],len(op['sources'])),(139000,'confirmed',2))
        for alternate in [check['text'].replace('ВкусВилл','Лента'),check['text'].replace('₽','€')]:
            self.assertEqual(len(payments(store,dict(check,text=alternate))),2)
        other=dict(check,text=check['text'].replace('323307','323309'))
        ops=payments(store,other)
        self.assertEqual(sorted(o['status'] for o in ops),['confirmed','review'])
        self.assertTrue(all(len(o['sources'])==1 for o in ops))
        self.assertEqual([o['status'] for o in payments(store,dict(other,date='2026-04-15'))],['confirmed']*2)

    def test_fiscal_document_wins_over_the_gateway_number(self):
        fields='\nФН: 334517\nФД: 4401'
        merchant=notice('taxcom.ru','Кассовый чек','Продавец: ВкусВилл\nЗаказ №227791. Итого 240 ₽'+fields)
        gateway=notice('pay.yandex.ru','Оплата прошла','Продавец: ВкусВилл\nНомер заказа 130889. Итого 240 ₽'+fields,2)
        op,=payments(merchant,gateway)
        self.assertEqual((op['amount'],op['status'],len(op['sources'])),(24000,'confirmed',2))
        refund=notice('pay.yandex.ru','Возврат выполнен','Продавец: ВкусВилл\nЗаказ №130889. Сумма возврата 240 ₽',3,5)
        returned,paid=payments(merchant,gateway,refund)
        self.assertEqual(returned['refund_of'],paid['id'])
        wrong=dict(refund,text=refund['text'].replace('130889','227791'))
        self.assertFalse(payments(merchant,gateway,wrong)[0]['refund_of'])
        other=dict(gateway,text=gateway['text'].replace('4401','4402').replace('130889','227791'))
        self.assertEqual(len(payments(merchant,other)),2)

    def test_paid_amount_wins_over_the_list_price(self):
        for host,name in [('suno.com','Suno'),('lovable.dev','Lovable')]:
            for label in ('Amount paid | USD 11.00','Amount paid\n$11.00','Amount paid $11.00. Total $11.00'):
                op,=payments(notice(host,'Your receipt from '+name,'Subscription. Total $33.00. '+label))
                self.assertEqual((op['status'],op['amount'],op['currency']),('confirmed',1100,'USD'))

    def test_confirmed_purchase_requires_number_total_and_no_cancellation(self):
        body='Order number 503180. Total USD 12.00.'
        row=notice('airalo.com','Thank you for your purchase',body)
        op,=payments(row)
        self.assertEqual((op['status'],op['amount'],op['currency']),('confirmed',1200,'USD'))
        for change in (dict(subject='Order details'),dict(text='Total USD 12.00.'),
                       dict(text=body+' Order cancelled.'),dict(text=body+' Payment failed.')):
            self.assertFalse(any(o['status']=='confirmed' for o in payments(dict(row,**change))))
        another=dict(row,sender='noreply@new-shop.example')
        op,=payments(another)
        self.assertEqual((op['status'],op['amount']),('confirmed',1200))
        for change in (dict(sender='person@personal.example'),dict(text=body+' Cash on delivery.'),
                       dict(text=body+' Order number 503181.')):
            self.assertFalse(payments(dict(another,**change)))

    def test_fiscal_fields_can_be_in_separate_cells(self):
        fields='\nФН | 334517\nФД | 4401'
        for table in ('Итого | 813,75 | ₽', 'ИТОГ (руб.)\n813,75', 'Итого\n813.75\nруб.','ИТОГ | ₽ | 813.75',
                      '<table><tr><th>Итого, руб.</th><td>813,75</td></tr></table>'):
            with self.subTest(table=table):
                row=notice('ofd.yandex.ru','Кассовый чек',table+fields)
                op,=payments(row)
                self.assertEqual((op['status'],op['amount'],op['currency']),('confirmed',81375,'RUB'))
                self.assertTrue(extract(normalize(row)).fiscal)

    def test_incomplete_documents_have_no_guessed_amount(self):
        from mail_lens.finance.extract import unpriced_document
        fields='\nФН: 334517\nФД: 4401'
        for host in ('taxcom.ru','ibox.ru','leonardo.ru','ofd.yandex.ru'):
            row=notice(host,'Кассовый чек','Доставка 81 ₽\nИтого\n814'+fields)
            self.assertFalse(payments(row))
            self.assertEqual(unpriced_document(normalize(row)),'receipt')
        self.assertEqual(unpriced_document(normalize(notice('ibox.ru','Фискальный документ',fields))),'receipt')
        self.assertFalse(unpriced_document(normalize(notice('ibox.ru','Кассовый чек','Расход'+fields))))
        row=notice('airalo.com','Your refund has been processed','See your account.')
        self.assertEqual(unpriced_document(normalize(row)),'refund')
        original=dict(row,text='Order number 503180. You paid USD 12.00.')
        self.assertFalse(payments(original))
        self.assertEqual(unpriced_document(normalize(original)),'refund')
        op,=payments(dict(row,text=original['text']+' Amount refunded USD 2.00.'))
        self.assertEqual((op['status'],op['amount']),('confirmed',-200))
        for subject in ('Refund requested','Payment failed','Refund cancelled','Your refund failed','Refund policy'):
            self.assertFalse(unpriced_document(normalize(dict(row,subject=subject))))
        self.assertFalse(unpriced_document(normalize(notice('ofd.ru','Пример чека',fields))))
        self.assertFalse(unpriced_document(normalize(notice('shop.example','Вернули документы','Копии готовы'))))
