"""Дополняем отчёт из локальных подтверждений. Даты прогнозов не становятся оплатами."""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
import re
from statistics import median_low

from . import admissions, health, newsletters, memberships, retail
from .finance.extract import extract, unpriced_document
from .finance.ledger import operations
from .finance.renewals import history, receipt_description, plan as renewal_plan
from .finance.subscriptions import _BILL, _CANCEL, _CYCLES, _FOOTER, _NEWS, _PLAN, _guess_cycle, _when, renewal_terms
from .finance import plan_changes, taxi
from .finance.receipts import avito_payment, booking_category, gateway, line_items, settled_by_advance, wallet_payment
from .intake import key, normalize
from .profile import _classify, _ROLE

_CANDIDATE = re.compile(r'\bчек\b|квитанц|списан|подписк|оплачен|возврат|плат[её]ж|оплат[аи]|продл[её]н|абонемент|сбер[ -]?прайм|membership|subscription|receipt|invoice|refund|renewal|boosty|иви\b|\bivi\b',re.I)
_IGNORE = re.compile(r'^(?:re:|fw:|fwd:|ответ:)|рассылк|одноразов|авторизац|подтверждени[ея] входа|безопасност|парол|код для|кредитн|выписк|получите|выиграйте|купи[ть]|оформите|verification|password|login',re.I)
_RECEIPT_HOST = re.compile(r'(^|\.)(?:ofd|pofd|konturcheck|checkkontur|taxcom-check|ofdt|ofd1|ofd-ya|ofd-yandex|1-ofd|yandexofd|platformaofd|taxcom|atol|kontur-f|ofdru|evotor|ofdplus|ofd-tandem|yoomoney|money\.yandex|yookassa|cloudpayments|robokassa|stripe|check-online)\.',re.I)
_PAID = re.compile(r'успешн\w* (?:оплат|платеж|продл|списан)|продлен[аоы]?\b|подписк\w*.{0,30}активирова|платеж прошел|подписк\w*.{0,25}оплачен|списан[ыо]|оплата прошла|абонемент.{0,30}(?:активирован|оплачен)|(?:subscription|membership) (?:was |has been )?renewed|payment received')
_FAILED = re.compile(r'не удалось|не прош[её]л|отказ|не продлен|отклонен|неуспешн|не списан|failed|declined|could not charge|недостаточно средств|истекла|закончилась')
_ENDED = re.compile(r'(?:подписк\w*|продлени\w*).{0,36}(?<!не )(?:отменен|отключен|прекращен)|автопродление выключено|subscription (?:was )?cancel+ed\b')
_PLAN_WORD = re.compile(r'подписк|автопродлени|автоплатеж|продление тарифа|ежемесячн\w* (?:оплат|списан)|subscription|renewal|membership|(?:monthly|annual|yearly) plan|абонемент|сбер[ -]?прайм\b')
_ENGLISH_PAYMENT = re.compile(r'\b(?:invoice|receipt|payment|subscription|membership|charged|refund(?:ed)?|paid)\b',re.I)
_REMINDER = re.compile(r'будет (?:автоматически )?продлен|скоро (?:продл|списан)|напоминание о продлении|will (?:be )?renew')
_NOISE = re.compile(r'^(?:сервис|notify|support|news|info|notification[s]?|billing|mail|payment[s]?|email|no.?reply|robot|noreply|check|receipt[s]?|of(d|dt)|of(d|dt)\.ru|отправитель)$',re.I)
_RULES = [
    ('Epic Growth','Подписки',r'\b(?:epic[ .-]?growth|эпик[ -]?гроу[зс])\b|\bepic\+'),
    ('Бюро Горбунова','',r'бюро (?:артема )?горбунова|bureau\.ru\b|artgorbunov\.ru\b'),
    ('Эрарта','Культура',r'\b(?:эрарт[аыуе]|erarta)\b'),
    ('СберПрайм','Подписки',r'\b(?:сбер[ -]?прайм|sber[ -]?prime)\b'),
    ('Boosty','Подписки',r'\b(?:boosty|бусти|буст[ие]й)\b'),
    ('Иви','Кино',r'\b(?:иви|ivi)\b'),
    ('Яндекс Плюс','Подписки',r'яндекс[ .-]*плюс|yandex[ .-]*plus|plus\.yandex'),
    ('Яндекс 360','Подписки',r'(?:яндекс|yandex)[ .-]*360'),
    ('Кинопоиск','Кино',r'кинопоиск|kinopoisk'),
    ('Яндекс Афиша','Культура',r'яндекс[ .-]*афиша|afisha\.yandex|городские зрелищные кассы'),
    ('Яндекс Путешествия','Поездки',r'яндекс[ .-]*путешеств|travel\.yandex'),
    ('Яндекс Go','Такси',r'яндекс[ .-]*(?:go|такси)|yandex[ .-]*(?:go|taxi)|яндекс\.го|яндекс\.такси'),
    ('Яндекс Еда','Еда',r'яндекс[ .-]*(?:еда|еды)|яндекс\.еда|яндекс[ .-]*е[дт]а|яндекс\.еды|eda\.yandex'),
    ('Яндекс Лавка','Продукты',r'яндекс[ .-]*лавк|lavka\.yandex'),
    ('Яндекс Маркет','Покупки',r'яндекс[ .-]*маркет|маркет\.яндекс|market\.yandex'),
    ('РЖД','Дорога',r'\bржд\b|российские железные дороги|федеральная пассажирская компания'),
    ('Ozon','Покупки',r'\b(?:ozon|озон|интернет решения)\b'),
    ('Wildberries','Покупки',r'wildberries|вайлдберриз|рвб\b'),
    ('Лабиринт','Книги',r'лабиринт|labirint'),
    ('Литрес','Книги',r'литрес|litres'),
    ('Синхронизация','Образование',r'синхронизация|synchronize\.ru'),
    ('Самокат','Продукты',r'\bсамокат\b|умный ритейл'),
    ('ВкусВилл','Продукты',r'вкусвилл|vkusvill'),
    ('Пятёрочка','Продукты',r'пятерочк|агроторг'),
    ('Перекрёсток','Продукты',r'перекресток'),
    ('Магнит','Продукты',r'\bмагнит\b|\bтандер\b'),
    ('Аэрофлот','Дорога',r'аэрофлот|aeroflot'),
    ('МТС','Связь',r'\bмтс\b|мобильные телесистемы'),
    ('Билайн','Связь',r'билайн|вымпелком'), ('МегаФон','Связь',r'мегафон'),
    ('Every Lounge','Аэропорты',r'every[ .-]?lounge'),
    ('','Аэропорты',r'бизнес[ -]зал|аэропорт|airport lounge'),
    ('','Продукты',r'супермаркет|гипермаркет|продукт(?:ы|овый)|бакалея|молоко|овощи'),
    ('','Еда',r'кофейн|капучино|ресторан|кафе\b|латте|бургер|пицц|суши\b|шаурма'),
    ('','Транспорт',r'метрополитен|транспортн\w+ карт|тройк[аи]|парковк|каршеринг|велопрокат|проездной'),
    ('','Автомобиль',r'азс\b|бензин|автозапчаст|автосервис|топлив|заправк'),
    ('','Дом и связь',r'жкх|коммунальн|электроэнерги|водоканал|интернет-провайдер|ростелеком'),
    ('','Техника',r'электроник|компьютер|ноутбук|смартфон|наушник'),
    ('','Одежда',r'одежд|обувь|кроссовк|платье|брюки|футболк|джинсы'),
    ('','Образование',r'обучени|образовани|вебинар|лекци[яию]|репетитор'),
    ('','Онлайн-сервисы',r'хостинг|доменн|программное обеспечение|хранилище|cloud computing'),
    ('','Культура',r'концерт|выставк|музе[йяе]|театр|спектакл|фестивал|балет'),
    ('','Доставка',r'курьерск|почтовые услуги|пересылк|сдэк'),
]
_RULES=[(title,category,re.compile(rx)) for title,category,rx in _RULES]
_CATEGORIES={
    'Яндекс Go':'Такси','Яндекс Драйв':'Транспорт','Tripster':'Экскурсии','Sputnik8':'Экскурсии',
    'Литрес':'Книги','Кинопоиск':'Кино','Иви':'Кино','Okko':'Кино','START':'Кино','KION':'Кино','РЖД':'Дорога','Аэрофлот':'Дорога',
    'S7 Airlines':'Дорога','Островок':'Проживание','Booking.com':'Проживание','Airbnb':'Проживание',
    'МТС':'Связь','МегаФон':'Связь','Билайн':'Связь','Т2':'Связь','Ростелеком':'Связь',
    'Яндекс Маркет':'Покупки','Яндекс Плюс':'Подписки','Ozon Travel':'Поездки','Яндекс Афиша':'Культура','Кассир.ру':'Культура',
    'Яндекс Заправки':'Автомобиль','КАРО':'Кино','Ticketland':'Культура','МТС Live':'Культура',
}
_EVENT={'hotel':'Проживание','flight':'Дорога','train':'Дорога','transport':'Дорога',
        'cinema':'Кино','excursion':'Экскурсии','culture':'Культура'}
