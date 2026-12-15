"""Чеки от посредников и уже распознанные билеты. Номера остаются в памяти."""
from collections import defaultdict
from datetime import date
import re

from .. import culture, memberships, shows
from ..intake import key, text_only
from ..life import international, providers
from ..life.read import order_references, excluded_provider

_SHOWS={'culture','cinema','excursion'}
_TRAVEL={'flight','train','transport','hotel'}
_PROVIDERS={'Ticketscloud':('тикетсклауд','тикетс клауд'),'Qtickets':('кьютикетс',)}
_ITEM=re.compile(r'(?im)^[ \t]*(?:(?:№[ \t]*)?(\d{1,15})[.:)][ \t]*)?(?:электронный |входной )?билет'
                 r'(?:[ \t]*:[ \t]*|[ \t]+на[ \t]+(?!\d\d[./]\d\d|поезд\b|самол[её]т\b|автобус\b))([^\n]{2,240})')
_TARIFF=re.compile(r'\bзаказ[ау]?\s*[:№#]?\s*([a-z0-9]{6,12})\s*\(тариф\)',re.I)
_TRAVEL_KIND={
    'train':re.compile(r'\b(?:ржд|ж/д|железнодорожн\w*|поезд[ауе]?|rail|train)\b',re.I),
    'flight':re.compile(r'\b(?:авиабилет\w*|авиаперевозк\w*|рейс[ау]?|перел[её]т\w*|flight|airlines?|airways|pnr)\b',re.I),
    'hotel':re.compile(r'\b(?:проживани[ея]|гостиниц\w*|отел[еяь]|размещени[ея]|hotel|accommodation)\b',re.I),
    'transport':re.compile(r'\b(?:автобус\w*|bus)\b',re.I),
}
_SERIAL=re.compile(r'(?<!\d)\d{14}(?!\d)')
_RAIL_LINE=re.compile(r'\bбилет[ауы]?\s+(?:ржд\s+)?(?:документ\s+)?№\s*(\d{14})(?!\d)',re.I)


def _words(value):
    return ' '.join(re.findall(r'\w+',value.casefold().replace('ё','е')))


def _text_by_source(report,rows):
    wanted={s for group in ('events','operations') for entry in report[group] for s in entry['sources']}
    texts={}
    for row in rows:
        if not row.get('id') or row.get('medical') or row.get('sent'):continue
        src=key('mail',str(row['id']))
        if src in wanted:
            texts[src]=str(row.get('subject') or '')[:480]+'\n'+text_only(row.get('text') or '')
    return texts


def _references(text):
    codes=set(order_references(text))
    if ref:=international.reference(text):codes.add(ref)
    if ref:=_TARIFF.search(text):codes.add(ref[1].upper())
    return {code for code in codes if len(code)>=6 and any(c.isdigit() for c in code)}


def _show_match(event,body,items,day,report,words,texts):
    title=_words(event['title'])
    if len(title)<4:return False
    if items:
        # Берём только наименование до сектора или тарифа. Разные события в чеке
        # нельзя объединять из-за общего начала названий.
        if any(not _item_matches(title,line) for _,line in items):
            return False
    elif (' '+title+' ') not in words:return False
    provider=event.get('provider') or ''
    brands={culture.provider(report['sources'].get(src,{}).get('domain',''))[0] for src in event['sources']}
    if provider in culture.CULTURE_BRANDS:brands.add(provider)
    names=[name for brand in brands if brand for name in (brand,*_PROVIDERS.get(brand,()))]
    same=any(' '+_words(name)+' ' in words for name in names)
    if items and same:
        order_ids={ref for src in event['sources']
                   if (ref:=shows.order_in_subject(texts.get(src,'').partition('\n')[0]))}
        line_ids={code for code,line in items if len(code)>=6}
        if order_ids and line_ids:
            return len(line_ids)==1 and line_ids<=order_ids
        return any(abs((day-date.fromisoformat(report['sources'][src]['date'])).days)<=2
                   for src in event['sources'] if src in report['sources'])
    return bool(shows.receipt_ticket_count(body,event))


def _item_matches(title,line):
    # Запятая может быть частью названия. Проверяем его целиком или до последнего тарифа.
    return _words(line)==title or _words(line.rpartition(',')[0])==title


def _ticket_purchase(body,items):
    """Если самого билета нет, определяем назначение чека без создания события."""
    words=' '+_words(body)+' '
    sellers={brand for brand in culture.CULTURE_BRANDS
             if any(' '+_words(name)+' ' in words for name in (brand,*_PROVIDERS.get(brand,()))
                    if len(_words(name))>=5)}
    if len(sellers)!=1:return None
    seller=sellers.pop()
    titles={shows._name(line.split(',')[0]) for _,line in items}
    if len(titles)==1:
        title=titles.pop()
        # Название вне подтверждённого билета используем лишь с явным жанром.
        if title and shows.event_genre(title) and not re.search(r'\d{5}|[№@/]',title):
            return (title,'Культура')
    return (seller+' · Билеты','Культура')


