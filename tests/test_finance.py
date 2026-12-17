"""Синтетические письма. Проверяем итог, состояние и основания для решения."""

from copy import deepcopy
import json
from unittest import TestCase

from mail_lens.finance import analyze


def mail(local_id, subject, text='', day='2026-12-01', sender='Маяк <order@mayak.example>'):
    return dict(id=local_id, date=day, sender=sender, subject=subject, text=text)


def report(*messages, today='2026-12-13'):
    return analyze(list(messages), today=today)


class Money(TestCase):
    def test_receipt_total_wins_over_items_and_discount(self):
        for text, minor, iso in (
            ('Билет 750 ₽. Скидка 20 ₽. ИТОГ 730,52 руб. НДС 12 ₽.', 73052, 'RUB'),
            ('Итого к оплате: 1\u202f490 руб. 05 коп.', 149005, 'RUB'),
            ('Итого 18 001 ₸', 1800100, 'KZT'),
            ('Итого 7,5 EUR', 750, 'EUR'),
            ('Total: $1,230.70', 123070, 'USD'),
            ('Оплачено 42.55 BYN', 4255, 'BYN'),
        ):
            with self.subTest(text=text):
                payment, = report(mail('one', 'Чек покупки', text))['operations']
                self.assertEqual((payment['amount'], payment['currency'], payment['status']), (minor, iso, 'confirmed'))
                self.assertIs(type(payment['amount']), int)

    def test_no_payment_without_amount_currency_or_evidence(self):
        for text in (
            'Итого 2 000', 'Вам скидка 700 ₽', 'Забронируйте отель за 500 ₽',
            'Заказ не оплачен. На сумму 410 ₽', 'Ваш чек будет доступен после оплаты 130 ₽.',
            'Не удалось списать 1 800 ₽', 'Оплачено 1234567890123456 ₽', 'Чек 0 ₽',
            'Чек. Итого 1,999 ₽', 'Чек. 490.909 ₽', 'Чек. НДС 10 ₽',
            'Ваш чек. Итого 1 999 JPY', 'Чек. Скидка 400 ₽',
            'Получите бонус за чек от 700 ₽', 'Скидка за чек 700 ₽!',
        ):
            with self.subTest(text=text):
                self.assertEqual(report(mail('m', text))['operations'], [])

    def test_two_amounts_without_total_require_review(self):
        receipt, = report(mail('m', 'Электронный чек', 'Курс 900 ₽. Подборка 500 ₽.'))['operations']
        self.assertEqual(receipt['status'], 'review')

    def test_order_number_is_not_a_thousands_group(self):
        order, = report(mail('m', 'Заказ № 721', '390 ₽.'))['operations']
        self.assertEqual((order['status'], order['amount'], order['order']), ('pending', 39000, '721'))

    def test_separate_check_and_promise_of_bank_settlement(self):
        returned, = report(mail('m', 'Чек возврата на 540 ₽', 'Деньги будут возвращены в течение 10 дней.'))['operations']
        self.assertEqual((returned['status'], returned['amount']), ('confirmed', -54000))
        pending, = report(mail('m', 'Билет возвращён', 'К возврату 200 ₽'))['operations']
        self.assertEqual((pending['status'], pending['amount']), ('pending', -20000))

    def test_correction_and_advance_payment_need_verification(self):
        for text in ('Чек коррекции 201 ₽', 'Чек на аванс 700 ₽', 'Полная предоплата 550 ₽'):
            with self.subTest(text=text):
                payment, = report(mail('m', text))['operations']
                self.assertEqual(payment['status'], 'review')

    def test_does_not_expose_raw_payment_data(self):
        row = mail('local-id', 'Заказ № 5234567890123456 оплачен',
                   'Пароль word123456, ФН 1111000099, ФД 55400. Заказ CardSecret. Итого 500 ₽. '
                   'https://fake.example/payment?token=abcdefg Последние цифры карты 6734.',
                   sender='Private5432 <customer@vault.example>')
        copy = deepcopy(row)
        result = report(row)
        self.assertEqual(row, copy)
        self.assertEqual(result['operations'][0]['amount'], 50000)
        raw = json.dumps(result, ensure_ascii=False)
        for fragment in ('5432', 'word123456', '6734', '1111000099', 'CardSecret', '5234567890123456',
                         'customer@', 'abcdefg', 'token=', 'https://'):
            self.assertNotIn(fragment, raw)


