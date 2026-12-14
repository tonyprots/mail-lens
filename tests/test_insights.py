"""Проверка обзора по границам дат. Данные созданы для тестов."""
import json
import unittest
from datetime import date, timedelta

from mail_lens import insights,engine,mailbox,yandex


def letter(i,age=0,subject='Новости недели',sender='editor@theinformation.com',**props):
    stamp=date(2026,12,13)-timedelta(days=age)
    return dict(id=str(i+10000),subject=subject,date=stamp.isoformat(),sender=sender,text='')|props


def make(rows,link=False):
    data=engine.report([],today='2026-12-13')
    data=mailbox.assemble(rows,'2026-12-13',data,{'incoming':len(rows)},True)
    return insights.decorate(data,rows,link=link)


class Insights(unittest.TestCase):
    def test_service_text_overrides_bulk_sender(self):
        rows=[letter(i,i,'Уведомление','news@site.example',text='Ваш код для входа в аккаунт') for i in range(3)]
        self.assertEqual(make(rows,True)['lists'],[])

    def test_calendar_and_read_status(self):
        rows=[letter(i,age,is_read=i>0) for i,age in enumerate((0,29,30,59,60))]
        rows.append(rows[0])
        data=make(rows,True)
        item,=data['lists']
        self.assertEqual((item['title'],item['recent'],item['previous'],item['unread']),('The Information',2,2,1))
        self.assertEqual(item['daily'],[1]+[0]*28+[1])
        self.assertTrue(all(k in data['sources'] for k in data['mailLinks']))
        self.assertEqual(data['mailLinks'][item['sources'][0]],'10000')
        self.assertNotIn('mailLinks',make(rows))

    def test_readable_names(self):
        for host,expected in [('mail.theinformation.com','The Information'),('betalist.com','BetaList'),
                ('labirintmail.ru','Лабиринт'),('synchronize.ru','Синхронизация'),('notify.ivi.ru','Иви')]:
            self.assertEqual(insights.title_for(host),expected)
        base={'id':'10000','date':'2026-12-13','subject':'Новости'}
        named=yandex._metadata(dict(base,sender={'email':'news@bluehouse.example','name':'Blue House'}))
        self.assertEqual(named.get('service_label'),'Blue House')
        hidden=yandex._metadata(dict(base,sender={'email':'news@bluehouse.example','name':'Личное имя'}))
        self.assertNotIn('service_label',hidden)

    def test_skip_security_and_receipts(self):
        rows=[letter(i,i,'Скидка недели') for i in range(3)]
        rows += [letter(7,subject='Ваш одноразовый код 789123'),
                 letter(8,subject='Код подтверждения входа'),
                 letter(9,subject='Ваш заказ оплачен'),
                 letter(10,subject='Результаты анализов',medical=True),
                 letter(11,subject='Личная переписка',sent=True)]
        data=make(rows)
        stream,=data['lists']
        self.assertEqual((stream['count'],stream['protected']),(3,3))
        self.assertNotIn('789123',json.dumps(data))

    def test_deduplicate_orders_by_shop_and_skip_cancellations(self):
        rows=[letter(i,i,sub,'notice-fixture@ozon.ru') for i,sub in enumerate((
              'Заказ № 3124 оформлен','Заказ № 3124 доставлен','Заказ № A-444 оформлен','Заказ № A-444 отменён'))]
        rows.extend([letter(5,1,'Заказ № 7712','check@ofdt.ru'),
                     letter(6,365,'Заказ № 2222 оформлен','notice-fixture@ozon.ru')])
        data=make(rows)
        self.assertEqual(data['order_count'],1)
        self.assertEqual(data['shopping'],[dict(title='Ozon',count=1)])

    def test_only_read_tickets_can_be_selected(self):
        rows=[letter(1,1,'Заказ № 123 оплачен','bilet@qtickets.ru',is_read=True),
              letter(2,1,'Электронный билет на событие','bilet@qtickets.ru',is_read=False),
              letter(3,1,'Код для входа в аккаунт','notice-fixture@qtickets.ru',is_read=True)]
        self.assertEqual(mailbox.shortlist(rows,3),[rows[0]])

