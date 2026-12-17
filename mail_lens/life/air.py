"""Подтверждённые сегменты авиаперелётов. Не сохраняем данные пассажира и коды брони."""

from datetime import date, datetime, timedelta
import re

from .airport_codes import AIRFIELDS
from .providers import AIRLINES, DOMAINS, service

_STATUS = {
    'ReservationConfirmed': 'planned', 'Confirmed': 'planned',
    'ReservationCancelled': 'cancelled', 'ReservationCanceled': 'cancelled',
    'Cancelled': 'cancelled', 'Canceled': 'cancelled',
    'ReservationPending': 'review', 'Pending': 'review',
    'ReservationHold': 'review', 'Hold': 'review',
}
_DATE_TIME = re.compile(r'\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:?\d\d)?')
_AIRLINE = re.compile(r'\b(?:[A-Z][A-Z0-9]|[0-9][A-Z])[- ]?[0-9]{1,4}[A-Z]?\b')
_PAIR = re.compile(r'\b([A-Z]{3})(?:[ /-]?)([A-Z]{3})\b')
_HOUR = re.compile(r'(?<![\w:.])(?:[01]\d|2[0-3]):?[0-5]\d(?![\w:.])')
_INACTIVE = re.compile(r'\b([A-Z]{3})[ /-]?([A-Z]{3}) +(?:HX|HL|HN|UC|UN|US|XX|WL)\d{1,2}\b')
_PASS = re.compile(r'\b(?:boarding (?:pass(?:es)?|cards?)|посадочн\w* талон\w*|carte d.embarquement|bordkarte)\b',re.I)
_PASS_PROMPT = re.compile(r'\b(?:как|получите|получить|получение|зарегистрируйтесь|запросите|не готов|не выдан|'
                          r'будет|how to|get your|request|issue with|not available|will be|check[ -]in is open)\b',re.I)
_PASS_HEAD = re.compile(r'^(?:(?:ваш\w*|your|электронн\w*|мобильн\w*|mobile|electronic) ){0,3}$',re.I)
_BILINGUAL = re.compile(r'\b(откуда|куда|вылет|отправление|дата(?: вылета)?|время вылета|прил[её]т|посадка|рейс)'
                         r' *[/|] *(?:departure(?: time| date)?|arrival|boarding(?: time)?|from|to|date|flight)\b',re.I)
_CARD_COLUMN = re.compile(r' +(?=(?:from|to|date|departure(?: time| date)?|arrival|boarding(?: time)?|'
                          r'откуда|куда|вылет|дата вылета|время вылета|посадка(?: до)?) *:)',re.I)
_NOT_DEPARTURE = re.compile(r'^(?:начало посадки|окончание посадки|посадка|выход|регистрация|'
                            r'gate|boarding(?! (?:pass|card))|check[ -]in|security|seat)\b',re.I)
_SHORT_DATE = re.compile(r'(?<!\w)\d\d?[ .-]*[a-zа-яё]{3,10}\.?(?!\w|[ ,.-]*\d{4})',re.I)
_SHORT_COLUMNS = re.compile(rf'({_SHORT_DATE.pattern})(?: +({_SHORT_DATE.pattern}))?',re.I)
_CODES_LINE = re.compile(r'^([A-Z]{3})[ /|]+([A-Z]{3})(?= |$)')
_NAMED_AIRPORT = re.compile(r"[\w .,'’‐‑-]{2,62}?\(([A-Z]{3})\)")
_NAMED_PAIR = re.compile(_NAMED_AIRPORT.pattern+' '+_NAMED_AIRPORT.pattern)
_DEPARTURE_HEADER = re.compile(r'\b(?:рейс|flight)\b.*\b(?:дата|date)\b.*\b(?:вылет|отправление|departure)\b',re.I)
_FLIGHT_NOTICE = re.compile(r"(?:details (?:of|on) )?your flight to ([^()\d\n]{2,64}) "
                            r"\((\d\d?)/(\d\d?)/(\d{4})\)", re.I)


def notice_conflicts(subject, city, start, end):
    """Дату рейса в теме сверяем в обоих порядках. Саму дату из темы не подставляем."""
    from .international import known_town
    match = _FLIGHT_NOTICE.fullmatch(' '.join(subject[:512].split()))
    if not match or not start or not city or known_town(match[1]) != city:
        return False
    first, second, year = map(int, match.groups()[1:])
    days = set()
    for day, month in ((first, second), (second, first)):
        try:
            days.add(date(year, month, day).isoformat())
        except ValueError:
            continue
    return bool(days) and days.isdisjoint((start, end))