class Matching(TestCase):
    def test_previous_order_and_fiscal_duplicate_across_senders(self):
        a = mail('a', 'Заказ № AB-71 принят', 'Сумма заказа 1 500 ₽.', day='2026-11-30')
        b = mail('b', 'Заказ № AB-71 оплачен', 'Книги. Итого 1 500 ₽. ФН 123456, ФД 121.')
        c = mail('c', 'Электронный чек', 'Итого 1 500 ₽. ФН: 123456. ФД: 121.',
                 sender='Чеки <no-reply@ofd.example>', day='2026-12-02')
        self.assertEqual(report(a)['operations'][0]['status'], 'pending')
        combined = report(a, b, c)
        self.assertEqual(combined, report(c, a, b, c))
        payment, = combined['operations']
        self.assertEqual(payment['order'], 'AB-71')
        self.assertEqual(payment['status'], 'confirmed')
        self.assertEqual(payment['date'], '2026-12-01')
        self.assertEqual(payment['amount'], 150000)
        self.assertEqual(payment['category'], 'Книги')
        self.assertEqual(set(payment['sources']), {'a', 'b', 'c'})

    def test_conflicting_total_on_same_fiscal_document(self):
        entries = [mail(str(n), 'Чек', f'ФН 80001 ФД 309 Итого {n} ₽') for n in (250, 300)]
        payment, = report(*entries)['operations']
        self.assertEqual(payment['status'], 'review')

    def test_short_fiscal_number_and_unrelated_merchant_mail(self):
        payment, = report(mail('a', 'Чек', 'ФН: 80001. ФД: 7. Итого 390 ₽'),
                          mail('b', 'Копия чека', 'ФН 80001 ФД 7 Итого 390 ₽', sender='ofd@ofd.example'))['operations']
        self.assertEqual(payment['status'], 'confirmed')
        self.assertEqual(set(payment['sources']), {'a', 'b'})

    def test_same_price_on_same_day_is_insufficient_for_merging(self):
        rows = [mail(str(n), 'Такси. Оплачено 390 ₽') for n in (1, 2)]
        self.assertCountEqual([p['status'] for p in report(*rows)['operations']], ['review', 'confirmed'])
        rows = [mail(str(n), 'Оплачено 390 ₽', f'ФН 80001 ФД 30{n}.') for n in (1, 2)]
        self.assertEqual([p['status'] for p in report(*rows)['operations']], ['confirmed', 'confirmed'])

    def test_awaited_return_then_one_partial_credit(self):
        sale = mail('s', 'Заказ № 721 оплачен', 'Итого 3 240,50 ₽. Книги.')
        promised = mail('p', 'Возврат по заказу № 721', 'Вернём 540,50 ₽ в течение 5 дней.', '2026-12-04')
        actual = mail('a', 'Чек возврата по заказу № 721', 'Возврат прихода. Итого 540,50 ₽.', '2026-12-11')
        pending, original = report(sale, promised, actual, today='2026-12-10')['operations']
        self.assertEqual((pending['status'], pending['refund_due']), ('pending', '2026-12-09'))
        self.assertEqual(pending['refund_of'], original['id'])
        self.assertTrue(pending['action'])
        credit, payment = report(sale, promised, actual)['operations']
        self.assertEqual((credit['status'], credit['date']), ('confirmed', '2026-12-11'))
        self.assertEqual(credit['sources'], ['p', 'a'])
        self.assertEqual(credit['category'], 'Книги')
        self.assertEqual((credit['amount'], credit['refund_of']), (-54050, payment['id']))
        self.assertEqual(payment['amount'] + credit['amount'], 270000)

    def test_excess_return_is_flagged_and_currency_boundary_is_respected(self):
        result = report(
            mail('s', 'Заказ № A1 оплачен', 'Итого 800 ₽'),
            mail('a', 'Чек возврата по заказу № A1', 'Вернули 430 ₽', '2026-12-02'),
            mail('b', 'Чек возврата по заказу № A1', 'Вернули 4 €', '2026-12-03'),
            mail('c', 'Чек возврата по заказу № A1', 'Вернули 420 ₽', '2026-12-04'),
        )
        excess, foreign, returned, original = result['operations']
        self.assertEqual(excess['status'], 'review')
        self.assertEqual(foreign['refund_of'], '')
        self.assertEqual(returned['refund_of'], original['id'])


