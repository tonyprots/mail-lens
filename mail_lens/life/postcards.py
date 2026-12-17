"""Структурированные признаки из транспортного подтверждения, без хранения текста."""

from dataclasses import replace
from datetime import date
from functools import lru_cache
import json
from importlib.resources import files
import re
from .read import _DAY, _day, _clock, _clean, _IATA, _action, _vendor, excluded_provider, airline_pass, read, MODES, Observation
from .providers import DOMAINS
from . import international

_AIR={
    "Рим":"ROM FCO CIA", "Венеция":"VCE TSF", "Милан":"MXP LIN BGY", "Будапешт":"BUD",
    "Вена":"VIE", "Прага":"PRG", "Варшава":"WAW WMI", "Париж":"CDG ORY", "Белград":"BEG",
    "Берлин":"BER TXL", "Мюнхен":"MUC", "Франкфурт-на-Майне":"FRA", "Барселона":"BCN",
    "Баку":"GYD", "Батуми":"BUS", "Ташкент":"TAS", "Астана":"NQZ TSE", "Самарканд":"SKD",
    "Пекин":"PEK PKX", "Шанхай":"PVG SHA", "Гуанчжоу":"CAN", "Бангкок":"BKK DMK",
    "Доха":"DOH", "Каир":"CAI", "Шарм-эш-Шейх":"SSH", "Хургада":"HRG", "Абу-Даби":"AUH",
    "Волгоград":"VOG", "Воронеж":"VOZ", "Иркутск":"IKT", "Хабаровск":"KHV", "Омск":"OMS",
    "Нижний Новгород":"GOJ", "Мурманск":"MMK", "Минеральные Воды":"MRV", "Архангельск":"ARH",
    "Краснодар":"KRR", "Анапа":"AAQ", "Владикавказ":"OGZ", "Челябинск":"CEK", "Оренбург":"REN",
    "Киров":"KVX", "Ижевск":"IJK", "Саратов":"GSV", "Иваново":"IWA", "Ярославль":"IAR",
}
_CODES={**_IATA,**{code:city for city,codes in _AIR.items() for code in codes.split()}}
_IGNORE={"орел","орёл","пушкино","май","июнь","мир","билет","москва сити","город","победа","виза","север","центр","гостиница","отель","советский","пушкин","март","восток","парижская","арена","экспресс","жуковский","внуково","мила","пиза","поле","осень","друг","петербургский"}
def _canon(value):
    return re.sub(r"[‐–—_. ’'-]+"," ",value.casefold().replace("ё","е")).strip()

@lru_cache(maxsize=1)
def _towns():
    # Один и тот же открытый географический справочник используется картой и анализатором.
    cities={"спб":"Санкт-Петербург","петербург":"Санкт-Петербург","питер":"Санкт-Петербург",
            "екб":"Екатеринбург","адлер":"Сочи","санкт петербург":"Санкт-Петербург",
            "братислав":"Братислава","братислава":"Братислава"}
    source=files('mail_lens')/'static'/'journeys.mjs'
    if source.is_file():
        for line in source.read_text(encoding="utf-8").splitlines():
            if not re.match(r'^\["[A-Z]{2}",-?\d+,-?\d+,"',line):continue
            _,_,_,ru,en=json.loads(line.rstrip(','))
            for raw in [ru,en]:
                word=_canon(raw)
                if len(word)>=4 and word not in _IGNORE:
                    cities.setdefault(word,ru)
    for value in _CODES.values():
        cities.setdefault(_canon(value),value)
    for term,name in list(cities.items()):
        if not re.fullmatch(r'[а-я -]{4,}',term):continue
        if term.endswith('а'):forms=[term[:-1]+v for v in 'уеы']
        elif term.endswith('я'):forms=[term[:-1]+v for v in 'юеи']
        elif term.endswith(('ь','й')):forms=[term[:-1]+v for v in 'еиюя']
        elif term[-1] in 'бвгджзклмнпрстфхцчшщ':forms=[term+v for v in 'еау']
        else:continue
        for form in forms:cities.setdefault(form,name)
    cities.update({"нижнем новгороде":"Нижний Новгород","нижнего новгорода":"Нижний Новгород",
                   "ростове на дону":"Ростов-на-Дону","перми":"Пермь","минеральных водах":"Минеральные Воды"})
    return cities

