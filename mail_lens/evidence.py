"""Проверка итоговых полей по оригиналам без пересчёта отчёта."""
from __future__ import annotations

from collections import Counter
import re

from .finance.receipts import FiscalQR
from .intake import key, text_only


# Сверяем только отдельное подписанное поле. Свободный текст, суммы
# позиций и восстановленный из таблицы документ доказательством не служат.
_PRICE = r'(?:[0-9]{1,3}(?: [0-9]{3}){1,2}|[0-9]{1,9})(?:[,.][0-9]{1,2})?'
_CCY = r'₽|руб\.?|RUB|\$|USD|€|EUR|£|GBP|₸|KZT|BYN|AED'
_ISO = {'₽':'RUB', 'РУБ':'RUB', '$':'USD', '€':'EUR', '£':'GBP', '₸':'KZT'}
_SEPARATOR = r'(?: *[:=|—–] *| +)?(?:\n *)?'
_PAYMENT = re.compile(
    r'^[ |]*(?:(?P<paid>оплачено|списано|сумма платежа|amount paid|amount charged|payment received|you paid)'
    r'|(?P<refund>возвращено|вернули|сумма возврата|amount refunded|total refunded|refund amount)'
    r'|итого?|total)\b' + _SEPARATOR +
    rf'(?:(?P<amount>{_PRICE}) *(?P<currency>{_CCY})|(?P<prefix>{_CCY}) *(?P<value>{_PRICE}))[ .|]*$',
    re.I | re.M)
_RETURN = re.compile(r'\b(?:возврат прихода|чек (?:на )?возврат|refund issued|refund receipt)\b', re.I)
_RECEIPT = re.compile(r'\b(?:чек|фискальный документ|признак расч[её]та|возврат прихода|receipt)\b', re.I)
_UNPAID = re.compile(r'\b(?:пример|образец|предварительн\w*|не оплачен\w*|оплата не прошла|ожидает оплаты|'
                     r'верн[её]м|будет возвращ[её]н\w*|отклон[её]н\w*|отмен[её]н\w*|зач[её]т аванса|'
                     r'возврат (?:в обработке|принят|одобрен|оформлен)|заявка на возврат|'
                     r'example|sample|estimated|declined|pending|failed|not paid|will refund|cancel+ed)\b', re.I)
_ORDER = re.compile(
    r'\b(?:номер заказа\b|заказ(?:а|у)? *(?:номер\b|№|#)|order *(?:number\b|id\b|no\b\.?|#))' + _SEPARATOR +
    r'((?:[a-zа-я]{1,3}[-_]?)?[0-9]{5,20}(?:[-_/][a-zа-я0-9]{1,14}){0,4})'
    r'(?![\w/_-]|[.,][0-9]| *(?:₽|%|[$€£₸]|руб|RUB|EUR|USD|GBP|KZT|BYN|AED)| +[0-9]{3}\b|'
    r' *(?:[,;]|и\b|and\b) *[№#]? *[0-9]{5})', re.I)
_OZON_PART = re.compile(r'([0-9]{6,12}-[0-9]{3,7})-[0-9]{1,4}')
_ORDER_STATE = (r'принят|оформлен|собран|подтвержд[её]н|готов|передан|отправлен|доставлен|получен|'
                r'в пути|жд[её]т (?:вас )?(?:в пункте выдачи|в постамате|в магазине|получения)')
_SUBJECT_NUMBER = re.compile(
    r'\bзаказ(?:а|у)? +([0-9]{5,20})(?= *[.!]?$| +(?:уже +)?(?:' + _ORDER_STATE + r')\b)', re.I)
_ORDER_STATUS = re.compile(
    r'\b(?:приняли|подтверждение|собрали|отправили|доставили|получили|забрали|' + _ORDER_STATE + r')\b', re.I)


def _documents(row):
    for field in (row.get('subject'), row.get('text'), *(row.get('_attachment_texts') or ())):
        if isinstance(field, str) and field:
            yield text_only(field).replace('\xa0', ' ').replace('\u202f', ' ')


