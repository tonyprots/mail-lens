"""Отбор по заголовкам и привязка писем в сохранённой сводке."""
import json
import unittest

from mail_lens import mailbox, template_checks, templates
from mail_lens.intake import key
if __package__:
    from .test_full_scan import Inbox, header
else:
    from test_full_scan import Inbox, header


def scan(*letters):
    rows=[]
    bodies={}
    for i,(domain,subject,text) in enumerate(letters):
        row=header(91000+i,day=f'2026-09-{i+1:02}',sender='post-test@'+domain,subject=subject)
        rows.append(row)
        bodies[row['id']]=text
    return Inbox(rows,bodies).scan(None)


class NoticeCoverage(unittest.TestCase):
    def test_receipt_not_restricted_to_billing_inbox(self):
        for host,brand in [('suno.com','Suno'),('lovable.dev','Lovable')]:
            with self.subTest(host=host):
                h='Your receipt from '+brand
                self.assertEqual(mailbox.category(header(1,subject=h,sender='post@test.'+host)),'money')
                r=scan((host,h,'Subscription. Subtotal $34.00. Amount paid $21.00. Total $34.00.'))
                op,=r['operations']
                plan,=r['subscriptions']
                self.assertEqual((op['title'],op['amount'],op['currency']),(brand,2100,'USD'))
                self.assertEqual((plan['title'],plan['amount'],plan['next_date']),(brand,2100,''))
                self.assertEqual(plan['sources'],op['sources'])
                single=scan((host,h,'One-time purchase of credits. Amount paid $21.00.'))
                self.assertEqual(len(single['operations']),1)
                self.assertFalse(single['subscriptions'])
                for sender in ('post@'+host+'.example','post@private.example','auth@'+host):
                    self.assertFalse(mailbox.category(header(2,subject=h,sender=sender)))

    def test_checkout_and_payment_headers_without_sender_role(self):
        for host,subject in [('invoicebox.ru','Счёт на оплату заказа №812654'),
                             ('invoicebox.com','Подтверждение платежа'),
                             ('airalo.com','Thank you for your purchase'),
                             ('pay.yandex.ru','Вы оплатили заказ №812654'),
                             ('ibox.ru','Фискальный документ'),
                             ('leonardo.ru','Ваш чек')]:
            self.assertEqual(mailbox.category(header(1,subject=subject,sender='post-test@'+host)),'money',host)
        r=Inbox([header(95761,sender='post-test@suno.com',subject='Your receipt from Suno',read=False)],{}).scan(None)
        self.assertFalse(r['operations'])

    def test_renewal_without_product_keeps_no_ad_price_or_forecast(self):
        row=('mail.yandex.ru','Подписка продлена',
             'Подписка продлена. Получите скидку на Яндекс Плюс за 645 ₽ на год.')
        r=scan(row,row)
        plan,=r['subscriptions']
        self.assertEqual((plan['status'],plan['amount'],plan['next_date']),('review',None,''))
        self.assertNotIn('Плюс',plan['title'])
        self.assertEqual(len(plan['sources']),2)
        self.assertFalse(r['operations'])
        for subject in ('Подписка не продлена','Подписка будет продлена','Подписка продлена?','Подписка продлена на рассылку'):
            self.assertFalse(scan(('mail.yandex.ru',subject,subject))['subscriptions'],subject)

    def test_named_renewal_survives_later_cancellation(self):
        for host,title in [('plus.yandex.ru','Яндекс Плюс'),('360.yandex.ru','Яндекс 360')]:
            with self.subTest(host=host):
                receipt=(host,'Подписка продлена','Подписка продлена. Реклама. Скидка на месяц за 126 ₽')
                plan,=scan(receipt)['subscriptions']
                self.assertEqual((plan['title'],plan['amount'],plan['next_date']),(title,None,''))
                cancel=('mail.yandex.ru','Подписка '+title+' отключена','Автопродление отключено.')
                plan,=scan(receipt,cancel)['subscriptions']
                self.assertEqual((plan['status'],plan['next_date']),('cancelled',''))
                self.assertEqual(len(plan['sources']),2)
                self.assertEqual(plan['renewals'][0]['date'],'2026-09-01')

    def test_one_shipment_instead_of_orders_or_receipts(self):
        first=('cdek.ru','Заказ №815611 отправлен','К оплате при получении 742 ₽')
        ready=('notify.cdek.ru','Заказ №815611 готов к выдаче','')
        delivered=('cdek.ru','Заказ №815611 доставлен','Заказ №815611 доставлен')
        r=scan(first,ready,delivered,delivered)
        shipment,=r['shopRecords']
        self.assertEqual((shipment['kind'],shipment['status']),('shipment','delivered'))
        self.assertEqual(len(shipment['sources']),4)
        self.assertEqual([u['status'] for u in shipment['updates']],['sent','ready','delivered'])
        self.assertNotIn('815611',json.dumps(r,ensure_ascii=False))
        self.assertFalse(r['order_count'] or r['operations'])
        self.assertEqual(r['coverage']['detail_unlinked'],0)
        self.assertEqual(len(templates._linked_sources(r)),4)
        self.assertEqual(len(r['mailLinks']),4)
        other=('boxberry.ru',delivered[1],'')
        self.assertEqual(len(scan(first,other)['shopRecords']),2)

    def test_carrier_requires_a_unique_tracking_number_and_real_status(self):
        for h in ('Заказ №815612 не доставлен','Посылка №815612 будет доставлена','Заказ доставлен',
                  'Заказ №815612 не отменён','Заказ №815612 будет отменён','Если заказ №815612 отменён',
                  'Посылка №815612 не возвращена отправителю','Заказ №815612 доставлен на склад',
                  'Заказ 84567 ₽ доставлен','Заказ №815612 не выдан',
                  'Заказ №815612 доставлен?','Скидка на отправку заказа №815612','Заказ №815612 доставлен, заказ №815613 выдан'):
            self.assertFalse(scan(('cdek.ru',h,''))['shopRecords'],h)
        r=scan(('cdek.ru','Статус отправления','Накладная №8319271. Посылка доставлена в пункт выдачи.'))
        self.assertEqual(r['shopRecords'][0]['status'],'ready')
        self.assertFalse(scan(('cdek.ru.example','Заказ №815611 доставлен',''))['shopRecords'])

    def test_delivery_matches_both_store_and_merchant_reference(self):
        order=('sela.ru','Заказ №826522 принят','')
        for shop,num,expected in [('SELA','826522','SELA'),('SELA','826525',''),('befree','826522','')]:
            delivery=('cdek.com','Заказ №851261 доставлен',f'Заказ магазина {shop} №{num}.')
            r=scan(order,delivery)
            shipment,=[v for v in r['shopRecords'] if v['kind']=='shipment']
            self.assertEqual((shipment['summary'],r['order_count']),(expected,1))
            self.assertNotIn(num,json.dumps(shipment))

    def test_gateway_name_cannot_replace_the_actual_store(self):
        body='Номер заказа 575810. Оплата прошла. Итого 481 ₽.'
        rows=[('pay.yandex.ru','Платёж прошёл',m+body) for m in ('','Продавец: SELA\n','Продавец: ZARINA\n')]
        for sequence in (rows,rows[::-1]):
            operations=scan(*sequence)['operations']
            self.assertCountEqual([v['title'] for v in operations if v['status']=='confirmed'],['SELA','ZARINA'])

    def test_unpriced_letters_survive_projection_without_money(self):
        r=scan(('ibox.ru','Кассовый чек','Итого\n671\nФН: 875223\nФД: 7219'),
               ('airalo.com','Your refund has been processed','See your account.'),
               ('airalo.com','Refund requested','We will review this request.'))
        self.assertFalse(r['operations'] or r['order_count'])
        self.assertCountEqual([v['kind'] for v in r['paymentNotices']],['receipt','refund'])
        self.assertEqual({v['source'] for v in r['paymentNotices']},set(r['mailLinks']))
        self.assertEqual(r['coverage']['detail_unlinked'],1)
        self.assertNotIn('875223',json.dumps(r))

    def test_coverage_counts_unique_details_after_orders(self):
        r=scan(('sela.ru','Выдан заказ №813211',''),('sela.ru','Заказ №813211 выдан',''),
               ('pay.yandex.ru','Квитанция',''),('suno.com','Hello',''))
        self.assertEqual(r['coverage']['selected'],3)
        self.assertEqual(r['coverage']['detail_linked'],2)
        self.assertEqual(r['coverage']['detail_unlinked'],1)
        self.assertEqual(len(r['shopRecords']),1)
        self.assertEqual(set(r['sources']),{key('mail','91000'),key('mail','91001')})

    def test_unpriced_receipt_is_still_checked_for_missing_fields(self):
        body='Итого\n671\nФН: 875223\nФД: 7219'
        row=dict(header(91000,day='2026-09-01',sender='post-test@ibox.ru',subject='Кассовый чек'),text=body)
        r=scan(('ibox.ru',row['subject'],body))
        self.assertEqual(r['coverage']['detail_linked'],1)
        self.assertEqual(template_checks.discover([row],r,{}),{'receipt-ru'})

    def test_ticket_with_only_an_order_number_in_subject_needs_a_ticket_check(self):
        body='Билеты готовы.\nСтоимость билета 775 ₽.'
        row=dict(header(91000,day='2026-09-01',sender='post-test@profticket.ru',subject='Заказ №80266'),text=body)
        r=scan(('profticket.ru',row['subject'],body))
        event,=r['events']
        self.assertEqual((event['status'],event['date']),('review',''))
        self.assertEqual(template_checks.discover([row],r,{}),{'admission-ru'})
        self.assertFalse(mailbox.category(dict(row,sender='post-test@profticket.ru.example',text='')))
