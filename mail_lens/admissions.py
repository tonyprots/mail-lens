"""Билеты на посещение. Формат документа и место проверяются независимо."""
from __future__ import annotations

import re
from datetime import date

from . import culture
from .intake import key
from .finance.extract import _ORDER
from .life.international import CLOCK_PATTERN, time_value

# Справочник даёт подсказку для коротких подтверждений. Вне справочника
# нужно сочетание предмета покупки и признака выдачи билета.
VENUE_TYPES = {'Выставки','Парки развлечений','Развлечения'}
GENRES = (
    ('Парки развлечений', r'парк\w* (?:аттракционов|развлечений)|тематическ\w* парк|(?:theme|amusement|water) park|parc d.attractions|parque de atracciones|freizeitpark'),
    ('Развлечения', r'океанариум\w*|аквариум\w*|зоопарк\w*|планетари\w*|аквапарк\w*|zoo|aquarium|planetarium|observatory|observation deck|botanical garden|биопарк\w*|смотров\w+ площадк\w*|ботаническ\w* сад\w*'),
    ('Выставки', r'музе(?:й|я|е|ю|ем|и|ев)|галере[яиюе]|выставк\w*|экспозици\w*|museums?|musées?|museos?|museu|exhibition|exposition|gallery|galleries|gallerie|galerie|exposición|ausstellung'),
    ('Театр', r'theatre|theater|opera|ballet|théâtre|opéra|teatro'),
    ('Концерты', r'concerts?|concierto|konzert'),
    ('Кино', r'cinema|cinéma|movie screening'),
    ('Экскурсии', r'guided tour|visite guidée|visita guiada|führung'),
    ('Фестивали', r'festival'),
)
RULES = [(name,re.compile(r'\b(?:'+rx+r')\b',re.I)) for name,rx in GENRES]
TICKET=re.compile(r'\b(?:e[ -]?)?tickets?\b|\badmission\b|billets?\b|entradas?\b|eintrittskarte\w*|входн\w* билет\w*|электронн\w* билет\w*|ваши? билет\w*|билет\w* (?:на|в|для)\b',re.I)
ISSUED=re.compile(
    r'\b(?:your (?:\w+[ -]){0,6}(?:tickets?|admission|passes?)|e[ -]?tickets?|tickets? (?:attached|issued|confirmed)|'
    r'thank you for (?:your )?(?:ticket order|booking|purchase)|(?:booking|order|reservation|ticket) (?:\S+ ){0,3}(?:confirmed|confirmation)|'
    r'(?:votre|vos) (?:e-)?billets?|confirmation de (?:votre )?(?:commande|réservation)|commande confirmée|'
    r'(?:sus|tus) entradas|reserva confirmada|ihre? (?:tickets?|eintrittskarten?)|buchungsbestätigung|'
    r'ваши? (?:входн\w* |электронн\w* )?билет\w*|электронн\w* билет\w*|билет\w* (?:оформлен\w*|куплен\w*|во вложении)|'
    r'(?:заказ|бронирование|бронь) (?:\S+ ){0,2}подтвержд\w*)\b',re.I)
PAYMENT=re.compile(r'\b(?:amount paid|total paid|payment (?:was |is )?(?:successful|received|confirmed)|you paid|receipt|'
                   r'montant payé|total payé|paiement (?:accepté|confirmé)|оплачен\w*|оплатили|плат[её]ж прош[её]л|кассовый чек|чек прихода)\b',re.I)
