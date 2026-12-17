"""Заказы магазинов. Идентификаторы остаются внутри анализатора."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
import re
from typing import NamedTuple
from . import retail
from .finance.receipts import before_promo, gateway
from .life.schema_org import facts as structured_facts, Purchase
from .health import is_health
from .intake import key, text_only
from .newsletters import _PROMO, address, is_promo
from .ozon import valid_ref, valid_order, dispatch_status
from .profile import _BRANDS, _classify, service_domain
from .memberships import product, subscription_notice

_MARKETS=({'Лабиринт'} | set(_BRANDS['Покупки']) | set(_BRANDS['Еда'])) - {
    'Яндекс Доставка','Почта России','СДЭК','Boxberry','Пакет от X5','Ярмарка Мастеров'}
_CATALOGUE=_MARKETS | retail.RECEIPT_SELLERS | {'Магазин ВКонтакте','crpo.su'}
# В этих магазинах номер бывает в предложении оплатить или оформить заказ.
# Сохраняем те же требования к явному статусу, что и у нового продавца.
_CHECK_STAGE={'Airalo','Periodica','SELA','ZARINA','befree'}
# Не выхватывать целую часть цены, дату, кусок длинного номера или номер чека.
_END=r'(?![\w/]|[.,-]\d|\s*(?:₽|%|[$€]|руб|р\.|RUB\b|USD\b|EUR\b|балл|бонус)|\s+\d{3}\b)'
_NUMBER=re.compile(
    r'(?:\bзаказ(?:а|у|ом|е)?\b|\border\b)'
    r'(?:\s+(?:(?:из|на|во?|от)\s+)?(?:(?:интернет[ -])?магазин[ае]?\s+)?[«"]?'
    r'(?:яндекс[ .-]*(?:лавк[аиуе]|маркет|ед[аые])|лавк[ие]|вкус[ -]?вилл[ае]?|м[. ]?видео|'
    r'самокат[ае]?|перекр[её]ст(?:ок|ке|ка)|лент[аеы](?:[ .-]?онлайн)?|впрок|wildberries|вайлдберриз|wb|ozon|'
    r'мир[ае]? кубиков|подписные издания|подписных изданиях|585[ *.-]*(?:золотой|gold)|piter[ -]?gsm|'
    r'sela|zarina|befree|periodica|airalo|'
    r'simple[ .-]?wine|вконтакте|vk(?: store)?|'+retail._GOLD_APPLE+r')["»]?(?=\s*[:№#]))?'
    r'[\s:.,№#–—-]*(?:(?:(?:с |под )?номер(?:ом)?|number|id|no\.?)\s*[:.#№]?\s*)?(?:№|#|n[oº]?[. ]*)?\s*'
    r'((?:[a-zа-я]{1,3}[-_]?)?\d{3,20}(?:[-_/][a-zа-я\d]{1,14}){0,4})'+_END,re.I)
_OZON=re.compile(r'(?<![\w-])(\d{6,12}-\d{3,7})(?:-\d{1,4})?(?!-)'+_END,re.I)
_MARKET_LIST=re.compile(
    r'\bзаказ(?:ы|ов|ам|а)?\b\s*[:–—-]?\s*([№#]\s*\d{5,20}'
    r'(?:\s*(?:,|;|и)\s*[№#]?\s*\d{5,20})+)'+_END,re.I)
_DATE=re.compile(r'(?:\d{4}[-_/]\d{1,2}[-_/]\d{1,2}|\d{1,2}[-_/]\d{1,2}[-_/]\d{2,4})$')
_PITER=re.compile(r'\b(?:ваш заказ|номер заказа)\b'
                  r'(?: (?:успешно )?(?:принят|оформлен|подтвержд[её]н)(?: (?:в обработку|в работу|менеджером|на сайте))?)?'
                  r'[ !:.,–—-]{0,8}[№#] *(\d{5,20})'+_END,re.I)
_CUBES=re.compile(r'\bзаказ[ау]?\b *[№#] *(\d *- *\d{3} *- *\d{4})'+_END,re.I)
_POSTFIX_REF=re.compile(r'\bзаказ (?:успешно )?(?:принят|оформлен|собран|оплачен|выдан|доставлен|'
                        r'подтвержд[её]н|отмен[её]н|готов к (?:выдаче|получению))'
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
_SELLER=re.compile(r'(?:^|\.)(?:seller|sellers|suppliers?|partner|partners|bank|finance|travel|business)\.')
_ORDER_HEAD=re.compile(r'\b(?:заказ[ауе]?|order)\b',re.I)
_DELIVERY_HEAD=re.compile(r'^(?:(?:ваша |уведомление о |статус )?доставк[аеи]|(?:your )?delivery)\b',re.I)
_OTHER=re.compile(
    r'\b(?:подписк\w*|абонемент\w*|продлени\w*|membership|subscription|recurring|'
    r'\w*билет\w*|театр\w*|киносеанс\w*|концерт\w*|брон[ьи]|брониров\w*|отел[ьея]|рейс[ауы]?|'
    r'такси|поездк\w*|аренд[ауые]|каршеринг\w*|прокат\w*|перевозк\w*|посылк\w*|'
    r'tickets?|boarding pass|flights?|booking|reservation|hotel|travel itinerary|rides?|taxi|rental|'
    r'заказ покупател\w*|для продавца|вы продали|seller|buyer|customer order|purchase order)\b',re.I)
_CONDITION=re.compile(r'\b(?:если|в случае|частичн\w*|if|partially)\b',re.I)
_UNPAID=re.compile(
    r'\b(?:не (?:оплачен|принят|доставлен|выдан|получен|получили|готов|подтвержд[её]н|отмен[её]н)|ожидает оплаты|'
    r'оплата не прошла|отклон[её]н|требуется подтверждение|подтвердите заказ|'
    r'confirmation (?:required|pending)|not (?:yet )?(?:confirmed|delivered|paid|cancelled)|'
    r'awaiting payment|payment (?:was |is |has been )?(?:due|failed|declined|pending|unsuccessful|required)|unpaid)\b',re.I)
_REVERSAL=re.compile(
    r'\b(?:отмен(?:а|или) (?:ваш(?:его)? )?order|'
    r'возврат (?:денег |средств )?по order (?:выполнен|заверш[её]н|оформлен)|'
    r'(?:деньги|средства) за order возвращены|refund (?:completed|issued) for (?:your )?order)\b',re.I)
_CONFIRMATION=re.compile(r'^(?:подтверждение (?:вашего )?заказа|(?:your )?order confirmation)\b',re.I)
_CONFIRM_NUMBER=re.compile(r'\border confirmation(?=\s*:?\s*[#№])',re.I)
_PURCHASE_CONFIRMATION=re.compile(
    r'^(?:(?:thank you|thanks) for your purchase|purchase confirmation|your purchase (?:was successful|is confirmed)|'
    r'спасибо за (?:вашу )?покупку)(?=$|[\s.!,:])',re.I)
_PAYMENT_CONFIRMATION=re.compile(
    r'^(?:оплата (?:заказа )?(?:прошла|получена|подтверждена|успешна)|'
    r'плат[её]ж (?:получен|принят|выполнен)|payment (?:received|confirmed|successful)|amount paid)\b',re.I)
_STAGE=(
    r'(?:(?P<cancelled>отмен[её]н|аннулирован|возвращ[её]н|cancelled|canceled|refunded|returned)|'
    r'(?P<ready>готов к (?:выдаче|получению|самовывозу)|жд[её]т вас|ready for pick[ -]?up|'
    r'доставлен в (?:пункт (?:выдачи|самовывоза)|пвз|магазин|постамат))|'
    r'(?P<delivered>доставлен|выдан|получен(?! (?:нами|магазином|продавцом))|вруч[её]н|delivered|вы (?:забрали|получили))|'
    r'(?P<paid>оплачен|вы оплатили|paid)|'
    r'(?P<ordered>принят|оформлен|подтвержд[её]н|отправлен|собран|в пути|confirmed|shipped|placed))\b')
_ORDER_STAGE=re.compile(
    r'\b(?:(?:заказ|order)\s*[:–—-]?|(?:статус|status)\s*:)\s*(?:(?:успешно|был|has been|is|was) )?'+_STAGE,re.I)
_STAGE_FIRST=re.compile(
    r'(?:^|[:–—-])\s*(?:успешно )?'+_STAGE+r'\s+(?:(?:ваш|свой) )?(?:заказ|order)\b',re.I)


def _requires_stage(shop):
    return shop not in _CATALOGUE or shop in _CHECK_STAGE


def _skip_subject(head):
    return ('?' in head or _PROMO.search(head) or _NO.search(head) or _OTHER.search(head)
            or _UNPAID.search(head) or _CONDITION.search(head)
            or (_EXCLUDE.search(head) and 'cancelled' not in _new_stage(head)))


def _new_shop(row):
    if _skip_subject(row.get('subject') or ''):return ''
    domain=service_domain(row)
    if not domain or retail._CASHBOX.search(domain) or _SELLER.search(address(row['sender']).partition('@')[2]):return ''
    return domain


def new_candidate(row):
    """По теме можно выбрать письмо для проверки. Сам заказ требует номера и статуса."""
    head=row.get('subject') or ''
    return bool((_ORDER_HEAD.search(head) or _DELIVERY_HEAD.search(head)
                 or _PURCHASE_CONFIRMATION.match(head)) and _new_shop(row))


def _new_stage(text):
    # Убираем только номер, распознанный рядом со словом «заказ». У статуса
    # должна быть прямая связь с заказом, без «будет», «не» и подобных оговорок.
    stages=set()
    for sentence in re.split(r'[.!?;\n]+',text):
        if _CONDITION.search(sentence):continue
        if _UNPAID.search(sentence):stages.add('unpaid')
        if _CONFIRMATION.match(sentence.strip()):stages.add('ordered')
        if _PURCHASE_CONFIRMATION.match(sentence.strip()):stages.add('ordered')
        if _PAYMENT_CONFIRMATION.match(sentence.strip()):stages.add('paid')
        plain=_NUMBER.sub('order',sentence)
        if _REVERSAL.search(plain):stages.add('cancelled')
        stages.update(match.lastgroup for match in _ORDER_STAGE.finditer(plain))
        stages.update(match.lastgroup for match in _STAGE_FIRST.finditer(plain))
    return stages


def market(row,*,structured=False):
    if any(row.get(k) for k in ('medical','sent','private','draft','spam','trash')) or _NO.search(row.get('subject') or ''):return ''
    local,_,domain=address(row.get('sender') or '').partition('@')
    if _SELLER.search(domain):return ''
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
    if brand and brand[2]=='Другие сервисы':
        # У уже загруженного письма тема не всегда описывает содержимое.
        if not structured and not _ORDER_HEAD.search(head) and not _PURCHASE_CONFIRMATION.match(head):
            raw=(row.get('text') or '')[:120_000]
            if not ((_RECEIPT.search(head) or _DELIVERY_HEAD.search(head)) and _ORDER_HEAD.search(raw[:6500])):
                if not row.get('_schema_org') and not ('<' in raw and 'Order' in raw):return ''
                if not structured_facts(row,Purchase):return ''
        return _new_shop(row)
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
    verified_code: str = ''
    shared: frozenset[str] = frozenset()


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
    strict=_requires_stage(shop)
    if (receipt or strict) and not ref and not order:
        body=before_promo(body)
    if strict:
        if shop in _CHECK_STAGE and _skip_subject(subject):return None
        if _OTHER.search(body) or ref or order:return None
        stages=_new_stage(subject) | _new_stage(body[:800])
        cancelled='cancelled' in stages
        if receipt and _BAD_BODY.search(body[:600]):return None
        if not cancelled and ('unpaid' in stages or _STOP.search(subject)):return None
    elif (is_promo(subject) or _PROMO.search(subject) or _EXCLUDE.search(subject)
            or _BAD_BODY.search(body if ref else body[:600])
            or (receipt and re.match(r'^(?:кассовый чек )?возврат\b',body,re.I))):
        return None
    else:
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
    verified_code = ''
    purchases = structured_facts(row, Purchase)
    if purchases and not ref and not dispatch:
        codes = {p.code for p in purchases if p.shop == shop}
        if len(codes) != 1:
            return None
        verified_code = codes.pop()
        numbers = _ids(subject, shop, True) | _ids(body, shop, True)
        if any(key('purchase', shop, n) != verified_code for n in numbers):
            return None
        statuses = {p.status for p in purchases}
        if statuses & {'OrderCancelled', 'OrderCanceled', 'OrderReturned'}:
            cancelled = True
        elif not statuses <= {'OrderProcessing', 'OrderDelivered', 'OrderInTransit', 'OrderPickupAvailable'}:
            return None
    elif strict:
        numbers=_ids(subject,shop,False) | _ids(body,shop,False)
        if len(numbers)!=1 or not (stages or receipt and shop in _CHECK_STAGE):return None
        verified_code=key('purchase',shop,numbers.pop())
    if shop=='Яндекс Маркет':
        # Общая сумма или дата письма о нескольких заказах не доказывает
        # отдельные покупки. Привязка возможна только по уже знакомым номерам.
        text=subject+' '+before_promo(body)
        numbers=market_numbers(text)
        if len(numbers)>1:
            local,_,domain=address(row['sender']).partition('@')
            sender=_classify(domain,local)
            if (not sender or sender[0]!=shop or cancelled or _UNPAID.search(text) or
                    _CONDITION.search(subject) or not (receipt or _POSITIVE.search(text)
                                                       or _PAYMENT_CONFIRMATION.match(subject))):return None
            shared=frozenset(key('purchase',shop,n) for n in numbers)
            return _Notice(subject,body,receipt,False,None,'','',shared=shared)
    return _Notice(subject,body,receipt,cancelled,ref,dispatch,order,verified_code)


def ozon_receipt(row):
    """Вернуть привязку чека к заказу или Premium без сведений об оплате."""
    if not row.get('ozon_ref') or not _day(row.get('date')) or market(row)!='Ozon':return None
    notice=_notice(row,'Ozon')
    return notice.ref if notice else None


def _ids(text,shop,allow_bare):
    ids=set()
    strict=_requires_stage(shop)
    if strict:
        text=_CONFIRM_NUMBER.sub('order',text)
    if strict or shop=='Золотое Яблоко':
        ids.update(m[1].upper() for m in _POSTFIX_REF.finditer(text))
    if shop=='PiterGSM':
        ids.update(m[1] for m in _PITER.finditer(text))
    if shop=='Мир Кубиков':
        ids.update(m[1].replace(' ','') for m in _CUBES.finditer(text))
    for match in _NUMBER.finditer(text):
        ident=match[1]
        short=(ident.isdigit() and len(ident)==4 and ('№' in match[0] or '#' in match[0])
               and (strict or _POSITIVE.search(text)))
        if _DATE.fullmatch(ident) or (not short and sum(c.isdigit() for c in ident)<5):continue
        part=_OZON.fullmatch(ident) if shop=='Ozon' else None
        ids.add(part[1] if part else ident.upper())
    if shop=='Ozon' and allow_bare:
        ids.update(m[1] for m in _OZON.finditer(text)
                   if not _RECEIPT_ID.search(text[max(0,m.start()-45):m.start()]))
    return ids


def market_numbers(text):
    """Номера отдельных заказов и перечисления в общем письме Яндекс Маркета."""
    numbers=_ids(text,'Яндекс Маркет',False)
    for group in _MARKET_LIST.finditer(text):
        numbers.update(re.findall(r'\d{5,20}',group[1]))
    return numbers


def _fact(shop,notice,day):
    subject,body,receipt,cancelled,ref,dispatch,order,verified_code,shared=notice
    if shared:return None
    if dispatch:
        if dispatch=='delayed':return None
        return dict(title=shop,code=order,date=day,cancelled=False)
    if ref:
        if ref['kind']!='order':return None
        return dict(title=shop,code=ref['code'],date=day,cancelled=False)
    if cancelled and re.search(r'отправлени[ея]|посылк[аиу]|часть заказа|товар из заказа',subject+' '+body[:100],re.I):
        return None
    if verified_code:
        return dict(title=shop,code=verified_code,date=day,cancelled=cancelled)
    ready=re.search(r'жд[её]т (?:вас|в магазине|в пункте)',subject,re.I)
    checkout=shop=='Яндекс Лавка' and retail.lavka_checkout(body)
    pattern={'PiterGSM':_PITER,'Мир Кубиков':_CUBES}.get(shop)
    specific=pattern and (pattern.search(subject) or pattern.search(body))
    if not (cancelled or receipt or ready or checkout or specific or _POSITIVE.search(subject+' '+body[:450])
            or _NUMBER.search(subject) or (shop=='Авито' and _NUMBER.search(body))):return None
    ids=_ids(subject,shop,True)
    if not ids or receipt or checkout or specific:ids.update(_ids(body,shop,receipt or 'заказ' in subject.lower()))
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


def _partial_refunds(payments):
    """Копии одного возврата учитываем один раз. Несколько возвратов могут погасить всю оплату."""
    paid={p['id']:p for p in (payments or {}).values() if p['status']=='confirmed'}
    refunded=Counter()
    for op in paid.values():
        original=paid.get(op.get('refund_of'))
        if original and op['amount']<0 and op['currency']==original['currency']:
            refunded[original['id']]-=op['amount']
    return {i for i,total in refunded.items() if total<paid[i]['amount']}


def orders_by_year(rows,asof,extra=None,*,monthly=False,details=None,confirmed=None,records=None,
                   elsewhere=(),shared=None,payments=None,order_codes=None):
    """Месяц первого подтверждения. Отмены и письма без номера в сводку не попадают."""
    from . import templates
    seen=set()
    other_templates=set()
    ambiguous={}
    facts=[]
    notices=[]
    lavka_orders={}
    sources=defaultdict(list)
    grouped=defaultdict(dict)
    via_gateway=defaultdict(dict)
    documents=defaultdict(dict)
    dispatches=defaultdict(list)
    receipts=defaultdict(lambda:[0]*12)
    orders=defaultdict(lambda:[0]*12)
    partial=_partial_refunds(payments)
    for row in rows:
        if not row.get('id') or not _day(row.get('date')) or row['date']>asof:continue
        shop=market(row)
        if not shop:
            if payments and gateway((row.get('sender') or '').rpartition('@')[2].strip(' >').lower()):
                source=key('mail',str(row['id']))
                if source in payments and source not in elsewhere and templates.safe_header(row):
                    target=retail.gateway_order(row,payments[source])
                    if target:via_gateway[target][source]=row
            continue
        source=key('mail',str(row['id']))
        if shop not in _CATALOGUE and elsewhere:
            subject=row.get('subject') or ''
            signature=templates._signature(address(row['sender']),templates.normalize(subject))
            if source in elsewhere:
                other_templates.add(signature)
                continue
            # «Заказ оплачен» может оказаться билетом. По соседнему примеру
            # снимаем неоднозначную запись, но не придумываем новое событие.
            if not (row.get('_schema_org') or _DELIVERY_HEAD.search(subject)
                    or _new_stage(subject+' '+(row.get('text') or '')[:800]) & {'delivered','ready'}):
                ambiguous[source]=signature
        if source in seen:continue
        seen.add(source)
        if shop=='crpo.su':
            if records is not None:records.append(row)
            continue
        notice=_notice(row,shop)
        note=(extra or {}).get(source,{})
        if notice and notice.shared:
            if not (note.get('subscription') or note.get('return')):
                for code in notice.shared:
                    grouped[shop,code][source]=row
            continue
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
        # «Refund issued» подтверждает возврат денег, но не отмену всего заказа.
        if (fact and fact['cancelled'] and partial and (op:=payments.get(source))
                and op.get('refund_of') in partial and op['status']=='confirmed'
                and not _STOP.search(notice.subject+' '+notice.body[:800])
                and re.search(r'\b(?:refund\w*|возврат\w*)\b',notice.subject+' '+notice.body[:800],re.I)):
            continue
        eda=shop in ('Яндекс Еда','Яндекс Лавка') and address(row['sender']).partition('@')[2]=='eda.yandex.ru'
        if eda and fact and shop=='Яндекс Лавка':
            ids=_ids(notice.subject,shop,False) | _ids(notice.body,shop,False)
            if len(ids)==1:lavka_orders[key('purchase','Яндекс Еда',ids.pop())]=fact['code']
        notices.append((fact,shop,eda,source,row['date'],notice.receipt and not notice.cancelled))
    # Еда может сообщить о доставке или отмене без повторного указания магазина.
    # Сопоставляем только одинаковые номера у того же отправителя в любом порядке.
    for fact,shop,eda,source,day,receipt in notices:
        if ambiguous.get(source) in other_templates and not (fact and fact['cancelled']):continue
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
        if idx in grouped:
            day=min(day,min(r['date'] for r in grouped[idx].values()))
            if shared is not None:shared[idx]=grouped[idx]
        # У чеков Ozon уже есть отдельная лента с событиями доставки.
        if confirmed is not None and not (idx[0]=='Ozon' and ('order',idx[1]) in documents):
            # Платёжный посредник может уточнить уже известный заказ.
            # Другие суммы, валюты или разные списания оставляем раздельно.
            if idx in via_gateway and records is not None:
                options=via_gateway[idx]
                matching={payments[s]['id'] for s in options}
                if len(matching)==1 and all(s not in payments or payments[s]['id'] in matching for s in sources[idx]):
                    records.extend(options.values())
                    sources[idx].extend(options)
                    day=min(day,min(r['date'] for r in options.values()))
            confirmed.update((src,idx) for src in sources[idx])
        if fact['title']=='Ozon':accepted[fact['code']]=day
        orders[day[:4],fact['title']][int(day[5:7])-1]+=1
    if details is not None:
        for (kind,code),records in documents.items():
            if kind=='order' and code not in accepted:continue
            docs=sorted(records.values())
            details.append(dict(kind=kind,day=accepted[code] if kind=='order' else docs[0][0],docs=docs,
                                updates=sorted(dispatches.get(code,())) if kind=='order' else []))
            if kind=='order' and order_codes is not None:
                order_codes[id(details[-1])]=code
    result=[]
    for group in sorted(orders):
        row=dict(year=group[0],title=group[1],count=sum(orders[group]),receipts=sum(receipts[group]))
        if monthly:row['months']=orders[group]
        result.append(row)
    return result


def attach(report,rows,extra=None,*,details=None,link=False,order_codes=None):
    """Главная, итог года и подробности используют один календарный срез."""
    confirmed={}
    shared={}
    records=[]
    # Для незнакомого отправителя «заказ» иногда означает билет или аренду.
    elsewhere={src for group in ('events','trips','subscriptions','cityRides','taxiRides')
               for item in report.get(group,()) for src in (*item.get('sources',()), item.get('source')) if src}
    payments={s:op for op in report.get('operations',()) for s in op['sources']}
    totals=orders_by_year(rows,report['asof'],extra,monthly=True,details=details,confirmed=confirmed,
                          records=records,elsewhere=elsewhere,shared=shared,payments=payments,order_codes=order_codes)
    year=report['asof'][:4]
    shops=sorted((dict(title=o['title'],count=o['count']) for o in totals if o['year']==year),
                 key=lambda o:-o['count'])
    report.update(marketOrders=totals,shopping=shops[:12],order_count=sum(o['count'] for o in shops))
    retail.add_records(report,records,confirmed,link=link,shared=shared,payments=payments,order_codes=order_codes)
    from . import shipments
    shipments.attach(report,rows,confirmed)
    from .billing import inherit_refunds
    inherit_refunds(report)
