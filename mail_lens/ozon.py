"""Локальная привязка чека Ozon. Ссылка не подтверждает сумму или факт оплаты."""
from __future__ import annotations

import re
from datetime import date
from html.parser import HTMLParser
from urllib.parse import unquote_plus

from .intake import key, text_only


_LINK = re.compile(
    r'(?i:https://(?:www\.)?ozon\.ru)/my/e-check/download/[a-zA-Z0-9]{4}-'
    r'(?:(?P<order>\d{6,12}-\d{3,7})|(?P<premium>PREM-\d{7}-\d-\d{9,10}))-'
    r'(?P<document>(?i:[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}))-\d-\d'
    r'(?:\?[^\s<>"\\#]*)?', re.ASCII)
_TEXT = re.compile(
    r'''(?:\[[^\[\]\n]*)?\]\(\s*([^\s<>()]+)(?:\s+["'][^"'\n]*["'])?\s*\)'''
    r'|(?<!\S)(https://[^\s<>]+)', re.I)
_KEY = re.compile(r'[a-f0-9]{24}')
_VISIBLE_LINK = re.compile(r'(?i:https://(?:www\.)?ozon\.ru)/my/e-check/download/[^\s<>()"\']*')
_DETAILS = re.compile(r'(?i:https://(?:www\.)?ozon\.ru)/my/orderdetails/'
                      r'\?order=(\d{6,12}-\d{3,7})(?:&([^\s<>"\\#;]*))?', re.ASCII)
_VISIBLE_DETAILS = re.compile(r'(?i:https://(?:www\.)?ozon\.ru)/my/orderdetails/[^\s<>()"\']*')
_INVISIBLE = re.compile('[\u00ad\u034f\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]')
_PICKUP = re.compile(r'^заберите до [а-яё]{2,12}\.?,\s*\d{1,2} [а-яё]{3,8}\.?,\s*до \d{1,2}:\d{2}'
                     r'\s*мои баллы\s*(?=товары доставлены\b)', re.I)
_STATUS = re.compile(r'^(?:(?P<accepted>заказ принят)|(?P<delivered>заказ доставлен|товары доставлены)'
                     r'|(?P<delayed>доставка перенесена))\b(?!\s*\?)', re.I)


def valid_order(value) -> bool:
    return isinstance(value, str) and bool(_KEY.fullmatch(value))


def valid_ref(value) -> bool:
    """Проверить структуру до использования сохранённой привязки."""
    return (isinstance(value, dict) and value.keys() == {'kind', 'code', 'receipt'}
            and value['kind'] in ('order', 'premium')
            and all(valid_order(value[k]) for k in ('code', 'receipt')))


def _receipt(url):
    match = _LINK.fullmatch(url)
    if not match:
        return None
    receipt = key('ozon-receipt', match['document'].lower())
    if match['order']:
        return dict(kind='order', code=key('purchase', 'Ozon', match['order']), receipt=receipt)
    return dict(kind='premium', code=key('ozon-premium', match['premium']), receipt=receipt)


def _dispatch(url):
    match = _DETAILS.fullmatch(url)
    if not match:
        return None
    for pair in (match[2] or '').split('&'):
        if unquote_plus(pair.partition('=')[0]).strip().lower() == 'order':
            raise ValueError('В ссылке несколько номеров заказа.')
    return key('purchase', 'Ozon', match[1])


class _Links(HTMLParser):
    _skip = {'head', 'script', 'style', 'svg', 'iframe', 'object', 'template', 'noscript'}

    def __init__(self, decode):
        super().__init__()
        self.decode = decode
        self.blocked = 0
        self.anchor = False
        self.ref = None
        self.conflict = False

    def add(self, url):
        record = self.decode(url.strip())
        if not record:
            return
        if self.ref and self.ref != record:
            self.conflict = True
        self.ref = record

    def handle_starttag(self, tag, attrs):
        if tag in self._skip:
            self.blocked += 1
        if self.blocked:
            return
        if tag == 'a':
            self.anchor = True
            links = [v for k, v in attrs if k == 'href']
            if len(links) == 1 and links[0]:
                self.add(links[0])
        elif tag == 'https:' and not self.anchor:
            # Markdown заключает прямую ссылку в угловые скобки.
            self.add(self.get_starttag_text()[1:-1])

    def handle_endtag(self, tag):
        if tag in self._skip and self.blocked:
            self.blocked -= 1
        if tag == 'a':
            self.anchor = False

    def handle_data(self, data):
        # Подпись ссылки может содержать URL, отличный от её действительного адреса.
        if not self.blocked and not self.anchor:
            for hit in _TEXT.finditer(data):
                self.add(hit[1] or hit[2])


