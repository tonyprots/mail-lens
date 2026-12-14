"""Построение представлений без хранения входной почты."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from . import finance, health, life, newsletters
from .intake import normalize, InputError
from .profile import MailProfile


def safe_title(text: str) -> str:
    text = re.sub(r'(?i)https?://\S+|\S+@\S+|(?:\+?\d[ -]?){7,}|[A-Za-z0-9_-]{20,}', '…', text)
    text = re.sub(
        r'(?i)\b(код(?: (?:для )?(?:доступа|входа|подтверждения|из смс|брони(?:рования)?))?|'
        r'номер (?:вашей |вашего )?брони(?:рования)?|booking (?:reference|number|id)|pnr|'
        r'(?:пин|pin)(?:[ -]?(?:код|code))?|бронь|пароль|otp)\b\s*[:№#—-]?\s*[\w-]{3,}', r'\1 …', text)
    text = re.sub(r'(?i)(заказ\w*|№)\s*[:№#-]?\s*[\w-]*\d[\w-]*',r'\1 …',text)
    text = re.sub(r'(?i)\b((?:order|booking|reservation|confirmation|receipt)(?: (?:id|no\.?|number|reference))?|'
                  r'(?:n[°ºo]\.?|numéro|id) de (?:la )?commande)(?: is)?\s*[:№#-]?\s*[\w-]*\d[\w-]*',r'\1 …',text)
    return ' '.join(text.split())[:100]


def _associate(events, operations, messages):
    refs, orders = defaultdict(set), defaultdict(set)
    for event in events:
        for mid in event['sources']:
            refs[mid].add(event['id'])
            if event.get('order') and messages[mid]:
                orders[messages[mid], event['order']].add(event['id'])
    index = {x['id']:x for x in events}
    payments = {}
    for op in operations:
        matches = set()
        for source in op['sources']:
            matches.update(refs[source])
            if op.get('order') and messages[source]:
                matches.update(orders[messages[source], op['order']])
        op['event'] = next(iter(matches)) if len(matches)==1 else ''
        payments[op['id']] = op
    for op in operations:
        original = payments.get(op.get('refund_of'))
        if original and not op['event']:
            op['event'] = original['event']
        event = index.get(op['event'])
        op['event_date'] = event['date'] if event and event['status'] in ('planned','changed') else ''


def report(messages: list[dict], *, today: str | None = None, medical: bool = False, coverage=None) -> dict:
    today = (date.fromisoformat(today) if today else datetime.now(timezone(timedelta(hours=3))).date()).isoformat()
    dedup = {}
    profile = MailProfile(today) if not medical else None
    received = set()
    skipped = 0
    repeats = 0
    for row in messages:
        try:
            item = normalize(row)
        except (ValueError,TypeError,OverflowError,UnicodeError):
            skipped += 1
            continue
        # Срез ограничивает поступление писем, а не даты событий в этих письмах.
        if item['date']>today or health.is_health(item)!=medical:
            continue
        if profile and item['id'] not in received:
            profile.add(dict(item,is_read=row.get('is_read')),sent=row.get('sent') is True)
            received.add(item['id'])
        if row.get('sent') is True and not medical:
            continue
        mid = item['id']
        if mid in dedup:
            if dedup[mid] != item:
                raise InputError('У разных писем совпал идентификатор. Проверьте файл или выберите один ящик.')
            repeats += 1
            continue
        dedup[mid] = item
    items = sorted(dedup.values(),key=lambda m:(m['date'],m['id']))
    stats = dict(coverage or {})
    stats.update(selected=len(items), invalid=skipped, repeated=repeats, texts=sum(bool(i['text']) for i in items))
    stats['partial'] = bool(stats.get('partial') or skipped)
    result = dict(schema=1, mode='health' if medical else 'general', asof=today, coverage=stats,
                  sources={}, events=[],trips=[],subscriptions=[],operations=[],lists=[],documents=[])
    if medical:
        result['documents'] = health.index(items)
    else:
        result['profile']=profile.result()
        result['profile']['complete']=False
        result.update(life.analyze(items))
        money = finance.analyze(items,today=today)
        result['operations'] = money['operations']
        result['subscriptions'] = money['subscriptions']
        _associate(result['events'],result['operations'],{i['id']:newsletters.address(i['sender']) for i in items})
        protected = {src for group in ('events','operations','subscriptions')
                     for rec in result[group] for src in rec['sources']}
        result['lists'] = newsletters.analyze(items,protected)
    relevant = {src for group in ('events','operations','subscriptions','lists','documents','trips')
                for rec in result[group] for src in rec['sources']}
    # У рассылок источники показывают лишь примеры, поэтому считаем все выпуски отдельно.
    # Защищённые письма из других разделов в выпуски не попадают.
    if medical:
        stats['classified'] = len(result['documents'])
    else:
        stats['classified'] = len(protected) + sum(group['count'] for group in result['lists'])
    stats['unclassified'] = len(items) - stats['classified']
    for mid in sorted(relevant):
        row = dedup[mid]
        address = newsletters.address(row['sender'])
        result['sources'][mid] = {
            'date':row['date'], 'domain':address.partition('@')[2],
            'subject':safe_title(row['subject']) if not medical else 'Личное письмо',
            'body':bool(row['text'])
        }
    for group in ('events','operations','subscriptions','trips'):
        for rec in result[group]:
            rec.pop('order',None)
            rec['title']=safe_title(rec['title'])
    if not medical:
        from .finance import registrar
        registrar.enhance(result,messages)
    return result
