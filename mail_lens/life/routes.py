"""Пары городов и сегменты в текстовой части маршрутных квитанций."""

import re
from datetime import date
from .read import _city, _clock, _day, _field, _DAY

_PAIR = re.compile(r" +[—–-] +| *[→➝] *| *-> *|[—–]")
_COUPON = re.compile(
    r"^\d{3,4}[А-ЯЁA-Z]{0,2} (\d\d\.\d\d\.\d{4}) (\d\d:\d\d) \d{1,3}[А-ЯЁA-Z]{0,2} \d{1,3}[А-ЯЁA-Z]? "
    r"([А-ЯЁ -]{2,65}?) - ([А-ЯЁ -]{2,65}?) [А-ЯЁ]{2}\d", re.M)
_S7 = re.compile(
    r"^(\d\d? [а-яё]+ \d{4}, \d\d?:\d\d)\n([^\n]{2,80})\n(?:Терминал[^\n]*\n)?"
    r"(\d\d? [а-яё]+ \d{4}, \d\d?:\d\d)\n([^\n]{2,80})\n(?:Терминал[^\n]*\n)?S7\n\d{1,4}$", re.M)
_TRIP = re.compile(r"^.{2,90}? - .{2,90}? \| (\d{1,2} [а-яё]+ \d{4})$", re.M)
_SEAT_STOP = re.compile(
    r"[^\d\n]{0,60}(\d\d?:\d\d) (\d\d? [а-яё]{3,8}\.? \d{4}) г\., (.{2,120})", re.I)
_AIRPORT = re.compile(r"^(\d\d:\d\d) ([A-Z]{3})\b", re.M)
_TIMETABLE = re.compile(
    r"(?<!\d)([0-2]?\d:[0-5]\d)\b(.{1,144}?)\b([0-2]?\d:[0-5]\d)(?!\d)")


def _printed_flights(text,ref):
    """Строка PDF с двумя часами и кодами аэропортов под датами вылета и прилёта."""
    from .international import airports
    lines=text.splitlines()
    for i,line in enumerate(lines):
        if not i or len(line)>360:continue
        # Отдельные строки таблицы с датой, парой кодов и двумя часами.
        if (i+1 < len(lines) and re.fullmatch(r'[A-Z]{3} *(?:→|[-–—])? *[A-Z]{3}',line)
                and re.fullmatch(r'\d\d?:\d\d +\d\d?:\d\d',lines[i+1])):
            codes=airports(line)
            departure,arrival=map(_clock,lines[i+1].split())
            day=_day(lines[i-1],ref) if _DAY.fullmatch(lines[i-1]) else ''
            if (len(codes)==2 and codes[0]!=codes[1] and day and departure and arrival
                    and 0<=(date.fromisoformat(day)-date.fromisoformat(ref)).days<=410):
                yield codes[0],codes[1],day,'',departure
        m=_TIMETABLE.search(line)
        if not m or not _clock(m[1]) or not _clock(m[3]):continue
        codes=airports(m[2])
        if len(codes)!=2 or codes[0]==codes[1]:continue
        dates=[_day(match[0],ref) for match in _DAY.finditer(lines[i-1])]
        if len(dates)!=2 or not all(dates):continue
        start,end=map(date.fromisoformat,dates)
        if 0<=(end-start).days<=2 and -2<=(start-date.fromisoformat(ref)).days<=440:
            yield codes[0],codes[1],dates[0],dates[1],_clock(m[1])