def _single_ref(marker, decode, *bodies):
    ref = None
    for raw in bodies:
        if not isinstance(raw, str) or marker not in raw:
            continue
        parser = _Links(decode)
        try:
            parser.feed(raw)
            parser.close()
        except (AssertionError, ValueError, RecursionError):
            return None
        if parser.conflict or (ref and parser.ref and ref != parser.ref):
            return None
        ref = ref or parser.ref
    return ref


def receipt_ref(raw_html: str, *alternatives: str) -> dict | None:
    """Варианты одного письма должны вести к одному и тому же документу."""
    return _single_ref('/my/e-check/download/', _receipt, raw_html, *alternatives)


def dispatch_ref(raw: str, *alternatives: str) -> str | None:
    """При расхождении номеров в ссылках не выбирать заказ наугад."""
    return _single_ref('/my/orderdetails/', _dispatch, raw, *alternatives)


def merchant(row: dict) -> bool:
    from .newsletters import _PROMO
    from .orders import market
    if not all(isinstance(row.get(k, ''), str) for k in ('sender', 'subject', 'text')):
        return False
    return not _PROMO.search(row.get('subject', '')) and market(row) == 'Ozon'


def candidate(row: dict) -> bool:
    """Ограничить разбор прямыми чеками магазина, исключить переписку и рекламу."""
    from .orders import _RECEIPT
    return merchant(row) and bool(_RECEIPT.search(row.get('subject', '')))


def _clean(value):
    return ' '.join(_INVISIBLE.sub('', value.replace('\u2800', ' ')).split())


def _heading(text):
    # В уведомлении ПВЗ срок выдачи и кнопка «Мои баллы» стоят перед заголовком.
    return _PICKUP.sub('', _clean(text[:2500]))


def dispatch_status(row: dict) -> str:
    """Только явный статус заказа, без выводов из упоминаний в середине письма."""
    from .newsletters import _PROMO, _DIGEST
    from .orders import _BAD_BODY, _EXCLUDE, _RECEIPT, _STOP
    if not merchant(row):
        return ''
    subject = _clean(row.get('subject', ''))
    body = _heading(text_only(row.get('text', '')))
    head = subject + ' ' + body[:160]
    # Предупреждение о будущем сроке хранения не отменяет доставку в пункт выдачи.
    current = subject + ' ' + re.sub(r'\bзаказ отменится\b', '', body, flags=re.I)[:160]
    promo_text = head
    if _PICKUP.match(_clean(row.get('text','')[:2500])):
        promo_text = subject + ' ' + re.sub(r'\bуспейте забрать\b', '', body[:160], flags=re.I)
    if (_RECEIPT.search(subject) or _DIGEST.search(subject) or _PROMO.search(promo_text)
            or _STOP.search(head) or _BAD_BODY.search(head) or _EXCLUDE.search(current)
            or re.search(r'подписк|премиум|premium', head, re.I)):
        return ''
    statuses = {m.lastgroup for value in (subject, body) if (m := _STATUS.match(value))}
    return statuses.pop() if len(statuses) == 1 else ''


def _consistent(row, code, bodies):
    from .orders import _ids
    status = dispatch_status(row)
    if not status:
        return False
    texts = [row['text'], *(text_only(raw) for raw in bodies)]
    for text in texts:
        heading = _STATUS.match(_heading(text))
        if heading and heading.lastgroup != status:
            return False
    for text in [row.get('subject', ''), *texts]:
        clean = _clean(re.sub(r'https?://\S+', ' ', text, flags=re.I))
        if any(key('purchase', 'Ozon', i) != code for i in _ids(clean, 'Ozon', True)):
            return False
    return True


def has_links(*bodies):
    return any('/my/e-check/download/' in body or '/my/orderdetails/' in body for body in bodies)


def capture(row: dict, visible: str, *bodies: str) -> str:
    """Сохранить только ключи, в том числе если адрес виден в тексте."""
    row.pop('ozon_ref', None)
    row.pop('ozon_order', None)
    receipt = any('/my/e-check/download/' in body for body in bodies)
    if receipt:
        if candidate({**row, 'text': visible}):
            ref = receipt_ref(*bodies)
            if valid_ref(ref):
                row['ozon_ref'] = ref
        visible = _VISIBLE_LINK.sub('Чек Ozon', visible)
    if any('/my/orderdetails/' in body for body in bodies):
        if not receipt:
            code = dispatch_ref(*bodies)
            if code and _consistent({**row, 'text': visible}, code, bodies):
                row['ozon_order'] = code
        visible = _VISIBLE_DETAILS.sub('Заказ Ozon', visible)
    return visible


