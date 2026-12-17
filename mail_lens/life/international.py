"""Язык расписаний. Форматы нормализуются только внутри транспортного подтверждения."""

from datetime import date
import re
import unicodedata


def _fold(word):
    return ''.join(ch for ch in unicodedata.normalize('NFKD',word.casefold()) if not unicodedata.combining(ch))


_MONTHS = {month:number for row in (
    'jan feb mar apr may jun jul aug sep oct nov dec',
    'january february march april may june july august september october november december',
    'janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre',
    'janv fevr mars avr mai juin juil aout sept oct nov dec',
    'januar februar marz april mai juni juli august september oktober november dezember',
    'jan feb mar apr mai jun jul aug sep okt nov dez',
    'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre',
    'gen feb mar apr mag giu lug ago set ott nov dic',
    'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre',
    'ene feb mar abr may jun jul ago sep oct nov dic',
    'janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro',
    'ocak subat mart nisan mayıs haziran temmuz agustos eylul ekim kasım aralık',
    'stycznia lutego marca kwietnia maja czerwca lipca sierpnia wrzesnia pazdziernika listopada grudnia',
) for number,month in enumerate(row.split(),1)}
_MONTHS['mrz']=3
_MONTHS['fev']=2

_WORD=r'[a-zÀ-žı]{3,14}'
_JOIN=r'(?:[./ -]{0,3}(?:de )?)'
_DATE=re.compile(
    rf'(?<!\w)(?:(\d{{1,2}}){_JOIN}({_WORD}),?{_JOIN}((?:19|20)?\d{{2}})(?!:\d|\w)|'
    rf'({_WORD})[ .-]{{1,3}}(\d{{1,2}})(?:st|nd|rd|th)?[,]? ((?:19|20)\d{{2}})|'
    r'((?:19|20)\d{2})年(\d{1,2})月(\d{1,2})日)(?!\d)', re.I)
CLOCK_PATTERN = r'([01]?\d|2[0-3])[:h]([0-5]\d)(?:[ \t\u202f\u00a0]?([ap])\.?m\.?(?!\w))?(?!\d)'
CLOCK = re.compile(r'(?<![\d:])' + CLOCK_PATTERN, re.I)
_NUMERIC=re.compile(r'(?<!\d)(?:(\d{1,2})/(\d{1,2})/((?:19|20)\d{2})|'
                    r'((?:19|20)\d{2})[./](\d{1,2})[./](\d{1,2}))(?!\d)')
_OFFER=re.compile(r'\b(?:discounts?|book now|save up to|sale|last chance|deals?|special offer|flash sale|'
                  r'book your|complete your booking|booking request|waiting for payment|payment failed|'
                  r'not (?:yet )?confirmed|price alert|pay now|flight alerts?|newsletter|your search|'
                  r'возможна отмена|подберите|покупайте|выгодн\w*|предложени\w*|напоминание об оплате|'
                  r'заказ ожидает оплаты|бронирование не подтверждено|в поисках|билеты от|проверочный код|'
                  r'как получить посадочн\w* талон|how to get (?:your )?boarding (?:pass|card)|'
                  r'payment (?:required|pending)|tickets? (?:not issued|pending|failed)|booking unsuccessful)\b',re.I)
_PROOF=re.compile(r'\b(?:e[ -]?tickets?|your (?:\w+ )?(?:tickets?|itinerary|boarding pass)|boarding pass|flight itinerary|'
                  r'(?:booking|reservation|order|flight|stay|ticket|journey|trip)(?: [\w-]+){0,3} (?:confirmation|confirmed)|'
                  r'confirmation (?:of|number)|reservation (?:number|reference)|'
                  r'(?:train )?tickets? (?:have been |has been )?issued|booking successful|'
                  r'(?:train|rail(?:way)?) tickets?|boarding card|'
                  r'billets?|reservierung|buchungsbest[aä]tigung|fahrkarte|fahrschein|online-ticket|'
                  r'bigliett[oi]|conferma (?:della )?prenotazione|billetes?|reserva confirmada|'
                  r'confirmation de r[ée]servation|ваучер|посадочн\w+ талон|успешная покупка|электронная регистрация)\b',re.I)