_KUPITRIP = re.compile(r'\b(?:kupi[\s._-]*trip|купи[\s._-]*трип)\b',re.I)


def receipt_hint(domain,subject,text=''):
    """Проверяем только известные названия и типы покупок. Сумма не доказывает связь."""
    host=domain.strip().casefold()
    subject=subject[:480]
    text=text[:48000]
    if (_IGNORE.search(subject) or newsletters.is_promo(subject)
            or health.is_health(dict(sender='billing@'+host,subject=subject,text=text))):
        return '',''
    head=retail._words(subject)
    if reservation:=booking_category(host,head):
        return _RECEIPT_LABELS[reservation],reservation
    intermediary=bool(memberships._PROCESSOR.search(host) or retail._CASHBOX.search(host))
    seller=''
    site=''
    if intermediary:
        if retail._NEG.search(head) or re.search(r'\b(?:подарок|бонус\w*) за чек\b',head):return '',''
        if retail._SITE_RECEIPT.fullmatch(head):
            site=retail.receipt_site(head,text)
            if not site:return '',''
            if _classify(site,'')[0]=='Авито':return avito_payment(subject,text)
        if retail.has_receipt(host,subject,text):
            names,entities,seller=retail.seller_details(head,text)
            if len(names|{name for name,_ in entities})>1 or len(entities)>1:return '',''
            if entities:
                entity=entities.pop()
                return avito_payment(subject,text) if entity[0]=='Авито' else entity
            if names and (shop:=retail.receipt_shop(host,subject,text)):
                return shop,retail.expense_category(shop)
    if not (_CANDIDATE.search(subject) or _ENGLISH_PAYMENT.search(subject)
            or retail.has_receipt(host,subject,text)):return '',''
    if (item:=line_items(subject+'\n'+text))[1]:
        return item
    from .culture import provider
    venue,kind=provider(site or host)
    if venue:
        return venue+' · Билеты',kind if kind in ('Кино','Экскурсии','Театр') else 'Культура'
    if site or not intermediary:
        name,_,group=_classify(site or host,'') or ('','','')
        if name in _CATEGORIES and not (site and _CATEGORIES[name]=='Подписки'):return name,_CATEGORIES[name]
        if group in ('Еда','Покупки') and name in retail.RECEIPT_SELLERS:return name,retail.expense_category(name)
        return '',''
    if re.search(r'\b(?:тикетс ?клауд|ticketscloud)\b',seller):
        return 'Ticketscloud · Билеты','Культура'
    hints={(name,cat) for name,cat,rule in _RULES if name and cat and cat!='Подписки'
           and name not in retail._NAMES and rule.search(seller)}
    return hints.pop() if len(hints)==1 else ('','')


