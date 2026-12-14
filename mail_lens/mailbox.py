"""Раздельные бюджеты для истории ящика и подробного разбора последних операций."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone
import re
import time

from . import admissions, health, newsletters, shows, memberships, retail, templates
from .engine import report, safe_title
from .finance import city, registrar
from .history import inventory, totals, pages
from .intake import key, InputError
from .profile import MailProfile, _classify, _stream, _ROLE
from .yandex import _READ, _SEARCH, _body, _field, _metadata, _TextUnavailable, YandexError

_TRIP = re.compile(r'электронн[ыо].{0,7}билет|авиабилет|\b(?:train ticket|rail(?:way)? ticket|boarding card|контрольный купон)\b|посадочн|маршрутн.{1,4}квитанц|confirm.{0,8}booking|booking.{0,18}confirm|заброниров|бронировани|бронь|заезд|поезд[акуи]? |рейс|ваучер|регистраци.{1,8}на рейс|flight |boarding pass|e-ticket|поездк[аиу].{0,16}(?:отел|самол|поездом)',re.I)
_SHOW = re.compile(r'билет|ваша экскурсия|ваша прогулка|на сеанс|экскурси.{0,13}(?:подтвержд|оплачен)|пригласительн|ticket|ваш заказ на (?:спектакль|фильм|концерт)',re.I)
_SUB = re.compile(r'подписк|продл[её]ни|продл[её]н[аоы]?\b|renewal|renewed|subscription|membership|auto[ -]?renew|абонемент|сбер[ -]?прайм|пробный период|изменение (?:цены|тариф)|автоплат[её]ж|следующее списание|тарифн|оплата тарифа|автопродлен',re.I)
_MONEY = re.compile(r'чек\b|квитанци|оплачен|возврат|списан[оиа]|получили оплату|оплата (?:прошла|заказа|успешна)|receipt|refund|\binvoices?\b|\bpayment (?:received|successful|succeeded|confirmed)|\b(?:charged|paid)\b|ваш плат[её]ж|оплата услуг|пополн(?:ен|ил)|деньги (?:поступили|зачислены)|зачислен|поступлени[ея] средств|купили фильм|покупка фильма|аренда фильма|\b(?:top[ -]?up|credits? purchase|payment completed|payment processed)\b|'
                    r'\b(?:плат[её]ж (?:успешно )?(?:выполнен|прош[её]л|получен|провед[её]н|заверш[её]н|успешен|принят)|успешный плат[её]ж)\b',re.I)
_DEAL = re.compile(r'подтвержд|оплачен|ваши? билет|ваш заказ|перенос|изменение|возврат|кассовый чек|confirme?d|receipt|автопродлен|завершени|списан|продлен[аоы]',re.I)
_PRIVATE = re.compile(r'(^|\.)(?:mail\.ru|bk\.ru|inbox\.ru|list\.ru|gmail\.com|yahoo\.com|icloud\.com|outlook\.com|hotmail\.com|proton\.me|rambler\.ru)$',re.I)


_ITINERARY = re.compile(r'itinerary|reservation (?:is )?(?:confirmed|confirmation|cancel[el]ed)|your (?:reservation|journey|stay|booking)|'
    r'flight reservation|boarding pass|бронь подтверждена|посадочный талон|маршрут(?:ная)?[ -]квитанция|электронный билет|'
    r'check[ -]?in (?:is )?open|electronic ticket|e[ -]?ticket|booking reference|bus ticket|train ticket|rail(?:way)? ticket|train booking|ticket issued|rail itinerary|hotel voucher|hotel confirmation|'
    r'buchungsbestätigung|bestätigung ihrer buchung|réservation confirmée|conferma (?:della )?prenotazione|'
    r'your (?:sncb purchase|travel documents|rail journey)|purchase confirmation|boarding card|'
    r'online check[ -]?in successful|check[ -]?in confirmation|успешная регистрация|покупка проездных документов|информация о заказе|'
    r'подтверждени[ея] (?:заказа|брони)|контрольный купон|проездной документ|ваш маршрут|билет на автобус',re.I)
_PURCHASE = re.compile(r'\b(?:заказ\w*|order|доставк[аиу]|посылк[аиу])\b',re.I)
_RESERVATION = re.compile(r'(?:your\s+)?(?:(?:hotel|room)\s+)?reservation\s+'
                          r'(?:confirmation|(?:(?:is|has\s+been)\s+)?confirmed)[.!]?',re.I)


def category(item):
    address=templates.safe_header(item)
    return _category(item,address) if address else ''


def _category(item,address):
    local,domain=address
    subject=item.get('subject') or ''
    if _PRIVATE.search(domain) and not (domain=='kassa.rambler.ru' and shows.priority(item)>=3):
        return ''
    if health.is_health(item):
        return ''
    if registrar.is_reg(domain):
        return 'subs' if registrar.candidate(subject) else ('money' if _MONEY.search(subject) else '')
    if registrar.receipt_candidate(domain,subject):
        return 'subs'
    if re.search(r'(?:^|\.)(?:money\.yandex\.ru|yoomoney\.ru)$',domain) and re.match(r'^вы (?:успешно )?заплатили\b',subject,re.I):
        return 'money'
    if retail.receipt_shop(domain,subject):
        return 'money'
    if city.pass_notice(domain,subject):
        return 'subs'
    if city.candidate(domain,subject):
        return 'money'
    brand=_classify(domain,local)
    if not brand:
        return ''
    if newsletters.is_promo(subject) and not _DEAL.search(subject):
        return ''
    if admissions.TICKET.search(subject) and admissions.OFFER.search(subject) and not _DEAL.search(subject):
        return ''
    if brand[2]=='Другие сервисы' and not _ROLE.match(local):
        return 'film' if shows.priority(item)>=3 else ''
    if _SUB.search(subject) or memberships.candidate(subject) or memberships.plan_header(domain,subject):
        return 'subs'
    if shows.priority(item)>=3:
        return 'film'
    if brand[2]=='Поездки' and _ITINERARY.search(subject):
        return 'trips'
    # Тема не доказывает проживание. У неизвестного отправителя проверяем только письма службы бронирования.
    if brand[2]=='Другие сервисы' and local=='booking' and _RESERVATION.fullmatch(subject.strip()):
        return 'trips'
    if brand[2] in ('Покупки','Еда') and _PURCHASE.search(subject):
        return 'money'
    if _SHOW.search(subject) and (brand[2]=='Досуг' or re.search('кино|сеанс|экскурс|спектакл|театр|концерт|выставк',subject,re.I)):
        return 'film'
    if _TRIP.search(subject) or (brand[2]=='Поездки' and _SHOW.search(subject)):
        return 'trips'
    if _SHOW.search(subject):
        return 'film'
    if _MONEY.search(subject) or admissions.PAYMENT.search(subject):
        return 'money'
    return ''


def shortlist(rows, max_bodies, *, focus=None):
    """По одному письму каждой маски внутри раздела, затем следующие операции."""
    if max_bodies<=0: return []
    candidates=[(row,kind) for row in rows if row.get('is_read') is True and (kind:=category(row))]
    return _rank(candidates,max_bodies,focus)


def _rank(candidates,max_bodies,focus):
    queues=defaultdict(list)
    already=Counter()
    for row,kind in sorted(candidates,key=lambda pair:pair[0]['date'],reverse=True):
        domain=newsletters.address(row['sender']).partition('@')[2]
        bucket=focus.get(row['id']) if focus and kind=='money' else None
        signature=(kind,bucket,templates._signature(domain,templates.normalize(row['subject'])))
        # У разных магазинов может быть одна и та же тема чека от посредника.
        important=_DEAL.search(row['subject']) or kind=='subs' and memberships.plan_header(domain,row['subject'])
        penalty=(already[signature],not bucket,not important)
        already[signature]+=1
        queues[kind].append((penalty,row))
    ranked={kind:deque(row for _,row in sorted(entries,key=lambda pair:pair[0]))
            for kind,entries in queues.items()}
    plan=[]
    while len(plan)<max_bodies and any(ranked.values()):
        for kind in ('trips','film','subs','money','trips','film','subs','money','money'):
            if ranked.get(kind) and len(plan)<max_bodies:
                plan.append(ranked[kind].popleft())
    return plan


_FOCUS = ('Яндекс Лавка','входной билет','дата посещения','museum admission','theme park ticket','billet d’entrée','Яндекс.Лавка','ВкусВилл','Wildberries','РВБ','Перекрёсток','Умный ритейл','М.Видео','Ozon',
          'Авито','SimpleWine','Симпл','Лента','Мир Кубиков','Икстрим','Подписные издания','585 GOLD','585 Золотой',
          'PiterGSM','аренда велосипеда','аренда самоката','электросамокат','электровелосипед','Whoosh','Юрент',
          'Ситидрайв','Яндекс Драйв','Делимобиль','BelkaCar','Яндекс Еда',
          'Яндекс Директ','Яндекс Плюс','Киноклуб','Telemetr','Битрикс24','МТС Линк','Кинопоиск','покупка фильма')


def _focus(api, rows, limit, today, stats, progress=None, pause=None):
    """Поиск только расставляет приоритеты. Совпадение не доказывает покупку."""
    if limit<12 or _SEARCH not in getattr(api,'_tools',{}):return {}
    def eligible(row):
        if row.get('is_read') is not True or row.get('sent') or row.get('medical'):return False
        domain=newsletters.address(row.get('sender','')).partition('@')[2]
        return (retail._SHARED.search(domain) or retail._CASHBOX.search(domain)) and category(row)=='money'
    allowed={r['id']:r['date'] for r in rows if eligible(r)}
    if len(allowed)<limit//3:return {}
    result={}
    try:
        schema=api._schema(_SEARCH)
        if not {'body_query','start','end','limit'}<=schema.fields.keys():return {}
        size=min(100,schema.spec('limit').get('maximum',50))
        start=min(allowed.values())
        stats['priority_searches']=0
        for term in _FOCUS:
            if progress:
                progress(stats.copy())
            params=schema.arguments(body_query=term,start=start,end=today,limit=size)
            stats['priority_searches']+=1
            batch=_field(api._call(_SEARCH,params),'items','messages',default=[])
            if not isinstance(batch,list):break
            for record in batch[:size]:
                row=_metadata(record)
                if row and row.get('date') and allowed.get(row.get('id'))==row['date']:
                    result.setdefault(row['id'],term)
            if len(result)==len(allowed):break
            (pause or time.sleep)(.65)
    except YandexError:
        stats['priority_stopped']=True
    stats['priority_candidates']=len(result)
    return result


def read_selected(api, plan, progress=None, *, opt_out=None):
    """Работаем только с локальными кандидатами, для которых метаданные подтверждают прочтение."""
    stats={'body_requests':0,'read_errors':0,'bodies':0,'reading_stopped':False}
    if not plan:
        return stats
    schema=api._schema(_READ)
    guard={k:v for k,v in (('mark',False),('peek',True)) if k in schema.fields}
    streak=0
    for item in plan:
        if item.get('is_read') is not True or not category(item):
            continue
        if progress: progress(stats.copy())
        stats['body_requests']+=1
        try:
            raw=api._call(_READ,schema.arguments(message=item['id'],**guard))
            body=_body(raw,item['id'],item=item)
        except _TextUnavailable:
            stats['read_errors']+=1
            streak+=1
            if streak==3:
                stats['reading_stopped']=True
                break
            continue
        streak=0
        if health.is_health({'text':body}):
            item.pop('ozon_ref',None)
            item.pop('_air_segments',None)
            item.pop('_schema_org',None)
            item.pop('_fiscal_qr',None)
            item.update(subject='',sender='',medical=True)
            continue
        item['text']=templates._BOOKING_PIN.sub('…',body)
        stats['bodies']+=bool(body)
        if opt_out is not None:
            from .unsubscribe import remember
            remember(opt_out,item,raw)
    return stats


def unique(rows):
    seen=set()
    for row in rows:
        mid=row.get('id')
        if not mid or mid in seen: continue
        seen.add(mid)
        yield row


def detailed(rows, today, stats):
    """В расходы за прошлые годы не подмешиваем выборочно прочитанные старые чеки."""
    chosen=[r for r in rows if r.get('text') or category(r)]
    return _detail_report(chosen,today,stats)


def _detail_report(chosen,today,stats):
    chosen=sorted(chosen,key=lambda r:(bool(r.get('text')),r['date']),reverse=True)
    stats=dict(stats, detail_candidates=len(chosen),detail_limited=len(chosen)>5000)
    return report(chosen[:5000],today=today,coverage=stats)


def assemble(rows, today, analysis, snapshot, complete, *, earliest='', include_lists=True):
    """История всех заголовков и подробные свидетельства остаются разными срезами."""
    stats=MailProfile(today=today)
    examples={}
    groups=defaultdict(list)
    service=Counter()
    for row in rows:
        sent=row.get('sent',False)
        stats.add(row,sent=sent)
        if sent or not include_lists:
            continue
        sender=newsletters.address(row.get('sender',''))
        subject=row.get('subject','')
        if not sender or not subject or row.get('medical') or health.is_health(row) or not templates.safe_header(row):
            continue
        kind=_stream(subject,row.get('text',''))
        if not kind: continue
        if kind=='Служебное':
            service[sender]+=1
            continue
        name,_,domain=sender.partition('@')
        brand=_classify(domain,name)
        if not brand:
            continue
        groups[sender,kind,brand[0]].append(row)
    summary=stats.result(directory_limit=10000)
    for field,counter in (('received','incoming'),('sent','outgoing')):
        if snapshot.get(counter) is not None and summary[field]!=snapshot[counter]:
            complete=False
    summary.update(totals=snapshot,complete=complete,earliest=earliest)
    output=dict(analysis,profile=summary)
    if not include_lists:
        return output
    sources=dict(output['sources'])
    now=datetime.fromisoformat(today).date()
    records=[]
    for (sender,kind,title),items in groups.items():
        if len(items)<2:continue
        items.sort(key=lambda i:i['date'],reverse=True)
        refs=[]
        for item in (items[0],items[-1]):
            mid=key('mail',item['id'])
            if mid in refs:continue
            refs.append(mid)
            examples[mid]=dict(date=item['date'],domain=sender.partition('@')[2],
                               subject=safe_title(item['subject']),body=bool(item.get('text')))
        ages=[(now-datetime.fromisoformat(r['date']).date()).days for r in items]
        records.append(dict(recent=sum(0<=a<90 for a in ages),previous=sum(90<=a<180 for a in ages),id=key('list',sender,kind),title=title,kind=kind,count=len(items),
                protected=service[sender],templates=len({newsletters.template(r['subject']) for r in items}),
                first=items[-1]['date'],last=items[0]['date'],sources=refs))
    records.sort(key=lambda r:(r['last'],r['count']),reverse=True)
    for r in records:
        for mid in r['sources']:
            sources.setdefault(mid,examples[mid])
    output.update(lists=records,sources=sources)
    return output


def scan(api, *, today=None, max_bodies=0, progress=None, link=False, unsubscribe=True,
         template_counts=None, pause=None) -> dict:
    if type(max_bodies)!=int or not 0<=max_bodies<=500:
        raise InputError('Укажите лимит от 0 до 500 текстов.')
    today=today or datetime.now(timezone(timedelta(hours=3))).date().isoformat()
    pause = pause or time.sleep
    folders=inventory(api)
    snapshot=totals(folders)
    count=sum(f['count'] or 0 for f in folders)
    coverage=dict(examined=0,pages=0,partial=False,total=count,body_max=max_bodies)
    rows=[]
    interrupted=False
    try:
        for folder in folders:
            if progress: progress(coverage.copy())
            seen=set()
            for batch,more,partial in pages(api,folder,today):
                coverage['pages']+=1
                coverage['examined']+=len(batch)
                new=set(row['id'] for row in batch)-seen
                if not new and more:
                    coverage['partial']=True
                    break
                seen.update(new)
                rows.extend(batch)
                coverage['partial']|=partial
                if progress: progress(coverage.copy())
                if coverage['pages']>=5000:
                    coverage['partial']=True
                    break
                if more:pause(.65)
            if coverage['pages']>=5000:break
    except YandexError:
        if not rows:raise
        coverage.update(partial=True,interrupted=True)
        interrupted=True
    rows=[templates.redact_booking(row) for row in unique(rows)]
    coverage['partial'] |= bool(count and count!=len(rows))
    reserve=min(max_bodies//5,60) if link and unsubscribe else 0
    budget=max_bodies-reserve
    # Одна классификация для отбора и разбора. Перед самим чтением read_selected
    # независимо проверит доступность заголовка и статус прочтения.
    eligible=[]
    candidates=[]
    for row in rows:
        address=templates.safe_header(row)
        if not address:continue
        eligible.append(row)
        if kind:=_category(row,address):
            candidates.append((row,kind))
    opt_out={} if reserve else None
    def notify(details):
        coverage.update(details)
        if progress: progress(coverage.copy())
        pause(.65)
    if not interrupted:
        readable=[(r,k) for r,k in candidates if r.get('is_read') is True] if budget else []
        focus={}
        if len(readable)>budget:
            focus=_focus(api,(r for r,k in readable if k=='money'),budget,today,coverage,progress,pause)
        plan=_rank(readable,budget,focus)
        try:
            coverage.update(read_selected(api,plan,notify,opt_out=opt_out))
        except YandexError:
            coverage.update(partial=True,reading_stopped=True)
    if progress: progress(coverage.copy())
    # Вторая стадия уточняет суммы по заголовкам, в том числе без загруженного текста.
    # Обе стадии получают одну выборку. Общая статистика по-прежнему учитывает весь ящик.
    # Текст мог выявить медицинское письмо, даже если тема была нейтральной.
    eligible=[r for r in eligible if not r.get('medical')]
    analysis=_detail_report([r for r,_ in candidates if not r.get('medical')],today,coverage)
    from .insights import decorate
    # Итоговые рассылки строит decorate с учётом платежей, броней и заказов.
    answer=assemble(rows,today,analysis,snapshot,not coverage['partial'],include_lists=False)
    decorate(answer,eligible,link=link)
    if reserve and not interrupted and not coverage.get('reading_stopped'):
        from .unsubscribe import enrich
        enrich(api,eligible,answer,min(reserve,max_bodies-coverage.get('body_requests',0)),notify,known=opt_out)
    if template_counts is not None:
        template_counts.extend(templates.audit(rows,answer))
    return answer