def attach_groups(report, details, *, order_codes=None):
    """В сводке остаются даты и ссылки на письма. Цена и оплата требуют отдельного доказательства."""
    if report.get('mode') != 'general' or not details:
        return
    groups = {'order': [], 'premium': []}
    for item in sorted(details, key=lambda x: x['day'], reverse=True):
        kind = item['kind']
        sources = []
        for day, source, domain in item['docs']:
            label = 'Чек Ozon Premium' if kind == 'premium' else 'Чек Ozon'
            report['sources'].setdefault(source, dict(date=day, subject=label, domain=domain, body=False))
            sources.append(source)
        group = dict(date=item['day'], sources=sources)
        if kind == 'order' and order_codes is not None and id(item) in order_codes:
            order_codes[id(group)] = order_codes.pop(id(item))
        if kind == 'order' and item.get('updates'):
            group['updates'] = []
            for day, source, domain, status in item['updates']:
                report['sources'].setdefault(source, dict(date=day, subject='Доставка Ozon', domain=domain, body=False))
                group['updates'].append(dict(date=day, source=source, status=status))
        groups[kind].append(group)
    if groups['order']:
        report['ozonOrders'] = groups['order']
    if not groups['premium']:
        return

    title = 'Ozon Premium'
    plans = [p for p in report['subscriptions'] if p['title'] == title]
    if len(plans) > 1:
        # По ссылке нельзя определить, к какому тарифу относится чек.
        return
    if plans:
        plan = plans[0]
    else:
        plan = dict(id=key('activation', title), title=title, status='possible', cycle='',
                    amount=None, currency='', previous_amount=None, next_date='', next_estimated=False,
                    price_from='', cancel_by='', access_until='', possible_duplicate=False,
                    sources=[], renewals=[], renewal_sources=[], confirmations=[], history_only=True,
                    reason='', action='История чеков доступна в подписках.')
        report['subscriptions'].append(plan)
    plan['receipt_groups'] = groups['premium']
    receipts = [src for group in groups['premium'] for src in group['sources']]
    plan['sources'] = list(dict.fromkeys([*plan['sources'], *receipts]))
    if plan['status'] == 'possible':
        last = date.fromisoformat(groups['premium'][0]['date'])
        if (date.fromisoformat(report['asof']) - last).days <= 42:
            plan['history_only'] = False
        if not (plan.get('renewals') or plan.get('amount') or plan.get('next_date')):
            plan['reason'] = 'Ozon прислал ссылки на чеки Premium. Суммы списаний в письмах нет.'


_TARIFF = re.compile(
    r'стоимость подписки\s*[-—–:]\s*([1-9]\d{0,3})\s*₽ в месяц\s*'
    r'\(([1-9]\d{0,3})\s*₽ в семейной подписке\)', re.I)


def add_tariff(report, rows):
    """Цена из объявления об изменении условий не подтверждает выбранный тариф."""
    plans = [plan for plan in report['subscriptions'] if plan['title'] == 'Ozon Premium']
    if len(plans) != 1 or not plans[0].get('receipt_groups'):
        return
    plan = plans[0]
    for row in rows:
        day = row.get('date', '')
        if not (row.get('id') and day and day <= report['asof'] and
                day > plan.get('tariff_notice', {}).get('date', '')):
            continue
        text = row.get('text') or ''
        if 'premium' not in text.lower() or not merchant(row):
            continue
        try:
            if date.fromisoformat(day).isoformat() != day:
                continue
        except ValueError:
            continue
        words = _clean(text)
        amounts = _TARIFF.findall(words)
        if len(amounts) != 1 or not re.search('новая цена|изменение цены|изменится цена',words[:250],re.I):
            continue
        source = key('mail', str(row['id']))
        single, family = (int(value)*100 for value in amounts[0])
        plan['tariff_notice'] = dict(source=source, date=day, single=single, family=family)
    if 'tariff_notice' in plan:
        record = plan['tariff_notice']
        src = record['source']
        if src not in plan['sources']:
            plan['sources'].append(src)
        report['sources'].setdefault(src, dict(subject='Тарифы Ozon Premium', date=record['date'],
                                                domain='ozon.ru', body=False))
