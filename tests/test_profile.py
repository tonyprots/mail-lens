"""Контракт истории ящика. Проверки используют только вымышленные строки."""
from datetime import date, timedelta
import json
import unittest

from mail_lens.profile import MailProfile, service_domain


TODAY = '2026-12-13'


class ServiceDomainTests(unittest.TestCase):
    def test_only_the_service_domain_can_be_used_as_a_label(self):
        row = dict(subject='Ваш заказ доставлен',sender='Имя <orders@notice.store.example.co.uk>')
        self.assertEqual(service_domain(row),'example.co.uk')
        for sender in ('security@new-shop.example', 'promo@shop.example', 'orders@fixture.gmail.com',
                       'orders@shop.gmail.com.example', 'orders@fixture.ozon.ru', 'friend@shop.example',
                       'orders@a..example', 'orders@a_b.example', 'orders@-store.example',
                       'orders@'+'a'*34+'.example'):
            with self.subTest(sender=sender):
                self.assertFalse(service_domain(dict(row,sender=sender)))
        for patch in (dict(private=True),dict(text='Verification code 412312'),
                      dict(text='Результаты анализов'),dict(subject='Заказ доставлен. Код получения 3212'),
                      dict(subject=' Re : Ваш заказ доставлен'),dict(subject='Скидка. Ваш заказ доставлен')):
            with self.subTest(patch=patch):
                self.assertFalse(service_domain(dict(row,**patch)))


def letter(day=TODAY, sender='news@shop.example', subject='Дайджест недели', **fields):
    return {'date': day, 'sender': sender, 'subject': subject, **fields}


def build(rows):
    profile = MailProfile(TODAY)
    for row, sent in rows:
        profile.add(row, sent=sent)
    return profile


