"""Письмо → наблюдения. Вне этого модуля нет доступа к адресу и тексту письма."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from .providers import DOMAINS as _DOMAINS, service
from . import international

MODES = {"flight", "train", "transport"}
LABELS = {
    "flight": "Авиабилет", "train": "Билет на поезд", "transport": "Билет на автобус",
    "hotel": "Бронь отеля", "cinema": "Билет в кино", "culture": "Билет на мероприятие",
    "excursion": "Экскурсия",
}
_KINDS = {
    "cinema": r"\b(?:кино(?:театр\w*)?|киносеанс\w*|кинофильм\w*|фильм(?:а|у)?|сеанс(?:а|у)?)\b",
    "excursion": r"\b(?:экскурси\w*|экскурсионн\w*|аудиогид)\b",
    "hotel": r"\b(?:отел\w*|гостиниц\w*|заезд\w*|объект[ае]? размещения|check[- ]?in date|проживани\w*)\b",
    "train": r"\b(?:поезд(?:а|е|ом|у)?|электричк\w*|ж/д|железнодорожн\w*|контрольный купон|ржд)\b",
    "flight": r"\b(?:авиабилет\w*|перел[её]т\w*|рейс(?:а|ом|у)?|маршрутная квитанция|вылет\w*|flight)\b",
    "transport": r"\bавтобус\w*\b",
    "culture": r"\b(?:выставк\w*|музе[йяе]|концерт\w*|театр\w*|спектакл\w*|фестивал\w*|мероприяти\w*|балет\w*|опер[аыу])\b",
}
_ORDERS = [
    re.compile(r"(?i:\bрейс(?:а|е)? по заказу) ([A-Z0-9]{6})\b"),
    re.compile(r"(?:\bномер\s+заказа|\bзаказ(?:а|у)?(?:\s+(?:оплачен|подтвержд[её]н))?\s*[№#:]|order\s*(?:id|number|#))[: №#\n]*([A-ZА-Я0-9][A-ZА-Я0-9-]{0,39})(?![\w-])", re.I),
    re.compile(r"(?:номер (?:подтверждения|(?:вашего )?бронирования)|№ бронирования|код брони(?:рования)?|брон(?:ь|и|ировани[ея])(?: отеля)?(?: подтверждено)?\s*[№#:]|booking reference|confirmation number|PNR|билет[аы]?\s*№)[: №#\n]*([A-ZА-Я0-9][A-ZА-Я0-9-]{0,39})(?![\w-])", re.I),
]
_PROMO = re.compile(r"скидк|распродаж|промокод|успейте|билеты от \d|куда поехать|куда сходить|забронируйте|подборк|купите|розыгрыш|напоминаем об оплате|не оплачен|рекомендуем", re.I)
_PROOF = re.compile(r"\b(?:(?:авиа)?билет\w*|квитанци\w*|ваучер|подтвержд[её]н\w*|оплачен\w*|забронировали|открыта регистрация|посадочный талон|контрольный купон|confirmed|e-ticket|ваш рейс|ваша бронь|ваш заказ)\b", re.I)
_RECEIPT = re.compile(r"\b(?:чек|квитанция об оплате|оплата заказа|оплачен[аоы]?|плат[её]ж|receipt)\b", re.I)
_CANCEL = re.compile(r"\b(?:отмен[её]н[аоы]?|аннулирован[аоы]?|аннулировал[аи]? бронирование|возврат оформлен|"
                     r"вынужденный возврат (?:билета )?(?:выполнен|оформлен|подтвержд[её]н)|"
                     r"оформлен (?:вынужденный )?возврат билета|билет возвращ[её]н|cancelled|canceled)\b|"
                     r"^(?:отмена (?:брони|заказа|рейса|билета)|возврат билет)", re.I | re.M)
_PENDING = re.compile(r"частичн\w* возврат|возврат части|заявк\w* на (?:возврат|обмен|переоформление)|"
                      r"лист[ае]? ожидания|запрос на (?:отмену|вынужденный возврат)|ожидает подтверждения|обрабатываем возврат|"
                      r"не отмен[её]н|отмен[её]н[аоы]? не будет", re.I)
_CHANGED = re.compile(r"\b(?:перен[её]с[её]н\w*|перенесли|перенос|измен[её]н[аоы]?|изменение (?:времени|даты|расписания)|"
                      r"переоформлен[аоы]?|обмен[её]н[аоы]?|обмен билета выполнен|новое время|новая дата|rescheduled)\b", re.I)
_MONTHS = {v: i for names in ("янв фев мар апр мая июн июл авг сен окт ноя дек",
                                 "jan feb mar apr may jun jul aug sep oct nov dec")
           for i, v in enumerate(names.split(), 1)}
_MONTHS["май"] = 5
_DAY = re.compile(
    r"(?<![\d.])(?:((?:19|20)\d{2})-(\d\d)-(\d\d)|(\d{1,2})[./](\d{1,2})[./]((?:19|20)\d{2})|"
    r"(\d{1,2}) ([а-яёa-z]{3,10})\.?,?(?: ((?:19|20)\d{2}))?)(?!\d)", re.I)
_CLOCK = international.CLOCK
_START = r"(?:новая дата|новое время|начало|заезд|регистрация заезда|check[- ]?in|вылет|отправление|сеанс|дата(?: и время)?(?: заезда| проезда| вылета| отправления| мероприятия| экскурсии| сеанса| посещения| концерта| поездки)?|отправляется|departure)"
_END = r"(?:выезд|отъезд|регистрация отъезда|check[- ]?out|прибытие|прил[её]т|дата (?:выезда|отъезда|прибытия|прил[её]та)|arrival)"
_TIMES = r"(?:время(?: начала| вылета| отправления| сеанса)?|начало|сеанс)"
_TITLES = {
    "hotel": r"отель|объект размещения|гостиница|название отеля|местоположение|hotel",
    "cinema": r"фильм|название фильма|кинофильм|кино|название",
    "culture": r"мероприятие|название мероприятия|спектакль|концерт|выставка|название",
    "excursion": r"экскурсия|название экскурсии|название|маршрут",
}
_COUNTRIES = {"россия", "рф", "russia", "italy", "italia", "france", "франция", "италия", "турция", "казахстан", "беларусь", "грузия", "армения", "узбекистан", "оаэ"}
_AIRPORTS = {
    "Москва": "MOW SVO DME VKO ZIA Шереметьево Домодедово Внуково",
    "Санкт-Петербург": "LED Пулково", "Казань": "KZN", "Сочи": "AER Адлер",
    "Новосибирск": "OVB Толмачево", "Екатеринбург": "SVX Кольцово", "Самара": "KUF Курумоч",
    "Калининград": "KGD Храброво", "Пермь": "PEE", "Уфа": "UFA", "Тюмень": "TJM",
    "Владивосток": "VVO", "Красноярск": "KJA", "Нижний Новгород": "GOJ Стригино",
    "Стамбул": "IST SAW", "Анталья": "AYT", "Минск": "MSQ", "Ереван": "EVN",
    "Амстердам": "AMS", "Брюссель": "BRU CRL", "Люксембург": "LUX", "Роттердам": "RTM",
    "Дубай": "DXB DWC", "Тбилиси": "TBS", "Париж": "CDG ORY", "Алматы": "ALA",
    "Осака": "KIX ITM OSA Кансай", "Токио": "NRT HND TYO Нарита Ханэда",
    "Шанхай": "PVG SHA Пудун", "Пекин": "PEK PKX Дасин", "Братислава": "BTS Братислав",
    "Гуанчжоу": "CAN", "Чэнду": "TFU CTU", "Чунцин": "CKG", "Сеул": "ICN GMP",
}
_IATA = {k.upper(): v for v, keys in _AIRPORTS.items() for k in keys.split()}


def order_references(text):
    """Номера из маршрутных квитанций и броней. Используются только во время разбора."""
    for pattern in _ORDERS:
        for match in pattern.finditer(text):
            if re.search(r"\d",match[1]) or re.fullmatch(r"[A-Z]{5,8}",match[1]):
                yield match[1].upper()


@dataclass
class Observation:
    source: str
    posted: str
    vendor: str
    order: str
    kind: str
    action: str
    title: str = ""
    day: str = ""
    end: str = ""
    city: str = ""
    origin: str = ""
    time: str = ""
    replaces_route: bool = False


def _clean(value: str) -> str:
    value = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]", "", value).replace("∶", ":").replace("：", ":")
    return "\n".join(" ".join(line.split()) for line in value.splitlines() if line.strip())


def _vendor(sender: str) -> tuple[str, str]:
    match = re.search(r"@([a-z0-9.-]+)>?\s*$", sender.lower())
    if not match:
        return sender.strip().lower(), ""
    return service(match[1])


def excluded_provider(domain: str) -> bool:
    """По поручению владельца подтверждения KupiTrip не считаются билетами."""
    host=domain.lower().strip().rstrip(".")
    return host=="kupitrip.com" or host.endswith(".kupitrip.com")


def airline_pass(vendor: str, subject: str) -> bool:
    return vendor in _DOMAINS["flight"] and bool(re.search(
        r"авиабилет|перел[её]т|посадочн.{1,5}талон|регистраци.{0,14}рейс|boarding (?:pass|card)|\bflight\b",
        subject, re.I))


def _field(text: str, labels: str) -> str:
    m = re.search(rf"^(?:{labels})(?: *[:：] *\n?| *\n| +(?=\d))([^\n]{{1,180}})$", text, re.I | re.M)
    return m[1].strip() if m else ""


def _day(text: str, ref: str = "") -> str:
    """Без года дата допустима только при однозначном дне недели рядом с датой письма."""
    m = _DAY.search(text)
    if not m:
        return ""
    try:
        if m[1]:
            return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        if m[4]:
            return date(int(m[6]), int(m[5]), int(m[4])).isoformat()
        month = _MONTHS[m[8].lower()[:3]]
        if m[9]:
            return date(int(m[9]), month, int(m[7])).isoformat()
        ref_date = date.fromisoformat(ref)
        wd = re.search(r"\b(пн|вт|ср|чт|пт|сб|вс|понед\w*|вторн\w*|сред\w*|четв\w*|пятн\w*|субб\w*|воскр\w*)\b", text, re.I)
        if wd:
            index = ["пн", "вт", "ср", "чт", "пт", "сб", "вс", "по", "вт", "ср", "че", "пя", "су", "во"].index(wd[1].lower()[:2]) % 7
            for year in (ref_date.year, ref_date.year + 1):
                try:
                    candidate = date(year, month, int(m[7]))
                except ValueError:
                    # 29 февраля может существовать только в следующем году.
                    continue
                if candidate.weekday() == index and -2 <= (candidate - ref_date).days <= 365:
                    return candidate.isoformat()
    except (ValueError, KeyError):
        pass
    return ""


def _clock(value: str) -> str:
    if m := _CLOCK.search(value):
        return international.time_value(m)
    return ""


def _city(value: str, airline: bool = False) -> str:
    value = re.sub(r"^(?:г\.\s*|город +)", "", value.strip(), flags=re.I)
    if airline:
        from .airport_codes import AIRFIELDS
        if value in AIRFIELDS:return AIRFIELDS[value]
        for code in re.findall(r"\b[A-Z]{3}\b", value):
            if code in _IATA:
                return _IATA[code]
    value = re.split(r"[(,;/]", value, maxsplit=1)[0].strip(" .,")
    value = re.sub(r"(?i)^(Москва|Санкт-Петербург|Казань|Екатеринбург|Нижний Новгород)[ -](Октябрьская|Пасс(?:ажирская)?|Главн(?:ый)?|Пассажирский|1|2)$", r"\1", value)
    if not re.fullmatch(r"[a-zа-яёÀ-ž][a-zа-яёÀ-ž.'’ -]{1,55}", value, re.I):
        return ""
    if airline and value.upper() in _IATA:
        return _IATA[value.upper()]
    if value.isupper() and not (airline and re.fullmatch("[A-Z]{3}", value)):
        value = re.sub(r"-(На|Де|Над|Под)-", lambda m: m[0].lower(), value.title())
    return value


def _location(text: str) -> str:
    if city := _city(_field(text, r"город|город проведения|city|место проведения \(город\)")):
        return city
    address = _field(text, r"адрес(?: отеля)?|месторасположение|location")
    if m := re.search(r"(?:^|,) *(?:г\.|город) *([^,\n]+)", address, re.I):
        return _city(m[1])
    parts = [s.strip() for s in address.split(",")]
    if len(parts) >= 3 and parts[0].lower() in _COUNTRIES:
        return _city(parts[1])
    if len(parts) >= 3 and parts[-1].lower() in _COUNTRIES:
        return _city(re.sub(r"^\d{4,6} ", "", parts[-2]))
    if m := re.search(r"(?:^|[ ,])г\. ([А-ЯЁ][а-яё-]+(?: [А-ЯЁ][а-яё-]+)?)\b", text):
        return _city(m[1])
    return ""


def _title(kind: str, text: str) -> str:
    title = _field(text, _TITLES[kind])
    if not title and kind == "hotel":
        m = re.search(r"(?:бронирование в |booking at )(.{2,90}?) (?:подтверждено|is confirmed)|^(.{2,90}?) (?:ожидает вас|is expecting you)", text, re.I | re.M)
        if m:
            title = m[1] or m[2]
        elif m := re.search(r"бронирование подтверждено[! .]*\n(?!ваше бронирование)([^\n]{2,90})", text, re.I):
            if not re.match(r"(?:адрес|номер|дата|брон|заезд|отель:|город:|ваше )", m[1], re.I):
                title = m[1]
    if not title and (m := re.search(r'[«“"]([^»”"\n]{2,90})[»”"]', text[:400])):
        title = m[1]
    if not title and kind != "hotel":
        if m := re.match(r"(?:ваши? )?билет(?:ы)? (?:на (?:спектакль|концерт|выставку|экскурсию|фильм)|в кино)[: —]+([^,\n]{2,90})", text, re.I):
            title = m[1]
    title = re.split(r"(?:,\s*\d{1,2}[. ]\d?|[|;]|[№#]|\s+заказ\b|\b\d\d?:\d\d)", title, maxsplit=1, flags=re.I)[0].strip(" «»“”\".,")
    if len(title) > 90 or re.search(r"@|://|\d{6}|<|>|(?:номер|билет|адрес|телефон|пассажир|гость|код)\s*:", title, re.I):
        return ""
    return title


def _timing(text: str, ref: str, action: str) -> tuple[str, str, str]:
    start = _field(text, _START)
    if start and not _DAY.search(start):
        explicit = _field(text, r"дата(?: и время)?(?: мероприятия| экскурсии| сеанса| посещения| концерта| поездки)?")
        if explicit and explicit != start:
            start = explicit + " " + start
    if action == "changed":
        if m := re.search(r"\b(?:перен[её]с[её]н\w*|перенесли|перенос)\b[^\n]{0,80}?\bна ([^\n]{1,90})", text, re.I):
            start = m[1]
        else:
            start = _field(text, r"новая дата|новое время|новый сеанс") or start
    if not start or (not _DAY.search(start) and _clock(start)):
        for line in text.splitlines():
            if re.match(r"^(?:[а-яёa-z]+, )?\d{1,2}[ ./]\w+|^\d{4}-\d\d-\d\d", line, re.I) and _day(line, ref):
                start = line + " " + start
                break
        else:
            first = text.split("\n", 1)[0]
            if not re.search(r"\b(?:покупк|оплат|плат[её]ж|заказ от|чек|оформлен|возврат|выписк|билет от|бронирование от )", first, re.I):
                start = first + " " + start
    return _day(start, ref), _day(_field(text, _END), ref), _clock(start) or _clock(_field(text, _TIMES))


def _action(subject: str, text: str) -> str:
    for value in (subject, *text.splitlines()[:5]):
        if _PENDING.search(value):
            return "review"
        if re.search(r"\b(?:если|может быть|будет|правила|условия|возможна|бесплатная|if|unless|policy|terms|not|could|may|will be|might)\b", value, re.I):
            continue
        if _CANCEL.search(value):
            return "cancelled"
        if _CHANGED.search(value):
            return "changed"
    return "planned"


def read(message: dict) -> list[Observation]:
    from ..newsletters import ticket_offer
    from .routes import distinct_legs,routes
    ref = message["date"]
    subject = _clean(message["subject"][:512])
    body = _clean(re.sub(r"https?://\S+", " ", message["text"][:60_000], flags=re.I))
    text = subject + "\n" + body
    vendor, default_kind = _vendor(message["sender"])
    if excluded_provider(vendor) or _PROMO.search(subject) or ticket_offer(subject):
        return []
    provider=default_kind in MODES|{'hotel'} or vendor in _DOMAINS['']
    order = next(order_references(text), "")
    action = _action(subject, body)
    route = None
    if vendor == 'rzd.ru':
        from .rail import reference, refund_exception, refund_notice, subject_route
        outcome = refund_exception(subject, body)
        if outcome == 'denied':
            return []
        if outcome == 'review':
            action = 'review'
        order = reference(text) or order
        route = subject_route(subject)
        if action=='planned' and refund_notice(subject):
            action='cancelled'
    replaces_route = False
    if provider:
        order = order or international.reference(text[:5000])
        if action == 'planned':
            action = international.adjustment(subject, body) or action
    if route and not international.reject(subject):
        # Возврат часто содержит исходные дату, станции и расписание билета.
        if action=='cancelled' or not body:
            a,b,day,end,clock=route
            return [Observation(message['id'],ref,vendor,order,'train',action,f'{a} → {b}',day,end,b,a,clock)]
    if action == "changed":
        sections = re.split(r"(?im)^(?:новые данные|новый маршрут|new (?:itinerary|details))\s*[:—-]?\s*", body)
        if len(sections) == 2 and re.search(r"(?im)^(?:старые данные|прежний маршрут|old (?:itinerary|details))\b", sections[0]):
            body = sections[1]
            text = subject + "\n" + body
            replaces_route = True
    if provider and message.get('_schema_org') and not international.reject(subject):
        from .schema_org import travel
        if bookings := travel(message, vendor, default_kind, action, order):
            return bookings
    if message.get('_air_segments') and provider:
        from .air import reservations
        segments=reservations(message)
        if segments and not international.reject(subject):
            change=international.adjustment(subject,body) or action
            observations=[]
            for a,b,start,end,clock,status in segments:
                # Отмена или неокончательное подтверждение важнее исходного расписания.
                if change in ('review','cancelled') or status=='planned':
                    status=change
                observations.append(Observation(message['id'],ref,vendor,order,'flight',status,
                                                f'{a} → {b}',start,end,b,a,clock))
            return observations
    kind = next((k for part in (subject, body[:2000]) for k, pattern in _KINDS.items() if re.search(pattern, part, re.I)), "")
    if order and not provider and kind in ("cinema","culture","excursion",""):
        # Иначе чек по первому из нескольких заказов прикрепится ещё до сверки билетов.
        from .. import admissions, culture
        if culture.provider(vendor)[0] and len(admissions.order_numbers(text,subject))>1:
            order=""
    if provider:kind=international.kind_hint(subject,'') or kind
    if (vendor=='trip.com' and re.fullmatch(r'места подтверждены[!.]?',subject,re.I)
            and re.search(r'\bрейс(?:е|ов|ы|ах|ам|ами)?\b',body,re.I)):
        kind='flight'
    if not kind:kind=international.kind_hint(subject,body)
    if kind=='transport' and not provider and order and not re.search(r'\b(?:билет\w*|рейс\w*|ticket\w*)\b',text,re.I):
        # Номер заказа у продавца и автобус до пункта самовывоза не доказывают поездку.
        from ..orders import market
        if market(message) and re.search(r'\b(?:самовывоз\w*|пункт\w* выдачи|как доехать)\b',text,re.I):
            return []
    travel=provider or kind in MODES|{'hotel'}
    if travel:
        if international.reject(subject):return []
        if not order:order=international.reference(text[:5000])
        if action=='planned' or international.adjustment(subject,'')=='review':
            action=international.adjustment(subject,body) or action
        if action=='planned' and not order and re.search(r'\b(?:offer|промо|скидк\w*|предложени\w*)\b',subject,re.I):
            return []
        text=international.normalize(text,day_first=vendor=='belgiantrain.be')
    base = (message["id"], ref, vendor, order)
    if not kind and replaces_route:
        kind = default_kind
    if not kind and order and action != "planned":
        return [Observation(*base, "", action)]
    kind = kind or default_kind
    if default_kind == "train" and kind == "flight":
        kind = "train"
    if kind == "train" and airline_pass(vendor, subject):
        kind = "flight"
    if not kind and _field(text, _END) and re.search("check-out|регистрация отъезда|выезд", text, re.I):
        kind = "hotel"
    evidence = _PROOF.search(text[:2000]) or order or (default_kind and _RECEIPT.search(subject))
    if route:
        evidence=True
    if travel and international.proof(text[:1600]):evidence=True
    if default_kind=='train' and re.search(r'\b(?:your (?:sncb |nmbs )?(?:purchase|travel documents|rail journey)|'
            r'purchase confirmation|покупка (?:электронных )?проездных документов|информация о заказе|'
            r'покупка (?:электронного )?проездного документа)\b',subject,re.I):
        evidence=True
        kind='train'
    if default_kind in MODES and re.search(r'boarding (?:pass|card)|ticket|booking confirmation|billet',subject,re.I):
        evidence=True
        kind=default_kind
    if default_kind=='flight' or kind=='flight':
        from .air import boarding_pass,boarding_text
        if boarding_pass(subject,body):
            evidence=True
            kind='flight'
            text=boarding_text(text,ref)
    if not kind or (action == "planned" and not evidence):
        if order and action != "planned":
            return [Observation(*base, "", action)]
        if order and _RECEIPT.search(subject):
            return [Observation(*base, "", "receipt")]
        return []
    day, end, clock = _timing(text, ref, action)
    items = []
    if kind in MODES:
        if vendor == 'rzd.ru' and kind == 'train':
            from .rail import coupon
            if rail := coupon(text):
                if rail.conflict and action != 'cancelled':
                    action = 'review'
                return [Observation(*base, kind, action, f'{rail.origin} → {rail.city}',
                                    rail.departure.date().isoformat(), rail.arrival.date().isoformat(),
                                    rail.city, rail.origin, rail.departure.strftime('%H:%M'))]
        if kind=='flight':
            from .air import unconfirmed
            lines=text.splitlines()
            confirmed=[line for line in lines if not unconfirmed(line)]
            if len(confirmed)!=len(lines):
                text='\n'.join(confirmed)
                day,end,clock=_timing(text,ref,action)
                if not any(re.search(r'\b[A-Z]{3,4}\b|→|—',line) for line in confirmed) and action=='planned':
                    action='review'
        legs=routes(text, kind, ref, vendor, (day, end, clock))
        if route and kind=='train' and not legs:legs=[route]
        for origin, city, start, finish, time in distinct_legs(legs):
            title = f"{origin} → {city}" if origin and city else ""
            items.append(Observation(*base, kind, action, title, start, finish, city, origin, time,
                                     replaces_route=replaces_route and len(legs) == 1))
    else:
        title = _title(kind, text)
        city = _location(text)
        if kind == "hotel" and vendor == "trip.com":
            stay = re.search(r"^(.{2,90}?) [—–-] ваше проживание \(заезд: ([^,\n]+), выезд: ([^)\n]+)\)", text, re.M | re.I)
            if stay:
                title, day, end = stay[1], _day(stay[2]), _day(stay[3])
        if kind == "hotel" and vendor in ("travelline-mail.com", "travellinemail.com"):
            location = re.search(r"^(?:Местоположение|Забронировано на официальном сайте) (.{2,90})\nАдрес:? ([^\n]+)", text, re.M | re.I)
            if location:
                title = location[1]
                city = _location("Адрес: " + location[2])
        if kind == "hotel":
            title,city,day,end,clock=international.lodging(text,ref,(title,city,day,end,clock))
        if re.search(r"@|://|\d{6}|<|>", title):
            title = ""
        if title or city or day:
            items.append(Observation(*base, kind, action, title, day, end, city, "", clock))
    if not items and action == "planned" and order and _RECEIPT.search(subject):
        return [Observation(*base, "", "receipt")]
    if not items and (action != "planned" or order or _PROOF.search(subject)):
        items = [Observation(*base, kind, action, day=day, end=end, time=clock)]
    return items


def refine_event(event: dict, row: dict) -> dict:
    """Уточнить уже найденное событие по одному из его писем, не меняя ID, связи и статус."""
    from .providers import travel_provider
    result=event.copy()
    kind=event.get('kind')
    if kind not in {'hotel','train','flight'} or event.get('status')=='cancelled':return result
    sender=row.get('sender') or ('notice@'+str(row.get('domain','')))
    vendor,_=_vendor(sender)
    if excluded_provider(vendor):return result
    subject=_clean(str(row.get('subject') or '')[:512])
    body=_clean(re.sub(r'https?://\S+', ' ',str(row.get('text') or '')[:60000],flags=re.I))
    if _PROMO.search(subject) or international.reject(subject) or _action(subject,body)!='planned' or international.adjustment(subject,body):
        return result
    posted=row.get('date') or event.get('date')
    if not posted:return result
    try:date.fromisoformat(posted)
    except (ValueError,TypeError):return result
    message={**row,'id':row.get('id',''),'date':posted,'text':body,'subject':subject,'sender':sender}
    text=international.normalize(subject+'\n'+body)
    if kind=='hotel':
        name,place,start,end,clock=international.lodging(text,posted,('','','','',''))
        if any(event.get(key) and val and val!=event[key] for key,val in (('date',start),('end',end))):return result
        if place and event.get('city') and international.city_key(place)!=international.city_key(event['city']):return result
        previous=event.get('title','')
        if name and not name.startswith('Проживание · ') and (
                not international.property_name(previous) or previous.casefold() in name.casefold()):
            result['title']=name
        for key,val in [('city',place),('date',start),('end',end),('time',clock)]:
            if val and not result.get(key):result[key]=val
    elif kind in {'train','flight'}:
        routes=[o for o in read(message) if o.kind==kind and o.action=='planned' and o.origin and o.city]
        legs=[o for o in routes if not event.get('date') or not o.day or event['date']==o.day]
        if routes and len(legs)!=1:return result
        if len(legs)==1:
            leg=legs[0]
            if not (international.endpoint(leg.origin) and international.endpoint(leg.city)):return result
            for key,val in [('origin',leg.origin),('city',leg.city)]:
                previous=event.get(key,'')
                if previous and (known:=international.endpoint(previous,kind=='flight')) and known!=val:return result
            if event.get('end') and leg.end and event['end']!=leg.end:return result
            if event.get('time') and leg.time and event['time']!=leg.time:return result
            result.update(origin=leg.origin,city=leg.city,title=leg.title)
            if kind=='flight':
                from .air import boarding_pass
                if boarding_pass(subject,body):result['boarding']=True
            for key,val in [('date',leg.day),('end',leg.end),('time',leg.time)]:
                if val and not result.get(key):result[key]=val
    if not result.get('provider'):
        name=travel_provider(result,message,vendor)
        if name:result['provider']=name
    return result