_WORD=re.compile(r"[А-ЯЁа-яёA-Za-zÀ-ž]+(?:[-‑–’'][А-ЯЁа-яёA-Za-zÀ-ž]+)*")
def locations(value):
    """Совпадения из справочника. Произвольные слова, адреса и номера не возвращаются."""
    words=list(_WORD.finditer(value))
    index=0
    cities=_towns()
    while index<len(words):
        m=words[index]
        if m[0] in _CODES:
            yield _CODES[m[0]],m.start(),m.end()
            index+=1
            continue
        for size in range(min(3,len(words)-index),0,-1):
            end=words[index+size-1].end()
            word=value[m.start():end]
            word=re.sub(r'(?i)-(?:главн(?:ый|ая)|пасс(?:ажирск(?:ая|ий))?|товарн(?:ый|ая)|октябрьская|московская|сортировочная|вокзал)$','',word)
            if not word[0].isupper() or '\n' in word:continue
            town=cities.get(_canon(word))
            if town:
                yield town,m.start(),end
                index+=size
                break
        else:index+=1

def known(text):
    if not text:return ''
    return next((name for name,_,_ in locations(text)),'')

def _dates(value,posted):
    out=[]
    for line in value.splitlines():
        if international.skip_line(line) or international.personal_field(line):continue
        if re.search(r'оформлен|дата заказа|оплач|чек|дата покупк|паспорт|рождени|возврат|выписк|бесплатн.{0,12}отмен|до вылета',line,re.I):continue
        for found in _DAY.finditer(line):
            stamp=_day(line[found.start():found.end()+6],posted)
            if stamp and -2<=(date.fromisoformat(stamp)-date.fromisoformat(posted)).days<=440 and stamp not in out:
                out.append(stamp)
    return out

_PAIR=re.compile(r'^[ ()A-Za-zА-Яа-яёЁ.,]{0,28}\s*(?:→|➝|->|—|–| - | -|/|\s+в\s+)\s*(?:г\. )?$',re.I)
def _pairs(value):
    for line in value.splitlines():
        if len(line)>350 or international.skip_line(line) or international.personal_field(line):continue
        matches=list(locations(line))
        for (a,_,end),(b,start,_) in zip(matches,matches[1:]):
            if a!=b and _PAIR.fullmatch(line[end:start]):yield a,b

def _hotel_title(value):
    from ..engine import safe_title
    value=safe_title(value).strip(' .,-«»')
    if international.personal_field(value):return ''
    if not value or len(value)>80 or re.search(r'[<>@…:/]|\d{5}|^(?:Ваш|Номер|Брон|Заявка|Телефон|Город|Адрес|Дата|Заезд|Оплач|Контакт|Гост[ья]|Уважаем|Спасибо|Подтвержд|Информация)',value,re.I):return ''
    return value

