"""Цена в подтверждении и операция по счёту — разные сущности."""
import re
from collections import defaultdict
from ..finance.extract import _prices
from .read import _clean, MODES

_TOTAL=re.compile(r"\b(?:итого|всего|total|оплачено|уплачено|вы заплатили|amount paid|paid in full|gesamt(?:preis|betrag)?|totale|importo totale|montant total|total pagado)\b",re.I)
_PRICE=re.compile(r"\b(?:сумма|цена|стоимость|price|amount|preis|prix|prezzo|precio)\b",re.I)
_SKIP=re.compile(r"балл|скидк|возврат|ндс|бонус|кэшбэк|сбор|налог|доплат|штраф|в сутки|за ночь|за день|per night|tax|fee|commission|refund|кэшбек|за пассажира|за человека|per (?:person|passenger)|discount|per notte|pro nacht|par nuit|cancel|deposit|предоплата|аванс|долг|осталось оплатить|штраф|услуг[аи] за|price from|цена от",re.I)
_EURO_NUMBER=re.compile(r'(?<![\d.,])(\d{1,3}(?:\.\d{3}){1,2}),(\d{2})(?!\d)')


def quote(text):
    """Только однозначный итог заказа. Не суммируем тариф, налоги и сборы."""
    candidates=defaultdict(set)
    last=''
    for line in _clean(text).casefold().splitlines():
        line=_EURO_NUMBER.sub(lambda m:m[1].replace('.','')+','+m[2],line)
        terms=list(_prices(line))
        label=line if _TOTAL.search(line) or _PRICE.search(line) else last
        if terms and not _SKIP.search(line+' '+label):
            rank=2 if _TOTAL.search(label) else 1 if _PRICE.search(label) else 0
            if rank:
                for p in terms:
                    if not p.future and 0<p.amount<10**11:candidates[rank].add((p.amount,p.currency))
        last='' if terms else line
    if candidates:
        best=candidates[max(candidates)]
        if len(best)==1:return next(iter(best))
    return None


def attach_quotes(events,by_source):
    """Один заказ на несколько участков показываем единожды, без деления на части."""
    groups=defaultdict(list)
    for event in events:
        if event['status'] in {'planned','changed'} and event['kind'] in MODES|{'hotel'}:
            for src in event['sources']:
                if by_source.get(src):groups[src].append(event)
    candidates=defaultdict(dict)
    for src,group in groups.items():
        first=min(group,key=lambda e:(e['date'],e['time'],e['id']))
        amount,currency=by_source[src]
        candidates[first['id']].setdefault((amount,currency),dict(amount=amount,currency=currency,
            source=src,segments=[e['id'] for e in group]))
    for event in events:
        options=candidates.get(event['id'])
        if options and len(options)==1:event['quote']=next(iter(options.values()))