_KIND = {
    'hotel':r'\b(?:hotel|hostel|accommodation|property name|guest house|check[ -]?out|room type|lodging|'
            r'hebergement|unterkunft|alojamiento|проживание|апартаменты|гостевой дом|объекте? размещения|'
            r'бронирование жилья|бронирование квартиры|посуточная аренда)\b',
    'train':r'\b(?:trains?|rail(?:way|jet)?|railroad|shinkansen|bahn|zug|fahrkarte|treno|tren|sncf|sncb|nmbs|intercity|eurostar|tgv|'
            r'ж[ /-]?д биле\w+|поезд[аеу]?|железнодорожн\w*|контрольный купон|ржд|'
            r'frecciarossa|italo|eurocity|regional[e]?|rzd|сапсан|ласточка|аллегро|фпк)\b',
    'transport':r'\b(?:bus|coach|autobus|autob[uú]s|flixbus|автобус\w*|автовокзал\w*|маршрутк\w*)\b',
    'flight':r'\b(?:flight|boarding (?:pass|card)|air ticket|airline|airport|flug|volo|vol|vuelo|embarquement|'
             r'посадочн\w+ талон|авиарейс\w*|авиакомпани\w*)\b',
}
_KINDS={kind:re.compile(pattern,re.I) for kind,pattern in _KIND.items()}
_CANCEL=re.compile(r'\b(?:cancelled|canceled|reservation cancellation|booking cancellation|'
                   r'annul[ée]e?|storniert|stornierung|annullat[ao]|cancelad[ao]|refunded|'
                   r'бронирование аннулировано|возврат выполнен|возврат оформлен|билеты возвращены)\b',re.I)
_OPTIONAL=re.compile(r'\b(?:if|unless|may be|might be|could be|policy|terms|not|\w*able to|will be|'
                     r'если|может быть|не|условия|правила|при отмене|бесплатная)\b',re.I)
_REVIEW=re.compile(r'\b(?:wait[\s-]?list(?:ed)?|pending exchange|exchange request|reissue requested|'
                   r'cancellation request|refund request|pending cancellation|partially refunded|partial refund|'
                   r'requested a refund|cancellation pending|pending approval|pending payment|awaiting payment)\b',re.I)
_CHANGE=re.compile(r'\b(?:rescheduled|schedule change|flight changed|new departure|booking modified|'
                   r'(?:ticket|booking|reservation) (?:was |has been )?(?:reissued|exchanged|rebooked)|rebooking confirmed)\b',re.I)
_REFERENCE=re.compile(r'\b(?:booking|reservation|ticket|confirmation|itinerary|order|record locator|pnr|'
                      r'buchung|buchungsnummer|r[ée]servation|prenotazione|reserva|локатор|номер брони)'
                      r'(?:[ -](?:reference|ref\.?|code|id|number|no\.?))?\s*[#:№-]\s*'
                      r'([a-z0-9][a-z0-9-]{4,29})(?![\w-])',re.I)


def proof(text):
    return bool(_PROOF.search(text))


def reject(subject):
    return bool(_OFFER.search(subject))


def kind_hint(subject,body):
    for text in (subject,body[:1800]):
        for kind,pattern in _KINDS.items():
            if pattern.search(text):return kind
    return ''


def adjustment(subject,body):
    for line in (subject,*body.splitlines()[:8]):
        if _REVIEW.search(line):return 'review'
        if _OPTIONAL.search(line):continue
        if _CANCEL.search(line):return 'cancelled'
        if _CHANGE.search(line):return 'changed'
    return ''


def reference(text):
    for match in _REFERENCE.finditer(text):
        code=match[1]
        if re.search(r'\d',code) or re.fullmatch('[A-Z]{5,8}',code) and code not in {'NUMBER','TICKET','FLIGHT','BOOKING','HOTEL'}:
            return code.upper()
    return ''


def _date(match):
    if match[1]:
        # В соседних колонках «03 MAR 04 MAR» второе число — день, не год.
        if len(match[3]) == 2 and (word := re.match(r' +([a-zÀ-ž]{3,14})\b', match.string[match.end():match.end()+18], re.I)):
            if _fold(word[1]) in _MONTHS:
                return match[0]
        day=int(match[1])
        month=_MONTHS.get(_fold(match[2]),0)
        year=int(match[3])+(2000 if len(match[3])==2 else 0)
    elif match[4]:
        month=_MONTHS.get(_fold(match[4]),0)
        day,year=int(match[5]),int(match[6])
    else:
        year,month,day=map(int,match.group(7,8,9))
    try:return date(year,month,day).isoformat()
    except ValueError:return match[0]


def time_value(match):
    hour=int(match[1])
    if match[3]:
        if not 1<=hour<=12:return ''
        hour=hour%12+12*(match[3].lower()=='p')
    return f'{hour:02}:{match[2]}'


def normalize(text,*,day_first=False):
    if _NUMERIC.search(text):
        us=bool(re.search(r'\bmm/dd/yyyy\b',text,re.I))
        european=day_first or bool(re.search(r'\bdd/mm/yyyy\b|[а-яё]{3,}',text,re.I))
        def numeric(m):
            if m[4]:
                year,month,day=map(int,m.group(4,5,6))
            else:
                day,month,year=map(int,m.group(1,2,3))
                if us or not day_first and month>12 and day<=12:day,month=month,day
                elif not european and day!=month and day<=12 and month<=12:return '[?]'
            try:return date(year,month,day).isoformat()
            except ValueError:return '[?]'
        text=_NUMERIC.sub(numeric,text)
    return CLOCK.sub(lambda m: time_value(m) or '[?]', _DATE.sub(_date,text))

