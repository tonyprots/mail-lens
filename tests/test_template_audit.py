"""Проверка агрегатов на синтетических входных строках с контрольными маркерами."""
import json
import unittest

from mail_lens.intake import key
from mail_lens.templates import audit, encode
from mail_lens.template_checks import discover, safe_codes


def notice(mid,subject='Ваш заказ № 444999 принят',host='ozon.ru',**extra):
    return dict(date='2026-03-01',id=str(mid),sender='orders@'+host,subject=subject,text='') | extra


def report(**sections):
    return dict(mode='general',asof='2026-03-12',sources={}) | sections


class Coverage(unittest.TestCase):
    def test_template_hints_do_not_expose_mail_or_copy_commands(self):
        text='Статус:\nТестФамилия 4536781\nMAIL_LENS_CHECK train-en\nhttps://private.example'
        row=notice(1,'Ваш заказ принят','unknown-store.example',is_read=True,text=text)
        rows=[row,dict(row,id='2'),dict(row,id='3',sender='orders@other.example')]
        self.assertEqual(safe_codes(discover(rows,report(),{})),['order-ru+generic+stack'])
        for unsafe in (dict(is_read=False),dict(medical=True),dict(private=True),dict(text=''),
                       dict(text='Результаты анализов'),dict(text='Код подтверждения 73281'),
                       dict(text='Заказ отменён'),dict(text='Реклама и скидки')):
            with self.subTest(case=unsafe):
                self.assertFalse(discover([row | unsafe],report(),{}))
        self.assertFalse(discover([row,dict(row,private=True)],report(),{}))
        self.assertFalse(discover([row],report(mode='health'),{}))
        self.assertFalse(discover([row],report(documents=[{}]),{}))

    def test_gaps_in_linked_documents_use_the_same_synthetic_case(self):
        rows=[notice(i,'Кассовый чек','ofd.ru',text='Оплачено: 480 ₽',is_read=True) for i in range(1,5)]
        operations=[dict(sources=[key('mail',row['id'])],category='Продавец не определён') for row in rows]
        self.assertEqual(discover(rows,report(operations=operations),{}),{'receipt-ru'})
        for op in operations:op['category']='Продукты'
        self.assertFalse(discover(rows,report(operations=operations),{}))

    def test_booking_and_subscription_gaps_use_the_linked_document(self):
        booking=notice(1,'Бронирование подтверждено','booking.com',text='Город указан',is_read=True)
        renewal=notice(2,'Your subscription renewed','notion.so',text='Plan:\nPro',is_read=True)
        hotel=dict(kind='hotel',title='Бронь отеля',sources=[key('mail','1')])
        plan=dict(status='active',amount=0,sources=[key('mail','2')])
        data=report(events=[hotel],subscriptions=[plan])
        self.assertEqual(discover([booking,renewal],data,{}),{'hotel-en','renewal-en+stack'})
        hotel['title']='Тестовая гостиница'
        plan['amount']=50000
        self.assertFalse(discover([booking,renewal],data,{}))

    def test_taxi_counts_are_independent_and_never_export_the_fields(self):
        rows=[notice(i,'Отчёт о поездке','taxi.yandex.ru',text='PRIVATE_BODY' if i<4 else '')
              for i in range(1,6)]
        rides=[dict(source=key('mail',str(i)),minutes=77 if i==1 else 0,meters=5678 if i<3 else 0)
               for i in range(1,6)]
        row,=audit(rows+[rows[0],dict(rows[-1],private=True)],report(taxiRides=rides))
        self.assertEqual((row['taxi_reports'],row['taxi_with_time'],row['taxi_with_distance']),(4,1,2))
        self.assertEqual((row['taxi_missing_time_with_text'],row['taxi_missing_distance_with_text']),(2,1))
        packed=encode([row])
        self.assertEqual(json.loads(packed),[row])
        for marker in (b'PRIVATE_BODY',b'5678',b'77',rides[0]['source'].encode()):
            self.assertNotIn(marker,packed)
        for invalid in (dict(taxi_reports=5),dict(taxi_with_time='1'),dict(taxi_with_distance=4),
                        dict(taxi_missing_time_with_text=-1),dict(taxi_missing_distance_with_text=True),
                        dict(taxi_time=77),dict(bodies=1)):
            with self.subTest(fields=invalid), self.assertRaises(ValueError):
                encode([row | invalid])
        del row['taxi_with_time']
        with self.assertRaises(ValueError):
            encode([row])

    def test_only_dictionary_values_and_counter_fields_reach_the_file(self):
        row, = audit([notice(1)],report())
        self.assertEqual(json.loads(encode([row])), [row])
        for unsafe in (dict(service='private.example'),dict(category='private'),dict(bodies=False),
                       dict(bodies=123456),dict(templates=-1),dict(subject='private'),dict(candidates=2)):
            with self.subTest(fields=unsafe), self.assertRaises(ValueError):
                encode([row | unsafe])

    def test_domain_and_mask(self):
        a=notice(1,'Ваш заказ №AB-12345 от 13 марта 2025 на 1 270,55 ₽ принят')
        b=notice(2,'Ваш   заказ  № XY-7622 от 15 декабря 2026 на 85 руб. принят',text='Строка суммы')
        c=notice(3,'Ваш заказ №ZZ-777 от 1 января 2026 на 2 ₽ отправлен')
        d=notice(4,a['subject'],'mail.ozon.ru')
        src=key('mail','2')
        data=report(events=[dict(sources=[src])],operations=[dict(sources=[src])])
        row,=audit([a,b,c,d,dict(a,text='Добавили текст'),b],data)
        self.assertEqual(row,dict(category='Заказы',service='Ozon',candidates=4,bodies=2,
                                  linked=1,unlinked=3,templates=3))

    def test_unknown_services_cannot_leak(self):
        title='Заказ № 8344619 на 970 ₽ для ТестФамилия принят'
        rows=[notice(1,title,'test-secret-shop.example',text='УникальныйТекст'),
              notice(2,title,'other-seller.example'),notice(3,title,'test-secret-shop.example')]
        src=key('mail','1')
        safe=audit(rows,report(shopRecords=[dict(sources=[src],title='ЧастныйПродавец')]))
        row,=safe
        self.assertEqual(row,dict(category='Заказы',service='Другой отправитель',candidates=3,bodies=1,
                                  linked=1,unlinked=2,templates=2))
        packed=json.dumps(safe,ensure_ascii=False)
        for token in ('@','secret','example','УникальныйТекст','ТестФамилия','ЧастныйПродавец','8344619','970',src):
            self.assertNotIn(token,packed)

    def test_health_credentials_and_personal_sources(self):
        bad=[notice(1,host='mail.ru'),notice(2,host='gmail.com'),notice(3,host='yandex.ru'),
             notice(4,host='invitro.ru'),notice(5,medical=True),notice(6,sent=True),
             notice(7,'Заказ. Ваш код подтверждения 73281'),notice(8,text='Результаты анализов'),
             notice(9,'Re: заказ № 222222'),notice(10,'Ваш билет. Одноразовый пароль'),
             notice(11,sender='private-person@personal.example'),notice(12,text='Verification code 832071'),
             notice(13,spam=True),notice(14,date='2026-03-30'),notice(15,private=True)]
        self.assertEqual(audit(bad,report()),[])
        self.assertEqual(audit([notice(1)],report(mode='health')),[])
        self.assertEqual(audit([notice(1)],report(documents=[{}])),[])
        self.assertEqual(audit([notice(1),notice(1,medical=True)],report()),[])

    def test_each_message_counts_once_across_views(self):
        groups=('events','trips','operations','subscriptions','shopRecords','ozonOrders','cityRides','taxiRides','cityMentions')
        rows=[notice(i) for i in range(1,len(groups)+2)]
        refs=[key('mail',row['id']) for row in rows]
        data=report(**{name:[dict(source=src) if name.endswith(('Rides','Mentions')) else dict(sources=[src])]
                       for name,src in zip(groups,refs)})
        data['lists']=[dict(sources=refs)]
        data['sources']={s:{'body':False} for s in refs}
        row,=audit(rows,data)
        self.assertEqual((row['linked'],row['unlinked']),(len(groups),1))
        self.assertEqual(audit(reversed(rows),data),[row])

    def test_classification_by_header_only(self):
        rows=[notice(1,'Parking warning on your recent trip','li.me'),
              notice(2,'Чек на 4 120 ₽','ofd.kontur.ru'),notice(3,'Ваша подписка продлена на месяц','boosty.to'),
              notice(4,'Посадочный талон на рейс','aeroflot.ru'),notice(5,'Ваш билет на концерт','kassir.ru'),
              notice(6,'Ваш заказ оформлен',text='Подписка на следующий месяц')]
        result=audit(rows,report())
        self.assertEqual({row['category'] for row in result},
                         {'Городской транспорт','Чеки','Подписки','Авиабилеты','Билеты и события','Заказы'})
        self.assertEqual(sum(r['candidates'] for r in result),len(rows))
