"""Отчёты городских перевозчиков и проката."""
from __future__ import annotations

import re
from .. import health, newsletters, profile, retail
from ..intake import key, normalize
from . import taxi
from .extract import extract, _prices, _MONEY, _CURRENCIES

_CARS = {'Ситидрайв','Яндекс Драйв','BelkaCar','Делимобиль','Cars7','RentRide'}
_TAXI = {'Ситимобил','Таксовичкоф','Максим','Uber','Gett','Bolt','Яндекс Go'}
_CYCLES = {'Велобайк','nextbike','Donkey Republic','Citi Bike','velOH','Villo','Vélib','VéloV','JCDecaux',
           'GRAOULIB','Velo Antwerpen'}
_NETWORKS = {'velOH':re.compile(r"\bv[eé]l[ ’'-]?oh\b"), 'Villo':re.compile(r'\bvillo\b'),
             'Vélib':re.compile(r'\bv[eé]lib\b'), 'VéloV':re.compile(r"\bv[eé]lo[ ’'-]?v\b")}
_RENT = _CYCLES | {'Whoosh','МТС Юрент','Lite','Lime','TIER','Dott','Voi','Bird','Spin','Beryl'}
_DIRECT_PROVIDERS = _RENT | _CARS | {'Bolt'}
_PASS = re.compile(r'\b(?:lime ?pass|lime ?prime|bolt plus|voi ?pass|tier ?pass|dott ?pass|bird ?pass|'
                   r'ride pass|day pass|monthly pass|membership|subscription|проездн[а-я]*|абонемент\w*|подписк\w*|'
                   r'abonnement\w*|forfait|monatsabo|jahresabo|fahrkarte|tageskarte|pass (?:24 ?h|journée|mensuel)|'
                   r'(?:dag|week|maand|jaar)(?:pas|kaart))\b')
_WARNING = re.compile(r'\bparking warning (?:for|about|on) your (?:last|recent) (?:lime )?(?:ride|trip)\b')
_SHORT_PASS = re.compile(r'\b(?:day(?: or week)?|week|24[ -]?h(?:ours?)?|7[ -]?days?) pass\b')
_ACCESS = re.compile(r'\b(?:confirmation|confirmed|activated)\b')
_OVERAGE = re.compile(r'\b(?:over[ -]?consumption|overage|excess (?:time|usage)|extra time)\b')
_CHARGE = re.compile(r'\b(?:we charge(?: you)?|we have charged you|you were charged) *[:–—-]? *')
_VOID = re.compile(r'\b(?:refund\w*|cancel\w*|declined|failed|not confirmed|not activated|expired|revoked)\b')
_INCENTIVE = re.compile(r'\b(?:invite\w*|invitation|referral|join|free rides?|rides? for free|credit offer|'
                        r'your next (?:ride|trip)|upcoming ride|discount|payment failed|card declined|pre.?authori[sz]ation|'
                        r'wallet top[ -]?up|recap|this year|this week|this month|year in review|'
                        r'recharge de (?:votre |mon )?compte|prochain trajet|offre|réduction|guthaben aufladen|gutschein|'
                        r'volgende rit|korting|saldo opgewaardeerd|tegoed opwaarderen)\b')
_DIRECT = re.compile(r'\b(?:receipt|invoice|ride details|trip details|your (?:lime |bolt )?(?:ride|trip)|'
                     r'your (?:lime |bolt )?(?:e[ -]?)?(?:bike|scooter) (?:ride|trip)|'
                     r'votre (?:trajet|course|location|reçu|facture)|récapitulatif (?:du|de votre) trajet|'
                     r'(?:deine|ihre) fahrt|mietbeleg|rechnung|(?:je|jouw|uw) rit|ritoverzicht|ritgegevens|'
                     r'поездк[аеуи]|квитанция|чек)\b')
_SKIP = re.compile(r'^(?:re|ответ|fw|fwd):|подписк|абонемент|промокод|скидк|бонус|попробуй|закажит|вас жд'
                   r'|заправк|удержани|залог|депозит|штраф|возврат|корректиров|отмен|брон|доставк|курьер|чаев'
                   r'|оцените|задолжен|взыскан|безопасност|дайджест|за (?:день|месяц|неделю|год)|отчет о поездках'
                   r'|subscription|promo|offer\b|delivery|cancel|deposit|refund|reservation|scheduled|upcoming|tip\b'
                   r'|\b(?:monthly|weekly|yearly|annual)\b')