NEGATIVE=re.compile(r'\b(?:payment (?:was |is )?(?:failed|pending|declined|unsuccessful)|not (?:yet )?(?:confirmed|paid)|'
                     r'pending confirmation|paiement (?:refusé|en attente)|refunded|awaiting payment|amount due(?!\s*:?\s*(?:[a-z]{3}\s*)?0(?:[,.]00)?(?:\s|$))|unpaid|'
                     r'payment (?:has been |was |is )?(?:cancelled|canceled|voided|not received|required|refused)|'
                     r'(?:waiting for|complete (?:your )?) ?payment|left (?:these |your )?tickets in (?:your |the )?cart|'
                     r'(?:booking|order|reservation) (?:was |is |has been )?(?:declined|refused|rejected)|'
                     r'служб\w* поддержки|обращение принято|плат[её]ж (?:не прош[её]л|отмен[её]н|отклон[её]н)|'
                     r'(?:заказ|бронь|бронирование) (?:не подтвержд[её]н[ао]?|отклон[её]н[ао]?)|'
                     r'gift (?:card|voucher)|voucher code|membership|parking|h[oô]tel|restaurant|boarding pass|support tickets?|'
                     r'souvenirs?|entrées? en vente|boutique|car park|станци[яию]|train station|bus station|metro station|'
                     r'university|admission (?:fee for application|application)|price list|прайс-лист|стоимость входа от|'
                     r'flight|train tickets?|rail(?:way)? tickets?|bus tickets?|museum (?:store|shop)|gift shop|сувенир\w*|магазин\w* музея|'
                     r'подписк\w*|подарочн\w* сертификат|не оплачен\w*|оплатите|ожидает оплаты|оплата не прошла)\b',re.I)
OFFER=re.compile(r'\b(?:book now|buy (?:your )?tickets|tickets? (?:on sale|from)|special offers?|newsletter|early bird|'
                 r'discount|last chance|save up to|subscribe|offre spéciale|réservez|billets? en vente|achetez|promo code|'
                 r'промокод|скидк\w*|купите|приглашаем|в продаже|успейте|забронируйте)\b',re.I)
CANCEL=re.compile(r'\b(?:(?:booking|order|tickets?|reservation)(?: *(?:number |reference |# *)?[\w-]*\d[\w-]*)?'
                  r' (?:was |were |is |are |has been |have been )?(?:cancelled|canceled|refunded)|cancel+ation (?:of your (?:booking|order)|confirmed)|'
                  r'refund (?:completed|issued)|annulation confirmée|(?:commande|réservation) annulée|'
                  r'отмена заказа|(?:заказ|билеты?|бронь|бронирование) (?:[№#]?\s*[\w-]*\d[\w-]* )?(?:отмен[её]н[аыо]?|аннулирован\w*))\b',re.I)
_CONDITION=re.compile(r'\b(?:if|unless|in case|should|если|в случае|si|en cas de)\b[^.!?;\n]{0,80}$',re.I)


def cancelled(text):
    return any(not _CONDITION.search(text[max(0,m.start()-90):m.start()]) for m in CANCEL.finditer(text))


_ORDER_PLAIN=re.compile(r'^(?:оплачен )?заказ\s+(\d{3,20})(?:\s+(?:оплачен|отмен[её]н))?[.!]?$',re.I)


def order_in_subject(subject):
    match=_ORDER_PLAIN.fullmatch(subject.strip())
    return match[1] if match else ''


def order_numbers(text,subject=''):
    """Без знака номера принимаем только полную тему письма кассы."""
    words=' '.join(text.casefold().replace('ё','е').split())
    refs={m[1] for m in _ORDER.finditer(words) if len(m[1])>=3}
    if plain:=order_in_subject(subject):refs.add(plain)
    return refs


def reference(text,subject=''):
    refs=order_numbers(text,subject)
    return key('venue-order',refs.pop()) if len(refs)==1 else ''


def issuer(host):
    brand,_=culture.provider(host)
    return culture.CULTURE_BRANDS[brand].split()[0] if brand else host


def link_receipts(report,evidence):
    """Связать отдельную оплату с билетом. Совпадения цены и дня недостаточно."""
    lookup={}
    def ref(src):
        if src not in lookup:
            if src not in evidence:return None
            item,host,_,_,subject,_=evidence[src]
            number=reference(item.words[:12000],subject)
            lookup[src]=(issuer(host),number) if number else None
        return lookup[src]

    index={}
    for e in report['events']:
        if not e.get('ticket') or e['kind'] not in {'culture','cinema','excursion'}:continue
        for src in e['sources']:
            if code:=ref(src):
                index.setdefault(code,{})[e['id']]=e
    if not index:return
    for op in report['operations']:
        if op.get('event') or op['category']=='Подписки':continue
        refs={code for src in op['sources'] if (code:=ref(src))}
        if len(refs)!=1:continue
        matches=index.get(refs.pop(),{})
        if len(matches)==1:
            event=next(iter(matches.values()))
            day=event['date'] if event['status'] in {'planned','changed'} else ''
            op.update(event=event['id'],event_date=day,category={'cinema':'Кино','excursion':'Экскурсии'}.get(event['kind'],'Культура'))
            if event.get('specific'):op['title']=event['title']


