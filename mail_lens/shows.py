"""Культурные события из билетов и подтверждений, без вывода текстов писем."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from . import admissions, culture, health, newsletters, memberships
from .admissions import order_in_subject
from .culture import PROVIDERS as _PROVIDERS
from .intake import key, text_only
from .life.read import _clock, _day, _location, _AIRPORTS, _CLOCK, _DAY, _MONTHS, _ORDERS
from .life.schema_org import facts as structured_facts, Reservation
from .profile import _classify, _ROLE

_LOUNGE = re.compile(r'бизнес[\s-]*зал|лаун[дж]+|зал повышенн|every[\s-]*lounge|аэропорт|airport|business lounge',re.I)
_TRAVEL = re.compile(r'авиабилет|посадочн|маршрутн.{0,8}квитанц|ж/д|железнодорож|на поезд\b|на самол[её]т|автобусн|рейс\b|авиакомпан|на автобус|электричк|отел[еяьи]|гостиниц|boarding pass|air ticket|flight',re.I)
_OFFER = re.compile(r'подборк|приглашаем|распродаж|в продаж[еу]|скидк|промокод|купите|последние билет|билеты от|осталось|успейте|куда (?:пойти|сходить)|розыгрыш|предзаказ|до конца акци|кешбэк|предпродаж|рекомендуем|билеты уже|старт продаж|начало продаж|снова в продаже|не пропусти|открыта продаж|купить билет|на правах рекламы',re.I)
_UNSAFE = re.compile(r'^(?:re:|ответ:|fw:|fwd:)|парол|секрет|вход в|код (?:для|подтверждения|авторизации)|одноразов|авторизаци|безопасност|pin.code|reset|login|password|verification code|восстановлени|кредитн|выписк',re.I)
_TAXONOMY = (
    ('Ярмарки искусства',r'ярмарк\w*\s+(?:(?:современн|молод|независим)\w*\s+)?искусств|арт[-\s]?ярмарк|\bart[\s-]*fair\b|ярмарк\w*\s+галерей|\bcosmoscow\b'),
    ('Парки развлечений',r'парк\w*\s+(?:развлечений|аттракционов)|развлекательн\w* (?:парк|центр)|тематический парк|\bamusement park\b'),
    ('Рэп-баттлы',r'\b(?:рэп|реп|rap)[- ]?(?:батт?л|battle)|(?:батт?л|battle)[ -]?(?:рэп|реп|rap)|батт?л[- ]лиг|\b(?:куб(?:ок|к[ауе])|kubok)\s+(?:мц|mc)\b|\b(?:ре[- ]?батт?л|rebattle)\b'),
    ('Перформансы',r'перформанс|перфоманс|\bperformance art\b'),
    ('Классическая музыка',r'классическ\w* музык|симфони\w* (?:концерт|оркестр)|камерн\w* (?:концерт|оркестр|музык)|органн\w* (?:концерт|музык)|струнн\w* квартет|фортепианн\w* (?:вечер|концерт|музык|ночь)|\b(?:моцарт|бетховен|чайковский|брамс|шопен|рахманинов)\b'),
    ('Стендап',r'стендап|стэндап|stand[ -]?up|комедийн\w* шоу'),
    ('Кино',r'кино(?:теат|фильм|показ|сеанс|[ -]?клуб|\b)|фильм\w*|кинозал|kinopoisk|karofilm|cinema|kinohod|kinobilety|киноафиш|кинопремьер'),
    ('Экскурсии',r'экскурси|аудиогид|tripster|sputnik8|обзорная прогулка|прогулка с гидом|квест[- ]прогулка'),
    ('Театр',r'спектакл|театр|постановк|мюзикл|\bопер[ауы]\b|оперетт|балет|моноспектакл|антреприз|читка пьесы'),
    ('Форумы',r'\bфорум(?:а|е|ы|ов)?\b'),
    ('Выставки',r'выставк|музе[йяе]|галере[яию]|экспозиц|\bexhibition\b'),
    ('Фестивали',r'фестивал|festival\b'),
    ('Концерты',r'концерт|филармон|оркестр|джаз|рэп|хип[- ]хоп|live music|симфонич|музыкальн\w* вечер|консерватор|рок[- ]групп|студийн\w* альбом|рок[- ]фест|гастрол\w* тур'),
    ('Спорт',r'матч|футбол|хокке|стадион|соревнован|забег|баскетбол|волейбол|турнир'),
    ('Лекции',r'\bлекци[яиюи]|мастер[- ]класс|интенсив|конференци|семинар|дискусси|лектори[йяе]'),
    ('Развлечения',r'квест[- ](?:игра|комната)|иммерсивн\w* шоу|ледов\w* шоу|\bцирк\w*\b|аквапарк|океанариум|планетарий|зоопарк|дельфинарий'),
)
_TAGS = [(name,re.compile(rx,re.I)) for name,rx in _TAXONOMY]
_CULTURE = re.compile('|'.join(rx for _,rx in _TAXONOMY)+r'|мероприяти|событи[ея]|сеанс|афиша|зрелищн|сцен[аеу]|event\b',re.I)
_SOLD = re.compile(r'\b(?:электронн\w* билет\w*|билет\w* (?:во вложении|в приложении|оформлен\w*|оплачен\w*|куплен\w*|на событи[ея])|ваши? билет\w*|твои? билет\w*|ваши? пригласительн\w*|e[ -]?tickets?|your tickets?|регистрация подтверждена)\b|билет\w* [№#]',re.I)
_ISSUED = re.compile(r'\b(?:билеты? (?:успешно )?(?:готовы?(?! к продаже)|выданы?|отправлены?|направлены?|подтвержд[её]ны?|прикрепл[её]ны?)|'
                     r'(?:отправил[иа]|выслали|прикрепили) (?:вам )?(?:ваши? )?билеты?|ссылка на билеты?)\b',re.I)
_PAY = re.compile(r'оплачен|оплатили|подтвержден|подтверждён|вы купили|спасибо за покупку|вы приобрели|забронирован|регистрация на мероприятие|заказ оформлен|кассовый чек|чек (?:по|за|на|от)|ваша экскурсия',re.I)
_CANCEL = re.compile(r'отмен[её]н[аоы]?\b|отмена (?:мероприятия|заказа|концерта|спектакля|сеанса)|аннулирован|билет\w* возвращ[её]н|оформлен возврат|возврат (?:за|билет)',re.I)
_PENDING = re.compile(r'не оплачен|оплатите|ожидает оплаты|в ожидании оплаты|ошибка оплаты|заявк\w* на (?:обмен|возврат|переоформление)|'
                      r'билеты? не (?:оформлен|готов|выдан|подтвержд|отправлен)|(?:плат[её]ж|оплата) (?:не прош|отклон)|'
                      r'лист[ае]? ожидания|wait[ -]?list(?:ed)?|запрос на отмену|к оплате осталось|резерв до',re.I)
_SHOW = re.compile(r'билет|пригласительн|ticket|ваш[аи]? экскурси|оплачен|кассовый чек|ваш заказ|заказ.{0,28}подтвержд|подтвержден\w* (?:брони|заказа)|брон[ьи].{0,24}подтвержд|регистрация подтверждена',re.I)
_BULK = re.compile(r'^(?:digest|newsletter|news|letters|mailing|marketing|promo|offers|editorial)(?:[._+-]|$)',re.I)
_BOX_OFFICE = re.compile(r'^(?:bilet\w*|kassa|etickets?|e-tickets?|boxoffice|registration|confirm|reservation|sale|afisha|cashier|ticketing|auto|notification|noreplay|bot|mailer|cinema)(?:[._+-]|$)',re.I)
_EXCLUDE = re.compile(
    r'^(?:(?:re|ответ|fw|fwd|пересл|переадресовано)\s*:|дайджест|новости|афиша (?:на|недели)|реклама\b|ваш[иа]? билет\w*.{0,20}(?:ждут вас|со скидкой))|'
    r'подарочн\w* сертификат|подарочная карта|билеты? в подарок|покупайте|ранн\w* продаж|анонс|забронируйте|'
    r'подтвердите (?:почту|адрес|регистрацию)|подтверждение почты|личный кабинет|активация аккаунта|'
    r'статус заявки|заявк\w* принята|ожидает подтверждения|бронь снята|срок брони|плат[её]ж отклон|'
    r'подписк\w*|онлайн[- ]кинотеатр|вы взяли напрокат|покупка фильма|покупка доступа|вы купили фильм\b|'
    r'спасибо (?:за посещение|что посетили)|оцените (?:фильм|визит|спектакль|экскурсию|мероприятие)',re.I)
_BODY_CANCEL = re.compile(
    r'^(?:(?:ваш[аи]? )?(?:заказ|билеты?|сеанс|мероприятие|экскурсия|спектакль|концерт|регистрация)\b[^\n]{0,80}\b'
    r'(?:отмен[её]н[аоы]?|аннулирован[аоы]?|возвращ[её]н[ы]?)|оформлен возврат|возврат (?:оформлен|выполнен)|денежные средства возвращены)\b',re.M|re.I)
_KINDS = {'cinema','culture','excursion'}
_FOREIGN_AD=re.compile(r'\b(?:account|sign.in|welcome|password|activate|verify|newsletter|invitation|special offers?|'
                       r'promotion|your profile|book now|buy tickets|early bird|save up to|discount|offre spéciale|'
                       r'réservez|billets? en vente)\b',re.I)


def _address(row):
    raw = row.get('sender') or ''
    value = raw.lower() if re.fullmatch(r'[\w.+-]+@[\w.-]+',raw) else newsletters.address(raw)
    local,_,domain = value.partition('@')
    return local,domain


def priority(row):
    """0 — пропустить, 4 — сначала проверить. Чтение только по отдельному разрешению."""
    s = row.get('subject') or ''
    if row.get('sent') or row.get('medical'):
        return 0
    local,domain=_address(row)
    # Отсеиваем рассылки и личные адреса до поиска жанра по всей теме.
    if _BULK.match(local):return 0
    regular=_ROLE.match(local) or _BOX_OFFICE.match(local)
    if not regular and not re.match(r'^(?:post|zakaz)(?:[._+-]|$)',local,re.I):
        return 0
    if _UNSAFE.search(s) or _EXCLUDE.search(s.strip()):
        return 0
    if not (_SHOW.search(s) or _PROVIDERS.search(domain) or row.get('text')
            or _CULTURE.search(s) or _CANCEL.search(s) or 'перенос' in s.lower()
            or admissions.candidate(s,local,'',row.get('attachment') or row.get('attachments'))):
        return 0
    if (_LOUNGE.search(s) or _TRAVEL.search(s) or _OFFER.search(s) or _PENDING.search(s)
            or _FOREIGN_AD.search(s)):
        return 0
    brand = _classify(domain,local)
    if not brand or brand[2]=='Поездки' or health.is_health(row):
        return 0
    issuer,specialty=culture.provider(domain)
    official=bool(issuer)
    if not official and any(_PROVIDERS.search(domain[:m.start()]) for m in re.finditer(r'\.',domain)):
        return 0
    if not regular and not official:
        return 0
    if official and any(item.kind == 'culture' for item in structured_facts(row, Reservation)):
        return 4
    attached=bool(row.get('attachment') or row.get('attachments'))
    if official or brand[2] in ('Досуг','Другие сервисы'):
        if admissions.candidate(s,local,specialty,attached):
            return 4
        if row.get('text'):
            head=text_only(row['text'][:3200])[:650]
            if admissions.candidate(s+' '+head,local,specialty,attached):
                return 4
    if not official and (brand[2] not in ('Досуг','Другие сервисы') or not _CULTURE.search(s)):
        return 0
    relevant = official or _CULTURE.search(s)
    if relevant and (_CANCEL.search(s) or 'перенос' in s.lower() or _SOLD.search(s)):
        return 4
    # У кассы в теме часто только номер. Выдачу проверяем по тексту письма.
    if official and admissions.order_numbers(s,s):
        return 3
    if relevant and (_PAY.search(s) or re.search('билет|экскурси|заказ №|ваш заказ',s,re.I)):
        return 3
    if _SOLD.search(s):
        return 2
    if _CULTURE.search(s) and _SHOW.search(s):
        return 1
    return 0

_LEGAL = re.compile(
    r'(?:\b(?:ооо|оао|зао|ао|ип|пао|инн|юрлицо|юридическое лицо|огрн|агент|поставщик|продавец|организатор|офд|инвойс)\b|'
    r'зрелищн\w* касс|городские кассы|билетн\w* (?:оператор|касс)|фискальн|сервисный сбор|комиссия|оплачено|признак расч[её]та|'
    r'служба поддержки|стоимость заказа|заказ №|кассовый чек|мест[оа] [№\d]|оплата заказа|номер заказа|данные билета|заказ оплачен)',re.I)
_UNTITLED = re.compile(r'(?:билет\w*(?: на [а-я]+)?|событи[ея]|кино|фильм|экскурсия|мероприятие|театр|спектакль|концерт|выставка|электронн\w* билет\w*|именной билет|полный|взрослый|входной|стандарт|проход|абонемент|партер|танцпол|заказ|билеты в кино|пригласительный|приглашение|билеты в театр|яндекс афиша|афиша|кинопоиск)',re.I)
_UNSAFE_TITLE = re.compile(r'[\x00-\x1f<>@]|https?[:/]|www\.|[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]|\d{6,}|[\w-]{25,}|\b(?:пароль|код|паспорт|телефон|пассажир|покупатель|ваш заказ)\b',re.I)
_HEADER = re.compile(r'^(?:\d+[.)]\s*)?(?:название (?:мероприятия|фильма|события|экскурсии|постановки)|мероприятие|фильм|спектакль|сеанс|событие|экскурсия|концерт|выставка|билет(?:ы)? (?:на|в)(?: фильм| спектакль| концерт| выставку| кино| театр| экскурсию| мероприятие)?|event|title)(?:\s*(?::|—|–|\|)\s*|\s+(?=[«"“])|$)(.*)$',re.I)
_QUOTES = re.compile(r'[«“"]([^»”"\n]{2,100})[»”"]')
_WHERE = re.compile(
    r'^(?:место проведения(?: (?:события|мероприятия|концерта|спектакля|экскурсии))?|площадка|'
    r'название площадки|название кинотеатра|кинотеатр|киноцентр|кино[ -]?клуб|театр|концертный зал|музей|'
    r'сцена|место встречи|точка сбора|место сбора|место начала экскурсии|venue|где|место)'
    r'(?:[ \t]*[:—–][ \t]*\n?|[ \t]*\n)(?!\s*(?:[№#\d]|ряд\b|сектор\b|партер\b|балкон\b))(.+)$',re.M|re.I)
_WHEN = re.compile(r'\b(?:когда|дата (?:проведения|мероприятия|показа|экскурсии|спектакля|посещения|сеанса|концерта|события)|начало(?: сеанса| концерта| мероприятия| экскурсии)?|сеанс|время начала|дата и время|новая дата|showtime|event date)\s*[:—,]?\s*([^\n]{1,95})',re.I)
_DATE = re.compile(r'\b(?:\d{4}-\d\d-\d\d|\d{1,2}[./]\d{1,2}[./]\d{4}|\d{1,2}\s+(?:янв|фев|мар|апр|мая|июн|июл|авг|сен|окт|ноя|дек)\w*\s+\d{4})\b',re.I)
_FOOTER = re.compile(r'(?:^|\n)(?:другие события|также рекомендуем|рекомендуем вам|похожие (?:события|концерты|фильмы|экскурсии|спектакли)|вам (?:также )?может понравиться|вам понравится|ещё концерты|приглашаем на|читайте также|специально для вас|другие (?:мероприятия|сеансы|фильмы|спектакли|экскурсии)|купить ещё|отписаться от|вы получили это письмо|информация о возврате|реклама\b|смотрите также|смотрите скоро|ближайшие премьеры|вместе с этим покупают|наши рекомендации|популярные мероприятия|правила (?:возврата|посещения))',re.I)
_PROMO_START = re.compile(r'\b(?:получите скидку|дарим скидку|скидк[аи] на следующ\w+|'
                          r'(?:ваш )?промокод (?:на|для) следующ\w+|реклама)\b',re.I)
_PERSONALIZED = re.compile(r'\b(?:ваши?|электронн\w*|купленн\w*) билет\w*|\b(?:квитанция|билет) №|место\s*[:№]?\s*\d|билет\w* во вложении',re.I)
_RELEVANT = re.compile(r'\b(?:билет\w*|сеанс|мероприяти\w*|концерт\w*|спектакль|фильм|экскурси\w*|выставк\w*|постановк\w*)\b',re.I)
_ITEM = re.compile(r'^(?:\d+[.)]\s*)?(?:входн\w* |электронн\w* )?билет(?:ы)?\s*(?::|—|-|[№#]\d+\s*[-:])\s*(.{2,110})$',re.I)
_TARIFF = re.compile(
    r'(?:(?:вход|регистрация|участие|билет\w*|тариф|категория|цена|стоимость)\s*[:—-]?\s*)?'
    r'(?:бесплатн\w*|свободн\w* (?:вход|посещение)|вход свободный|льготн\w*|'
    r'стандартн\w*|детск\w*|полный|взрослый|vip|обычный|ранняя регистрация|free|general admission)'
    r'(?:\s+(?:билет\w*|вход|регистраци\w*|участи\w*))?', re.I)
_GENRE = re.compile(
    r'\b(?:перфо(?:р)?манс|концерт|лекция|выставка|экскурсия|фестиваль|спектакль|'
    r'стендап|ярмарка(?: (?:современного )?искусства)?|кинопоказ|мастер[- ]класс)'
    r'\s*(?:[:—–-]\s*)?(?=[«"“])', re.I)
_EXTRA_LABEL = re.compile(
    r'^(?:(?:название|наименование) (?:события|шоу|перформанса|концерта|спектакля|выставки|мероприятия|фильма|постановки|экскурсии|программы)|'
    r'кинофильм|кинопоказ|кинокартина|постановка|опера|балет|мюзикл|экспозиция|выставочный проект|'
    r'ваша экскурсия|экскурсионная программа|экскурсионный маршрут|программа концерта|фестиваль|'
    r'(?:музыкальный )?перфо(?:р)?манс|ярмарка искусства|фестиваль|лекция|мастер[- ]класс|'
    r'ваша регистрация на (?:событие|мероприятие)|вы зарегистрированы на (?:событие|мероприятие))'
    r'(?:\s*[:—–-]\s*|\s+(?=[«"“])|$)(.*)$', re.I)
_WORK = re.compile(
    r'\b((?:музыкальный )?перфо(?:р)?манс|выставка|экскурсия|фестиваль|спектакль|'
    r'мастер[- ]класс|лекция|концерт|стендап|кинопоказ|фильм)\b'
    r'[\s.:—–-]{1,14}[«“"]([^»”"]{2,110})[»”"]', re.I)
_SUBTITLE = re.compile(r'[ \t]*(?:[.:–—][ \t]*)?[«“"]([^»”"\n]{2,90})[»”"]')
_STYLE_LABEL = r'(?:жанр|(?:жанр|формат|тип|категория|вид) (?:события|мероприятия|спектакля))'
_STYLE = re.compile(r'^'+_STYLE_LABEL+r'[ \t]*[:—–-][ \t]*([^\n]{2,100})',re.M|re.I)
_STYLE_ONLY = re.compile(_STYLE_LABEL+r'\s*[:—–-]?',re.I)


def _name(value):
    from .engine import safe_title
    value = ' '.join((value or '').split())
    value = re.split(r'\s*(?:\s[|]|\s[№#]|\s(?:ряд|место|сектор|балкон|партер)\b|\s\d[\d ]*[,.]?\d*\s*(?:руб|₽)|,\s*\d\d?:\d\d|\s(?:x|х|×)\s*\d)',value,maxsplit=1,flags=re.I)[0]
    value = _DATE.split(value,maxsplit=1)[0].strip(' .,-–—:;«»"“”')
    if not 2<=len(value)<=90 or not re.search('[a-zа-яё]',value,re.I) or _TARIFF.fullmatch(value):
        return ''
    if re.search(r'^(?:оформление|вы купили|спасибо за|заказ оплачен|ваши билеты|ваш билет|электронные билеты на событие|владелец|посетитель|фамилия|фио|покупатель|ваш гид|контактное лицо|получатель)\b',value,re.I) or _UNSAFE_TITLE.search(value) or _LEGAL.search(value) or _UNTITLED.fullmatch(value) or _LOUNGE.search(value):
        return ''
    clean = safe_title(value)
    return clean if '…' not in clean else ''


def _tag(text):
    return next((name for name,rx in _TAGS if rx.search(text)),'')


_NUMBERED_TICKET = re.compile(r'^(?:входной |электронный )?билет [№#]\s*(\d{3,24})\b',re.I|re.M)


def ticket_count(text):
    """Число билетов по явному полю или отдельным номерам в одном подтверждении."""
    counts={int(m[1]) for m in re.finditer(
        r'(?im)^(?:(?:количество|кол[- ]?во) (?:входных )?билетов|билетов|всего билетов)\s*[:—-]?\s*(\d{1,2})\b(?:[ \t]*шт\.?)?[ \t]*$',text)}
    counts.update(int(m[1]) for m in re.finditer(
        r'(?im)^(?:вы (?:купили|приобрели)|оформлено|оплачено|в заказе)[: ]+([1-9]\d?) билет(?:а|ов)?\b',text))
    numbers={m[1] for m in _NUMBERED_TICKET.finditer(text)}
    if numbers:counts.add(len(numbers))
    return next(iter(counts)) if len(counts)==1 and 0 not in counts else None


_RECEIPT_SEAT = re.compile(
    r'^(\d{1,3})[.:)]\s*(?:(?:электронный|эл\.|входной)\s+)?билеты? на '
    r'(\d{2}[./]\d{2}[./]\d{4}) в (\d{1,2}:\d\d) [-–—] (.{2,200})$',re.I)
_QUANTITY = re.compile(r'\b([1-9]\d?) шт\.?(?=\s|$)',re.I)


_FILM_LINE=re.compile(
    r'^\d{1,3}[:.] +(\d\d)\.(\d\d)\.(20\d\d) +([01]?\d|2[0-3]):([0-5]\d) +к/ф +'
    r'([^\n]{2,85}?)(?: +[234]D)?\s*,\s*(?:0|6|12|16|18)\+\s*,\s*з(?:ал)?\.?\s*(\d{1,3})'
    r'[^,\n]{0,40},\s*р(?:яд)?\.?\s*(\d{1,3}),\s*м(?:есто)?\.?\s*(\d{1,3})\b',re.I)


def cinema_receipt(text,posted,source):
    """Из чека с рядами и местами берём только название, сеанс и число разных мест."""
    seats=set()
    sessions=set()
    lines=text.splitlines()
    for i,line in enumerate(lines):
        if not re.match(r'^\d{1,3}[:.].{0,32}\bк/ф\b',line,re.I):continue
        # Перенос после запятой допустим только внутри строгой последовательности
        # «возраст, зал, ряд, место». Название заканчивается на той же строке.
        item=_FILM_LINE.match('\n'.join(lines[i:i+5]))
        if not item:return
        day,month,year,hour,minute,label,hall,row,seat=item.groups()
        try:start=date(int(year),int(month),int(day))
        except ValueError:return
        title=_name(label)
        if not title or not 0<=(start-date.fromisoformat(posted)).days<=180:return
        seats.add((int(row),int(seat)))
        sessions.add((title,start.isoformat(),hour.zfill(2)+':'+minute,hall))
    if len(sessions)!=1 or not 0<len(seats)<100:return
    title,day,time,_=sessions.pop()
    return dict(id='event-'+key('show',source,title,day,time),kind='cinema',title=title,date=day,end='',
                time=time,city='',origin='',show_kind='Кино',venue='',booked=posted,provider='',
                specific=True,sources=[source],status='planned',ticket=True,ticket_count=len(seats))


def receipt_ticket_count(text,event):
    """По одному сеансу сверяем каждую позицию. Копии строк с тем же номером не суммируем."""
    if not (event.get('specific') and event.get('date') and event.get('time')):return None
    title=re.findall(r'\w+',event.get('title',''),re.I)
    if not title:return None
    name=re.compile(r'[\W_]*'+r'[\W_]+'.join(map(re.escape,title))+
                    r'[.»”"]*(?: (?:[а-яё]{1,4}\. )?(?:входной|электронный|полный) билет\b.*)?',re.I)
    lines=text_only(text).splitlines()
    counts={}
    for i,line in enumerate(lines):
        seat=_RECEIPT_SEAT.match(line)
        if not seat:continue
        day='-'.join(reversed(re.split(r'[./]',seat[2])))
        if day!=event['date'] or seat[3].zfill(5)!=event['time']:return None
        qty=_QUANTITY.search(seat[4])
        item=seat[4][:qty.start()] if qty else seat[4]
        if not name.fullmatch(item.strip()):return None
        if not qty and i+1<len(lines):qty=_QUANTITY.match(lines[i+1])
        if not qty:return None
        if counts.setdefault(int(seat[1]),int(qty[1]))!=int(qty[1]):return None
    total=sum(counts.values())
    return total if 0<total<100 else None


def event_genre(title,tag=''):
    """По названию уточняем общие жанры. У одноимённых пьес приоритет у вида события."""
    if tag not in ('','Без категории','Другие события','Концерты','Фестивали','Выставки','Развлечения'):
        return tag
    own=_tag(title)
    if own in ('Рэп-баттлы','Перформансы','Ярмарки искусства','Классическая музыка','Форумы'):
        return own
    if re.fullmatch(r'(?:стрела|чсв|chsv)(?:\s*[-–—.#№:/]?\s*\d+(?:\.\d+)?)?',title,re.I):
        return 'Рэп-баттлы'
    return tag


_CITIES = {name.casefold():name for name in _AIRPORTS}
_CITIES.update({'спб':'Санкт-Петербург','санкт петербург':'Санкт-Петербург','мск':'Москва'})


def _town(value):
    """Используем тот же локальный справочник, что и карта. Коды аэропортов не ищем."""
    from .life.postcards import _towns, _canon
    title=re.sub(r'^(?:г\.\s*|город\s+)', '',value.strip(),flags=re.I)
    if name:=_CITIES.get(title.casefold()):return name
    if not re.fullmatch(r'[А-Яа-яЁё -]{3,48}',title):return ''
    return _towns().get(_canon(title),'')


_STREET = re.compile(r'\b(?:ул\.|улиц[аы]\b|просп(?:ект|\.|т\b)|пр-т\b|наб\.|набережная|переулок|пер\.|пр-д\b|проезд|площадь|пл\.|шоссе|бульвар|линия\b|км\b|дом\b(?=\.?\s*\d)|корп\.|строение|этаж)\s*',re.I)
_ADDRESS = re.compile(r'^(?:\d+[а-я]?(?:/\d+)?|(?:д|дом|корп|стр)[. ]+\d+\w*)$',re.I)


def split_place(city,venue):
    """Название города для статистики, площадка и уличный адрес для билета."""
    raw=(venue or '').strip()
    parts=[s.strip() for s in re.split(r'\s*[,;·]\s*',raw) if s.strip()]
    cities={}
    for i,part in enumerate(parts):
        label=re.sub(r'^(?:г\.?\s+|город\s+)', '',part,flags=re.I)
        found=_town(label) if len(parts)>1 else _CITIES.get(label.casefold())
        if found:cities[i]=found
    if len(set(cities.values()))>1 or city and cities and city not in cities.values():
        return city,raw,''
    city=city or next(iter(cities.values()),'')
    parts=[s for i,s in enumerate(parts) if i not in cities]
    # «8 Марта, 15» — адрес даже без слова «улица». Не смешиваем его с названием площадки.
    for i,part in enumerate(parts):
        numbered=i+1<len(parts) and _ADDRESS.fullmatch(parts[i+1])
        if _STREET.search(part) or _ADDRESS.fullmatch(part) or numbered:
            return city,', '.join(parts[:i]),', '.join(parts[i:])
    return city,', '.join(parts),''


def _city(metadata):
    city=_name(_location(metadata))
    if city:
        return _town(city) or city
    cities=set()
    for line in metadata.splitlines()[:40]:
        if m:=re.match(r'^(?:адрес(?: площадки| проведения| кинотеатра| музея| театра)?|место проведения)\s*[:—–]\s*(.+)',line,re.I):
            for part in re.split(r'[,;·]',m[1]):
                if name:=_town(part):cities.add(name)
    if cities:return next(iter(cities)) if len(cities)==1 else ''
    # В билетах без отдельного поля города часто остаётся только адрес зала.
    # Учитываем только одну однозначную подпись, исключая рекламные блоки.
    found=set()
    for name in _AIRPORTS:
        if re.search(r'^адрес\s*:\s*[^;\n]{0,80}\b'+re.escape(name)+r'\b',metadata,re.I|re.M):
            found.add(name)
        if re.search(r'(?:^|\n|[ ·,]|адрес:\s*|место проведения:\s*)'+re.escape(name)+
                     r'(?=,\s*(?:ул\.|улица|проспект|пр-т|наб\.|площадь|бульвар|пер\.)|[ \t]*$)',metadata,re.I|re.M):
            found.add(name)
    return found.pop() if len(found)==1 else ''


_DEADLINE = re.compile(r'крайни[йе]|срок|действ(?:ует|ител)|продаж|оплат|вернуть|возврат|период регистрации|окончание регистрации',re.I)
_CONFIRM = re.compile(r'билет\w*.{0,80}на (?:мероприятие|событие|концерт)\b',re.I)
_SLOT = _DATE.pattern + r'[, ]+(?:в )?(?:[01]?\d|2[0-3]):[0-5]\d'
_INTERVAL = re.compile(r'(?:с )?' + _SLOT + r' до ' + _SLOT, re.I)


def timed_ticket(body,posted):
    """В подтверждении название стоит отдельной строкой перед интервалом события."""
    lines=body.splitlines()[:20]
    matches=[]
    for i in range(2,len(lines)-1):
        if not _CONFIRM.search(lines[i-2]) or _DEADLINE.search(lines[i]):continue
        # После разбора таблицы две даты, два времени и «до» могут оказаться
        # в пяти разных строках. Объединяем только интервал целиком.
        stop_at=i+1
        interval=lines[i]
        span=re.split(r'\bдо\b',interval,flags=re.I)
        if len(span)!=2 or not all(_DATE.search(s) and _clock(s) for s in span):
            for stop_at in range(i+2,min(i+6,len(lines))):
                interval=' '.join(lines[i:stop_at])
                if _INTERVAL.fullmatch(interval):break
            else:continue
            span=re.split(r'\bдо\b',interval,flags=re.I)
        start,stop=(_day(s,posted) for s in span)
        clock,finish=(_clock(s) for s in span)
        if not start or not stop or (start,clock)>=(stop,finish):continue
        if not 0<=(date.fromisoformat(start)-date.fromisoformat(posted)).days<=730:continue
        if (date.fromisoformat(stop)-date.fromisoformat(start)).days>7:continue
        title=_name(lines[i-1])
        if not title or _DEADLINE.search(title) or _OFFER.search(title) or _UNSAFE.search(title) or admissions.PERSONAL.search(title):continue
        location=lines[stop_at].split('(',1)[0].strip()
        city,separator,venue=location.partition(',')
        if not separator or not (city:=_town(city)):continue
        venue=_name(venue.strip())
        if not venue or admissions.PERSONAL.search(venue) or re.search(r'\b(?:ул\.|улица|дом|проезд|переулок|проспект|метро|квартир\w*)\s',venue,re.I):continue
        # В названии площадки могут быть собственные кавычки.
        venue=venue.strip(' ,')
        if venue.count('«')>venue.count('»'):venue+='»'
        if title.count('«')>title.count('»'):title+='»'
        matches.append(dict(title=title,date=start,time=clock,end=stop,end_time=finish,
                            city=city.strip(),venue=venue,specific=True))
    return matches[0] if len(matches)==1 else None


def _headline(body):
    """Название работы в пояснении к билету, даже если разметка разорвала строку."""
    names={}
    for m in _WORK.finditer(body):
        title=_name(m[2])
        prefix=body[max(0,m.start()-120):m.start()]
        if not title or _OFFER.search(prefix):continue
        if part:=_SUBTITLE.match(body,m.end()):
            sub=_name(part[1])
            if sub and sub.casefold()!=title.casefold():
                title=_name(title.rstrip('.')+'. '+sub) or title
        names[title]=_tag(m[1])
    return next(iter(names.items())) if len(names)==1 else ('','')


def registration_title(subject):
    """Название без кавычек в подтверждении регистрации на конкретное событие."""
    m=re.fullmatch(r'(?:(?:ваша )?регистрация|вы зарегистрированы) на (?:мероприятие|событие)'
                   r'\s*(?:[:—–-]\s*|\s+)(.{3,110})',' '.join(subject[:512].split()),re.I)
    if not m:return ''
    text=m[1].strip()
    if not text[0].isupper() or _OFFER.search(text) or _CANCEL.search(text) or _PENDING.search(text):
        return ''
    if re.search(r'\b(?:заверш\w*|заканчива\w*|закры[тл]\w*|откры[тл]\w*|пройдена|подтвер\w*|'
                 r'успешн\w*|заявк\w*|принята|началась|откроется|доступна|имя|участник\w*)\b',text,re.I):
        return ''
    return _name(text)


def _titles(line):
    if _LEGAL.search(line) and not re.search(r'(?:мероприятие|фильм|спектакль|концерт|выставка)\s*[:«"]',line,re.I):
        return []
    if genre:=_GENRE.search(line):
        headline,_=_headline(line)
        if headline:return [headline]
        line=line[genre.end():]
    quoted = [_name(value) for value in _QUOTES.findall(line)]
    if any(quoted):
        return [s for s in quoted if s]
    if title:=registration_title(line):
        return [title]
    if m:=_HEADER.match(line) or _EXTRA_LABEL.match(line) or _ITEM.match(line):
        return [_name(m[1])]
    if m:=re.search(r'\bбилет(?:ы)? на (?:(?:спектакль|концерт|показ|фильм|выставку|экскурсию|мероприятие) )?([^,\n]{2,92})',line,re.I):
        return [_name(m[1])]
    return []


_ORDER_TITLE = re.compile(
    r'^\s*([^\n]{2,100}?)\s*(?:\(?\d{1,2}\+\)?\s*)?'
    r'\(\s*(?:\d{1,2}[./]\d{1,2}[./]\d{4}|\d{1,2}\s+[а-яё]+\s+\d{4})\s*(?:в|,)?\s*\d{1,2}:\d\d\s*\)\s*$',re.I)
_UNIT_PRICE = re.compile(r'^\d[\d ]{0,8}(?:[.,]\d\d)?\s*(?:р\.?|руб\.?|₽)$',re.I)


def _price_column(lines,i):
    """В части билетов при чтении таблицы остаются только цены перед площадкой."""
    stop=i+1
    prices=0
    while stop<len(lines):
        if _NUMBERED_TICKET.fullmatch(lines[stop]):stop+=1
        if stop>=len(lines) or not _UNIT_PRICE.fullmatch(lines[stop]):break
        prices+=1
        stop+=1
    if prices and (_NUMBERED_TICKET.fullmatch(lines[i+1]) or
                   stop<len(lines) and re.match(r'^(?:(?:площадка|место проведения)\s*[:—–]|итого\b)',lines[stop],re.I)):
        return prices
    return 0


def has_ticket_prices(body):
    """Цена строки без итога не подтверждает полную сумму заказа."""
    lines=text_only(body).splitlines()[:240]
    return any(_ORDER_TITLE.match(line) and _price_column(lines,i)>1 for i,line in enumerate(lines))


def _sections(body):
    """Именованные строки чека разделяем до извлечения места и времени каждого события."""
    lines = body.splitlines()[:240]
    starts = []
    ordered = []
    for i,line in enumerate(lines):
        line=line.strip()
        order_item=_ORDER_TITLE.match(line)
        if order_item and (_PERSONALIZED.search('\n'.join(lines[i+1:i+5])) or _price_column(lines,i)):
            label=_HEADER.match(order_item[1]) or _EXTRA_LABEL.match(order_item[1])
            if title:=_name(label[1] if label else order_item[1]):ordered.append((i,title))
            continue
        header=_HEADER.match(line) or _EXTRA_LABEL.match(line)
        if not (header or _ITEM.match(line) or _GENRE.search(line) or
                ((_RELEVANT.search(line) or re.match(r'^\d+[.)]\s+',line)) and _QUOTES.search(line))):
            continue
        if _WHERE.match(line) or _WHEN.match(line):
            continue
        names=_titles(line)
        if not any(names) and header and not header[1] and i+1<len(lines):
            following=lines[i+1].strip()
            if not (_WHEN.match(following) or _WHERE.match(following) or _LABEL_ONLY.fullmatch(following)):
                names=[_name(following)]
        for name in names:
            if name:
                starts.append((i,name))
        if len(starts)>40:
            break
    # За таблицей оплаченных мест могут идти объявления с названиями других спектаклей.
    if ordered:starts=ordered
    for j,(pos,title) in enumerate(starts):
        end=next((k for k,_ in starts[j+1:] if k>pos),len(lines))
        yield title,'\n'.join(lines[pos:min(pos+18,end)])


def _next_slot(line, following, posted, *, explicit=False):
    """Короткая дата после названия. Диапазон или несколько сеансов не подходят."""
    stamp = _DAY.match(line)
    if not stamp:
        return '', ''
    suffix = line[stamp.end():].strip(' ,·')
    if suffix and not re.fullmatch(r'(?:в )?\d\d?:\d\d',suffix):
        return '', ''
    clock = _clock(suffix or following) if suffix or _CLOCK.fullmatch(following) else ''
    day = _day(line, posted)
    if not day and stamp[7] and not stamp[9] and (clock or explicit):
        start = date.fromisoformat(posted)
        month = _MONTHS.get(stamp[8].casefold()[:3])
        if month:
            for year in (start.year, start.year+1):
                try:
                    candidate = date(year, month, int(stamp[7]))
                except ValueError:
                    continue
                if 0 <= (candidate-start).days <= 180:
                    return candidate.isoformat(), clock
    if day and 0 <= (date.fromisoformat(day)-date.fromisoformat(posted)).days <= 730:
        return day, clock
    return '', ''


def _venue_schedule(text, title, posted):
    """Шапка билета с площадкой, городом и адресом между названием и началом."""
    if not title:return None
    lines=text.splitlines()[:24]
    for i,line in enumerate(lines[:10]):
        if i+4>=len(lines):break
        if line.strip(' «»"“”').casefold()!=title.casefold():continue
        place,city,address=lines[i+1:i+4]
        if not (city:=_town(city)):continue
        if not re.match(r'^(?:адрес|место проведения|площадка|место|зал|клуб)\s*[:—–]',address,re.I):continue
        if not _STREET.search(address) or _STREET.search(place) or admissions.PERSONAL.search(place):continue
        if not (venue:=_name(place)) or _OFFER.search(place) or _DEADLINE.search(place):continue
        day,clock=_next_slot(lines[i+4],lines[i+5] if i+5<len(lines) else '',posted)
        if not day or not clock:return None
        if any(_DAY.match(s) or _WHEN.search(s) for s in lines[i+5:]):return None
        return day,clock,city,venue
    return None


def _datetime(chunk,subject,posted,title=''):
    candidates=[]
    lines=[subject,*chunk.splitlines()[:24]]
    for i,line in enumerate(lines):
        if _DEADLINE.search(line) or re.search(r'\b(?:покупк|чек|заказ от|заказ №|(?:дата|время) заказа|оформлен|плат[её]ж|сформирован|правила|отмен|рожден|выдач|выпуск|выписк|приобрет|продан|куплен|issued|printed|purchase|payment)',line,re.I):
            continue
        following=lines[i+1] if i+1<len(lines) else ''
        if i and title and title.casefold() in lines[i-1].casefold():
            day,clock=_next_slot(line,following,posted)
            if day:
                candidates.append(day+' '+clock)
                continue
        if m:=_WHEN.search(line):
            value=m[1]
            if not m.start() and line.casefold().startswith('дата ') and not _DATE.search(value):
                day,clock=_next_slot(value,following,posted,explicit=True)
                if day:
                    candidates.append(day+' '+clock)
                    continue
            if _CLOCK.fullmatch(following) and not _clock(value):
                value+=' '+following
            candidates.append(value)
            continue
        if not _DATE.search(line):
            continue
        if _RELEVANT.search(line) or _clock(line) or re.match(r'^(?:дата\s*[:—]|когда|начало)',line,re.I):
            candidates.append(line)
    found={}
    for value in candidates:
        if len(_DATE.findall(value))>1:continue
        when=_day(value,posted)
        if not when or not 0 <= (date.fromisoformat(when)-date.fromisoformat(posted)).days <= 730:
            continue
        found.setdefault(when,set())
        if clock:=_clock(value):found[when].add(clock)
    if len(found)!=1:
        return '',''
    when,clocks=next(iter(found.items()))
    clocks = admissions.start_times(subject + '\n' + chunk) or clocks
    if not clocks:
        clocks={_clock(m[1]) for m in re.finditer(r'^(?:начало|время(?: начала| сеанса| посещения| проведения)?|сеанс)\s*[:—]?\s*(?:в\s+)?(\d\d?:\d\d[^\n]{0,8})',chunk,re.I|re.M)}
    clock=next(iter(clocks)) if len(clocks)==1 else ''
    return when,clock


_LABEL_ONLY=re.compile(
    r'^(?:дата(?: и время)?|время) (?:заказа|покупки|оплаты|оформления)\s*[:—–]?\s*$|'
    r'^(?:дата(?: и время)?(?: начала| сеанса| проведения| посещения| спектакля| события| концерта| мероприятия| экскурсии)?|'
    r'время(?: начала| сеанса| посещения)?|начало(?: сеанса| концерта| мероприятия)?|когда|'
    r'площадка|кинотеатр|кино[ -]?клуб|театр|музей|место проведения|место встречи|адрес|город)\s*[:—–]?\s*$',re.I)


def _ticket_lines(body):
    """Мобильные письма и таблицы нередко делят подпись и значение на две строки."""
    lines=[line.strip() for line in body.splitlines() if line.strip()]
    for n in range(len(lines)-1):
        line,value=lines[n],lines[n+1]
        if not line:continue
        # Отдельная ячейка с жанром не начинает новое событие.
        if (_STYLE_ONLY.fullmatch(line) and _tag(value) and not _WHERE.match(value)
                and not _QUOTES.search(value) and not _DATE.search(value)):
            lines[n]='Жанр: '+value
            lines[n+1]=''
            continue
        header=_HEADER.match(line) or _EXTRA_LABEL.match(line)
        if header and not header[1] and _ORDER_TITLE.match(value):
            lines[n]=line.rstrip(' :—–-')+': '+value
            lines[n+1]=''
            continue
        if not _LABEL_ONLY.fullmatch(line):continue
        if not value or _LABEL_ONLY.fullmatch(value) or _HEADER.match(value) or _EXTRA_LABEL.match(value):continue
        if re.match('дата|время|когда|начало',line,re.I) and not (_DATE.search(value) or _clock(value)):
            short=_DAY.fullmatch(value)
            if not (short and short[8] and short[8].casefold()[:3] in _MONTHS):continue
        if re.search(r'^(?:номер|ряд|место|билет|цена|заказ|фио|код|сумма|имя|почта|ваш гид)\b',value,re.I):continue
        lines[n]=line.rstrip(' :—–')+': '+value
        lines[n+1]=''
    return '\n'.join(filter(None,lines))


_INDEXED_TICKET=re.compile(r'^билет\s*[№#]\s*\d{1,2}\s*$',re.I)
_SERIAL=re.compile(r'^номер(?: билета)?\s*:\s*([0-9]{4,24})$',re.I)


def _indexed_show(body):
    """Шапка заказа без подписи названия. Номер места в списке не идентификатор билета."""
    lines=body.splitlines()
    if len(lines)<5 or not re.match(r'^дата(?: и время)?\s*:',lines[1],re.I) or not _DATE.search(lines[1]):
        return '',set()
    if not any(_WHERE.match(line) for line in lines[2:5]):return '',set()
    if not _clock(lines[1]) and not re.match(r'^начало\b',lines[2],re.I):return '',set()
    if _HEADER.match(lines[0]) or _EXTRA_LABEL.match(lines[0]) or _OFFER.search(lines[0]):return '',set()
    indices=[i for i,line in enumerate(lines) if _INDEXED_TICKET.fullmatch(line)]
    if not indices:return '',set()
    numbers=set()
    for i,stop in zip(indices,indices[1:]+[len(lines)]):
        serials=[m[1] for line in lines[i+1:min(i+8,stop)] if (m:=_SERIAL.fullmatch(line))]
        if len(serials)!=1:return '',set()
        numbers.add(key('ticket',serials[0]))
    title=re.sub(r'[.!· ]+\d{1,2}\s+билет(?:[аa]|ов)?[.!]?$','',lines[0],flags=re.I)
    return _name(title),numbers


def _row_events(row,mid,older,body,serials=None,*,file_issued=False):
    from .engine import safe_title
    subject = ' '.join(row.get('subject','').split())[:480]
    if memberships.digital_item(_address(row)[1],memberships.clean(subject+' '+body))[1]=='Кино':
        return [],''
    if (re.match(r'(?i)^(?:реклама\b|предложение дня|афиша на неделю|(?:успейте )?купить билет)',body.lstrip())
            or _BODY_CANCEL.search(body[:600]) or _PENDING.search(body[:300])):
        return [],''
    # После кнопки заказа часто следуют карточки других событий.
    stop=re.search(r'^(?:открыть|скачать|получить) (?:все )?билеты\s*[»›→>]*\s*$',body,re.I|re.M)
    if stop and _PERSONALIZED.search(body[:stop.start()]):body=body[:stop.start()]
    body=_ticket_lines(body)
    full=subject+'\n'+body
    if (_PENDING.search(subject) or _LOUNGE.search(full[:1200]) or _TRAVEL.search(full[:190])
            or _CANCEL.search(subject) or _OFFER.search(subject)):
        return [],''
    local,domain=_address(row)
    vendor=_classify(domain,local)
    name,specialty=culture.provider(domain)
    kind_provider=bool(name)
    posted=row['date']
    order=order_in_subject(subject) or next((m[1].upper() for rx in _ORDERS for m in rx.finditer(full)
                                           if re.search(r'\d',m[1]) and not _INDEXED_TICKET.fullmatch(m[0])), '')
    sections=list(_sections(body))
    # Именованные строки русских билетов имеют собственные жанры, время и адреса.
    structured=sections and any(_HEADER.match(line) or _EXTRA_LABEL.match(line) for line in body.splitlines()
                                if re.match('[а-яё]',line,re.I))
    admission=admissions.applies(full,specialty)
    if admission and admissions.blocked(full):return [],''
    if admission and not structured and len(sections)<=1:
        if _FOREIGN_AD.match(body.lstrip()):
            return [],''
        parsed=admissions.parse(row,mid,name,specialty,body,_name)
        if parsed:return parsed
        if specialty in admissions.VENUE_TYPES or not kind_provider and not _CULTURE.search(subject):
            return [],''
    issued=file_issued or bool(kind_provider and row.get('attachment') and re.search(r'\bбилеты? на\b',subject,re.I)
                and re.search(r'\b(?:ваш(?:и)? билет|билет\w* (?:в приложении|во вложении)|заказ\w*\s*[№#]|дата (?:начала|события)|начало мероприятия)',body,re.I))
    if _OFFER.search(body[:190]) and not _PERSONALIZED.search(body[:190]):return [],order
    if re.search(r'регистрация подтверждена',subject,re.I) and not (_CULTURE.search(full) or _PERSONALIZED.search(body)):
        return [],order
    if kind_provider and order:
        head=full[:1600]
        issued=issued or _SOLD.search(body[:1600]) or _ISSUED.search(head) or (
            admissions.TICKET.search(head) and re.search(r'\b(?:оплачен\w*|оплатили|плат[её]ж прош[её]л)\b',head,re.I))
    exact=bool(issued or _SOLD.search(subject) or (_PAY.search(subject) and (_RELEVANT.search(full) or sections)))
    fixed=bool(order and _RELEVANT.search(subject))
    if not exact and not fixed and not (kind_provider and _PERSONALIZED.search(body[:1600])):
        return [],order
    if not kind_provider and not (_CULTURE.search(full[:2500]) or _RELEVANT.search(full[:240]) and re.search(r'афиша|театр|музей|ticket|концерт|экскурси|событи[ея]',full[:190],re.I)):
        return [],order
    timed=timed_ticket(body,posted)
    if timed and len(sections)<=1:
        sections=[(timed['title'],body)]
    if not sections and kind_provider and exact:
        title,numbers=_indexed_show(body)
        if not title:
            lines=body.splitlines()[:12]
            for i,line in enumerate(lines[2:],2):
                if not _CONFIRM.search(lines[i-2]):
                    continue
                day,clock=_next_slot(line,lines[i+1] if i+1<len(lines) else '',posted)
                if day and clock and not admissions.PERSONAL.search(lines[i-1]):
                    title=admissions._label(lines[i-1],_name)
                    if title:break
        if title:
            sections=[(title,body)]
            if numbers and serials is not None:serials[mid]=numbers
    if not sections:
        # Не принимаем имя юридического лица или название билетной кассы за название концерта.
        named,_=_headline(body)
        names=[x for x in _titles(subject) if x] or ([named] if named else [])
        if not names and not body:
            names=[_name(e['title']) for e in older if e.get('title')]
        sections=[(name,body) for name in names if name] or [('',body)]
    result=[]
    for title,chunk in sections:
        previous=next((e for e in older if _name(e.get('title'))==title),None)
        metadata=chunk if len(sections)>1 else body
        where=_WHERE.search(metadata)
        venue=_name(where[1]) if where else ''
        city,venue,address=split_place(_city(metadata),venue)
        place_tag,place_city=culture.venue_hint(venue)
        city=city or place_city
        start,time=_datetime(metadata,subject,posted,title)
        if not start and kind_provider and len(sections)==1 and (exact or _PERSONALIZED.search(metadata[:190])):
            schedule=_venue_schedule(metadata,title,posted)
            if schedule and (not city or city==schedule[2]) and (not venue or venue==schedule[3]):
                start,time,city,venue=schedule
        if previous and not body and previous['status'] in ('planned','changed'):
            start=previous['date']
            time=previous['time']
            city=city or _name(previous.get('city'))
        first=chunk.partition('\n')[0]
        genre=_STYLE.search(metadata)
        label=_HEADER.match(first) or _EXTRA_LABEL.match(first)
        primary=_tag(first[:label.start(1)]) if label else ''
        tag=(_tag(genre[1]) if genre else '') or primary or _tag(title)
        if not tag and _ORDER_TITLE.match(first):
            tag=_tag(first) if _GENRE.search(first) else _tag(venue)
        if timed and timed['title']==title:
            # Название площадки может содержать, например, слово «оркестр».
            # Само по себе оно не указывает жанр этого события.
            tag=tag or _tag(subject)
        else:
            tag=tag or _tag(first[:320]) or _tag(subject) or place_tag or specialty or _tag(chunk[:650]) or _tag(venue)
        if not tag and previous:
            tag={'cinema':'Кино','excursion':'Экскурсии'}.get(previous['kind'],'')
        tag=event_genre(title,tag)
        if not tag and not title and not kind_provider and not _SOLD.search(subject):
            continue
        if not title and not exact and not fixed:
            continue
        if not start:
            time=''
        label=title or ('Электронный билет' if not tag else {'Кино':'Билет в кино','Экскурсии':'Билет на экскурсию'}.get(tag,tag))
        if not tag:
            tag='Без категории'
        kind={'Кино':'cinema','Экскурсии':'excursion'}.get(tag,'culture')
        if any(e['status']=='cancelled' for e in older):
            continue
        if previous and previous['status']=='changed' and previous['date']:
            start,time=previous['date'],previous['time']
        event=dict(id='event-'+key('show',mid,label,start,time),kind=kind,title=safe_title(label),
                   date=start,end='',time=time,city=city,origin='',show_kind=tag,venue=venue,
                   booked=posted,provider=name or vendor[0],specific=bool(title),sources=[mid],
                   status='planned' if start else 'review',ticket=True)
        if address:event['address']=address
        if count:=ticket_count(metadata):
            event['ticket_count']=count
        if timed and timed['title']==title and (not previous or previous['status']!='changed'):
            event.update(timed,status='planned')
            event['id']='event-'+key('show',mid,event['title'],event['date'],event['time'])
        if previous and previous['status']=='changed':
            event['status']='changed'
        result.append(event)
    return result,order



def _event_reservations(row, mid, brand, ref, facts, cancelled, operator):
    """Голое описание Event не является выданным билетом."""
    items = [item for item in structured_facts(row, Reservation) if item.kind == 'culture']
    if not items:
        return None
    if admissions.blocked(facts) or _PENDING.search(facts[:300]) or _FOREIGN_AD.search(facts[:180]):
        return []
    events = []
    for item in items:
        if ref and item.ref and item.ref != ref:
            continue
        marker = (operator, item.ref or ref)
        if item.status == 'cancelled' and marker[1]:
            cancelled.add(marker)
        if item.status != 'planned':
            continue
        if not 0 <= (date.fromisoformat(item.day) - date.fromisoformat(row['date'])).days <= 730:
            continue
        title, venue = _name(item.name), _name(item.venue)
        if not title or not (brand or venue):
            continue
        tag = _tag(title) or admissions.genre(title) or _tag(venue) or admissions.genre(venue) or 'Без категории'
        kind = {'Кино': 'cinema', 'Экскурсии': 'excursion'}.get(tag, 'culture')
        event = dict(id='event-' + key('show', mid, title, item.day, item.time), kind=kind, title=title,
                     date=item.day, end='', time=item.time, city=item.city, origin='', show_kind=tag,
                     venue=venue, booked=row['date'], provider=brand or venue, specific=True,
                     sources=[mid], status='planned', ticket=True)
        if len(items) == 1 and (count := ticket_count(row.get('text') or '')):
            event['ticket_count'] = count
        events.append((event, marker))
    return events


def _ticket_documents(row, ref):
    from .attachments import checked_texts
    from .life.read import _clean
    for raw in checked_texts(row.get('_attachment_texts')):
        text = _ticket_lines(_FOOTER.split(_clean(raw[:12000]), maxsplit=1)[0])
        if (_BODY_CANCEL.search(text[:600]) or _PENDING.search(text[:300]) or _OFFER.search(text[:250])
                or admissions.cancelled(text[:600]) or _TRAVEL.search(text[:190])):
            continue
        codes = admissions.order_numbers(text)
        if len(codes) > 1 or ref and codes and admissions.reference(text) != ref:
            continue
        yield text


def _ticket_files(row, events, documents, mail_ref):
    """Дополняем выданные билеты только совместимыми полями связанных документов."""
    details = defaultdict(list)
    fields_to_fill = ('date','time','end','end_time','city','venue')
    for text in documents:
        names = {}
        for name,part in _sections(text):
            line=part.partition('\n')[0]
            if _HEADER.match(line) or _EXTRA_LABEL.match(line):
                names[name]=_tag(line)
        if len(names) > 1:
            continue
        title = next(iter(names),'')
        timed = timed_ticket(text, row['date'])
        if timed:
            if title and title!=timed['title'] and title not in _titles(timed['title']):continue
            title=timed['title']
        # Даже неподходящее для вывода название (например, с #) различает
        # билеты. Не подставляем его в пустую карточку без проверки.
        matches = [e for e in events if not title or
                   (not e['specific'] and admissions._label(title,_name)) or
                   (e['specific'] and e['title'].casefold()==title.casefold())]
        if len(matches) != 1:
            continue
        event = matches[0]
        if timed:
            if all(not event.get(k) or event[k].casefold()==timed[k].casefold() for k in fields_to_fill):
                details[event['id']].append(dict(timed,tag=_tag(title)))
            continue
        day, clock = _datetime(text, '', row['date'], title or event['title'])
        if not day:
            day, clock = admissions.visit(text, row['date'])
        panel = None if day else _venue_schedule(text, title or event['title'], row['date'])
        if panel:
            day, clock, city, venue = panel
        if not day:
            # Вторая часть билета может содержать только площадку. Номер заказа
            # нужен в самом письме и в документе, название должно совпадать.
            if not (title and event['specific'] and event['date'] and mail_ref
                    and admissions.reference(text)==mail_ref):continue
            if _DAY.search(text) or _CLOCK.search(text) or _WHEN.search(text):continue
            day=event['date']
        elif day < row['date'] or day == row['date'] and not _WHEN.search(text):
            continue
        if event['date'] and event['date'] != day or event['time'] and clock and event['time'] != clock:
            continue
        if not panel:
            where = _WHERE.search(text)
            venue = _name(where[1]) if where and not admissions.PERSONAL.search(where[1]) else ''
            city = _town(_city(text))
            city,venue,_ = split_place(city,venue)
        if any(value and event.get(field) and value.casefold()!=event[field].casefold()
               for field,value in (('venue',venue),('city',city))):
            continue
        details[event['id']].append(dict(date=day,time=clock,city=city,venue=venue,title=title,tag=names.get(title)))
    for event in events:
        fields = {k:{d[k] for d in details[event['id']] if d.get(k)} for k in (*fields_to_fill,'title','tag')}
        if not fields['date'] or any(len(values)>1 for values in fields.values()):
            continue
        if not event['specific'] and fields['title']:
            event.update(title=fields['title'].pop(), specific=True)
        if event['show_kind']=='Без категории' and fields['tag']:
            tag = fields['tag'].pop()
            event.update(show_kind=tag,kind={'Кино':'cinema','Экскурсии':'excursion'}.get(tag,'culture'))
        for field in fields_to_fill:
            if not event.get(field) and fields[field]:
                event[field] = fields[field].pop()
        if event['status']=='review':
            event.update(status='planned',ticket_file=True)


def _complete_schedule(candidates):
    """У билета и подтверждения одного заказа могут быть разные заполненные поля."""
    bookings=defaultdict(list)
    for event,marker in candidates:
        if marker[1] and not marker[1].startswith('copy:'):
            bookings[marker].append(event)
    for group in bookings.values():
        if len(group)<2 or not any(e['specific'] and not e['date'] for e in group):
            continue
        names={e['title'].casefold() for e in group if e['specific']}
        dates={e['date'] for e in group if e['date'] and e['status'] in ('planned','changed')}
        if len(names)!=1 or len(dates)!=1:continue
        if any(len({e.get(k,'').casefold() for e in group if e.get(k)})>1
               for k in ('date','time','city','venue','end','end_time')):
            continue
        dated=next(e for e in group if e['date'] and e['status'] in ('planned','changed'))
        for event in group:
            if not event['specific'] or event['date'] or event['status']!='review':continue
            for field in ('date','time','end','end_time'):
                if dated.get(field):event[field]=dated[field]
            event['status']=dated['status']


def enhance(report,rows):
    """Пересчитать только билетную часть. В маршрут и в платёж попадает однозначное событие."""
    from .engine import safe_title
    if report.get('mode')=='health':
        return report
    previous=defaultdict(list)
    stay=[]
    for event in report['events']:
        if event['kind'] not in _KINDS:
            stay.append(event)
            continue
        for mid in event['sources']:
            previous[mid].append(event)
    candidates=[]
    cancelled=set()
    serials={}
    seen=set()
    for row in rows:
        day=row.get('date') or ''
        if not day or day>report['asof'] or not priority(row):
            continue
        try:
            date.fromisoformat(day)
        except ValueError:
            continue
        mid=key('mail',row.get('id','')) if row.get('id') else key('content',row.get('sender',''),day,row.get('subject',''),row.get('text',''))
        if mid in seen:
            continue
        seen.add(mid)
        domain=_address(row)[1]
        brand,_=culture.provider(domain)
        operator=admissions.issuer(domain)
        subject=row.get('subject') or ''
        body=text_only((row.get('text') or '')[:60000])[:12000]
        # Рекламный хвост не должен поставлять второе событие, номер заказа или дату.
        if _PROMO_START.match(body) and not _CANCEL.search(subject):continue
        body=_PROMO_START.split(_FOOTER.split(body,maxsplit=1)[0],maxsplit=1)[0]
        facts=' '.join((subject+' '+body).split())
        ref=admissions.reference(facts,subject)
        cancelled_head=_CANCEL.search(subject) or admissions.cancelled(facts)
        cancelled_body=''
        if not cancelled_head and body:
            head=body[:600]
            if _BODY_CANCEL.search(head):cancelled_body=head
        if cancelled_head or cancelled_body:
            if ref:cancelled.add((operator,ref))
            for item in structured_facts(row, Reservation):
                if item.kind == 'culture' and item.ref and (not ref or item.ref == ref):
                    cancelled.add((operator, item.ref))
            for rx in _ORDERS:
                for m in rx.finditer(row['subject']+'\n'+cancelled_body):
                    if re.search(r'\d',m[1]):cancelled.add((operator,m[1].upper()))
            continue
        reservations = _event_reservations(row, mid, brand, ref, facts, cancelled, operator)
        if reservations is not None:
            if reservations:
                report['sources'][mid] = dict(subject=brand or 'Подтверждение билетов', domain=domain,
                                              date=day, body=bool(row.get('text')))
                candidates.extend(reservations)
            continue
        documents=()
        mail_ref=ref
        if row.get('_attachment_texts') and not admissions.blocked(facts) and not _PENDING.search(body[:300]):
            documents=tuple(_ticket_documents(row,ref))
            if not ref:
                # Номер бывает только на билете. Разные номера не задают общую бронь.
                refs={code for doc in documents if (code:=admissions.reference(doc))}
                if len(refs)>1:documents=()
                elif refs and not admissions.order_numbers(facts,subject):ref=refs.pop()
        issued=bool(brand) and any(_SOLD.search(doc[:320]) or _ISSUED.search(doc[:320]) for doc in documents)
        events,order=_row_events(row,mid,previous[mid],body,serials,file_issued=issued)
        if not events and len(documents)==1 and admissions.visit(documents[0],day)[0]>=day:
            # У независимой площадки единственная подпись места бывает во вложении.
            if parsed:=admissions.parse(row,mid,brand,culture.provider(domain)[1],documents[0],_name):
                events,order=parsed
                for event in events:event['ticket_file']=True
        if not events:
            continue
        if documents:
            _ticket_files(row,events,documents,mail_ref)
        source=report['sources'].setdefault(mid,dict(subject=safe_title(subject),domain=domain,date=day,body=bool(row.get('text'))))
        if ref or order.startswith('copy:'):source['subject']=brand or 'Подтверждение билетов'
        for event in events:
            candidates.append((event,(operator,ref or order)))
    _complete_schedule(candidates)
    groups=defaultdict(list)
    output=[]
    included=set()
    quantities=defaultdict(set)
    # Дубликат оплаты без номера не должен восстанавливать отменённую бронь.
    # Подтверждение с другим номером того же дня остаётся самостоятельным.
    def signature(e,issuer):
        return (e['title'].casefold(),e['date'],e['time'],e['city'],issuer)
    cancelled_days={signature(e,marker[0]) for e,marker in candidates if e['date'] and marker in cancelled}
    orders={}
    for e,marker in sorted(candidates,key=lambda x:(not x[0]['specific'],not x[0]['date'],x[0]['booked'],x[0]['id'])):
        sig=signature(e,marker[0])
        ref=marker[1] if not marker[1].startswith('copy:') else ''
        if marker in cancelled or not ref and sig in cancelled_days:
            continue
        match=None
        if marker[1]:
            options=[x for x in groups[marker] if (not e['specific'] or x['title'].casefold()==sig[0]) and
                     (not e['date'] or x['date']==e['date']) and (not e['time'] or not x['time'] or x['time']==e['time'])]
            if len(options)==1:
                match=options[0]
            elif not e['specific'] and options:
                continue
        if not match and e['specific'] and e['date'] and (e['time'] or e['venue']):
            # Разные заказы на один сеанс объединяем только при явных номерах отдельных билетов.
            options=[x for x in groups[sig] if (not ref or orders.get(x['id'],ref)==ref or
                     e['sources'][0] in serials and x['sources'][0] in serials and e['time'] and
                     e['venue'] and e['venue'].casefold()==x['venue'].casefold())
                     and (not e['venue'] or not x['venue'] or x['venue'].casefold()==e['venue'].casefold())]
            if len(options)==1:match=options[0]
        if match:
            if ref:
                orders[match['id']]=ref
                if match not in groups[marker]:groups[marker].append(match)
            if e.get('ticket_count'):quantities[match['id']].add(e['ticket_count'])
            for field in ('city','venue','address','time','end','end_time'):
                if not match.get(field) and e.get(field):match[field]=e[field]
            match['sources']=list(dict.fromkeys(match['sources']+e['sources']))
            match['booked']=min(match['booked'],e['booked'])
            continue
        if e['id'] not in included:
            output.append(e)
            if ref:orders[e['id']]=ref
            if e.get('ticket_count'):quantities[e['id']].add(e['ticket_count'])
            included.add(e['id'])
            if marker[1]:
                groups[marker].append(e)
            groups[sig].append(e)
    by_source=defaultdict(set)
    events={x['id']:x for x in stay+output}
    alias=defaultdict(set)
    for x in output:
        counts=quantities[x['id']]
        numbers={n for mid in x['sources'] for n in serials.get(mid,())}
        if numbers:counts.add(len(numbers))
        if len(counts)==1:x['ticket_count']=next(iter(counts))
        else:x.pop('ticket_count',None)
        for mid in x['sources']:
            by_source[mid].add(x['id'])
            for prev in previous[mid]:
                alias[prev['id']].add(x['id'])
    report['events']=sorted(events.values(),key=lambda x:(x.get('date') or x.get('booked',''),x['time'],x['id']))
    if report['trips'] and (output or previous):
        # Теперь известны место и дата даже у билета, которого не было в первой выборке.
        from .life import _trips
        report['trips']=_trips(report['events'])
    for op in report['operations']:
        if op.get('event') in events:
            continue
        choices={e for s in op['sources'] for e in by_source[s]} or alias[op.get('event')]
        ident=next(iter(choices)) if len(choices)==1 else ''
        op.update(event=ident,event_date=events[ident]['date'] if ident else '')
    return report