_STOP = re.compile(r'(?:поездка|аренда|заказ) (?:была? )?(?:отменен|не состоял)|'
                   r'возврат прихода|приход возврат|чек коррекции|отмена поездки|(?:ride|trip|rental) (?:was |is )?(?:cancel|not completed)|'
                   r'(?:vélo|trajet) (?:non |pas )(?:terminé|restitué|retourné)|nicht zurückgegeben|'
                   r'niet (?:teruggebracht|ingeleverd|beëindigd)|trajet annulé|rit geannuleerd')
_REPORT = re.compile(r'\b(?:отчет (?:о |об |по )?(?:вашей |завершенной )?(?:поездке|аренде)|итоги (?:вашей )?(?:поездки|аренды)|'
                     r'(?:ваша )?(?:поездка|аренда)(?: [^.!?]{1,65})? (?:завершена|завершилась|закончилась)|'
                     r'(?:вы |успешно )?завершили (?:аренду|поездку)|спасибо за (?:вашу )?поездку|'
                     r'(?:чек|квитанция) за (?:поездку|аренду)|акт (?:об окончании|завершения) аренды|'
                     r'(?:ride|trip|rental) (?:receipt|summary|completed|ended)|thanks for riding|'
                     r'(?:your )?(?:bike|bicycle) (?:has been |was )?(?:successfully )?returned|'
                     r'confirmation (?:du |de )(?:retour|restitution) (?:de votre |du )vélo|retour de votre vélo confirmé|'
                     r'vélo (?:a (?:bien )?été |bien )?(?:restitué|retourné|rendu)|(?:trajet|location) (?:est )?terminée?|'
                     r'vous avez (?:bien )?(?:rendu|restitué) votre vélo|confirmation de fin de location|'
                     r'(?:fahrt|ausleihe|miete) (?:ist )?beendet|fahrrad (?:erfolgreich )?zurückgegeben|'
                     r'fiets (?:is )?(?:goed |succesvol )?(?:teruggebracht|ingeleverd)|rit (?:is )?(?:beëindigd|afgelopen))\b')
_LEGACY = re.compile(r'\bваша (?:(?:дневная|ночная|вечерняя|утренняя) )?поездка(?: [^.!?]{1,55})? с (uber|gett)\b|'
                     r'\byour (?:\w+ ){0,3}(?:trip|ride) with (uber|gett|bolt)\b')
_NUMBER = re.compile(r'\b(?:поездк[аеуи]|аренд[аыуе]|заказ[ау]?|ride|trip|rental|trajet|location|fahrt|miete|rit)'
                     r'[ -]*(?:№|#|номер|id|number|n[°º]|nr\.?) *[:#]? *((?=[a-z0-9-]{0,62}\d)[a-z0-9][a-z0-9-]{2,63})\b')
_SCOOTER = r'(?:электро)?самокат\w*|(?:e[ -]?|electric )?scooter|trottinette|e[ -]?roller|e[ -]?step'
_BIKE = r'(?:электро)?велосипед\w*|велобайк|(?:e[ -]?|electric )?(?:bike|bicycle)|vélo|fahrrad|pedelec|fiets'
_CLASS = re.compile(r'\b(?:тариф|транспорт|аренда|прокат|поездка на|ride type|rental of|vehicle(?: type)?|'
                    r'тип транспорта|véhicule|fahrzeug|your (?:lime |bolt )?|riding (?:an? )?)\s*[:–—-]?\s*[«"]?'
                    rf'(?:(?P<bike>{_BIKE})|{_SCOOTER})\b')
_VEHICLE = re.compile(rf'\b(?:(?P<bike>{_BIKE})|{_SCOOTER})\b')
_ALTERNATIVES = re.compile(rf'\b(?:{_BIKE}|{_SCOOTER}) *(?:/|or |или |and |и ) *(?:{_BIKE}|{_SCOOTER})\b')
_TIME = re.compile(r'\b(?:время (?:в пути|аренды|поездки)|длительность|продолжительность|duration|mietdauer|'
                   r'fahrtdauer|ritduur|duur van (?:de |je |uw )?rit|durée(?: du trajet| de (?:la )?location)?)'
                   r'(?: (?:поездки|аренды))? *[:–—-]? *(?:(\d{1,2}):([0-5]\d):[0-5]\d\b|'
                   r'(?:(\d{1,3}) *(?:ч(?:ас\w*)?|hours?|heures?|std|h)\.? *)?(?:(\d{1,4}) *(?:мин\w*|min\w*|m)\b)?)')
