"""Локальная разметка подтверждений. Внешние контексты и ссылки не открываются."""
from __future__ import annotations

from datetime import date
from html.parser import HTMLParser
import json
import re
from typing import NamedTuple

from ..intake import key, text_only
from . import international
from .providers import DOMAINS


_KINDS = {
    'TrainReservation': 'train', 'BusReservation': 'transport',
    'LodgingReservation': 'hotel', 'EventReservation': 'culture',
}
_TOP = {*_KINDS, 'FlightReservation', 'Order', 'Event'}
_VOID = frozenset('area base br col embed hr img input link meta param source track wbr'.split())
_SCHEMA = re.compile(r'^https?://(?:www\.)?schema\.org/', re.I)
_MARKUP = re.compile(r'application/ld\+json|\bitemscope\b', re.I)
_ADVERTISEMENT = re.compile(
    r'^\s*(?:(?:re|fw|fwd|ответ)\s*:|реклама\b|ваша подборка\b|дайджест|newsletter|special offers?)|'
    r'\b(?:рекомендуем|скидк\w*|промокод|предложени\w*|успейте|распродажа|купите|промо|'
    r'advertisement|sale|discounts?|book now|buy tickets|limited offer|save up to|last chance)\b', re.I)
_ORDER_STATUSES = {
    'OrderProcessing', 'OrderCancelled', 'OrderCanceled', 'OrderReturned', 'OrderDelivered',
    'OrderPaymentDue', 'OrderProblem', 'OrderInTransit', 'OrderPickupAvailable',
}
_FIELDS = frozenset((
    'reservationStatus reservationFor reservationNumber reservationId departureAirport arrivalAirport '
    'iataCode departureTime arrivalTime airline operatingAirline departureStation arrivalStation '
    'departureBusStop arrivalBusStop name address addressLocality checkinTime checkoutTime checkinDate '
    'checkoutDate startDate location orderNumber orderStatus price priceCurrency acceptedOffer itemOffered'
).split())


def label(value):
    if isinstance(value, dict):
        value = value.get('@id')
    return _SCHEMA.sub('', value) if isinstance(value, str) else ''


def _values(value):
    return value[:64] if isinstance(value, list) else [value]


def types(node):
    return {label(t) for t in _values(node.get('@type'))}


def _entries(node, depth=0):
    if depth > 8:
        return
    for item in _values(node):
        if not isinstance(item, dict):
            continue
        kinds = types(item) & _TOP
        if len(kinds) == 1:
            yield kinds.pop(), item
        if '@graph' in item:
            yield from _entries(item['@graph'], depth + 1)


def _add(node, field, value):
    if field not in _FIELDS:
        return
    if field not in node:
        node[field] = value
    else:
        current = node[field]
        if not isinstance(current, list):
            node[field] = [current, value]
        elif len(current) < 64:
            current.append(value)


class _Reader(HTMLParser):
    """Читаем JSON-LD и вложенные itemscope. Глубина и число записей ограничены."""

    def __init__(self):
        super().__init__()
        self.nodes = []
        self.stack = []
        self.script = False

    def handle_starttag(self, tag, attrs):
        if len(self.stack) >= 96:
            raise ValueError('Слишком глубокая разметка')
        attrs = dict(attrs)
        if tag == 'script':
            mime = (attrs.get('type') or '').partition(';')[0]
            self.script = mime.strip().lower() == 'application/ld+json'
        parent = self.stack[-1][1] if self.stack else None
        field = attrs.get('itemprop')
        scope, text = parent, None
        if 'itemscope' in attrs:
            scope = {'@type': (attrs.get('itemtype') or '').split()}
            if parent is not None and field:
                _add(parent, field, scope)
            elif len(self.nodes) < 64:
                self.nodes.append(scope)
        elif parent is not None and field in _FIELDS:
            value = attrs.get('content') or attrs.get('datetime')
            if field in ('reservationStatus', 'orderStatus') and not value:
                value = attrs.get('href')
            if value:
                _add(parent, field, value)
            elif tag not in _VOID:
                text = []
        if tag not in _VOID:
            self.stack.append((tag, scope, field, text))

    def handle_endtag(self, tag):
        if tag == 'script':
            self.script = False
        if not self.stack or self.stack[-1][0] != tag:
            return
        _, scope, field, text = self.stack.pop()
        if text:
            _add(scope, field, ' '.join(text).strip())

    def handle_data(self, data):
        if self.script:
            if len(data) <= 96_000 and len(self.nodes) < 64:
                try:
                    self.nodes.append(json.loads(data))
                except (ValueError, RecursionError):
                    pass
        elif self.stack and self.stack[-1][3] is not None:
            self.stack[-1][3].append(data)