class CalendarTests(unittest.TestCase):
    def test_calendar_keeps_previous_leap_year_across_batches(self):
        profile, more = MailProfile('2029-01-05'), MailProfile('2029-01-05')
        profile.add(letter('2028-02-29', 'fixture@ozon.ru'))
        more.add(letter('2028-12-31', 'fixture@ozon.ru'))
        more.add(letter('2029-01-02', 'fixture@rzd.ru'))
        more.add(letter('2027-12-31', 'fixture@rzd.ru'))
        data = profile.merge(more).result()
        previous = data['previousActivity']
        self.assertEqual(previous['year'], '2028')
        self.assertEqual(len(previous['daily']), 366)
        self.assertEqual([i for i,n in enumerate(previous['daily']) if n], [59, 365])
        self.assertEqual(previous['senders'], [{'name': 'Ozon', 'count': 2}])
        self.assertEqual(data['yearActivity']['daily'], [0, 1, 0, 0, 0])

    def test_similar_names_in_different_industries_do_not_merge(self):
        profile = build([(letter(sender='info@biletix.'+domain),False) for domain in ('ru','com')])
        self.assertEqual({(s['title'],s['category'],s['count']) for s in profile.year_activity()['services']},
                         {('Biletix','Поездки',1),('Biletix.com','Досуг',1)})

    def test_calendar_year_is_aligned_to_january_not_the_rolling_window(self):
        p = MailProfile('2024-03-01')
        for day in ('2023-12-31','2024-01-01','2024-02-29','2024-02-29','2024-03-01','2024-03-02'):
            p.add(letter(day, sender='notice-fixture@ozon.ru'))
        p.add(letter('2024-03-01', sender='hello@ozon.ru'), sent=True)
        r = p.result()
        year = r['yearActivity']
        self.assertEqual(year['year'], '2024')
        self.assertEqual(year['daily'], [1] + [0]*58 + [2,1])
        self.assertEqual(sum(year['daily']), r['years'][-1]['received'])
        self.assertEqual(year['senders'], [dict(name='Ozon',count=4)])
        self.assertEqual(year['services'], [dict(title='Ozon',category='Покупки',count=4,
                                                 first='2024-01-01',last='2024-03-01')])
        self.assertEqual(sum(r['last90']), 5)

    def test_year_merges_service_aliases_and_excludes_people_unknowns_and_medical(self):
        a = MailProfile(TODAY)
        b = MailProfile(TODAY)
        a.add(letter('2026-01-01', sender='news@tinkoff.ru'))
        b.add(letter(sender='billing@tbank.ru'))
        b.add(letter(sender='notice-fixture@ozon.ru', medical=True))
        b.add(letter(sender='notice-fixture@ozon.ru', subject='Данные пациента'))
        b.add(letter(sender='name@googlemail.com'))
        b.add(letter(sender='news@private.example'))
        year = a.merge(b).result()['yearActivity']
        self.assertEqual(year['senders'], [dict(name='Т-Банк',count=2)])
        self.assertEqual(year['services'], [dict(title='Т-Банк',category='Деньги',count=2,
                                                 first='2026-01-01',last=TODAY)])
        b.add(letter(sender='news@tbank.ru'))
        self.assertEqual(a.year_activity(),year)
        self.assertEqual((len(year['daily']),year['daily'][0],year['daily'][-1]), (347,1,5))

    def test_year_top_five_is_stable_even_when_all_counts_are_equal(self):
        addresses = ['ozon.ru','github.com','rzd.ru','avito.ru','wb.ru','steamcommunity.com']
        rows = [(letter(sender=f'news@{domain}'), False) for domain in addresses]
        top = build(rows).result()['yearActivity']['senders']
        self.assertEqual(len(top), 5)
        self.assertEqual(top, build(reversed(rows)).result()['yearActivity']['senders'])
        self.assertEqual(MailProfile('2026-01-01').result()['yearActivity'],
                         dict(year='2026', daily=[0], senders=[]))

    def test_year_directory_is_complete_and_matches_first_five_even_when_main_directory_is_off(self):
        hosts = ['ozon.ru','github.com','rzd.ru','avito.ru','wb.ru','steamcommunity.com','tbank.ru']
        rows = [(letter(f'2026-01-0{i}',sender=f'news@{host}'),False)
                for i,host in enumerate(hosts,1)]
        rows.append((letter(sender='notify@wildberries.ru'),False))
        p = build(rows[:3]).merge(build(rows[3:]))
        out = p.result(directory_limit=0)
        self.assertEqual(out['services'],[])
        year = out['yearActivity']
        self.assertEqual(year,build(reversed(rows)).year_activity())
        services = year['services']
        self.assertEqual(len(services),len(hosts))
        self.assertEqual(services[0],dict(title='Wildberries',category='Покупки',count=2,
                                          first='2026-01-05',last=TODAY))
        self.assertEqual(services,sorted(services,key=lambda s:(-s['count'],s['title'])))
        self.assertEqual(year['senders'],[dict(name=s['title'],count=s['count']) for s in services[:5]])
        for service in services:
            self.assertEqual(set(service),{'title','category','count','first','last'})

    def test_no_year_directory_for_unidentified_or_sensitive_mail(self):
        p = MailProfile(TODAY)
        p.add(letter('2025-12-31',sender='notice-fixture@ozon.ru'))
        p.add(letter(sender='billing@tbank.ru'),sent=True)
        p.add(letter(sender='notice-fixture@ozon.ru',medical=True))
        p.add(letter(sender='notice-fixture@ozon.ru',text='Направление к кардиологу'))
        p.add(letter(sender='name@googlemail.com'))
        p.add(letter(sender='news@ozon.ru.private.example'))
        year = p.year_activity()
        self.assertNotIn('services',year)
        self.assertEqual(year['senders'],[])
        self.assertEqual(sum(year['daily']),4)

    def test_daily_counts_and_order_hints_survive_merge(self):
        a,b=MailProfile(TODAY),MailProfile(TODAY)
        a.add(letter('2026-12-13',subject='Заказ доставлен'))
        a.add(letter('2026-12-12',subject='Ваш заказ отменён'))
        b.add(letter('2026-12-13',subject='Распродажа'))
        b.add(letter('2026-12-13',subject='Заказ доставлен'),sent=True)
        b.add(letter('2024-12-13',subject='Заказ доставлен'))
        result=a.merge(b).result()
        self.assertEqual(len(result['last90']),90)
        self.assertEqual(result['last90'][-2:],[1,2])
        self.assertEqual(sum(result['last90']),result['recent'])
        self.assertEqual(result['services'][0]['confirmations'],2)
        self.assertEqual(result['services'][0]['last_use'],'2026-12-13')

    def test_sent_rows_do_not_enter_services_unread_or_weekdays(self):
        profile = build([
            (letter('2017-01-02', is_read=False), True),
            (letter('2024-02-29', is_read=True), False),
            (letter('2024-02-29', is_read=False), False),
            (letter('2026-12-13', is_read='false'), False),
            (letter('2026-01-02'), True),
        ])
        result = profile.result()
        self.assertEqual((result['first'],result['last']), ('2017-01-02', TODAY))
        self.assertEqual((result['first_received'],result['last_received']), ('2024-02-29',TODAY))
        self.assertEqual((result['first_sent'],result['last_sent']), ('2017-01-02','2026-01-02'))
        self.assertEqual((result['received'],result['sent']), (3,2))
        self.assertEqual(result['weekdays'], [0,0,0,2,0,0,1])
        self.assertEqual((result['read_known'],result['unread'],result['active_days']), (2,1,2))
        self.assertEqual(result['months'][1], {'month':'2024-02','received':2,'sent':0})
        self.assertEqual(result['years'][-1], {'year':'2026','received':1,'sent':1})
        self.assertEqual(result['list_messages'], 3)
        self.assertEqual(result['services'][0]['months'], 2)

    def test_incomplete_dates_and_outgoing_only(self):
        p = MailProfile(TODAY)
        for item in ({}, {'date':None}, {'date':'2024-02-30'}, letter('2027-01-01')):
            p.add(item)
        p.add({'date':'2026-11-05'}, sent=True)
        r = p.result()
        self.assertEqual(r['skipped'],4)
        self.assertEqual((r['received'],r['sent'],r['first_received'],r['last_sent']), (0,1,'','2026-11-05'))
        self.assertFalse(r['senders'])
        self.assertFalse(r['lists'])
        self.assertFalse(r['services'])
        self.assertEqual(MailProfile(TODAY).result()['first'],'')

    def test_rolling_periods_include_today_and_do_not_overlap(self):
        p = MailProfile(TODAY)
        for age in [0, 89, 90, 179, 180]:
            p.add(letter((date.fromisoformat(TODAY)-timedelta(days=age)).isoformat()))
        r = p.result()
        for result in [r,r['services'][0],r['lists'][0],r['senders'][0]]:
            self.assertEqual((result['recent'],result['previous']), (2,2))

    def test_merge_matches_full_pass_and_does_not_alias_an_input(self):
        one = [(letter('2025-11-29', is_read=True), False),
               (letter('2025-11-30', subject='Чек за покупку'), False)]
        two = [(letter('2026-12-01', is_read=False), False),
               (letter('2026-12-07'), True),
               (letter('2026-12-04',sender='sales@store.example'), False)]
        p, q = build(one), build(two)
        self.assertEqual(p.result()['list_count'],0)
        merged = p.merge(q)
        r = merged.result()
        self.assertEqual(r,build(list(reversed(one+two))).result())
        self.assertEqual(r['list_count'],1)
        self.assertEqual(r['lists'][0]['protected'],1)
        q.add(letter(sender='sales@store.example'))
        self.assertEqual(merged.result(),r)
        merged.add(letter(sender='sales@store.example'))
        self.assertEqual(r['list_count'],1)
        with self.assertRaises(ValueError):
            p.merge(MailProfile('2026-12-12'))
        with self.assertRaises(ValueError):
            p.merge(p)