# Даты и время читаем только в строках маршрута, без дат рождения и оплаты.
_LABELS={
    'start':r'from|departure(?: airport| station| date(?: and time)?)?|departing(?: from)?|dep(?:art)?\.?|origin|abfahrt|von|d[ée]part|partenza|salida|отправление|вылет|откуда|пункт отправления|станция отправления|начало поездки|вокзал отправления',
    'end':r'to|destination(?: station)?|arrival(?: airport| station| date| time)?|arriving(?: at)?|arr(?:ive)?\.?|ankunft|nach|arriv[ée]e|arrivo|llegada|прибытие|прил[её]т|куда|пункт назначения|станция (?:назначения|прибытия)|вокзал прибытия|дата прибытия',
    'date':r'date(?: of (?:travel|departure|journey))?|travel date|journey date|train date|datum|data|fecha|дата(?: поездки| проезда| отправления| вылета| и время отправления)?',
    'time':r'time|departure time|zeit|heure|ora|hora|время(?: отправления| вылета)?',
}
_FIELD=re.compile('^(?:'+'|'.join(f'(?P<{k}>{v})' for k,v in _LABELS.items())+r')(?:[: ]+|$)(.*)$',re.I)
_SKIP=re.compile(r'\b(?:payment|purchase|issued|invoice|birth|passenger|cancellation|refund|reservation date|'
                 r'booking date|ordered|order date|date of booking|baggage|example|sample|условия|пассажир\w*|пример|'
                 r'оплат\w*|дата заказа|дата покупки|дата оформления|дата рождения|стоимость|возврат\w*|'
                 r'кассовый чек|если|телефон|код подтверждения|пароль|реклам\w*)\b|@',re.I)