def boarding_pass(subject,text=''):
    """Метка посадочного требует самого талона или явного упоминания выданного документа."""
    if _PASS.search(subject) and not _PASS_PROMPT.search(subject):
        return True
    for raw in text[:5000].splitlines()[:55]:
        line=' '.join(raw.split())
        if not (match:=_PASS.search(line)) or _PASS_PROMPT.search(line):
            continue
        if _PASS_HEAD.fullmatch(line[:match.start()]) or re.search(
                r'\b(?:attached|во вложении|прилагается|приложен|отправляем|направляем)\b',line,re.I):
            return True
    return False


def boarding_text(text,posted):
    """Нормализуем столбцы талона. Время закрытия выхода не относится к вылету."""
    from .international import _NOT_CODES,personal_field,skip_line
    from .read import _MONTHS
    from .timetable import boarding_day, BOARD_DATES
    lines=_CARD_COLUMN.sub('\n',_BILINGUAL.sub(r'\1',text)).splitlines()
    clean=[]
    skip_time=False
    def code(value):
        return value in AIRFIELDS and value not in _NOT_CODES
    def conflicting_date(value,days):
        return (_SHORT_DATE.fullmatch(value) and value.lstrip('0123456789 .-')[:3].lower() in _MONTHS
                and boarding_day(value,posted)!=days)
    for i,line in enumerate(lines):
        if skip_time:
            skip_time=False
            if re.fullmatch(r'\d\d?:\d\d',line):continue
        if _NOT_DEPARTURE.match(line):
            skip_time=True
            continue
        if len(line)<=220 and not (personal_field(line) or skip_line(line)):
            if (clean and len(clean[-1])<120 and _DEPARTURE_HEADER.search(clean[-1])
                    and (flight:=_AIRLINE.match(line)) and line[:2] in AIRLINES):
                # После общей шапки «Рейс Дата Вылет» идут три значения.
                line='Departure: '+line[flight.end():].strip()
            if (named:=_NAMED_AIRPORT.fullmatch(line)) and code(named[1]):
                line=named[1]
            elif (pair:=_NAMED_PAIR.fullmatch(line)) and all(map(code,pair.groups())):
                line=' '.join(pair.groups())
            if (pair:=_CODES_LINE.match(line)) and code(pair[1]) and code(pair[2]):
                line=pair[1]+' → '+pair[2]+line[pair.end():]
            if code(line) and clean and code(clean[-1]):
                line=clean.pop()+' → '+line
            columns=_SHORT_COLUMNS.fullmatch(line)
            if columns or BOARD_DATES.fullmatch(line):
                label=lines[i-1] if i else ''
                if (skip_line(label) or personal_field(label) or _NOT_DEPARTURE.match(label)
                        or re.fullmatch(r'(?:issue date|date of issue|дата выдачи) *:?',label,re.I)):
                    continue
            # На талонах встречается «02MAR». Допускаем только ближайшие двое суток.
            if columns:
                # Подписи могут быть в соседней строке. Два разных дня в двух
                # отдельных строках без подписи не задают дату отправления.
                days=[next(iter(boarding_day(v,posted)), '') for v in columns.groups() if v]
                if len(days)==1 and days[0] and any(
                        conflicting_date(other,days)
                        for other in lines[max(i-1,0):i+2]):
                    continue
                if all(days) and days[0]<=days[-1]:
                    line=' '.join(days)
                elif len(days)==2:
                    continue
            elif match:=_SHORT_DATE.search(line):
                prefix=line[:match.start()].strip(' :')
                if not prefix or '→' in prefix or re.fullmatch(
                        r'дата(?: вылета)?|вылет|departure(?: date)?|date|flight date',prefix,re.I):
                    days=boarding_day(match[0],posted)
                    if len(days)==1:
                        line=line[:match.start()]+days[0]+line[match.end():]
            line=re.sub(r'^flight date\b(?! departure)','Date',line,flags=re.I)
        clean.append(line)
    return '\n'.join(clean)


def unconfirmed(line):
    """Места ожидают подтверждения или сняты. На активный билет такая строка не указывает."""
    m=_INACTIVE.search(line)
    return bool(m and m[1] in AIRFIELDS and m[2] in AIRFIELDS and _AIRLINE.search(line[:m.start()]))


def recognized(sender):
    match = re.search(r'@([a-z0-9.-]+)>?\s*$',sender,re.I) if isinstance(sender,str) else None
    if not match:
        return False
    vendor,mode = service(match[1])
    return mode=='flight' or vendor in DOMAINS['']


