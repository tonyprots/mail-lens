"""Подбираем проверки по форме документа. В выводе допустимы только коды каталога."""
import re

from . import layouts, templates
from .contribute import _CASES, _options
from .finance import taxi
from .intake import key


_SKIP=re.compile(r'\b(?:отмен\w*|возврат\w*|отказ\w*|не оплачен\w*|не доставлен\w*|'
                 r'cancel\w*|refund\w*|declined|failed|password|token|секрет\w*|парол\w*)\b',re.I)
_TRAIN=re.compile(r'\b(?:train|railway|rail|поезд[аоу]?|электричк\w*|ж/д|ржд)\b',re.I)
_AIR=re.compile(r'\b(?:flight|boarding pass|авиабилет\w*|рейс\w*|посадочн\w*)\b',re.I)
_HOTEL=re.compile(r'\b(?:hotel|check.in|room|property|отел\w*|заезд\w*|гостиниц\w*)\b',re.I)
_STACK=re.compile(r': *\n')
_COLUMNS=re.compile(r'\|[^\n]{1,140}\n[^\n]{0,140}\|')
_CLOCK=re.compile(r'\b(?:длительность(?: поездки)?|продолжительность(?: поездки)?|время в (?:пути|поездке))'
                  r'\s*[:–—-]?\s*\d{1,2}:[0-5]\d\b',re.I)
_CASES_BY_LABEL={'Заказы':'order-ru','Авиабилеты':'flight-en','Городской транспорт':'ride-ru'}
_BILINGUAL={'Чеки':'receipt','Платежи':'receipt','Билеты и события':'admission','Подписки':'renewal'}


def recover_rows(candidates):
    """Исправленный вид используют только парсеры. Оригиналы и данные восстановления не меняем."""
    updates={}
    for row,kind in candidates:
        body=row.get('text') or ''
        if row.get('is_read') is not True or '\n' not in body:
            continue
        text=layouts.recover(body,kind)
        if (text!=body and not templates._PRIVATE.search(body)
                and not _SKIP.search(row.get('subject') or '')):
            updates[row['id']]=dict(row,text=text)
    return updates


def _case(label,row):
    head=row['subject']
    if label in ('Поездки','Бронирования','Билеты и события','Авиабилеты'):
        for marker,name in ((_TRAIN,'train-en'),(_AIR,'flight-en'),(_HOTEL,'hotel-en')):
            if marker.search(head):return name
    if label in _BILINGUAL:
        return _BILINGUAL[label]+('-ru' if re.search('[а-яё]',head,re.I) else '-en')
    return _CASES_BY_LABEL.get(label)


def _missing_fields(report):
    from .billing import _UNKNOWN
    from .life.read import LABELS
    # Карточка для сверки связывает письмо с разделом, но не восстанавливает сумму.
    for item in report.get('paymentNotices',()):
        yield item['source']
    for op in report.get('operations',()):
        if op.get('category') in _UNKNOWN:
            yield from op.get('sources',())
    for event in report.get('events',()):
        if (event.get('kind')=='hotel' and event.get('title') in (None,'',LABELS['hotel']) or
                event.get('ticket') and event.get('status')=='review' and not event.get('date')):
            yield from event.get('sources',())
    for plan in report.get('subscriptions',()):
        if plan.get('status') in ('active','review') and not plan.get('amount'):
            yield from plan.get('sources',())
    for section in ('taxiRides','cityRides'):
        for ride in report.get(section,()):
            if not (ride.get('minutes') and ride.get('meters')):
                yield ride.get('source')


def discover(rows,report,recovered):
    """Каждый вариант проверяется один раз, даже у разных отправителей."""
    if report.get('mode')!='general' or report.get('documents'):return set()
    complete=templates._linked_sources(report)
    complete.difference_update(_missing_fields(report))
    complete.difference_update(key('mail',str(mid)) for mid in recovered)
    samples=templates._samples(rows,report,skip=complete)
    if not samples:return set()
    taxis={ride['source'] for ride in report.get('taxiRides',())}
    hotels={src for event in report.get('events',()) if event.get('kind')=='hotel'
            for src in event.get('sources',())}
    tickets={src for event in report.get('events',()) if event.get('ticket') and event.get('status')=='review'
             and not event.get('date') for src in event.get('sources',())}
    checks=set()
    for mid,(service,label,_,row) in samples.items():
        columns=row['id'] in recovered
        text=row.get('text') or ''
        if not text.strip() or row.get('is_read') is not True:continue
        if _SKIP.search(row['subject']):continue
        if not columns and (_SKIP.search(text) or taxi._PROMO.search(text.casefold()[:180])):continue
        if mid in tickets:label='Билеты и события'
        name='taxi-ru' if mid in taxis else 'hotel-en' if mid in hotels else _case(label,row)
        if not name:continue
        flags=_options(_CASES[name])
        code=name
        if service=='Другой отправитель' and 'generic' in flags:
            code+='+generic'
        if (columns or _COLUMNS.search(text)) and 'columns' in flags:
            code+='+columns'
        elif _STACK.search(text):code+='+stack'
        elif '|' in text:code+='+table'
        if 'clock' in flags and _CLOCK.search(recovered.get(row['id'],row)['text']):
            code+='+clock'
        checks.add(code)
    return checks


def safe_codes(hints):
    """Заново строим разрешённый набор, не печатаем строки из почты и их порядок."""
    allowed=set()
    for name,form in _CASES.items():
        options=_options(form)
        if not form.fields:continue
        for suffix in ('','+generic') if 'generic' in options else ('',):
            for shape in ('','table','stack','columns'):
                if shape and shape not in options:continue
                code=name+suffix+('+'+shape if shape else '')
                allowed.add(code)
                if 'clock' in options:allowed.add(code+'+clock')
    return sorted(allowed.intersection(hints))
