"""Заказы магазинов. Идентификаторы остаются внутри анализатора."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
import re
from typing import NamedTuple
from . import retail
from .life.schema_org import facts as structured_facts, Purchase
from .health import is_health
from .intake import key, text_only
from .newsletters import _PROMO, address, is_promo
from .ozon import valid_ref, valid_order, dispatch_status
from .profile import _BRANDS, _classify
from .memberships import product, subscription_notice

_MARKETS=({'Лабиринт'} | set(_BRANDS['Покупки']) | set(_BRANDS['Еда'])) - {
    'Яндекс Доставка','Почта России','СДЭК','Boxberry','Пакет от X5','Ярмарка Мастеров'}
# Не выхватывать целую часть цены, дату, кусок длинного номера или номер чека.
_END=r'(?![\w/]|[.,-]\d|\s*(?:₽|%|[$€]|руб|р\.|RUB\b|USD\b|EUR\b|балл|бонус)|\s+\d{3}\b)'
_NUMBER=re.compile(
    r'(?:\bзаказ(?:а|у|ом|е)?\b|\border\b)'
    r'(?:\s+(?:(?:из|на|во?|от)\s+)?(?:(?:интернет[ -])?магазин[ае]?\s+)?[«"]?'
    r'(?:яндекс[ .-]*(?:лавк[аиуе]|маркет|ед[аые])|лавк[ие]|вкус[ -]?вилл[ае]?|м[. ]?видео|'
    r'самокат[ае]?|перекр[её]ст(?:ок|ке|ка)|лент[аеы](?:[ .-]?онлайн)?|впрок|wildberries|вайлдберриз|wb|ozon|'
    r'мир[ае]? кубиков|подписные издания|подписных изданиях|585[ *.-]*(?:золотой|gold)|piter[ -]?gsm|'
    r'simple[ .-]?wine|вконтакте|vk(?: store)?|'+retail._GOLD_APPLE+r')["»]?(?=\s*[:№#]))?'
    r'[\s:.,№#–—-]*(?:(?:(?:с |под )?номер(?:ом)?|number|id|no\.?)\s*[:.#№]?\s*)?(?:№|#|n[oº]?[. ]*)?\s*'
    r'((?:[a-zа-я]{1,3}[-_]?)?\d{3,20}(?:[-_/][a-zа-я\d]{1,14}){0,4})'+_END,re.I)
_OZON=re.compile(r'(?<![\w-])(\d{6,12}-\d{3,7})(?:-\d{1,4})?(?!-)'+_END,re.I)
_DATE=re.compile(r'(?:\d{4}[-_/]\d{1,2}[-_/]\d{1,2}|\d{1,2}[-_/]\d{1,2}[-_/]\d{2,4})$')
_PITER=re.compile(r'\b(?:ваш заказ|номер заказа)\b'
                  r'(?: (?:успешно )?(?:принят|оформлен|подтвержд[её]н)(?: (?:в обработку|в работу|менеджером|на сайте))?)?'
                  r'[ !:.,–—-]{0,8}[№#] *(\d{5,20})'+_END,re.I)
_CUBES=re.compile(r'\bзаказ[ау]?\b *[№#] *(\d *- *\d{3} *- *\d{4})'+_END,re.I)
_GOLD_REF=re.compile(r'\bзаказ (?:успешно )?(?:принят|оформлен|собран|доставлен|отмен[её]н|готов к выдаче)'
                     r'[ :.!—–-]{0,8}[№#] *((?:[a-zа-я]{1,3}[-_]?)?\d{5,20})'+_END,re.I)
_STOP=re.compile(r'отмен[её]н|отменил[аи]?\b|отмена заказа|аннулирован|не удалось оформить|не выкуплен|cancel(?:l?ed|lation)',re.I)
_EXCLUDE=re.compile(r'не оплачен|возврат|вернули деньги|ошибк|отказ|не удалось (?!оформить)|попробуйте|можно отменить|'
                    r'повторите заказ|завершите заказ|предзаказ|пример заказа|заказ.+\?\s*$|заказ.{0,42}будет отмен[её]н|'
                    r'если .*отмен|не отмен[её]н|частичн\w* отмен|оплата не прошла|плат[её]ж отклон[её]н|'
                    r'письмо от продавца|коррекци|refund|payment failed|failed to|not cancel|'
                    r'заказ покупателя|продали товар|новый заказ на вашем|^(?:штрихкод|код (?:выдачи|получения))|'
                    r'не (?:оформлен|принят|подтвержд|выдан|доставлен|получен)|'
                    r'оформите заказ|завершите (?:оформление|покупку)|ожидает оплаты|жд[её]т оплаты|в корзине|пробный период|'
                    r'оцените (?:ваш )?заказ|оставьте отзыв|напоминание об оплате|сч[её]т на оплату|оплатите заказ',re.I)
_RECEIPT=re.compile(r'\bчек\b(?![- ]лист)|квитанц|\breceipt\b',re.I)
_RECEIPT_ID=re.compile(r'(?:чек(?:а)?|квитанци[ия]|receipt|фн|фд|фпд?|рн ккт|инн|артикул|штрихкод|'
                       r'номер отправления|промокод|телефон)\s*(?:№|#|номер|no\.?)?\s*[:.]?\s*$',re.I)
_POSITIVE=re.compile(r'оформлен|в пути|принят|получен|достав|выдан|забер|оплачен|подтвержд|при[её]хал|собран|передан|готов|вы забрали|приш[её]л|оформили|спасибо за заказ|shipped|confirmed|delivered|pickup',re.I)
_NO=re.compile(r'^\s*(?:re|fw|fwd|отв)\s*:|рассыл|код (?:для|из)|парол|безопасност|кредитн',re.I)
_BAD_BODY=re.compile(r'возврат(?:а)? (?:прихода|денег|средств|по заказу)|чек (?:на )?возврат|коррекци|'
                     r'оплата не прошла|не оплачен|ошибк\w* (?:при )?оплат|refund|payment failed',re.I)
_OZON_REVERSED=re.compile(r'вернули (?:вам )?(?:деньги|средства)|(?:деньги|средства) (?:вернули|возвращены)|'
                          r'возврат денежных средств|плат[её]ж отклон[её]н|заказ возвращ[её]н',re.I)


def market(row):
    if row.get('medical') or row.get('sent') or _NO.search(row.get('subject') or ''):return ''
    local,_,domain=address(row.get('sender') or '').partition('@')
    if re.search(r'(?:^|\.)(?:seller|sellers|suppliers?|partner|partners|bank|finance|travel|business)\.',domain):return ''
    if retail.attached_order(domain,row.get('subject') or '',row):return '' if is_health(row) else 'crpo.su'
    seller=retail.receipt_shop(domain,row.get('subject') or '',row.get('text') or '')
    if seller:return '' if is_health(row) else seller
    head=row.get('subject') or ''
    if domain=='zolotoy.ru' and local=='585' and (_RECEIPT.search(head) or _NUMBER.search(head)):
        return '' if is_health(row) else '585 Золотой'
    if re.search(r'(?:^|\.)(?:vk\.com|vk\.ru|vkontakte\.ru)$',domain):
        explicit=re.search(r'\b(?:магазин[еа]? (?:вконтакте|vk)|(?:вконтакте|vk)[ .-](?:магазин|store))\b',head,re.I)
        store=domain.split('.')[0] in ('store','market') or local in ('market','store')
        if not (explicit or store) or not (_RECEIPT.search(head) or _NUMBER.search(head)):return ''
        if re.search(r'сообщени|комментари|для продавца|заказ в вашем|музык|подписк|реклам|публикаци|уведомление группы',head,re.I):return ''
        return '' if is_health(row) else 'Магазин ВКонтакте'
    brand=_classify(domain,local)
    if not brand or brand[0] not in _MARKETS:return ''
    if brand[0]=='Золотое Яблоко' and retail._GOLD_PROMO.search(head):return ''
    return '' if is_health(row) else brand[0]


def _day(value):
    if not isinstance(value,str) or len(value)!=10:return False
    try:return date.fromisoformat(value).isoformat()==value
    except ValueError:return False


class _Notice(NamedTuple):
    subject: str
    body: str
    receipt: bool
    cancelled: bool
    ref: dict | None
    dispatch: str
    order: str
    schema_code: str = ''


def _notice(row,shop):
    avito_stage=''
    if shop=='Авито':
        role,avito_stage=retail.avito_event(row)
        if role not in ('buyer','cancel'):return None
    subject=' '.join((row.get('subject') or '')[:500].split())
    body=(row.get('text') or '')[:6500]
    if '<' in body:
        body = text_only(row['text'])[:6500]
    body=re.sub(r'https?://\S+',' ',text_only(body) if shop=='Авито' else body,flags=re.I)
    def normalized(value):
        value=re.sub('[‐‑‒–—−]', '-', re.sub('[\u200b\u00ad\ufeff]', '',value))
        return re.sub(r'\b(заказ(?:а|у|ом|е)?|order)\s*[*_]{1,2}\s*([№#])\s*[*_]{0,2}',r'\1 \2',value,flags=re.I)
    subject=normalized(subject)
    body=normalized(' '.join(body.split()))
    if shop=='Авито':
        if len(_ids(subject,shop,False)|_ids(body,shop,False))>1:return None
        if avito_stage=='buyer_return':return _Notice(subject,body,False,True,None,'','')
    receipt=bool(_RECEIPT.search(subject)) or retail.has_receipt(address(row['sender']).partition('@')[2],subject,body)
    ref=row.get('ozon_ref')
    order=row.get('ozon_order','')
    if (is_promo(subject) or _PROMO.search(subject) or _EXCLUDE.search(subject)
            or _BAD_BODY.search(body if ref else body[:600])
            or (receipt and re.match(r'^(?:кассовый чек )?возврат\b',body,re.I))):
        return None
    cancelled=bool(_STOP.search(subject))
    if not cancelled and 'отмен' in subject.lower():return None
    # В нейтральном уведомлении статус может быть указан только в начале текста.
    if not cancelled and not _POSITIVE.search(subject) and not receipt:
        cancelled=bool(_STOP.search(body[:180]) and not _EXCLUDE.search(body[:180]))
    if ref is not None:
        if shop!='Ozon' or not receipt or cancelled or not valid_ref(ref):return None
        if (re.search(r'\bкод (?:подтверждения|входа|доступа)\b',subject,re.I)
                or _STOP.search(body[:180]) or _OZON_REVERSED.search(subject+' '+body)):return None
        # Номер в любой части письма должен согласоваться с адресом чека.
        ids=_ids(subject,shop,True) | _ids(body,shop,True)
        if any(key('purchase',shop,i)!=ref['code'] for i in ids):return None
    dispatch=''
    if order:
        if shop!='Ozon' or receipt or cancelled or not valid_order(order):return None
        dispatch=dispatch_status(row)
        if not dispatch:return None
        ids=_ids(subject,shop,True) | _ids(body,shop,True)
        if any(key('purchase',shop,i)!=order for i in ids):return None
    if ref and ref['kind']=='premium':
        if product(subject+' '+body) not in ('','Ozon Premium'):return None
    elif subscription_notice(subject+' '+body):return None
    schema_code = ''
    purchases = structured_facts(row, Purchase)
    if purchases and not ref and not dispatch:
        codes = {p.code for p in purchases if p.shop == shop}
        if len(codes) != 1:
            return None
        schema_code = codes.pop()
        numbers = _ids(subject, shop, True) | _ids(body, shop, True)
        if any(key('purchase', shop, n) != schema_code for n in numbers):
            return None
        statuses = {p.status for p in purchases}
        if statuses & {'OrderCancelled', 'OrderCanceled', 'OrderReturned'}:
            cancelled = True
        elif not statuses <= {'OrderProcessing', 'OrderDelivered', 'OrderInTransit', 'OrderPickupAvailable'}:
            return None
    return _Notice(subject,body,receipt,cancelled,ref,dispatch,order,schema_code)


def ozon_receipt(row):
    """Вернуть привязку чека к заказу или Premium без сведений об оплате."""
    if not row.get('ozon_ref') or not _day(row.get('date')) or market(row)!='Ozon':return None
    notice=_notice(row,'Ozon')
    return notice.ref if notice else None


def _ids(text,shop,allow_bare):
    ids=set()
    if shop=='Золотое Яблоко':
        ids.update(m[1].upper() for m in _GOLD_REF.finditer(text))
    if shop=='PiterGSM':
        ids.update(m[1] for m in _PITER.finditer(text))
    if shop=='Мир Кубиков':
        ids.update(m[1].replace(' ','') for m in _CUBES.finditer(text))
    for match in _NUMBER.finditer(text):
        ident=match[1]
        short=ident.isdigit() and len(ident)==4 and ('№' in match[0] or '#' in match[0]) and _POSITIVE.search(text)
        if _DATE.fullmatch(ident) or (not short and sum(c.isdigit() for c in ident)<5):continue
        part=_OZON.fullmatch(ident) if shop=='Ozon' else None
        ids.add(part[1] if part else ident.upper())
    if shop=='Ozon' and allow_bare:
        ids.update(m[1] for m in _OZON.finditer(text)
                   if not _RECEIPT_ID.search(text[max(0,m.start()-45):m.start()]))
    return ids


def _fact(shop,notice,day):
    subject,body,receipt,cancelled,ref,dispatch,order,schema_code=notice
    if dispatch:
        if dispatch=='delayed':return None
        return dict(title=shop,code=order,date=day,cancelled=False)
    if ref:
        if ref['kind']!='order':return None
        return dict(title=shop,code=ref['code'],date=day,cancelled=False)
    if cancelled and re.search(r'отправлени[ея]|посылк[аиу]|часть заказа|товар из заказа',subject+' '+body[:100],re.I):
        return None
    if schema_code:
        return dict(title=shop,code=schema_code,date=day,cancelled=cancelled)
    ready=re.search(r'жд[её]т (?:вас|в магазине|в пункте)',subject,re.I)
    checkout=shop=='Яндекс Лавка' and retail.lavka_checkout(body)
    pattern={'PiterGSM':_PITER,'Мир Кубиков':_CUBES}.get(shop)
    specific=pattern and (pattern.search(subject) or pattern.search(body))
    if not (cancelled or receipt or ready or checkout or specific or _POSITIVE.search(subject+' '+body[:450])
            or _NUMBER.search(subject) or (shop=='Авито' and _NUMBER.search(body))):return None
    ids=_ids(subject,shop,True)
    if not ids or checkout or specific:ids.update(_ids(body,shop,receipt or 'заказ' in subject.lower()))
    if len(ids)!=1:return None
    return dict(title=shop,code=key('purchase',shop,ids.pop()),date=day,cancelled=cancelled)


def order_fact(row):
    shop=market(row)
    if not shop or not _day(row.get('date')):return None
    notice=_notice(row,shop)
    return _fact(shop,notice,row['date']) if notice else None


def _confirmed(facts,asof):
    indexed={}
    stopped=set()
    for fact in facts:
        if not fact or not _day(fact.get('date')) or fact['date']>asof:continue
        code=(fact['title'],fact['code'])
        if fact['cancelled']:
            stopped.add(code)
            continue
        if code not in indexed or indexed[code]['date']>fact['date']:indexed[code]=fact
    return (f for k,f in indexed.items() if k not in stopped)


def summary(facts,asof):
    groups=Counter((f['date'][:4],f['title']) for f in _confirmed(facts,asof))
    return [dict(year=y,title=name,count=n) for (y,name),n in sorted(groups.items())]


def orders_by_year(rows,asof,extra=None,*,monthly=False,details=None,confirmed=None,records=None):
    """Месяц первого подтверждения. Отмены и письма без номера в сводку не попадают."""
    seen=set()
    facts=[]
    notices=[]
    lavka_orders={}
    sources=defaultdict(list)
    documents=defaultdict(dict)
    dispatches=defaultdict(list)
    receipts=defaultdict(lambda:[0]*12)
    orders=defaultdict(lambda:[0]*12)
    for row in rows:
        if not row.get('id') or not _day(row.get('date')) or row['date']>asof:continue
        shop=market(row)
        if not shop:continue
        source=key('mail',str(row['id']))
        if source in seen:continue
        seen.add(source)
        if shop=='crpo.su':
            if records is not None:records.append(row)
            continue
        notice=_notice(row,shop)
        note=(extra or {}).get(source,{})
        if records is not None and not note.get('subscription') and not (note.get('return') and notice):
            records.append(row)
        if not notice or note.get('return'):continue
        if note.get('subscription') and not (notice.ref and notice.ref['kind']=='premium'):continue
        if notice.dispatch and details is not None:
            dispatches[notice.order].append((row['date'],source,address(row['sender']).partition('@')[2],notice.dispatch))
        if notice.ref and details is not None:
            ref=notice.ref
            bucket=documents[ref['kind'],ref['code']]
            record=(row['date'],source,address(row['sender']).partition('@')[2])
            if ref['receipt'] not in bucket or record<bucket[ref['receipt']]:
                bucket[ref['receipt']]=record
        if notice.ref and notice.ref['kind']!='order':continue
        candidate=note.get('fact')
        if candidate and (candidate.get('title')!=shop or candidate.get('date')!=row['date']):candidate=None
        fact=_fact(shop,notice,row['date']) or candidate
        eda=shop in ('Яндекс Еда','Яндекс Лавка') and address(row['sender']).partition('@')[2]=='eda.yandex.ru'
        if eda and fact and shop=='Яндекс Лавка':
            ids=_ids(notice.subject,shop,False) | _ids(notice.body,shop,False)
            if len(ids)==1:lavka_orders[key('purchase','Яндекс Еда',ids.pop())]=fact['code']
        notices.append((fact,shop,eda,source,row['date'],notice.receipt and not notice.cancelled))
    # Еда может сообщить о доставке или отмене без повторного указания магазина.
    # Сопоставляем только одинаковые номера у того же отправителя в любом порядке.
    for fact,shop,eda,source,day,receipt in notices:
        if eda and shop=='Яндекс Еда' and fact and fact['code'] in lavka_orders:
            shop='Яндекс Лавка'
            fact=dict(fact,title=shop,code=lavka_orders[fact['code']])
        if fact and not fact['cancelled'] and confirmed is not None:
            sources[shop,fact['code']].append(source)
        if receipt and not (fact and fact['cancelled']):
            receipts[day[:4],shop][int(day[5:7])-1]+=1
        facts.append(fact)
    accepted={}
    for fact in _confirmed(facts,asof):
        day=fact['date']
        idx=(fact['title'],fact['code'])
        # У чеков Ozon уже есть отдельная лента с событиями доставки.
        if confirmed is not None and not (idx[0]=='Ozon' and ('order',idx[1]) in documents):
            confirmed.update((src,idx) for src in sources[idx])
        if fact['title']=='Ozon':accepted[fact['code']]=day
        orders[day[:4],fact['title']][int(day[5:7])-1]+=1
    if details is not None:
        for (kind,code),records in documents.items():
            if kind=='order' and code not in accepted:continue
            docs=sorted(records.values())
            details.append(dict(kind=kind,day=accepted[code] if kind=='order' else docs[0][0],docs=docs,
                                updates=sorted(dispatches.get(code,())) if kind=='order' else []))
    result=[]
    for group in sorted(orders):
        row=dict(year=group[0],title=group[1],count=sum(orders[group]),receipts=sum(receipts[group]))
        if monthly:row['months']=orders[group]
        result.append(row)
    return result


def attach(report,rows,extra=None,*,details=None,link=False):
    """Главная, итог года и подробности используют один календарный срез."""
    confirmed={}
    records=[]
    totals=orders_by_year(rows,report['asof'],extra,monthly=True,details=details,confirmed=confirmed,records=records)
    year=report['asof'][:4]
    shops=sorted((dict(title=o['title'],count=o['count']) for o in totals if o['year']==year),
                 key=lambda o:-o['count'])
    report.update(marketOrders=totals,shopping=shops[:12],order_count=sum(o['count'] for o in shops))
    retail.add_records(report,records,confirmed,link=link)
