"""Названия и жанры. Все события вымышлены."""
import unittest

from mail_lens import engine, shows


def parse(body):
    row=dict(id='one',subject='Ваш билет на мероприятие',sender='orders@afisha.yandex.ru',
             text=body,date='2026-03-01')
    return shows.enhance(engine.report([row],today='2026-12-13'),[row])['events']


class EventDetails(unittest.TestCase):
    def test_exact_festival_or_stage_name_can_refine_a_generic_ticket(self):
        for title in ('Кубок МЦ', 'Кубок MC', 'ЧСВ', 'Стрела', 'Ребатл'):
            with self.subTest(title=title):
                event,=parse(f'Событие: {title}\nЖанр: Концерт')
                self.assertEqual(event['show_kind'],'Рэп-баттлы')
        for title in ('Золотая стрела', 'Стрела времени'):
            self.assertEqual(shows.event_genre(title,'Концерты'),'Концерты')
        self.assertEqual(shows.event_genre('Стрела','Театр'),'Театр')

    def test_specialized_genres_have_priority_over_venue(self):
        for title,tag in [('Ярмарка молодого искусства','Ярмарки искусства'),
                          ('Фортепианная ночь','Классическая музыка'),
                          ('Бетховен и Моцарт','Классическая музыка'),
                          ('Перформанс теней','Перформансы')]:
            with self.subTest(title=title):
                event,=parse(f'Событие: {title}\nПлощадка: Театр огней')
                self.assertEqual(event['show_kind'],tag)

    def test_count_is_not_the_number_of_emails(self):
        event,=parse('Концерт: Хор\nБилет №1111\nБилет №2222\nБилет №1111\n'
                     'Похожие события\nБилет №3333')
        self.assertEqual(event['ticket_count'],2)
        self.assertEqual(shows.ticket_count('Количество билетов: 3 шт.'),3)
        self.assertEqual(shows.ticket_count('Вы приобрели 2 билета'),2)
        self.assertIsNone(shows.ticket_count('Количество билетов: 1\nБилет №1111\nБилет №2222'))
        self.assertIsNone(shows.ticket_count('Осталось 2 билета'))
        self.assertIsNone(shows.ticket_count('Ряд 12, место 3'))

    def test_ads_with_a_ticket_in_the_subject_are_not_orders(self):
        for body in ('Реклама\nКонцерт: Пение\nНачало: 13.05.2026 18:00',
                     'Купить билет\nВыставка: Весна\nНачало: 13.05.2026 18:00'):
            self.assertEqual(parse(body),[])

    def test_explicit_category_precedes_venue(self):
        labels={
            'парк аттракционов':'Парки развлечений',
            'камерный концерт':'Классическая музыка',
            'ярмарка современного искусства':'Ярмарки искусства',
            'музейная выставка':'Выставки',
            'баттл-рэп':'Рэп-баттлы',
            'фестиваль света':'Фестивали',
            'Art fair':'Ярмарки искусства',
            'stand-up':'Стендап',
        }
        for descriptor,expected in labels.items():
            with self.subTest(descriptor=descriptor):
                event,=parse(f'Событие: «Круг»\nПлощадка: Театр волны\nЖанр: {descriptor}')
                self.assertEqual(event['show_kind'],expected)
                self.assertEqual(event['title'],'Круг')

    def test_tariff_and_subtitle_are_not_separate_events(self):
        event,=parse('Билет: Бесплатно\nПерформанс «Аккорд» «Истории из света»\n'
                     'Начало: 18.06.2026 19:45\nАдрес: Самара, ул. Садовая\n'
                     'Другие мероприятия\nКонцерт «Гитара»')
        self.assertEqual((event['title'],event['show_kind']),('Аккорд. Истории из света','Перформансы'))
        self.assertEqual((event['city'],event['date'],event['time']),('Самара','2026-06-18','19:45'))

    def test_html_can_separate_the_label_from_the_title(self):
        event,=parse('<p>Тариф: Вход свободный</p><p>Перформанс</p><div>«Огни»</div>')
        self.assertEqual((event['title'],event['specific']),('Огни',True))

    def test_explicit_format_in_ticket_takes_priority_over_theatre(self):
        body=('Три голоса 16+ (14.03.2026 в 19:00)\nВходной билет №1234\n'
              'Площадка: Театр речи\n')
        for field in ('Жанр\nПерформанс', 'Тип мероприятия: Музыкальный перформанс',
                      'Вид события\nПерфоманс', 'Формат события — Перформанс'):
            with self.subTest(field=field):
                event,=parse(body+field)
                self.assertEqual((event['title'],event['show_kind']),('Три голоса','Перформансы'))
        event,=parse(body+'Другие события\nЖанр: Перформанс')
        self.assertEqual(event['show_kind'],'Театр')

    def test_genre_is_not_a_second_event_in_ticket_order(self):
        for title in ('Перформанс\nТри голоса', 'Перформанс «Три голоса»'):
            with self.subTest(title=title):
                event,=parse(title+' 16+ (14.03.2026 в 19:00)\nВходной билет №1234\n'
                             'Площадка: Театр речи')
                self.assertEqual((event['title'],event['show_kind']),('Три голоса','Перформансы'))
                self.assertEqual((event['date'],event['time']),('2026-03-14','19:00'))

    def test_prices_seating_and_ticket_types_stay_unnamed(self):
        for text in ['Бесплатно','Бесплатный вход','Льготный','Стандартный','Вход свободный','VIP']:
            with self.subTest(text=text):
                event,=parse('Билет: '+text)
                self.assertFalse(event['specific'])
                self.assertNotEqual(event['title'],text)

    def test_venue_or_booking_info_cannot_be_a_subtitle(self):
        event,=parse('Концерт «Рассвет» «Телефон 0000000000»\nПлощадка: «Сад»')
        self.assertEqual(event['title'],'Рассвет')

    def test_explicit_title_stays_visible_when_contains_an_adjective(self):
        event,=parse('Событие: «Бесплатный сыр в мышеловке»')
        self.assertEqual(event['title'],'Бесплатный сыр в мышеловке')

    def test_overnight_ticket_keeps_the_start_and_end_and_unquoted_title(self):
        event,=parse('Ваши билеты на мероприятие\nЛунные сады\n'
                     '20.08.2026 23:59 до 21.08.2026 03:00\n'
                     'Самара, Дворец «Оркестр» (ул. Садовая, 12)')
        self.assertEqual((event['title'],event['city'],event['venue']),
                         ('Лунные сады','Самара','Дворец «Оркестр»'))
        self.assertEqual(event['show_kind'],'Без категории')
        self.assertEqual((event['date'],event['time'],event['end'],event['end_time']),
                         ('2026-08-20','23:59','2026-08-21','03:00'))

    def test_sale_expiration_is_not_an_event(self):
        event,=parse('Ваши билеты на мероприятие\nЛунные сады\n'
                     'Срок действия с 20.08.2026 23:59 до 21.08.2026 03:00\n'
                     'Самара, Сад (ул. Садовая, 12)')
        self.assertFalse(event['date'])
        self.assertFalse(event['time'])

    def test_venue_label_is_not_the_seat_number(self):
        event,=parse('Концерт «Хор»\nМесто: Ряд 5\nМесто: Летняя сцена\nАдрес: Самара, Садовая, 20')
        self.assertEqual(event['venue'],'Летняя сцена')
        self.assertEqual(event['city'],'Самара')