_KM = re.compile(r'\b(?:пробег|расстояние|дистанция|длина маршрута|distance|strecke|entfernung|afstand)'
                 r'(?: поездки| parcourue)? *[:–—-]? *(\d{1,5}(?:[.,]\d{1,3})?) *(км|km|mi|miles?|м|m)\b')
_AMOUNT = re.compile(r'\b(?:итого(?: к оплате)?|стоимость(?: (?:поездки|аренды))?|'
                     r'(?:trip |ride |rental |grand )?total(?: fare| price| cost| paid| amount(?: paid)?| charged| ttc)?|'
                     r'ride cost|montant (?:total|du trajet)|gesamtbetrag|gesamtkosten|totaal(?:bedrag)?|ritprijs)\b *[:–—-]? *')
_PAID = re.compile(r'\b(?:списано|amount (?:paid|charged)|you paid|montant payé|bezahlt|betaald)\b *[:–—-]? *')
_RATE = re.compile(r' *(?:/|per |за |в |par |pro ) *(?:\d+ *)?(?:min\w*|мин\w*|hours?|ч\w*|km|км|mi)\b')
_PAIR = re.compile(r'\b(\d{1,4}(?:[.,]\d{1,3})?) *(?:км|km)\b[ ·•|,/-]{1,10}(\d{1,4}) *(?:мин\w*|min\w*)\b')
_MINUTES = re.compile(r'\b(\d{1,4}) *(?:minutes?|mins?|минут\w*|мин)\b')
_DISTANCE = re.compile(r'\b(\d{1,4}(?:[.,]\d{1,3})?) *(км|km|mi|miles?)\b')
_DOC_ID = re.compile(r'(?i:\b(?:receipt|invoice) *(?:number\b|no\b\.?|id\b|#) *[:#]? *)'
                     r'((?=[a-zA-Z0-9-]{0,62}\d)[a-zA-Z0-9][a-zA-Z0-9-]{2,62}|[A-Z]{5,16})\b')
_RECEIPT_FIELDS = re.compile(r'\b(?:фн|фд|фпд?|фискальный накопитель|фискальный признак)\b')
_CAR_RENTAL = re.compile(r'\b(?:каршеринг\w*|car[ -]?sharing|car rental|(?:аренд[аыуе]|прокат) (?:автомобил\w*|машин\w*)|'
                         r'(?:вид транспорта|транспорт|vehicle(?: type)?) *[:–—-] *(?:автомобиль|машина|car))\b')
_TAXI_RIDE = re.compile(r'\b(?:такси|taxi|cab ride)\b')
_PLAIN_RECEIPT = re.compile(r'(?:(?:ваш )?(?:кассовый |электронный |фискальный )?чек|(?:your )?receipt)'
                            r'(?: *(?:№|#|id|number) *[:#]? *[a-z0-9-]{3,63})?[.!]?')
_NOT_RIDE = re.compile(r'\b(?:отмен\w*|не (?:была? )?(?:заверш\w*|состоял\w*|оплачен\w*)|неудач\w*|отклон\w*|'
                       r'возврат\w*|штраф\w*|залог\w*|депозит\w*|доставк\w*|курьер\w*|предоплат\w*|'
                       r'fine|penalty|deposit|delivery|courier|unpaid|not (?:been )?(?:completed|paid)|in progress)\b')


def _provider(domain):
    brand=profile._classify(domain,'')
    return brand[0] if brand and brand[0] in _CARS | _TAXI | _RENT else ''


def _clean(text):
    return ' '.join(text.lower().replace('ё','е').replace('\u2011','-').replace('\u2010','-').split())


def _bike_notice(name,head):
    """Краткий доступ и доплата сами по себе не подтверждают отдельную поездку."""
    if name not in _CYCLES or name=='JCDecaux' or re.search(r'\b(?:receipt|invoice|renewal)\b',head):return ''
    if _OVERAGE.search(head) and re.search(r'\b(?:charge|fee)\b',head):return 'overage'
    if _SHORT_PASS.search(head) and _ACCESS.search(head):return 'pass'
    return ''