def _merchant(host,words,subject='',text=''):
    """Название берём из справочника. Не раскрываем произвольный текст продавца."""
    if _KUPITRIP.search(host):
        return 'Услуги KupiTrip','Услуги'
    if reservation:=booking_category(host,subject):
        return _RECEIPT_LABELS[reservation],reservation
    digital,category=memberships.digital_item(host,words)
    if digital:return digital,memberships.expense_category(digital,category)
    product=memberships.receipt_plan(host,words) or memberships.product(words)
    if product:
        return product,'Подписки'
    if entry:=admissions.payment_hint(words):
        return entry,'Культура'
    online=memberships.online_service(host,words)
    if online:
        return online,'Подписки' if memberships.online_plan(words) else memberships.expense_category(online,'Онлайн-сервисы')
    wallet=wallet_payment(host,words)
    if wallet is not None:return wallet[:2]
    if host.endswith('.mail.ru') and re.search(r'\bmail[ -]?space\b',words):
        return 'Mail Space','Подписки'
    service=receipt_description(_FOOTER.split(words[:2200],1)[0]) if _RECEIPT_HOST.search(host) or 'кассовый чек' in words[:300] else ''
    if service:
        return ('Epic Growth' if service=='Подписка Epic+' else service),'Подписки'
    from .culture import provider
    venue,_=provider(host)
    if venue and re.search(r'\b(?:покупка билетов|электронные билеты|ваши билеты)\b',words[:800]):
        return venue+' · Билеты','Культура'
    brand=_classify(host,'')
    intermediary=bool(_RECEIPT_HOST.search(host) or host=='check.yandex.ru' or host.endswith('.check.yandex.ru'))
    known=brand and brand[2]!='Другие сервисы' and not intermediary
    if known and brand[0] not in ('Яндекс Пэй','ЮMoney','PayPal','Google','Apple'):
        name=brand[0]
        if name=='Авито' and _CANDIDATE.search(subject):
            return avito_payment(subject,text)
        if name=='СберЗвук' and memberships.subscription_notice(words):
            return 'Звук','Подписки'
        cat=_CATEGORIES.get(name,brand[2] if brand[2] in ('Поездки','Еда','Покупки','Дом и связь') else '')
        return name,cat
    if intermediary:
        name,cat=receipt_hint(host,subject,text)
        return name or 'Кассовый чек',cat
    clean=re.split(r'вы получили|управлять рассылкой|принимаем к оплате|способ оплаты|оператор фискальных данных',words)[0][:2200]
    for name,cat,rule in _RULES:
        if rule.search(clean+' '+host):
            return name,cat
    return (brand[0] if brand else ''),''


def _evidence(rows,report,notices=None):
    marks={src for g in ('operations','subscriptions') for item in report[g] for src in item['sources']}
    result={}
    ride_sources={}
    rides={}
    for raw in rows:
        if raw.get('sent') or raw.get('medical') or not raw.get('id'):continue
        subject=str(raw.get('subject') or '')[:480]
        if _IGNORE.search(subject) or newsletters.is_promo(subject):continue
        if not (raw.get('text') or _CANDIDATE.search(subject) or _ENGLISH_PAYMENT.search(subject) or 'поездк' in subject.casefold()
                or memberships.plan_header(newsletters.address(raw.get('sender') or '').partition('@')[2],subject)
                or memberships.candidate(subject) or memberships.one_time(memberships.clean(subject))):continue
        sender=newsletters.address(raw.get('sender') or '')
        local,_,host=sender.partition('@')
        if not host or health.is_health(raw):continue
        brand=_classify(host,local)
        store=retail.receipt_shop(host,subject,raw.get('text') or '')
        if not brand and not store:continue
        if (not store and brand[2]=='Другие сервисы' and not _ROLE.match(local)
            and not (_RECEIPT_HOST.search(host) or memberships._PROCESSOR.search(host))
            and host.split('.')[-2] not in ('boosty','ivi')):continue
        try:
            row=normalize(raw)
        except (ValueError,TypeError,OverflowError,UnicodeError):
            continue
        if row['date']>report['asof'] or row['id'] in result:continue
        if taxi.report_subject(host,subject):
            src=row['id']
            if src not in rides or row['text']:
                rides[src]=taxi.details(src,row['date'],row['text'])
                ride_sources[src]=dict(date=row['date'],domain=host,subject='Отчёт о поездке',body=bool(row['text']))
            continue
        item=extract(row)
        name,cat=(store,retail.expense_category(store,item.category)) if store else _merchant(host,item.words,row['subject'],row['text'])
        if item.order_seller and gateway(host):
            name,cat=item.order_seller,retail.expense_category(item.order_seller)
        if notices is not None and not item.amount and row['id'] not in marks:
            kind=unpriced_document(row,item)
            if kind:
                from .templates import safe_header
                if safe_header(raw):notices[row['id']]=kind
        result[row['id']]=(item,host,name,cat,row['subject'],bool(row['text']))
    if rides:
        report['taxiRides']=list(taxi.unique_rides(rides.values()))
        # Отчёт о поездке может содержать ссылку на чек. Это не второй чек.
        report['operations'][:]=[o for o in report['operations'] if not set(o['sources']).issubset(rides)]
        for ride in report['taxiRides']:
            src=ride['source']
            report['sources'][src]=ride_sources[src]
    for src in marks-result.keys()-rides.keys():
        old=report['sources'].get(src)
        if not old or not old['domain'] or _IGNORE.search(old['subject']): continue
        row=dict(id=src,date=old['date'],sender='info@'+old['domain'],subject=old['subject'])
        item=extract(row)
        name,cat=_merchant(old['domain'],item.words,old['subject'])
        result[src]=(item,old['domain'],name,cat,old['subject'],old['body'])
    return result


def _add_source(report,source,data):
    if source in report['sources']:return
    from .engine import safe_title
    item,host,_,_,subject,body=data[source]
    report['sources'][source]=dict(date=item.day.isoformat(),domain=host,subject=safe_title(subject),body=body)


_RECEIPT_LABELS={
    'Культура':'Культурное событие','Кино':'Билет в кино','Экскурсии':'Экскурсия',
    'Аэропорты':'Услуги аэропорта','Продукты':'Покупка продуктов','Книги':'Покупка книг',
    'Транспорт':'Оплата транспорта','Автомобиль':'Расходы на автомобиль',
    'Одежда':'Покупка одежды','Проживание':'Проживание в отеле','Дорога':'Поездка',
    'Подписки':'Оплата подписки','Образование':'Оплата обучения','Доставка':'Услуги доставки',
    'Еда':'Заказ еды','Такси':'Поездка на такси','Связь':'Услуги связи',
}


