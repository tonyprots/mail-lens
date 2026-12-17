"""Сверка подтверждений и возвратов без сопоставления по одной сумме."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
import re

from ..intake import key
from .extract import Evidence


def _conflict(a: Evidence, b: Evidence) -> bool:
    if a.order_seller and b.order_seller and a.order_seller!=b.order_seller:
        return True
    if a.invoice and b.invoice and a.invoice!=b.invoice:
        return True
    if a.fiscal and b.fiscal:
        return a.fiscal != b.fiscal
    return bool(a.receipt and b.receipt and a.receipt != b.receipt)


def _group(rows: list[Evidence]) -> list[list[Evidence]]:
    fiscal = {}
    receipt = {}
    invoices = {}
    order = {}
    merchant_orders = {}
    groups = []
    for row in rows:
        if not row.status:
            continue
        same_order = (row.vendor, row.order, row.amount, row.currency)
        merchant_key = (row.order_seller, row.order, row.amount, row.currency)
        group = fiscal.get(row.fiscal)
        if not group:
            candidate = receipt.get((row.receipt, row.amount < 0))
            if candidate and not any(_conflict(item,row) for item in candidate):
                group = candidate
        # Суммы в копиях одного счёта могут различаться, например, до и после скидки.
        # Несовпадение попадёт на проверку. Частичные возвраты остаются раздельными.
        if not group and row.invoice and row.amount>0:
            candidate = invoices.get(row.invoice)
            if candidate and not any(_conflict(other,row) for other in candidate):
                group = candidate
        if not group and row.order:
            candidate = order.get(same_order)
            if candidate and not any(_conflict(item,row) for item in candidate):
                # Два разных частичных возврата по одному заказу возможны даже на одинаковую сумму.
                if row.amount > 0 or row.status == 'pending' or candidate[0].status == 'pending':
                    group = candidate
        # Номер магазина может встречаться у нескольких продавцов одной кассы.
        # Сверяем подтверждение посредника только при явном продавце и номере.
        merchant_payment = row.order_seller and len(row.order)>=5 and row.amount>0
        if not group and merchant_payment:
            candidate=merchant_orders.get(merchant_key)
            if candidate and not any(_conflict(item,row) for item in candidate):
                group=candidate
        if not group:
            group = []
            groups.append(group)
        if row.fiscal:
            fiscal[row.fiscal] = group
        if row.receipt:
            receipt[row.receipt, row.amount < 0] = group
        if row.invoice and row.amount>0:
            invoices[row.invoice] = group
        if row.order:
            order[same_order] = group
        if merchant_payment:
            merchant_orders[merchant_key] = group
        group.append(row)
    return groups


def _review(operation: dict, reason: str) -> None:
    operation.update(status='review', reason=reason, action='Сверьте сумму с выпиской банка. Пока платёж не входит в расходы.')


def _operation(group: list[Evidence], today: date) -> dict:
    row = group[0]
    sources = [r.source for r in sorted(group, key=lambda x: (x.day, x.source))]
    order = next((r.order for r in group if r.order), '')
    category = next((r.category for r in group if r.category != 'Без категории'), 'Без категории')
    operation = dict(
        id=key('payment', row.fiscal or row.source), date=row.day.isoformat(), title=row.title,
        order=order, category=category, amount=row.amount, currency=row.currency,
        status=row.status, sources=sources, reason=row.reason, action='', refund_of='', refund_due=''
    )
    if len({r.fiscal_sign for r in group if r.fiscal_sign}) > 1:
        _review(operation, 'У одного фискального документа указаны разные фискальные признаки.')
    elif any((r.amount, r.currency) != (row.amount, row.currency) for r in group):
        _review(operation, 'В подтверждениях одного платежа указаны разные суммы или валюты.')
    elif row.status == 'review':
        _review(operation, row.reason)
    elif row.status == 'pending':
        operation['action'] = 'Найти подтверждение платежа.'
        if row.amount < 0:
            operation['action'] = 'Сверить возврат с банковской выпиской.'
            days = re.search(r'(?:в течение|через) (\d{1,3}) (?:дн[яе]|день)', row.words)
            if days and row.day.year < 9997:
                due = row.day + timedelta(days=int(days[1]))
                operation['refund_due'] = due.isoformat()
                if due < today:
                    operation['action'] = 'Срок возврата из письма уже прошёл. Проверьте выписку банка. Если деньги не пришли, обратитесь к продавцу.'
    elif row.amount < 0:
        operation['action'] = 'Сверить зачисление с выпиской банка.'
    elif len(group) > 1:
        operation['reason'] = 'Подтверждения одного платежа объединены.'
    return operation


def _resolve_signatures(rows: list[Evidence]):
    """Копию без ФД можно присоединить, только если ФН и ФП указывают на один документ."""
    numbers = defaultdict(set)
    for row in rows:
        if row.status and row.fiscal_sign and row.fiscal != row.fiscal_sign:
            numbers[row.fiscal_sign].add(row.fiscal)
    for row in rows:
        if row.fiscal_sign and row.fiscal == row.fiscal_sign:
            choices = numbers[row.fiscal_sign]
            if len(choices) == 1:
                row = replace(row, fiscal=next(iter(choices)))
            elif choices:
                row = replace(row, status='review', reason='Фискальный признак встречается в нескольких чеках.')
        yield row


def _reconcile_totals(groups, operations):
    """Общая оплата нескольких заказов учитывается один раз, даже если пришла раньше."""
    singles=defaultdict(int)
    totals=[]
    for group,op in zip(groups,operations):
        if op['status']!='confirmed' or op['amount']<=0:continue
        total=next((r for r in group if r.grouped_orders),None)
        if total:
            totals.append((total,op))
        else:
            for seller,code in {(r.order_seller,r.order) for r in group if r.order_seller and r.order}:
                singles[seller,code,op['currency']]+=op['amount']
    repeated=set()
    for row,op in totals:
        amounts=[singles[row.order_seller,code,row.currency] for code in row.grouped_orders]
        if all(amounts) and sum(amounts)==op['amount']:
            repeated.add(op['id'])
        elif any(amounts):
            _review(op,'Есть отдельные оплаты по части заказов или общая сумма не совпадает.')
    return [op for op in operations if op['id'] not in repeated]


def _review_unlinked_receipts(groups, operations):
    """Чек без номера заказа и письмо магазина могут описывать одну покупку."""
    sales = defaultdict(list)
    receipts = defaultdict(list)
    for group, op in zip(groups, operations):
        row = group[0]
        if op['status'] != 'confirmed' or row.amount <= 0 or not row.order_seller:
            continue
        match = (row.order_seller, row.day, row.amount, row.currency)
        if not op['order'] and all(r.cashbox for r in group):
            receipts[match].append(op)
        elif not any(r.cashbox or r.fiscal or r.receipt for r in group) and any(not r.gateway for r in group):
            sales[match].append(op)
    for match, checks in receipts.items():
        orders = sales.get(match)
        if not orders:
            continue
        # Не приписываем чек конкретному заказу. Два разных чека или заказа
        # подтверждают как минимум две покупки, даже если цена совпала.
        for op in min(checks, orders, key=len):
            _review(op, 'Есть чек без номера заказа и похожая оплата у того же продавца в этот день.')


def operations(rows: list[Evidence], today: date) -> list[dict]:
    # Приоритет оригинала с фискальными реквизитами, затем письма о завершённой операции.
    ordered = sorted(_resolve_signatures(rows), key=lambda r: (r.status != 'confirmed', not r.fiscal,
                     not r.receipt, r.day, not r.order_seller, r.source))
    groups = _group(ordered)
    results = []
    paid = defaultdict(list)
    sellers = {}
    by_day = {}
    refund_notices = set()
    merchant_days = set()
    for group in groups:
        for item in group:
            if not item.gateway and item.order_seller and item.status=='confirmed' and item.amount>0:
                merchant_days.add((item.order_seller,item.day.toordinal(),item.amount,item.currency))
    for group in groups:
        row = group[0]
        operation = _operation(group, today)
        results.append(operation)
        if operation['status'] != 'confirmed':
            continue
        # Равная сумма у того же продавца поблизости по времени не доказывает
        # тождество двух заказов. Без общего ключа оставляем источники раздельно.
        if (row.gateway and row.order_seller and not row.fiscal and all(r.gateway for r in group)
                and any((row.order_seller,row.day.toordinal()+delta,row.amount,row.currency) in merchant_days
                        for delta in range(-3,4))):
            _review(operation,'У продавца есть похожий платёж. Не найден общий номер заказа или чека.')
            continue
        day_key = row.vendor, row.day, row.amount, row.currency
        other = by_day.get(day_key)
        if other and not (_conflict(other, row) or (other.order and row.order and other.order != row.order)):
            _review(operation, 'В тот же день был похожий платёж. По письмам нельзя определить, одна это оплата или две.')
            continue
        by_day[day_key] = row
        if row.amount < 0 and row.order and not row.receipt and not row.fiscal:
            notice = (row.vendor, row.order_seller, row.order, row.amount, row.currency, row.words)
            if notice in refund_notices:
                _review(operation, 'По этому заказу уже было такое же письмо о возврате без номера возврата.')
                continue
            refund_notices.add(notice)
        if row.amount > 0 and operation['order']:
            sellers[operation['id']]={r.order_seller for r in group if r.order_seller}
            # У магазина и посредника могут быть разные номера одного заказа.
            # Не приписываем номер из письма одного отправителя остальным.
            for vendor,order in {(r.vendor,r.order) for r in group if r.order}:
                paid[vendor, order, row.currency].append(operation)

    _review_unlinked_receipts(groups, results)
    refunded = defaultdict(int)
    for group, operation in zip(groups, results):
        row = group[0]
        if row.amount >= 0 or not operation['order']:
            continue
        choices = {p['id']: p for r in group if r.order
                   for p in paid[r.vendor, r.order, row.currency]
                   if p['status'] == 'confirmed' and p['date'] <= operation['date']}
        # Один оператор кассы рассылает чеки разных магазинов с пересекающимися номерами.
        if row.order_seller:
            choices={i:p for i,p in choices.items() if not sellers[i] or sellers[i]=={row.order_seller}}
        if len(choices) != 1:
            continue
        original = next(iter(choices.values()))
        operation['refund_of'] = original['id']
        operation['category'] = original['category']
        if operation['status'] == 'confirmed':
            refunded[original['id']] -= row.amount
            if refunded[original['id']] > original['amount']:
                _review(operation, 'Возвраты уже превышают найденную оплату заказа.')
    if any(row.grouped_orders for row in rows):
        results=_reconcile_totals(groups,results)
    return sorted(results, key=lambda op: (op['date'], op['id']), reverse=True)
