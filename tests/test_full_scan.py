"""Полный проход от списка папок до данных автономной сводки. Только синтетика."""
import json
import unittest

from mail_lens import mailbox, standalone
from mail_lens.yandex import _FOLDERS, _LIST, _READ, _Schema


DAY='2026-12-15'
OLD='2014-02-11'


def header(mid,day=DAY,subject='Отчёт о поездке',sender='rides@rolling.example',read=True):
    return dict(id=str(mid),date=day,sender=sender,subject=subject,is_read=read)


def ride(number):
    return f'Каршеринг. Аренда № {number}. Пробег 9 км. Длительность 30 мин. Итого 540 ₽'


class Inbox:
    """Каждый запрос текста обязан сохранять статус прочтения и входить в белый список."""
    def __init__(self,rows,allowed):
        self.rows=rows
        self.allowed=allowed
        self.read=[]

    def _schema(self,name):
        text={'type':'string'}
        flag={'type':'boolean'}
        props={
            _FOLDERS:{},
            _LIST:dict(folder_id=text,min_received_at=text,max_received_at=text,cursor=text,
                       limit={'type':'integer','maximum':80}),
            _READ:dict(message_id=text,mark_as_read=flag,peek=flag),
        }
        return _Schema({'type':'object','properties':props[name]})

    def _call(self,name,args):
        if name==_FOLDERS:
            count=len({row['id'] for row in self.rows})
            return {'items':[dict(name='inbox',id=1,messages_count=count)]}
        if name==_LIST:
            start=int(args.get('cursor','0'))
            end=start+80
            page={'items':self.rows[start:end]}
            if end<len(self.rows):page['next_cursor']=str(end)
            return page
        if name!=_READ or args.get('mark_as_read') is not False or args.get('peek') is not True:
            raise AssertionError('Для чтения нужна защита от изменения статуса.')
        mid=args['message_id']
        self.read.append(mid)
        return {'message_id':mid,'body':self.allowed[mid]}

    def scan(self,limit):
        result=mailbox.scan(self,today=DAY,max_bodies=limit,link=True,pause=lambda _:None)
        return standalone.snapshot(result)


