"""Синтетические уведомления регистратора, без имён реальных доменов."""
import json
import unittest

from mail_lens import engine, insights, mailbox
from mail_lens.finance import registrar


def notice(subject, text='', *, mid='1', day='2026-03-04', sender='notify@reg.ru', **extra):
    return dict(id=mid, sender=sender, subject=subject, date=day, text=text, **extra)


def analyze(*messages, asof='2026-03-10'):
    return insights.decorate(engine.report(messages, today=asof),messages)


class RegistrarTests(unittest.TestCase):
    def test_domain_and_shortlist(self):
        for host in ('REG.RU', 'mail.reg.ru'):
            self.assertTrue(registrar.is_reg(host))
        for host in ('reg.ru.invalid', 'myreg.ru', 'user@reg.ru', '', '.reg.ru', 'x..reg.ru'):
            self.assertFalse(registrar.is_reg(host))
        for subject in ('Домен sample.test продлён', 'Услуга хостинга успешно продлена',
                        'Автопродление услуги отключено', 'Не удалось продлить домен',
                        'Истекает срок регистрации домена', 'Оплачено продление SSL-сертификата'):
            with self.subTest(subject=subject):
                self.assertTrue(registrar.candidate(subject))
        for subject in ('Акция на продление домена', 'Продлите хостинг со скидкой',
                        'Пароль для доступа к хостингу', 'Код для подтверждения продления',
                        'Re: Ваш домен продлён', 'Платёж поступил', 'Пополнили баланс'):
            with self.subTest(subject=subject):
                self.assertFalse(registrar.candidate(subject))

    def test_renewal_is_not_a_payment_or_an_automatic_charge(self):
        data = analyze(notice('Регистрация домена sample.test продлена на год',
                              'Срок действия до 04.03.2027. Баланс: 7 000 ₽.'))
        plan, = data['subscriptions']
        self.assertEqual((plan['title'],plan['plan_name']), ('REG.RU', 'Домен'))
        self.assertEqual((plan['cycle'],plan['access_until']), ('year','2027-03-04'))
        self.assertEqual((plan['status'],plan['next_date']), ('possible',''))
        self.assertEqual(len(plan['renewals']),1)
        self.assertIsNone(plan['renewals'][0]['amount'])
        self.assertFalse(data['operations'])
        self.assertNotIn('sample.test',json.dumps(data,ensure_ascii=False))

    def test_different_customers_and_services_do_not_collapse(self):
        data = analyze(
            notice('Домен alpha.test продлён', 'Списано 900 ₽.'),
            notice('Домен beta.test продлён', 'Списано 800 ₽.',mid='2'),
            notice('Хостинг для alpha.test продлён', 'Списано 600 ₽.',mid='3'),
            notice('Домен ALPHA.TEST продлён','Списано 700 ₽.',mid='4',day='2025-03-04'))
        plans = data['subscriptions']
        self.assertEqual(len(plans),3)
        self.assertEqual(len({p['id'] for p in plans}),3)
        self.assertEqual(len({p['plan_name'] for p in plans}),3)
        self.assertEqual(sorted(p['amount'] for p in plans),[60000,80000,90000])
        renewed, = [p for p in plans if len(p['renewals'])==2]
        self.assertEqual([x['amount'] for x in renewed['renewals']],[70000,90000])
        self.assertNotIn('.test',json.dumps(data,ensure_ascii=False).lower())

    def test_explicit_upcoming_charge_not_counted_as_a_purchase(self):
        data = analyze(notice('Автопродление домена sample.test включено',
                              'Дата списания: 18.03.2026. Стоимость продления: 1 199,50 ₽.'))
        plan, = data['subscriptions']
        self.assertEqual((plan['status'],plan['next_date']),('active','2026-03-18'))
        self.assertEqual((plan['renewal_amount'],plan['renewal_currency']),(119950,'RUB'))
        self.assertEqual(plan['amount'],119950)
        self.assertFalse(plan['renewals'] or plan['next_estimated'] or data['operations'])

    def test_cancellation_keeps_history_and_retires_the_charge(self):
        rows = [notice('Домен sample.test продлён','Оплачено 990 ₽.'),
                notice('Автопродление домена sample.test включено','Спишем 18.03.2026.',mid='2',day='2026-03-05'),
                notice('Автопродление домена sample.test отключено',mid='3',day='2026-03-06')]
        report = analyze(*rows)
        plan, = report['subscriptions']
        self.assertEqual(plan['status'],'cancelled')
        self.assertFalse(plan['next_date'])
        self.assertEqual(len(plan['renewals']),1)
        self.assertEqual(analyze(*reversed(rows))['subscriptions'],report['subscriptions'])
        self.assertEqual(registrar.enhance(report, rows)['subscriptions'],[plan])

    def test_rejected_offers_and_failures_are_not_renewals(self):
        for subject in ('Продлите домен sample.test за 990 ₽', 'Подарок за продление хостинга',
                        'Оформите автопродление домена за 700 ₽', 'Домен sample.test не продлён',
                        'Не удалось продлить услугу хостинга', 'Код подтверждения продления домена',
                        'Домен sample.test будет продлён за 700 ₽',
                        'Счёт на оплату продления домена sample.test на 500 ₽'):
            with self.subTest(subject=subject):
                report = analyze(notice(subject))
                self.assertFalse(any(p['renewals'] or p['next_date'] for p in report['subscriptions']))
                self.assertFalse(any(o['status']=='confirmed' for o in report['operations']))

    def test_silence_outside_period_and_for_untrusted_sources(self):
        for kwargs in (dict(sent=True),dict(medical=True),dict(sender='noreply@reg.ru.example'),
                       dict(day='2026-05-01')):
            with self.subTest(**kwargs):
                self.assertFalse(analyze(notice('Домен alpha.test продлён', **kwargs))['subscriptions'])

    def test_receipt_requires_known_operator_and_merchant(self):
        subject = 'Кассовый чек от ООО «Рег.ру. Домены Хостинг»'
        self.assertTrue(registrar.receipt_candidate('notify.ofd.ru',subject))
        self.assertFalse(registrar.receipt_candidate('ofd.ru.invalid',subject))
        self.assertFalse(registrar.receipt_candidate('ofd.ru','Чек из магазина. Получатель user@reg.ru'))
        for seller in ('Кассовый чек от ООО «РЕГ.РУ. Домены и Хостинг»',
                       'Чек от ООО «Регистратор доменных имён РЕГ.РУ»'):
            with self.subTest(seller=seller):
                receipt = notice(seller,'Продление регистрации домена demo.test на 1 год. Итого 1 199 ₽.',
                                 sender='cash@ofd.ru')
                data = analyze(receipt)
                plan, = data['subscriptions']
                op, = data['operations']
                self.assertEqual((plan['plan_name'],plan['amount'],plan['cycle']), ('Домен',119900,'year'))
                self.assertEqual((op['title'],op['amount']), ('REG.RU',119900))
                self.assertFalse(plan['next_date'])
        for sender in ('cash@ofd.ru.invalid','info@another.test'):
            self.assertFalse(analyze(notice(subject,'Продление хостинга. Итого 1 199 ₽.',
                                            sender=sender))['subscriptions'])

    def test_first_registration_or_deposit_does_not_count_as_a_renewal(self):
        for text in ('Регистрация домена demo.test на 1 год.', 'Пополнение баланса.',
                     'Регистрация домена demo.test на год. Услуга автопродления доступна.'):
            with self.subTest(text=text):
                row = notice('Кассовый чек от ООО «Рег.ру. Домены Хостинг»',
                             text + ' Итого 590 ₽.',sender='cash@taxcom.ru')
                report = analyze(row)
                self.assertFalse(report['subscriptions'])
                self.assertEqual(report['operations'][0]['amount'],59000)

    def test_resource_number_is_private_and_not_confused_with_order_number(self):
        rows = [notice('Хостинг тариф REG-3 #441177 продлён на месяц'),
                notice('Срок действия услуги Хостинг тариф REG-3 #441177',
                       'Срок действия услуги истекает 16.03.2026.',mid='2',day='2026-03-05'),
                notice('Заказ # 181818', 'Услуга Хостинг тариф REG-3 #662255 продлена.',mid='3')]
        for row in rows:
            self.assertTrue(registrar.candidate(row['subject']))
        report = analyze(*rows)
        self.assertEqual(len(report['subscriptions']),2)
        plan, = [p for p in report['subscriptions'] if len(p['sources'])==2]
        self.assertEqual(plan['access_until'],'2026-03-16')
        self.assertFalse(plan['next_date'])
        self.assertNotRegex(json.dumps(report),r'441177|662255|181818')

    def test_scheduled_amount_never_proves_a_charge(self):
        data = analyze(notice('Автопродление услуги Хостинг тариф REG-2 #42111',
                              'Сумма платежа: 450 ₽. Дата списания: 20.03.2026.'))
        plan, = data['subscriptions']
        self.assertEqual((plan['status'],plan['amount']),('active',45000))
        self.assertFalse(plan['renewals'])
        self.assertFalse(any(o['status']=='confirmed' for o in data['operations']))

    def test_renewal_and_optional_future_offer_are_separate(self):
        data = analyze(notice('Домен demo.test продлён',
                              'Автопродление через год будет стоить 799 ₽.'))
        plan, = data['subscriptions']
        self.assertFalse(plan['renewals'][0]['amount'])
        self.assertFalse(plan['amount'] or plan['next_date'])

    def test_conditionals_and_expiry_are_not_payments(self):
        for subject in ('Если домен demo.test будет продлён', 'Если автопродление включено',
                        'Автопродление домена demo.test не включено',
                        'Автопродление домена demo.test будет отключено'):
            with self.subTest(subject=subject):
                report = analyze(notice(subject))
                self.assertFalse(report['subscriptions'])
        plan, = analyze(notice('Истекает срок регистрации домена demo.test 21 марта 2026 г.'))['subscriptions']
        self.assertEqual(plan['access_until'],'2026-03-21')
        self.assertFalse(plan['renewals'] or plan['next_date'] or plan['amount'])

    def test_conflicting_notices_do_not_force_an_automatic_renewal(self):
        rows = [notice('Автопродление домена demo.test включено','Дата списания: 16.03.2026.'),
                notice('Автопродление домена demo.test отключено',mid='2')]
        plan, = analyze(*rows)['subscriptions']
        self.assertEqual(plan['status'],'review')
        self.assertFalse(plan['next_date'])
        plan, = analyze(notice('Домены a.test и b.test продлены', 'Списано 100 ₽.'))['subscriptions']
        self.assertEqual(plan['status'],'review')
        self.assertFalse(plan['renewals'] or plan['amount'])

    def test_unknown_service_has_no_inferred_cadence_or_public_identifier(self):
        plan, = analyze(notice('Услуга № 123456 продлена',day='2022-03-04'))['subscriptions']
        self.assertTrue(plan['history_only'])
        self.assertFalse(plan['cycle'] or plan['next_date'])
        self.assertNotIn('123456',json.dumps(plan))

    def test_end_to_end_shortlist_and_receipt(self):
        subject = 'Кассовый чек от ООО «Рег.ру. Домены Хостинг»'
        receipt = notice(subject,'Наименование услуги: Продление хостинга demo.test на 1 год. Итого 1 199 ₽.',
                         sender='cash@checkkontur.ru',is_read=True,mid='77777')
        unread = notice(subject,sender='cash@checkkontur.ru',is_read=False,mid='88888')
        offer = notice('Продлите домен со скидкой',is_read=True,mid='99999')
        self.assertEqual(mailbox.category(receipt),'subs')
        self.assertEqual(mailbox.shortlist([unread,receipt,offer],10),[receipt])
        messages = [receipt,unread,offer]
        data = insights.decorate(engine.report(messages,today='2026-03-10'),messages,link=True)
        plan, = data['subscriptions']
        self.assertEqual((plan['plan_name'],plan['amount'],plan['cycle']), ('Хостинг',119900,'year'))
        self.assertNotIn('demo.test',json.dumps(data))
        self.assertEqual(data['mailLinks'][plan['sources'][0]],'77777')

    def test_ordinary_receipt_and_domain_are_not_mixed(self):
        messages = [notice('Хостинг тариф REG-3 #441177 продлён на месяц'),
                    notice('Кассовый чек','Подписка Яндекс Плюс продлена. Списано 399 ₽.',
                           sender='cash@ofd.ru',mid='2')]
        report = analyze(*messages)
        self.assertEqual({p['title'] for p in report['subscriptions']},{'REG.RU','Яндекс Плюс'})
        op, = report['operations']
        self.assertEqual((op['title'],op['amount']),('Яндекс Плюс',39900))

    def test_generic_checkout_does_not_confirm_a_payment(self):
        for subject in ('Заказ # 112233. Регистрация домена demo.test на год',
                        'Оплата по счёту # 445566','Хостинг тариф REG-2 #901901',
                        'Срок действия услуги Хостинг тариф REG-2 #901901'):
            with self.subTest(subject=subject):
                row = notice(subject)
                self.assertEqual(mailbox.category(row),'subs')
                self.assertFalse(analyze(row)['subscriptions'])

    def test_expired_hosting_and_suspension_are_history_even_with_renew_button(self):
        resource = '«VIP-хостинг (тариф REG.Host-2) hidden-site»'
        letters = [
            notice(f'Ваш {resource} закончится через 3 дня! Продлите!',
                   f'Продлите хостинг на год. Срок действия услуги хостинга {resource} 07.03.2026. Продлите!'),
            notice(f'Срок действия услуги {resource} истёк! Продлите хостинг!',
                   f'Продлите хостинг на год! Срок действия услуги хостинга {resource} 07.03.2026.',
                   mid='2',day='2026-03-07'),
            notice(f'Услуга {resource} приостановлена',
                   'Услуга хостинга приостановлена. Продлите хостинг на год. '
                   'Подключите автопродление, чтобы не пропустить срок.',mid='3',day='2026-03-08')]
        for letter in letters:
            self.assertEqual(mailbox.category(letter),'subs')
        data = analyze(*letters)
        plan, = data['subscriptions']
        self.assertNotIn('hidden-site',json.dumps(data))
        self.assertEqual(len(plan['sources']),3)
        self.assertTrue(plan['history_only'])
        self.assertIn('приостанов',plan['reason'].lower())
        self.assertEqual(plan['access_until'],'2026-03-07')
        self.assertFalse(plan['renewals'] or plan['next_date'] or plan['amount'] or plan['cycle'])
        self.assertFalse(data['operations'])
        bare = [{**letter,'text':''} for letter in letters[:2]]
        old, = analyze(*bare)['subscriptions']
        self.assertTrue(old['history_only'])
        self.assertIn('истёк',old['reason'].lower())
        self.assertFalse(old['access_until'] or old['renewals'])

    def test_tariff_and_resource_both_matter(self):
        rows = [notice(f'Срок действия услуги «Веб-хостинг (тариф {rate}) {login}» истёк',mid=str(i))
                for i,(rate,login) in enumerate([('REG.Host-1','mailbox-a'),('REG.Host-2','mailbox-a'),
                                                  ('REG.Host-1','mailbox-b')])]
        plans = analyze(*rows)['subscriptions']
        self.assertEqual(len(plans),3)
        self.assertNotIn('mailbox-',json.dumps(plans))

    def test_renew_button_in_body_does_not_hide_status_or_create_a_payment(self):
        label = 'Веб-хостинг (тариф REG.Host-1) demo.test'
        past = notice(f'Срок действия услуги «{label}» истёк!', 'Продлите хостинг на год за 650 ₽.')
        suspended = notice(f'Услуга «{label}» временно недоступна',
                           'Услуга хостинга приостановлена. Продлите сейчас на месяц за 90 ₽.',mid='2')
        for letter in (past,suspended):
            report = analyze(letter)
            plan, = report['subscriptions']
            self.assertTrue(plan['history_only'])
            self.assertFalse(plan['next_date'] or plan['renewals'] or plan.get('renewal_amount'))
            self.assertFalse(report['operations'])
        offer = notice('Продлите хостинг (тариф REG.Host-1) со скидкой', 'Получите бонус за год!')
        self.assertFalse(registrar.candidate(offer['subject']))
        self.assertFalse(analyze(offer)['subscriptions'])

    def test_operator_bonus_after_seller_does_not_hide_check_and_advance_is_not_renewal(self):
        for subject in ('Чек ООО "Рег.Ру Домены Хостинг" и подарок 🎉',
                        'Кассовый чек от ООО "Рег.РУ Домены Хостинг" + 🎁 скидка'):
            receipt = notice(subject,'Аванс за услуги. Продление хостинга. Итого 400 ₽.',
                             sender='fiscal@checkkontur.ru')
            self.assertTrue(registrar.receipt_candidate('checkkontur.ru',subject))
            self.assertEqual(mailbox.category(receipt),'subs')
            self.assertFalse(analyze(receipt)['subscriptions'])

    def test_old_unnamed_notices_are_one_history_per_service_not_sixty_subscriptions(self):
        messages = [
            notice('Не удалось продлить услугу хостинга',mid=str(i),
                   day=f'202{1+i//24}-{1+i%12:02d}-12')
            for i in range(64)]
        messages.append(notice('Не удалось продлить домен',mid='other',day='2023-02-01'))
        data = analyze(*messages)
        self.assertEqual(len(data['subscriptions']),2)
        group, = [p for p in data['subscriptions'] if len(p['sources'])>1]
        self.assertEqual(len(group['sources']),64)
        self.assertIn('Хостинг',group['plan_name'])
        self.assertIn('уведомлен',group['plan_name'].lower())
        self.assertTrue(all(x['history_only'] and x['status']=='possible' for x in data['subscriptions']))
        self.assertFalse(group['renewals'] or group['confirmations'] or group['next_date'] or group['amount'])
        self.assertEqual(data['subscriptions'],analyze(*reversed(messages))['subscriptions'])

    def test_separate_paid_resources_and_recent_errors_are_not_absorbed_in_history(self):
        data = analyze(notice('Не удалось продлить домен',day='2020-03-01'),
                       notice('Не удалось продлить домен',mid='2',day='2026-03-08'),
                       notice('Домен alice.test продлён','Списано 800 ₽.',mid='3',day='2020-03-01'),
                       notice('Домен bob.test продлён','Списано 900 ₽.',mid='4',day='2020-03-01'),
                       notice('Не удалось продлить домен alice.test',mid='5',day='2021-03-01'))
        plans = data['subscriptions']
        self.assertEqual(len(plans),4)
        recent, = [p for p in plans if not p['history_only']]
        self.assertEqual((recent['status'],len(recent['sources'])),('review',1))
        paid = [p for p in plans if p['renewals']]
        self.assertEqual(sorted(p['renewals'][0]['amount'] for p in paid),[80000,90000])
        self.assertEqual(sorted(len(p['sources']) for p in paid),[1,2])

    def test_unnamed_confirmations_are_not_conflated_with_failed_attempts(self):
        rows = [notice('Хостинг продлён','Списано 195 ₽.',day='2021-03-04'),
                notice('Хостинг продлён','Списано 400 ₽.',day='2022-03-04',mid='2'),
                notice('Не удалось продлить хостинг',day='2021-03-04',mid='3')]
        plans = analyze(*rows)['subscriptions']
        self.assertEqual(len(plans),3)
        self.assertEqual(sorted(p['amount'] for p in plans if p['renewals']),[19500,40000])

    def test_expired_vds_and_other_service_are_separate_from_hosting(self):
        messages = []
        for label in ('VDS','услугу'):
            for idx in range(24):
                tail = ' Действует до 20.12.2018.' if idx>=18 else ''
                messages.append(notice(f'Не удалось продлить {label}', 'Автопродление.' + tail,
                                       mid=str(len(messages)),day=f'2018-11-{1+idx:02d}'))
            messages.append(notice(f'Продлили {label}',mid=str(len(messages)),day='2018-10-12'))
        for idx in range(9):
            messages.append(notice('Хостинг тариф REG-3 #441177 не продлён',
                                   mid=str(len(messages)), day=f'2017-11-0{1+idx}'))
        for idx in range(6):
            messages.append(notice('Не удалось продлить домен и хостинг',
                                   mid=str(len(messages)),day=f'2017-03-0{1+idx}'))
        plans = analyze(*messages)['subscriptions']
        self.assertEqual(sorted(len(p['sources']) for p in plans),[1,1,6,9,24,24])
        self.assertEqual(sum(len(p['renewals']) for p in plans),2)
        self.assertTrue(all(p['history_only'] and p['status']=='possible' for p in plans))
        self.assertFalse(any(p['amount'] or p['next_date'] or p['access_until'] for p in plans))

    def test_unexpired_term_must_not_be_archived_for_age_alone(self):
        row = notice('Автопродление домена включено','Дата списания: 18.03.2026.',day='2025-02-01')
        plan, = analyze(row)['subscriptions']
        self.assertEqual((plan['next_date'],plan['status']),('2026-03-18','active'))
        self.assertFalse(plan['history_only'])
