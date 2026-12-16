"""Статусы перевозчика не подтверждают расходы или новую покупку."""
from collections import defaultdict
from datetime import date
import re

from . import health, newsletters, templates
from .finance.receipts import before_promo
from .intake import key, text_only
from .profile import _classify, _DOMAINS


_CARRIERS={'СДЭК','Boxberry','Почта России','Яндекс Доставка'}
_HOSTS=tuple(domain for domain,(name,*_) in _DOMAINS.items() if name in _CARRIERS)
_TRACKING=re.compile(
    r'\b(заказ(?:а|у|ом)?|посылк[аиу]|отправлени[еяю]|накладн(?:ая|ой|ую)|трек[ -]?(?:номер|код)|'
    r'номер отправления|tracking(?: number)?|shipment|parcel|order)\b'
    r'(?: (?:сдэк|cdek|номер|number|id))?[\s#№:]*'
    r'((?=[a-z0-9-]{0,24}\d)[a-z]{0,3}\d{5,20}(?:-\d{1,8})?[a-z]{0,2})(?![\w-]|[.,/]\d|\s*(?:₽|руб|usd|eur))')
_MERCHANT_ORDER=re.compile(
    r'\b(?:заказ(?:а)? (?:магазина|продавца|маркетплейса|из магазина)|магазин|продавец)[: ]+'
    r'[«"]?([\w. -]{2,44}?)[»"]?(?:[,. ]+(?:заказ|номер заказа))? *[№#:] *([a-z0-9-]{5,32})\b')
_SKIP=re.compile(r'\b(?:не|будет|ожидается|ожидаем|планирует\w*|если|когда|может быть|not|will be|estimated)\b.{0,45}'
                 r'(?:выдан|достав|вручен|передан|отправлен|получен|принят|готов|отмен|возвращ|оформлен|'
                 r'прибыл|забрать|deliver|ship|return|cancel|ready|accepted)|\?')
_STAGES=(
    ('returned',r'возвращен[ао]? отправителю|отправлен[ао]? обратно|returned to sender'),
    ('cancelled',r'отменен[ао]?|отмена доставки|cancelled|canceled'),
    ('ready',r'(?:доставлен[ао]?|прибыл[ао]?) (?:в|на) (?:пункт|пвз|постамат|отделение)|'
             r'готов[ао]? к (?:выдаче|получению)|ждет вас|можно забрать|ready for pickup'),
    ('delivered',r'вручен[ао]?|получен[ао]? (?:вами|адресатом|получателем)|'
                 r'доставлен[ао]?(?! (?:в пункт|в пвз|(?:на|до|в) склад|в сортировочн))|выдан[ао]?|delivered'),
    ('sent',r'отправлен[ао]?|в пути|передан[ао]? (?:в доставку|курьеру)|выехал курьер|shipped|in transit'),
    ('accepted',r'принят[ао]?|оформлен[ао]?|accepted'),
)
_RULES=[(name,re.compile(r'\b(?:'+rx+r')\b')) for name,rx in _STAGES]
_RANK={name:i for i,name in enumerate(('accepted','sent','ready','delivered','cancelled','returned'))}


def _notice(row):
    head=' '.join((row.get('subject') or '').casefold().replace('ё','е').split())
    if newsletters.is_promo(head) or _SKIP.search(head):return None
    body=before_promo(text_only((row.get('text') or '')[:3500])).casefold().replace('ё','е')
    if templates._PRIVATE.search(body):return None
    text=head+'\n'+body
    # Номер из магазина — отдельный реквизит. Не принимаем его за накладную.
    shipping=_MERCHANT_ORDER.sub(' ',text)
    codes={m[2] for m in _TRACKING.finditer(shipping)}
    if len(codes)!=1:return None
    status=''
    for line in (head,*body.splitlines()[:8]):
        if _SKIP.search(line):continue
        status=next((name for name,rx in _RULES if rx.search(line)),'')
        if status:break
    if not status:return None
    return codes.pop(),status,{(m[1].casefold(),m[2].upper()) for m in _MERCHANT_ORDER.finditer(text)}


def attach(report,rows,confirmed):
    """По одному отправлению на пару перевозчика и номера. В HTML номера не нужны."""
    groups=defaultdict(dict)
    for row in rows:
        if not row.get('id'):continue
        sender=row.get('sender') or ''
        if not sender.rstrip(' >').lower().endswith(_HOSTS):continue
        host=newsletters.address(sender).partition('@')[2]
        brand=_classify(host,'')
        if not brand or brand[0] not in _CARRIERS:continue
        if not templates.safe_header(row) or health.is_health(row):continue
        day=row.get('date','')
        try:
            if date.fromisoformat(day).isoformat()!=day or day>report['asof']:continue
        except (ValueError,TypeError):
            continue
        info=_notice(row)
        if not info:continue
        number,status,orders=info
        src=key('mail',str(row['id']))
        groups[brand[0],number][src]=(day,status,orders)
        report.setdefault('sources',{})[src]=dict(domain=host,date=day,subject='Статус отправления',body=bool(row.get('text')))
    if not groups:return
    sellers={shop.casefold():shop for shop,_ in confirmed.values()}
    purchases=set(confirmed.values())
    for (carrier,_),history in groups.items():
        sources=sorted(history,key=lambda s:(history[s][0],_RANK[history[s][1]],s))
        updates=[]
        refs=set()
        for src in sources:
            day,status,orders=history[src]
            refs.update(orders)
            if not updates or _RANK[status]>_RANK[updates[-1]['status']]:
                updates.append(dict(date=day,status=status,source=src))
        seller=''
        if len(refs)==1:
            name,number=refs.pop()
            shop=sellers.get(name)
            if shop and (shop,key('purchase',shop,number)) in purchases:seller=shop
        report['shopRecords'].append(dict(title=carrier,kind='shipment',date=updates[0]['date'],category='Покупки',
            status=updates[-1]['status'],sources=sources,updates=updates,summary=seller,amount=None,currency=''))