def extract(message,observations=None):
    """Перед сохранением пропускаем только поля из распознанной брони или билета."""
    subject=message['subject']
    body=_clean(re.sub(r'https?://\S+',' ',message['text'],flags=re.I))
    origin=message['sender'].split('@')[-1].strip('> ')
    ref=message['date']
    outcome={'events':[]}
    if excluded_provider(_vendor(message['sender'])[0]):return outcome
    if international.reject(subject) or international.adjustment(subject,body):return outcome
    if _action(subject,body)!='planned' or re.search('бизнес.?зал|посещение зала|лаундж',subject,re.I):return outcome
    travel=[o for o in (read(message) if observations is None else observations) if o.kind in MODES|{'hotel'}]
    text=international.normalize(subject+'\n'+body[:10000])
    pairs=list(dict.fromkeys(_pairs(text)))
    dates=_dates(text,ref)
    hotel=bool(re.search('заезд|check.?in date|проживани[ея]|выезд|объект размещения',text,re.I) or re.search(r'booking\.com|ostrovok|travelline|airbnb|hotels\.com',origin))
    title=_hotel_title(next((o.title for o in travel if o.kind=='hotel' and o.title),'')) if hotel else ''
    loc=''
    if hotel:
        address=re.findall(r'(?im)^(?:адрес(?: отеля)?|address|location|город|city|местоположение)[: ]*\n?([^\n]{3,170})',body)
        city=next((known(o.city) for o in travel if o.kind=='hotel' and known(o.city)),'')
        loc=city or next((known(s) for s in address if known(s)),'')
        if not loc:
            grouped=set(name for name,_,_ in locations(subject))
            if len(grouped)==1:loc=next(iter(grouped))
        if not loc and title:loc=known(title)
    def add(kind,day,city,start='',end='',time='',name=''):
        if not day or not city or not -2<=(date.fromisoformat(day)-date.fromisoformat(ref)).days<=440:return
        if kind in MODES and (not start or start==city):return
        if end and end<day:return
        if kind=='hotel' and (not end or end<=day or (date.fromisoformat(end)-date.fromisoformat(day)).days>90):return
        title=(name or 'Проживание · '+city) if kind=='hotel' else start+' → '+city
        event=dict(kind=kind,title=title,date=day,end=end,time=time,origin=start,city=city,status='planned')
        if event not in outcome['events']:outcome['events'].append(event)
    for o in travel:
        if o.action!='planned':continue
        if o.kind=='hotel' and hotel:
            add(o.kind,o.day,loc,end=o.end,name=title)
        elif o.kind in MODES:
            add(o.kind,o.day,international.endpoint(o.city) or known(o.city),
                international.endpoint(o.origin) or known(o.origin),o.end,o.time)
    if not outcome['events'] and hotel and loc and len(dates)==2 and re.search(r'(заезд|check.?in).{0,250}(выезд|check.?out)',text,re.I|re.S):
        add('hotel',dates[0],loc,end=dates[1],name=title)
    if not outcome['events'] and not hotel and len(pairs)==1 and len(dates)==1:
        kind='train' if re.search(r'поезд\b|ржд|контрольный купон|ж/д',text,re.I) or 'rzd.' in origin else 'flight' if re.search(r'рейс|вылет|перел[её]т|flight|авиабилет',text,re.I) else ''
        if airline_pass(_vendor(message['sender'])[0],subject):kind='flight'
        if kind:add(kind,dates[0],pairs[0][1],pairs[0][0])
    if not outcome['events']:
        # Без числа отправления не создаём поездку. Подтверждение остаётся отдельной подсказкой.
        if len(pairs)==1 and not hotel:outcome['pair']=pairs[0]
        if loc:outcome['place']=loc
        if title and loc:outcome['hotel']=title
    return outcome


_STAMP=re.compile(r"\b(\d\d?[./]\d\d?[./](?:19|20)\d{2})\s+(?:в\s+)?(\d{1,2}:\d\d)\b")
_FLIGHT_TO=re.compile(r"(?:\bрейс\b|\bвылет\b|\bперел[её]т\b).{0,80}?\bв\s+(?:г(?:ород)?\.?\s+)?([^,()\n]+)",re.I)
_HOTEL_CITY=re.compile(r"(?:брон\w*|проживан\w*|заезд\w*|гостиниц\w*|отел\w*)[^:\n]{0,62}?\bв\s+(?:г(?:ород)?\.?\s+)?([^,()\n]+)",re.I)