def _itinerary(events,op):
    """Один чек за несколько участков остаётся одним расходом без произвольной даты."""
    legs=sorted(events,key=lambda e:(e['date'],e.get('time','')))
    if len({e['kind'] for e in legs})!=1 or legs[0]['kind'] not in ('flight','train'):return
    if not all(e.get('origin') and e.get('city') for e in legs):return
    if any(a['city']!=b['origin'] for a,b in zip(legs,legs[1:])):return
    title=' → '.join([legs[0]['origin']]+[e['city'] for e in legs])
    if len(title)<=95:
        op.update(category='Дорога',title=('Поезд' if legs[0]['kind']=='train' else 'Перелёт')+' · '+title)


def link_receipts(report,rows):
    """Используем существующие события. Цена и близость дат не доказывают связь."""
    if not report['operations']:return
    texts=_text_by_source(report,rows)
    cinema=defaultdict(list)
    for event in report['events']:
        if event['kind']=='cinema':
            cinema[_words(event['title']),event['date'],event['time']].append(event)
    shows_by_id={}
    shows_by_word=defaultdict(set)
    travel={}
    index=defaultdict(set)
    serials=defaultdict(set)
    for event in report['events']:
        if event['status'] not in ('planned','changed') or not event.get('date'):continue
        ident=event['id']
        if event['kind'] in _SHOWS and event.get('specific') and event.get('ticket'):
            shows_by_id[ident]=event
            first=_words(event['title']).partition(' ')[0]
            if first:shows_by_word[first].add(ident)
        if event['kind'] not in _TRAVEL:continue
        travel[ident]=event
        for src in event['sources']:
            host=report['sources'].get(src,{}).get('domain','')
            if excluded_provider(host):continue
            text=texts.get(src,'')
            for code in _references(text):
                index[event['kind'],code].add(ident)
            if event['kind']=='train' and providers.service(host)[0]=='rzd.ru':
                for serial in _SERIAL.findall(text):
                    serials[serial].add(ident)
    counts=defaultdict(dict)
    for op in report['operations']:
        if op.get('event') or op['category']=='Подписки' or op['status']!='confirmed' or op['amount']<=0:continue
        matches=set()
        quantities=set()
        purchases=set()
        rail_group=False
        films={}
        for src in op['sources']:
            host=report['sources'].get(src,{}).get('domain','')
            if not memberships._PROCESSOR.search(host):continue
            body=texts.get(src,'')
            if not body:continue
            if 'к/ф' in body.casefold() and (film:=shows.cinema_receipt(body,op['date'],src)):
                films[_words(film['title']),film['date'],film['time']]=film
                continue
            items=_ITEM.findall(body)
            if items or re.search(r'\bбилет\s+на\s+\d\d[./]\d\d',body,re.I):
                words=' '+_words(body)+' '
                if items and (purchase:=_ticket_purchase(body,items)):purchases.add(purchase)
                candidates={ident for word in words.split() for ident in shows_by_word.get(word,())}
                for ident in candidates:
                    event=shows_by_id[ident]
                    if _show_match(event,body,items,date.fromisoformat(op['date']),report,words,texts):
                        matches.add(ident)
                        count=shows.receipt_ticket_count(body,event)
                        if count:quantities.add(('',count))
                        elif items and all(code for code,_ in items) and len({code for code,_ in items})==1:
                            if len(re.findall(r'(?im)^\d{1,15}[.:] +билет:[^\n]+\n1 +[xх×*] +\d+',body))==len(items):
                                quantities.add((items[0][0],len(items)))
                continue
            numbers=set(_RAIL_LINE.findall(body)) if 'ржд' in body.casefold() else set()
            if numbers:
                # На одном бланке могут быть билеты туда и обратно.
                if any(not serials[n] for n in numbers):continue
                groups={frozenset(serials[n]) for n in numbers}
                if len(groups)==1:
                    hits=groups.pop()
                    matches.update(hits)
                    rail_group=len(hits)>1 and len(numbers)>=len(hits) and len({
                        s for i in hits for s in travel[i]['sources']
                    })==1
                continue
            codes=_references(body)
            if len(codes)!=1:continue
            for kind,rule in _TRAVEL_KIND.items():
                if not rule.search(body):continue
                for code in codes:
                    if code.isdigit() and len(code)<9:continue
                    matches.update(index.get((kind,code),()))
        if len(films)==1 and not matches:
            session,film=films.popitem()
            if not cinema[session]:
                cinema[session].append(film)
                report['events'].append(film)
            if len(cinema[session])==1:
                show=cinema[session][0]
                if show['status'] in ('planned','changed'):
                    op.update(event=show['id'],event_date=show['date'])
        elif len(matches)==1:
            ident=matches.pop()
            event=shows_by_id.get(ident) or travel[ident]
            op.update(event=ident,event_date=event['date'])
            if len(quantities)==1:counts[ident][op['id']]=quantities.pop()
        elif len(matches)>1 and rail_group and matches<=travel.keys():
            _itinerary([travel[i] for i in matches],op)
        elif not matches and len(purchases)==1 and (op['category'] in (
                'Без категории','Билеты','Услуги','Нужно уточнить покупку','Продавец не определён')
                or op['category']=='Культура' and op.get('title','').endswith(' · Билеты')):
            op['title'],op['category']=purchases.pop()
    for ident,known in counts.items():
        event=shows_by_id[ident]
        codes={code for code,n in known.values() if code}
        total=sum(n for code,n in known.values())
        if total>=100:continue
        if len(known)==1:
            if not event.get('ticket_count'):event['ticket_count']=total
        elif len(known)==len(codes)==len(event['sources']):
            event['ticket_count']=max(total,event.get('ticket_count',0))