def pass_notice(domain,subject):
    head=_clean(subject)
    if not _PASS.search(head) or _INCENTIVE.search(head):return False
    name=_provider(domain)
    return name in _RENT | {'Bolt'} and not _bike_notice(name,head)


def _parking(name,head,body):
    """Письмо подтверждает пользование прокатом, но не дату и не число аренд."""
    if name!='Lime' or not _WARNING.search(head):return ''
    context=re.search(r'\b(?:on|during) your (?:last|recent) lime ride\b.{0,90}?\byour (?:lime )?'
                      r'(.{3,22}?) was (?:parked (?:incorrectly|improperly)|incorrectly parked)\b',body[:750])
    if not context:return ''
    if context[1]=='vehicle':return 'rental'
    kind=_VEHICLE.fullmatch(context[1])
    return ('bike' if kind['bike'] else 'scooter') if kind else ''


def _mention(name,head,body):
    mode=_parking(name,head,body)
    if mode:return dict(provider=name,mode=mode)
    kind=_bike_notice(name,head)
    if not kind or _VOID.search(head+' '+body[:900]):return None
    item=dict(provider=name,mode='bike',kind=kind)
    if kind=='pass':return item
    # Не переносим цену за минуту, условное начисление или несколько разных сумм.
    totals=set()
    for label in _CHARGE.finditer(body):
        # После суммы сервис может пояснять, когда действуют повышенные тарифы.
        if re.match(r'(?:[a-z]+ )?(?:extra|additional|higher) (?:rates?|fees?|costs?)\b'
                    r"(?:[ a-z'-]{0,40} rates?)?[.!?]",body[label.end():]):continue
        if re.search(r'\b(?:if|when|unless|whenever)\b[^.!?]{0,100}$',body[max(0,label.start()-110):label.start()]):return None
        money=_MONEY.match(body,label.end())
        if not money or _RATE.match(body,money.end()) or re.match(r' (?:if|when|unless|per)\b',body[money.end():]):return None
        price=next(_prices(money[0]),None)
        if not price or not price.amount or price.currency!='EUR':return None
        totals.add(price.amount)
    return dict(item,amount=totals.pop(),currency='EUR') if len(totals)==1 else None


def candidate(domain, subject):
    """Фильтр заголовков. Чек от посредника требует отдельной проверки строки услуги."""
    head=_clean(subject)
    if _SKIP.search(head) or _INCENTIVE.search(head):return False
    name=_provider(domain)
    if _bike_notice(name,head):return True
    if _PASS.search(head):return False
    if retail._CASHBOX.search(domain):return bool(retail._RECEIPT.search(head))
    if not name:return False
    if name=='Lime' and _WARNING.search(head):return True
    if name in _DIRECT_PROVIDERS and _DIRECT.search(head):return True
    legacy=_LEGACY.search(head)
    return bool(_REPORT.search(head) or legacy and name.lower() in legacy.groups()
                or name in _RENT | _CARS and retail._RECEIPT.search(head))


def _new_domain(row,*,available=False):
    subject=row.get('subject')
    if not isinstance(subject,str):return ''
    head=_clean(subject)
    if not (_REPORT.search(head) or available and _PLAIN_RECEIPT.fullmatch(head)):return ''
    if any(p.search(head) for p in (_SKIP,_PASS,_INCENTIVE,_VOID,_NOT_RIDE)):return ''
    domain=profile.service_domain(row)
    return '' if retail._CASHBOX.search(domain) else domain


def new_candidate(row):
    """Запрашиваем отчёт незнакомой службы, но не считаем тему доказательством поездки."""
    return bool(_new_domain(row))


def _new_mode(words):
    # У неизвестного отправителя нет вида транспорта по умолчанию.
    if any(p.search(words) for p in (_NOT_RIDE,_VOID,_PASS,_SHORT_PASS)):return ''
    modes={'bike' if m['bike'] else 'scooter' for m in _VEHICLE.finditer(words)}
    if _CAR_RENTAL.search(words):modes.add('car')
    if _TAXI_RIDE.search(words):modes.add('taxi')
    if len(modes)!=1:return ''
    mode=modes.pop()
    if mode in ('bike','scooter') and not (_CLASS.search(words) or _NUMBER.search(words)
            or re.search(r'\b(?:аренд\w*|прокат\w*|rental|returned)\b',words)):return ''
    return mode


