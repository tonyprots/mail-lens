"""Регрессии по синтетическим билетам."""
import json
import unittest
from mail_lens import engine,shows,sample,insights


def mail(subject,body='',sender='orders@afisha.yandex.ru',id='first'):
    return dict(subject=subject,text=body,sender=sender,id=id,date='2026-03-01')


def make(*rows):
    report=engine.report(list(rows),today='2026-12-13')
    return shows.enhance(report,rows)


class Shows(unittest.TestCase):
    def test_registration_subject_supplies_missing_event_name(self):
        registration=mail('Регистрация на мероприятие Летний форум 2026',
            'Выставка\nДата мероприятия: 23.04.2026\nНачало: 18:00',sender='orders@timepad.ru')
        event,=make(registration)['events']
        self.assertEqual((event['title'],event['show_kind']),('Летний форум 2026','Форумы'))
        self.assertTrue(event['specific'])
        for suffix in ('успешно завершена','открыта','ещё не подтверждена','Код 123456','Посетитель Иванов',
                       'подтверждена','заканчивается сегодня','отменена','https://event.example'):
            self.assertFalse(shows.registration_title('Регистрация на мероприятие '+suffix))

    def test_same_booking_completes_date_without_counting_a_second_show(self):
        subject='Ваши билеты. Заказ № 12500'
        title=mail(subject,'Мероприятие: Волны')
        date=mail(subject,'Дата мероприятия: 23.04.2026\nНачало: 18:00',id='date')
        event,=make(title,date)['events']
        self.assertEqual((event['title'],event['date'],event['time'],event['status']),('Волны','2026-04-23','18:00','planned'))
        self.assertEqual(len(event['sources']),2)
        other=mail(subject,'Дата мероприятия: 24.04.2026\nНачало: 19:00',id='other')
        ambiguous=make(title,date,other)['events']
        self.assertFalse(any(e['specific'] and e['date'] for e in ambiguous))
        self.assertEqual(len(make(title,dict(date,subject='Ваши билеты. Заказ № 12501'))['events']),2)

    def test_place_fields(self):
        for raw,city,venue in [('Москва, Столярный переулок, д. 4','Москва',''),
                               ('Клуб, Санкт-Петербург, Большой проспект, 7','Санкт-Петербург','Клуб'),
                               ('Екатеринбург, 8 Марта, 15','Екатеринбург','')]:
            found,site,address=shows.split_place('',raw)
            self.assertEqual((city,venue),(found,site))
            self.assertTrue(address)

    def test_order_before_recommendations(self):
        row=mail('Ваш заказ №12345 успешно оплачен',
            'Ваш заказ:\nЛес — дом — дуб 16+ (14.03.2026 в 19:00)\n'
            'Входной билет №1234\n1000.00р.\nВходной билет №1235\n1000.00р.\n'
            'Площадка: Малая сцена городского театра\nАдрес: Россия, Москва, ул. Садовая, 6\n'
            'Открыть билеты »\nЭкскурсия «Звёзды»\nВыставка «Луна»')
        events=make(row)['events']
        self.assertEqual(len(events),1)
        event=events[0]
        self.assertEqual((event['title'],event['date'],event['time'],event['show_kind']),
                         ('Лес — дом — дуб','2026-03-14','19:00','Театр'))

        row['text']=row['text'].replace('Открыть билеты','Итого 2000 ₽\nОткрыть билеты')
        report=insights.decorate(engine.report([row],today='2026-04-04'),[row])
        charge,=report['operations']
        self.assertEqual((charge['title'],charge['category'],charge['event_date']),
                         ('Лес — дом — дуб','Театр','2026-03-14'))

    def test_equal_unit_prices_do_not_make_a_payment_or_ticket_count(self):
        body=('Заказ № 72108 оплачен\nЛунный сад (18.05.2026 в 18:30)\n'
              '425.00р.\n425.00р.\nПлощадка: Летняя сцена театра\n'
              'Билеты на спектакль «Кошка» также продаются в кассе')
        row=mail('Ваш заказ № 72108 оплачен',body)
        report=insights.decorate(engine.report([row],today='2026-06-01'),[row])
        event,=report['events']
        self.assertEqual((event['title'],event['date'],event['time']),('Лунный сад','2026-05-18','18:30'))
        self.assertNotIn('ticket_count',event)
        self.assertEqual(report['operations'],[])
        row['text']=body.replace('Площадка:', 'Итого 850 ₽\nПлощадка:')
        report=insights.decorate(engine.report([row],today='2026-06-01'),[row])
        op,=report['operations']
        self.assertEqual((op['title'],op['amount']),('Лунный сад',85000))
        row['text']=body.replace('425.00р.\n425.00р.',
                                 'Входной билет №1201\n425.00р.\nВходной билет №1202\n425.00р.')
        report=insights.decorate(engine.report([row],today='2026-06-01'),[row])
        event,=report['events']
        self.assertEqual(event['ticket_count'],2)
        self.assertEqual(report['operations'],[])

    def test_receipt_counts_numbered_positions_matching_full_session(self):
        event=dict(specific=True,title='Птицы — поля',date='2026-05-18',time='18:30')
        item='1: Эл. билет на 18.05.2026 в 18:30 - Птицы ? поля. Входной билет\n1 шт. x 425.00'
        other=item.replace('1:', '2:')
        count=shows.receipt_ticket_count
        self.assertEqual(count(item+'\n'+other,event),2)
        self.assertEqual(count(item+'\n'+item,event),1)
        self.assertEqual(count(item.replace('1 шт.', '2 шт.'),event),2)
        for conflict in ('Птицы ? полянов', 'Птицы ? поля и лес'):
            self.assertIsNone(count(item.replace('Птицы ? поля',conflict),event))
        for conflict in (item.replace('1 шт.', '2 шт.'),other.replace('18:30','19:30'),
                         other.replace('18.05','19.05'),other.replace('1 шт.', '')):
            self.assertIsNone(count(item+'\n'+conflict,event))

    def test_skip(self):
        for row in (mail('Традиционный концерт «Рояль». Билеты на 8 декабря'),
                    mail('Подтверждение бронирования бизнес-зала','Сеанс: 12.03.2026 14:00'),
                    mail('Ваши билеты','Every Lounge. Сеанс: 12.03.2026 14:00'),
                    mail('Билеты в продаже «Лето»'),mail('Ваши билеты на поезд'),
                    mail('Спектакль «Трамвай». Купите билеты!'),
                    mail('Ваш билет в кино','Лаборатория. Анализы'),
                    mail('Ваши билеты','Билеты на самолёт'),
                    mail('Оплатите заказ на спектакль «Март»')):
            with self.subTest(subject=row['subject']):
                self.assertFalse([e for e in make(row)['events'] if e['kind'] in {'culture','cinema','excursion'}])

    def test_multiple_line_items(self):
        row=mail('Заказ № 421 оплачен','ООО «Билетный оператор»\nСпектакль: Север\nГород: Самара\nТеатр: Волга\nНачало: 18.04.2026 18:30\nКонцерт: Хор\nДата мероприятия: 15.05.2026 19:00\nПлощадка: Лес')
        r=make(row)
        self.assertEqual([(i['show_kind'],i['title'],i['date'],i['venue']) for i in r['events']],
                         [('Театр','Север','2026-04-18','Волга'),('Концерты','Хор','2026-05-15','Лес')])
        self.assertNotIn('Билетный оператор',json.dumps(r,ensure_ascii=False))

    def test_undated(self):
        e,=make(mail('Электронные билеты на событие «Вечер»'))['events']
        self.assertEqual((e['date'],e['booked'],e['title']),('','2026-03-01','Вечер'))

    def test_cancel(self):
        r=make(mail('Ваши билеты на спектакль «Мир». Заказ № 123'),
               mail('Заказ № 123 отменён',id='other'))
        self.assertFalse(r['events'])

    def test_group_one_per_show(self):
        r=make(mail('Ваши билеты в кино. Заказ № 123','Фильм: Полдень\nСеанс: 04.03.2026 16:00'),
               mail('Ваши билеты в кино. Заказ № 123','Фильм: Полдень\nСеанс: 04.03.2026 16:00',id='other'))
        self.assertEqual(len(r['events']),1)
        self.assertEqual(len(r['events'][0]['sources']),2)

    def test_indexed_tickets_merge_by_session_and_count_unique_serials(self):
        def pack(order,day,start,title,ids):
            body=title+'\nДата: '+day+'\nНачало в '+start+'\nМесто: Сцена ветров\n'
            for i,serial in enumerate(ids,1):
                body+=f'Билет №{i}\nСкачать\nНомер: {serial}\n'
            return mail('Оплачен заказ '+order,body,'orders@ticketscloud.org',order)
        first=pack('89011','05.04.2026','20:00','Летучий корабль. 2 билетa',[93456,93457])
        second=pack('89012','05.04.2026','20:00','Летучий корабль',[93460,93465])
        third=pack('89017','05.04.2026','17:00','Гроза',[93660,93665])
        third['text']=third['text'].replace('Дата: 05.04.2026\nНачало в','Дата и время: 05.04.2026')
        data=make(second,dict(first,id='copy'),third,first)
        self.assertEqual([(e['title'],e['time'],e['ticket_count'],e['provider']) for e in data['events']],
                         [('Гроза','17:00',2,'Ticketscloud'),('Летучий корабль','20:00',4,'Ticketscloud')])
        self.assertNotIn('93465',json.dumps(data))

    def test_independent(self):
        rows=sample.demo(2026)
        r=make(*rows)
        self.assertEqual(len(r['trips']),2)
        self.assertEqual(len([e for e in r['events'] if e.get('ticket')]),5)
        ids={e['id'] for e in r['events']}
        self.assertTrue(all(i in ids for t in r['trips'] for i in t['events']))
        self.assertTrue(all(not o['event'] or o['event'] in ids for o in r['operations']))
        self.assertEqual(shows.enhance(r,rows),r)

    def test_never_select_personal_or_health(self):
        row=mail('Ваши билеты','Лаборатория')
        self.assertEqual(shows.priority(row),0)
        self.assertEqual(shows.priority(mail('Ваш билет в кино',sender='friend@my-home.example')),0)
        self.assertEqual(shows.priority(mail('Ваш билет в кино')),4)

    def test_booking_addresses_and_newsletters_from_the_same_ticket_service(self):
        for sender,priority in [('news+promo@afisha.yandex.ru',0),('post@afisha.yandex.ru',4),
                                ('zakaz@afisha.yandex.ru',4),('post@unknown.example',0)]:
            with self.subTest(sender=sender):
                self.assertEqual(shows.priority(mail('Ваш билет в кино',sender=sender)),priority)

