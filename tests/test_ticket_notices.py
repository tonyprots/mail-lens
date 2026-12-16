"""Подбор и разбор писем от билетных касс на вымышленных заказах."""
import unittest

from mail_lens import insights, mailbox, template_checks
from mail_lens.intake import key


def notice(host,subject,body,*,uid='14001',local='notify'):
    return dict(id=uid,sender=local+'@'+host,subject=subject,text=body,date='2026-02-13',is_read=True)


def review(*rows):
    headers=[dict(row,text='') for row in rows]
    chosen=[(row,kind) for head,row in zip(headers,rows) if (kind:=mailbox.category(head))]
    recovered=template_checks.recover_rows(chosen)
    selected={r['id']:recovered.get(r['id'],r) for r,_ in chosen}
    data=mailbox._detail_report(list(selected.values()),'2026-09-10',{})
    return insights.decorate(data,[selected.get(h['id'],h) for h in headers],link=True)


class TicketNotices(unittest.TestCase):
    def test_paid_ticket_without_schedule_links_to_the_payment(self):
        for host in ('afisha.ru','afisha.yandex.ru'):
            row=notice(host,'Оплата заказа № 80351',
                       'Билет оформлен.\nДата и время заказа: 13.02.2026 11:15\nОплачено 885 ₽.')
            with self.subTest(host=host):
                result=review(row)
                event,=result['events']
                op,=result['operations']
                self.assertEqual((event['status'],event['date'],event['time']),('review','',''))
                self.assertTrue(event['ticket'])
                self.assertEqual((op['amount'],op['event'],op['event_date']),(88500,event['id'],''))
                self.assertEqual(event['sources'],op['sources'])
                self.assertEqual(result['mailLinks'][event['sources'][0]],row['id'])
                self.assertNotIn('80351',str(result['sources']))

    def test_order_subject_needs_confirmation_in_the_letter(self):
        for subject in ('Заказ 80266','Номер заказа: 80266','Заказ №80266'):
            row=notice('profticket.ru',subject,'Билеты готовы.\nСтоимость билета 775 ₽.',local='post')
            with self.subTest(subject=subject):
                self.assertEqual(mailbox.category(dict(row,text='')),'film')
                result=review(row)
                event,=result['events']
                self.assertEqual((event['status'],event['provider']),('review','Profticket'))
                self.assertFalse(any(op['status']=='confirmed' for op in result['operations']))
                self.assertFalse(result['shopRecords'])
                for body in ('','Стоимость билета 775 ₽.','Билет не оформлен.','Платёж не прошёл. Ваш билет.',
                             'Пожалуйста, оплатите заказ. Электронный билет.'):
                    self.assertFalse(review(dict(row,text=body))['events'],body)

    def test_paid_order_with_ticket_cannot_use_the_purchase_date(self):
        body='Оплачено 885 ₽.\nБилет на концерт.\nДата заказа:\n13.02.2026 10:11'
        row=notice('afisha.ru','Оплата заказа № 80351',body)
        event,=review(row)['events']
        self.assertEqual((event['status'],event['date'],event['time']),('review','',''))
        self.assertFalse(review(dict(row,text='Оплачено 885 ₽.'))['events'])

    def test_promotion_after_ticket_is_not_another_event_or_a_date(self):
        for ad in ('Получите скидку','Реклама','Скидка на следующий заказ','Также рекомендуем',
                   'Промокод для следующего заказа'):
            row=notice('moipass.ru','Ваши билеты. Заказ № 80192',
                       'Ваш билет во вложении.\nСпектакль: Маяки\n'+ad+'\nКонцерт: Дорога\nНачало: 27.03.2026 18:00')
            with self.subTest(ad=ad):
                result=review(row)
                event,=result['events']
                self.assertEqual((event['title'],event['status'],event['date']),('Маяки','review',''))
                self.assertFalse(result['operations'])
        row=notice('moipass.ru','Ваш билет. Заказ № 80192',
                   'Билет оформлен. Получите скидку на следующую покупку.\nДата: 27.03.2026')
        event,=review(row)['events']
        self.assertEqual((event['status'],event['date']),('review',''))
        row=notice('moipass.ru','Ваш билет. Заказ № 80192','Дата заказа:\n13.02.2026 10:11\nБилеты готовы!')
        event,=review(row)['events']
        self.assertEqual((event['status'],event['date']),('review',''))
        table=('<table><tr><td>Билет оформлен</td><td>Получите скидку</td></tr>'
               '<tr><td>Спектакль: Подборка</td></tr><tr><td>Начало: 25.02.2026 10:11</td></tr></table>')
        event,=review(dict(row,text=table))['events']
        self.assertEqual((event['status'],event['date']),('review',''))

    def test_number_with_or_without_symbol_links_only_the_same_issuer(self):
        note=notice('profticket.ru','Заказ 81122','Электронный билет во вложении.')
        ticket=notice('mail.profticket.ru','Ваш билет. Заказ № 81122',
                      'Концерт: Сады\nНачало: 21.04.2026 18:00',uid='14002')
        stop=notice('profticket.ru','Заказ № 81122 отменён','',uid='14003')
        other=notice('moipass.ru','Ваш билет. Заказ № 81122','Спектакль: Ветер',uid='14004')
        for rows in [(note,ticket),(ticket,note)]:
            event,=review(*rows)['events']
            self.assertEqual((event['title'],event['date']),('Сады','2026-04-21'))
            self.assertEqual(set(event['sources']),{key('mail',r['id']) for r in rows})
            saved,=review(*rows,stop,other)['events']
            self.assertEqual(saved['title'],'Ветер')

    def test_receipt_requires_one_matching_order_and_ticket_office(self):
        body='Билет выдан.\nКонцерт: Облака\nНачало: 16.07.2026 15:10'
        ticket=notice('profticket.ru','Заказ 81515',body)
        receipt=notice('profticket.ru','Кассовый чек по заказу № 81515','Оплачено 885 ₽.',uid='14003',local='checks')
        data=review(ticket,receipt)
        event,=data['events']
        op,=data['operations']
        self.assertEqual((op['event'],op['event_date']),(event['id'],'2026-07-16'))
        for variant in (dict(ticket,sender='notify@moipass.ru'),dict(ticket,subject='Заказ 81516'),
                        dict(ticket,subject='Заказ № 81515 / заказ № 81516')):
            with self.subTest(subject=variant['subject'],sender=variant['sender']):
                op,=review(variant,receipt)['operations']
                self.assertFalse(op['event'])

    def test_no_confirmation_in_advertising_or_personal_messages(self):
        row=notice('moipass.ru','Ваш билет. Заказ № 80233','Билет оформлен.')
        for r in (dict(row,subject='Скидка на ваш билет. Заказ № 80233'),
                  dict(row,sender='friend@moipass.ru'),dict(row,sender='post@moipass.ru.example'),
                  dict(row,sender='promo@moipass.ru'),dict(row,text='Реклама. Купите билеты!'),
                  dict(row,subject='Ваш билет на поезд. Заказ № 80233'),
                  dict(row,text='Билет не оформлен. Стоимость 775 ₽.')):
            with self.subTest(sender=r['sender'],text=r['text']):
                self.assertFalse([e for e in review(r)['events'] if e.get('ticket')])