def _cancelled_stays(report):
    """Отмена брони не отменяет оплату. Сверяем только письма одной брони."""
    from .life.international import property_name
    stays={e['id']:e for e in report['events'] if e['kind']=='hotel' and e['status']=='cancelled'}
    if not stays:return
    refunds=defaultdict(list)
    for op in report['operations']:
        if op.get('refund_of'):refunds[op['refund_of']].append(op)
    for op in report['operations']:
        stay=stays.get(op.get('event'))
        if not stay or op['category']!='Проживание' or not set(op.get('sources',())).intersection(stay.get('sources',())):
            continue
        if title:=property_name(stay.get('title','')):op['title']=title
        if op['status']!='confirmed' or op['amount']<=0:continue
        op['reason']='Оплата подтверждена. Бронь отменена.'
        matches=refunds[op['id']]
        if len(matches)!=1:continue
        refund=matches[0]
        if (refund['event']==stay['id'] and refund['status']=='pending' and
                refund['currency']==op['currency'] and refund['amount']==-op['amount']):
            op.update(reason='Бронь отменена. Запрошен возврат всей суммы.',
                      action='Проверьте по выписке, вернулись ли деньги.')


def describe_operations(report):
    """Место и маршрут берём только из уже сопоставленного билета или брони."""
    events={e['id']:e for e in report['events'] if e['status'] in ('planned','changed')}
    for op in report['operations']:
        if _KUPITRIP.search(op['title']) or any(
                _KUPITRIP.search(report.get('sources',{}).get(src,{}).get('domain','')) for src in op.get('sources',())):
            op.update(title='Услуги KupiTrip',category='Услуги',event='',event_date='')
            continue
        event=events.get(op.get('event'))
        if event:
            city,origin=event.get('city',''),event.get('origin','')
            kind=event['kind']
            if kind in _EVENT:op['category']=_EVENT[kind]
            if kind=='hotel':
                from .life.postcards import _hotel_title
                title=_hotel_title(event.get('title',''))
                if not title or title in ('Бронь отеля','Бронирование','Отель'):title='Проживание'
                op['title']=title+' · '+city if city and city.casefold() not in title.casefold() else title
                continue
            if kind in ('train','flight','transport') and city:
                mode={'train':'Поезд','flight':'Перелёт','transport':'Поездка'}[kind]
                op['title']=mode+' · '+(origin+' → ' if origin and origin!=city else '')+city
                continue
            if kind in ('cinema','excursion','culture') and event.get('specific') and event.get('title'):
                op['title']=event['title']
                if event.get('show_kind') in ('Театр','Перформансы'):
                    op['category']=event['show_kind']
                continue
        if op['title']=='РЖД' and op['category']=='Дорога':
            op['title']='Поездка с РЖД'
        if (op['title'] in ('Кассовый чек','Сервис','ОФД') or _RECEIPT_HOST.search(op['title']) or
                re.search(r'(?:^|[ .0-9-])(?:ofd|офд)(?:$|[ .0-9-])',op['title'],re.I)):
            op['title']=_RECEIPT_LABELS.get(op['category'],'Кассовый чек')
        elif op['category']=='Проживание' and re.search(r'\.[a-z]{2,}$',op['title'],re.I):
            op['title']='Бронь отеля'
    _cancelled_stays(report)


def _stay_refund_request(words,op):
    """Письмо об отмене может разбивать итог по нескольким способам оплаты."""
    from .finance.extract import _prices
    request=re.search(r'\bзапросил[аи]? возврат средств\b',words)
    if not request:return False
    clause=re.split(r'[.!?;] ',words[max(0,request.start()-80):request.start()])[-1]
    if re.search(r'\b(?:не|если|бонус|к[еэ]шбэк)\b',clause):return False
    total=re.search(r'\bсумма возврата[: ]+([\d., ]{1,20}\S{1,12})',words[request.end():request.end()+500])
    price=next(_prices(total[1]),None) if total else None
    return bool(price and price.amount==-op['amount'] and price.currency==op['currency'])