class Subscriptions(TestCase):
    def test_february_renewal_after_new_year(self):
        row = mail('a', 'Подписка подключена', 'Следующее списание 29 февраля', day='2023-12-20')
        plan, = report(row, today='2023-12-22')['subscriptions']
        self.assertEqual(plan['next_date'], '2024-02-29')

    def test_price_change_is_not_immediate_spending(self):
        result = report(
            mail('a', 'Оплата подписки', 'Оплачено 399 ₽. Тариф на месяц. Чек № K-101.', day='2026-10-19'),
            mail('b', 'Оплата подписки', 'Оплачено 399 ₽. Тариф на месяц. Чек № K-102.', day='2026-11-19'),
            mail('c', 'Изменение цены подписки', 'Новая цена 499 ₽ в месяц. Следующее списание 19.12.2026. Отменить до 18.12.2026.'),
        )
        self.assertEqual(sum(r['amount'] for r in result['operations']), 79800)
        self.assertEqual({r['category'] for r in result['operations']}, {'Подписки'})
        item, = result['subscriptions']
        self.assertEqual(item['status'], 'active')
        self.assertEqual(item['sources'], ['a', 'b', 'c'])
        self.assertEqual((item['amount'], item['previous_amount'], item['cycle']), (49900, 39900, 'month'))
        self.assertEqual((item['next_date'], item['cancel_by']), ('2026-12-19', '2026-12-18'))
        self.assertFalse(item['next_estimated'])
        self.assertTrue(item['reason'] and item['action'])

    def test_tariff_effective_date_is_not_payment_day(self):
        row = mail('change', 'С 18 декабря тариф изменится с 499 до 799 ₽', 'Срок отключения до 17 декабря.')
        item, = report(row)['subscriptions']
        self.assertEqual((item['status'], item['amount'], item['previous_amount']), ('possible', 79900, 49900))
        self.assertEqual((item['price_from'], item['cancel_by'], item['next_date']), ('2026-12-18', '2026-12-17', ''))

    def test_paid_and_future_sums_in_one_message(self):
        result = report(mail('a', 'Оплачено 399 ₽ за подписку.', 'Новый тариф 490 ₽ с 1 января.'))
        self.assertEqual(result['operations'][0]['amount'], 39900)
        item, = result['subscriptions']
        self.assertEqual((item['amount'], item['previous_amount'], item['price_from']), (49000, 39900, '2027-01-01'))
        trial, = report(mail('trial', 'Пробный период за 0 ₽.', 'Затем 330 ₽ в месяц.'))['subscriptions']
        self.assertEqual(trial['amount'], 33000)

    def test_trial_and_cancellation_keep_access_separate(self):
        trial = mail('a', 'Пробный период до 25.12.2026', 'Затем 149 ₽ в месяц.')
        cancel = mail('b', 'Автопродление отключено', 'Доступ сохранится до 25.12.2026.', '2026-12-03')
        charge = mail('c', 'Оплата подписки', 'Списано 149 ₽.', '2026-12-05')
        first, = report(trial)['subscriptions']
        self.assertEqual((first['status'], first['access_until']), ('trial', '2026-12-25'))
        second, = report(trial, cancel)['subscriptions']
        self.assertEqual((second['status'], second['next_date'], second['access_until']), ('cancelled', '', '2026-12-25'))
        final, = report(trial, cancel, charge)['subscriptions']
        self.assertEqual(final['status'], 'review')
        self.assertEqual(first['id'], final['id'])

    def test_estimate_at_end_of_month_and_stale_state(self):
        row = mail('a', 'Оплата подписки', 'Оплачено 120 ₽ за месяц.', '2024-01-31')
        item, = report(row, today='2024-02-01')['subscriptions']
        self.assertEqual(item['next_date'], '2024-02-29')
        self.assertTrue(item['next_estimated'])
        stale, = report(row)['subscriptions']
        self.assertEqual(stale['status'], 'review')

    def test_activation_or_charge_on_cancellation_day_is_ambiguous(self):
        for earlier, later in [('a', 'b'), ('b', 'a')]:
            with self.subTest(earlier=earlier):
                result = report(mail(earlier, 'Подписка отменена'),
                                mail(later, 'Подписка продлена', 'Списано 100 ₽.'))
                self.assertEqual(result['subscriptions'][0]['status'], 'review')

    def test_cycle_is_inferred_only_for_a_named_service(self):
        for name, count in (('Такси', 0), ('Оплата подписки', 1)):
            with self.subTest(name=name):
                entries = [mail(str(n), name, 'Оплачено 450 ₽.', f'2026-{n}-03') for n in (10, 11, 12)]
                results = report(*entries)['subscriptions']
                self.assertEqual(len(results), count)
                if count:
                    self.assertEqual((results[0]['cycle'], results[0]['next_date']), ('month', '2027-01-03'))

    def test_similar_plans_are_not_automatically_cancelled_or_merged(self):
        events = [mail(f'p-{n}', f'Подписка № M-{n}', f'Оплачено 500 ₽ в месяц. Чек № P-{n}.') for n in (1, 2)]
        subscriptions = report(*events)['subscriptions']
        self.assertEqual(len(subscriptions), 2)
        self.assertEqual(len({s['id'] for s in subscriptions}), 2)
        self.assertTrue(all(s['possible_duplicate'] for s in subscriptions))

    def test_promotion_and_newsletter_are_not_paid_subscriptions(self):
        self.assertEqual(report(mail('a', 'Ваша подписка на рассылку', 'Только сегодня 499 ₽!'),
                                mail('b', 'Скидка на подписку', 'Оформите подписку за 299 ₽.'),
                                mail('c', 'Ваш чек', 'Оплачено 500 ₽. Управлять подпиской на рассылку.'))['subscriptions'], [])
