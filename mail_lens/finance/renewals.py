"""История подтверждений одной подписки из отобранных источников."""
from collections import defaultdict
from datetime import date

from ..intake import key
from .subscriptions import _estimate, _guess_cycle


def history(records):
    """Письмо провайдера и квитанция одного тарифа в один день — одно продление.

    Источники с разными расценками не доказывают новую цену. Если явного
    приоритета нет, сохраняем дату и оставляем сумму для сверки.
    """
    days=defaultdict(list)
    for r in records:
        if r.get('confirmed') and not any(r.get(k) for k in ('offer','failed','cancelled','reminder')):
            days[r['date']].append(r)
    result=[]
    for day,items in sorted(days.items()):
        def rank(r):
            return (bool(r.get('manual')),bool(r.get('amount')),bool(r.get('fiscal')),bool(r.get('direct')))
        best=max(items,key=rank)
        amounts={(r.get('amount'),r.get('currency')) for r in items if rank(r)==rank(best)}
        amount=best.get('amount') if len(amounts)==1 else None
        row=dict(source=best['source'],date=day,amount=amount,currency=best['currency'] if amount else '')
        for field in ('manual','review'):
            if best.get(field):row[field]=True
        result.append(row)
    return result


def plan(service,records,asof,*,label='',cycle='',previous=None):
    """Историческую подписку без нового подтверждения не продлеваем автоматически."""
    valid=[r for r in records if r['date']<=asof]
    timeline=history(valid)
    if not timeline:return None
    ids={r['source'] for r in timeline}
    facts=[r for r in valid if r['source'] in ids]
    latest=timeline[-1]
    dates=[date.fromisoformat(r['date']) for r in timeline]
    age=(date.fromisoformat(asof)-dates[-1]).days
    if not cycle:cycle=_guess_cycle(dates)
    prev=previous or {}
    expiry=max((r.get('access_until','') for r in facts if r['date']==latest['date']),default='')
    upcoming=max((r.get('next_date','') for r in facts if r['date']==latest['date']),default='')
    if upcoming<=latest['date'] or upcoming<asof:upcoming=''
    estimate=False
    if not upcoming and prev.get('next_date','')>=asof and prev['next_date']>latest['date']:
        upcoming=prev['next_date']
        estimate=prev.get('next_estimated',False)
    if not upcoming and not expiry and cycle and any(
            r.get('auto_renew') and r.get('confirmed') and r['date']==latest['date'] for r in facts):
        prediction=_estimate(dates[-1],cycle)
        if prediction>=asof:
            upcoming,estimate=prediction,True
    stale=age>{'week':10,'month':42,'quarter':100,'halfyear':190,'year':367}.get(cycle,75)
    archived=bool(not upcoming and (expiry<asof if expiry else stale))
    reason='Продление подтверждено. Дату следующего списания определить не удалось.'
    if archived:reason='Сохранились прошлые подтверждения. Новых продлений по этому тарифу не найдено.'
    elif upcoming:reason='Прогноз по сроку подписки и дате продления.' if estimate else 'Следующую дату указал сервис.'
    elif expiry>=asof:reason='Срок действия указан в письме. Дата следующего платежа неизвестна.'
    sources=list(dict.fromkeys(r['source'] for r in reversed(timeline)))
    return dict(id=prev.get('id') or key('renewal-plan',service,label,cycle),
            title=service,plan_name=label,status='active' if upcoming else 'possible',
            amount=latest['amount'],currency=latest['currency'],previous_amount=None,
            history_only=archived,cycle=cycle,next_date=upcoming,next_estimated=estimate,
            access_until=expiry,cancel_by='',price_from='',possible_duplicate=False,
            sources=sources,renewal_sources=sources,renewals=timeline,
            confirmations=[r['date'] for r in timeline[-4:]],reason=reason or '',
            action='Сверьте условия продления в личном кабинете сервиса.')


def receipt_description(text):
    """Название услуги по строке товара, без ФИО, адресов и номеров документов."""
    import re
    value=' '.join(text.casefold().replace('ё','е').split())
    # В заголовок попадают только тип тарифа и товар из словаря.
    product=re.search(r'\b(?:(базов|оптимальн|подарочн)\w* )?подписк\w* на (чай|кофе|книги|цветы)\b',value)
    if product:
        plan={'базов':'Базовая','оптимальн':'Оптимальная','подарочн':'Подарочная'}.get(product[1])
        return (plan+' подписка' if plan else 'Подписка')+' на '+product[2]
    if re.search(r'\bсбер[ -]?прайм\b',value):return 'СберПрайм'
    if re.search(r'\bподписк\w* (?:на )?epic\+',value):return 'Подписка Epic+'
    return ''


def receipt_total(text):
    """В табличных фискальных чеках валюта бывает только в заголовке столбца."""
    import re
    from .receipts import fiscal_labels
    value='\n'.join(' '.join(t.split()) for t in text.splitlines() if t.strip())
    if not re.search(r'сумма,?\s*(?:₽|руб\.?)',value,re.I):
        # Когда знака валюты нет, сверяем российские реквизиты кассы и состав оплаты.
        value=fiscal_labels(value)
        if not (re.search(r'\bфн\s*[:№#-]?\s*\d{6,20}\b',value,re.I)
                and re.search(r'\bф(?:д|пд?)\s*[:№#-]?\s*\d+\b',value,re.I)
                and not re.search(r'[$€₸£]|د\. ?إ|\b(?:usd|eur|kzt|byn|aed|gbp)\b',value,re.I)):return None
        parts=re.findall(r'(?im)^(итого?|(?:без)?наличн(?:ыми|ые)|электронными)\s*[:=]?\s*(\d{1,9})(?:[.,](\d\d))?$',value)
        amounts={re.sub(r'о$|ыми$|ые$','',label.casefold().replace('электронными','безналичными')):
                 int(a)*100+int(b or 0) for label,a,b in parts}
        total=amounts.get('итог')
        if (total and len(parts)==len(amounts) and 'безналичн' in amounts and
                total==amounts.get('наличн',0)+amounts['безналичн']):
            return total
        return None
    amounts={int(a.replace(' ',''))*100+int(b) for a,b in re.findall(
        r'(?im)^итого\s*[:=]?\s*([\d ]+)[.,](\d\d)\s*(?:₽|руб\.?)?$',value)}
    if len(amounts)!=1:return None
    amount=amounts.pop()
    return amount if 0<amount<=100_000_000_000 else None
