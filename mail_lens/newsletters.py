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


def ticket_offer(subject: str) -> bool:
    """Рекламная цена авиабилетов без признаков покупки или регистрации."""
    return bool(re.search(r'\bвыгод\w*',subject,re.I) and re.search(r'(?:авиа)?билет',subject,re.I)
                and not (_SERVICE.search(subject) or re.search(
                    r'выписан|ваш[аи]? (?:авиа)?билет|электронн\w* билет|посадочн|маршрутн\w* квитанц|регистраци',subject,re.I)))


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
        if row['id'] in protected or _SERVICE.search(subject) or _SERVICE.search(body[:250]):
            service[sender] += 1
            continue
        if _DIGEST.search(subject):
            kind = 'Дайджест'
        elif _PROMO.search(subject):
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
