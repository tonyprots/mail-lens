"""Одинаковая защита при отборе писем, чтении и проверке полноты."""
import unittest
from unittest.mock import patch

from mail_lens import mailbox, templates


DAY='2026-12-14'


def notice(mid,subject,sender='notice@yoomoney.ru',**extra):
    return dict(id=str(mid),sender=sender,subject=subject,date=DAY,is_read=True,text='') | extra


class HeaderGuard(unittest.TestCase):
    def test_plain_and_named_senders_keep_the_same_privacy_checks(self):
        for sender in ('Orders+Shop@Market.Example','Магазин <Orders+Shop@Market.Example>'):
            self.assertEqual(templates.safe_header(notice(1,'Чек',sender)),('orders+shop','market.example'))
        for sender in ('SeCurity+Shop@Market.Example','Магазин <SeCurity+Shop@Market.Example>',
                       'Orders+Shop@Market.X','Паспорт <Orders+Shop@Market.Example>'):
            self.assertIsNone(templates.safe_header(notice(1,'Чек',sender)))

    def test_booking_pin_does_not_hide_hotel_or_reach_report(self):
        subject='Бронирование отеля подтверждено. PIN code: 762513'
        booking=notice(1,subject,'orders@hotels.trip.com')
        clean=templates.redact_booking(booking)
        self.assertNotIn('762513',clean['subject'])
        self.assertEqual(mailbox.category(clean),'trips')
        for row in (dict(booking,sender='notice@trip.com.example'),dict(booking,subject='Вход в аккаунт. '+subject),
                    dict(booking,subject='PIN 762513'),dict(booking,subject=subject+' Код из СМС 4256')):
            self.assertFalse(mailbox.category(templates.redact_booking(row)))
        with (patch.object(mailbox,'inventory',return_value=[dict(count=1)]),
              patch.object(mailbox,'totals',return_value={}),
              patch.object(mailbox,'pages',return_value=[([booking],False,False)])):
            data=mailbox.scan(None,today=DAY)
        self.assertEqual(data['coverage']['detail_candidates'],1)
        self.assertNotIn('762513',str(data))

    def test_receipt_templates_match_the_body_selection(self):
        names=['Платёж выполнен','Платеж прошел','Платёж успешно прошёл','Платёж проведён','Платеж завершен',
               'Платёж успешно выполнен','Успешный платёж','Платеж получен','Платёж принят']
        rows=[notice(i,title) for i,title in enumerate(names,1)]
        for row in rows:
            with self.subTest(subject=row['subject']):
                self.assertEqual(mailbox.category(row),'money')
        counts,=templates.audit(rows,dict(mode='general'))
        self.assertEqual((counts['category'],counts['candidates']),('Платежи',len(names)))
        self.assertEqual(len(mailbox.shortlist(rows,20)),len(rows))
        self.assertFalse(mailbox.shortlist([dict(rows[0],is_read=False)],1))

    def test_personal_headers_and_addresses_never_enter_a_read_plan(self):
        rows=[notice(1,'Оплата прошла. Код из СМС 999888'),
              notice(2,'Ваш платёж 100 ₽. Код доступа 1234'),
              notice(3,'Платёж выполнен. Код\u00a0из SMS 1234'),
              notice(4,'Ваш платёж. Ко\u200bд выдачи 1234'),
              notice(5,'Чек на 100 руб.','Security <security-alert@ozon.ru>'),
              notice(6,'Ваш заказ № 222222 оформлен','otp@wildberries.ru'),
              notice(7,'Платеж прошел','login@simplewine.ru'),
              notice(8,'Платёж проведён','notice@icloud.com'),
              notice(9,'Платёж выполнен',private=True),
              notice(10,'Ваш билет. Паспорт','ticket@afisha.yandex.ru')]
        self.assertEqual(mailbox.shortlist(rows,20),[])
        self.assertEqual(templates.audit(rows,dict(mode='general')),[])
        self.assertEqual(templates.audit([notice(1,'Платёж прошёл'),rows[0]],dict(mode='general')),[])
        with patch.object(mailbox,'_body') as body:
            from unittest.mock import MagicMock
            api=MagicMock()
            self.assertEqual(mailbox.read_selected(api,rows)['body_requests'],0)
            api._call.assert_not_called()
            body.assert_not_called()

    def test_providers_and_lists_keep_their_own_selection(self):
        for sender,subject,expected in [
                ('manager@pitergsm.ru','Ваш заказ № 123456 принят','money'),
                ('notice@mirkubikov.ru','Ваш заказ № 2-777-0001 принят','money'),
                ('manager@simplewine.ru','Заказ готов к выдаче','money'),
                ('checks@eats.yandex.com','Кассовый чек','money'),
                ('tickets@kassa.rambler.ru','Ваш билет в кино','film'),
                ('news@plus.yandex.ru','Продление подписки','subs')]:
            with self.subTest(sender=sender):
                row=notice(1,subject,sender)
                self.assertEqual(mailbox.category(row),expected)
                self.assertTrue(templates.audit([row],dict(mode='general')))
        rows=[notice(1,'Оплата прошла. Код из СМС 999888. Сумма 321 ₽'),
              notice(2,'Скидка 10%','news@simplewine.ru'),notice(3,'Скидка 20%','news@simplewine.ru')]
        selected=[]
        def capture(api,items,*args,known=None):
            self.assertEqual(known,{})
            selected.extend(item['id'] for item in items)
        with (patch.object(mailbox,'inventory',return_value=[dict(count=3)]),
              patch.object(mailbox,'totals',return_value={}),
              patch.object(mailbox,'pages',return_value=[(rows,False,False)]),
              patch('mail_lens.unsubscribe.enrich',side_effect=capture)):
            data=mailbox.scan(None,today=DAY,max_bodies=5,link=True)
        self.assertEqual(data['profile']['received'],3)
        self.assertFalse(data['operations'])
        self.assertEqual(selected,['2','3'])
        self.assertEqual(data['lists'][0]['title'],'SimpleWine')
