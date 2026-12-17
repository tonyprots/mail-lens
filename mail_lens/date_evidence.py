"""Независимая сверка дат событий с явно подписанными полями исходных документов."""
import re
from collections import Counter

from .intake import key
from .life.read import _DAY, _day


def _label(names):
    return re.compile(r'^(?:' + names + r')\s*[:|—–-]?\s*$', re.I)


_FIELDS = {
    'flight': _label(r'вылет|дата (?:и время )?вылета|departure(?: date)?|flight date'),
    'train': _label(r'отправление|дата (?:и время )?отправления|departure(?: date)?|travel date'),
    'hotel': _label(r'заезд|дата заезда|check[ -]?in(?: date)?'),
    'checkout': _label(r'выезд|дата выезда|check[ -]?out(?: date)?'),
    'event': _label(r'сеанс|начало|дата (?:и время )?(?:мероприятия|сеанса|концерта|посещения|экскурсии)'
                    r'|event date|show date|visit date'),
}


def _dates(text, field):
    previous = ''
    for line in text.splitlines():
        line = ' '.join(line.split())
        if not line:
            continue
        first = _DAY.search(line)
        if first and field.fullmatch(line[:first.start()] or previous):
            for token in _DAY.finditer(line):
                # Сохраняем неопределённость для дат без года и двух форматов 03/04.
                if (token[7] and not token[9]) or ('/' in token[0] and int(token[4]) <= 12):
                    yield ''
                else:
                    yield _day(token[0])
        previous = line


def verify(report, rows):
    """Дата заказа или самого письма не подтверждает дату поездки или сеанса."""
    events = [e for e in report['events'] if e.get('date') and e['status'] in ('planned','changed')]
    uses = Counter((s,e['kind']) for e in events for s in e['sources'])
    lookup = {key('mail',str(row['id'])):row for row in rows
              if not row.get('medical') and not row.get('sent') and row.get('id')}
    counts = dict(dates_matched=0, dates_unknown=0, dates_conflict=0)
    for event in events:
        kind = event['kind']
        fields = [('date', _FIELDS.get(kind, _FIELDS['event']))]
        if kind == 'hotel' and event.get('end'):
            fields.append(('end', _FIELDS['checkout']))
        for name, field in fields:
            dates = set()
            for src in event['sources']:
                row = lookup.get(src)
                if row is None or uses[src,kind] != 1:
                    continue
                for text in (row.get('subject',''), row.get('text',''), *row.get('_attachment_texts',())):
                    if text:
                        dates.update(_dates(text, field))
            if len(dates) != 1 or '' in dates:
                counts['dates_unknown'] += 1
            elif event[name] in dates:
                counts['dates_matched'] += 1
            else:
                counts['dates_conflict'] += 1
                event['evidence_conflict'] = True
    return counts