def genre(text):
    return next((name for name,pattern in RULES if pattern.search(text)),'')


_ENTRY=re.compile(r'\b(?:general admission|admission tickets?|entry tickets?|billets? d.entrée|входн\w* билет\w*)\b',re.I)
_DESTINATION=re.compile(r'\bбилет(?:ы)? в (.{2,85}?)(?:[.!]|[,.]? заказ\b|$)',re.I)


def _known_place(subject):
    match=_DESTINATION.search(subject)
    if match and culture.venue_hint(match[1])[0]:return match[1]
    return ''


def applies(text,specialty):
    head=text[:1200]
    return bool(specialty in VENUE_TYPES or genre(head) or _known_place(head.partition('\n')[0]) or re.search(
        r'\badmission\b|\bentry tickets?|billets?\b|входн\w* билет\w*|eintrittskarte\w*|entradas?\b|'
        r'\b(?:venue|event|lieu|место посещения)\s*[:—]',head,re.I))


def blocked(text):
    return bool(NEGATIVE.search(text[:1100]) or cancelled(text) or OFFER.search(text[:180]))


def payment_hint(words):
    """Оплата входа без даты может попасть в расходы даже при отсутствии события."""
    head=words[:900]
    if not TICKET.search(head) or not PAYMENT.search(head) or blocked(head):return ''
    return {'Выставки':'Билет в музей или на выставку','Парки развлечений':'Билет в парк развлечений',
            'Развлечения':'Входной билет','Театр':'Билет в театр','Концерты':'Билет на концерт',
            'Фестивали':'Билет на фестиваль'}.get(genre(head),'Входной билет' if _ENTRY.search(head) else '')


def candidate(subject,local,specialty,attached):
    """Только отбор для чтения. Слово ticket встречается и в обращениях в поддержку."""
    if CANCEL.search(subject):return True
    if OFFER.search(subject) or NEGATIVE.search(subject):return False
    if attached and ISSUED.search(subject) and re.search(r'\b(?:booking|réservation|reserva|buchungsbestätigung)\b',subject,re.I):return True
    if specialty in VENUE_TYPES and (attached or TICKET.search(subject) or PAYMENT.search(subject)
            or re.search(r'\b(?:commande|booking|order|confirmation|réservation|achat)\b',subject,re.I)):return True
    if TICKET.search(subject) and (attached or ISSUED.search(subject) or genre(subject)):return True
    if genre(subject) and (attached or ISSUED.search(subject) or PAYMENT.search(subject)):return True
    return bool(re.match(r'^(?:tickets?|boxoffice|billetterie|etickets?|admissions?|reservations?)\b',local)
                and (ISSUED.search(subject) or PAYMENT.search(subject) or attached and reference(subject)))


_MONTHS={}
for names in ('january february march april may june july august september october november december',
              'janvier février mars avril mai juin juillet août septembre octobre novembre décembre',
              'января февраля марта апреля мая июня июля августа сентября октября ноября декабря',
              'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre',
              'januar februar märz april mai juni juli august september oktober november dezember'):
    for i,name in enumerate(names.split(),1):
        _MONTHS[name]=_MONTHS[name[:3]]=i
_VISIT=re.compile(
    r'\b(?:valid on|visit date|date of (?:your )?(?:visit|admission|entry)|entry date|event date|visit scheduled for|'
    r'admission date|entry|date de (?:la )?visite|date d.entrée|créneau de visite|valable le|fecha de (?:visita|entrada)|'
    r'besuchsdatum|einlass am|дата (?:и время )?(?:визита|входа|посещения|мероприятия|сеанса)|сеанс|начало сеанса|время посещения)'
    r'\s*[:–—-]?\s*(?:(?:mon|tue|wed|thu|fri|sat|sun|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\w*,?\s+)?'
    r'(?:(\d{4})-(\d\d)-(\d\d)|(\d{1,2})[ /.-] ?(?:de )?([^\W\d_]+|\d{1,2})[ /.,-]+(?:de )?(\d{4})|'
    r'([^\W\d_]+) (\d{1,2})(?:st|nd|rd|th)?[,]? (\d{4}))\b',re.I)