_DIRECTION=re.compile(r'\s*(?:→|➝|➜|⟶|->|—|–)\s*|\s+(?:-|to|vers|nach|a|à|до)\s+',re.I)
_COMPACT=re.compile(r'(?<![A-Z])([A-Z]{3,4})\s*[-/]\s*([A-Z]{3,4})(?![A-Z])')
_AIR_TIME=re.compile(r'\b([A-Z]{3,4}) +(\d{1,2}:\d{2})\b')
_AIRFIELD=re.compile(r'\b[A-Z]{3,4}\b')
_NOT_CODES=frozenset('JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC MON TUE WED THU FRI SAT SUN FROM TIME DATE GATE TAX AIR BAG FARE PAID TOTAL EUR USD RUB KZT BYN ARR DEP WED TKT PNR ROW SEAT'.split())
_STATIONS={
    'brussels':'Брюссель','antwerpen':'Антверпен','antwerp':'Антверпен','anvers':'Антверпен',
    'brugge':'Брюгге','bruges':'Брюгге','gent':'Гент','gand':'Гент','ghent':'Гент',
    'liège':'Льеж','liege':'Льеж','luik':'Льеж','leuven':'Лёвен','louvain':'Лёвен',
    'louvain-la-neuve':'Лувен-ла-Нёв','charleroi':'Шарлеруа','oostende':'Остенде','ostend':'Остенде',
    'namur':'Намюр','namen':'Намюр','mechelen':'Мехелен','malines':'Мехелен','mons':'Монс','lille':'Лилль',
    'hasselt':'Хасселт','kortrijk':'Кортрейк','courtrai':'Кортрейк','tournai':'Турне',
    'gare du nord':'Париж','gare de lyon':'Париж','paris bercy':'Париж','berlin hbf':'Берлин',
    'wien':'Вена','köln':'Кёльн','koeln':'Кёльн','frankfurt main':'Франкфурт-на-Майне',
    'münchen':'Мюнхен','munchen':'Мюнхен','brussel':'Брюссель','bruxelles':'Брюссель',
    'roma':'Рим','venezia':'Венеция','milano':'Милан','firenze':'Флоренция','napoli':'Неаполь',
    'warszawa':'Варшава','praha':'Прага','st pancras':'Лондон','saint petersburg':'Санкт-Петербург',
    'st. petersburg':'Санкт-Петербург','санкт-петербург':'Санкт-Петербург','спб':'Санкт-Петербург',
    'moskva':'Москва','moscow':'Москва','киевский вокзал':'Москва',
    'saint-petersbourg':'Санкт-Петербург','минск-пассажирский':'Минск',
    'с-петербург':'Санкт-Петербург','ст-петербург':'Санкт-Петербург','спб-главн':'Санкт-Петербург',
    'с петербург':'Санкт-Петербург','ленинградский вокзал':'Москва','с-петерб':'Санкт-Петербург',
    'с.-петербург':'Санкт-Петербург','ст.петербург':'Санкт-Петербург','петербург-гл':'Санкт-Петербург',
    'москва-каз':'Москва','москва-кур':'Москва','москва-окт':'Москва','москва-пасс':'Москва',
    'москва-яр':'Москва','москва-бел':'Москва','москва-киев':'Москва','москва-пав':'Москва',
    'н.новгород':'Нижний Новгород','н. новгород':'Нижний Новгород','н новгород':'Нижний Новгород',
    'екатеринбург-пасс':'Екатеринбург','ростов-гл':'Ростов-на-Дону','ростов-главный':'Ростов-на-Дону',
    'нижний новгород моск':'Нижний Новгород','нижний новгород москов':'Нижний Новгород',
    'shin-osaka':'Осака','shin osaka':'Осака','shinosaka':'Осака','син-осака':'Осака',
    'shinjuku':'Токио','shinagawa':'Токио','ueno station':'Токио','tokyo station':'Токио',
    'beijingnan':'Пекин','beijingxi':'Пекин','beijingbei':'Пекин','beijingchaoyang':'Пекин',
    'shanghaihongqiao':'Шанхай','shanghainan':'Шанхай','guangzhounan':'Гуанчжоу','guangzhoudong':'Гуанчжоу',
    'shenzhenbei':'Шеньчжень','xianbei':'Сиань',"xi'anbei":'Сиань','xian north':'Сиань',
    'nanjingnan':'Нанкин','suzhoubei':'Сучжоу','chengdudong':'Чэнду','hong kong west kowloon':'Гонконг',
    'edinburgh':'Эдинбург','king’s cross':'Лондон',"king's cross":'Лондон','euston':'Лондон',
    'london paddington':'Лондон','london victoria':'Лондон','manchester piccadilly':'Манчестер',
    'birmingham new street':'Бирмингем','glasgow central':'Глазго','liverpool lime street':'Ливерпуль',
}
_STATION_TOWNS={value.casefold():value for value in _STATIONS.values()}
_STATION=re.compile(r'(?<!\w)(?:'+'|'.join(map(re.escape,sorted(_STATIONS,key=len,reverse=True)))+r')(?!\w)')
_LODGING={
    'city':r'city|town|destination|город|ville|stadt|citt[aà]|ciudad|miasto|место размещения',
    'address':r'address|(?:hotel|property|accommodation) address|adresse|indirizzo|direcci[oó]n|адрес(?: отеля| проживания| объекта(?: размещения)?| размещения| гостиницы)?|location',
    'title':r'hotel(?: name)?|property(?: name)?|accommodation(?: name)?|hostel|h[oô]tel|unterkunft|alojamiento|апартаменты|гостевой дом|(?:название |наименование )?(?:объект(?:а)?(?: размещения)?|отел[ья]|гостиниц[аы])',
    'start':r'check[ -]?in(?: date)?|arrival(?: date)?|anreise|anreise am|arriv[ée]e|arrivo|entrada|llegada|заезд|заселение|дата(?: и время)? (?:заезда|заселения)',
    'end':r'check[ -]?out(?: date)?|departure(?: date)?|abreise|abreise am|d[ée]part|partenza|salida|выезд|выселение|дата(?: и время)? (?:выезда|выселения)',
}
_HOTEL_FIELD=re.compile('^(?:'+'|'.join(f'(?P<{k}>{v})' for k,v in _LODGING.items())+r')(?:[: ]+|$)(.*)$',re.I)
_PERSONAL=re.compile(r'\b(?:passport|identity|guest(?: name| id| details)|name of guest|customer|card number|'
                     r'email|phone|passenger|surname|first ?name|last ?name|given name|pr[ée]nom|nom|reservation code|'
                     r'имя гостя|фио|фамилия|паспорт|номер документа|пассажир\w*|гость|телефон|код брони)\b',re.I)


def personal_field(text):
    return bool(_PERSONAL.search(text))


def airports(line):
    """Поиск только на строках с двумя временами или в полях аэропортов."""
    from .airport_codes import AIRFIELDS
    return [AIRFIELDS[c] for c in _AIRFIELD.findall(line) if c not in _NOT_CODES and c in AIRFIELDS]


def endpoint(value,air=False):
    """Название возвращается только из справочника. Код аэропорта ищем в поле рейса."""
    from .postcards import _towns, _canon, locations
    from .airport_codes import AIRFIELDS
    if not value or len(value)>220 or _SKIP.search(value) or personal_field(value):return ''
    if air:
        literal=re.findall(r'[(\[]([A-Z]{3,4})[)\]]',value)
        resolved={AIRFIELDS[a] for a in literal if a in AIRFIELDS} if literal else set(airports(value))
        if len(resolved)==1:return resolved.pop()
        if len(resolved)>1:return ''
    text=value.casefold()
    if text in _STATION_TOWNS:return _STATION_TOWNS[text]
    if match:=_STATION.search(text):return _STATIONS[match[0]]
    # Выделяем станции с дефисом до выделения частей сложных названий.
    plain=re.sub(r'[-‐‑–](?:hbf|midi|nord|sud|est|ouest|centrale?|gare|пасс(?:ажирский)?|главный|вокзал)\b',' ',value,flags=re.I)
    direct=_towns().get(_canon(plain))
    if direct:return direct
    names=[s for s,_,_ in locations(plain) if s not in {'Московский','Внуково','Клинский'}]
    if air:
        from .read import _IATA
        names=[_IATA.get(name.upper(),name) for name in names]
    return names[0] if names and len(set(names))==1 else ''


