"""Синтетические письма. Домены соответствуют публичным сервисам."""
from collections import Counter
import unittest

from mail_lens import culture, engine, shows


def letter(host, subject='Ваши электронные билеты', body='', *, name='tickets', uid='one', **other):
    return dict(id=uid, date='2026-03-01', sender=f'{name}@{host}', subject=subject, text=body, **other)


def events(*rows):
    data = shows.enhance(engine.report(list(rows), today='2026-12-01'), rows)
    return [e for e in data['events'] if e['kind'] in shows._KINDS]


class RegionalTickets(unittest.TestCase):
    def test_registered_hosts_match_only_on_dns_boundaries(self):
        names = Counter(h for domains in culture.CULTURE_BRANDS.values() for h in domains.split())
        self.assertTrue(all(n == 1 for n in names.values()))
        for host, name in culture.DOMAINS.items():
            with self.subTest(host=host):
                self.assertEqual(culture.provider('orders.' + host.upper())[0], name)
                self.assertEqual(culture.provider(host + '.invalid'), ('', ''))
                self.assertRegex(host, r'^[a-z0-9.-]+\.[a-z]+$')
        self.assertEqual(culture.provider('tickets.prim.mariinsky.ru')[0], 'Приморская сцена Мариинского театра')
        self.assertFalse(culture.provider('notkinomax.ru')[0])

    def test_provider_is_a_fallback_and_not_an_event_location(self):
        for host, category in [
            ('novat.nsk.ru', 'Театр'), ('tickets.uralopera.ru', 'Театр'),
            ('permopera.ru', 'Театр'), ('prim.mariinsky.ru', 'Театр'),
            ('karofilm.ru', 'Кино'), ('cinema5.ru', 'Кино'), ('kinomax.ru', 'Кино'),
            ('tickets.tretyakovgallery.ru', 'Выставки'), ('kazan-kremlin.ru', 'Выставки'),
            ('world-ocean.ru', 'Выставки'), ('phil-nsk.ru', 'Концерты'),
            ('sputnik8.com', 'Экскурсии'), ('tripster.ru', 'Экскурсии'),
            ('sochipark.ru', 'Парки развлечений'), ('moskvarium.ru', 'Развлечения'),
        ]:
            with self.subTest(host=host):
                show, = events(letter(host, body='Событие: По течению\nНачало: 25.06.2026 10:00'))
                self.assertEqual(show['show_kind'], category)
                self.assertEqual(show['provider'], culture.provider(host)[0])
                self.assertEqual(show['city'], '')
                self.assertEqual(show['status'], 'planned')
                self.assertNotIn('visited', show)

    def test_name_and_explicit_location_have_priority_over_sender(self):
        show, = events(letter('krasopera.ru', body='Выставка: Балет на бумаге\n'
                              'Дата посещения: 17.04.2026\nГород: Хабаровск\nМесто проведения: Большой театр'))
        self.assertEqual((show['city'],show['venue'],show['show_kind']),('Хабаровск','Большой театр','Выставки'))
        show, = events(letter('tickets.mariinsky.ru', body='Концерт: Весенний хор\n'
                             'Начало: 16.06.2026 20:30\nПлощадка: Приморская сцена Мариинского театра'))
        self.assertEqual((show['city'], show['show_kind']), ('Владивосток', 'Концерты'))
        show, = events(letter('kassir.ru', body='Спектакль: Мост над рекой\n'
                             'Место проведения: НОВАТ\nДата спектакля: 14.06.2026 14:30'))
        self.assertEqual(show['city'],'Новосибирск')

    def test_unknown_region_can_be_explicitly_named(self):
        show, = events(letter('boxoffice.example', 'Электронный билет на спектакль',
                              'Постановка: Три маяка\nГород: Малый Мыс\nДата: 19.05.2026'))
        self.assertEqual((show['city'], show['show_kind']), ('Малый Мыс', 'Театр'))
        for town in ('Великий Новгород','Оренбург','Иркутск','Владивосток','Ростов-на-Дону','Псков'):
            with self.subTest(town=town):
                show, = events(letter('quicktickets.ru',body='Концерт: Первый снег\n'
                                    f'Площадка: Луч, {town}, ул. Зелёная, 5\nНачало: 19.05.2026 18:45'))
                self.assertEqual((show['city'],show['venue']), (town,'Луч'))

    def test_cinema_table_cells_are_not_events(self):
        show, = events(letter('kinomax.ru','Ваш заказ № 77991 оплачен',
            '<div>Название фильма</div><div>Зов маяка</div><div>Кинотеатр</div><div>Луч</div>'
            '<div>Адрес</div><div>Воронеж, улица Парусная, 15</div><div>Дата сеанса</div>'
            '<div>05.05.2026</div><div>Время начала</div><div>19:30</div><div>Кол-во билетов: 2</div>'
            '<div>Ближайшие премьеры</div><div>Фильм: Забытый путь</div>'))
        self.assertEqual((show['title'], show['city'], show['venue']), ('Зов маяка', 'Воронеж', 'Луч'))
        self.assertEqual((show['date'], show['time'], show['ticket_count']), ('2026-05-05','19:30',2))

    def test_exact_regional_venue_beats_aggregator_location(self):
        for place, expected in [('Иркутский академический драматический театр имени Н. П. Охлопкова','Иркутск'),
                                ('Тульский кремль','Тула'), ('Воронежская филармония','Воронеж')]:
            with self.subTest(place=place):
                show, = events(letter('kassir.ru',body=f'Событие: Утро\nПлощадка: {place}\nНачало: 28.04.2026 14:30'))
                self.assertEqual(show['city'],expected)

    def test_excursion_meeting_point_and_order_date(self):
        show, = events(letter('experience.tripster.ru','Ваша экскурсия подтверждена',
            'Экскурсионная программа: Дорога на мыс\nМесто встречи: Причал\n'
            'Город: Махачкала\nДата покупки: 01.03.2026 12:00\nДата экскурсии: 27 марта 2026\nВремя: 15:40'))
        self.assertEqual((show['kind'], show['date'], show['time'], show['venue']),
                         ('excursion','2026-03-27','15:40','Причал'))

    def test_uncertain_ticket_does_not_invent_a_date_or_same_named_hall(self):
        show, = events(letter('intickets.ru',body='Событие: Северный свет\nПлощадка: Манеж\n'
                             'Срок действия билетов до 30.07.2026 23:59\nДата покупки: 01.03.2026 10:11'))
        self.assertEqual((show['status'],show['date'],show['time'],show['city']), ('review','','',''))

    def test_multiple_performances_at_different_venues_are_not_merged(self):
        def ticket(place):
            return letter('qtickets.ru', body=f'Спектакль: Дождь\nПлощадка: {place}\nНачало: 30.05.2026 18:30', uid=place)
        self.assertEqual(len(events(ticket('Первый зал'),ticket('Второй зал'))), 2)

    def test_refund_across_aliases_removes_only_the_related_ticket(self):
        first = letter('news.ticketscloud.com','Ваши билеты. Заказ № 87654','Концерт: Море\nНачало: 25.06.2026 12:00')
        other = letter('redkassa.ru', first['subject'],'Концерт: Ветер\nНачало: 25.06.2026 12:00',uid='second')
        refund = letter('ticketscloud.org','Заказ № 87654 отменён',uid='refund')
        kept, = events(first, other, refund)
        self.assertEqual(kept['title'], 'Ветер')
        refund.update(subject='Ваши билеты. Заказ № 87654',text='Ваш заказ отменён')
        self.assertFalse(events(first,refund))

    def test_non_ticket_messages_are_not_counted(self):
        for row in [
            letter('kinomax.ru','Ваши билеты', 'Оплатите заказ до 05.05.2026 14:00\nФильм: Маяк'),
            letter('timepad.ru','Регистрация подтверждена', 'Ваш аккаунт создан'),
            letter('kinopoisk.ru','Вы купили фильм «Путь»'),
            letter('kassir.ru','Ваши билеты','Подборка лучших спектаклей\nСпектакль: Волны'),
            letter('bolshoi.ru','Ваши билеты со скидкой'),
            letter('redkassa.ru','Ваши билеты','Концерт отменён\nКонцерт: Весна'),
            letter('cinema5.ru','Ваши билеты на фильм', name='promo'),
            letter('garage.example','Ваши билеты на спектакль',name='friend'),
            letter('kinomax.ru','Ваши билеты в кино',name='friend'),
            letter('kinomax.ru.example','Ваши билеты в кино'),
            letter('gmail.com','Ваши билеты на концерт'),
            letter('tickets.kinomax.ru','Ваши билеты','Справка из клиники'),
            letter('kassir.ru','Ваши билеты','Результаты анализов',medical=True),
            letter('afisha.yandex.ru','Fwd: Ваши билеты на концерт'),
            letter('kassir.ru','Ваши билеты',sent=True),
            letter('rzd.ru','Ваш электронный билет на поезд'),
        ]:
            with self.subTest(row=row['subject']):
                self.assertFalse(events(row))