def _bank_flights(text,ref):
    """Маршрутная квитанция. Две пары «время, дата», затем города и коды."""
    from .postcards import locations
    from .international import airports as airport_names, personal_field, skip_line
    lines=text.splitlines()
    for i,line in enumerate(lines):
        if len(line)>360:continue
        times=re.findall(r'(?<!\d)\d\d?:\d\d(?!\d)',line)
        if len(times)!=2 or not all(_clock(t) for t in times):continue
        date_line=line if _DAY.search(line) else (lines[i+1] if i+1<len(lines) else '')
        dates=[day for m in _DAY.finditer(date_line) if (day:=_day(date_line[m.start():m.end()+6],ref))]
        if len(dates)!=2 or not all(dates):continue
        start,end=map(date.fromisoformat,dates)
        if not (0<=(end-start).days<=2 and -2<=(start-date.fromisoformat(ref)).days<=440):continue
        inline=date_line!=line
        if inline and not i:continue
        # Уведомление о переносе. Вторая дата завершает строку, аэропорт
        # прилёта остаётся под ней. Нельзя брать следующий попавшийся код.
        if (not inline and i and i+1<len(lines) and
                re.search(r'\bновое (?:время|расписание)\b',lines[i-1],re.I) and
                re.fullmatch(r'\d\d?:\d\d .{5,120}?,? [A-Z]{3} [-—–→] \d\d?:\d\d .{6,24}',line)):
            arrival=lines[i+1]
            if (not re.fullmatch(r'[а-яА-ЯёЁa-zA-ZÀ-ž.() -]{2,100},? [A-Z]{3}',arrival)
                    or any(personal_field(s) or skip_line(s) for s in (line,arrival))):continue
            a,b=airport_names(line),airport_names(arrival)
            if len(a)==len(b)==1 and a!=b:
                yield a[0],b[0],dates[0],dates[1],_clock(times[0])
            continue
        city_line=lines[i-1] if inline else ''
        airports=line if inline else ''
        if not inline:
            for j in range(i+1,min(i+4,len(lines)-1)):
                if _clock(lines[j]):break
                if len(list(locations(lines[j])))==2:
                    city_line=lines[j]
                    airports=lines[j+1]
                    break
        if len(airports)>360:continue
        codes=airport_names(airports)
        cities=[name for name,_,_ in locations(city_line)]
        if len(codes)==2 and codes[0]!=codes[1]:
            yield codes[0],codes[1],dates[0],dates[1],_clock(times[0])
        elif len(cities)==2 and cities[0]!=cities[1] and (any(c in codes for c in cities) or
              (not inline and re.match(r'^[A-Z\d]{2}\s+\d{1,4}\s+\d\d?:\d\d',line))):
            yield cities[0],cities[1],dates[0],dates[1],_clock(times[0])


_POBEDA = re.compile(
    r"^([A-Z]{3})\n[^\n]*\n([A-Z]{3})\n[^\n]*\nDP ?\d{1,4}\n"
    r"(\d\d\.\d\d\.)(\d\d) (\d\d:\d\d)\n(\d\d\.\d\d\.)(\d\d) \d\d:\d\d", re.M)
_URAL = re.compile(
    r"^(\d\d:\d\d)\nU6 *[—–-] *\d{1,4}\n\d\d:\d\d\n([A-Z]{3}) (?:→ )?([A-Z]{3})\n"
    r"(\d\d\.\d\d\.\d{4})\n(\d\d\.\d\d\.\d{4})$", re.M)
_TBANK = re.compile(
    r"^[A-Z\d]{2} \d{1,4}\n(?:[^\n]*\n){0,3}?"
    r"(\d\d?:\d\d)\n[^\n]*\n[^\n]*\b([A-Z]{3})\n"
    r"\d\d?:\d\d\n[^\n]*\n[^\n]*\b([A-Z]{3})\n"
    r"(?:[^\n]*в пути[^\n]*\n)?"
    r"(\d{1,2} [а-яё]{3,8}\.?, [а-я]{2}) (\d{1,2} [а-яё]{3,8}\.?, [а-я]{2})", re.M)