def known_town(name):
    """Распознаём только полное название, включая местные варианты написания."""
    from .postcards import _towns, _canon
    word=_canon(name)
    return _STATIONS.get(word) or _towns().get(word,'')


def city_key(name):
    """Сопоставляем известные написания города, сохраняя исходные поля в событии."""
    return (known_town(name) or name).casefold()


def skip_line(line):
    return bool(_SKIP.search(line))


def _fields(lines,pattern):
    for i,line in enumerate(lines):
        if len(line)>360 or _SKIP.search(line):continue
        match=pattern.fullmatch(line)
        if not match:continue
        label=next(name for name,v in match.groupdict().items() if v is not None)
        value=match.groups()[-1].strip()
        if not value and i+1<len(lines) and not pattern.match(lines[i+1]):
            value=lines[i+1]
        if value and not _SKIP.search(value):
            yield i,label,value


def _day_of(line,posted):
    from .read import _DAY,_day
    if not line or len(line)>440 or _SKIP.search(line):return ''
    for m in _DAY.finditer(line):
        stamp=_day(line[m.start():m.end()+6],posted)
        if stamp:return stamp
    return ''


_CONFIRMED_STAY=re.compile(
    r'\b(?:бронирование|бронь)(?: проживания)? в (.{2,95}?) (?:успешно )?(?:подтвержд[её]н[оа]|отмен[её]н[оа]|аннулирован[оа])\b|'
    r'\b(?:booking|reservation|stay) at (.{2,95}?) (?:is |has been |was )?(?:confirmed|cancelled|canceled)\b|'
    r'^(.{2,95}?) (?:ожидает вас|ждёт вас|ждет вас|is expecting you|[—–-] ваше проживание)\b',re.I|re.M)
_PROPERTY_HEADER=re.compile(r'^(?:информация (?:об объекте размещения|об отеле|о гостинице)|'
                            r'объект размещения|ваш отель|property details|hotel information|accommodation details)'
                            r'(?:[: ]*\n|: )([^\n]{2,130})$',re.I|re.M)
_STAY_LABEL=r'(?:объект[ае]? размещения|место размещения|название отеля|подтверждено|property name|hotel name)'
_INLINE_STAY=re.compile(
    rf'(?:\b{_STAY_LABEL}\b[:. !—–-]*|^(?![^\n]{{1,93}}{_STAY_LABEL}))'
    r'([^\n]{2,95}?)(?=(?: *\n| +)(?:номер(?:а)?(?: [№#]?\d+)?|room(?: type)?|'
    r'дата заезда|заезд|выезд|check[ -]?in|адрес|address)\b)',re.M|re.I)
_STAY_WORD=re.compile(r'\b(?:hotel|hotels|apartments?|suites?|inn|resort|hostel|lodge|guesthouse|'
                      r'отель|гостиница|апарт-отель|апартаменты|хостел|гостевой дом)\b',re.I)
_AMBIGUOUS_STAY=re.compile(r'^(?:проживание|объект(?:е)? размещения|отель|гостиница|апартаменты|hotel|'
                            r'property|accommodation|бронь отеля|жильё|информация об объекте размещения|'
                            r'информация|information|hotel information|property details|accommodation details|details|ждёт вас|'
                            r'наименование|местоположение|подробнее|посмотреть на карте)(?:$| · )|'
                            r'\b(?:подтвержд\w+|данные гостя|подробнее|код доступа|на карте|'
                            r'confirmation|booking|guest details|reservation|address|room type|check[ -]?(?:in|out))\b',re.I)


