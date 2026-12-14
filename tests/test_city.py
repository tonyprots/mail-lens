"""Синтетические отчёты такси и проката, включая чеки оператора касс."""
import unittest
from unittest.mock import patch
from mail_lens import engine, insights, mailbox, standalone
from mail_lens.yandex import _SEARCH, _Schema, YandexError

DAY='2026-06-11'

def msg(host, subject, body='', n=10001, **extra):
    return dict(sender='notice@'+host,subject=subject,text=body,id=str(n),date=DAY,is_read=True) | extra

def report(*rows):
    data=engine.report(list(rows),today=DAY)
    return insights.decorate(data,list(rows),link=True)


class CityTests(unittest.TestCase):
    def test_known_providers(self):
        for host in ('citydrive.ru','youdrive.today','delimobil.ru','belkacar.ru','drive.yandex.ru','cars7.ru','rentride.ru'):
            with self.subTest(host=host):
                row=msg('msg.'+host,'Аренда завершена','Пробег 14,5 км. Длительность аренды 1 ч 5 мин. Итого 540 ₽')
                self.assertEqual(mailbox.category(row),'money')
                data=report(row)
                ride=data['cityRides'][0]
                self.assertEqual((ride['mode'],ride['meters'],ride['minutes'],ride['amount']),('car',14500,65,54000))
                self.assertFalse(data.get('taxiRides') or data['operations'])
                self.assertEqual(data['mailLinks'][ride['source']],row['id'])

    def test_taxi_history_no_money_and_no_route(self):
        for host,subject in [('uber.com','Ваша вечерняя поездка с Uber в среду'),
                 ('support-uber.com','Uber. Отчёт о поездке #1453'),
                 ('gett.com','Ваша поездка в среду утром с Gett'),
                 ('city-mobil.ru','Ситимобил. Отчёт о завершённой поездке'),
                 ('taximaxim.ru','Поездка завершена'),('bolt.eu','Your trip with Bolt'),
                 ('taxovichkof.ru','Спасибо за поездку')]:
            with self.subTest(host=host):
                row=msg(host,subject,'Стоимость поездки 595 ₽. Адрес Фонарный. Класс поездки: Комфорт')
                data=report(row)
                self.assertEqual(data['taxiRides'][0]['amount'],59500)
                self.assertFalse(data['operations'])
                self.assertNotIn('Фонарный',str(standalone.snapshot(data)))

    def test_yandex_go_bike_does_not_double_count(self):
        taxi=msg('taxi.yandex.ru','Отчёт о поездке','Тариф: Эконом. Время в пути 12 мин',10002)
        bike=msg('go.yandex.ru','Отчёт о поездке','Тариф: Велосипед. Пробег 5 км')
        data=report(taxi,bike)
        self.assertEqual(len(data['taxiRides']),1)
        self.assertEqual([x['mode'] for x in data['cityRides']],['bike'])
        self.assertEqual(standalone.snapshot(data)['cityRides'],data['cityRides'])

    def test_ride_reference_and_no_invented_vehicle(self):
        rows=[msg('whoosh.bike','Аренда № 7242 завершена'),
              msg('whoosh.bike','Итоги аренды №7242','Длительность 15 мин',10002),
              msg('urent.ru','Аренда № 7242 завершена','Транспорт: самокат',10003),
              msg('velobike.ru','Аренда № 7356 завершена','',10004)]
        data=report(*rows)
        self.assertEqual(sorted(r['mode'] for r in data['cityRides']),['bike','rental','scooter'])
        self.assertNotIn('7242',str([s['subject'] for s in data['sources'].values()]))
        self.assertEqual(len(data['mailLinks']),3)

    def test_two_fiscal_formats(self):
        fiscal='Приход. {}. Итого 82 ₽. ФН 1122 ФД 3456 ФП 7323'
        bike=msg('ofd.yandex.ru','Кассовый чек',fiscal.format('1. Аренда велосипеда'))
        whoosh=msg('ofd.ru','Ваш чек',fiscal.replace('3456','3457').format(
            'ВУШ. Начало поездки с Whoosh. Поминутный тариф Whoosh. Арендная плата'),10002)
        data=report(bike,whoosh,dict(bike,id='10003'))
        self.assertEqual(sorted(r['mode'] for r in data['cityRides']),['bike','rental'])
        self.assertFalse(data.get('marketOrders'))
        self.assertFalse(data.get('shopRecords'))

    def test_reject_noise(self):
        rows=[msg('whoosh.bike',s) for s in ['Продлите подписку','Удержание за поездку','Бронирование завершено',
            'Отчёт о поездках за месяц','Поездка отменена','Промокод. Спасибо за поездку','Штраф. Итоги аренды']]
        rows+=[msg('citydrive.ru.example','Аренда завершена'),msg('samokat.ru','Аренда завершена'),
               msg('taxi.yandex.ru','Отчёт о поездках за месяц'),
               msg('whoosh.bike','Аренда завершена','Аренда отменена'),
               msg('ofd.ru','Кассовый чек','Приход. Абонемент. Аренда велосипеда. Итого 899 ₽. ФН 12 ФД 13'),
               msg('citydrive.ru','Аренда завершена',sent=True),msg('go.yandex.ru','Поездка на самокате завтра')]
        for row in rows:
            with self.subTest(subject=row['subject']):
                data=report(row)
                self.assertFalse(data.get('cityRides') or data.get('taxiRides'))

    def test_promo_in_taxi_footer_does_not_change_transport(self):
        data=report(msg('go.yandex.ru','Отчёт о поездке','Тариф: Эконом. Попробуйте прокат самоката'))
        self.assertEqual(len(data['taxiRides']),1)
        self.assertFalse(data.get('cityRides'))


class PriorityTests(unittest.TestCase):
    class API:
        _tools={_SEARCH:True}
        def _schema(self,_):
            props={k:{'type':'string'} for k in ('subject_query','body_query','date_from','date_to')}
            return _Schema({'type':'object','properties':dict(props,limit={'type':'integer'})})
        def _call(self,tool,params):
            if params['body_query']!='Яндекс Лавка':return {'items':[]}
            return {'items':self.rows[-4:]}

    @patch('mail_lens.mailbox.time.sleep')
    def test_search_only_prioritizes_already_read_ids_in_scope(self,_):
        api=self.API()
        rows=[msg('ofd.ru','Кассовый чек',n=i) for i in range(50)]
        rows[-2]['is_read']=False
        rows[-1]['sent']=True
        api.rows=rows+[msg('ofd.ru','Чек',n=7000)]
        stats={}
        target=mailbox._focus(api,rows,12,DAY,stats)
        self.assertEqual(target,{'47':'Яндекс Лавка'})
        self.assertEqual(mailbox.shortlist(rows,12,focus=target)[0]['id'],'47')
        self.assertEqual(mailbox._focus(api,rows,0,DAY,{}),{})
        with patch.object(api,'_call',side_effect=YandexError('Недоступно')):
            self.assertEqual(mailbox._focus(api,rows,12,DAY,stats),{})
            self.assertTrue(stats['priority_stopped'])
