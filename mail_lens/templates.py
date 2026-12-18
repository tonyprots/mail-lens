"""Локальная сверка покрытия. Наружу выходят только словарные имена и счётчики."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import json
import re
import unicodedata

from . import health, newsletters
from .finance import city
from .intake import key
from .profile import _classify, _DOMAINS, _ROLE, service_domain


_SKIP_SUBJECT = re.compile(
    r'^(?:re:|ответ:|fw:|fwd:)|парол|секрет|вход в|код (?:для|подтверждения|авторизации)|одноразов|авторизаци|'
    r'безопасност|pin.code|reset|login|password|verification code|восстановлени|арбитраж|кредитн|выписк',re.I)
_PRIVATE = re.compile(
    r'\b(?:otp|pin|cvv|cvc|2fa|секрет\w*|парол\w*|пин|паспорт\w*|снилс|генотек\w*|генетическ\w*|'
    r'genotek|геном\w*|здравоохранени\w*|password|verification code|one.time code|passcode|sign.in|'
    r'код(?:а|ом)? (?:из (?:смс|sms)|подтверждения|авторизации|доступа|получения|выдачи|безопасности|входа)|'
    r'(?:одноразовый|проверочный) код|код *[:№#-]? *\d{4,8})\b',re.I)
_UNSAFE_LOCAL = re.compile(r'^(?:security|account|auth|login|password|otp|verification)(?:[._+-]|$)')
_PLAIN_ADDRESS = re.compile(r'[\w+-]+(?:\.[\w+-]+)*@(?:[\w-]+\.)+[a-zA-Z]{2,}',re.ASCII)
_BOOKING = re.compile(r'бронировани|бронь отеля|отел[еяь]|гостиниц|hotel (?:booking|reservation)|'
                      r'(?:booking|reservation) (?:confirmation|confirmed)',re.I)
_BOOKING_PIN = re.compile(r'\b(?:pin|пин)(?:[ -]?(?:code|код))?\b\s*[:№#—-]?\s*\d{3,10}\b',re.I)
_LOGIN = re.compile(r'\b(?:login|log[ -]?in|sign[ -]?in|account|verification|verify|access|войти|вход\w*|аккаунт\w*|'
                    r'доступ\w*|сброс\w*|смс|авторизаци\w*|подтвердите личность)\b',re.I)
_TAGS = (
    ('Подписки',r'подписк\w*|автопродлен\w*|абонемент\w*|продлени\w*|subscription|membership|renewal|your (?:new|updated) plan|plan (?:is now|update)'),
    ('Возвраты',r'возврат\w*|вернули деньги|refund(?:ed)?'),
    ('Авиабилеты',r'авиабилет\w*|маршрутн\w* квитанци\w*|посадочн\w* талон\w*|рейс\w*|flight|boarding pass'),
    ('Бронирования',r'бронь|бронирован\w*|заезд|выезд|ваучер\w*|booking|reservation|check.in|itinerary'),
    ('Чеки',r'чек\w*(?![ -]лист)|фискальный документ|кассовый приход|receipt'),
    ('Заказы',r'заказ\w*|доставк\w*|посылк\w*|самовывоз\w*|покупател\w*|order|shipment|delivery'),
    ('Билеты и события',r'билет\w*|концерт\w*|киносеанс\w*|представлени\w*|tickets?|e.tickets?|admission|billets?|entradas?|eintrittskarten?'),
    ('Платежи',r'оплат\w*|оплачен\w*|платеж\w*|заплатили|пополнен\w*|списан\w*|квитанци\w*|invoice|payment|paid|charged'),
)
_RULES = tuple((name,re.compile(r'\b(?:'+pattern+r')\b')) for name,pattern in _TAGS)
_FALLBACK = {'trips':'Поездки','film':'Билеты и события','subs':'Подписки','money':'Платежи'}
_MONTH = re.compile(r'\b(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря|'
                    r'руб(?:ля|лей)?|р|доллар\w*|евро|коп\w*|rub|eur|usd|kzt|byn|aed|gbp)\b')
_VARIABLE = re.compile(r'https?://\S+|\S+@\S+|(?:[a-zа-я0-9]+[./_-])*[a-zа-я]*\d[a-zа-я0-9./_-]*')
_GROUPS = ('events','trips','operations','subscriptions','shopRecords','ozonOrders','cityRides','taxiRides','cityMentions','paymentNotices')
_TAXI_COUNTS = ('taxi_reports','taxi_with_time','taxi_with_distance',
                'taxi_missing_time_with_text','taxi_missing_distance_with_text')


def normalize(subject):
    head=unicodedata.normalize('NFKC',subject[:480].replace('№','#')).casefold().replace('ё','е')
    return ' '.join(re.sub('[‐‑‒–—−]','-',head).split())


def redact_booking(row):
    """У подтверждения Trip.com в теме может быть PIN отеля. Убираем его до отбора."""
    subject=row.get('subject') or ''
    if not _BOOKING_PIN.search(subject) or not _BOOKING.search(subject) or _LOGIN.search(subject):return row
    domain=newsletters.address(row.get('sender') or '').partition('@')[2]
    if domain!='trip.com' and not domain.endswith('.trip.com'):return row
    return dict(row,subject=_BOOKING_PIN.sub('…',subject))


def safe_header(row):
    """Единый отсев до запроса текста и до подсчёта шаблонов. Не требует служебного адреса у известного магазина."""
    if any(row.get(k) for k in ('sent','medical','private','draft','spam','trash')):return None
    sender=row.get('sender') or ''
    subject=row.get('subject') or ''
    if not isinstance(sender,str) or not isinstance(subject,str):return None
    address=sender.lower() if _PLAIN_ADDRESS.fullmatch(sender) else newsletters.address(sender)
    local,_,domain=address.partition('@')
    if not domain or _UNSAFE_LOCAL.search(local):return None
    clean=' '.join(re.sub('[\u200b\u00ad\ufeff]','',subject).split())
    if _SKIP_SUBJECT.search(clean) or _PRIVATE.search(sender+' '+clean):return None
    return local,domain


def encode(counts):
    """Проверить поля и словарные значения до создания файла."""
    base={'candidates','bodies','linked','unlinked','templates'}
    services={record[0] for record in _DOMAINS.values()} | {'Другой отправитель'}
    labels={name for name,_ in _RULES} | set(_FALLBACK.values()) | {'Городской транспорт'}
    if not isinstance(counts,list):
        raise ValueError('Некорректный формат сводки.')
    for row in counts:
        taxi=isinstance(row,dict) and 'taxi_reports' in row
        numbers=base.union(_TAXI_COUNTS) if taxi else base
        if (not isinstance(row,dict) or set(row) != numbers | {'service','category'} or row['service'] not in services
                or row['category'] not in labels or any(type(row[k]) is not int or row[k]<0 for k in numbers)):
            raise ValueError('Некорректная запись сводки.')
        if (row['linked']+row['unlinked'] != row['candidates']
                or max(row['bodies'],row['templates']) > row['candidates']):
            raise ValueError('Некорректные счётчики сводки.')
        if taxi:
            total=row['taxi_reports']
            if not 0<total<=row['linked']:
                raise ValueError('Некорректное число отчётов о поездках.')
            for field in ('time','distance'):
                missing=row[f'taxi_missing_{field}_with_text']
                if missing>row['bodies'] or row[f'taxi_with_{field}']+missing>total:
                    raise ValueError('Некорректные счётчики поездок.')
    return (json.dumps(counts,ensure_ascii=False,indent=2)+'\n').encode('utf-8')


def _signature(domain,head):
    # Внутренний ключ. Домены одного бренда могут присылать одинаковые темы.
    words=re.findall(r'[^\W\d_]+',_MONTH.sub(' ',_VARIABLE.sub(' ',head)))
    return key('template',domain,' '.join(words))


def _linked_sources(report):
    result=set()
    for section in _GROUPS:
        for item in report.get(section) or ():
            if not isinstance(item,dict):continue
            for field in ('sources','renewal_sources'):
                result.update(v for v in item.get(field) or () if isinstance(v,str))
            for part in (item,*(item.get('updates') or ()),item.get('tariff_notice')):
                if isinstance(part,dict) and isinstance(part.get('source'),str):result.add(part['source'])
    return result


def _classify_header(sender,subject,address):
    from .mailbox import category
    local,domain=address
    brand=_classify(domain,local)
    if not brand:return None
    known=brand[2]!='Другие сервисы' and brand[1] in _DOMAINS
    header=dict(sender=sender,subject=subject,text='')
    if not known and not (_ROLE.match(local) or service_domain(header)):return None
    # Никогда не используем возвращённый классификатором произвольный домен как имя.
    service=_DOMAINS[brand[1]][0] if known else 'Другой отправитель'
    head=normalize(subject)
    if not head or newsletters.is_promo(head):return None
    if (city.candidate(domain,subject) and city._provider(domain)) or (not known and city.new_candidate(header)):
        label='Городской транспорт'
    elif city.pass_notice(domain,subject):
        label='Подписки'
    else:
        label=next((name for name,rx in _RULES if rx.search(head)),'')
        if not label:
            label=_FALLBACK.get(category(header))
    if not label:return None
    return service,label,_signature(domain,head)


def _samples(rows,report,*,skip=()):
    """Общий отсев для личной сводки и проверки форматов. Строки остаются в памяти."""
    if report.get('mode')!='general' or report.get('documents'):return {}
    seen={}
    blocked=set()
    for row in rows:
        if not isinstance(row,dict):continue
        raw=row.get('id')
        if not isinstance(raw,(str,int)) or not raw:continue
        mid=key('mail',str(raw))
        if mid in blocked or mid in skip:continue
        address=safe_header(row)
        if not address:
            blocked.add(mid)
            seen.pop(mid,None)
            continue
        day=row.get('date','')
        if not isinstance(day,str):continue
        try:day=date.fromisoformat(day[:10]).isoformat()
        except ValueError:continue
        if day>(report.get('asof') or '9999-12-31'):continue
        sender,subject,text=(row.get(k) or '' for k in ('sender','subject','text'))
        if not all(isinstance(s,str) for s in (sender,subject,text)):continue
        if health.is_health(dict(sender=sender,subject=subject,text=text)) or _PRIVATE.search(text):
            blocked.add(mid)
            seen.pop(mid,None)
            continue
        kind=_classify_header(sender,subject,address)
        if kind:
            previous=seen.get(mid)
            if text.strip() or not previous:
                seen[mid]=(*kind,row)
    return seen


def audit(rows,report):
    """Сгруппировать уникальные входящие письма общего отчёта, не читая внешние источники."""
    seen=_samples(rows,report)
    if not seen:return []
    linked=_linked_sources(report)
    groups=defaultdict(lambda:[0,0,0,set()])
    taxis={ride['source']:ride for ride in report.get('taxiRides') or ()
           if isinstance(ride,dict) and isinstance(ride.get('source'),str)}
    fields=defaultdict(lambda:dict.fromkeys(_TAXI_COUNTS,0))
    for mid,(service,label,signature,row) in seen.items():
        body=bool((row.get('text') or '').strip())
        counts=groups[service,label]
        counts[0]+=1
        counts[1]+=body
        counts[2]+=mid in linked
        counts[3].add(signature)
        if mid in taxis:
            # Связь по заголовку не гарантирует, что в отчёте есть детали.
            taxi=fields[service,label]
            taxi['taxi_reports']+=1
            for field,unit in (('time','minutes'),('distance','meters')):
                if (taxis[mid].get(unit) or 0)>0:
                    taxi[f'taxi_with_{field}']+=1
                elif body:
                    taxi[f'taxi_missing_{field}_with_text']+=1
    result=[dict(service=service,category=label,candidates=total,bodies=texts,linked=hits,
                 unlinked=total-hits,templates=len(masks),**fields.get((service,label),{}))
            for (service,label),(total,texts,hits,masks) in groups.items()]
    return sorted(result,key=lambda g:(-g['unlinked'],-g['candidates'],g['service'],g['category']))