def _fiscal(domain, name, head, body):
    """Указанный в чеке товар нельзя подменять названием всего сервиса."""
    if not (retail._RECEIPT.search(head) and 'приход' in body and 'итого' in body and
            len(set(_RECEIPT_FIELDS.findall(body)))>=2):return None
    if re.search(r'подписк|абонемент|штраф|залог|депозит|предоплат',body):return None
    if not name and not retail._CASHBOX.search(domain):return None
    whoosh=('начало поездки с whoosh' in body and 'поминутный тариф whoosh' in body and
            'арендная плата' in body and re.search(r'\bвуш\b',body))
    if whoosh:name='Whoosh'
    services=set(re.findall(r'\b(?:аренда|прокат) (?:электро)?(самоката|велосипеда)\b',body))
    if len(services)!=1:return ('Whoosh','rental') if whoosh else None
    bike='велосипеда' in services
    if not name:
        for pattern,label in ((r'вуш|whoosh','Whoosh'),(r'юрент|urent','МТС Юрент'),(r'велобайк','Велобайк')):
            if re.search(rf'\bооо [«"]?(?:{pattern})\b',body):name=label
    return name or ('Велопрокат' if bike else 'Прокат самокатов'), 'bike' if bike else 'scooter'


def _mode(name, head, body):
    if name in _CARS:return 'car'
    words=head+' '+taxi._PROMO.split(body,1)[0]
    if name=='Bolt' and re.search(r'\b(?:bolt drive|car[ -]?sharing|каршеринг|аренда автомобиля)\b',words):
        return 'car'
    kinds={'bike' if v['bike'] else 'scooter' for v in _CLASS.finditer(words)}
    if len(kinds)>1:return 'rental'
    if kinds and not _ALTERNATIVES.search(words):return kinds.pop()
    if name in _CYCLES:return 'bike'
    if name in _RENT | {'Bolt'}:
        if name=='Bolt' and re.search(r'\b(?:водитель|driver|такси|taxi)\b',words):return 'taxi'
        vehicles={'bike' if v['bike'] else 'scooter' for v in _VEHICLE.finditer(words)}
        if len(vehicles)==1:return vehicles.pop()
        if vehicles:return 'rental'
        if name=='Bolt':
            if re.search(r'\b(?:аренд\w*|прокат\w*|разблокировк\w*|rental|unlock(?:ing)? fee)\b',words):return 'rental'
            if not re.search(r'\b(?:класс поездки|ride class|service class)\b',body):return ''
    if name in _RENT or ('аренд' in head and name in ('Яндекс Go','Bolt')):return 'rental'
    return 'taxi'


def _price(body):
    """Цена поездки после явного итога, без переноса тарифа за минуту на весь чек."""
    unit_price=False
    for pattern in (_PAID,_AMOUNT):
        totals=set()
        for label in pattern.finditer(body):
            value=body[label.end():label.end()+50]
            money=_MONEY.match(value)
            if not money:continue
            if _RATE.match(value,money.end()):
                unit_price=True
                continue
            item=next(_prices(money[0]),None)
            if item and not item.future:totals.add((item.amount,item.currency))
        if totals:return totals.pop() if len(totals)==1 else (0,'')
    return (0,'') if unit_price else None


def _metrics(body,info):
    body=re.sub(r'\b(?:reservation|booking|parking|waiting) (?:time|duration) *[:–—-]? *\d+ *min\w*\b',' ',body)
    duration=_TIME.search(body)
    minutes=(int(duration[1] or duration[3] or 0)*60+int(duration[2] or duration[4] or 0)) if duration else 0
    pair=_PAIR.search(body)
    km=_KM.search(body) or pair
    if not km:
        matches=_DISTANCE.findall(body)
        if len(matches)==1:km=_DISTANCE.search(body)
    if not minutes:
        times=_MINUTES.findall(body)
        minutes=int(pair[2]) if pair else int(times[0]) if len(times)==1 else info.get('minutes',0)
    if km:
        unit='km' if km is pair else km[2]
        factor=1 if unit in ('m','м') else 1609.344 if unit.startswith('mi') else 1000
        meters=round(float(km[1].replace(',','.'))*factor)
    else:
        meters=info.get('meters',0)
    return minutes,meters