def heading(row,vendor):
    """Даты в заголовках допускаются только с явно указанным направлением."""
    if excluded_provider(vendor):return {}
    subject=row['subject']
    if re.search(r'рекоменд|скидк|распродаж|приглашаем|отмен|возврат|ошибк|аннулир|изменени|перенос',subject,re.I):return {}
    if vendor=='rzd.ru':
        stamps=list(_STAMP.finditer(subject))
        if len(stamps)!=2:return {}
        a,b=stamps
        start,end=_day(a[1]),_day(b[1])
        if not start or not end:return {}
        if not 0<=(date.fromisoformat(end)-date.fromisoformat(start)).days<=10:return {}
        if not -1<=(date.fromisoformat(start)-date.fromisoformat(row['date'])).days<=366:return {}
        before=known(subject[a.end():b.start()])
        after=known(subject[b.end():])
        if before and after and before!=after:
            return dict(kind='train',date=start,end=end,time=_clock(a[2]),city=after,origin=before,
                        title=before+' → '+after,status='planned')
    if flight:=_FLIGHT_TO.search(subject):
        destination=known(flight[1])
        dates=_dates(subject,row['date'])
        if destination and len(dates)==1 and re.search(r'рейс|посадочн|регистраци',subject,re.I):
            return dict(kind='flight',date=dates[0],end='',time='',city=destination,origin='',
                        title='Рейс в город '+destination,status='planned')
    return {}

def booked_city(subject):
    if m:=_HOTEL_CITY.search(subject):
        values={name for name,_,_ in locations(m[1])}
        if len(values)==1:return next(iter(values))
    return ''


def refine(message: dict, observations: list[Observation]) -> list[Observation]:
    """Дополняем только одиночную квитанцию. Переносы и возвраты обрабатываются отдельно."""
    if len(observations)!=1:
        return observations
    item=observations[0]
    if item.action!='planned' or item.kind not in MODES|{'hotel'}:
        return observations
    if item.kind=='flight':
        from .air import notice_conflicts
        start=_CODES.get(item.origin,item.origin)
        finish=_CODES.get(item.city,item.city)
        if notice_conflicts(message['subject'],finish,item.day,item.end):
            return [replace(item,action='review')]
        if (start,finish)!=(item.origin,item.city) and start and finish and start!=finish:
            return [replace(item,origin=start,city=finish,title=start+' → '+finish)]
    if item.day and item.city and item.title and (item.end if item.kind=='hotel' else item.origin):
        return observations
    row=heading(message,item.vendor)
    if not row or not row['origin']:
        matches=extract(message,observations)['events']
        if len(matches)!=1:
            return observations
        row=matches[0]
    if row['kind']!=item.kind or (item.day and item.day!=row['date']) or (item.end and item.end!=row['end']):
        return observations
    return [Observation(item.source,item.posted,item.vendor,item.order,item.kind,item.action,
                        row['title'],row['date'],row['end'],row['city'],row['origin'],row['time'] or item.time)]


_STAY_COLUMNS = re.compile(r'(?:заезд|check[ -]?in)(?: *[|/·] *)? *(?:выезд|check[ -]?out)', re.I)
_PROPERTY = re.compile(r'\b(?:отель|гостиница|объект размещения|проживание|hotel|accommodation|property)\b', re.I)
_STREET = re.compile(r'\b(?:ул\.?|улица|площадь|проспект|переулок|road|street|platz|rue|\w*stra(?:ss|ß)e)\b', re.I)


def _voucher_towns(lines):
    """Адрес без подписи под названием отеля. В ответ попадает только город из справочника."""
    from .read import _COUNTRIES
    for i, line in enumerate(lines):
        if len(line)>240 or international.skip_line(line) or international.personal_field(line):
            continue
        if i and international.personal_field(lines[i-1]):
            continue
        if town := international.known_town(line):
            yield town
        if not i or not _PROPERTY.search(lines[i-1]) or ',' not in line or ':' in line:
            continue
        parts = [part.strip() for part in line.split(',')]
        if not (_STREET.search(line) or any(part.casefold() in _COUNTRIES for part in parts)):
            continue
        for part in parts:
            name = re.sub(r'^\d{4,6} +', '', part)
            if town := international.known_town(name):
                yield town