_TIME=re.compile(r'(?:entry time|visit time|time slot|admission time|heure d.entrée|время (?:посещения|входа|сеанса))\s*[:—-]?\s*'
                 + CLOCK_PATTERN,re.I)
_NEAR_TIME=re.compile(r'^[ ,T]*(?:(?:в|at|à) )?' + CLOCK_PATTERN,re.I)
_START_TIME = re.compile(
    r'\b(?:начало(?: концерта| сеанса| спектакля| мероприятия| экскурсии)?|время начала|'
    r'showtime|(?:event|show|concert|performance) starts?|start time|starts at)'
    r'\s*[:—-]?\s*(?:(?:в|at)\s+)?' + CLOCK_PATTERN, re.I)


def start_times(text):
    """Явное начало представления имеет приоритет над открытием дверей и сбором."""
    return {value for match in _START_TIME.finditer(text) if (value := time_value(match))}


def visit(text,posted):
    days=set()
    times=set()
    for m in _VISIT.finditer(text):
        try:
            if m[1]:year,month,day=m[1],m[2],m[3]
            elif m[4]:year,month,day=m[6],m[5],m[4]
            else:year,month,day=m[9],m[7],m[8]
            number=int(month) if month.isdigit() else _MONTHS[month.casefold()]
            day=date(int(year),number,int(day))
            if -1<=(day-date.fromisoformat(posted)).days<=730:days.add(day.isoformat())
            if t:=_NEAR_TIME.match(text[m.end():m.end()+24]):times.add(time_value(t))
        except (ValueError,KeyError):continue
    times.update(time_value(t) for t in _TIME.finditer(text))
    times = start_times(text) or times
    if len(days)!=1:return '',''
    return days.pop(),times.pop() if len(times)==1 else ''


_VENUE=re.compile(r'^(?:venue|museum|park|location|site|attraction|lieu|musée|recinto|lugar|ort|место проведения|площадка|музей|место посещения)\s*[:—]\s*(.+)',re.I)
_EVENT=re.compile(r'^(?:event(?: name)?|exhibition|show|spectacle|événement|название (?:выставки|мероприятия)|мероприятие|выставка)\s*[:—]\s*(.+)',re.I)
_CITY=re.compile(r'^(?:city|ville|ciudad|stadt|город)\s*[:—]\s*([^\W\d_][^\d:;|,]{1,49})$',re.I)
_NOT_TITLE=re.compile(r'\b(?:order|booking|payment|receipt|visit date|date of|your|visitor|guest|name|email|telephone|'
                      r'contact|passenger|ticket holder|attendee|номер|посетитель|фио|инн|покупатель|телефон|адрес|кассир|'
                      r'total|цена|сумма|оплата|приход|билет\w*|tickets?|billets?|admission)\b|@|[<>]|https?:|[0-9]{4,}',re.I)
PERSONAL=re.compile(r'\b(?:dear|welcome|hello|customer|buyer|client|ref|reference|pin|phone|passcode|holder|attendee|'
                    r'mr|ms|mrs|mme|mademoiselle|monsieur|madame|bonjour|cher|chère|nom|prénom|titulaire|'
                    r'здравствуйте|привет|уважаем\w*|спасибо|имя|фамилия|гост[ьяю]|клиент\w*|получатель|'
                    r'держател\w*|владелец|зритель|участник|пин|шифр|паспорт|заказчик)\b',re.I)


def _label(value,clean_name):
    if _NOT_TITLE.search(value) or PERSONAL.search(value) or re.search(r'[:;|/!?#№]|[a-zа-я]+-\d',value,re.I):
        return ''
    return clean_name(value)


_QTY=re.compile(r'\b(?:number of tickets|quantity|tickets|billets|количество билетов)\s*:\s*([1-9]\d?)\b',re.I)