class FullScanTests(unittest.TestCase):
    def test_all_eligible_years_and_repeated_templates_survive_the_snapshot(self):
        rows=[header(i,DAY if i<10500 else OLD) for i in range(10000,10503)]
        bodies={r['id']:ride(r['id']) for r in rows}
        # Повтор того же заголовка на следующей странице и отдельное уведомление
        # о той же аренде. Первое не требует чтения, второе не добавляет поездку.
        rows.insert(80,rows[79].copy())
        rows.append(header(11000,OLD))
        bodies['11000']=bodies['10502']
        rows.extend([header(11001,read=False),header(11002,read=None),
                     header(11003,subject='Кассовый чек из клиники'),
                     header(11004,sender='billing@invitro.ru'),
                     header(11005,sender='friend@fixture.gmail.com'),
                     header(11006,subject='Кассовый чек',sender='billing@unknown.example')])
        bodies['11006']='Результаты анализов. PRIVATE_BODY_SENTINEL'
        api=Inbox(rows,bodies)
        result=api.scan(None)
        self.assertCountEqual(api.read,bodies.keys())
        self.assertEqual(result['coverage']['body_requests'],len(bodies))
        self.assertTrue(result['coverage']['unlimited'])
        self.assertFalse(result['coverage']['partial'])
        self.assertEqual(result['profile']['received'],len(rows)-1)
        self.assertEqual(len(result['cityRides']),503)
        self.assertEqual(sum(r['date']==OLD for r in result['cityRides']),3)
        self.assertEqual(sum(r['date']==DAY for r in result['cityRides']),500)
        self.assertTrue(all(r['mode']=='car' and r['amount']==54000 for r in result['cityRides']))
        self.assertFalse(result['documents'] or result['operations'])
        self.assertNotIn('11006',result['mailLinks'].values())
        self.assertNotIn('PRIVATE_BODY_SENTINEL',json.dumps(result))

    def test_more_than_sixty_lists_use_one_read_issue_each(self):
        rows=[]
        allowed={}
        urls=set()
        for i in range(65):
            domain=f'digest{i}.example'
            sender='news@'+domain
            url=f'https://{domain}/unsubscribe/example'
            urls.add(url)
            mid=20000+3*i
            for offset,day in enumerate([DAY,'2026-12-14','2026-12-13']):
                rows.append(header(mid+offset,day,'Дайджест недели',sender,read=offset!=0))
            allowed[str(mid+1)]=f'[Отписаться]({url})'
        api=Inbox(rows,allowed)
        result=api.scan(None)
        self.assertCountEqual(api.read,allowed.keys())
        self.assertEqual(len(result['lists']),65)
        self.assertEqual(result['coverage']['newsletters_checked'],65)
        self.assertEqual(result['coverage']['body_requests'],65)
        self.assertCountEqual(result['optOut'].values(),urls)

    def test_price_alerts_are_newsletters_and_use_an_older_read_issue(self):
        sender='news@freshmail.example'
        url='https://freshmail.example/unsubscribe/link'
        rows=[
            header(52000,OLD,'Нашли авиабилеты по подписке на рейс',sender),
            header(52001,'2026-12-10','Билет Москва — Казань за 9 800 ₽',sender,False),
            header(52002,'2026-12-11','Дешёвые авиабилеты: Москва — Сочи, 10.12.2026',sender,False),
            header(52003,'2026-12-12','Авиабилеты подешевели',sender,False),
            header(52004,DAY,'Flight price alert: London — Paris from £20',sender,False),
        ]
        api=Inbox(rows,{'52000':f'[Отписаться от всех писем]({url})'})
        result=api.scan(None)
        self.assertEqual(api.read,['52000'])
        stream,=result['lists']
        self.assertEqual((stream['kind'],stream['count']),('Акции',5))
        self.assertEqual(result['optOut'],{stream['id']:url})
        for field in ('events','travelHints','trips','subscriptions'):
            self.assertFalse(result[field])

    def test_price_alert_does_not_add_routes_even_if_body_lists_several_destinations(self):
        from mail_lens.life import analyze
        from mail_lens import newsletters
        row=header(52005,DAY,'Авиабилеты подешевели','news@aviasales.ru')
        api=Inbox([row],{})
        self.assertFalse(api.scan(None)['trips'])
        self.assertFalse(api.read)
        row['text']='Москва — Казань 10.12.2026\nМосква — Сочи 11.12.2026\nКазань — Пермь 12.12.2026'
        self.assertFalse(analyze([row])['events'])
        for title in ('Билет № 111111 за 1200 ₽','Чек за авиабилет за 20 000 ₽',
                      'Ваш билет за 1250 ₽','Регистрация на рейс за 20 €',
                      'Your flight from London to Paris','Flight confirmation for $600',
                      'Билеты в кино по подписке. Сеанс 15.12.2026 в 19:00',
                      'Билеты на спектакль «Мы нашли друг друга»','Flight e-ticket for $200',
                      'Flight itinerary for $300','Flight PNR ABCDEF for $250',
                      'Авторизация. Билет за 100 ₽','Билет в музей куплен за 800 ₽'):
            self.assertFalse(newsletters.travel_offer(title),title)
            self.assertFalse(newsletters.ticket_offer(title),title)

    def test_ticket_subject_and_body_describe_one_leg_and_the_time_is_kept(self):
        row=header(52006,DAY,'Авиабилеты: Москва — Казань 10.12.2026','news@aviasales.ru')
        api=Inbox([row],{'52006':'Москва — Казань\nВылет: 10.12.2026 10:00'})
        result=api.scan(None)
        event,=result['events']
        self.assertEqual((event['kind'],event['status'],event['time']),('flight','planned','10:00'))
        self.assertEqual(len(result['trips']),1)

    def test_one_list_per_address_when_display_name_changes_or_disappears(self):
        address='news@freshmail.example'
        url='https://freshmail.example/unsubscribe/example'
        # Имя в последнем выпуске пропало. Порядок выдачи не задаёт название рассылки.
        rows=[
            header(30000,'2026-11-08','Дайджест недели',dict(email=address,name='FRESHMAIL')),
            header(30001,'2026-11-09','Дайджест недели',dict(email=address,name='FRESHMAIL')),
            header(30002,'2026-12-12','Дайджест недели',address),
            header(30003,'2026-12-13','Дайджест недели',dict(email=address,name='FreshMail')),
            header(30004,'2026-12-14','Дайджест недели',dict(email=address,name='FreshMail')),
            header(30005,DAY,'Дайджест недели',address,read=False),
            header(30006,DAY,'Дайджест недели','other@freshmail.example'),
        ]
        api=Inbox(rows,{'30001':'Старый выпуск','30002':'Без ссылки','30004':f'[Отписаться]({url})'})
        result=api.scan(None)
        self.assertEqual(len(result['lists']),1)
        stream,=result['lists']
        self.assertEqual(stream['title'],'FreshMail')
        self.assertEqual((stream['count'],stream['recent'],stream['previous'],stream['unread']),(6,4,2,1))
        self.assertEqual((stream['first'],stream['last']),('2026-11-08',DAY))
        self.assertEqual(stream['daily'],[0]*26+[1]*4)
        self.assertEqual([result['mailLinks'][ref] for ref in stream['sources']],['30005','30004','30003'])
        self.assertEqual(api.read,['30004'])
        self.assertEqual(result['optOut'],{stream['id']:url})

    def test_zero_skips_all_texts_and_large_explicit_limit_is_accepted(self):
        rows=[header(31000,OLD),header(31001,DAY),
              header(31002,DAY,'Дайджест за декабрь','news@topic.example'),
              header(31003,'2026-12-01','Дайджест за ноябрь','news@topic.example')]
        api=Inbox(rows,{})
        result=api.scan(0)
        self.assertEqual(api.read,[])
        self.assertEqual(result['coverage']['body_requests'],0)
        self.assertFalse(result.get('cityRides') or result.get('optOut'))
        self.assertEqual(len(result['lists']),1)
        allowed={'31000':ride(81001),'31001':ride(81002),'31002':'Без ссылки'}
        api=Inbox(rows,allowed)
        result=api.scan(100_000)
        self.assertCountEqual(api.read,allowed.keys())
        self.assertEqual(result['coverage']['body_max'],100_000)
        self.assertCountEqual([r['date'] for r in result['cityRides']],[OLD,DAY])
