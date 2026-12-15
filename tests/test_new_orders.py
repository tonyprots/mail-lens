"""Письма вымышленных служб доставки, которых нет в справочнике."""
import json
import unittest

from mail_lens import engine, insights, orders, standalone
from mail_lens.intake import key


def notice(subject, mid=1, sender='orders@newfood.example', text=''):
    return dict(id=str(mid+60000), date='2026-03-04', sender=sender, subject=subject, text=text)


def analyze(*rows):
    return standalone.snapshot(insights.decorate(engine.report(rows, today='2026-12-01'), rows))


class NewOrders(unittest.TestCase):
    def test_conflicting_template_never_creates_a_second_ticket_or_a_purchase(self):
        first = notice('Заказ № 801200 оплачен')
        similar = notice('Заказ № 801210 оплачен', 2)
        other = notice('Заказ № 801220 оплачен', 3, 'orders@orchard.example')
        shipped = notice('Заказ № 801230 доставлен', 4)
        for rows in ([first,similar,other,shipped], [shipped,other,similar,first]):
            data = {'asof':'2026-12-01', 'events':[{'sources':[key('mail', first['id'])]}]}
            orders.attach(data,rows)
            self.assertEqual(len(data['events']),1)
            self.assertEqual(data['order_count'],2)
            self.assertEqual({s for record in data['shopRecords'] for s in record['sources']},
                             {key('mail', r['id']) for r in [shipped,other]})

    def test_domain_and_number_identify_one_purchase(self):
        first = notice('Ваш заказ № 801200 принят', sender='orders@shop.newfood.example')
        second = notice('Ваш заказ № 801200 доставлен', 2, 'delivery@newfood.example')
        third = notice('Your order #801200 has been delivered', 3, 'noreply@another-shop.example')
        data = analyze(first, second, third)
        self.assertEqual(data['order_count'], 2)
        purchases = {r['title']:r for r in data['shopRecords']}
        self.assertEqual(set(purchases), {'newfood.example', 'another-shop.example'})
        self.assertEqual(len(purchases['newfood.example']['sources']), 2)
        for item in purchases.values():
            self.assertEqual(item['status'], 'delivered')
            self.assertIsNone(item['amount'])
        self.assertNotIn('801200', json.dumps(data))

    def test_header_is_a_candidate_but_not_always_evidence(self):
        for subject in ('Ваш заказ № 801200', 'Ваш заказ доставлен', 'Статус заказа', 'Уведомление о доставке'):
            with self.subTest(subject=subject):
                row = notice(subject)
                self.assertTrue(orders.new_candidate(row))
                self.assertIsNone(orders.order_fact(row))
                purchase, = analyze(dict(row, text='Ваш заказ № 801200 доставлен'))['shopRecords']
                self.assertEqual(purchase['status'], 'delivered')
        row = notice('Ваш чек', text='Заказ № 801200 готов к выдаче')
        self.assertEqual(analyze(row)['shopRecords'][0]['status'], 'ready')

    def test_cancellation_and_different_numbers(self):
        first = notice('Заказ № 801200 подтверждён')
        for row in (notice('Заказ № 801200 отменён', 2), notice('Order #801200 canceled', 2),
                    notice('Отмена заказа № 801200', 2), notice('Ваш заказ № 801200 возвращён', 2),
                    notice('Возврат по заказу № 801200 выполнен', 2), notice('Order #801200 refunded', 2),
                    notice('Refund issued for order #801200', 2),
                    notice('Статус заказа', 2, text='Заказ № 801200 отменен')):
            with self.subTest(subject=row['subject']):
                data = analyze(first, row)
                self.assertFalse(data['order_count'])
                self.assertFalse(data['shopRecords'])
        self.assertIsNone(orders.order_fact(dict(first, text='Ваш заказ № 801210 принят')))
        for footer in ('Если заказ отменён, свяжитесь с нами.', 'Условия возврата. Если есть вопросы, позвоните.',
                       'If your order is cancelled, contact us. Refund policy'):
            purchase, = analyze(dict(first, text=footer))['shopRecords']
            self.assertEqual(purchase['status'], 'ordered')
        for body in ('Заказ № 801200 не оплачен', 'Payment failed', 'Your order #801200 is unpaid'):
            self.assertIsNone(orders.order_fact(dict(first, text=body)))

    def test_explicit_short_number_matches_the_same_cancellation(self):
        for subject in ('Подтверждение заказа № 9874', 'Order confirmation #9874', 'Order #9874 paid'):
            with self.subTest(subject=subject):
                row = notice(subject)
                self.assertEqual(analyze(row)['order_count'], 1)
                self.assertFalse(analyze(row, notice('Заказ № 9874 отменён', 2))['order_count'])

    def test_structured_order_requires_consistent_number_and_status(self):
        def schema(status):
            payload = dict(orderNumber='801200', orderStatus=status, priceCurrency='RUB', price=250)
            payload['@type'] = 'Order'
            return '<script type="application/ld+json">' + json.dumps(payload) + '</script>'
        row = notice('Статус обновлён', text=schema('OrderDelivered'))
        item, = analyze(row)['shopRecords']
        self.assertEqual(item['status'], 'delivered')
        self.assertIsNone(item['amount'])
        self.assertIsNone(orders.order_fact(dict(row, subject='Заказ № 801210 принят')))
        for status in ('OrderPaymentDue', 'OrderProblem', 'Unknown'):
            self.assertIsNone(orders.order_fact(dict(row, text=schema(status))))
        self.assertFalse(analyze(row, dict(row, id='60002', text=schema('OrderReturned')))['order_count'])

    def test_no_private_mail_promotion_or_other_services(self):
        row = notice('Заказ № 801200 доставлен')
        for sender in ('anna@newfood.example', 'orders@fixture.gmail.com', 'orders@ozon.ru.example',
                       'news@newfood.example', 'seller@newfood.example', 'tickets@show.example',
                       'orders@seller.newfood.example'):
            with self.subTest(sender=sender):
                self.assertFalse(orders.new_candidate(dict(row, sender=sender)))
                self.assertIsNone(orders.order_fact(dict(row, sender=sender)))
        for field in ('medical', 'sent', 'private', 'draft', 'trash', 'spam'):
            self.assertIsNone(orders.order_fact(dict(row, **{field:True})))
        for subject in ('Заказ № 801200 будет доставлен завтра', 'Ваш заказ № 801200 не доставлен',
                        'Заказ покупателя № 801200 доставлен', 'Посылка № 801200 доставлена',
                        'Заказ № 801200 доставлен. Подписка на месяц', 'Скидка на заказ № 801200',
                        'Заказ № 801200 доставлен?', 'Заказ 2026-01-01 принят', 'Заказ 801200 ₽ оплачен',
                        'Заказ № 801200 принят. Электронный билет', 'Your order #801200 will be delivered',
                        'Your order #801200 is not delivered', 'Your order #801200 confirmed. Hotel booking'):
            with self.subTest(subject=subject):
                self.assertIsNone(orders.order_fact(notice(subject)))
        for body in ('Ваши билеты в театр', 'Подтверждение бронирования', 'Поездка на такси',
                     'Subscription renewal', 'Your flight itinerary', 'Результаты анализов'):
            with self.subTest(body=body):
                self.assertIsNone(orders.order_fact(dict(row, text=body)))

    def test_already_recognized_reservation_is_not_a_shop(self):
        row = notice('Заказ № 801200 принят')
        for section in ('events', 'trips', 'subscriptions'):
            data = {'asof':'2026-12-01', section:[{'sources':[key('mail', row['id'])]}]}
            orders.attach(data, [row])
            self.assertFalse(data['order_count'])
            self.assertFalse(data['shopRecords'])
