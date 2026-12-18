"""Раздельные бюджеты для истории ящика и подробного разбора последних операций."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import chain
import re
import time

from . import admissions, health, newsletters, orders, shows, memberships, retail, templates, unread
from .engine import report, safe_title
from .finance import city, registrar
from .completion import pause_reason
from .history import inventory, totals, pages, MissingContinuation
from .intake import key, InputError
from .profile import MailProfile, _classify, _stream, _ROLE
from .yandex import (_READ, _SEARCH, _body, _field, _metadata, _TextUnavailable, _MessageFormat, _AmbiguousItems,
                     failure_code, record_schema_stage, _retry_read, TemporaryError, YandexError)

_TRIP = re.compile(r'электронн[ыо].{0,7}билет|авиабилет|\b(?:train tickets?|rail(?:way)? tickets?|boarding cards?|контрольный купон)\b|посадочн|маршрутн.{1,4}квитанц|confirm.{0,8}booking|booking.{0,18}confirm|заброниров|бронировани|бронь|заезд|поезд[акуи]? |рейс|ваучер|регистраци.{1,8}на рейс|flight |boarding pass|e-ticket|поездк[аиу].{0,16}(?:отел|самол|поездом)',re.I)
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
_PURCHASE = re.compile(r'\b(?:заказ\w*|order|доставк[аиу]|посылк[аиу]|отправлени[еяю]|накладн[а-яё]+|'
                       r'shipment|parcel)\b',re.I)
_PAYMENT_NOTICE = re.compile(r'\b(?:сч[её]т (?:на|для) оплат[уы]|выставлен сч[её]т|подтверждение (?:оплаты|плат[её]жа)|'
                             r'вы оплатили|оплата (?:получена|подтверждена)|фискальный документ|кассовый приход)\b',re.I)
_RESERVATION = re.compile(r'(?:your\s+)?(?:(?:hotel|room)\s+)?reservation\s+'
                          r'(?:confirmation|(?:(?:is|has\s+been)\s+)?confirmed)[.!]?',re.I)
_CHANGE = re.compile(r'\b(?:отмен[аеуы]|отмен[её]н[аоы]?|аннулирован(?:и[еяю]|[аоы]?)|'
                     r'вынужденный возврат|возврат билет\w*|перенос|изменение (?:времени|даты|маршрута|расписания)|'
                     r'cancel(?:l?ed|lation)|rescheduled)\b',re.I)
_TERMS = re.compile(r'\b(?:(?:бесплатн\w*|услови[яй]|правила|порядок|срок\w*|возможн\w*) (?:для )?отмен[аы]|'
                    r'как отменить|(?:free|flexible) cancellation|cancellation (?:policy|terms)|how to cancel)\b',re.I)
_NOTICE = re.compile(r'\b(?:путешестви\w*|маршрут\w*|проживани\w*|заказ\w*|перел[её]т\w*|'
                     r'поездк\w*|отел\w*|вынужденный возврат|reservation|booking|flight|journey)\b|'
                     r'^(?:(?:оповещение|уведомление|сообщение) об )?(?:отмен[ае]|аннулировани[еи]|'
                     r'cancellation(?: notice)?)(?:[.!]|$)',re.I)
_TRAVEL_PROOF = re.compile(r'\bподтверждени[ея] (?:проживания|поездки|маршрута)|'
                           r'\b(?:ваш[аи]? )?билет(?:ы)? во вложении\b',re.I)
_SEAT_CONFIRMATION = re.compile(r'(?:ваши\s+)?места\s+подтверждены[.!]?',re.I)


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
    if newsletters.travel_offer(subject):
        return ''
    if re.match(r'^(?:ржд|rzd)\s*[:.]',subject,re.I) and re.search(r'\d\d:\d\d',subject):
        from .life.providers import service
        if service(domain)[0]=='rzd.ru':return 'trips'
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
    change=_CHANGE.search(subject) and not _TERMS.search(subject)
    if newsletters.is_promo(subject) and not _DEAL.search(subject):
        return ''
    if admissions.TICKET.search(subject) and admissions.OFFER.search(subject) and not _DEAL.search(subject):
        return ''
    # Справочник даёт имя сервиса, но не ограничивает набор подтверждений.
    if brand[2]=='Другие сервисы':
        if city.new_candidate(item):return 'money'
        if orders.new_candidate(item):
            # Статус с номером уже попадёт в orders.attach по заголовку.
            # Оставляем бюджет для неполных подтверждений и сведений об оплате.
            if not _MONEY.search(subject) and orders.order_fact(item):return ''
            return 'money'
    if brand[2]=='Другие сервисы' and not _ROLE.match(local):
        return 'film' if shows.priority(item)>=3 else ''
    if _SUB.search(subject) or memberships.candidate(subject) or memberships.plan_header(domain,subject):
        return 'subs'
    if shows.priority(item)>=3:
        return 'film'
    if _SEAT_CONFIRMATION.fullmatch(subject.strip()):
        from .life.providers import service
        provider,mode=service(domain)
        if provider=='trip.com' or mode=='flight':return 'trips'
    if brand[2]=='Поездки' and (change and _NOTICE.search(subject) or _ITINERARY.search(subject) or _TRAVEL_PROOF.search(subject)):
        return 'trips'
    if brand[2]=='Досуг' and change and re.search(r'заказ|билет|сеанс|мероприяти|концерт|спектакл|ticket',subject,re.I):
        return 'film'
    # Тема не доказывает проживание. У неизвестного отправителя проверяем только письма службы бронирования.
    if brand[2]=='Другие сервисы' and local=='booking' and _RESERVATION.fullmatch(subject.strip()):
        return 'trips'
    if brand[2] in ('Покупки','Еда') and (_PURCHASE.search(subject) or orders._PURCHASE_CONFIRMATION.match(subject)):
        return 'money'
    if _SHOW.search(subject) and (brand[2]=='Досуг' or re.search('кино|сеанс|экскурс|спектакл|театр|концерт|выставк',subject,re.I)):
        return 'film'
    if _TRIP.search(subject) or (brand[2]=='Поездки' and _SHOW.search(subject)):
        return 'trips'
    if _SHOW.search(subject):
        return 'film'
    if _MONEY.search(subject) or _PAYMENT_NOTICE.search(subject) or admissions.PAYMENT.search(subject):
        return 'money'
    return ''


def shortlist(rows, max_bodies, *, focus=None):
    """По одному письму каждой маски внутри раздела, затем следующие операции."""
    if max_bodies is not None and max_bodies<=0: return []
    candidates=[(row,kind) for row in rows if row.get('is_read') is True and (kind:=category(row))]
    return _rank(candidates,max_bodies,focus)


def _priority_updates(candidates):
    """Проверяем отмену и подтверждение раньше других писем. Связь устанавливает разбор текста."""
    from .life import international
    from .life.providers import service
    from .life.read import order_references
    def provider(row):
        return service(newsletters.address(row['sender']).partition('@')[2])[0]
    def references(row):
        subject=row['subject']
        return set(order_references(subject)) | ({ref} if (ref:=international.reference(subject)) else set())
    updates=defaultdict(set)
    priority={}
    for row,kind in candidates:
        if kind in ('trips','film') and _CHANGE.search(row['subject']) and not _TERMS.search(row['subject']):
            updates[provider(row)].update(references(row))
            priority[row['id']]=0
    if not priority:return priority
    fallback={}
    for row,kind in candidates:
        if kind not in ('trips','film') or row['id'] in priority:continue
        host=provider(row)
        if host not in updates:continue
        refs=references(row)
        if updates[host] & refs:
            priority[row['id']]=1
        elif not updates[host] or not refs:
            if host not in fallback or row['date']>fallback[host]['date']:
                fallback[host]=row
    for row in fallback.values():
        priority[row['id']]=2
    return priority


def _rank(candidates,max_bodies,focus,*,priority=None):
    full=max_bodies is None
    if full:max_bodies=len(candidates)
    if priority is None:priority=_priority_updates(candidates)
    urgent=[row for row,_ in candidates if row['id'] in priority]
    urgent.sort(key=lambda row:row['date'],reverse=True)
    urgent.sort(key=lambda row:priority[row['id']])
    if len(urgent)>=max_bodies:return urgent[:max_bodies]
    queues=defaultdict(list)
    already=Counter()
    sampled=set()
    for row,kind in sorted(candidates,key=lambda pair:pair[0]['date'],reverse=True):
        if row['id'] in priority:continue
        # При полном сборе свежие билеты одного формата не должны ждать,
        # пока будут прочитаны все редкие шаблоны за прошлые годы.
        if full and kind in ('trips','film'):
            queues[kind].append(((),row))
            continue
        domain=newsletters.address(row['sender']).partition('@')[2]
        # У поездок часто одна тема за много лет. Для прямых отчётов
        # перевозчика выделяем один из трёх запросов очереди платежей.
        if full and kind=='money' and not retail._CASHBOX.search(domain) and city.candidate(domain,row['subject']):
            queues['rides'].append(((),row))
            continue
        bucket=focus.get(row['id']) if focus and kind=='money' else None
        signature=(kind,bucket,templates._signature(domain,templates.normalize(row['subject'])))
        # У разных магазинов может быть одна и та же тема чека от посредника.
        important=_DEAL.search(row['subject']) or kind=='subs' and memberships.plan_header(domain,row['subject'])
        # У нового проката или магазина нет собственного запроса в _FOCUS.
        # Дадим каждому из двух видов писем один шанс в той же очереди.
        first=False
        if kind=='money' and not already[signature] and not bucket:
            if 'ride' not in sampled and city.new_candidate(row):
                sampled.add('ride')
                first=True
            elif 'order' not in sampled and not _MONEY.search(row['subject']) and orders.new_candidate(row):
                sampled.add('order')
                first=True
        penalty=(already[signature],not first,not bucket,not important)
        already[signature]+=1
        queues[kind].append((penalty,row))
    ranked={kind:deque(row for _,row in sorted(entries,key=lambda pair:pair[0]))
            for kind,entries in queues.items()}
    plan=urgent
    while len(plan)<max_bodies and any(ranked.values()):
        for kind in ('trips','film','subs','money','trips','film','subs','money','rides'):
            if kind in ('money','rides') and not ranked.get(kind):
                kind='rides' if kind=='money' else 'money'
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
    except YandexError as error:
        if failure_code(error) in ('rate_limited','access_denied','certificate_failed'):raise
        stats['priority_stopped']=True
    stats['priority_candidates']=len(result)
    return result


def _include_attachments(api,item,raw,checkpoint,opt_out,meta=None):
    from .attachments import attach_available
    try:
        attach_available(item,raw,api=api,meta=meta)
    except (YandexError,KeyboardInterrupt):
        # При обрыве запроса метаданных сохраняем уже проверенный текст.
        # Продолжение запросит только сведения о вложении.
        item['_attachment_missing']=True
        if checkpoint and not item.get('_body_unavailable'):
            checkpoint.record(item,opt_out)
        raise


def read_selected(api, plan, progress=None, *, opt_out=None, checkpoint=None,
                  full=False, stats=None, attachments=True):
    """Непрочитанные допускаем только при полном сборе с проверкой состояния."""
    if stats is None:stats={}
    stats.update(body_requests=0,read_errors=stats.get('read_errors',0),bodies=stats.get('bodies',0),
                 body_processed=stats.get('resumed',0),reading_stopped=False)
    if not plan:
        return stats
    schema=api._schema(_READ)
    guard={k:v for k,v in (('mark',False),('peek',True)) if k in schema.fields}
    streak=0
    format_streak=0
    # В полном сборе одиночное письмо после коротких повторов оставляем
    # на конец плана. Повторно отложить его нельзя.
    deferred=[]
    last_failure=None
    for index,item in enumerate(chain(plan,deferred)):
        if not (kind:=category(item)):
            continue
        guarded = item.get('is_read') is not True
        if guarded and not (full and unread.allowed(api, item)):
            continue
        if guarded and stats.get('unread_stopped'):
            stats['unread_skipped'] = stats.get('unread_skipped',0)+1
            stats['body_processed']+=1
            continue
        if progress: progress(stats.copy())
        raw=None
        meta=None
        with_files=full and attachments and kind in ('film','trips')
        try:
            args=schema.arguments(message=item['id'],**guard)
            if guarded:
                raw,meta=unread.fetch(api,item,args,stats)
                if meta is None:
                    stats['body_processed']+=1
                    continue
            else:
                stats['body_requests']+=1
                if last_failure is None and isinstance(api,_Retry):
                    raw=api.read_or_defer(args)
                else:
                    raw=api._call(_READ,args)
            body=_body(raw,item['id'],item=item)
        except TemporaryError:
            # Два разных письма подряд указывают на общий сбой связи.
            if not full or (last_failure is not None and last_failure is not item):
                raise
            last_failure=item
            if index<len(plan) and not (guarded and stats.get('unread_stopped')):
                deferred.append(item)
                continue
            if guarded:
                stats['unread_skipped']=stats.get('unread_skipped',0)+1
            # Не запрашиваем это письмо ещё раз при проверке рассылок.
            item['_body_rejected']=True
            stats['connection_skipped']=stats.get('connection_skipped',0)+1
            stats['read_errors']+=1
            stats['body_processed']+=1
            continue
        except (_MessageFormat, _AmbiguousItems) as error:
            last_failure=None
            # Изолируем только непонятное содержимое одного ответа.
            # Нарушение протокола или несовпадение ID останавливает проход.
            if not full:
                raise
            if isinstance(error, _AmbiguousItems):
                error.check_status(not guarded)
            item['_body_rejected']=True
            record_schema_stage(stats,error)
            stats['schema_skipped']=stats.get('schema_skipped',0)+1
            stats['read_errors']+=1
            stats['body_processed']+=1
            format_streak+=1
            if format_streak>=3:
                stats.update(reading_stopped=True,schema_failed=True)
                break
            continue
        except _TextUnavailable:
            last_failure=None
            format_streak=0
            stats['read_errors']+=1
            stats['body_processed']+=1
            if with_files and (raw is not None or item.get('attachment')):
                item['_body_unavailable']=True
                _include_attachments(api,item,raw,checkpoint,opt_out,meta)
                if checkpoint and item.get('_attachment_texts'):checkpoint.record(item,opt_out)
            streak+=1
            if not full and streak==3:
                stats['reading_stopped']=True
                break
            continue
        last_failure=None
        streak=format_streak=0
        stats['body_processed']+=1
        if health.is_health({'text':body}):
            item.pop('ozon_ref',None)
            item.pop('_air_segments',None)
            item.pop('_schema_org',None)
            item.pop('_fiscal_qr',None)
            item.update(subject='',sender='',medical=True)
            continue
        item.pop('_body_unavailable',None)
        item['text']=templates._BOOKING_PIN.sub('…',body)
        stats['bodies']+=bool(body)
        if opt_out is not None and not guarded:
            from .unsubscribe import remember
            remember(opt_out,item,raw)
        if with_files:
            _include_attachments(api,item,raw,checkpoint,opt_out,meta)
        if checkpoint:checkpoint.record(item,opt_out)
    return stats


def unique(rows, *, seen=None):
    if seen is None:seen=set()
    for row in rows:
        mid=row.get('id')
        if not mid or mid in seen: continue
        seen.add(mid)
        yield row


def _select_headers(batch,eligible,candidates):
    """Фильтруем только локальные заголовки. Доступ к Почте остаётся у основного потока."""
    for row in batch:
        address=templates.safe_header(row)
        if not address:continue
        eligible.append(row)
        if kind:=_category(row,address):
            candidates.append((row,kind))


def detailed(rows, today, stats):
    """В расходы за прошлые годы не подмешиваем выборочно прочитанные старые чеки."""
    chosen=[r for r in rows if r.get('text') or category(r)]
    return _detail_report(chosen,today,stats)


def _detail_report(chosen,today,stats):
    stats=dict(stats,detail_candidates=len(chosen),detail_limited=False)
    return report(chosen,today=today,coverage=stats)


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


class _Retry:
    """Один канал к Почте. Ожидание ответа уже входит в интервал между запросами."""
    def __init__(self,api,pause):
        self.api=api
        self.pause=pause
        self.next_call=0.
        # Один запас долгих пауз на весь сбор, в том числе для страниц и вложений.
        self.recovery_delays=iter((15,45,120))

    @property
    def _tools(self):return getattr(self.api,'_tools',None) or {}

    @property
    def preserves_unread(self):return getattr(self.api,'preserves_unread',False) is True

    def _request(self,name,args):
        delay=self.next_call-time.monotonic()
        if delay>0:self.pause(delay)
        self.next_call=time.monotonic()+.65
        return self.api._call(name,args)

    def read_once(self,args):return self._request(_READ,args)

    def read_or_defer(self,args):
        return _retry_read(self._request,_READ,args,pause=self.pause)

    def _recover(self,fn,*args):
        try:
            return _retry_read(fn,*args,pause=self.pause)
        except TemporaryError:
            for delay in self.recovery_delays:
                self.pause(delay)
                try:
                    return fn(*args)
                except TemporaryError:
                    continue
            raise

    def _call(self,*args):return self._recover(self._request,*args)
    def _schema(self,name):return self._recover(self.api._schema,name)


def scan(api, *, today=None, max_bodies=0, progress=None, link=False, unsubscribe=True,
         template_counts=None, template_hints=None, pause=None, checkpoint=None,
         attachments=True, refine_rows=None, skip_unread=False, skip_paused_report=False) -> dict:
    """None — все подходящие письма. Для прямого вызова без выбора оставляем только заголовки."""
    if max_bodies is not None and (type(max_bodies)!=int or max_bodies<0):
        raise InputError('Укажите целое число текстов от 0.')
    today=today or datetime.now(timezone(timedelta(hours=3))).date().isoformat()
    pause = pause or time.sleep
    full=max_bodies is None
    if full:api=_Retry(api,pause)
    else:checkpoint=None
    folders=inventory(api)
    snapshot=totals(folders)
    unknown=any(f['count'] is None for f in folders)
    count=0 if unknown else sum(f['count'] for f in folders)
    coverage=dict(examined=0,headers_unique=0,pages=0,partial=False,total=count)
    if unknown:coverage['total_unknown']=True
    if full:coverage['unlimited']=True
    else:coverage['body_max']=max_bodies
    reserve=(None if full else min(max_bodies//5,60)) if link and unsubscribe else 0
    from .unsubscribe import HeaderLinks
    headers=HeaderLinks() if reserve!=0 else None
    rows=[]
    eligible=[]
    candidates=[]
    all_ids=set()
    interrupted=False
    # Не копим очередь задач. Пока Почта отвечает, один поток отбирает
    # только предыдущую страницу. Результат читаем после завершения отбора.
    selector=ThreadPoolExecutor(max_workers=1) if full else None
    pending=None
    try:
        for folder in folders:
            if progress: progress(coverage.copy())
            seen=set()
            for batch,more,partial in pages(api,folder,today,headers.collect if headers else None,require_end=full):
                coverage['pages']+=1
                coverage['examined']+=len(batch)
                new=set(row['id'] for row in batch)-seen
                if not new and more:
                    coverage.update(partial=True,headers_stopped=True)
                    if full:
                        coverage['interrupted']=interrupted=True
                    break
                seen.update(new)
                fresh=[templates.redact_booking(row) for row in unique(batch,seen=all_ids)]
                rows.extend(fresh)
                if selector and fresh:
                    if pending:pending.result()
                    pending=selector.submit(_select_headers,fresh,eligible,candidates)
                coverage['headers_unique']=len(rows)
                coverage['partial']|=partial
                if progress: progress(coverage.copy())
                if more and not full:pause(.65)
            if interrupted:break
    except YandexError as error:
        if not rows:raise
        coverage.update(partial=True,interrupted=True)
        record_schema_stage(coverage,error)
        coverage['headers_missing' if isinstance(error,MissingContinuation) else failure_code(error)]=True
        interrupted=True
    finally:
        if selector:selector.shutdown(wait=True)
    if pending:pending.result()
    del all_ids
    # Ящик мог пополниться после запроса счётчиков папок.
    if not unknown and len(rows)>count:coverage['header_count_changed']=True
    if len(rows)<count:coverage['partial']=True
    if full and not interrupted and count-len(rows)>1 and len(rows)*2<count:
        coverage.update(interrupted=True,headers_missing=True)
        interrupted=True
    headers_complete=not coverage['partial']
    budget=None if full else max_bodies-reserve
    if not full:
        for i in range(0,len(rows),250):
            if progress:progress(dict(coverage,selecting=True,selection_processed=i,selection_total=len(rows)))
            _select_headers(rows[i:i+250],eligible,candidates)
    if progress and rows:
        progress(dict(coverage,selecting=True,selection_processed=len(rows),selection_total=len(rows)))
    opt_out={} if reserve!=0 else None
    readable=[]
    pending_files=[]
    counts={}
    include_unread=full and not skip_unread and api.preserves_unread
    if budget!=0:
        for row,kind in candidates:
            if 'is_read' not in row or row.get('_unread_candidate') is False:
                counts['read_status_unknown']=counts.get('read_status_unknown',0)+1
                coverage['partial']=True
                continue
            if row.get('is_read') is not True and not (include_unread and unread.allowed(api,row)):
                counts['unread_skipped']=counts.get('unread_skipped',0)+1
                continue
            # Сначала восстанавливаем все совпадения. Новый обрыв на первом
            # запросе не должен лишить частичный отчёт уже проверенных данных.
            if checkpoint and checkpoint.restore(row,opt_out):
                if row.get('is_read') is False:row['_unread_verified']=True
                if not attachments:
                    row.pop('_attachment_texts',None)
                    row.pop('_attachment_missing',None)
                if row.get('_body_unavailable') and row.pop('_retry_body',False):
                    readable.append((row,kind))
                    continue
                if (attachments and kind in ('film','trips') and
                        (row.get('_attachment_missing') or row.get('attachment') and not row.get('_attachment_texts'))):
                    pending_files.append(row)
                if row.get('_body_unavailable'):
                    counts['read_errors']=counts.get('read_errors',0)+1
                    coverage['partial']=True
                counts['resumed']=counts.get('resumed',0)+1
                counts['bodies']=counts.get('bodies',0)+bool(row['text'])
            else:
                readable.append((row,kind))
        coverage.update(counts)
        coverage['body_processed']=counts.get('resumed',0)
        if full:coverage['body_planned']=counts.get('resumed',0)+len(readable)
    def notify(details):
        coverage.update(details)
        if progress: progress(coverage.copy())
        if not full:pause(.65)
    if not interrupted:
        focus={}
        try:
            if not full and len(readable)>budget:
                focus=_focus(api,(r for r,k in readable if k=='money'),budget,today,coverage,progress,pause)
            for index,row in enumerate(pending_files):
                if progress:
                    progress(dict(coverage,files_processed=index,files_planned=len(pending_files)))
                _include_attachments(api,row,{},None,opt_out)
                checkpoint.record(row,opt_out)
            if pending_files and progress:
                progress(coverage.copy())
            priority=None
            if counts.get('resumed'):
                priority=_priority_updates([(r,k) for r,k in candidates if unread.usable(r)
                                            or (include_unread and unread.allowed(api,r))])
            plan=_rank(readable,budget,focus,priority=priority)
            coverage['body_planned']=len(plan)+counts.get('resumed',0)
            read_selected(api,plan,notify,opt_out=opt_out,checkpoint=checkpoint,full=full,stats=counts,
                          attachments=attachments)
            if counts['reading_stopped'] or counts['read_errors']:coverage['partial']=True
        except YandexError as error:
            coverage['partial']=True
            counts['reading_stopped']=True
            record_schema_stage(counts,error)
            coverage[failure_code(error)]=True
        coverage.update(counts)
    # При наличии сохранённых записей агенту достаточно причины паузы и счётчиков.
    # Без них нужен черновик. Прямым вызовам scan оставляем весь результат.
    if full and skip_paused_report and (not checkpoint or checkpoint.index) and pause_reason(coverage):
        return dict(coverage=coverage)
    if progress: progress(dict(coverage,assembling=True))
    # Вторая стадия уточняет суммы по заголовкам, в том числе без загруженного текста.
    # Обе стадии получают одну выборку. Общая статистика по-прежнему учитывает весь ящик.
    # Текст мог выявить медицинское письмо, даже если тема была нейтральной.
    from . import template_checks
    details=[(r,k) for r,k in candidates if not r.get('medical')]
    if refine_rows is not None and budget!=0:
        refine_rows([r for r,_ in details if unread.usable(r)])
        coverage['supplemented_messages']=sum(bool(r.get('_supplemented')) for r,_ in details)
    if attachments and full:
        coverage['attachment_messages']=sum(bool(r.get('_attachment_texts')) for r,_ in details)
        coverage['attachments_missing']=sum(bool(r.get('_attachment_missing')) for r,_ in details)
        for reason in ('attachment_no_source','attachment_no_reader','attachment_unavailable'):
            if count_reason:=sum(bool(r.get('_'+reason)) for r,_ in details if r.get('_attachment_missing')):
                coverage[reason]=count_reason
    try:
        recovered=template_checks.recover_rows(details)
    except Exception:
        # Дополнительная проверка не должна лишать владельца обычного обзора.
        recovered={}
        coverage['template_check_failed']=True
    originals=[r for r in eligible if not r.get('medical')]
    eligible=[recovered.get(r['id'],r) for r in originals]
    analysis=_detail_report([recovered.get(r['id'],r) for r,_ in details],today,coverage)
    from .insights import decorate
    # Итоговые рассылки строит decorate с учётом платежей, броней и заказов.
    answer=assemble(rows,today,analysis,snapshot,headers_complete,include_lists=False)
    order_codes={}
    decorate(answer,eligible,link=link,order_codes=order_codes)
    if budget!=0:
        from . import evidence, date_evidence
        try:
            answer['coverage'].update(evidence.verify(answer,originals,order_codes))
            answer['coverage'].update(date_evidence.verify(answer,originals))
        except Exception:
            # Сбой сверки не должен уничтожить собранные данные.
            answer['coverage']['evidence_failed']=True
    order_codes.clear()
    # Счётчик engine.report относится к ранней классификации. К этому моменту
    # добавлены заказы, перевозчики и остальные карточки, включая разбор чеков.
    linked=templates._linked_sources(answer)
    selected={key('mail',str(r['id'])) for r,_ in details if r.get('id') and r.get('date','')<=today}
    matched=len(selected.intersection(linked))
    answer['coverage'].update(detail_linked=matched,detail_unlinked=len(selected)-matched)
    if headers:headers.attach(answer,eligible)
    answer['coverage']['body_read_errors']=coverage.get('read_errors',0)
    if reserve!=0 and (checkpoint or not (interrupted or coverage.get('reading_stopped'))):
        from .unsubscribe import enrich
        quota=None if full else min(reserve,max_bodies-coverage.get('body_requests',0))
        options={'checkpoint':checkpoint} if checkpoint else {}
        enrich(api,eligible,answer,quota,notify,known=opt_out,**options)
        if progress:progress(dict(answer['coverage'],assembling=True))
    if template_counts is not None:
        template_counts.extend(templates.audit(rows,answer))
    if template_hints is not None:
        # Исходные столбцы нужны только для выбора вымышленного примера.
        # Письма без текста не содержат сведений о разметке.
        samples=(r for r,_ in details if r.get('text') and unread.usable(r))
        try:
            template_hints.update(template_checks.discover(samples,answer,recovered))
        except Exception:
            answer['coverage']['template_check_failed']=True
    return answer