class IdentityTests(unittest.TestCase):
    def test_medical_and_private_rows_count_without_names(self):
        p = MailProfile(TODAY)
        for addr in ('private-person@googlemail.com','alice@yandex.kz','clinician@clinic.example',
                     'not-an-address','personal@my-domain.example'):
            p.add(letter(sender=addr,subject='Встреча в пятницу',is_read=False))
        p.add(letter(sender='robot@shop.example',subject='Данные пациента'))
        p.add(letter(sender='notice-fixture@ozon.ru',text='Направление к кардиологу'))
        r = p.result()
        self.assertEqual((r['received'],r['sender_count'],r['unread']), (7,6,5))
        self.assertFalse(r['services'] or r['senders'] or r['lists'])
        text = json.dumps(r,ensure_ascii=False)
        for secret in ('@','gmail','clinic','my-domain','пятницу','пациента','кардиолог'):
            self.assertNotIn(secret,text)

    def test_spoofed_name_and_unrelated_domain_do_not_select_a_brand(self):
        p = MailProfile(TODAY)
        p.add(letter(sender='Яндекс Путешествия <news@travel.yandex.ru.other.example>'))
        p.add(letter(sender='Акция <news@fakeozon.ru>'))
        p.add(letter(sender='Кинопоиск <news@kinopoisk.ru.unrelated.example>'))
        cards = p.result()['services']
        self.assertTrue(cards)
        self.assertEqual({c['category'] for c in cards}, {'Другие сервисы'})
        self.assertFalse({'Яндекс Путешествия','Ozon','Кинопоиск'} & {c['title'] for c in cards})

    def test_brands_group_aliases_and_split_services(self):
        p = MailProfile(TODAY)
        for addr in ('<tickets@travel.yandex.ru>', 'agent@mailer.TRAVEL.yandex.ru',
                     'tickets@afisha.yandex.ru', 'notifications@tinkoff.ru',
                     'billing@tbank.ru', 'news@travel.tbank.ru'):
            p.add(letter(sender=addr))
        r = p.result()
        self.assertEqual(r['sender_count'],6)
        self.assertEqual(r['service_count'],4)
        by_title = {x['title']:x['count'] for x in r['services']}
        self.assertEqual(by_title,{'Яндекс Путешествия':2,'Яндекс Афиша':1,'Т-Банк':2,'Т-Путешествия':1})

    def test_latest_and_frequent_do_not_mean_the_same_thing(self):
        p = MailProfile(TODAY)
        p.add(letter('2026-11-30',sender='agent@travel.yandex.ru'))
        for day in range(1,8):
            p.add(letter(f'2020-06-0{day}', sender='news@market.yandex.ru'))
        r = p.result()
        self.assertEqual(r['services'][0]['title'],'Яндекс Маркет')
        self.assertEqual(r['latest_services'][0]['title'],'Яндекс Путешествия')
        self.assertEqual(r['services'][0]['recent'],0)

    def test_top_limit_never_changes_totals(self):
        p = MailProfile(TODAY)
        for i in range(140):
            for _ in range(2):
                p.add(letter(sender=f'news@store{i}.example'))
        r = p.result()
        for group in ('senders','services','lists'):
            self.assertEqual(len(r[group]),100)
        for group in ('latest_services','latest_lists'):
            self.assertEqual(len(r[group]),20)
        self.assertEqual((r['sender_count'],r['service_count'],r['list_count'],r['list_messages']), (140,140,140,280))

    def test_mask_and_protected_messages_are_scoped_by_real_address(self):
        p = MailProfile(TODAY)
        for i in range(10):
            p.add(letter(subject=f'Скидка {i+1}% на выходные', id='secret-key', text='секретный текст'))
        p.add(letter(subject='Чек по заказу № 94625. Промокод внутри'))
        p.add(letter(subject='Скидка сегодня',text='Одноразовый пароль 9824'))
        p.add(letter(sender='billing@shop.example',subject='Чек возврата'))
        r = p.result()
        self.assertEqual((r['sender_count'],r['service_count']), (2,1))
        stream = r['lists'][0]
        self.assertEqual((stream['count'],stream['templates'],stream['protected']), (10,1,2))
        text = json.dumps(r,ensure_ascii=False)
        for secret in ('@','секретный','выходные','9824','94625','secret-key'):
            self.assertNotIn(secret,text)

    def test_digest_and_offers_from_one_sender_do_not_mix(self):
        p = MailProfile(TODAY)
        for subject in ['Дайджест бюро за май','Дайджест бюро за июнь','Скидки на новые спектакли','Предложение на пятницу']:
            p.add(letter(subject=subject))
        r = p.result()
        self.assertEqual({g['kind'] for g in r['lists']},{'Акции','Дайджест'})
        self.assertEqual(r['list_messages'],4)


if __name__ == '__main__':
    unittest.main()