def _read(row, domain, service=''):
    head=_clean(row['subject'])
    body=_clean(re.sub(r'https?://\S+',' ',row['text'],flags=re.I))
    if _STOP.search(body):return None
    name=_provider(domain)
    if name=='JCDecaux':
        # У общего оператора есть другие услуги. Одного домена для велопроката мало.
        context=domain+' '+head+' '+body[:900]
        networks={label for label,rule in _NETWORKS.items() if rule.search(context)}
        if len(networks)==1:name=networks.pop()
        elif not re.search(rf'\b(?:{_BIKE})\b',context):return None
    direct=bool(service) or name in _DIRECT_PROVIDERS
    if direct:
        # В чеке Bolt между итогом, оплатой и маршрутом встречается строка
        # «Скидка −1,25 €». Это часть расчёта, а не начало рекламного подвала.
        if name=='Bolt' and 'итого' in body and 'списано' in body:
            body=re.sub(r'\bскидка *[:−–-]? *\d+(?:[.,]\d{1,2})? *(?:€|₽|eur|руб\.?|rub)', ' ', body)
        body=re.sub(r'\bdiscount *[:−–-]? *(?:[$€£] *\d+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})? *(?:€|£|usd|eur|gbp))',' ',body)
        if taxi._PROMO.match(body):return None
        body=taxi._PROMO.split(body,1)[0]
        if (_WARNING.search(head) or _PASS.search(body[:260]) or _INCENTIVE.search(body[:160])
                or re.search(r'\b(?:parking warning|refund(?:ed)?|failed payment|cancell?ed|payment due|top[ -]?up|'
                             r'bolt food|food delivery|your order|parking fee|парковочный штраф|пополнение баланса|'
                             r'доставка еды|ваш заказ|возврат|не оплачено)\b',body[:300])):return None
    fiscal=_fiscal(domain,name,head,body)
    if service:
        name,mode=service,_new_mode(head+' '+body)
        if not mode:return None
    elif fiscal:
        name,mode=fiscal
    elif name and (_REPORT.search(head) or _LEGACY.search(head) or direct and _DIRECT.search(head)):
        mode=_mode(name,head,body)
        if not mode:return None
        # Яндекс Go уже разобран в billing, вместе с тарифом и датой.
        if name=='Яндекс Go' and mode=='taxi':return None
        if mode=='taxi' and re.search(r'тариф *[:–—-]? *[«"]?(?:доставка|грузовой|курьер)',body):return None
    else:return None
    dated=re.sub(r'\b(?:(?:ride|trip|rental) date|date (?:du trajet|de (?:la )?location)|fahrtdatum|ritdatum)\b',
                 'дата поездки',body)
    info=taxi.details(row['id'],row['date'],dated) or {}
    minutes,meters=_metrics(body,info)
    amount,currency=_price(body) or (info.get('amount',0),info.get('currency',''))
    # Сводный счёт с несколькими поездками не описывает одну конкретную аренду.
    references=set(_NUMBER.findall(head+' '+body))
    if len(references)>1:return None
    if currency not in _CURRENCIES or not 0<amount<=100_000_000_000:amount,currency=0,''
    if service:
        # У бесплатной аренды может не быть чека. Нужен отчёт о завершении
        # с двумя независимыми показателями именно этой поездки.
        if not (minutes or meters):return None
        if not (amount or references or minutes and meters and _REPORT.search(head)):return None
    elif direct and not (fiscal or _REPORT.search(head) or _LEGACY.search(head)):
        if not ((minutes or meters) and (amount or references)):return None
    if service and not _REPORT.search(head):
        # Нейтральная тема не даёт оснований читать письмо. Если чек уже открыт
        # для разбора покупок, ищем в нём отчёт или все поля конкретной аренды.
        if not amount or not (_REPORT.search(body) or minutes and meters and references
                              and not re.search(r'\bзаказ\w*\b',body)):return None
    ride=dict(source=row['id'],date=info.get('date',row['date']),provider=name,
              minutes=minutes,meters=meters,amount=amount,currency=currency)
    if mode=='taxi':
        ride.update(type=info.get('type',''),hour=info.get('hour'))
    else:
        ride['mode']=mode
    # Для точных дублей достаточно номера у одного оператора. Одних суток
    # и цены недостаточно, в день вполне может быть две одинаковые поездки.
    marker=key('trip',name,references.pop()) if references else ''
    doc=_DOC_ID.search(row['subject']+'\n'+row['text']) if direct else None
    if doc:marker=marker or key('receipt',name,doc[1].lower())
    fiscal_id=extract(row).fiscal if fiscal or _RECEIPT_FIELDS.search(body) else ''
    if fiscal or service and fiscal_id:
        marker=marker or fiscal_id or key('receipt',name,body)
    if service and not marker:
        marker=key('report',name,ride['date'],head,body)
    if not marker:marker=key('journey',name,info.get('fingerprint') or row['id'])
    is_receipt=bool(fiscal or fiscal_id)
    if doc and amount and re.search(r'\b(?:amount paid|you paid|paid (?:by|with)|payment successful|оплачено)\b',body):
        charge=extract(row)
        is_receipt=charge.status=='confirmed' and (charge.amount,charge.currency)==(amount,currency)
    return ride,marker,is_receipt