class Reservation(NamedTuple):
    kind: str
    status: str
    ref: str
    name: str
    origin: str
    city: str
    day: str
    end: str
    time: str
    venue: str = ''


class Purchase(NamedTuple):
    shop: str
    code: str
    status: str
    kopecks: int | None


def _text(value):
    if isinstance(value, str) and 1 <= len(value) <= 100 and not re.search(
            r'[\x00-\x1f<>@]|://|(?:javascript|data|mailto|tel):|\d{6}|[\ud800-\udfff\u200b-\u200f\u202a-\u202e\u2060-\u206f]',
            value, re.I):
        return value.strip()
    return ''


def _place(node, station=False):
    from .read import _city
    if not isinstance(node, dict):
        return ''
    address = node.get('address')
    city = _text(address.get('addressLocality')) if isinstance(address, dict) else ''
    if city:
        return international.endpoint(city) or _city(city)
    if station:
        return international.endpoint(_text(node.get('name')))
    return ''


def _stamp(value):
    from .air import _stamp as timestamp
    if isinstance(value, str) and len(value) == 10:
        value += 'T00:00'
    return timestamp(value)


def _reference(kind, node):
    number = node.get('reservationNumber') or node.get('reservationId')
    if isinstance(number, (str, int)) and re.fullmatch(r'[A-Za-zА-Яа-я0-9_-]{3,48}', str(number)):
        return key('venue-order' if kind == 'culture' else 'reservation', str(number).casefold())
    return ''


def _booking(kind, node, item):
    from .air import _STATUS
    status = _STATUS.get(label(node.get('reservationStatus')), 'review')
    ref = _reference(kind, node)
    origin = venue = ''
    if kind in {'train', 'transport'}:
        suffix = 'Station' if kind == 'train' else 'BusStop'
        origin = _place(item.get('departure' + suffix), True)
        city = _place(item.get('arrival' + suffix), True)
        if not origin or not city or origin == city:
            return None
        name = f'{origin} → {city}'
        start, end = item.get('departureTime'), item.get('arrivalTime')
    elif kind == 'hotel':
        name = international.property_name(_text(item.get('name')))
        city = _place(item)
        start = node.get('checkinTime') or node.get('checkinDate')
        end = node.get('checkoutTime') or node.get('checkoutDate')
    else:
        location = item.get('location')
        venue = _text(location.get('name')) if isinstance(location, dict) else ''
        name, city = _text(item.get('name')), _place(location)
        start, end = item.get('startDate'), None
    departure, arrival = _stamp(start), _stamp(end)
    if not name or not departure or end and not arrival:
        return None
    if arrival:
        days = (arrival.date() - departure.date()).days
        if not 0 <= days <= (370 if kind == 'hotel' else 10):
            return None
        if bool(arrival.tzinfo) == bool(departure.tzinfo) and arrival <= departure:
            return None
    clock = departure.strftime('%H:%M') if len(start) > 10 else ''
    return Reservation(kind, status, ref, name, origin, city, departure.date().isoformat(),
                       arrival.date().isoformat() if arrival else '', clock, venue)


