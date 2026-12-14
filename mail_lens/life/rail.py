"""Контрольный купон РЖД в текстовой части письма. Личные поля в обзор не попадают."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
from typing import NamedTuple

from .international import endpoint


_NUMBER = r'(\d{2}(?: ?\d{3}){4})(?!\d)'
_ORDER = re.compile(r'\bномер заказа\s*[:№#]?\s*' + _NUMBER, re.I)
_TICKET = re.compile(
    r'\b(?:контрольный купон|электронный билет(?: \(номер\))?|номер (?:электронного билета|ЭБ))\s*[:№#]?\s*'
    + _NUMBER, re.I)
_TABLE = re.compile(
    r'\bпоезд\s+вагон\s+место\s+(\d{3,4}[а-яё]{0,2})\s+(\d{2,3}[а-яё]?)\s+(\d{2,3}[а-яё]?)\b', re.I)
_FIELDS = re.compile(
    r'\bпоезд[ :№]+(\d{3,4}[а-яё]{0,2})\b.{0,60}?\bвагон[ :№]+(\d{2,3}[а-яё]?)\b'
    r'.{0,60}?\bместо[ :№]+(\d{2,3}[а-яё]?)\b', re.I | re.S)
_ZONE = re.compile(r'\b(МСК|UTC)(?:\s*([+−-])\s*(\d{1,2}))?\b', re.I)
_STAMP = re.compile(
    r'(?<!\d)(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2})[ ,\n]+(?:[а-яё]{2}[ ,\n]+)?(\d{1,2}:\d\d)(?!\d)', re.I)
_SIDE = re.compile(r'^(?:дата и время )?(отправление|отправления|прибытие|прибытия)\b(?! *\(по московскому)', re.I)
_MOSCOW = re.compile(r'^время (отправления|прибытия) \(по московскому времени\)', re.I)
_STOP = re.compile(r'возврат|пассажир|документ|оформлен|регистраци|время в пути|стоимость|место|вагон', re.I)


class Coupon(NamedTuple):
    train: str
    coach: str
    seat: str
    order: str
    ticket: str
    origin: str
    city: str
    departure: datetime
    arrival: datetime
    conflict: bool


def _number(pattern, text):
    numbers = {match[1].replace(' ', '') for match in pattern.finditer(text)}
    return numbers.pop() if len(numbers) == 1 else ''


def reference(text):
    """Сгруппированные цифры одного номера не разбиваем на отдельные идентификаторы."""
    return _number(_ORDER, text) or _number(_TICKET, text)


def _stamp(value, moscow=False):
    match = _STAMP.search(value)
    if not match:
        return None
    zones = {3} if moscow else set()
    for zone, sign, offset in _ZONE.findall(value):
        baseline = 3 if zone.upper() == 'МСК' else 0
        zones.add(baseline + (-1 if sign in {'-', '−'} else 1) * int(offset or '0'))
    if not zones or any(z < -12 or z > 14 for z in zones):
        return None
    day, time = match.groups()
    if '.' in day:
        day = '-'.join(reversed(day.split('.')))
    try:
        local = datetime.fromisoformat(day + 'T' + time.zfill(5))
    except ValueError:
        return None
    return local.replace(tzinfo=timezone(timedelta(hours=min(zones)))), len(zones) != 1


def coupon(text: str) -> Coupon | None:
    """Сверяем местные даты с поясами и с отдельными строками московского времени."""
    if not re.search(r'контрольный купон|электронный билет', text, re.I):
        return None
    seats = {m.groups() for rx in (_TABLE, _FIELDS) for m in rx.finditer(text)}
    if len(seats) != 1:
        return None
    lines = text.splitlines()[:160]
    stops, official = {}, {}
    conflict = False
    for index, line in enumerate(lines):
        if m := _MOSCOW.match(line):
            if stamp := _stamp(line, moscow=True):
                official[m[1].lower().startswith('от')] = stamp[0]
            continue
        if not (side := _SIDE.match(line)):
            continue
        is_start = side[1].lower().startswith('от')
        block = [line[side.end():]]
        for field in lines[index + 1:index + 5]:
            if _SIDE.match(field) or _MOSCOW.match(field) or _STOP.search(field):
                break
            block.append(field)
        value = '\n'.join(block)
        stamp = _stamp(value)
        if not stamp or is_start in stops or len(_STAMP.findall(value)) != 1:
            return None
        station = endpoint(_ZONE.sub(' ', _STAMP.sub(' ', value)).strip(' ,:\n()'))
        if not station:
            return None
        stops[is_start] = (station, stamp[0])
        conflict |= stamp[1]
    if len(stops) != 2:
        return None
    origin, departure = stops[True]
    city, arrival = stops[False]
    if origin == city:
        return None
    conflict |= not timedelta() < arrival - departure <= timedelta(days=10)
    conflict |= any(stops[side][1] != stamp for side, stamp in official.items())
    return Coupon(*seats.pop(), _number(_ORDER, text), _number(_TICKET, text),
                  origin, city, departure, arrival, conflict)
