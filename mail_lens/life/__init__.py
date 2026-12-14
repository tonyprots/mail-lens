"""Локальная история билетов и броней. analyze() — единственная точка входа."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from hashlib import sha256

from .read import LABELS, MODES, Observation, read
from .postcards import refine
from .international import city_key


def _key(prefix: str, *parts: str) -> str:
    return prefix + "-" + sha256("\0".join(parts).encode()).hexdigest()[:20]


def _signature(o: Observation) -> tuple:
    if o.day and o.city and o.title and (o.end if o.kind == "hotel" else o.time):
        return o.vendor, o.kind, o.title.casefold(), o.city.casefold(), o.day, o.time, o.end
    return ()


def _status(event: dict, action: str) -> str:
    if action in ("cancelled", "review"):
        return action
    if not event["date"] or not event["city"]:
        return "review"
    if event["kind"] in MODES and not event["origin"]:
        return "review"
    if event["kind"] == "hotel" and event["end"] <= event["date"]:
        return "review"
    if event["end"] and event["end"] < event["date"]:
        return "review"
    if event["title"] == LABELS[event["kind"]]:
        return "review"
    return action


def _new(o: Observation) -> dict:
    item = {
        "id": _key("event", o.source, o.kind, o.title, o.day, o.time, o.end),
        "kind": o.kind, "title": o.title or LABELS[o.kind],
        "date": o.day, "end": o.end, "time": o.time,
        "city": o.city, "origin": o.origin, "order": o.order, "sources": [o.source],
    }
    item["status"] = _status(item, o.action)
    return item


def _attach(item: dict, obs: Observation):
    if obs.source not in item["sources"]:
        item["sources"].append(obs.source)


def _update(item: dict, o: Observation):
    _attach(item, o)
    if o.action == "cancelled":
        item["status"] = "cancelled"
        return
    if item["status"] == "cancelled":
        if o.action == "changed":
            item["status"] = "review"
        return
    if o.action == "review":
        item["status"] = "review"
        return
    if o.action == "changed":
        if not o.day and not o.time:
            item["status"] = "review"
            return
        if o.day and o.day != item["date"]:
            item["time"] = ""
            item["end"] = ""
    for key, value in (("title", o.title), ("city", o.city), ("origin", o.origin),
                       ("date", o.day), ("time", o.time), ("end", o.end), ("order", o.order)):
        if not value:
            continue
        if o.action == "changed" or not item[key] or item[key] == LABELS[o.kind]:
            item[key] = value
        elif value.casefold() != item[key].casefold():
            item["status"] = "review"
            return
    item["status"] = _status(item, "changed" if "changed" in (item["status"], o.action) else o.action)


def _events(observations: list[Observation]) -> list[dict]:
    from ..intake import key

    def order_key(o):
        # В разметке сохраняем лишь отпечаток. Он связывается и с текстовой отменой.
        return o.order[1:] if o.order.startswith('#') else key('reservation', o.order.casefold())

    orders, known = defaultdict(list), defaultdict(list)
    events, receipts = [], []
    revisions = {}
    seen = set()
    for o in sorted(observations, key=lambda x: (x.posted, x.action != "planned", x.source)):
        fingerprint = (o.source, o.kind, o.title, o.day, o.time, o.end)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        if o.action == "receipt":
            receipts.append(o)
            continue
        group = orders[o.vendor, order_key(o)] if o.order and o.vendor else []
        matches = [it for it in group if not o.kind or o.kind == it["kind"]]
        if o.kind in MODES and o.origin and not (o.replaces_route and len(matches) == 1):
            matches = [it for it in matches if not it["origin"] or (it["origin"], it["city"]) == (o.origin, o.city)]
        sig = _signature(o)
        if not matches and sig and o.vendor:
            matches = [it for it in known[sig] if not it["order"] or not o.order]
        if len(matches) > 1:
            if o.action != "planned":
                for item in matches:
                    _attach(item, o)
                    item["status"] = "review"
            continue
        if not matches:
            if not o.kind:
                continue
            item = _new(o)
            events.append(item)
        else:
            item = matches[0]
            if item["order"].startswith('#') and o.order and not o.order.startswith('#'):
                item["order"] = o.order
            if o.order.startswith('#') and item['order']:
                o.order = item['order']
            _update(item, o)
        if o.action != "planned":
            previous = revisions.get(item["id"])
            current = (o.posted, o.action, o.day, o.time)
            if previous and previous[0] == o.posted and previous != current:
                item["status"] = "review"
            revisions[item["id"]] = current
        if o.order and o.vendor and item not in group:
            group.append(item)
        if sig and item not in known[sig]:
            known[sig].append(item)
    for o in receipts:
        matches = orders.get((o.vendor, order_key(o)), [])
        if len(matches) == 1:
            _attach(matches[0], o)
    return sorted(events, key=lambda e: (e["date"] or "9999", e["time"], e["id"]))


def _trip(anchor: dict, items: list[dict], city: str, end: str) -> dict:
    items.sort(key=lambda e: (e["date"], e["time"], e["id"]))
    return {
        "id": _key("trip", anchor["id"]), "title": city, "city": city,
        "date": items[0]["date"], "end": end, "events": [it["id"] for it in items],
        "sources": list(dict.fromkeys(source for it in items for source in it["sources"])),
    }


def _trips(events: list[dict]) -> list[dict]:
    """Совпадают место и интервал. Никаких предположений о доме и факте визита."""
    active = [e for e in events if e["status"] in ("planned", "changed")]
    stays = [e for e in active if e["kind"] == "hotel"]
    legs = [e for e in active if e["kind"] in MODES and e["origin"] != e["city"]]
    incoming, outgoing, links = defaultdict(list), defaultdict(list), defaultdict(list)
    for hotel in stays:
        incoming[city_key(hotel["city"]), hotel["date"]].append(hotel)
        outgoing[city_key(hotel["city"]), hotel["end"]].append(hotel)
    used = set()
    for leg in legs:
        found = incoming.get((city_key(leg["city"]), leg["end"] or leg["date"]), [])
        found = found + outgoing.get((city_key(leg["origin"]), leg["date"]), [])
        if len(found) == 1:
            links[found[0]["id"]].append(leg)
            used.add(leg["id"])
    anchors = []
    for stay in stays:
        members = [stay, *links[stay["id"]]]
        anchors.append((stay, members, stay["date"], stay["end"]))
    # Без отеля разрешаем только соседние встречные сегменты в пределах месяца.
    for i, leg in enumerate(legs):
        if leg["id"] in used:
            continue
        members = [leg]
        arrival, leave = leg["end"] or leg["date"], ""
        if i + 1 < len(legs):
            back = legs[i + 1]
            if (back["id"] not in used and (leg["origin"], leg["city"]) == (back["city"], back["origin"])
                    and 0 < (date.fromisoformat(back["date"]) - date.fromisoformat(arrival)).days <= 31):
                members.append(back)
                used.add(back["id"])
                leave = back["date"]
        anchors.append((leg, members, arrival, leave))
    by_city = defaultdict(list)
    for anchor, members, arrival, leave in anchors:
        if leave:
            by_city[city_key(anchor["city"])].append((arrival, leave, members))
    for activity in active:
        if activity["kind"] not in MODES and activity["kind"] != "hotel":
            options = [group for start, stop, group in by_city.get(city_key(activity["city"]), [])
                       if start <= activity["date"] <= stop]
            if len(options) == 1:
                options[0].append(activity)
    trips = []
    for anchor, members, _, _ in anchors:
        end = max((it["end"] or it["date"] for it in members), default="")
        if len(members) == 1 and not anchor["end"]:
            end = ""
        trips.append(_trip(anchor, members, anchor["city"], end))
    # Билеты могут принадлежать разным пассажирам. Сводим их только на уровне
    # маршрута, оставляя исходные события, их пометки и операции независимыми.
    by_id = {e["id"]:e for e in active}
    shown, journeys = [], {}
    for trip in trips:
        first = by_id[trip["events"][0]]
        if len(trip["events"]) != 1 or first["kind"] not in MODES:
            shown.append(trip)
            continue
        journey = tuple(first[field] for field in ("kind","date","end","origin","city","time"))
        same = journeys.get(journey)
        if same is None:
            journeys[journey] = trip
            shown.append(trip)
        else:
            same["events"].extend(trip["events"])
            same["sources"] = list(dict.fromkeys(same["sources"] + trip["sources"]))
            same["shared_route"] = True
    return sorted(shown, key=lambda t: (t["date"], t["id"]))


def analyze(messages: list[dict]) -> dict:
    """Собрать историю заново из писем, выбранных пользователем для разбора."""
    events = _events([item for message in messages for item in refine(message, read(message))])
    from .fares import quote,attach_quotes
    from .providers import travel_provider
    from .read import _vendor
    from .air import boarding_pass
    by_id={m['id']:m for m in messages}
    passes={src for event in events if event['kind']=='flight' for src in event['sources']
            if boarding_pass(by_id[src]['subject'],by_id[src]['text'])}
    for event in events:
        if event['kind']=='flight' and passes.intersection(event['sources']):
            event['boarding']=True
        if event['kind'] in {'flight','train','hotel'}:
            names={name for src in event['sources'] if (name:=travel_provider(
                event,by_id[src],_vendor(by_id[src]['sender'])[0]))}
            if len(names)==1:event['provider']=names.pop()
    sources={src for event in events if event['kind'] in MODES|{'hotel'} for src in event['sources']}
    attach_quotes(events,{m['id']:quote(m['text']) for m in messages if m['id'] in sources})
    return {"events": events, "trips": _trips(events)}
