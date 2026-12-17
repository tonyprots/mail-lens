"""Сводка и действия на основе заголовков. Имена личных корреспондентов не собираются."""
from __future__ import annotations
from collections import Counter,defaultdict
from datetime import date
import re
from . import newsletters, health
from .engine import safe_title
from .finance import city, registrar
from .profile import _classify,_ROLE,_stream
from .intake import key

_BULK=re.compile(r'^(?:digest|newsletter|news|letters|mailing|marketing|promo|offers|subscriptions?|editorial)(?:[._+-]|$)',re.I)
_REGULAR={'The Information','Quora','BetaList','Every','The Bell','Product Hunt','Синхронизация','Лабиринт'}
_PROTECT=re.compile('парол|секрет|одноразов|авторизац|доступ к|регистрац|вход в|безопасност|verification|восстанов|(?:^| )код|security|login|password|отписал|ваша заявка|автопродлен|ваш заказ|получили заказ|бронирова|плат[её]ж|чек |оплат|поездк|доставлен|билет|изменение тариф|подписка продлена|receipt|invoice',re.I)
_TRAVEL=re.compile('посадочн|маршрутн.{0,6}квитанц|электронн.{1,5}билет|ваучер|подтвержден.{0,8}брон|забронировал|ваш рейс|travel itinerary|check.in for your flight|booking confirmation',re.I)
_RECEIPT=re.compile(r'(?:^|\.)(?:ofd\.ru|ofd\.yandex\.ru|ofd-ya\.ru|ofd-1\.ru|1-ofd\.ru|ofdata\.ru|ofddata\.ru|ofdplatforma\.ru|ofd-market\.ru|platformaofd\.ru|taxcom\.ru|atol\.(?:ru|online)|ofd\w*\.ru|online-kassa\.ru|cloudpayments\.ru|yookassa\.ru|stripe\.com|robokassa\.\w+)$',re.I)

def protected_subject(subject):
    if newsletters.travel_offer(subject):
        subject=re.sub(r'\b(?:авиа)?билет\w*', '', subject, flags=re.I)
    return bool(_PROTECT.search(subject))


def title_for(domain,default='',hint=''):
    known=_classify(domain,'')
    if known and known[2]!='Другие сервисы':return known[0]
    value=(default or domain).strip()
    if not value:return 'Рассылка'
    if not re.fullmatch(r'[\w.-]+\.[a-zа-я]{2,}',value,re.I):return value
    slug=value.split('.')[0].replace('-',' ').replace('_',' ').strip()
    clean=' '.join((hint or '').split())
    if (re.fullmatch(r'[\w .&-]{2,38}',clean) and not re.search(r'\d{5}|notify|reply|sender|mailer|уведомлен',clean,re.I)
        and slug.replace(' ','').casefold()==re.sub(r'\W','',clean).casefold()):
        return clean
    return slug[:1].upper()+slug[1:] if slug else value

