"""Подтверждения и вложения на вымышленных примерах."""
import unittest

from mail_lens import engine, insights, standalone


def notice(subject, text, *files, uid='7001', host='qtickets.ru'):
    return dict(sender='tickets@'+host, subject=subject, date='2025-11-07', text=text,
                id=uid, is_read=True, attachment=bool(files), _attachment_texts=files)


def overview(*rows):
    data=engine.report(rows, today='2026-10-10')
    return standalone.snapshot(insights.decorate(data, rows, link=True))


class TicketSchedules(unittest.TestCase):
    def test_explicit_schedule_with_month_name_and_separate_labels(self):
        body='Концерт: Дорога домой\nДата мероприятия\n17 января\nВремя начала\n15:45'
        row=notice('Ваши билеты',body,host='timepad.ru')
        event,=overview(row)['events']
        self.assertEqual((event['date'],event['time']),('2026-01-17','15:45'))
        for label in ('Дата покупки','Дата оформления','Срок регистрации','Дата продажи'):
            event,=overview(dict(row,text=body.replace('Дата мероприятия',label)))['events']
            self.assertEqual((event['date'],event['time']),('',''))

    def test_short_date_after_venue_in_issued_ticket(self):
        body=('Ваш билет\n#Рассвет\nЗал керамики\nСамара\nАдрес\nул. Панорамная, 7\n'
              '16 января, 18:30')
        row=notice('Билет на «#Рассвет»',body)
        event,=overview(row)['events']
        self.assertEqual((event['title'],event['date'],event['time'],event['city'],event['venue']),
                         ('#Рассвет','2026-01-16','18:30','Самара','Зал керамики'))
        for value in ('16 января', 'до 16 января, 18:30', '16–18 января, 18:30',
                      '16 января, 18:30\n17 января, 19:45', 'Дата продажи\n16 января, 18:30',
                      '16 января, 25:30', '16 сентября, 18:30'):
            with self.subTest(value=value):
                event,=overview(dict(row,text=body.replace('16 января, 18:30',value)))['events']
                self.assertEqual((event['date'],event['status']),('','review'))

    def test_schedule_in_attachment_requires_the_same_title(self):
        doc=('Электронный билет\n#Огоньки\nЗал керамики\nСамара\nАдрес\n'
             'ул. Панорамная, 7\n16 января\n18:30\nВладелец: PRIVATE_MARKER')
        row=notice('Ваш билет на «#Огоньки»','',doc)
        data=overview(row)
        event,=data['events']
        self.assertEqual((event['title'],event['date'],event['time'],event['city'],event['venue']),
                         ('#Огоньки','2026-01-16','18:30','Самара','Зал керамики'))
        self.assertNotIn('PRIVATE_MARKER',str(data))
        for docs in ((doc.replace('#Огоньки','#Огни'),), (doc,doc.replace('16 января','18 января'))):
            event,=overview(dict(row,_attachment_texts=docs))['events']
            self.assertEqual((event['status'],event['date']),('review',''))

    def test_title_with_a_hash_does_not_make_another_ticket_anonymous(self):
        doc='Мероприятие: #Огоньки\nДата мероприятия: 15.01.2026 18:20'
        row=notice('Ваш билет на «#Огоньки»','',doc)
        event,=overview(row)['events']
        self.assertEqual(event['date'],'2026-01-15')
        other=doc.replace('#Огоньки','#Огонь')
        event,=overview(dict(row,_attachment_texts=[other]))['events']
        self.assertEqual(event['status'],'review')

    def test_interval_across_table_cells_keeps_one_performance(self):
        body=('<div>Билеты на событие</div><div>Перформанс «Ветка»</div>'
              '<div>с 14.02.2026</div><div>23:00</div><div>до</div>'
              '<div>15.02.2026</div><div>01:45</div><div>Омск, Центр «Класс»</div>')
        row=notice('Электронный билет на событие',body,host='timepad.ru')
        event,=overview(row)['events']
        self.assertEqual((event['title'],event['city'],event['venue']),
                         ('Перформанс «Ветка»','Омск','Центр «Класс»'))
        self.assertEqual((event['date'],event['time'],event['end'],event['end_time']),
                         ('2026-02-14','23:00','2026-02-15','01:45'))
        for value in ('Срок продажи с', 'Срок действия с', 'Возврат с'):
            event,=overview(dict(row,text=body.replace('с 14.',value+' 14.')))['events']
            self.assertEqual((event['date'],event['status']),('','review'))

    def test_interval_only_in_attachment_and_conflicting_end(self):
        doc=('Ваши билеты на событие\nДорога к звёздам\n'
             '14.02.2026 23:00 до 15.02.2026 01:45\nОмск, Зал света')
        row=notice('Электронный билет на событие','',doc,host='timepad.ru')
        event,=overview(row)['events']
        self.assertEqual((event['title'],event['city'],event['venue']),
                         ('Дорога к звёздам','Омск','Зал света'))
        self.assertEqual((event['date'],event['time'],event['end'],event['end_time']),
                         ('2026-02-14','23:00','2026-02-15','01:45'))
        for conflict in ('02:05','20:00'):
            event,=overview(dict(row,_attachment_texts=[doc,doc.replace('01:45',conflict)]))['events']
            self.assertEqual((event['date'],event['status']),('','review'))
        other=overview(dict(row,text='Событие: Берег'))['events']
        self.assertFalse(any(e['date'] for e in other))

    def test_receipt_wrapped_seat_lines_remain_one_screening(self):
        film='1: 13.11.2025 09:10 к/ф Солнечная стена 2D,\n6+, зал 3, ряд 8,\nместо 4,938274'
        second=film.replace('1: ','2: ').replace('место 4','место 7')
        body='\n'.join([film,second,film,'Итого 880 ₽','Безналичными 880 ₽'])
        row=notice('Кассовый чек',body,host='chek.pofd.ru')
        data=overview(row)
        event,=data['events']
        op,=data['operations']
        self.assertEqual((event['title'],event['date'],event['time'],event['ticket_count']),
                         ('Солнечная стена','2025-11-13','09:10',2))
        self.assertEqual((op['event'],op['category'],op['amount']),(event['id'],'Кино',88000))
        self.assertNotIn('938274',str(data))
        for conflict in (second.replace('09:10','19:10'), second.replace('зал 3','зал 5'),
                         second.replace('ряд 8','Покупатель: PRIVATE_MARKER')):
            self.assertFalse(overview(dict(row,text=body.replace(second,conflict)))['events'])

    def test_same_order_and_title_can_supply_city_without_repeating_date(self):
        body='Концерт: Два фонтана\nНачало концерта: 21.01.2026 19:30'
        doc='Заказ № 73429\nКонцерт: Два фонтана\nПлощадка: Верхний зал\nГород: Тверь'
        row=notice('Ваши билеты. Заказ № 73429',body,doc)
        event,=overview(row)['events']
        self.assertEqual((event['city'],event['venue'],event['date']),('Тверь','Верхний зал','2026-01-21'))
        for value in (doc.replace('73429','73111'), doc.replace('Два','Три'), doc.split('\n',1)[1],
                      doc+'\nНачало концерта: 23.01.2026 20:00', doc+'\nДата концерта: 31.02.2026'):
            event,=overview(dict(row,_attachment_texts=[value]))['events']
            self.assertEqual(event['city'],'')
        event,=overview(dict(row,subject='Ваши билеты'))['events']
        self.assertEqual(event['city'],'')