def property_name(value):
    """Оставляем только имя объекта. Заголовок раздела и данные гостя им не являются."""
    from .postcards import _hotel_title, _towns, _canon
    # В подтверждении «в г. …» называет город, а объект идёт отдельной строкой.
    if re.match(r'^г\.',value,re.I):return ''
    value=re.split(r'(?:\s+|\|)(?:адрес|город|дата заезда|заезд|выезд|телефон|адрес объекта|'
                   r'address|hotel address|city|check[ -]?in|guest name|phone)\s*:',value,maxsplit=1,flags=re.I)[0]
    value=re.sub(r'^(?:отеле|гостинице|в (?:отеле|гостинице)|название(?: объекта| отеля)?|отель:|hotel:)\s*[: ]+', '',value,flags=re.I)
    value=re.sub(r'\s*(?:[★☆*]{1,5}|[1-5]\s*(?:зв[её]зд\w*|[★*]|stars?))\s*$', '',value,flags=re.I)
    value=_hotel_title(value.strip(' \t"«»“”'))
    if (not value or _AMBIGUOUS_STAY.search(value) or _canon(value) in _towns()
            or re.search(r'\b(?:passport|address|гост[ья]|телефон|адрес|оплата|номер|код|дата|контакты|'
                         r'улица|ул|проспект|офис|квартира \d|дом \d|pin|phone|паспорт|имя|фамилия|'
                         r'гостей|guest(?! house)|объект[ае]? размещения|размещения|бронирование|'
                         r'checkin|checkout|даты|заезд|выезд)\b|[№#]|\d{4}-\d\d-\d\d',value,re.I)):
        return ''
    return value


def stay_name(text,initial=''):
    """От более явных формулировок к заголовкам вложенных блоков."""
    scope=text[:10000]
    sources=[(next(x for x in m.groups() if x) for m in _CONFIRMED_STAY.finditer(scope)),
             (m[1] for m in _INLINE_STAY.finditer(scope) if _STAY_WORD.search(m[1])),
             (s for _,key,s in _fields(scope.splitlines(),_HOTEL_FIELD) if key=='title'),
             (m[1] for m in _PROPERTY_HEADER.finditer(scope)),(initial,)]
    for candidates in sources:
        names={name.casefold():name for value in candidates if (name:=property_name(value))}
        if names:return next(iter(names.values())) if len(names)==1 else ''
    return ''


_STAY_RANGE=re.compile(r'^(?:срок проживания|даты (?:проживания|поездки|бронирования)|период (?:проживания|бронирования)|'
                       r'проживание|даты заезда и выезда|stay dates|dates of stay|stay period)[: ]*\n?([^\n]{6,120})$',re.I|re.M)


def _stay_dates(text,posted):
    from .read import _DAY
    for match in _STAY_RANGE.finditer(text):
        value=match[1]
        if personal_field(value) or _SKIP.search(value):continue
        stamps=list(_DAY.finditer(value))
        if len(stamps)!=2:continue
        first,last=stamps
        if not re.fullmatch(r' *(?:[-—–]|по|до|to|until) *',value[first.end():last.start()],re.I):continue
        start,end=_day_of(first[0],posted),_day_of(last[0],posted)
        if start and end and start<end:yield start,end


def lodging(text,posted,initial):
    """Бронь с парой дат и городом. В результат не попадают улицы или данные гостя."""
    from .read import _clock
    title,city,start,end,clock=initial
    title=stay_name(text,title)
    if personal_field(city):city=''
    # HTML-таблицы иногда превращаются в одну строку с несколькими подписями.
    lines=re.sub(r' +(?=(?:адрес(?: отеля)?|город|hotel address|city):|(?:стоимость|цена|сумма|итого|total price)\b|'
                 r'(?:заезд|выезд|дата (?:заезда|выезда)|check[ -]?(?:in|out)(?: date)?)(?:[: ]|$))',
                 '\n',text,flags=re.I).splitlines()[:100]
    sets={name:set() for name in _LODGING}
    for arrival,departure in _stay_dates(text,posted):
        sets['start'].add(arrival)
        sets['end'].add(departure)
    for _,field,value in _fields(lines,_HOTEL_FIELD):
        if field in ('start','end'):
            day=_day_of(value,posted)
            if day:sets[field].add(day)
            if field=='start' and day and not clock:clock=_clock(value)
        elif field=='city':
            name=endpoint(value)
            if name:sets[field].add(name)
        elif field=='address':
            parts=re.split(r'[,;]',value)
            towns=[endpoint(part.strip()) for part in parts if not re.search(r'\b(?:road|street|platz|rue|strasse|street|ул\.?|улица)\b',part,re.I)]
            towns=[t for t in towns if t]
            if len(set(towns))==1:sets[field].add(towns[0])
    def single(field,fallback=''):
        options=sets[field]
        if len(options)>1:return ''
        return next(iter(options),fallback)
    if not city:city=single('city') or single('address')
    if not city and len(sets['city'])<2 and len(sets['address'])<2:
        from .postcards import booked_city
        city=booked_city(lines[0]) if lines else ''
    start=single('start',start)
    end=single('end',end)
    if not city and title and not sets['city'] and not sets['address']:city=endpoint(title)
    if not title and city and start and end:title='Проживание · '+city
    if start and end and (date.fromisoformat(end)-date.fromisoformat(start)).days>370:end=''
    return title,city,start,end,clock


_RAIL_COLUMN=re.compile(r' +(?=(?:from|to|departure(?: station| time| date)?|arrival(?: station| time| date)?|'
                        r'travel date|journey date|date of travel|valid on|'
                        r'отправление|прибытие|станция (?:отправления|прибытия|назначения)|откуда|куда|'
                        r'дата отправления|время отправления|дата прибытия)\s*:)',re.I)