def _amounts(row):
    documents = list(_documents(row))
    if any(_UNPAID.search(doc) for doc in documents):
        return set()
    refund = any(_RETURN.search(doc) for doc in documents)
    values = set()
    # Реквизиты QR извлекаются ещё до очистки HTML. Ссылку не открываем.
    checks = row.get('_fiscal_qr') or ()
    if checks and any(_RECEIPT.search(doc) for doc in documents):
        if len(checks) != 1:
            return set()
        check, = checks
        if isinstance(check, FiscalQR) and (check.kind in (3, 4) or (check.kind == 1 and refund)):
            return set()
        if (isinstance(check, FiscalQR) and check.kind in (1, 2)
                and type(check.amount) is int and check.amount > 0):
            refund = check.kind == 2
            values.add((-check.amount if refund else check.amount, 'RUB'))
    for doc in documents:
        for field in _PAYMENT.finditer(doc):
            number = (field['amount'] or field['value']).replace(' ', '').replace(',', '.')
            whole, _, digits = number.partition('.')
            amount = int(whole) * 100 + int(digits.ljust(2, '0'))
            if field['refund'] or (refund and not field['paid']):
                amount = -amount
            currency = (field['currency'] or field['prefix']).upper().rstrip('.')
            values.add((amount, _ISO.get(currency, currency)))
    return values


def _order_keys(row, shop):
    numbers = set()
    # Без знака № учитываем только заголовок с явным статусом и единственным
    # длинным числом. В тексте рядом с заказом часто стоит сумма или телефон.
    subject = ' '.join((row.get('subject') or '').split())
    if _ORDER_STATUS.search(subject) and len(re.findall(r'[0-9]{5,}', subject)) == 1:
        if field := _SUBJECT_NUMBER.search(subject):
            numbers.add(key('purchase', shop, field[1]))
    for doc in _documents(row):
        for field in _ORDER.finditer(doc):
            number = field[1].upper()
            if shop == 'Ozon' and (part := _OZON_PART.fullmatch(number)):
                number = part[1]
            numbers.add(key('purchase', shop, number))
    return numbers


def _orders(report):
    for order in report.get('shopRecords', ()):
        if order.get('kind') == 'order':
            yield order, order['title'], set(order['sources'])
    for order in report.get('ozonOrders', ()):
        updates = {item['source'] for item in order.get('updates', ())}
        yield order, 'Ozon', set(order['sources']) | updates


def _compare(expected, sources, facts):
    values = set()
    for source in sources:
        options = facts.get(source, ())
        if len(options) > 1:
            return 'unknown'
        values.update(options)
    if not values:
        return 'unknown'
    return 'matched' if values == {expected} else 'conflict'


def _record(record, counts, name, result):
    record.pop('evidence_conflict', None)
    if result == 'conflict':
        record['evidence_conflict'] = True
    counts[name + '_' + result] += 1


def verify(report: dict, rows, order_codes: dict) -> dict[str, int]:
    """Возвращает только счётчики. Помечает расхождения, сохраняя исходные суммы."""
    counts = {f'{name}_{result}': 0 for name in ('amounts', 'orders')
              for result in ('matched', 'conflict', 'unknown')}
    operations = report.get('operations', ())
    usage = Counter(src for op in operations for src in set(op['sources']))
    orders = list(_orders(report))
    # Общее подтверждение нескольких заказов не доказывает номер любого из них.
    shops = {}
    for _, shop, sources in orders:
        for src in sources:
            shops[src] = shop if src not in shops else None
    money = {}
    numbers = {}
    for row in rows:
        if not row.get('id') or row.get('sent') or row.get('medical'):
            continue
        src = key('mail', str(row['id']))
        if usage[src] == 1:
            money.setdefault(src, set()).update(_amounts(row))
        if shop := shops.get(src):
            numbers.setdefault(src, set()).update(_order_keys(row, shop))
    for op in operations:
        result = 'unknown'
        if op.get('status') == 'confirmed' and type(op.get('amount')) is int and op.get('currency'):
            result = _compare((op['amount'], op['currency']), op['sources'], money)
        _record(op, counts, 'amounts', result)
    for order, _, sources in orders:
        code = order_codes.get(id(order))
        _record(order, counts, 'orders', _compare(code, sources, numbers) if code else 'unknown')
    return counts