def decorate(data,rows,*,link=False,order_codes=None):
    """На входе уже исключены черновики, корзина и спам. Таблица ссылок живёт только в сеансе."""
    if data['mode']!='general':return data
    from . import shows,billing
    shows.enhance(data,rows)
    billing.enhance(data,rows)
    city.enhance(data,rows,link=link)
    from .orders import attach
    from .ozon import attach_groups,add_tariff
    details=[]
    # Ключи группировки нужны только на время сверки с оригиналами.
    # В словарь сводки не переносим ни номера, ни их хеши.
    attach(data,rows,details=details,link=link,order_codes=order_codes)
    attach_groups(data,details,order_codes=order_codes)
    add_tariff(data,rows)
    profile=data.get('profile',{})
    asof=date.fromisoformat(data['asof'])
    seen=set()
    streams=defaultdict(list)
    stream_titles={}
    safe=Counter()
    trips=Counter()
    aliases={}
    links=dict(data.get('mailLinks',{}))
    protected={i for g in ('events','operations','subscriptions','shopRecords') for e in data[g] for i in e['sources']}
    extra_sources={x['source'] for k in ('taxiRides','cityRides','cityMentions','paymentNotices') for x in data.get(k,[])}
    protected.update(extra_sources)
    for row in rows:
        day=row.get('date','')
        subject=row.get('subject') or ''
        if row.get('medical') or row.get('sent') or not subject or not day or day>data['asof']:continue
        try:age=(asof-date.fromisoformat(day)).days
        except ValueError:continue
        sender=newsletters.address(row.get('sender',''))
        local,_,domain=sender.partition('@')
        if not domain:continue
        if health.is_health(row):continue
        raw=str(row.get('id',''))
        mid=key('mail',raw) if raw else key('content',row.get('sender',''),day,subject,row.get('text',''))
        if mid in seen:continue
        seen.add(mid)
        if link and re.fullmatch('[0-9]{5,23}',raw):links[mid]=raw
        brand=_classify(domain,local)
        if not brand:continue
        kind=_stream(subject,row.get('text') or '')
        if brand[2]=='Другие сервисы' and not kind and not _ROLE.match(local):continue
        hint=row.get('service_label','') if isinstance(row.get('service_label'),str) else ''
        if hint:aliases.setdefault(brand[1],hint)
        title=title_for(brand[1],brand[0],hint)
        if brand[2]=='Поездки' and _TRAVEL.search(subject) and not newsletters.is_promo(subject):
            trips[day[:4],'Билеты и брони']+=1
        if mid in protected or kind=='Служебное' or protected_subject(subject) or _RECEIPT.search(domain):
            safe[sender]+=1
            continue
        if re.match(r'^(?:re|fw|fwd|ответ|пересл)\s*:',subject,re.I):continue
        if kind or _BULK.match(local) or title in _REGULAR:
            clean='Уведомление REG.RU' if registrar.is_reg(domain) else safe_title(subject)
            # Адрес задаёт и группу, и её id. Берём последнее проверенное имя,
            # даже если у более свежего выпуска осталось только поле с адресом.
            if sender not in stream_titles or (hint and day>stream_titles[sender][0]):
                stream_titles[sender]=(day if hint else '',title)
            streams[sender].append((day,mid,clean,kind,age,row.get('is_read')))
    for records in [profile.get('senders',[]),profile.get('services',[]),profile.get('latest_services',[])]:
        for record in records:
            record['title']=title_for(record['domain'],record['title'],aliases.get(record['domain'],''))
    for record in data['subscriptions']+data['operations']:
        name=record['title'].strip()
        if re.fullmatch(r'[\w.-]+\.[a-zа-я]{2,}',name,re.I):
            record['title']=title_for(name,name,aliases.get(name,''))
    for event in data['events']:
        if event.get('provider') and '.' in event['provider']:
            name=event['provider']
            event['provider']=title_for(name,name,aliases.get(name,''))
    data['travelHints']=[dict(year=y,kind=k,count=n) for (y,k),n in sorted(trips.items())]
    records=[]
    for sender,items in streams.items():
        if len(items)<2:continue
        items.sort(reverse=True,key=lambda x:x[0])
        if not any(x[3] for x in items) and len({x[0] for x in items})<3:continue
        if items[0][4]>=365:continue
        title=stream_titles[sender][1]
        domain=sender.partition('@')[2]
        last30=[x for x in items if x[4]<30]
        per_day=Counter(x[4] for x in last30)
        refs=[]
        examples=items[:3]
        # У новых выпусков может ещё не быть ни одного прочитанного экземпляра.
        if link and not any(i[5] is True and i[1] in links for i in examples):
            older=next((i for i in items[3:] if i[5] is True and i[1] in links),None)
            if older:examples.append(older)
        for stamp,mid,subject,_,age,_ in examples:
            refs.append(mid)
            data['sources'].setdefault(mid,dict(subject=subject,domain=domain,date=stamp,body=False))
        records.append(dict(id=key('list',sender),title=title,kind=Counter(i[3] or 'Рассылка' for i in items).most_common(1)[0][0],
            first=items[-1][0],last=items[0][0],count=len(items),protected=safe[sender],sources=refs,
            templates=len({newsletters.template(i[2]) for i in items}) or 1,
            recent=len(last30),previous=sum(30<=i[4]<60 for i in items),
            unread=sum(x[5] is False for x in last30),daily=[per_day[i] for i in range(29,-1,-1)]))
    if records or profile.get('totals'):
        data['lists']=sorted(records,key=lambda r:(r['recent'],r['last']),reverse=True)
        data['coverage']['stream_days']=30
    relevant={s for g in ('events','operations','subscriptions','lists','trips','shopRecords') for item in data[g] for s in item['sources']}
    relevant.update(extra_sources)
    relevant.update(s for order in data.get('ozonOrders',[]) for s in order['sources'])
    relevant.update(u['source'] for order in data.get('ozonOrders',[]) for u in order.get('updates',[]))
    data['sources']={k:v for k,v in data['sources'].items() if k in relevant}
    if link:data['mailLinks']={k:i for k,i in links.items() if k in relevant}
    return data
