"""Подтверждения и текст вложений на вымышленных примерах."""
import unittest

from mail_lens import engine, insights, standalone


def notice(domain, subject, body='', *files, uid='81001', day='2026-03-01'):
    return dict(sender='orders+synthetic@'+domain, subject=subject, date=day, text=body,
                id=uid, is_read=True, attachment=bool(files), _attachment_texts=files)


def overview(*rows):
    data=engine.report(rows, today='2026-11-30')
    return standalone.snapshot(insights.decorate(data, rows, link=True))


class EventTickets(unittest.TestCase):
    def test_explicit_day_does_not_require_a_start_time(self):
        body='Событие: Цвет морской волны 2026\nДата проведения: 19 мая'
        row=notice('afisha.yandex.ru','Ваш электронный билет. Заказ №73155',body)
        other=notice('afisha.yandex.ru','Ваши билеты. Заказ №73155','Цвет морской волны 2026\n19 мая',uid='81002')
        event,=overview(row,other)['events']
        self.assertEqual((event['title'],event['date'],event['time'],len(event['sources'])),
                         ('Цвет морской волны 2026','2026-05-19','',2))
        for value in ('19 мая','Дата выпуска: 19 мая','Дата проведения: 19–21 мая',
                      'Дата проведения: 19 ноября','Дата проведения: 19 мая\nДата проведения: 20 мая'):
            event,=overview(dict(row,text=body.replace('Дата проведения: 19 мая',value)))['events']
            self.assertFalse(event['date'])

    def test_title_followed_by_a_day_and_time(self):
        body='Спектакль: Высокий берег\n23 апреля\n19:30\nПлощадка: Малый зал\nГород: Самара'
        row=notice('afisha.yandex.ru','Ваши билеты. Заказ №76543',body)
        for value in ('23 апреля','23 апреля 2026','23.04.2026'):
            event,=overview(dict(row,text=body.replace('23 апреля',value)))['events']
            self.assertEqual((event['date'],event['time']),('2026-04-23','19:30'))
        for invalid in ('19–23 апреля', 'до 23 апреля', '30 февраля', 'Дата покупки: 23 апреля 2026'):
            event,=overview(dict(row,text=body.replace('23 апреля',invalid)))['events']
            self.assertFalse(event['date'])
        plain=body.replace('Спектакль: ', 'Ваши билеты на мероприятие\n')
        event,=overview(dict(row,text=plain))['events']
        self.assertEqual((event['title'],event['date']),('Высокий берег','2026-04-23'))

    def test_ticket_and_order_share_the_schedule_without_leaking_the_document(self):
        domain='afisha.yandex.ru'
        title=notice(domain,'Заказ №76543 оплачен','Спектакль: Высокий берег\nИтого 420 ₽.')
        doc=('Дата выпуска: 01.03.2026 10:30\nДата спектакля: 23.04.2026\n19:30\n'
             'Город: Самара\nПлощадка: Малый зал\nПокупатель: PRIVATE_MARKER\nИтого 780 ₽.')
        ticket=notice(domain,'Ваши билеты. Заказ №76543','',doc,uid='81002')
        data=overview(title,ticket)
        event,=data['events']
        self.assertEqual((event['title'],event['date'],event['time'],event['venue'],event['city']),
                         ('Высокий берег','2026-04-23','19:30','Малый зал','Самара'))
        self.assertEqual(len(event['sources']),2)
        paid,=data['operations']
        self.assertEqual((paid['amount'],paid['event_date']),(42000,'2026-04-23'))
        self.assertNotIn('PRIVATE_MARKER',str(data))
        cancelled=notice(domain,'Заказ №76543 отменён',uid='81003',day='2026-03-02')
        self.assertFalse(overview(title,ticket,cancelled)['events'])
        from_file=dict(ticket,subject='Ваши билеты',_attachment_texts=['Заказ №76543\n'+doc])
        show,=overview(title,from_file)['events']
        self.assertEqual((show['title'],show['date'],len(show['sources'])),('Высокий берег','2026-04-23',2))

    def test_visit_date_in_a_ticket_from_an_independent_venue(self):
        row=notice('venue.example','Your museum tickets','Your tickets are attached.',
                   'Visit date: 27 May 2026\nVenue: Wind Museum\nTicket holder: PRIVATE_MARKER')
        data=overview(row)
        event,=data['events']
        self.assertEqual((event['date'],event['venue']),('2026-05-27','Wind Museum'))
        self.assertNotIn('PRIVATE_MARKER',str(data))
        self.assertFalse(overview(dict(row,subject='Your museum tickets',text='Payment failed'))['events'])

    def test_unknown_or_conflicting_document_cannot_set_the_date(self):
        doc='Спектакль: Южный берег\nДата сеанса: 27.04.2026 20:00'
        row=notice('qtickets.ru','Ваши билеты. Заказ №74512','Спектакль: Южный берег',doc)
        self.assertEqual(overview(row)['events'][0]['date'],'2026-04-27')
        for docs in ((doc,doc.replace('27.04','28.04')),('Заказ №74513\n'+doc,),
                     (doc.replace('Южный','Западный'),),('Дата оформления\n01.03.2026 11:00',)):
            event,=overview(dict(row,_attachment_texts=list(docs)))['events']
            self.assertEqual(event['status'],'review')
        for subject in ('Купите билеты со скидкой','Заказ №74512 отменён'):
            self.assertFalse(overview(dict(row,subject=subject))['events'])

    def test_ticket_inside_stay_joins_only_the_matching_trip(self):
        doc='Электронный билет\nСпектакль: Южный берег\nДата сеанса: 27.04.2026 20:00\nГород: Самара'
        ticket=notice('qtickets.ru','Заказ №78511','',doc)
        stay=notice('trip.com','Подтверждение проживания. Бронь №69691',
                    'Город: Самара\nЗаезд: 26.04.2026\nВыезд: 29.04.2026',uid='81009')
        data=overview(stay,ticket)
        show,=[e for e in data['events'] if e['kind']=='culture']
        self.assertEqual((show['title'],show['show_kind']),('Южный берег','Театр'))
        self.assertIn(show['id'],data['trips'][0]['events'])
        other=dict(stay,subject='Подтверждение проживания. Бронь №69692',id='81011')
        self.assertTrue(all(len(t['events'])==1 for t in overview(stay,other,ticket)['trips']))