def _stamp(value):
    if isinstance(value,str) and _DATE_TIME.fullmatch(value):
        try:
            return datetime.fromisoformat(value.replace('Z','+00:00'))
        except ValueError:
            pass
    return None


def _airport(field):
    if not isinstance(field,dict):
        return ''
    code=field.get('iataCode')
    return code if isinstance(code,str) and len(code)==3 and code in AIRFIELDS else ''


def capture(row, *bodies):
    from . import schema_org
    entries = schema_org.capture(row, *bodies)
    if not entries or not recognized(row.get('sender')):
        return
    legs = []
    for entry in entries:
        status=_STATUS.get(schema_org.label(entry.get('reservationStatus')),'review')
        flights=entry.get('reservationFor')
        for f in (flights if isinstance(flights,list) else [flights])[:12]:
            if not isinstance(f,dict) or 'Flight' not in schema_org.types(f):
                continue
            a,b=(_airport(f.get(k)) for k in ('departureAirport','arrivalAirport'))
            begin,finish=(_stamp(f.get(k)) for k in ('departureTime','arrivalTime'))
            if not a or not b or AIRFIELDS[a]==AIRFIELDS[b] or not begin:
                continue
            if finish:
                if not 0<=(finish.date()-begin.date()).days<=2:
                    continue
                if begin.tzinfo and finish.tzinfo and not timedelta() < finish-begin <= timedelta(hours=26):
                    continue
            # Время отправления остаётся местным временем аэропорта.
            segment=(a,b,begin.date().isoformat(),finish.date().isoformat() if finish else '',
                     begin.strftime('%H:%M'),status)
            airline=f.get('operatingAirline') or f.get('airline')
            code=airline.get('iataCode') if isinstance(airline,dict) else None
            legs.append(segment+(code,) if isinstance(code,str) and code in AIRLINES else segment)
    if legs:
        row['_air_segments'] = list(dict.fromkeys(legs))[:24]


def reservations(row):
    """Сверяем поля после промежуточного сохранения. Ввод не задаёт название города."""
    raw=row.get('_air_segments')
    if not isinstance(raw,list) or not recognized(row.get('sender')):
        return []
    legs={}
    for fields in raw[:24]:
        if not isinstance(fields,(tuple,list)) or len(fields) not in (6,7) or not all(isinstance(s,str) for s in fields):
            continue
        a,b,day,end,time,status=fields[:6]
        if a not in AIRFIELDS or b not in AIRFIELDS or AIRFIELDS[a]==AIRFIELDS[b] or status not in _STATUS.values():
            continue
        if not _stamp(day+'T'+time) or len(day)!=10 or len(time)!=5 or end and (len(end)!=10 or not _stamp(end+'T00:00')):
            continue
        key=(AIRFIELDS[a],AIRFIELDS[b],day,time)
        if key in legs:
            previous,old=legs[key]
            if status!=old or previous and end and previous!=end:
                status='review'
            end=previous or end
        legs[key]=(end,status)
    return [(a,b,day,end,time,status) for (a,b,day,time),(end,status) in legs.items()]


def timetable_line(line,posted):
    """Сплошная строка таблицы с кодом рейса, датой, парой аэропортов и двумя часами."""
    from .read import _DAY, _day
    from .international import personal_field, skip_line, _NOT_CODES
    if len(line)>200 or skip_line(line) or personal_field(line) or unconfirmed(line):
        return None
    if not _AIRLINE.search(re.sub(r'\bHK\d{1,2}\b',' ',line)):
        return None
    dates=[d for m in _DAY.finditer(line) if (d:=_day(m[0]))]
    if len(dates)!=1 or not -2<=(date.fromisoformat(dates[0])-date.fromisoformat(posted)).days<=440:
        return None
    rest=_AIRLINE.sub(' ',_DAY.sub(' ',line,count=1))
    pairs=[(a,b) for a,b in _PAIR.findall(rest) if a not in _NOT_CODES and b not in _NOT_CODES
           and a in AIRFIELDS and b in AIRFIELDS and AIRFIELDS[a]!=AIRFIELDS[b]]
    hours=_HOUR.findall(rest)
    if len(pairs)!=1 or len(hours)!=2:
        return None
    a,b=pairs[0]
    start=hours[0].replace(':','')
    end=(date.fromisoformat(dates[0])+timedelta(days=1)).isoformat() if re.search(r'\+1\b',rest) and dates[0]<'9999-12-31' else ''
    return AIRFIELDS[a],AIRFIELDS[b],dates[0],end,start[:2]+':'+start[2:]