def _purchase(row, node):
    from ..orders import market, _ids
    from ..memberships import product, subscription_notice
    if not all(isinstance(row.get(k, ''), str) for k in ('sender', 'subject', 'text')):
        return None
    number = node.get('orderNumber')
    if not isinstance(number, (str, int)) or not re.fullmatch(r'[a-zа-я0-9_/-]{4,48}', str(number), re.I):
        return None
    shop = market(row, structured=True)
    if not shop or shop == 'Авито':
        return None
    ids = _ids(f'Order #{number} confirmed', shop, True)
    if len(ids) != 1:
        return None
    status = label(node.get('orderStatus'))
    if status not in _ORDER_STATUSES:
        status = 'Unknown'
    for offer in _values(node.get('acceptedOffer')):
        item = offer.get('itemOffered') if isinstance(offer, dict) else None
        name = _text(item.get('name')) if isinstance(item, dict) else ''
        # Название позиции проверяем как отдельную услугу только для исключения из товаров.
        if name and (subscription_notice(name) or product('Оплачено: ' + name)):
            status = 'Subscription'
    kopecks = None
    price = str(node.get('price', '')) if isinstance(node.get('price'), (str, int, float)) else ''
    if node.get('priceCurrency') == 'RUB' and re.fullmatch(r'[1-9]\d{0,7}(?:[.,]\d{1,2})?', price):
        whole, _, fraction = price.replace(',', '.').partition('.')
        kopecks = int(whole) * 100 + int(fraction.ljust(2, '0'))
    return Purchase(shop, key('purchase', shop, ids.pop()), status, kopecks)


def capture(row, *bodies):
    """Из исходного HTML оставляем только проверяемые признаки. Возвращаем авиаузлы для air."""
    flights, facts = [], []
    for body in bodies:
        if not isinstance(body, str):
            continue
        sample = body[:120_000]
        if '<' not in sample or not any(name in sample for name in _TOP) or not _MARKUP.search(sample):
            continue
        if _ADVERTISEMENT.search(str(row.get('subject') or '')[:500]):
            continue
        if re.search(r'(?:^|<)(?:newsletter|marketing|digest|promo|offers?)@', str(row.get('sender') or ''), re.I):
            continue
        parser = _Reader()
        try:
            parser.feed(sample)
            parser.close()
        except (ValueError, AssertionError, RecursionError):
            continue
        visible = text_only(sample)
        if _ADVERTISEMENT.match(visible[:160]):
            continue
        for doc in parser.nodes:
            for kind, node in _entries(doc):
                if kind == 'FlightReservation':
                    flights.append(node)
                elif kind == 'Event':
                    # Карточка афиши без самостоятельного подтверждения не выдаёт билет.
                    if not visible:
                        facts.append(Reservation('culture', 'unbooked', '', '', '', '', '', '', ''))
                elif kind == 'Order':
                    if purchase := _purchase(row, node):
                        facts.append(purchase)
                else:
                    for item in _values(node.get('reservationFor'))[:12]:
                        if isinstance(item, dict) and (booking := _booking(_KINDS[kind], node, item)):
                            facts.append(booking)
                    if not node.get('reservationFor') and label(node.get('reservationStatus')) in {
                            'ReservationCancelled', 'ReservationCanceled', 'Cancelled', 'Canceled'}:
                        if ref := _reference(_KINDS[kind], node):
                            facts.append(Reservation(_KINDS[kind], 'cancelled', ref, '', '', '', '', '', ''))
                if len(flights) + len(facts) > 64:
                    return []
    if any(isinstance(v, Reservation) and v.kind == 'culture' and v.status != 'unbooked' for v in facts):
        facts = [v for v in facts if v.status != 'unbooked']
    if facts:
        row['_schema_org'] = tuple(dict.fromkeys(facts))
    return flights


def facts(row, cls):
    values = row.get('_schema_org')
    raw = row.get('text')
    if not values and isinstance(raw, str) and '<' in raw[:120_000]:
        data = row.copy()
        capture(data, raw)
        values = data.get('_schema_org')
    return [v for v in values if isinstance(v, cls)] if isinstance(values, tuple) else []


def travel(message, vendor, mode, action, order):
    from .read import Observation
    result = {}
    for item in facts(message, Reservation):
        if item.kind == 'culture' or mode != item.kind and vendor not in DOMAINS['']:
            continue
        if item.ref and order and item.ref != key('reservation', order.casefold()):
            continue
        status = item.status
        if status == 'planned' or action in ('review', 'cancelled'):
            status = action
        if status == 'planned' and not -2 <= (date.fromisoformat(item.day) - date.fromisoformat(message['date'])).days <= 730:
            status = 'review'
        marker = order or ('#' + item.ref if item.ref else '')
        obs = Observation(message['id'], message['date'], vendor, marker, item.kind, status, item.name,
                          item.day, item.end, item.city, item.origin, item.time)
        sig = item.kind, item.name, item.day, item.time
        if sig in result and result[sig] != obs:
            obs.action = 'review'
        result[sig] = obs
    return list(result.values())
