"""Отчёты о поездках без адресов, имён водителей и данных машин."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from ..intake import key
from .extract import _prices
from .subscriptions import _when

_HOST = re.compile(r'(?:^|\.)(?:taxi\.yandex\.(?:ru|com)|go\.yandex\.ru|yandexgo\.com|yango\.com)$')
_TYPES = {
    'комфорт+':'Комфорт+', 'комфорт':'Комфорт',
    'эконом':'Эконом', 'детский':'Детский', 'минивэн':'Минивэн', 'минивен':'Минивэн',
    'бизнес':'Бизнес', 'business':'Бизнес', 'business xl':'Business XL',
    'премиум':'Премиум', 'premier':'Premier', 'elite':'Elite', 'cruise':'Cruise',
    'ультима':'Ultima', 'ultima':'Ultima', 'вместе':'Вместе', 'экспресс':'Экспресс',
    'межгород':'Межгород', 'комфорт для бизнеса':'Комфорт для бизнеса', 'драйвер':'Драйвер',
    'комфорт+ для бизнеса':'Комфорт+ для бизнеса', 'старт':'Старт', 'шаттл':'Шаттл',
    'comfort':'Комфорт', 'comfort+':'Комфорт+', 'economy':'Эконом', 'электро':'Электро',
    'бизнес xl':'Business XL', 'премьер':'Premier', 'premium':'Премиум',
    'comfort for business':'Комфорт для бизнеса', 'comfort+ for business':'Комфорт+ для бизнеса',
    'kids':'Детский', 'minivan':'Минивэн', 'элит':'Elite', 'круиз':'Cruise',
}
_FIELD = re.compile(r'\b(?:тариф(?: поездки| такси)?|класс (?:обслуживания|поездки|автомобиля|машины)|'
                    r'(?:(?:service|ride|trip|fare|vehicle) class|class of service|(?:ride|trip|fare) type|tariff))'
                    r'\b\s*[:=—–-]?\s*')
_TYPE = re.compile('|'.join(map(re.escape,sorted(_TYPES,key=len,reverse=True))))
_OTHER = re.compile(r'(?:доставка|курьер(?:ская)?|грузовой|самокат|велосипед|delivery|courier|cargo|scooter)\b')
_PROMO = re.compile(r'\b(?:реклам|акци[яию]|скидк|промокод|попробу|выбира|закаж|воспользу|переходи|перейди|'
                    r'подключи|рекоменду|предлага|выгод|следующ|кешбэк|кэшбэк|discount|promo|offer|try\b|upgrade|save\b|next ride)')
_PLUS = re.compile(r'\b(комфорт|comfort)\s*(?:\+|[-–—]?\s*(?:плюс|plus)\b)')
_QUOTES = {'«':'»','"':'"','„':'“','“':'”',"'":"'","‘":"’"}
_NEXT_FIELD = re.compile(r' *(?:$|[\n.,;:|•()]|(?:дата|длительность|время|расстояние|путь|стоимость|'
                         r'итого|оплата|платеж|сумма|поездка|заказ|номер|машина|автомобиль|водитель|'
                         r'маршрут|перевозчик|таксопарк|тариф|класс|чаевые|чек|оценка|'
                         r'date|time|distance|duration|amount|cost|payment|total|driver|vehicle|route|service class)\b)')


def _ride_type(text):
    """Без явного поля и при противоречивых значениях класс остаётся неизвестным."""
    names=set()
    text=re.sub(r'[^\S\n]+',' ',text.translate(str.maketrans('‑‐＋','--+')))
    for field in _FIELD.finditer(text):
        prefix=re.split(r'[.!?;\n]',text[max(0,field.start()-90):field.start()])[-1]
        if _PROMO.search(prefix):
            continue
        value=text[field.end():field.end()+100]
        # Общий бренд иногда стоит перед кавычками, иногда внутри них.
        branded=re.match(r'(?:ultima|ультима)\s+',value)
        if branded and value[branded.end():branded.end()+1] in _QUOTES:
            value=value[branded.end():]
        closing=_QUOTES.get(value[:1])
        if closing:
            value=value[1:].lstrip()
        value=_PLUS.sub(r'\1+',value)
        value=re.sub(r'^(business|бизнес)\s*[-–—]\s*xl\b',r'\1 xl',value)
        # Ultima — общий бренд нескольких классов, когда после него указан класс.
        sub=re.match(r'(?:ultima|ультима)\s+',value)
        if sub and _TYPE.match(value,sub.end()):
            value=value[sub.end():]
        other=_OTHER.match(value)
        found=other or _TYPE.match(value)
        if not found:continue
        tail=value[found.end():]
        if closing:
            tail=tail.lstrip()
            if not other and not tail.startswith(closing):continue
            tail=tail[1:]
        elif not other and not _NEXT_FIELD.match(tail):
            continue
        if re.match(r' *(?:[-—–:] *)?(?:со? скидк|от \d|по акци|по промокоду|за \d|в подарок|со? выгод|from \d|with a discount)',tail):
            continue
        if other:return None
        names.add(_TYPES[found[0]])
    return names.pop() if len(names)==1 else ''


# ЧЧ:ММ считаем длительностью только после явной метки. «Время поездки»
# может обозначать время начала. Секунды отбрасываем, как и для проката.
_DURATION = re.compile(r'\b(?:время в (?:пути|поездке)|время поездки(?! *[:–—-]? *\d{1,2}:)|'
                       r'(?:длительность|продолжительность)(?: поездки)?)\b'
                       r' *[:–—-]? *(?:(\d{1,2}):([0-5]\d)(?::[0-5]\d)?\b(?!:| *[–—-] *\d{1,2}:)|'
                       r'(?:(\d{1,2}) *ч(?:ас(?:а|ов)?)?(?=\b|\d)\.? *(?:и )?)?'
                       r'(?:(\d{1,3}) *(мин(?:ут(?:а|ы|у)?)?|м)\b\.?)?)')
_MIN_SEC = re.compile(r' *\(? *(?:мин|мм|mm) *: *(?:сек|сс|ss)\b')
_DISTANCE = re.compile(r'\b(?:расстояние(?: поездки)?|дистанция|пробег|длина маршрута)\b *[:–—-]? *'
                       r'(\d{1,4}(?:[.,]\d{1,3})?) *(км|м)\b')
_BEFORE_DURATION = re.compile(r'(?:^|[|;·•]) *(\d{1,4}(?:[.,]\d{1,3})?) *км\b[ .,;·•|–—-]*$')
_AFTER_DURATION = re.compile(r'(?: *\d{1,2} *сек(?:унд(?:а|ы|у)?)?\b)?[ .,;·•|–—-]*\(? *'
                             r'(\d{1,4}(?:[.,]\d{1,3})?) *км\b')
_COST = re.compile(r'\b(?:общая |итоговая )?стоимость(?: поездки)? *[:—-]? *')


def _metrics(words):
    def advertised(match):
        prefix=re.split(r'[.!?;]',words[max(0,match.start()-90):match.start()])[-1]
        return _PROMO.search(prefix)

    times,distances=set(),set()
    for duration in _DURATION.finditer(words):
        if not any(duration.groups()) or advertised(duration):continue
        if duration[1] and _MIN_SEC.match(words,duration.end()):continue
        # «1 ч 30 м» однозначно, отдельные «30 м» могут означать метры.
        if duration[5]=='м' and not duration[3]:continue
        if duration[3] and int(duration[4] or 0)>=60:continue
        times.add(int(duration[1] or duration[3] or 0)*60+int(duration[2] or duration[4] or 0))
        # Пробег без подписи допустим только вплотную к полю длительности.
        before=_BEFORE_DURATION.search(words,max(0,duration.start()-32),duration.start())
        for km in (before,_AFTER_DURATION.match(words,duration.end())):
            if km:distances.add(int(Decimal(km[1].replace(',','.'))*1000))
    for distance in _DISTANCE.finditer(words):
        if advertised(distance):continue
        factor=1000 if distance[2]=='км' else 1
        distances.add(int(Decimal(distance[1].replace(',','.'))*factor))
    return (times.pop() if len(times)==1 else 0,distances.pop() if len(distances)==1 else 0)


def report_subject(host, subject):
    words = subject.casefold().replace('ё','е')
    return bool(_HOST.search(host) and 'отчет' in words and 'поездк' in words
                and not _PROMO.search(words)
                and not re.search(r'^(?:re:|fw:|fwd:)|отмен|доставк|курьер|чаев|самокат|велосипед|поездках|'
                                  r'поездкам|за (?:день|месяц|неделю|год)|ежемесячн|еженедельн',words))


def details(source, day, body):
    """Цена по отчёту хранится отдельно от оплат и фискальных чеков."""
    text = body.casefold().replace('ё','е')
    words = ' '.join(text.split())
    kind = _ride_type(text)
    if kind is None or re.search(r'\b(?:заказ|поездка) отменен',words):
        return None
    minutes,meters = _metrics(words)
    cost = _COST.search(words)
    price = None
    if cost:
        candidate = words[cost.end():cost.end()+32]
        if re.match(r'\d',candidate):
            price = next(_prices(candidate),None)
    actual = _when(SimpleNamespace(day=date.fromisoformat(day), words=words),r'\bдата(?: поездки)?')
    if actual and not 0 <= (date.fromisoformat(day)-date.fromisoformat(actual)).days <= 7:
        actual = ''
    # Длительность вида 00:25 не является временем подачи или прибытия.
    clock_text = _DURATION.sub(lambda m:' '*len(m[0]),words)
    clocks = re.findall(r'\b(?:[01]?\d|2[0-3]):[0-5]\d\b',clock_text)
    amount, currency = (price.amount,price.currency) if price else (0,'')
    fingerprint = source
    if actual and len(clocks)>=2 and amount and (minutes or meters):
        fingerprint = key('ride',actual,*clocks[:2],str(amount),currency,str(minutes),str(meters),kind)
    hour = int(clocks[0].split(':')[0]) if cost and actual and len(clocks)==2 and clock_text.find(clocks[1]) < cost.start() else None
    return dict(source=source,date=actual or day,type=kind,amount=amount,currency=currency,hour=hour,
                minutes=minutes,meters=meters,fingerprint=fingerprint)


def unique_rides(items):
    seen = set()
    for item in sorted((i for i in items if i),key=lambda i:(i['date'],i['source']),reverse=True):
        if item['fingerprint'] in seen:
            continue
        seen.add(item['fingerprint'])
        yield {k:v for k,v in item.items() if k!='fingerprint'}
