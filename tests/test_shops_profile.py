"""Классификация сервисов по домену. Только синтетические сообщения."""
import unittest

from mail_lens.profile import MailProfile, _BRANDS, _classify


def directory(*hosts):
    profile = MailProfile('2026-01-31')
    for domain in hosts:
        profile.add(dict(date='2026-01-15', sender=f'news@{domain}', subject='Новости'))
    return {entry['title']: (entry['category'], entry['count'])
            for entry in profile.year_activity().get('services', [])}


class ShopsProfileTests(unittest.TestCase):
    def test_marketplace_aliases_and_registrar(self):
        self.assertEqual(directory('WB.ru', 'shop.wildberries.ru', 'mail.wildberries.kz',
                                   'avito.ru', 'notify.avito.com', 'bill.reg.ru'), {
            'Wildberries': ('Покупки', 3),
            'Авито': ('Покупки', 2),
            'REG.RU': ('Работа и учёба', 1),
        })

    def test_chains_do_not_inherit_mail_from_parent_company(self):
        self.assertEqual(directory('x5.ru', 'news.x5.ru', 'x5club.ru', 'yandex.ru',
                                   '5ka.ru', 'mail.perekrestok.ru', 'vprok.ru',
                                   'chizhik.club', 'paket.x5.ru'), {
            'Пятёрочка': ('Еда', 1),
            'Перекрёсток': ('Еда', 1),
            'Впрок': ('Еда', 1),
            'Чижик': ('Еда', 1),
            'Пакет от X5': ('Еда', 1),
        })

    def test_grocery_delivery_and_specialized_hosts(self):
        self.assertEqual(directory('mail.lavka.yandex.ru', 'lavka.yandex.com', 'eda.yandex.ru',
                                   'notify.samokat.ru', 'sbermarket.ru', 'kuper.ru',
                                   'fresh.ozon.ru', 'ozon.ru', 'magnit.ru', 'mm.ru',
                                   'lenta.com', 'lenta.ru'), {
            'Яндекс Лавка': ('Еда', 2),
            'Яндекс Еда': ('Еда', 1),
            'Самокат': ('Еда', 1),
            'Купер': ('Еда', 2),
            'Ozon fresh': ('Еда', 1),
            'Ozon': ('Покупки', 1),
            'Магнит': ('Еда', 1),
            'Магнит Маркет': ('Покупки', 1),
            'Лента': ('Еда', 1),
        })

    def test_grocery_and_wine_shops(self):
        for title, domain in (
            ('АШАН', 'auchan.ru'), ('Дикси', 'dixy.ru'), ('Глобус', 'globus.ru'),
            ('О’КЕЙ', 'okeydostavka.ru'), ('SPAR', 'myspar.ru'), ('Утконос', 'utkonos.ru'),
            ('SimpleWine', 'simplewine.ru'), ('Красное&Белое', 'krasnoeibeloe.ru'),
            ('Ароматный Мир', 'amwine.ru'), ('ВинЛаб', 'winelab.ru'),
            ('Бристоль', 'bristol.ru'), ('WineStyle', 'winestyle.ru'), ('LUDING', 'luding.ru'),
        ):
            with self.subTest(domain=domain):
                self.assertEqual(directory(domain, 'notify.' + domain), {title: ('Еда', 2)})

    def test_names_and_partial_domains_are_insufficient(self):
        profile = MailProfile('2026-01-31')
        for sender in ('Авито <mail@avito.ru.example>', 'news@notwildberries.ru',
                       'news@wb.ru.example', 'news@simplewine.ru.example', 'news@fake-reg.ru',
                       'news@lavka.yandex.ru.example', 'perekrestok@x5.ru', 'samokat@example.org'):
            profile.add(dict(date='2026-01-15', sender=sender, subject='Заказ SimpleWine'))
        self.assertNotIn('services', profile.year_activity())

    def test_each_domain_and_title_has_one_owner(self):
        names, domains = set(), set()
        for category, brands in _BRANDS.items():
            for name, aliases in brands.items():
                self.assertNotIn(name, names)
                names.add(name)
                hosts = aliases.split()
                for domain in hosts:
                    self.assertNotIn(domain, domains)
                    domains.add(domain)
                    for host in (domain, 'news.' + domain):
                        self.assertEqual(_classify(host, 'info'), (name, hosts[0], category), host)