def _seat_itinerary(text,ref):
    """В подтверждении выбора мест время идёт перед датой и аэропортом."""
    from .international import personal_field
    if not (re.match(r'^места подтверждены[!.]?\n',text,re.I) and re.search(r'\bрейс\w*\b',text,re.I)):
        return
    lines=text.splitlines()
    for i,line in enumerate(lines[:-3]):
        if len(line)>180 or not _PAIR.search(line) or not (pair:=_pair(line,True)):
            continue
        start,finish=(_SEAT_STOP.fullmatch(s) for s in lines[i+2:i+4])
        if not start or not finish or any(personal_field(m[0]) for m in (start,finish)):
            continue
        day,end=_day(start[2]),_day(finish[2])
        if not day or not end or not _clock(start[1]) or not _clock(finish[1]):
            continue
        departure=date.fromisoformat(day)
        if 0<=(departure-date.fromisoformat(ref)).days<=440 and 0<=(date.fromisoformat(end)-departure).days<=2:
            yield (*pair,day,end,_clock(start[1]))


def _special(text: str, kind: str, ref: str, vendor: str):
    if vendor in {'turkishairlines.com','flypgs.com','e-flypgs.com','belgiantrain.be','eurostar.com','flixbus.com'}:
        from .timetable import grid,segments
        trips=list(segments(grid(text,ref,airline=kind=='flight',sncb=vendor=='belgiantrain.be'),vendor,ref))
        if trips:
            yield from trips
            return
    if kind == "train":
        from .international import endpoint
        for segment in text.split("КОНТРОЛЬНЫЙ КУПОН"):
            if m := _COUPON.search(segment):
                arr = re.search(r"(\d\d:\d\d)\n\1\n(\d\d\.\d\d\.\d{4})\n[^\n]+\nПрибытие", segment)
                yield endpoint(m[3]) or _city(m[3]), endpoint(m[4]) or _city(m[4]), _day(m[1]), _day(arr[2]) if arr else "", _clock(m[2])
    if kind != "flight":
        return
    printed = list(_printed_flights(text,ref))
    if printed:
        yield from printed
        return
    if vendor == "s7.ru":
        for m in _S7.finditer(text):
            yield _city(m[2], True), _city(m[4], True), _day(m[1]), _day(m[3]), _clock(m[1])
    if vendor in ("pobeda.aero", "flypobeda.ru"):
        for m in _POBEDA.finditer(text):
            yield _city(m[1], True), _city(m[2], True), _day(m[3] + "20" + m[4]), _day(m[6] + "20" + m[7]), _clock(m[5])
    if vendor in ("uralairlines.ru", "u6.ru"):
        for m in _URAL.finditer(text):
            yield _city(m[2], True), _city(m[3], True), _day(m[4]), _day(m[5]), _clock(m[1])
    if vendor in ("emails.tbank.ru", "emails.tinkoff.ru"):
        yield from _bank_flights(text,ref)
        for m in _TBANK.finditer(text):
            start = _day(m[4], ref)
            yield _city(m[2], True), _city(m[3], True), start, _day(m[5], start), _clock(m[1])
    if vendor == "trip.com":
        yield from _seat_itinerary(text,ref)
        for m in _TRIP.finditer(text):
            terminals = _AIRPORT.findall(text[m.end():m.end() + 400])
            if len(terminals) >= 2:
                yield _city(terminals[0][1], True), _city(terminals[1][1], True), _day(m[1]), "", terminals[0][0]
    if vendor == "aeroflot.ru":
        lines = text.splitlines()
        for i, line in enumerate(lines[:-1]):
            if not (re.fullmatch("[A-Z][A-Z0-9]", line) and re.fullmatch(r"\d{1,4}", lines[i + 1])):
                continue
            group = lines[i + 2:i + 14]
            clocks = [s for s in group if re.fullmatch(r"\d\d:\d\d", s)]
            codes = [s for s in group if re.fullmatch("[A-Z]{3}", s)]
            if len(codes) >= 2 and len(clocks) >= 2:
                day = next((d for s in reversed(lines[max(0, i - 4):i]) if (d := _day(s, ref))), "")
                yield _city(codes[0], True), _city(codes[1], True), day, "", clocks[0]


