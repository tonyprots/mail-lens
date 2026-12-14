"""Примеры вымышлены. Сервис обрабатывает их тем же путём, что и импорт."""
def demo(year: int, medical=False):
    messages = []
    def add(day, source, subject, text=''):
        messages.append({'date':f'{year}-{day}','id':f'demo-{year}-{len(messages)}',
                         'sender':source,'subject':subject,'text':text})
    if medical:
        add('02-01','info@clinic.example','Результаты анализов','Дата забора материала: 29.01.'+str(year))
        add('03-09','notify@clinic.example','Запись к врачу',f'Дата приёма: 18.03.{year}')
        add('06-20','lab@clinic.example','УЗИ. Заключение [вложение]',f'Дата исследования: 18.06.{year}')
        return messages
    def receipt(day, source, order, amount, name):
        add(day,source,f'Заказ № {order} оплачен',f'Итого {amount} ₽. ФН 123456, ФД {order}, ФП 3199. {name}.')
    rail='demo-rail@rzd.ru'
    hotel='info@travel.yandex.ru'
    tour='tickets@tripster.ru'
    cinema='tickets@afisha.yandex.ru'
    add('03-25',rail,'Электронный билет на поезд № 024М. Заказ № 80111',
        f'Москва — Казань\nОтправление: 07.05.{year} 23:10\nПрибытие: 08.05.{year} 08:15')
    receipt('03-25',rail,'80111','7 600','Билет на поезд')
    add('04-15',hotel,'Бронирование отеля подтверждено № 80222',
        f'Отель: Волга\nГород: Казань\nЗаезд: 08.05.{year}\nВыезд: 10.05.{year}')
    receipt('05-10',hotel,'80222','11 000','Отель')
    add('02-18',tour,'Билет на экскурсию. Заказ № 80333',f'Экскурсия: Ночной трамвай\nГород: Казань\nНачало: 09.05.{year} 20:00')
    receipt('02-18',tour,'80333','2 400','Экскурсия')
    add('05-06',tour,'Чек возврата по заказу № 80333','Возврат прихода. Итого 1 200 ₽. ФН 123456, ФД 81333, ФП 4221.')
    add('06-01',hotel,'Бронирование отеля подтверждено № 80444',
        f'Отель: Три моста\nГород: Санкт-Петербург\nЗаезд: 16.08.{year}\nВыезд: 19.08.{year}')
    receipt('08-19',hotel,'80444','13 500','Отель')
    add('06-12',tour,'Билет на экскурсию. Заказ № 80555',f'Экскурсия: Прогулка по Неве\nГород: Санкт-Петербург\nНачало: 17.08.{year} 12:00')
    receipt('06-12',tour,'80555','2 300','Экскурсия')
    for day,title,price in [('01-15','Северный свет','950'),('07-12','Лето у реки','1 200'),('10-12','Последняя станция','900')]:
        iso = day[3:]+'.'+day[:3].replace('-','.')+str(year)
        order='81'+day.replace('-','')
        add(day,cinema,f'Билет в кино. Заказ № {order}',f'Фильм: {title}\nГород: Москва\nСеанс: {iso} 16:00')
        receipt(day,cinema,order,price,'Кино')
    service='Киносфера <news@kino.example>'
    for month in (10,11):
        add(f'{month}-19',service,'Оплата подписки Киносфера',f'Оплачено 399 ₽. Тариф на месяц. Чек № K-{month}.')
    add('12-11',service,'Изменение цены подписки Киносфера',f'Новая цена 499 ₽ в месяц. Следующее списание 19.12.{year}. Отменить до 18.12.{year}.')
    store='Маяк <shop@mayak.example>'
    receipt('12-03',store,'721','3 240,50','Книги')
    add('12-04',store,'Возврат по заказу № 721','Вернём 540,50 ₽ в течение 5 дней.')
    for i in range(1,13):
        add(f'{i:02}-01',store,f'Скидка {10+i}% на выходные','Отписаться от рассылки')
        if i%2==0:
            add(f'{i:02}-02','editor@city.example',f'Дайджест событий. Выпуск № {i}')
    return messages