_RAIL_DATE=re.compile(r'^(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*[, ]+)?(?:\d{4}-\d\d-\d\d|\d{1,2}[./ ])',re.I)
_RAIL_DATE_TIME=re.compile(r'(?<!\d)(?:\d{4}-\d\d-\d\d|\d\d?\.\d\d?\.\d{4})[ ,]*(?:в )?\d\d?:\d\d(?!\d)',re.I)


def _rail_format(text):
    """Выгрузка билета может сохранить две ячейки таблицы на одной строке."""
    text=_RAIL_COLUMN.sub('\n',text)
    for label,fields in (
        ('From',r'de|van|boarding station|station of departure|origin station'),
        ('To',r'à|a|naar|alighting station|station of arrival'),
        ('Date',r'date du voyage|reisdatum|valid on|travel day|date of train departure'),
        ('Departure',r'departure date (?:and|&) time|дата и время отправления(?: поезда)?'),
        ('Arrival',r'arrival date (?:and|&) time|дата и время прибытия(?: поезда)?'),
    ):
        text=re.sub(rf'(?im)^(?:{fields}) *(?=:|$)',label,text)
    text=re.sub(r'(?im)^(?:\[?trip\.com\]?[ :–-]*)?(?:(?:your )?train tickets? (?:have been |has been )?issued|'
                r'tickets? issued|booking successful)\b[: \]–-]*','',text)
    # В ячейке может оказаться сначала станция, затем время отправления либо наоборот.
    rows=text.splitlines()
    for i,line in enumerate(rows[:-2]):
        if not re.fullmatch(r'отправление|прибытие|departure|arrival',line.rstrip(':'),re.I):continue
        a,b=rows[i+1:i+3]
        if _FIELD.match(a) or _FIELD.match(b) or len(a)+len(b)>190:continue
        if (endpoint(a) and _RAIL_DATE_TIME.search(b) or endpoint(b) and _RAIL_DATE_TIME.search(a)):
            rows[i]=line.rstrip(':')+': '+a+' '+b
            rows[i+1]=rows[i+2]=''
    return '\n'.join(filter(None,rows))


def _bilingual_rail(rows,i,posted):
    """Направление напечатано дважды. За ним идут две пары дат и время в пути."""
    from .read import _clock
    header=rows[i]
    if ' / ' not in header or len(header)>360 or i+8>=len(rows) or personal_field(header) or skip_line(header):return
    original,_,translated=header.partition(' / ')
    stations=_DIRECTION.split(original)
    if len(stations)!=2 or len(_DIRECTION.split(translated))!=2:return
    a,b=map(endpoint,stations)
    if not a or not b or a==b:return
    days=[]
    for j in (i+1,i+3):
        if not re.fullmatch(r'\d\d? [а-яё]{3,10}, [а-я]{2}',rows[j],re.I):return
        stamp=_day_of(rows[j],posted)
        mirror=re.fullmatch(r'/ (\d\d?) ([a-z]{3,10}), ([a-z]{3})',rows[j+1],re.I)
        if not stamp or not mirror:return
        day=date.fromisoformat(stamp)
        if (day.day!=int(mirror[1]) or day.month!=_MONTHS.get(mirror[2].lower()) or
                mirror[3].lower()!=('mon','tue','wed','thu','fri','sat','sun')[day.weekday()]):return
        days.append(day)
    if not 0<=(days[1]-days[0]).days<=10:return
    leave,duration,translation,arrive=rows[i+5:i+9]
    if not re.fullmatch(r'\d{1,3}ч(?: \d\d?м)?',duration,re.I) or not translation.startswith('/ '):return
    if not all(re.fullmatch(r'\d\d?:\d\d',t) and _clock(t) for t in (leave,arrive)):return
    if days[0]==days[1] and _clock(arrive)<=_clock(leave):return
    return a,b,days[0].isoformat(),days[1].isoformat(),_clock(leave)