def _pair(line: str, airline: bool) -> tuple[str, str] | None:
    from .international import endpoint,personal_field,skip_line
    if personal_field(line) or skip_line(line):return None
    line = re.sub(r"^.*(?:по маршруту|маршрут(?: следования)?[: ]|рейс [a-z\d]{2} ?\d{1,4}|поезд №? ?\d+[а-я]?|билет на поезд|авиабилет[ы]?):? *", "", line, flags=re.I)
    line = re.split(r" / |,? (?:\d|заказ №)| \||\. [А-ЯЁ]", line, maxsplit=1)[0]
    parts = _PAIR.split(line)
    if len(parts) != 2:
        return None
    origin, city = (endpoint(s, airline) for s in parts)
    if origin and city and origin != city:
        return origin, city
    return None


def routes(text: str, kind: str, ref: str, vendor: str, timing: tuple[str, str, str]):
    segments = list(dict.fromkeys(_special(text, kind, ref, vendor)))
    if segments:
        return segments
    from .international import endpoint,itinerary
    matched=itinerary(text,kind,ref)
    if matched:return matched
    if kind in {'train','transport'} and text.count(':')>=2:
        from .timetable import grid,segments as printed
        stops=list(printed(grid(text,ref),vendor,ref,kind=kind))
        if stops:return list(dict.fromkeys(stops))
    day, end, clock = timing
    if m := re.search(r"время вылета по расписанию (\d\d:\d\d \d\d\.\d\d\.\d{4})", text, re.I):
        day, clock = _day(m[1]), _clock(m[1])
    airline = kind == "flight"
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if len(line) > 250 or not _PAIR.search(line):
            continue
        if not (pair := _pair(line, airline)):
            continue
        nearby = lines[i + 1:i + 5]
        start = next((s for s in nearby if re.match(r"^(?:вылет|отправление|дата проезда)[: ]", s, re.I)), "")
        finish = next((s for s in nearby if re.match(r"^(?:прил[её]т|прибытие)[: ]", s, re.I)), "")
        segment_day = _day(line, ref) or _day(start, ref)
        segment_time = _clock(line) or _clock(start)
        segments.append((*pair, segment_day, _day(finish, ref), segment_time))
    if not segments:
        origin = endpoint(_field(text, r"пункт отправления|откуда|город вылета|from"), airline)
        city = endpoint(_field(text, r"пункт назначения|куда|город прил[её]та|to"), airline)
        if origin and city and origin!=city:
            segments.append((origin, city, day, end, clock))
    if len({s[:2] for s in segments}) == 1:
        return [(*segments[0][:2], day or segments[0][2], end or segments[0][3], clock or segments[0][4])]
    return list(dict.fromkeys(segments))


def distinct_legs(rows):
    """В одной квитанции итог А → В может повторять два участка А → Б → В."""
    # Краткая строка из темы и точное время из тела описывают один рейс.
    # Не склеиваем разные времена отправления или дни прибытия.
    complete={}
    for a,b,start,end,clock in rows:
        if start:
            dates,times=complete.setdefault((a,b,start),(set(),set()))
            if end:dates.add(end)
            if clock:times.add(clock)
    merged=[]
    for a,b,start,end,clock in rows:
        if start:
            dates,times=complete[a,b,start]
            if len(dates)<=1 and len(times)<=1:
                end=next(iter(dates),'')
                clock=next(iter(times),'')
        merged.append((a,b,start,end,clock))
    rows=list(dict.fromkeys(merged))
    if len(rows)<3:return rows
    departures={}
    arrivals={}
    for a,b,start,end,clock in rows:
        if not (a and b and start):continue
        departures.setdefault((a,start,clock),set()).add(b)
        arrivals.setdefault(b,[]).append((a,date.fromisoformat(start)))
    result=[]
    for row in rows:
        a,b,start,end,clock=row
        if start and clock:
            stops=departures.get((a,start,clock),set())-{a,b}
            today=date.fromisoformat(start)
            if stops and any(town in stops and 0<=(day-today).days<=1 for town,day in arrivals.get(b,[])):
                continue
        result.append(row)
    return result
