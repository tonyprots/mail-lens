"""Подписка и обычная покупка не должны подменять друг друга в разных разделах."""
import unittest
from mail_lens import engine, insights, mailbox, orders, health, memberships
from mail_lens.intake import key
from mail_lens.profile import _BRANDS

def notice(domain,subject,body='',uid=1,day='2026-10-25'):
    return dict(sender='orders@'+domain,id=str(uid),subject=subject,text=body,date=day,is_read=True)

def report(*rows):
    return insights.decorate(engine.report(rows,today='2026-11-01'),rows)


class Shops(unittest.TestCase):
    def test_all_named_products_can_be_billed_through_a_receipt_operator(self):
        for name in memberships._NAMES:
            with self.subTest(name=name):
                data=report(notice('ofd.ru','Кассовый чек',
                    f'Подписка {name} продлена на месяц. Списано 399 ₽'))
                plan,=data['subscriptions']
                op,=data['operations']
                self.assertEqual((plan['title'],op['category'],op['amount']),(name,'Подписки',39900))
                self.assertFalse(data['marketOrders'])
                promo=report(notice('ozon.ru',f'Подключите подписку {name} со скидкой'))
                self.assertFalse(promo['operations'] or promo['subscriptions'] or promo['marketOrders'])

    def test_order_and_renewal_have_different_ledgers(self):
        samples=[
            ('ozon.ru','Озон Премиум','Ozon Premium'),('wb.ru','Клуб WB','WB Клуб'),
            ('wildberries.ru','ВБ Клуб','WB Клуб'),('mts.ru','МТС Премиум','МТС Premium'),
            ('x5paket.ru','Пакет от Х5','Пакет от X5'),('sber.ru','Сбер Прайм','СберПрайм'),
            ('market.yandex.ru','Яндекс.Плюс','Яндекс Плюс'),('tbank.ru','Т-Банк Pro','Т-Банк Pro'),
            ('apple.com','Apple Music','Apple Music'),('google.com','Google One','Google One'),
            ('telegram.org','Telegram Premium','Telegram Premium'),('vk.com','VK Музыка','VK Музыка'),
            ('anthropic.com','Claude Pro','Claude Pro'),('openai.com','ChatGPT Plus','ChatGPT Plus')]
        for domain,label,name in samples:
            with self.subTest(label=label):
                row=notice(domain,f'Подписка {label} продлена на год. Списано 990 ₽','Заказ № 12345678')
                self.assertEqual(mailbox.category(row),'subs')
                data=report(row)
                self.assertEqual(data['marketOrders'],[])
                self.assertEqual(data['order_count'],0)
                plan,=data['subscriptions']
                self.assertEqual((plan['title'],plan['cycle'],plan['amount']),(name,'year',99000))
                op,=data['operations']
                self.assertEqual((op['title'],op['category']),(name,'Подписки'))

    def test_sellers_and_receipts(self):
        for domain in ('ozon.ru','wb.ru','taxcom.ru','ofd.ru','platformaofd.ru'):
            with self.subTest(domain=domain):
                label='WB Клуб' if domain=='wb.ru' else 'Ozon Premium'
                row=notice(domain,'Кассовый чек',f'Оплата подписки {label} на месяц. Заказ № 654321. Итого 199 ₽')
                data=report(row)
                self.assertEqual(data['subscriptions'][0]['title'],label)
                self.assertFalse(data['marketOrders'])
                self.assertEqual(data['operations'][0]['category'],'Подписки')
                self.assertFalse(orders.orders_by_year([row],row['date'],{
                    key('mail','1'):{'fact':orders.order_fact(notice(domain,'Заказ № 654321 принят'))}}))

    def test_promos_perks_and_footer_do_not_turn_a_purchase_into_a_plan(self):
        for note in ('Подключите Ozon Premium','Вы сэкономили с подпиской Ozon Premium',
                     'Скидка по подписке Ozon Premium','Подписка на рассылку', 'Бесплатная доставка с Ozon Premium'):
            with self.subTest(note=note):
                row=notice('ozon.ru','Заказ №12345678 доставлен','Оплачено 999 ₽. '+note)
                data=report(row)
                self.assertEqual(data['order_count'],1)
                self.assertFalse(data['subscriptions'])
                self.assertEqual(data['operations'][0]['category'],'Покупки')

    def test_rejected_payments_are_not_renewals(self):
        for line in ('Не удалось продлить подписку Ozon Premium. 990 ₽','Подписка Ozon Premium не продлена. 990 ₽',
                     'Возврат прихода. Подписка Ozon Premium. 990 ₽','Подписка Ozon Premium скоро продлится за 990 ₽',
                     'Оформите подписку Ozon Premium на год за 990 ₽','Скидка на подписку Ozon Premium 990 ₽'):
            with self.subTest(line=line):
                data=report(notice('ozon.ru',line))
                self.assertFalse(data['order_count'])
                self.assertFalse(any(p['renewals'] or p['status']=='active' for p in data['subscriptions']))
                self.assertFalse(any(o['status']=='confirmed' and o['amount']>0 for o in data['operations']))

    def test_mixed_market_history_and_dedup(self):
        rows=[
            notice('ozon.ru','Заказ №12345678‑001‑1 оформлен'),
            notice('ozon.ru','Чек к заказу 12345678-001-2',uid=2),
            notice('wildberries.ru','Заказ №WB-12345678 готов к выдаче',uid=3),
            notice('wb.ru','Ваш заказ №WB-12345678 выдан',uid=4),
            notice('wb.ru','Чек за подписку WB Клуб. Заказ №987654. Оплачено 199 ₽',uid=5),
            notice('bank.ozon.ru','Заказ №12345678 получен',uid=6),
            notice('seller.wildberries.ru','Заказ №12345678 получен',uid=7),
            notice('wildberries.ru','Код получения заказа №763299',uid=8)]
        data=report(*rows)
        self.assertEqual(data['order_count'],2)
        self.assertEqual({o['title']:o['count'] for o in data['marketOrders']},{'Wildberries':1,'Ozon':1})
        self.assertEqual(data['subscriptions'][0]['title'],'WB Клуб')

    def test_future_or_failed_is_not_a_payment_even_on_a_regular_schedule(self):
        for line in ['Завтра будет списано 399 ₽ за подписку Ozon Premium',
                     'Подписка WB Клуб будет оплачена. 199 ₽','Чек-лист подарков за 999 ₽',
                     'Подписка Ozon Premium не оплачена. 399 ₽','Подписка Ozon Premium не активирована. 399 ₽',
                     'Списано 0 ₽ за подписку Ozon Premium, затем цена 399 ₽']:
            with self.subTest(line=line):
                rows=[notice('ozon.ru',line,uid=i,day=f'2026-{i:02}-25') for i in [8,9,10]]
                data=report(*rows)
                self.assertFalse(any(o['status']=='confirmed' for o in data['operations']))
                self.assertFalse(any(p['renewals'] or p['status']=='active' for p in data['subscriptions']))

    def test_order_dominates_an_unrelated_promotion(self):
        data=report(notice('wildberries.ru','Электронный чек за заказ №12345678. Итого 999 ₽',
                           'Подписка WB Клуб за 199 ₽ в месяц. На возврат у вас есть 14 дней'))
        self.assertEqual(data['order_count'],1)
        self.assertFalse(data['subscriptions'])
        self.assertEqual(data['operations'][0]['category'],'Покупки')

    def test_partial_cancellation_and_pickup_code(self):
        data=report(notice('ozon.ru','Заказ 12345678-0012-1 принят'),
                    notice('ozon.ru','Отправление 12345678-0012-2 отменено',uid=2),
                    notice('wb.ru','Заказ №12345678 не оформлен',uid=3),
                    notice('wb.ru','Заказ №23456789 готов к выдаче. Код получения 1852',uid=4))
        self.assertEqual(data['order_count'],2)
        self.assertEqual({o['title']:o['count'] for o in data['shopping']},{'Wildberries':1,'Ozon':1})

    def test_domain_rules_cover_both_positive_and_negative_evidence(self):
        for name in sorted(orders._MARKETS):
            aliases=next(v[name] for v in _BRANDS.values() if name in v)
            for host in aliases.split():
                with self.subTest(host=host):
                    positive='Вы забрали заказ № 12345678' if name=='Авито' else 'Заказ № 12345678 доставлен'
                    self.assertEqual(orders.order_fact(notice(host,positive))['title'],name)
                    for subject in ('Получите скидку на заказ №12345678','Ваш чек','Код для входа в аккаунт'):
                        self.assertIsNone(orders.order_fact(notice(host,subject)))
                    self.assertIsNone(orders.order_fact(notice(host+'.example','Заказ № 12345678 получен')))

    def test_only_read_labeled_messages_enter_shortlist(self):
        for host,sub,kind in [('marriott.com','Your reservation is confirmed','trips'),
                              ('lufthansa.com','Your itinerary','trips'),('wb.ru','Заказ готов к выдаче','money'),
                              ('ozon.ru','Ozon Premium продлён','subs')]:
            row=notice(host,sub)
            self.assertEqual(mailbox.category(row),kind)
            self.assertEqual(mailbox.shortlist([dict(row,is_read=False),row],2),[row])
        for domain in ('labquest.ru','dnkom.ru','zdravcity.ru','sberhealth.ru','emias.info'):
            row=notice(domain,'Ваш заказ №123456 оплачен')
            self.assertTrue(health.is_health(row))
            self.assertEqual(mailbox.shortlist([row],1),[])
            self.assertFalse(report(row)['operations'])

    def test_explicit_cancellation_blocks_forecast(self):
        data=report(notice('ozon.ru','Ozon Premium продлён на месяц. Списано 299 ₽'),
                    notice('ozon.ru','Подписка Ozon Premium отменена',uid=2,day='2026-10-26'))
        plan,=data['subscriptions']
        self.assertEqual(plan['status'],'cancelled')
        self.assertFalse(plan['next_date'])
        self.assertEqual(len(plan['renewals']),1)

    def test_activation_has_neither_charge_nor_forecast(self):
        for label,host in [('Ozon Premium','ozon.ru'), ('WB Клуб','wb.ru')]:
            series=[notice(host,f'Подписка {label} активирована',
                           f'Стоимость 299 ₽. Доступ до 10.{m+1:02}.2026',uid=m,day=f'2026-{m:02}-10')
                    for m in (8,9,10)]
            data=report(*series)
            plan,=data['subscriptions']
            self.assertEqual((len(plan['activations']),plan['renewals'],plan['next_date']),(3,[],''))
            self.assertFalse(data['operations'] or data['marketOrders'] or plan['amount'])
            self.assertEqual(plan['access_until'],'2026-11-10')

        start=notice('ozon.ru','Подписка Ozon Premium активирована на месяц',day='2021-09-11')
        data=report(start)
        plan,=data['subscriptions']
        self.assertTrue(plan['history_only'])
        self.assertEqual((len(plan['activations']),plan['renewals'],plan['next_date']),(1,[],''))
        self.assertFalse(data['operations'] or data['marketOrders'])
        new=notice('ozon.ru','Подписка Ozon Premium продлена. Списано 199 ₽',uid=2)
        plan,=report(start,new)['subscriptions']
        self.assertEqual((len(plan['activations']),len(plan['renewals'])),(1,1))