def parse(row,mid,brand,specialty,body,clean_name):
    """Нет названия без опоры на поле документа. Нет даты по дате покупки."""
    subject=row.get('subject') or ''
    body=re.split(r'(?im)^(?:you may also like|recommended for you|vous aimerez|рекомендуем|похожие события)\b',body[:12000],maxsplit=1)[0]
    text=' '.join((subject+' '+body).split())
    if not (TICKET.search(text) or specialty in VENUE_TYPES or genre(text[:600])):return None
    if blocked(text):return None
    start,clock=visit(text,row['date'])
    if not (ISSUED.search(text) or PAYMENT.search(text) and TICKET.search(text)
            or start and TICKET.search(text) and (row.get('attachment') or genre(text[:600]))):return None
    if not TICKET.search(text) and not start:return None
    if not start and not ISSUED.search(text):return None
    title=venue=city=''
    lines=[x.strip() for x in body.splitlines()[:48] if x.strip()]
    for line in lines:
        if m:=_CITY.fullmatch(line):
            if re.fullmatch(r"[^\W\d_]+(?:[ ’'-][^\W\d_]+){0,4}",m[1]):city=_label(m[1],clean_name)
        if m:=_VENUE.fullmatch(line):
            venue=venue or _label(m[1],clean_name)
        elif m:=_EVENT.fullmatch(line):
            title=title or _label(m[1],clean_name)
    if not venue and specialty not in VENUE_TYPES:
        for line in lines[:7]:
            if _EVENT.match(line) or _VENUE.match(line) or _CITY.match(line):continue
            if (3<=len(line)<=88 and len(line.split())<=8 and not _VISIT.search(line)
                    and any(rx.match(line) or any(m.end()==len(line) for m in rx.finditer(line)) for _,rx in RULES)):
                # В кавычках — собственное имя. Не обрезаем закрывающую кавычку в названии.
                quoted=re.fullmatch(r'(?:музей|галерея|парк развлечений) [«“"]([^»”"]+)[»”"]',line,re.I)
                venue=_label(quoted[1] if quoted else line,clean_name)
                if venue:break
    if not title and (m:=re.search(r'\b(?:выставк\w*|концерт\w*|фестиваль|спектакль) [«“"]([^»”"\n]{2,85})[»”"]',subject,re.I)):
        title=_label(m[1],clean_name)
    if not venue and (m:=re.search(r'\b(?:парк(?:\w*) (?:аттракционов|развлечений)|музе[йя]|галере[юя]) [«“"]([^»”"\n]{2,85})[»”"]',subject,re.I)):
        venue=_label(m[1],clean_name)
    venue=venue or _known_place(subject) or (brand if specialty in VENUE_TYPES else '')
    hint,known_city=culture.venue_hint(venue)
    if venue and not hint:
        hint,known_city=culture.venue_hint(re.sub(r'^(?:музей|museum|musée)\s+','',venue,flags=re.I))
    tag=genre(title) or genre(venue) or hint or genre(text[:650]) or specialty
    entry=bool(_ENTRY.search(text[:650]) and start)
    if not tag and (entry or venue and (title or re.search(r'\badmission\b',text,re.I))):tag='Без категории'
    if not tag or not (venue or title or start and TICKET.search(text)):return None
    if not brand and not (genre(text[:650]) or hint or entry or venue and start):return None
    label=title or venue or ('Входной билет' if tag=='Без категории' else tag)
    marker=reference(text) or 'copy:'+key('tickets',label,row['date'],' '.join(body.casefold().split()) or text)
    kind={'Кино':'cinema','Экскурсии':'excursion'}.get(tag,'culture')
    event=dict(id='event-'+key('show',mid,label,start,clock),kind=kind,title=label,date=start,end='',time=clock,
               city=city or known_city,origin='',show_kind=tag,venue=venue,booked=row['date'],provider=brand or venue or tag,
               specific=bool(venue or title),sources=[mid],status='planned' if start else 'review',ticket=True)
    counts=set(_QTY.findall(text))
    if len(counts)==1:event['ticket_count']=int(counts.pop())
    return [event],marker