def enhance(data, rows, *, link=False):
    if data['mode']!='general':return
    rides={}
    mentions={m['source']:m for m in data.get('cityMentions',[])}
    notices={}
    translated={}
    reports=set()
    for raw in rows:
        if raw.get('sent') or raw.get('medical') or not raw.get('id') or raw.get('date','')>data['asof']:continue
        host=newsletters.address(raw.get('sender','')).partition('@')[2]
        if not host:continue
        service=''
        if not candidate(host,raw.get('subject','')):
            service=_new_domain(raw,available=bool(raw.get('text')))
            if not service:continue
        if health.is_health(raw):continue
        try:row=normalize(raw)
        except (ValueError,TypeError,OverflowError,UnicodeError):continue
        item=None if service else _mention(_provider(host),_clean(row['subject']),_clean(row['text']))
        if item:
            src=row['id']
            reports.add(src)
            marker=key('notice',host,row['date'],row['subject'],row['text'])
            if marker not in notices or src in mentions:
                subject={'pass':'Доступ к велопрокату','overage':'Доплата за превышение времени'}.get(
                    item.get('kind'),'Уведомление о парковке')
                letter=dict(date=row['date'],domain=host,body=bool(row['text']),subject=subject)
                notices[marker]=(dict(item,source=src),letter,raw['id'])
            continue
        result=_read(row,host,service)
        if not result:continue
        ride,marker,fiscal=result
        src=ride['source']
        if not fiscal:reports.add(src)
        if 'mode' in ride or service:translated[src]=ride['provider']
        quality=(bool(ride['minutes'])+bool(ride['meters'])+bool(ride['amount']),bool(row['text']),not fiscal)
        letter=dict(date=row['date'],domain=service or host,body=bool(row['text']),
                    subject='Чек за поездку' if fiscal else 'Отчёт о поездке')
        if service and src in data['sources']:data['sources'][src]=letter
        if marker not in rides or rides[marker][0]<quality:
            rides[marker]=(quality,ride,letter,raw['id'])
    for item,letter,mid in notices.values():
        src=item['source']
        mentions[src]=item
        data['sources'][src]=letter
        if link and re.fullmatch('[0-9]{5,23}',mid):data.setdefault('mailLinks',{})[src]=mid
    if mentions:
        data['cityMentions']=sorted(mentions.values(),key=lambda m:data['sources'][m['source']]['date'],reverse=True)
    if not rides and not mentions:return
    # Повторный запуск сохраняет ранее рассчитанные показатели Яндекс Go.
    old={r['source']:r for k in ('taxiRides','cityRides') for r in data.get(k,[]) if r['source'] not in translated}
    for _,ride,letter,mid in rides.values():
        src=ride['source']
        old[src]=ride
        data['sources'][src]=letter
        if link and re.fullmatch('[0-9]{5,23}',mid):data.setdefault('mailLinks',{})[src]=mid
    records=sorted(old.values(),key=lambda r:(r['date'],r['source']),reverse=True)
    for k,mobility in [('taxiRides',False),('cityRides',True)]:
        batch=[r for r in records if ('mode' in r)==mobility]
        if batch or k in data:data[k]=batch
    data['operations'][:]=[o for o in data['operations'] if not set(o['sources'])<=reports]
    # Чек подтверждает расход, даже если длительность и пробег взяли из отдельного отчёта.
    for op in data['operations']:
        provider=next((translated[s] for s in op['sources'] if s in translated),None)
        if provider:op.update(title=provider,category='Транспорт')