def _rail_table(rows,posted):
    """Подписанные или печатные строки, где у обеих станций есть дата и время."""
    from .read import _clock
    used=-1
    for i,line in enumerate(rows):
        if i<=used or len(line)>360 or _SKIP.search(line) or personal_field(line):continue
        if re.match(r'^(?:прибытие|arriv\w*)\b',line,re.I):continue
        stamps=list(_RAIL_DATE_TIME.finditer(line))
        if len(stamps)==2:
            first,last=stamps
            a,b,c=endpoint(line[:first.start()]),endpoint(line[first.end():last.start()]),endpoint(line[last.end():])
            if bool(a)==bool(c):continue
            origin,city=(a,b) if a else (b,c)
        elif len(stamps)==1 and i+1<len(rows):
            following=rows[i+1]
            if len(following)>360 or _SKIP.search(following) or personal_field(following):continue
            if re.match(r'^(?:отправление|dep\w*)\b',following,re.I):continue
            second=list(_RAIL_DATE_TIME.finditer(following))
            if len(second)!=1:continue
            first,last=stamps[0],second[0]
            origin,city=endpoint(line),endpoint(following)
        else:continue
        if not origin or not city or origin==city:continue
        start,end=_day_of(first[0],posted),_day_of(last[0],posted)
        if not start or not end or not 0<=(date.fromisoformat(end)-date.fromisoformat(start)).days<=10:continue
        if start==end and _clock(last[0])<=_clock(first[0]):continue
        if len(stamps)==1:used=i+1
        yield origin,city,start,end,_clock(first[0])


def itinerary(text,kind,posted):
    """Явные пары городов или поля отправления и прибытия. Тарифы и подписи исключены."""
    from .read import _clock
    air=kind=='flight'
    train=kind=='train'
    rows=(_rail_format(text) if train else text).splitlines()[:240]
    fields=list(_fields(rows,_FIELD))
    labels={i:(field,value) for i,field,value in fields}
    def day(line):return _day_of(line,posted)
    def when(start,end):
        return bool(start and (not end or 0<=(date.fromisoformat(end)-date.fromisoformat(start)).days<=10))
    def route(line):
        if len(line)>300 or _SKIP.search(line):return
        if air and (match:=_COMPACT.search(line)):
            left,right=match.groups()
        elif air and len(stops:=_AIR_TIME.findall(line))==2:
            left,right=stops[0][0],stops[1][0]
        elif air and (match:=re.match(r'^(?:вылет|рейс|перел[её]т)? ?из (.{2,70}?) в (.{2,120})$',line,re.I)):
            left,right=match.groups()
        else:
            pair=_DIRECTION.split(line)
            if train and len(pair)==1 and line.count('-')<8:
                # Короткая черта в «Санкт-Петербург» не разделяет станции.
                options=[]
                for separator in re.finditer(r'(?<!\d)-(?!\d)|⇢|⇒|⟹|➔|>',line):
                    a,b=endpoint(line[:separator.start()]),endpoint(line[separator.end():])
                    if a and b and a!=b:options.append((a,b))
                    if len(options)>1:return
                if options:return options[0]
            if len(pair)!=2:return
            left,right=pair
        a,b=endpoint(left,air),endpoint(right,air)
        if a and b and a!=b:return a,b

    if air:
        from .air import timetable_line
        table={i:leg for i,line in enumerate(rows) if (leg:=timetable_line(line,posted))}
    elif train:
        table={i:leg for i in range(len(rows)) if (leg:=_bilingual_rail(rows,i,posted))}
    else:
        table={}
    pairs=[(i,pair) for i,line in enumerate(rows) if (pair:=table[i][:2] if i in table else route(line))]
    legs=[]
    for n,(i,(a,b)) in enumerate(pairs):
        if i in table:
            legs.append(table[i])
            continue
        row=rows[i]
        start=day(row)
        clock=_clock(row)
        end=''
        if i and not start and _RAIL_DATE.match(rows[i-1]):
            start=day(rows[i-1])
        stop=min(i+7,pairs[n+1][0] if n+1<len(pairs) else len(rows))
        for j in range(i+1,stop):
            field,value=labels.get(j,('',rows[j]))
            if field=='end':
                end=day(value)
                continue
            if field not in {'start','date','time'} and not _RAIL_DATE.match(value):continue
            if not start:start=day(value)
            if not clock:clock=_clock(value)
        if when(start,end):legs.append((a,b,start,end,clock))

    # В билете без повторяющихся полей станция прибытия может стоять
    # перед отправлением. При нескольких сегментах сохраняем границы участков.
    single_train = train and not pairs and len(fields) == len({label for _,label,_ in fields})
    scope={}
    def append():
        a,b=scope.get('a'),scope.get('b')
        start,end=scope.get('start',''),scope.get('end','')
        if a and b and a!=b and when(start,end):
            legs.append((a,b,start,end,scope.get('time','')))
    for index,label,value in fields:
        if index-scope.get('row',index)>10:
            append()
            scope={}
        if label in {'start','end'}:
            place=endpoint(value,air)
            if label=='start' and place and not single_train and (scope.get('a') or scope.get('b')):
                append()
                scope={}
            if place:scope['a' if label=='start' else 'b']=place
            stamp=day(value)
            if stamp:scope[label]=stamp
            if label=='start' and _clock(value):scope['time']=_clock(value)
        if label=='date' and day(value):scope['start']=day(value)
        if label in ('time','date') and _clock(value):scope['time']=_clock(value)
        scope['row']=index
    append()
    if train and not legs:legs.extend(_rail_table(rows,posted))
    return list(dict.fromkeys(legs))