def _ledger(report,data):
    seen={i for o in report['operations'] for i in o['sources']}
    known={o['id']:o for o in report['operations']}
    today=date.fromisoformat(report['asof'])
    evidence=[v[0] for v in data.values() if v[0].status and v[0].amount and
              (v[0].source in seen or v[0].balance_payment or _ENGLISH_PAYMENT.search(v[0].words[:430])
               or _RECEIPT_HOST.search(v[1]) and re.search(r'\b(?:чек|квитанция об оплате|успешный платеж)\b',v[0].words[:430])
               or re.search(r'кассовый чек|электронный чек|чек (?:по|от|на|за|№)|оплачен|оплата прошла|'
                            r'платеж (?:выполнен|прошел|проведен|получен|завершен)|списано|заплатили|чек возврата',v[0].words[:430]))]
    ledger=report['operations']
    extracted=operations(sorted(evidence,key=lambda x:(x.day,x.source)),today)
    for op in sorted(extracted,key=lambda o:o['amount']<0):
        if current:=known.get(op['id']):
            # Вторая выборка может выявить повтор уже учтённого чека.
            if (current['status']=='confirmed' and op['status']=='review'
                    and set(current['sources']).issubset(op['sources'])):
                current.update(status='review',reason=op['reason'],action=op['action'])
            continue
        if seen.intersection(op['sources']) or op['status']!='confirmed':continue
        if op['amount']<0 and known.get(op['refund_of'],{}).get('status')!='confirmed':continue
        op.pop('order',None)
        for src in op['sources']:_add_source(report,src,data)
        op.update(event='',event_date='')
        known[op['id']]=op
        seen.update(op['sources'])
        ledger.append(op)
    by_event={e['id']:e['kind'] for e in report['events'] if e['status'] in ('planned','changed')}
    cancelled={e['id'] for e in report['events'] if e['kind']=='hotel' and e['status']=='cancelled'}
    for op in ledger:
        if op.get('refund_of') and known.get(op['refund_of'],{}).get('status')!='confirmed':
            op['refund_of']=''
        found=[data[src] for src in op['sources'] if src in data]
        if not found:continue
        names=[v[2] for v in sorted(found,key=lambda v:(v[3]!='Подписки',not memberships.named_tier(v[0].vendor,v[2]),
                                                      not v[0].order_seller))
               if v[2] and v[2]!='Кассовый чек']
        name=next((x for x in names if '.' not in x),names[0] if names else '')
        category='Подписки' if any(v[3]=='Подписки' for v in found) else next((v[3] for v in found if v[3]),'')
        current=op['category']
        if _EVENT.get(by_event.get(op['event'])):category=_EVENT[by_event[op['event']]]
        elif current!='Без категории' and category not in ('Аэропорты','Подписки') and current!='Подписки':
            if category in ('','Поездки','Покупки','Дом и связь'):category=current
        elif current=='Подписки' and not (category in ('Покупки','Еда') and
                all(not memberships.subscription_notice(v[0].words) for v in found)):category=current
        op['category']=category or current
        label=''
        if op['category']=='Подписки' and op['status']=='confirmed':
            labels={receipt_description(_FOOTER.split(v[0].words[:2200],1)[0]) for v in found}
            labels.discard('')
            if len(labels)==1:label=labels.pop()
        op['title']=label or name or ('Кассовый чек' if any(_RECEIPT_HOST.search(v[1]) for v in found) else op['title'])
        if op['status']=='confirmed' and op['amount']>0 and found and all(
                settled_by_advance(v[0].words) for v in found):
            op.update(status='review',reason='Сумму покрывает ранее внесённый аванс. Новая оплата в чеке равна нулю.',
                      action='Сверьте с чеком предоплаты. Повторно сумма в расходы не входит.')
        if op['category']=='Без категории':op['category']='Продавец не определён' if op['title']=='Кассовый чек' else 'Нужно уточнить покупку'
        if op['status']=='pending' and op['amount']<0:
            explicit=any(re.search(r'\b(?:вернем|возвратим|будут возвращены|возврат (?:одобрен|оформлен|принят))\D{0,36}'+str(abs(op['amount'])//100)+r'\b',v[0].words)
                         and not re.search(r'кешбэк|кэшбэк|бонус|при покупке|если|до \d+ ₽',v[0].words) for v in found)
            if not explicit and op['event'] in cancelled:
                explicit=any(_stay_refund_request(v[0].words,op) for v in found)
            if not (explicit and op['refund_of']):
                op.update(status='review',refund_due='',reason='Не удалось связать возврат с конкретной оплатой.',
                          action='Сверьте с банком. Эта сумма не вычтена из расходов.')
    ledger[:]=[op for op in ledger if not (op['status']=='review' and op['amount']<0
        and not op['refund_of'] and any(re.search(r'за (?:первую )?покупку|кешбэк|кэшбэк|бонус|при покупке|вознаграждени',data[src][0].words[:230])
            for src in op['sources'] if src in data))]
    ledger.sort(key=lambda o:(o['date'],o['id']),reverse=True)



def _forecast(days):
    """Минимум три оплаты подряд по календарю или с постоянным шагом."""
    days=sorted(set(days))[-4:]
    for n in (4,3):
        if len(days)<n:continue
        dates=days[-n:]
        # У тарифа на 30 суток дата сдвигается вслед за длиной месяца.
        intervals=[(b-a).days for a,b in zip(dates,dates[1:])]
        if intervals[0] in (30,90) and len(set(intervals))==1 and dates[-1].year<9999:
            return (dates[-1]+timedelta(days=intervals[0])).isoformat(),n
        if any(12*(b.year-a.year)+b.month-a.month!=1 for a,b in zip(dates,dates[1:])):continue
        anchor=median_low(sorted(d.day for d in dates))
        if all(d.day==calendar.monthrange(d.year,d.month)[1] for d in dates):anchor=31
        if any(abs(d.day-min(anchor,calendar.monthrange(d.year,d.month)[1]))>1 for d in dates):continue
        last=dates[-1]
        year=last.year+int(last.month==12)
        month=last.month%12+1
        if year>9999:break
        return date(year,month,min(anchor,calendar.monthrange(year,month)[1])).isoformat(),n
    return '',0


def _price(item,paid):
    if paid:
        return paid['amount'],paid['currency']
    prices={(v.amount,v.currency) for v in item.prices if v.amount>0 and not v.future}
    if len(prices)==1:return next(iter(prices))
    return None,''


def _plan_key(item):
    match=_PLAN.search(item.words)
    if not match:
        match=re.search(r'(?:название тарифа|уровень подписки|подписка на автора|автор)[\s:]*[«"]([^»"\n]{1,60})[»"]',item.words)
    if match:return key('plan',match[1])
    return memberships.named_tier(item.vendor,item.title)


def _cycles(rows):
    """Когда нет номера тарифа, отделяем повторяющиеся дни оплаты одного сервиса."""
    spans=defaultdict(set)
    products=defaultdict(set)
    for r in rows:
        day=r[0].day
        if not r[6] or r[4] or r[5]:continue
        ordinal=day.day
        spans[ordinal].add((day.year,day.month))
        if r[1] or r[3]:products[ordinal].add(r[3] or (r[1],r[2]))
    regular={k for k,v in spans.items() if len(v)>=3}
    # Если имеются одновременно два устойчивых дня месяца, временные ряды
    # не следует склеивать даже при отсутствии цены в теме.
    independent={k for k in regular if any(k!=q and len(spans[k]&spans[q])>=2 for q in regular)}
    priced={r[3] or (r[1],r[2]) for r in rows if r[1] or r[3]}
    groups=defaultdict(list)
    for row in rows:
        ordinal=row[0].day.day
        identity=row[3] or (row[1],row[2])
        if not row[1] and not row[3]:
            if len(products[ordinal])==1:identity=next(iter(products[ordinal]))
            elif len(priced)==1 and not independent:identity=next(iter(priced))
        if ordinal in independent and not row[3]:
            identity=(ordinal,identity)
        groups[identity].append(row)
    return groups


def _plans(report,data):
    today=date.fromisoformat(report['asof'])
    paid={i:o for o in report['operations'] if o['amount']>0 and o['status']=='confirmed' for i in o['sources']}
    old={i:o for o in report['subscriptions'] for i in o['sources']}
    candidates=defaultdict(list)
    activated=defaultdict(list)
    changes=[]
    reminders=defaultdict(list)
    unknown_renewals=[]
    ended={}
    duplicates=set()
    for op in report['operations']:
        if op['status']!='confirmed' or op['amount']<=0 or len(op['sources'])<2:continue
        sources=[src for src in op['sources'] if src in data]
        if len(sources)<2:continue
        def rank(src):
            item,host,name,cat,subject,body=data[src]
            return (bool(memberships.named_tier(item.vendor,item.title)),bool(memberships.product(item.words)),cat=='Подписки' or item.category=='Подписки',
                    bool(_when(item,_BILL)),item.day.isoformat()==op['date'],body)
        duplicates.update(set(sources)-{max(sources,key=rank)})
    for source,(item,host,name,cat,subject,body) in data.items():
        if item.reservation:continue
        words=_FOOTER.split(item.words[:2200],1)[0]
        if memberships.one_time(words) or source in duplicates or memberships.digital_item(host,words)[0]:continue
        if not name or name=='Кассовый чек' or _NOISE.fullmatch(name) or _NEWS.search(words[:240]):continue
        if item.amount<0 or re.search(r'чек (?:на )?возврат|возврат прихода|refund receipt',words[:330]):continue
        if not paid.get(source) and not _FAILED.search(words[:240]):
            change=plan_changes.change(host,words)
            if change:
                changes.append((item.day.isoformat(),source,*change))
                if change[0]=='switch':
                    activated[change[2]].append((item.day.isoformat(),source))
                continue
            notice=plan_changes.advance_notice(item)
            if notice and notice[0]<report['asof'] and not _PAID.search(words[:240]):
                reminders[name,notice[0]].append((item,notice[1]))
                continue
        product=memberships.receipt_plan(host,words) or memberships.product(words)
        if memberships.yandex_renewal(host,subject,words) and not product and name not in ('Яндекс Плюс','Яндекс 360'):
            if not (_FAILED.search(words) or _CANCEL.search(words) or _ENDED.search(words)):
                unknown_renewals.append(dict(source=source,date=item.day.isoformat(),confirmed=True,amount=None,currency=''))
            continue
        terms=renewal_terms(item)
        activation=bool(product and not paid.get(source) and memberships.activation(subject)==product
                        and not re.search(r'\b(?:продлен[аоы]?|продлили|renewed)\b',words[:280]))
        if activation and not (
                _CANCEL.search(words) or _ENDED.search(words) or _FAILED.search(words) or _when(item,_BILL)
                or terms.get('renewal_amount') or memberships.no_charge(words)):
            activated[product].append((item.day.isoformat(),source))
            continue
        if cat in ('Покупки','Еда') and not memberships.subscription_notice(words):continue
        if not product and re.search(r'оформите|подключите|попробуйте|продлите',words[:95]) and not _PAID.search(words[:95]):continue
        previous=old.get(source)
        cancelled=bool(_CANCEL.search(words[:330]) or _ENDED.search(words[:330]) or
                       (product and re.search(r'(?<!не )(?:отменен|отключен|прекращен)',words[:150])))
        failed=bool(_FAILED.search(words[:240]))
        if memberships.no_charge(words) and not (cancelled or failed or _when(item,_BILL)):
            continue
        contract=bool(terms.get('renewal_amount') and terms.get('access_until') and _PLAN_WORD.search(words))
        confirmed=not activation and not memberships.no_charge(words) and bool(paid.get(source) or ((_PAID.search(words[:280]) or
            (product and re.search(r'продлили|подключена|активирована|списали|оплатили',words[:180])))
            and not _REMINDER.search(words[:280])))
        next_date=_when(item,_BILL)
        # Наличие цены или обычного письма с домена не означает продление.
        periodic=cat=='Подписки' and memberships.online_plan(words)
        if cat=='Онлайн-сервисы' and not (product or cancelled or memberships.online_plan(words)):continue
        if not (product or _PLAN_WORD.search(words[:320]) or periodic or cancelled or previous or
                (name=='Boosty' and confirmed)):continue
        if not (confirmed or next_date or cancelled or failed or previous or contract):continue
        if name=='Boosty' and re.search(r'донат|разовая (?:покупка|поддержка)|разовый платеж',words):continue
        if not previous and not (contract or cancelled or failed or next_date or (confirmed and (product or periodic or _PLAN_WORD.search(words)))) and not re.search(
            r'продлен|списан|подписк|платеж|оплачен|subscription|receipt|автоплатеж',words[:330]):continue
        amount,currency=_price(item,paid.get(source))
        plan=_plan_key(item)
        if previous and not body:
            if len(previous['sources'])==1 and not amount and not previous.get('previous_amount'):
                amount,currency=previous['amount'],previous['currency']
            if previous.get('status')=='cancelled' and item.day.isoformat()==max(report['sources'][s]['date'] for s in previous['sources']):
                cancelled=True
        if (cancelled or failed) and not amount:
            ended[name,plan]=max(ended.get((name,plan),date.min),item.day)
        candidates[name].append((item,amount,currency,plan,cancelled,failed,confirmed,next_date))

    # В уведомлении об отмене поставщик иногда не повторяет название тарифа.
    # Привязываем его лишь к одному однозначному тарифу этого же поставщика.
    paid_names=defaultdict(set)
    for title,rows in candidates.items():
        for item,amount,currency,plan,cancelled,failed,confirmed,next_date in rows:
            if confirmed and not cancelled and not failed and memberships.online_service(data[item.source][1],item.words):
                paid_names[item.vendor].add(title)
    for title,rows in list(candidates.items()):
        if title not in ('OpenAI','ChatGPT','Claude','Claude Max','ElevenLabs','X','Cursor','Perplexity','GitHub'):continue
        for entry in rows[:]:
            item,amount,currency,plan,cancelled,failed,confirmed,next_date=entry
            matches=paid_names[item.vendor]
            if title=='Claude Max':
                matches={name for name in matches if name=='Claude Max' or name.startswith('Claude Max ')}
            if not cancelled or plan or len(matches)!=1 or title in matches:continue
            target=next(iter(matches))
            if not any(r[0].day<=item.day and r[6] for r in candidates[target]):continue
            candidates[target].append(entry)
            rows.remove(entry)
            ended[target,'']=max(ended.get((target,''),date.min),item.day)
    plans=[]
    for name,rows in candidates.items():
        # При разных ценах без идентификатора предпочтём две серии мнимому росту цены.
        groups=_cycles(rows)
        for ident,entries in groups.items():
            entries.sort(key=lambda r:(r[0].day,r[4] or r[5],r[0].source))
            item,amount,currency,plan,cancelled,failed,confirmed,next_date=entries[-1]
            latest=item.day
            terms=renewal_terms(item)
            contract=bool(terms.get('renewal_amount') and terms.get('access_until'))
            dates=sorted({r[0].day for r in entries if r[6] and not r[4] and not r[5]})
            previous=old.get(item.source)
            # У объединённого отчёта могла быть одна карточка сразу на несколько тарифов.
            single=previous and len(groups)==1
            if single:
                if not next_date and previous['next_date'] and not previous['next_estimated']:
                    next_date=previous['next_date']
                if not amount and previous['amount'] and not previous['previous_amount'] and not contract:
                    amount,currency=previous['amount'],previous['currency']
            if not amount:
                amount,currency=next(((r[1],r[2]) for r in reversed(entries) if r[1]),(None,''))
            predicted,n=_forecast(dates)
            current_cycle=plan_changes.explicit_cycle(item.words)
            if predicted and current_cycle and current_cycle!=_guess_cycle(dates):
                predicted,n='',0
            if next_date and dates and next_date<=dates[-1].isoformat():next_date=''
            # Известный период применяем один раз. Не достраиваем пропущенные оплаты.
            if not predicted and not next_date and not failed and not cancelled:
                predicted=plan_changes.term_prediction(item,terms.get('access_until',''),confirmed)
            if plan_changes.no_forecast(item.words):
                predicted,n='',0
            estimated=not next_date and bool(predicted)
            due=next_date or predicted
            status='possible'
            cycle=current_cycle or (previous['cycle'] if single else '')
            if not cycle and contract:
                cycle=next((k for k,pattern in _CYCLES.items() if re.search(pattern,item.words)),'')
            if not cycle:
                cycle=_guess_cycle(dates)
            if not cycle:
                for entry in reversed(entries):
                    if not entry[6] or entry[4] or entry[5]:continue
                    text=_FOOTER.split(entry[0].words[:600],1)[0]
                    cycle=next((k for k,pattern in _CYCLES.items() if re.search(pattern,text)),'')
                    if cycle:break
            cadence=''
            if predicted and n:
                gaps={(b-a).days for a,b in zip(dates[-n:],dates[-n+1:])}
                cycle='quarter' if gaps=={90} else 'month'
                cadence='каждые 30 дней' if gaps=={30} else 'каждые 90 дней' if gaps=={90} else 'раз в месяц'
            reason='В письме есть сведения о платной подписке. Следующую дату оплаты определить не удалось.'
            trial=single and previous['status']=='trial'
            named=memberships.product(item.words) or (name in ('Яндекс Плюс','Яндекс 360') and
                  memberships.yandex_renewal(data[item.source][1],data[item.source][4],item.words))
            if cancelled:
                status,reason='cancelled','В письме указана отмена продления.'
            elif failed or max(ended.get((name,plan),date.min),ended.get((name,''),date.min))>=latest:
                status,reason='review','Есть уведомление об отмене или сбое оплаты. Проверьте статус в сервисе.'
            elif trial:
                status,reason='trial','В письме указан пробный период.'
            elif due and due>=report['asof']:
                status='active'
                reason='Следующую дату указал сервис.'
                if estimated:
                    reason=(f'По последним {n} подтверждениям подписка продлевалась {cadence}. Дата может измениться.'
                            if n else 'Прогноз по сроку подписки и дате последнего продления.')
            elif confirmed and (today-latest).days<=40:
                status='possible'
                reason='Есть недавнее подтверждение. Срок следующей оплаты пока неизвестен.'
            elif len(dates)>=2 and (today-latest).days<=366:
                status='possible'
                reason='Известны только прошлые продления. Сверьте дату следующего платежа в сервисе.'
            elif (today-latest).days>75 and not contract and not (dates and (amount or len(dates)>=2 or cycle in ('year','halfyear') or terms.get('access_until') or named)):
                continue
            dated_access=bool((cycle in ('year','halfyear') or terms.get('access_until')) and dates)
            exact=bool(dates and named and re.search(r'продлен[аоы]?\b|продлили|renewed',item.words[:220]))
            if not amount and not due and status in ('possible','review') and len(dates)<2 and not dated_access and not contract and not exact:continue
            if not (amount or due or trial or cancelled or len(dates)>=2 or dated_access or contract or exact):continue
            if not (dates or due or trial or cancelled or failed or contract):continue
            if status not in ('active','trial'):
                estimated,due=False,''
            if status=='trial' and (today-latest).days>75 and not (single and previous.get('access_until','')>=report['asof']):continue
            sources=list(dict.fromkeys(r[0].source for r in reversed(entries)))
            for s in sources:_add_source(report,s,data)
            timeline=history(dict(source=r[0].source,date=r[0].day.isoformat(),amount=r[1],currency=r[2],
                                  confirmed=r[6],failed=r[5],cancelled=r[4],fiscal=bool(r[0].fiscal))
                             for r in entries if report['sources'][r[0].source]['date']==r[0].day.isoformat())
            stale=bool(dates and (today-dates[-1]).days>{'week':10,'month':42,'quarter':100,'halfyear':190,'year':367}.get(cycle,75))
            archived=status=='cancelled' or (status=='possible' and stale and not due)
            if terms.get('access_until') and not due and status=='possible':
                archived=terms['access_until']<report['asof']
            if archived and status=='possible':
                reason='Сохранились прошлые подтверждения. Новых продлений по этому тарифу не найдено.'
            action='Проверьте условия продления в личном кабинете.'
            if status=='cancelled':action='Проверьте, до какого дня сохранён доступ.'
            reference=single and previous or {}
            plans.append(dict(id=key('billing-plan',name,ident),title=name,status=status,amount=amount,
                previous_amount=None,currency=currency,cycle=cycle,next_date=due,next_estimated=estimated,
                price_from='',cancel_by=reference.get('cancel_by',''),access_until=reference.get('access_until',''),
                possible_duplicate=False,sources=sources,reason=reason,action=action,
                history_only=archived,renewals=timeline,
                confirmations=[x.isoformat() for x in dates[-4:]],
                renewal_sources=[r[0].source for r in entries if r[6] and not r[4] and not r[5] and r[0].source in sources]))
            if cancelled and terms.get('access_until'):
                plans[-1]['access_until']=terms['access_until']
            if terms and not cancelled and not failed:
                plans[-1].update(terms)
                if terms.get('renewal_amount'):
                    plans[-1]['renewal_source']=item.source
                if contract and archived:
                    plans[-1]['reason']='Срок доступа по письму прошёл. Подтверждения новой оплаты нет.'
    for title,items in activated.items():
        existing=[p for p in plans if p['title']==title]
        if len(existing)>1:continue
        if not existing:
            latest,src=max(items)
            until=renewal_terms(data[src][0]).get('access_until','')
            plans.append(dict(id=key('activation',title),title=title,status='possible',cycle='',
                amount=None,currency='',previous_amount=None,next_date='',next_estimated=False,price_from='',
                cancel_by='',access_until=until,possible_duplicate=False,sources=[],renewals=[],renewal_sources=[],
                confirmations=[],history_only=until<report['asof'] if until else (today-date.fromisoformat(latest)).days>75,
                reason='В письме подтверждено подключение. Данных об оплате нет.',
                action='Проверьте условия подписки в личном кабинете.'))
        plan=existing[0] if existing else plans[-1]
        for day,src in sorted(items,reverse=True):
            _add_source(report,src,data)
            plan['sources'].append(src)
            plan.setdefault('activations',[]).append(dict(source=src,date=day))
        latest,src=max(items)
        if any(c[1]==src for c in changes) and all(report['sources'][s]['date']<latest for s in plan['sources'] if s!=src):
            item=data[src][0]
            due=_when(item,_BILL)
            if due<=latest or due<report['asof']:due=''
            plan.update(status='active' if due else 'possible',history_only=not due and (today-item.day).days>75,
                        cycle=plan_changes.explicit_cycle(item.words),next_date=due,next_estimated=False,access_until='',
                        amount=None,currency='',previous_amount=None,
                        reason='Сервис подтвердил тариф и автопродление. В письме нет подтверждения оплаты.')
    blocked={p['renewals'][-1]['source'] for p in plans if p['renewals'] and
             plan_changes.no_forecast(data[p['renewals'][-1]['source']][0].words)}
    plan_changes.apply_changes(plans,changes,report,_forecast,blocked)
    plan_changes.link_reminders(plans,reminders,report['asof'],blocked)
    if unknown_renewals:
        # Такие письма могут описывать разные продукты. Не строим общий график.
        unknown=renewal_plan('Яндекс · тариф не указан',unknown_renewals,report['asof'])
        unknown.update(status='review',history_only=False,cycle='',sources=[r['source'] for r in unknown_renewals],
                       reason='Яндекс подтвердил продление. По письму не удалось определить подписку.',
                       action='Откройте письмо и уточните, какой тариф продлили.')
        plans.append(unknown)
    for p in plans:
        for src in p['sources']:
            _add_source(report,src,data)
    return sorted(plans,key=lambda p:(p['next_date'] or '9999',p['title'],p['id']))


_UNKNOWN={'','Без категории','Нужно уточнить покупку','Продавец не определён'}
_JOURNEY={'flight','train','transport','hotel'}


def inherit_refunds(report):
    """Сверенные возвраты следуют за исходной покупкой даже после разбора билетов."""
    paid={op['id']:op for op in report.get('operations',())
          if op['amount']>0 and op['status']=='confirmed'}
    for op in report.get('operations',()):
        payment=paid.get(op.get('refund_of'))
        if not payment or op['amount']>=0 or payment['currency']!=op['currency']:continue
        if op.get('event') and op['event']!=payment.get('event'):continue
        if payment.get('event'):
            op.update(event=payment['event'],event_date=payment.get('event_date',''))
        if payment['category'] not in _UNKNOWN:
            op.update(category=payment['category'],title=payment['title'])


def _journey_sources(report):
    result={src:_EVENT[event['kind']] for event in report.get('events',())
            if event['kind'] in _JOURNEY for src in event['sources']}
    relevant={s for plan in report.get('subscriptions',()) for s in plan.get('sources',())}
    relevant.update(s for op in report.get('operations',()) if op['category']=='Подписки' for s in op['sources'])
    sources=report.get('sources',{})
    for src in relevant:
        if src in result:continue
        row=sources.get(src,{})
        if cat:=booking_category(row.get('domain',''),row.get('subject','')):
            result[src]=cat
    return result


def _remove_reservations(report,journeys):
    plans=report.get('subscriptions',[])
    plans[:]=[p for p in plans if p.get('title','').strip().casefold()!='booking.com'
              and not (p.get('sources') and all(s in journeys for s in p['sources']))]


def reclassify(report):
    """Уточнить готовую сводку без писем. Сопоставляем только по ключам источников."""
    if report.get('mode')!='general':return report
    journeys=_journey_sources(report)
    _remove_reservations(report,journeys)
    sources=report.get('sources',{})
    shops=defaultdict(set)
    for shop in report.get('shopRecords',()):
        if shop['kind'] not in ('order','receipt','return'):continue
        for src in shop['sources']:
            shops[src].add((shop['title'],retail.expense_category(shop['title'],shop['category'])))
    events=defaultdict(set)
    dates={}
    for event in report.get('events',()):
        if event['kind'] not in _EVENT or event['status'] not in ('planned','changed'):continue
        dates[event['id']]=event['date']
        for src in event['sources']:
            events[src].add(event['id'])
    for op in report.get('operations',()):
        if op.get('event'):continue
        refs=op.get('sources',())
        travel={journeys[src] for src in refs if src in journeys}
        if op['category'] not in _UNKNOWN and not (travel and op['category']=='Подписки'):continue
        matches={ident for src in refs for ident in events.get(src,())}
        if matches:
            if len(matches)==1:
                ident=matches.pop()
                op.update(event=ident,event_date=dates[ident])
            continue
        hints={hint for src in refs for hint in shops.get(src,())}
        if not hints:
            hints={receipt_hint(sources[src]['domain'],sources[src]['subject']) for src in refs if src in sources}
            hints.discard(('',''))
        if len(hints)==1:
            op['title'],op['category']=hints.pop()
        elif not hints and len(travel)==1:
            cat=travel.pop()
            op.update(title=_RECEIPT_LABELS[cat],category=cat)
    if 'events' in report and 'operations' in report:describe_operations(report)
    inherit_refunds(report)
    return report


def enhance(report,rows):
    """Дополнить только обычную сводку. Исходные адреса и тексты не сохраняются."""
    if report.get('mode')!='general':return report
    notices={}
    data=_evidence(rows,report,notices)
    _ledger(report,data)
    admissions.link_receipts(report,data)
    from .finance import matching
    matching.link_receipts(report,rows)
    describe_operations(report)
    inherit_refunds(report)
    report['subscriptions']=_plans(report,data)
    from .finance import registrar
    registrar.enhance(report,rows)
    _remove_reservations(report,_journey_sources(report))
    if notices:
        linked={s for op in report['operations'] for s in op['sources']}
        report['paymentNotices']=[]
        for src,kind in notices.items():
            if src in linked:continue
            _add_source(report,src,data)
            report['paymentNotices'].append(dict(source=src,kind=kind))
    return report

