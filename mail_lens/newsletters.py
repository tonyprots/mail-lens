"""Группировка по отправителю и типу потока. Никаких переходов по ссылкам."""
from collections import Counter, defaultdict
from email.utils import parseaddr
import re
from .intake import key

_SERVICE = re.compile(
    r'продл[её]н[аоы]?\b|автопродлени|подписка.{0,32}(?:подключена|отменена|активирована)|'
    r'подписк\w* (?:закончилась|истекает)|subscription (?:renewed|cancel+ed)|order (?:shipped|delivered|confirmed)|'
    r'чек\b|брон[ьи]|бронирован|подтвержден|подтверждён|подтвердите|перенос|изменени[ея]|код (?:входа|доступа|подтверждения)|\b(?:pin|otp|пин)\b|'
    r'номер заказа|заказ\s*(?:[№#\d]|доставлен|оплачен|принят)|оплат|плат[её]ж|списан|вход в|парол|возврат|'
    r'билет №|маршрутн.{1,4} квитанци|рейс\b|доставк[аи] заказа|безопасност|отмен[аеё]|новая цена подписки|'
    r'receipt|your order|invoice|verification|booking confirmed|password|boarding pass',re.I)
_PROMO = re.compile(r'скидк|распродаж|промокод|\bакци[яиюй]|кешбэк|кэшбэк|успейте|выгода|'
                    r'предложени[ея] (?:недели|месяца|для)|black friday|sale\b|discount|% (?:на|до)',re.I)
_DIGEST = re.compile(r'дайджест|итоги недели|подборка|новости (?:за|недел|месяц)|выпуск №|newsletter|weekly|дайджест',re.I)
_MASK = re.compile(r'https?://\S+|\S+@\S+|\d[\d.:/-]*|[^\wа-яё]+', re.I)


def address(raw: str) -> str:
    try:
        addr = parseaddr(raw)[1].lower()
    except (TypeError, ValueError):
        return ''
    return addr if re.fullmatch(r'[^@\s]+@[\w.-]+\.[\w-]{2,}',addr) else ''


def template(subject: str) -> str:
    return ' '.join(_MASK.sub(' ',subject.lower()).split())[:100]


_TRAVEL_OFFER = re.compile(
    r'\b(?:деш[её]в\w*|недорог\w*|горящ\w*|выгодн\w*|нашли|подешевел\w*|'
    r'дешевле|подорожал\w*|распродаж\w*|по подписке|подписка на (?:цен\w*|авиабилеты)|'
    r'отслежив\w* цен\w*|изменени\w* цен\w*|снижени\w* цен\w*|'
    r'цен\w* (?:на [^!?\n]{1,60} )?(?:упал\w*|снизил\w*|измени\w*|вырос\w*|обновил\w*)|'
    r'cheap|fare alerts?|price (?:alerts?|drops?|has dropped|changes?)|deals?)\b|'
    r'\b(?:от|за|from|for)\s*(?:[$€£]\s*\d|\d[\d .,]{0,15}\s*(?:[₽$€£]|руб\w*\b|р\b|rub\b|eur\b|usd\b))',re.I)
_BOOKED = re.compile(
    r'\b(?:ваш(?:а|е|и)? (?:заказ|билет\w*|авиабилет\w*|бронь|бронирование|рейс)|'
    r'посадочн\w* талон|маршрутн\w* квитанци\w*|электронн\w* (?:авиа)?билет\w*|'
    r'подтвержд\w*|забронировал\w*|выписан\w*|куплен\w*|вы купили|оформлен\w*|'
    r'отмен\w*|возврат\w*|оплат\w*|оплачен\w*|регистраци\w*|плат[её]ж\w*|чек|'
    r'код|секрет\w*|одноразов\w*|авторизац\w*|восстанов\w*|пароль|доступ|вход|безопасност\w*|'
    r'password|verification|security|login|sign[ -]?in|'
    r'receipt|boarding pass|e-?tickets?|itinerary|pnr|(?:booking|flight) confirmation|your (?:ticket|booking|flight)|'
    r'confirmed|paid|issued|cancel+ed|refund\w*|check[ -]in)\b|'
    r'\b(?:заказ\w*|билет\w*|брон\w*|ticket|order)\s*[№#]',re.I)
_LEISURE = re.compile(r'\b(?:кино|кинотеатр\w*|сеанс\w*|спектакл\w*|музей|выставк\w*|театр\w*|'
                      r'концерт\w*|экскурси\w*|фестивал\w*|мероприяти\w*)\b',re.I)


def travel_offer(subject: str) -> bool:
    """Поисковая подписка или предложение цены. Совпадения в подписи письма не учитываем."""
    head=' '.join(subject[:1024].split())
    if not re.search(r'\b(?:(?:авиа)?билет\w*|перел[её]т\w*|рейс\w*|авиа|flights?|airfare\w*|fares?)\b',head,re.I):
        return False
    return bool(_TRAVEL_OFFER.search(head) and not _BOOKED.search(head) and not _LEISURE.search(head)
                and not _SERVICE.search(re.sub(r'\bрейс\b', '', head, flags=re.I)))


def ticket_offer(subject: str) -> bool:
    """Рекламная цена авиабилетов без признаков покупки или регистрации."""
    return travel_offer(subject) or bool(re.search(r'\bвыгод\w*',subject,re.I) and re.search(r'(?:авиа)?билет',subject,re.I)
                and not (_SERVICE.search(subject) or _BOOKED.search(subject) or _LEISURE.search(subject)))


def is_promo(subject: str) -> bool:
    return bool(((_PROMO.search(subject) or _DIGEST.search(subject)) and not _SERVICE.search(subject))
                or ticket_offer(subject))


def analyze(rows: list[dict], protected: set[str]) -> list[dict]:
    streams = defaultdict(list)
    service = Counter()
    for row in rows:
        sender = address(row['sender'])
        if not sender:
            continue
        subject,body = row['subject'],row['text']
        offer=travel_offer(subject)
        if row['id'] in protected or (_SERVICE.search(subject) and not offer) or _SERVICE.search(body[:250]):
            service[sender] += 1
            continue
        if _DIGEST.search(subject):
            kind = 'Дайджест'
        elif offer or _PROMO.search(subject):
            kind = 'Акции'
        elif re.search('отписаться от рассылки|управлять рассылкой|unsubscribe',body,re.I):
            kind = 'Другие выпуски'
        else:
            continue
        streams[sender,kind].append(row)
    result = []
    for (sender,kind), items in streams.items():
        items.sort(key=lambda i:i['date'],reverse=True)
        counts = Counter(template(i['subject']) for i in items)
        examples = {}
        for i in items:
            examples.setdefault(template(i['subject']),i['id'])
        sources = list(examples.values())[:3]
        if len(items)>1 and items[-1]['id'] not in sources:
            sources.append(items[-1]['id'])
        result.append(dict(id=key('list',sender,kind),title=sender,kind=kind,count=len(items),
                           templates=len(counts),first=items[-1]['date'],last=items[0]['date'],
                           sources=sources,protected=service[sender]))
    return sorted(result,key=lambda r:(-r['count'],r['title'],r['kind']))
