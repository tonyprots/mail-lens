"""Хронология подписки по явно названным событиям. Списание само по себе её не создаёт."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
import re

from ..intake import key
from ..memberships import one_time, online_plan, product, named_tier
from .extract import Evidence, Price, _prices

_MONTHS = 'января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split()
_ENGLISH = 'january february march april may june july august september october november december'.split()
_EN_MONTH = '(?:'+'|'.join(name[:3]+'(?:'+name[3:]+')?' for name in _ENGLISH)+r'|sept)\.?'
_NAMED_DATE = r'(?:'+_EN_MONTH+r' \d{1,2}(?:st|nd|rd|th)?|\d{1,2} '+_EN_MONTH+r')(?:,? \d{4})?'
_DATE = (r'(\d{4}-\d{2}-\d{2}|\d{1,2}-\d{1,2}-\d{4}|\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?|\d{1,2} (?:'
         + '|'.join(_MONTHS) + r')(?: \d{4})?|'+_NAMED_DATE+r')(?!\d)')
_BILL = (r'(?:следующ(?:ее (?:списание|продление)|ий платеж|ая оплата|ая дата платежа)|дата (?:списания|автопродления)'
         r'|автопродление|спишем|спишется|подписка продлится|дата следующего (?:платежа|списания|продления)'
         r'|next (?:charge|payment|billing|renewal)(?: date)?|renewal date|(?:will )?(?:automatically )?renews? on'
         r'|you(?: will|.ll) be charged on|списание (?:средств )?произойдет автоматически)')
_CANCEL = re.compile(
    r'(?:авто)?продление (?:подписки )?(?:отключено|отменено|прекращено)|подписка (?:отключена|отменена|прекращена)'
    r'|вы (?:отменили|отключили) (?:подписку|автопродление)|больше не будет списаний|subscription cancel+ed'
    r'|(?:subscription|membership|plan) (?:has been |was |is |will be )?cancel+ed\b'
    r'|(?:you(?:.ve| have)?|we(?:.ve| have)?) cancel+ed (?:your|the) (?:.{1,36} )?(?:subscription|membership|plan)\b'
    r'|(?:subscription|membership|plan) (?:will not|won.t) (?:auto[- ]?)?renew|auto[- ]?renewal (?:is )?(?:off|disabled)'
    r'|(?:subscription|membership) (?:has )?(?:expired|ended)|subscription cancellation confirmed'
    r'|(?:подписк[аи]|автопродление) .{1,40} (?<!не )(?:отключен[ао]|отменен[ао]|прекращен[ао])\b'
    r'|(?:отключена|отменена) подписка|отмена подписки подтверждена|отключено автопродление'
)
_TRIAL = re.compile(r'пробн\w* (?:период|доступ|подписк)|бесплатный период|trial (?:ends|started)')
_START = re.compile(r'подписка (?:подключена|активирована|возобновлена|продлена)|автопродление включено')
_PLAN = re.compile(r'(?:номер (?:подписки|договора)|подписк[аи] №)[: №#]*([\w-]{1,36})\b')
_MARKER = re.compile(
    r'автопродлени|автоплатеж|автоматическое продление|автосписани|абонентская плата|абонплата'
    r'|регулярный платеж|ежемесячн\w* списани|списано за тариф|оплата тарифа'
    r'|подписк[аеуиой]|продление тарифа|тариф (?:изменится|на месяц|на год)|(?:цены|стоимости) тарифа'
    r'|subscription|membership|(?:monthly|annual|yearly) plan|пробный период|бесплатный период|trial (?:ends|started)'
)
_FOOTER = re.compile(r'(?:управлять подпиской на рассылку|вы получили (?:это )?письмо|отписаться от рассылки|unsubscribe)')
_NEWS = re.compile(r'подписк\w* на (?:рассылк|новост|уведомлен|дайджест)|скидка на подписку|купите подписку|оформите подписку|попробуйте бесплатно')
_CYCLES = {
    'week': r'еженедельн|каждую неделю|(?:в|на|за) неделю|weekly',
    'quarter': r'ежеквартальн|(?:в|на|за) квартал|(?:на|за|каждые) (?:3|три) месяца|quarterly|every 3 months',
    'halfyear': r'\b(?:полгода|полугоди[ея]|полугодов\w+|(?:6|шесть) мес(?:яцев)?|(?:6|six)[ -]months?|semi[ -]?annual(?:ly)?)\b',
    'year': r'ежегодн|(?:в|на|за) (?:(?:один|1) )?год\b|\bгодов(?:ая|ой|ую|ого|ому|ым)\b|каждый год|'
            r'\b(?:12|двенадцать) мес(?:яц(?:ев|а)?)?\b|\b365 дней\b|\b(?:annual(?:ly)?|yearly|12 months|per year|every year)\b|/year\b',
    'month': r'ежемесячн|каждый месяц|(?:в|на|за) (?:(?:один|1) )?месяц\b|\b1 месяц\b|/мес\b|monthly|(?:per|every) month\b|/month\b',
}


def _when(row: Evidence, cue: str) -> str:
    match = re.search(cue + r'[: ,—-]*(?:до |на |в |is |is on |on )?' + _DATE, row.words)
    if not match:
        return ''
    raw = match[1]
    try:
        if re.match(r'\d{4}-',raw):
            return date.fromisoformat(raw).isoformat()
        if re.search('[a-z]',raw):
            d, m, *y = raw.replace(',','').split()
            if d.isalpha() or d.endswith('.'):
                d, m = m, d
            d = re.sub(r'(st|nd|rd|th)$','',d)
            month = next(i for i,s in enumerate(_ENGLISH,1) if s.startswith(m[:3]))
        else:
            d, m, *y = re.split(r'[./ -]', raw)
            month = int(m) if m.isdecimal() else 1 + _MONTHS.index(m)
        year = int(y[0]) if y else row.day.year
        result = date(2000 + year if year < 100 else year, month, int(d))
        if not y and result < row.day and month < row.day.month:
            result = result.replace(year=year + 1)
        return result.isoformat()
    except (ValueError, StopIteration):
        return ''


def renewal_terms(row: Evidence) -> dict:
    """Стоимость следующего продления и срок доступа отдельно от фактов списания."""
    words = _FOOTER.split(row.words, maxsplit=1)[0]
    matches = re.finditer(
        r'\b(?:продлится|будет (?:автоматически )?продлена|автопродление)'
        r'(?: автоматически)?(?: на (?:\d+ |один )?(?:год\w*|месяц\w*|дней|недел\w*))?'
        r'(?: за| по цене| стоимостью) +', words)
    prices = set()
    for match in matches:
        if re.search(r'(?:не|отключить|отменить) $',words[:match.start()]):
            continue
        tail = words[match.end():match.end()+30]
        price = next(_prices(tail),None) if re.match(r'\d',tail) else None
        if price and price.amount:
            prices.add((price.amount,price.currency))
    result = {}
    if len(prices)==1:
        result['renewal_amount'],result['renewal_currency'] = prices.pop()
    until = _when(row, r'(?:подписка|срок действия подписки|абонемент|доступ|тариф|срок действия)'
                       r'(?: [^.!?]{1,48}?)? (?:действует|активна|активен|действительна|действителен|сохранится|продлена) до')
    if not until:
        until = _when(row,r'(?:срок действия|действует|подписка|доступ|активна|активен) до')
    if not until:
        until = _when(row,r'(?:access until|active until|valid until|access (?:will )?end[s]? on|subscription ends on)')
    if not until and re.search(r'успешно продлен[ао]?|membership (?:has been )?(?:successfully )?renewed',words[:360]):
        until = _when(row,r'(?:(?:можете посещать|можете пользоваться) [^.!?]{1,60} до|(?:can visit|can use) [^.!?]{1,72} until)')
    if until:
        result['access_until'] = until
    return result


def _guess_cycle(days: list[date]) -> str:
    intervals = [(b - a).days for a, b in zip(days[-3:], days[-2:])] if len(days) >= 3 else []
    if intervals:
        for unit, lo, hi in (('month', 27, 33), ('year', 363, 367), ('week', 6, 8), ('quarter', 88, 94), ('halfyear', 180, 184)):
            if all(lo <= n <= hi for n in intervals):
                return unit
    return ''


def _estimate(last: date, cycle: str) -> str:
    if last.year == 9999:
        return ''
    if cycle == 'week':
        return (last + timedelta(days=7)).isoformat()
    delta = {'month': 1, 'quarter': 3, 'halfyear': 6, 'year': 12}[cycle]
    years, month = divmod(last.month - 1 + delta, 12)
    year = last.year + years
    return date(year, month + 1, min(last.day, calendar.monthrange(year, month + 1)[1])).isoformat()


def _changes(words: str) -> bool:
    return bool(re.search(r'новая (?:цена|стоимость)|новый тариф|(?:измен|повыш|выраст|подорож)\w* (?:цен|тариф|стоимост)'
                          r'|(?:цен[аы]|тариф|стоимость)(?: подписки)? (?:измен|выраст|увелич|станет|повыс)', words))


def _event_price(row: Evidence) -> Price | None:
    future = [p for p in row.prices if p.future]
    if future:
        return future[-1]
    if _changes(row.words) and row.prices:
        return row.prices[-1]
    if len({(p.amount, p.currency) for p in row.prices}) == 1:
        return row.prices[0]
    if row.status == 'confirmed':
        return Price(row.amount, row.currency, 0, False)
    return None


def _timeline(rows: list[Evidence], plan: str, today: date, payments: set[str]) -> dict:
    item = dict(
        id=key('subscription', rows[0].vendor, plan), title=rows[-1].title, status='possible',
        amount=None, previous_amount=None, currency='', cycle='', next_date='', next_estimated=False,
        price_from='', cancel_by='', access_until='', possible_duplicate=False,
        sources=[r.source for r in rows], reason='', action=''
    )
    payments_seen = []
    cancelled = False
    warning = ''
    # В данных нет времени суток. Два разнонаправленных события за день нельзя упорядочить по id.
    cancelled_days = {r.day for r in rows if _CANCEL.search(r.words)}
    same_day = any(r.day in cancelled_days and (r.source in payments or _START.search(r.words)) for r in rows)
    for row in rows:
        words = row.words
        paid = row.source in payments
        if _CANCEL.search(words):
            cancelled = True
            warning = ''
            item.update(status='cancelled', next_date='', cancel_by='', access_until=_when(
                row, r'(?:доступ|подписка)(?: (?:сохранится|действует|активна|действителен))? до'))
            continue
        if _START.search(words) and not (cancelled and 'подписка продлена' in words):
            cancelled = False
            warning = ''
            item.update(status='active', access_until='')
        if cancelled:
            if paid:
                warning = 'После отмены пришло подтверждение оплаты. Проверьте дату платежа и аккаунт.'
                if item['amount'] is None:
                    item.update(amount=row.amount, currency=row.currency)
            continue
        if paid:
            payments_seen.append(row.day)
            item.update(next_date='', cancel_by='', access_until='')
            if item['status'] == 'trial':
                item['status'] = 'possible'
        if _TRIAL.search(words) and not paid:
            item['status'] = 'trial'
        if re.search(r'не удалось (?:продлить|списать|оплатить)|платеж отклонен|оплата не прошла', words):
            warning = 'Есть сообщение о неудачном списании.'
        elif paid or _START.search(words):
            warning = ''
        cycle = next((name for name, cue in _CYCLES.items() if re.search(cue, words)), '')
        if cycle:
            item['cycle'] = cycle
        next_day = _when(row, _BILL)
        if next_day:
            item['next_date'] = next_day
            if item['status'] != 'trial':
                item['status'] = 'active'
        if _TRIAL.search(words):
            item['access_until'] = _when(
                row, r'(?:период|доступ|подписка|trial)(?: (?:до|истекает|закончится|завершается|завершится|ends))?')
        cancel_by = _when(row, r'(?:отменить|отмените|отключите|отключить|срок отключения)(?: (?:подписку|автопродление))?(?: можно)? до')
        if cancel_by:
            item['cancel_by'] = cancel_by
        if _changes(words):
            item['price_from'] = _when(row, r'\bс')
        terms = renewal_terms(row)
        if terms:
            item.update(terms)
            if terms.get('renewal_amount'):
                item['renewal_source'] = row.source
        price = _event_price(row)
        if price and price.future and terms.get('renewal_amount') and not _changes(words):
            price = Price(row.amount,row.currency,0,False) if paid else None
        if price:
            if item['currency'] and item['currency'] != price.currency:
                warning = 'В письмах сервиса указаны разные валюты.'
                item['previous_amount'] = None
            elif paid and row.amount != price.amount and row.currency == price.currency:
                item['previous_amount'] = row.amount
            elif item['amount'] != price.amount:
                item['previous_amount'] = item['amount']
            item.update(amount=price.amount, currency=price.currency)
            if _changes(words) and item['previous_amount'] is None:
                old = re.search(r'\bс (\d{1,8})(?: ₽| руб\.?)? до \d|\bвместо (\d{1,8}) ₽', words)
                if old:
                    item['previous_amount'] = int(old[1] or old[2]) * 100
    if not item['cycle']:
        item['cycle'] = _guess_cycle(payments_seen)
    if not cancelled and not item['next_date'] and payments_seen and item['cycle']:
        item['next_date'] = _estimate(payments_seen[-1], item['cycle'])
        item['next_estimated'] = bool(item['next_date'])
    due = item['next_date'] or (item['access_until'] if item['status'] == 'trial' else '')
    if same_day:
        warning = 'В один день пришли сведения об отмене и платеже или активации. Порядок событий неизвестен.'
    if not warning and due and due < today.isoformat():
        warning = 'Дата из истории уже прошла. Более свежего подтверждения нет.'
    if not due and item['access_until'] and item['access_until'] < today.isoformat() and not cancelled:
        item.update(status='possible',history_only=True)
    if warning:
        item.update(status='review', reason=warning, action='Сверить историю в кабинете сервиса.')
    elif cancelled:
        item.update(reason='Есть сообщение об отмене продления.', action='Проверить срок доступа, если он ещё нужен.')
    elif item['status'] == 'trial':
        item.update(reason='В письме указан пробный период.', action='Проверить условия перехода на платный тариф.')
    elif (item['previous_amount'] or 0) > 0 and item['amount'] > item['previous_amount']:
        item.update(reason='Цена подписки выросла.', action='Проверить новую цену и срок отказа в кабинете сервиса.')
    elif item['status'] == 'possible':
        item.update(reason='Тариф указан. Подтверждения будущего продления нет.', action='Проверить, включено ли автопродление.')
    elif item['next_estimated']:
        item.update(reason='Дата рассчитана по последней оплате и периоду подписки.', action='Уточнить дату у поставщика.')
    else:
        item.update(reason='В письме есть сведения об оплате подписки или продлении.', action='Проверить условия продления.')
    return item


def subscriptions(rows: list[Evidence], ledger: list[dict], today: date) -> list[dict]:
    linked = {src: op['id'] for op in ledger if op['amount'] > 0 and op['status'] == 'confirmed'
              for src in op['sources']}
    grouped = defaultdict(list)
    payments = set()
    already = set()
    for row in rows:
        if row.reservation:
            continue
        words = _FOOTER.split(row.words, maxsplit=1)[0]
        tier=named_tier(row.vendor,row.title)
        if row.balance_payment or one_time(words) or _NEWS.search(words) or not (tier or _MARKER.search(words) or _CANCEL.search(words) or _TRIAL.search(words) or product(words) or row.category=='Подписки' and online_plan(words)):
            continue
        if row.category=='Онлайн-сервисы' and not _CANCEL.search(words):
            continue
        if re.search(r'\b(?:invoice|receipt|payment|paid)\b',words) and row.source not in linked and not (
                _CANCEL.search(words) or _TRIAL.search(words) or _when(row,_BILL) or _START.search(words)):
            continue
        if row.amount < 0:
            continue
        if not (row.prices or _CANCEL.search(words) or _START.search(words) or _TRIAL.search(words)
                or re.search(_BILL, words) or _changes(words)):
            continue
        if row.source in linked:
            if linked[row.source] not in already:
                already.add(linked[row.source])
                payments.add(row.source)
        ident = _PLAN.search(words)
        grouped[row.vendor, ident[1] if ident else tier].append(row)
    result = []
    similar = defaultdict(list)
    for (vendor, plan), series in grouped.items():
        item = _timeline(series, plan, today, payments)
        result.append(item)
        if item['status'] not in {'cancelled', 'review'} and item['amount']:
            similar[vendor, item['amount'], item['currency'], item['cycle']].append(item)
    for matches in similar.values():
        if len(matches) > 1:
            for item in matches:
                item.update(possible_duplicate=True, action='Сверить аккаунты и семейный доступ у похожих тарифов.')
    priority = {'review': 0, 'trial': 1, 'active': 2, 'possible': 3, 'cancelled': 4}
    return sorted(result, key=lambda x: (priority[x['status']], x['cancel_by'] or x['next_date'] or '9999', x['id']))