def _printed_stay(item, document):
    """В ваучере подписи обеих дат могут стоять одной строкой над значениями."""
    lines = document.splitlines()[:80]
    dates = set()
    for i, line in enumerate(lines[:-1]):
        if _STAY_COLUMNS.fullmatch(line):
            values = _dates(lines[i+1], item.posted)
            if len(values) == 2:
                dates.add(tuple(values))
    start, end = item.day, item.end
    if len(dates) == 1:
        arrival, departure = dates.pop()
        if (start and start != arrival) or (end and end != departure):
            return None
        start, end = arrival, departure
    if not start or not end or not 0 < (date.fromisoformat(end)-date.fromisoformat(start)).days <= 90:
        return None
    cities = set(_voucher_towns(lines[:12]))
    if item.city:
        cities.add(item.city)
    if len(cities) != 1:
        return None
    city = cities.pop()
    return replace(item, city=city, day=start, end=end, title=_hotel_title(item.title) or 'Проживание · '+city)


def observations(message):
    """Уточнить маршрут по каждому документу отдельно, без склейки текста и цен."""
    from ..attachments import checked_texts
    original = refine(message, read(message))
    documents = checked_texts(message.get('_attachment_texts'))
    if not documents or any(item.action not in ('planned','receipt') for item in original):
        return original
    vendor, mode = _vendor(message['sender'])
    if (mode not in MODES | {'hotel'} and vendor not in DOMAINS['']
            or _action(message['subject'], message['text']) != 'planned'
            or international.adjustment(message['subject'], message['text'])):
        return original
    if message.get('_air_segments') or message.get('_schema_org'):
        return original
    from .read import order_references
    refs = {item.order for item in original if item.order}
    found = []
    for raw in documents:
        document = _clean(raw[:60000])
        codes = set(order_references(document))
        if refs and codes and refs.isdisjoint(codes):
            continue
        row = dict(message, text=document)
        for item in refine(row, read(row)):
            if item.action != 'planned' or item.kind not in MODES | {'hotel'}:
                continue
            if item.kind == 'hotel':
                item = _printed_stay(item, document)
            if not item or not item.city or not item.day or item.kind in MODES and not item.origin:
                continue
            if not 0 <= (date.fromisoformat(item.day)-date.fromisoformat(item.posted)).days <= 440:
                continue
            if refs and item.order and item.order not in refs:
                continue
            if item not in found:
                found.append(item)
    if not found:
        return original
    base = [o for o in original if o.action == 'planned']
    if not base or len(base)==1 and not (base[0].day or base[0].city or base[0].origin):
        if len({o.kind for o in found}) != 1 or base and base[0].kind != found[0].kind:
            return original
        if len(found)>1 and (found[0].kind=='hotel' or len({(o.origin,o.city) for o in found}) != len(found)):
            return original
        order = next(iter(refs),'')
        return [replace(o,order=o.order or order) for o in found]
    result = []
    for item in base:
        matches = [o for o in found if o.kind == item.kind and all(
            not a or not b or a==b for a,b in ((o.day,item.day),(o.end,item.end),(o.time,item.time),
                                              (o.origin,item.origin),(o.city,item.city)))]
        if len(matches) == 1:
            other = matches[0]
            specific = item.title and not item.title.startswith('Проживание ·')
            item = replace(item, title=item.title if specific else other.title, order=item.order or other.order,
                           origin=item.origin or other.origin, city=item.city or other.city, day=item.day or other.day,
                           end=item.end or other.end, time=item.time or other.time)
        result.append(item)
    return result