class TravelTickets(unittest.TestCase):
    def test_connection_uses_the_two_flights_instead_of_the_summary(self):
        body=('Boarding pass\nKazan (KZN) Sochi (AER)\nFlight Date: 2026-04-23\n'
              'PC 101\nKZN\nKazan\n08:05\nArrival\nSVO\nMoscow\n09:25\n'
              'Transfer\nConnection time: 2h\nPC 102\nSVO\nMoscow\n11:25\nArrival\n'
              'AER\nSochi\n15:10\nEnd\nFlight Date: 2026-04-23')
        row=notice('flypgs.com','Boarding pass',body)
        events=overview(row)['events']
        self.assertEqual({(e['origin'],e['city'],e['time']) for e in events},
                         {('Казань','Москва','08:05'),('Москва','Сочи','11:25')})
        for invalid in (body.rsplit('Flight Date',1)[0],body.replace('11:25','08:30'),
                        body.replace('PC 102\nSVO','PC 102\nKZN')):
            events=overview(dict(row,text=invalid))['events']
            self.assertEqual([(e['origin'],e['city']) for e in events],[('Казань','Москва')])

    def test_seat_confirmation_has_two_stops_but_no_second_purchase(self):
        body=('Рейс AB123\nКазань - Москва\nЭконом\nСамолёт отправится в 12:40 23 апреля 2026 г., Казань\n'
              'В пункте назначения 14:30 23 апреля 2026 г., Шереметьево\nДоплата за выбор места 195 ₽')
        row=notice('trip.com','Места подтверждены',body)
        data=overview(row)
        event,=data['events']
        self.assertEqual((event['origin'],event['city'],event['date'],event['end'],event['time']),
                         ('Казань','Москва','2026-04-23','2026-04-23','12:40'))
        self.assertFalse(data['operations'])
        for heading in ('Сведения о рейсе', 'Расписание рейсов'):
            confirmation=overview(dict(row,text=body.replace('Рейс AB123',heading)))
            self.assertEqual(confirmation['trips'],data['trips'])
        ticket=notice('trip.com','Ваш авиабилет. Заказ №97003','Рейс AB123\nКазань - Москва\n'
                      'Вылет 12:40 23 апреля 2026 г., Казань\nПрилет 14:30 23 апреля 2026 г., Шереметьево\n'
                      'Оплачено 6500 ₽',uid='81005')
        data=overview(ticket,row)
        event,=data['events']
        paid,=data['operations']
        self.assertEqual((len(data['trips']),len(event['sources']),paid['amount']),(1,2,650000))
        for wrong in ('14:30 22 апреля','14:30 28 апреля','26:30 23 апреля',''):
            data=overview(dict(row,text=body.replace('14:30 23 апреля',wrong)))
            self.assertFalse(data['trips'])

    def test_flight_from_document_and_separate_cancellation(self):
        row=notice('s7.ru','Маршрутная квитанция. Заказ №72104','',
                   'Пассажир: PRIVATE_MARKER\n23.04.2026\nKZN SVO\n12:40 14:30\nОплачено 990 ₽')
        data=overview(row)
        event,=data['events']
        self.assertEqual((event['origin'],event['city'],event['date'],event['time']),
                         ('Казань','Москва','2026-04-23','12:40'))
        self.assertFalse(data['operations'])
        self.assertNotIn('PRIVATE_MARKER',str(data))
        stop=notice('s7.ru','Заказ №72104 отменён',uid='81002',day='2026-03-02')
        self.assertFalse(overview(row,stop)['trips'])
        self.assertTrue(overview(row,dict(stop,subject='Заказ №72105 отменён'))['trips'])

    def test_hotel_needs_two_dates_and_cancellation_needs_a_key(self):
        text='Самара\nЗаезд Выезд\n23.04.2026 25.04.2026\nГость: PRIVATE_MARKER'
        first=notice('trip.com','Подтверждение проживания. Бронь №69691','',text)
        other=notice('trip.com','Подтверждение проживания. Бронь №69692','',
                     text.replace('04.2026','05.2026'),uid='81002')
        stop=notice('trip.com','Отмена бронирования №69691',uid='81003',day='2026-03-04')
        data=overview(first,other,stop)
        self.assertNotIn('PRIVATE_MARKER',str(data))
        trip,=data['trips']
        self.assertEqual((trip['city'],trip['date'],trip['end']),('Самара','2026-05-23','2026-05-25'))
        ambiguous=dict(stop,subject='Отмена бронирования в Самаре')
        self.assertEqual(len(overview(first,other,ambiguous)['trips']),2)
        self.assertFalse(overview(dict(first,_attachment_texts=('Самара\nЗаезд: 23.04.2026',)))['trips'])
        details=notice('trip.com',first['subject'],'Отель: Лесной привал\nГород: Самара\n'
                       'Заезд: 23.04.2026\nВыезд: 25.04.2026',uid='81004',day='2026-03-02')
        stay,=overview(first,details)['events']
        self.assertEqual((stay['status'],stay['title'],len(stay['sources'])),('planned','Лесной привал',2))

    def test_route_confirmed_twice_or_contradicted(self):
        body='Прага → Вена\nДата отправления: 23.04.2026'
        doc='Прага → Вена\nОтправление: 23.04.2026 11:00'
        row=notice('trip.com','Ваш билет на поезд. Заказ №76543',body,doc,doc)
        trip,=overview(row)['events']
        self.assertEqual((trip['time'],trip['city']),('11:00','Вена'))
        for conflict in (doc.replace('23.04','22.04'), 'Заказ №76544\n'+doc):
            route,=overview(dict(row,_attachment_texts=[conflict]))['events']
            self.assertEqual((route['date'],route['time']),('2026-04-23',''))
