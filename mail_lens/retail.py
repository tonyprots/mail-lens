"""Подтверждения от магазинов, операторов касс и Авито. Без номеров и названий личных вещей."""
from __future__ import annotations

from collections import Counter, defaultdict
import re
from . import health, newsletters, memberships
from .profile import _BRANDS, _DOMAINS, _classify
from .finance.extract import extract
from .finance.receipts import avito_payment, before_promo, gateway, settled_by_advance
from .intake import key, normalize, text_only

_RECEIPT = re.compile(r'\b(?:кассовый |электронный |фискальный )?чек\b(?![- ]лист)|фискальный документ', re.I)
_CASHBOX = re.compile(r'(?:^|\.)(?:(?:ofd|pofd|1-ofd|ofd1|ofd-ya|ofd-ya-kassa|ofd-initpro|ofd-yandex|'
                       r'yandexofd|ofdt|ofdru|platformaofd|taxcom|taxcom-check|atol|kontur-f|checkkontur|'
                       r'konturcheck|check-online|evotor|ofdplus|ofd-tandem|beeline|yookassa|yoomoney|money\.yandex|cloudpayments|cp|'
                       r'ofd\.yandex|check\.yandex|ofd\.kontur|ofd\.taxcom)\.ru|(?:ofd-ya|ofd\.yandex)\.net)$', re.I)
_GOLD_APPLE = r'золот(?:ое яблоко|ого яблока|ому яблоку|ом яблоке|ым яблоком)|gold[ -]?apple(?!\.[a-z])'
_GOLD_ENTITY = re.compile(r'(?:ооо +|общество с ограниченной ответственностью +)?[«"]?екатеринбург яблоко[»"]?')
_GOLD_HEADER = re.compile(r'\b(?:ооо|чек|от) +[«"]?екатеринбург яблоко(?=[»"]|$| на (?:сумму )?\d| инн\b|[.·,:])')
_GOLD_PROMO = re.compile(r'\b(?:реклама|розыгрыш|скидк\w*|промокод\w*|чек за товар|подарочн\w* карт\w*'
                         r'.{0,55}за чек|(?:подарок|бонус\w*) (?:за|на|к|при) заказ[еу]?|закажит\w*|order now)\b',re.I)
_NAMES = {
    'Самокат': r'умный р[ие]тейл|самокат|samokat',
    'Перекрёсток': r'(?:торговый дом |тд )?перекресток|perekrestok|перекресток[ .-]онлайн',
    'Впрок': r'впрок|vprok',
    'Яндекс Лавка': r'яндекс[ .-]*лавк[аиу]|yandex[ .-]*lavka',
    'Яндекс Еда': r'яндекс[ .-]*еда|yandex[ .-]*(?:eats|eda)',
    'Деливери': r'деливери клаб|delivery[ .-]?club|маркет деливери',
    'Купер': r'купер|купера|сбер[ -]?маркет|инстамарт сервис|kuper',
    'ВкусВилл': r'вкус[ -]?вилл|vkus[ -]?vill',
    'Пятёрочка': r'пятерочка|агроторг|pyaterochka',
    'Магнит': r'магнит|тандер',
    'Лента': r'(?:гипер|супер|мини)?[ -]?лента(?:[ .-]?онлайн)?|lenta[ .-]?online',
    'АШАН': r'ашан|auchan',
    'Дикси': r'дикси(?: юг)?',
    'METRO': r'метро кэш энд керри|metro cash (?:and|&) carry',
    'Азбука вкуса': r'азбука вкуса',
    'SPAR': r'спар миддл волга|myspar',
    'О’КЕЙ': r'о[’\x27]кей',
    'Утконос': r'утконос онлайн|utkonos',
    'Додо Пицца': r'додо пицца|dodo ?pizza',
    'Много лосося': r'много лосося',
    'Якитория': r'якитория|yakitoriya',
    'Штолле': r'штолле|stolle',
    'JustFood': r'джаст фуд|justfood',
    'М.Видео': r'м[ .-]*видео|m[ .-]*video',
    'Эльдорадо': r'эльдорадо|eldorado',
    'Ситилинк': r'ситилинк|citilink',
    'Регард': r'регард мск',
    'Детский мир': r'детский мир|detmir',
    'Технопарк': r'технопарк',
    'Мегамаркет': r'(?:сбер)?мегамаркет|(?:sber)?megamarket',
    'Rendez-Vous': r'рандеву|rendez-vous',
    'Яндекс Маркет': r'яндекс[ .-]?маркет|market\.yandex',
    'Wildberries': r'вайлд[ -]?берри[зс]|wild[ -]?berries|рвб|р[ .]в[ .]б',
    'Ozon': r'ozon|озон|интернет[ -]решения',
    'Ozon fresh': r'ozon fresh|озон фреш',
    'Мир Кубиков': r'мир[ .-]?кубиков|mir[ .-]?kubikov|икстрим',
    'Подписные издания': r'(?:комплект[ -])?подписные[ -]издания|podpisnie',
    '585 Золотой': r'585[ *.-]*золотой|585[ .-]?zolotoy',
    '585 GOLD': r'585[ *.-]*(?:gold|голд)',
    'PiterGSM': r'(?:piter|питер)[ .-]?(?:gsm|гсм)',
    'Peter Justesen': r'peter justesen|петер (?:юстесен|джастесен)',
    'Магазин ВКонтакте': r'магазин (?:вконтакте|vk)|(?:вконтакте|vk)[ .-](?:магазин|store)',
    'SOKOLOV': r'sokolov(?: jewelry)?|соколов ювелир',
    'SUNLIGHT': r'sunlight|санлайт',
    'Бронницкий ювелир': r'бронницкий ювелир',
    'Мосигра': r'мосигра|mosigra',
    'Hobby Games': r'hobby[ -]?games|хобби[ -]?геймс',
    'Book24': r'book[ -]?24|бук[ -]?24',
    'Читай-город': r'читай[ -]?город',
    'Буквоед': r'буквоед|bookvoed',
    'Лабиринт': r'лабиринт[ -]ру|labirint',
    'ЛЭТУАЛЬ': r'л[эе]туаль|letu',
    'Золотое Яблоко': _GOLD_APPLE,
    'Спортмастер': r'спортмастер|sportmaster',
    'DNS': r'днс ритейл|dns[ -]?shop',
    'Lamoda': r'ламода|lamoda',
    'SELA': r'sela|с[эе]ла мфг',
    'ZARINA': r'zarina|зарина мфг',
    'befree': r'befree|бифри мфг',
    'Periodica': r'periodica',
    'Airalo': r'airalo',
    'SimpleWine': r'simple[ .-]?wine|симпл[ .-]?вайн|симпл(?: вино)?',
    'Красное&Белое': r'красное\s*(?:&|и|\+)\s*белое|красное белое',
    'ВинЛаб': r'винлаб|wine[ -]?lab',
    'Ароматный Мир': r'ароматный мир|amwine',
    'Бристоль': r'бристоль',
    'WineStyle': r'wine[ -]?style|вайнстайл',
    'LUDING': r'лудинг|luding',
}
_SELLERS = [(title,re.compile(r'(?<![\w-])(?:'+pattern+r')(?![\w-])')) for title,pattern in _NAMES.items()]
_FIELD = re.compile(
    r'\b(?:наименование (?:пользователя|поставщика|продавца|организации)|продавец|организация|магазин|поставщик|'
    r'пользователь (?:ккт|кассы)|торговая точка|наименование торгового объекта|название магазина|торговая организация|'
    r'получатель(?: платежа| средств)?|наименование получателя|интернет-магазин|организация-продавец|'
    r'место (?:осуществления )?(?:расчета|расчетов)|адрес сайта продавца|адрес сайта магазина|сайт магазина|'
    r'адрес \(место\) расчетов|retailplace|providername)\b(?:[ \t]*\(\d{4}\))?[ \t]*'
    r'(?:[:=—–]|\n|(?=ооо |ао |пао |зао |https?://))\s*([^\n;]{2,130})')
_LEGAL = re.compile(r'\b(?:ооо|ао|оао|пао|зао|гуп|акционерное общество|акционерного общества|'
                    r'обществ[оа] с ограниченной ответственностью)\s+')
_GIFT_PREFIX = re.compile(r'^((?:(?:ваш|кассовый|электронный) )?чек) *(?:\+ *(?:\(\d{1,2}\) )?|и )подарок *[.!•·—-] +')
_MERCHANT_ID = re.compile(r'\b(?:инн(?: (?:пользователя|продавца|ккт))?|userinn)\b(?: *\(1018\))? *[:=№-]? *(\d{10})\b')
_MERCHANTS = {'7734443270':'ВкусВилл','7814148471':'Лента','9714053621':'Wildberries',
              '7841330634':'Подписные издания','7723875857':'Мир Кубиков'}
_TAIL = re.compile(r'\s+(?:инн\b|огрн\b|адрес\b|товар\w* |состав заказа|итого\b|наименование товара|'
                   r'рекомендуем\b|подарок\b|бонус\w*\b|получите\b|подпишите\w*|акци[яию]\b|скидк\w*)')
_SITE = re.compile(r'(?i)(?:https?://)?([a-z0-9][a-z0-9.-]*\.[a-z]{2,})(?:[/#?]\S*)?')
_SITE_RECEIPT = re.compile(
    r'(?:(?:кассовый чек|чек|квитанция) от (?:интернет[ -]магазина )?|receipt from )'
    r'[«"]?(?:www\.)?((?:[a-z0-9-]{1,63}\.)+[a-z]{2,24})[»"]?[.!]?')
_SHARED = re.compile(r'(?:^|\.)(?:(?:eda|go|delivery|market-delivery)\.yandex\.ru|eats\.yandex\.com|yandexgo\.com)$',re.I)
_LAVKA = re.compile(r'\b(?:(?:заказ(?:а|у|е)?|доставк[аиу]|чек)\s*(?:[№#]?\s*[\d-]{4,24}\s+)?(?:из|от|в)\s+(?:яндекс[ .-]*)?лавк[иаеу]|'
                    r'яндекс[ .-]*лавк[аиу][.: —-]+(?:ваш )?(?:заказ|чек)|заказ (?:из )?яндекс[ .-]*лавк[аиу])\b')
_RENTAL = re.compile(r'(?:аренд|прокат|поездк|кикшеринг|разблокировк)\w*.{0,26}\bсамокат\w*|'
                     r'\bсамокат\w*.{0,26}(?:аренд|прокат|поездк|кикшеринг|разблокировк)')
_NEG = re.compile(r'код для|кредит|парол|проверьте чек|чек в подарок|за каждый чек|загрузите чек|розыгрыш|кешбэк за чек|пример чека|ожидает оплаты|коррекци|скидк|промокод|купон|получите чек|чек будет|пришлем чек|подарок к чеку')
_APPLIANCES=('Холодильник','Стиральная машина','Микроволновая печь','Кофемашина','Пылесос')
_ELECTRONICS=('Наушники','Смартфон','Ноутбук','Планшет','Монитор','Телевизор','Электронная книга')
_DEVICES={label.lower():label for label in _APPLIANCES+_ELECTRONICS}
_ITEMS = (
    ('Молочные продукты',r'молоко|кефир|творог|йогурт|сметан[аыу]|сыр(?:ы|ок)?'),
    ('Овощи и фрукты',r'яблок[ои]|банан[ыа]?|томат[ыа]?|помидор[ыа]?|огур(?:ец|цы)|авокадо|виноград|овощи|фрукты'),
    ('Выпечка',r'хлеб|батон|булочка|багет|круассан'),
    ('Мясо и рыба',r'филе|говядина|курица|свинина|лосось|форель|рыба'),
    ('Напитки',r'сок|чай|кофе|лимонад|вода'),
    ('Бакалея',r'макароны|спагетти|крупа|гречка|рис'),
    ('Сладости',r'шоколад|печенье|конфеты|мороженое'),
    ('Вино',r'вино|просекко|шампанское|каберне|шардоне|совиньон'),
    ('Товары для дома',r'салфетки|полотенц[ае]|средство для мытья|бумага туалетная'),
    ('Готовая еда',r'пицц[аыу]|роллы|суши|паста карбонара|плов|поке|хинкали|борщ|сырники|блины|шаурма'),
    ('Замороженные продукты',r'пельмени|вареники|замороженн[а-я]+'),
    ('Бытовая техника','|'.join(_APPLIANCES).lower()),
    ('Электроника','|'.join(_ELECTRONICS).lower()),
    ('Конструкторы',r'конструктор[аы]?|lego|лего'),
    ('Украшения',r'серьги|серьга|кулон|подвеска|кольцо|браслет|ювелирн\w* издели[ея]'),
    ('Книги',r'книг[аиу]|издание в переплете|печатное издание'),
    ('Настольные игры',r'настольн\w* игр\w*'),
    ('Одежда и обувь',r'футболка|кроссовки|платье|рубашка|ботинки|брюки|джинсы|кеды|куртка'),
)
_CATEGORIES=[(label,re.compile(r'\b(?:'+rx+r')\b')) for label,rx in _ITEMS]
_BEAUTY = tuple((name,re.compile(r'\b(?:'+rx+r')\b')) for name,rx in (
    ('Парфюмерия',r'парфюм\w*|духи|туалетная вода|eau de (?:parfum|toilette)'),
    ('Макияж',r'помада|тушь|пудра|румяна|тени для век|тональн\w* (?:крем|основа)|блеск для губ'),
    ('Уход за волосами',r'шампунь|кондиционер для волос|(?:бальзам|маска|масло) для волос'),
    ('Уход за кожей',r'(?:крем|гель|маска|сыворотка|молочко) для (?:лица|тела|рук|умывания)|мицеллярная вода|тоник'),
))
_WINE = {'SimpleWine','Красное&Белое','ВинЛаб','Ароматный Мир','Бристоль','WineStyle','LUDING'}


def _words(text):
    return ' '.join(text.lower().replace('ё','е').replace('\u200b','').split())


def lavka_checkout(text):
    """В подтверждении Еды магазин указан над таблицей, до названий блюд и рекламы."""
    parts=re.split(r'\b(?:блюд[оа]|состав заказа|товары в заказе)\b',_words(text_only(text[:6500])),maxsplit=1)
    if len(parts)!=2 or not re.search(r'\bитого?\b',parts[1]):return False
    header=parts[0]
    order=re.search(r'\bзаказ *[№#] *\d{3,15}[-‐‑‒–—−]\d{2,14}\b',header[:900])
    if not order:return False
    shop=header[order.end():]
    return bool(len(shop)<700 and re.search(r'\bяндекс[ .-]*лавка\b',shop)
                and not re.search(r'\b(?:реклама|рекомендуем|промокод|попробуйте|закажите|скидк\w*)\b',shop))


_RUB_QUOTE=r'(\d{1,3}(?: \d{3}){1,2}|\d{1,9})(?:[,.](\d{1,2}))? *(?:₽|руб(?:ля|лей|ль)?\.?)(?!\w)'
_CHECKOUT_LABELS={
    'Яндекс Лавка': r'^итого *: *',
    'PiterGSM': r'\bваш заказ(?: [а-яa-z]{2,18})? *[№#] *\d{4,20}\b(?:(?!\b(?:покупк|доставк|подарок|скидк|заказ)\w*).){0,120}?\bна сумму *[:—–]? *',
    'Мир Кубиков': r'\bитого *[:—–]? *',
    'SimpleWine': r'\b(?:итого|сумма заказа) *[:—–]? *',
    'Золотое Яблоко': r'\b(?:итого(?: к оплате)?|сумма заказа|стоимость заказа|всего к оплате) *[:—–]? *',
}
_CHECKOUT_LABELS.update(dict.fromkeys(('SELA','befree','ZARINA','Periodica'),
                                    r'\b(?:итого|итоговая стоимость|сумма заказа|стоимость заказа) *[:—–]? *'))
_CHECKOUT={name:re.compile(label+_RUB_QUOTE+('$' if name=='Яндекс Лавка' else ''),re.M)
           for name,label in _CHECKOUT_LABELS.items()}


def _checkout_amounts(shop,row):
    """Цена при оформлении уже найденного заказа. Не подтверждает оплату."""
    raw=row.get('text') or ''
    body=text_only(raw[:12000])
    if shop=='Яндекс Лавка':
        if not lavka_checkout(raw):return
        text='\n'.join(_words(line) for line in body.splitlines())
    else:
        subject=row.get('subject') or ''
        domain=newsletters.address(row.get('sender') or '').partition('@')[2]
        if has_receipt(domain,subject,raw) or re.search(r'\b(?:кассовый чек|фискальный документ)\b',body[:1200],re.I):return
        text=_words(subject+' '+body)
        text=re.split(r'\b(?:рекомендуем|реклама|отписаться|следующий заказ|промокод|вам также|получите скидку)\b',
                      text,maxsplit=1)[0]
    for m in _CHECKOUT[shop].finditer(text):
        yield int(m[1].replace(' ',''))*100+int((m[2] or '').ljust(2,'0'))


# У многобрендовых продавцов в чеке видно только юрлицо, без конкретного магазина.
_LEGAL_ENTITIES={
    'мэлон фэшн груп':('Мэлон Фэшн Груп','Одежда'),
    'мэлон фешн груп':('Мэлон Фэшн Груп','Одежда'),
    'melon fashion group':('Мэлон Фэшн Груп','Одежда'),
    'сэла мфг':('SELA','Одежда'),
    'села мфг':('SELA','Одежда'),
    'айдол мфг':('IDOL','Одежда'),
    'зарина мфг':('ZARINA','Одежда'),
    'бифри мфг':('befree','Одежда'),
    'лав репаблик мфг':('LOVE REPUBLIC','Одежда'),
    # Получатель известен, но это может быть услуга площадки или оплата за товар.
    'кех екоммерц':('Авито','Платежи на Авито'),
    'кех екоммерс':('Авито','Платежи на Авито'),
    'глория джинс':('Gloria Jeans','Одежда'),
    'корпорация глория джинс':('Gloria Jeans','Одежда'),
    'остин':('O’STIN','Одежда'),
    'модный континент':('Модный Континент','Одежда'),
    'купишуз':('Lamoda','Одежда'),
    'табер трейд':('Подружка','Косметика'),
    'алькор и ко':('ЛЭТУАЛЬ','Косметика'),
    'иль де ботэ':('Иль де Ботэ','Косметика'),
    'рив гош':('РИВ ГОШ','Косметика'),
    'фпк':('ФПК','Дорога'),
    'федеральная пассажирская компания':('ФПК','Дорога'),
    'российские железные дороги':('РЖД','Дорога'),
    'ржд':('РЖД','Дорога'),
    'центральная ппк':('Центральная ППК','Дорога'),
    'центральная пригородная пассажирская компания':('Центральная ППК','Дорога'),
    'северо западная пригородная пассажирская компания':('СЗППК','Дорога'),
    'сзппк':('СЗППК','Дорога'),
    'аэроэкспресс':('Аэроэкспресс','Дорога'),
    'авиакомпания победа':('Победа','Дорога'),
    'авиакомпания уральские авиалинии':('Уральские авиалинии','Дорога'),
    'авиакомпания сибирь':('Авиакомпания «Сибирь»','Дорога'),
    'авиакомпания россия':('Авиакомпания «Россия»','Дорога'),
    'московский метрополитен':('Московский метрополитен','Транспорт'),
    'петербургский метрополитен':('Петербургский метрополитен','Транспорт'),
    'мосгортранс':('Мосгортранс','Транспорт'),
}
_RETAIL_CATEGORIES={name:cat for name,cat in _LEGAL_ENTITIES.values() if cat in ('Одежда','Косметика')}
RECEIPT_SELLERS=frozenset(_NAMES).union(_RETAIL_CATEGORIES)


def _entity_hints(fields):
    """Полное совпадение юрлица до суммы или конца поля. ИП и ФИО не используются."""
    for field in fields:
        for token in _LEGAL.split(field)[1:]:
            value=re.split(r'\b(?:на сумму|(?:на|от) (?=\d)|(?:за |по )?заказ[ау]?(?= *[№#\d])|инн|итого|адрес|огрн)\b|[\d,;]',token,maxsplit=1)[0]
            name=' '.join(re.findall(r'[а-яa-z]+',value)).removesuffix(' и')
            if name in _LEGAL_ENTITIES:yield _LEGAL_ENTITIES[name]


def _seller_header(head):
    """«Чек + (1) подарок. АО …» и «Чек … Подарок от АО …» устроены по-разному."""
    head=_GIFT_PREFIX.sub(r'\1 ',head)
    return re.split(r' \+ | и подарок| получите | бонус| подарок | промокод | скидк\w* ',head,maxsplit=1)[0]


def _seller_fields(text):
    body=text_only(text[:6500]).lower().replace('ё','е')
    body=re.split(r'(?:рекомендуем|получите скидку|отписаться|следующий заказ|реклама\b|промокод)',body,maxsplit=1)[0]
    fields=_FIELD.findall(body)
    # В электронном чеке юрлицо иногда указано под шапкой «Кассовый чек / Приход».
    for line in body[:600].splitlines():
        if re.match(r'(?:\d+[.):] |наименование товара|состав заказа|итого\b)',line):break
        if _LEGAL.match(line.lstrip('*')) or _GOLD_ENTITY.fullmatch(_words(line)):fields.append(line)
        if line.strip() and len(line)<70 and any(rx.fullmatch(line.strip(' *«»"')) for _,rx in _SELLERS):
            fields.append(line)
        if re.match(r'^сайт *:',line) and re.search(r'\bgoldapple\.',line):fields.append(line)
    # В некоторых чеках после итога повторяется короткая шапка продавца.
    # ИНН покупателя, поставщика, ОФД или банка сюда не попадают.
    lines=body.splitlines()[:100]
    for i,line in enumerate(lines):
        if _LEGAL.match(line) and len(line)<100 and re.search(r'\bинн\b',' '.join(lines[i:i+2])):
            fields.append(line)
    return fields,lines


def receipt_site(head,text=''):
    """Домен в позиции продавца. Не используем произвольные ссылки и подписи."""
    match=_SITE_RECEIPT.fullmatch(head)
    if not match or match[1] not in _DOMAINS:return ''
    site=match[1]
    name=_DOMAINS[site][0]
    if text:
        fields,lines=_seller_fields(text)
        # При другом получателе или неизвестном юрлице нельзя полагаться на тему.
        for field in fields:
            value=_words(field).strip(' *«»"')
            if value==name.casefold() or (url:=_SITE.fullmatch(value)) and url[1].removeprefix('www.')==site:
                continue
            return ''
        if any(_MERCHANTS.get(num,name)!=name for line in lines for num in _MERCHANT_ID.findall(line)):
            return ''
    return site


def seller_details(head,text):
    """В заголовке и полях ФФД могут быть как юрлицо, так и домен места расчёта."""
    head=_seller_header(head)
    fields,lines=_seller_fields(text)
    fields.insert(0,head)
    names=set()
    if _GOLD_HEADER.search(head):
        if re.search(r'\b(?:покупатель|клиент|получатель чека)\b',head):
            fields[0]=''
        else:
            names.add('Золотое Яблоко')
    for line in [head,*lines]:
        if re.search(r'\b(?:покупатель|клиент|банк|поставщик|офд|агент)\b',line):continue
        names.update(_MERCHANTS[num] for num in _MERCHANT_ID.findall(line) if num in _MERCHANTS)
    seller=[]
    for field in fields:
        field=_TAIL.split(_words(field),maxsplit=1)[0]
        if re.search(r'\b(?:покупатель|клиент|банк|поставщик|офд|агент|подарок)\b',field):continue
        if _GOLD_ENTITY.fullmatch(field):names.add('Золотое Яблоко')
        if _RENTAL.search(field):continue
        if re.search(r'\b(?:улица|ул\.|проспект|пр-т|переулок|шоссе|площадь|проезд)\s',field):continue
        for site in _SITE.finditer(field):
            brand=_classify(site[1],'')
            if brand and brand[2] in ('Еда','Покупки') and brand[0] in _NAMES:
                names.add(brand[0])
        field=re.sub(r'(?:https?://|www\.)\S+|\b[\w.-]+\.(?:ru|com|net|org|example)\b\S*',' ',field)
        seller.append(field)
        if not re.search(r'\b(?:ozon|озон|вб|wb|wildberries|вайлдберриз|рвб) (?:банк|bank|финанс|тревел|travel)\b',field):
            names.update(name for name,rx in _SELLERS if rx.search(field))
    if 'Ozon fresh' in names:names.discard('Ozon')
    if 'Яндекс Лавка' in names:names.discard('Яндекс Еда')
    if 'Впрок' in names:names.discard('Перекрёсток')
    return names,set(_entity_hints(seller)),' '.join(seller)


def has_receipt(domain,subject,text=''):
    """В заголовке оператора иногда указана только оплата. Нужен сам чек в письме."""
    if _RECEIPT.search(subject):return True
    if _CASHBOX.search(domain) and (site:=receipt_site(_words(subject[:440]),text)):
        return _DOMAINS[site][0] in RECEIPT_SELLERS
    return bool(_CASHBOX.search(domain) and re.search(
        r'\b(?:платеж (?:прошел|выполнен|принят)|оплата (?:прошла|принята|заказа)|вы заплатили|квитанция)\b',
        _words(subject[:440])) and re.search(r'\b(?:кассовый чек|фискальный документ)\b',_words(text_only(text[:1600]))))


def receipt_shop(domain, subject, text=''):
    """Общая касса Яндекса без указания сервиса не подтверждает заказ Лавки."""
    cashbox=_CASHBOX.search(domain)
    shared=_SHARED.search(domain)
    if not (cashbox or shared):return ''
    receipt=has_receipt(domain,subject,text)
    head=_words(subject[:440])
    if _NEG.search(head) or _RENTAL.search(head) or memberships.subscription_notice(head+' '+text[:1200]):return ''
    if shared and re.search(r'(?:^|\.)(?:eda\.yandex\.ru|eats\.yandex\.com)$',domain,re.I) and lavka_checkout(text):return 'Яндекс Лавка'
    if not receipt and not (shared and re.search(r'\bзаказ\w*\b',subject,re.I)):return ''
    if cashbox and _SITE_RECEIPT.fullmatch(head) and not receipt_site(head,text):return ''
    names,entities,_=seller_details(head if receipt else '',text)
    if entities:
        # У юрлица может не быть розничного бренда. Перевозчик магазином не становится.
        if len(entities)!=1:return ''
        name,cat=entities.pop()
        if _RETAIL_CATEGORIES.get(name)!=cat:return ''
        names.add(name)
        if len(names)!=1:return ''
    if 'Золотое Яблоко' in names and _GOLD_PROMO.search(head):return ''
    if shared:
        if _LAVKA.search(head) or _LAVKA.match(_words(text[:200])):
            names.add('Яндекс Лавка')
            names.discard('Яндекс Еда')
        return 'Яндекс Лавка' if names=={'Яндекс Лавка'} else ''
    return names.pop() if len(names)==1 else ''


def category(name):
    """Два вида магазина, которые принимает формат shopRecords."""
    return 'Продукты' if name in _BRANDS['Еда'] and name not in _WINE else 'Покупки'


def expense_category(name,current=''):
    """У списания может быть более точная категория, чем у самого магазина."""
    if current not in ('','Покупки','Без категории','Нужно уточнить покупку','Продавец не определён'):
        return current
    return _RETAIL_CATEGORIES.get(name) or category(name)


_NOT_RETAIL_PAYMENT = re.compile(
    r'\b(?:зачет\w*|аванс\w*|предоплат\w*|полный расчет|возврат\w*|сторн\w*|отмен\w*|не оплачен\w*|'
    r'подписк\w*|абонемент\w*|автопродлен\w*|премиум|premium|subscription|membership|refund|'
    r'\w*билет\w*|бронирован\w*|бронь|поездк\w*|аренд\w*|прокат\w*|такси|покупатель|промокод\w*)\b')


def _saved_seller(source):
    domain=source.get('domain','')
    subject=source.get('subject','')
    head=_words(subject)
    if (not has_receipt(domain,subject) or _NEG.search(head) or _NOT_RETAIL_PAYMENT.search(head)
            or newsletters.is_promo(subject) or memberships.subscription_notice(head)
            or health.is_health(dict(sender='billing@'+domain,subject=subject))):
        return ''
    if _CASHBOX.search(domain):return receipt_shop(domain,subject)
    brand=_classify(domain,'')
    return brand[0] if brand and brand[0] in RECEIPT_SELLERS else ''


def recover_receipts(report):
    """Вернуть в ленту пропущенные чеки по сохранённым темам без создания оплат и заказов."""
    if report.get('mode')!='general' or report.get('documents'):return report
    sources=report.get('sources',{})
    entries=report.get('operations',())
    counts=Counter(s for op in entries for s in op.get('sources',()))
    used={s for group in ('shopRecords','ozonOrders','subscriptions','events','trips',
                          'taxiRides','cityRides','cityMentions')
          for row in report.get(group,()) for s in (*row.get('sources',()),row.get('source')) if s}
    added=[]
    for op in entries:
        refs=op.get('sources',())
        if (op.get('status')!='confirmed' or op.get('event') or op.get('refund_of')
                or not op.get('currency') or type(op.get('amount')) is not int or op['amount']<=0
                or op.get('category') not in ('Покупки','Продукты','Одежда','Косметика','Техника',
                                              'Книги','Еда','Без категории','Нужно уточнить покупку','Продавец не определён')
                or not refs or any(s not in sources or s in used or counts[s]!=1 for s in refs)):
            continue
        # Отсутствие названия в одном из чеков не даёт права угадывать по сумме.
        names={_saved_seller(sources[s]) for s in refs}
        if len(names)!=1:continue
        shop=names.pop()
        if not shop or shop in ('Ozon','Авито'):continue
        if op.get('title') in RECEIPT_SELLERS and op['title']!=shop:continue
        refs=sorted(refs,key=lambda s:sources[s]['date'])
        if sources[refs[-1]]['date']>report['asof']:continue
        added.append(dict(title=shop,date=sources[refs[0]]['date'],kind='receipt',status='receipt',
                          category=category(shop),summary='',amount=op['amount'],currency=op['currency'],sources=refs))
    if added:
        records=report.setdefault('shopRecords',[])
        records.extend(added)
        records.sort(key=lambda r:r['date'],reverse=True)
    return report


_DEVICE_LINE=re.compile(
    r'^(?:1[.:)] +|наименование (?:товара|предмета расчета) *[:—-]? +)'
    r'(?:(?:беспроводные|проводные|игровой|вертикальный|робот)[ -])?'
    r'('+'|'.join(_DEVICES)+r')\b.{0,120}? +'
    r'\d{1,9}(?:[.,]\d{1,2})? *(?:шт\b|[×хx*] *\d|₽|руб\b)')
_DEVICE_NAME=re.compile(r'\b(?:'+'|'.join(_DEVICES)+r')\b')
_ACCESSORY=re.compile(
    r'\b(?:для|под|чех\w*|сумк\w*|пленк\w*|защит\w*|стекл\w*|фильтр\w*|мешк\w*|насадк\w*|'
    r'кабел\w*|заряд\w*|переходник\w*|адаптер\w*|аккумулятор\w*|креплен\w*|накладк\w*|'
    r'аксессуар\w*|запчаст\w*|подставк\w*|услуг\w*|доставк\w*|ремонт\w*|сервис\w*|настройк\w*|'
    r'гаранти\w*|страхов\w*|аренд\w*|подар\w*|комплект\w*|бесплатно|case|cover|sleeve|charger|adapter|for|cable)\b')
_SUMMARY_END=re.compile(r'\b(?:итого?|вознаграждение|рекомендуем|получите|акции|следующий заказ|'
                        r'реклама|вам также|похожие товары|промокод|купите|розыгрыш|дарим|в подарок)\b')


def _summary(text,shop='',*,detail=True):
    # Только известные категории из строк товаров. Не экспортируем исходный текст.
    text=_SUMMARY_END.split(text,maxsplit=1)[0]
    start=re.search(r'наименование (?:товара|предмета)|состав заказа|товары в заказе|\bблюдо\b|\b1[.:)]\s|'
                    r'\*[^*]{2,150}\*\s*\d|(?:шт|кг)\.?\s+\d+[.,]\d\d',text)
    if not start:
        start=re.search(r'кассовый чек|наименование|\b\d+\s*[×хx*]\s*\d+',text)
    if not start:return ''
    lines=text[start.start():]
    # Название магазина и «парфюмерная вода» не означают продукты или напитки.
    categories=_BEAUTY if shop=='Золотое Яблоко' or _RETAIL_CATEGORIES.get(shop)=='Косметика' else _CATEGORIES
    groups=[name for name,rx in categories if rx.search(lines)]
    if detail and groups in (['Электроника'],['Бытовая техника'],['Электроника','Книги']):
        matched=_DEVICE_LINE.match(lines)
        if (matched and (len(groups)==1 or matched[1]=='электронная книга')
                and not _ACCESSORY.search(lines) and not _DEVICE_NAME.search(lines,matched.end(1))
                and not re.search(r'\b\d{1,3}[.:)] +|наименование товара',lines[matched.start(1):])):
            return _DEVICES[matched[1]]
    return ', '.join(groups[:5])


_PICKUP = re.compile(r'\b(?:заберите (?:ваш |свой )?(?:заказ|товар|посылку)|получите (?:его|ее|заказ|посылку) в пункте выдачи|'
                     r'заказ (?:уже )?(?:ждет вас|готов к выдаче)|вам пора забрать заказ)\b')
_SELLER_VISIT = re.compile(r'\b(?:к вам (?:уже |скоро )?(?:при)?едет покупатель|покупатель (?:уже |скоро )?(?:при)?едет к вам)\b')
_SELLER_PICKUP = re.compile(r'\bпокупатель (?:выбрал|оформил) самовывоз\b')
_SELLER_SENT = re.compile(r'\b(?:(?:заказ|посылка|товар)\s+(?:уже )?отправлен[а]? покупателю|'
                          r'вы отправили (?:(?:заказ|посылку)(?! продавцу| обратно)|товар покупателю)|'
                          r'вы (?:сдали|передали) (?:заказ|посылку|товар) (?:в пункт|курьеру))\b')
_SELLER_PAID_INVITE = re.compile(r'^(?:\W*авито\W+доставка\W+){0,3}(?:получите|заберите) оплату'
                                 r'(?: за (?:ваш )?(?:заказ|товар))?(?:$|[.!:,]| №|\W+перейти к)')
_AT_PICKUP = re.compile(r'\b(?:заказ|посылка|товар)\s+(?:(?:уже )?(?:доставили|доставлен[а]?|прибыл[а]?) )?в пункте? выдачи\b')
_SALE = re.compile(r'\b(?:покупатель (?:уже )?(?:забрал|получил|принял) (?:ваш )?(?:заказ|товар|посылку)|'
                   r'(?:заказ|товар|посылка) (?:уже )?(?:выдан[а]?|передан[а]?) покупателю|'
                   r'вы продали (?:товар|вещь)|поздравляем с продажей)\b')
_AVITO_UNCONFIRMED = re.compile(r'\b(?:пример (?:уведомления|письма|сообщения)|инструкция|не (?:получилось|удалось) '
                                r'(?:продать|подтвердить|завершить|передать|отправить|доставить|оформить)|'
                                r'(?:продажа|сделка) (?:не состоялась|сорвалась|отменена))\b')
_AVITO_STAGES = (
    ('seller_new','seller_pickup','seller_visit','seller_sent','seller_ready','seller_payout','sale',
     'seller_cancelled','seller_return'),
    ('buyer_sent','pickup','collected','order','buyer_return'),
)


def avito_event(row):
    """Роль адресата и подтверждённый этап. Идентификаторы нужны только при слиянии."""
    subject=_words((row.get('subject') or '')[:500])
    if re.search(r'размещени[ея] объявлени|услуг[аи] продвижения|продвижение объявлени|оплата тарифа|пакет размещени',subject):
        return 'service',''
    if (newsletters.is_promo(subject) or newsletters._PROMO.search(subject) or '?' in subject
            or re.search(r'^(?:как|если|что делать|когда|почему|чтобы|после того как)\b',subject)):
        return 'seller',''
    raw=before_promo(text_only((row.get('text') or '')[:6500]))
    if _RECEIPT.search(subject) or re.search(r'\b(?:оплачен\w*|оплатили|квитанция|оплата)\b',subject):
        # Номер заказа услуги площадки не обозначает покупку товара.
        if avito_payment(subject,raw)[1] in ('Реклама','Услуги','Пополнения','Доставка'):
            return 'service',''
    body=_words(raw[:900])
    # «Когда покупатель заберёт заказ» указывает на роль, но продажу не подтверждает.
    lead=re.split(r'\b(?:когда|как только|если|чтобы|после того как|полезно знать|частые вопросы|'
                  r'узнать,? как|как (?:передать|отдать|подтвердить|оформить|завершить|получить|проверить|провести|найти))\b',
                  body,maxsplit=1)[0].strip()
    if '?' in lead:lead=''
    # Не склеиваем последнее слово темы и первое слово текста в ложное подтверждение.
    words=subject+'. '+lead
    if _AVITO_UNCONFIRMED.search(words):return 'seller',''
    plain=re.sub(r'(?<=заказ) *[№#] *[\w/-]+(?= |[.,!]|$)','',words)
    if re.search(r'\bпокупатель (?:отменил (?:ваш )?заказ|отказался от заказа)\b',plain):
        return 'seller','seller_cancelled'
    if re.search(r'\b(?:покупатель вернул (?:вам )?(?:заказ|товар|посылку)|(?:товар|заказ) вернулся к вам)\b',plain):
        return 'seller','seller_return'
    if re.search(r'\bвы вернули (?:свой )?заказ\b(?! из| частично)',plain):
        return 'cancel','buyer_return'
    if re.search(r'\b(?:не (?:достав\w*|выдан\w*|выкуплен\w*|забрал\w*|получил\w*)|будет (?:отправлен|выдан|передан))\b',words):
        return 'seller',''
    if re.search(r'\b(?:отмен\w*|возврат\w*|отказался|не выкуплен)\b',subject):
        if 'покупатель' in subject or _SELLER_VISIT.search(words) or _SELLER_PICKUP.search(words):return 'seller',''
        return 'cancel',''
    if _SALE.search(plain) and not re.search(r'\b(?:если|когда|чтобы)\b',subject):return 'sale','sale'
    if _SELLER_VISIT.search(words):return 'seller','seller_visit'
    if _SELLER_PICKUP.search(words):return 'seller','seller_pickup'
    if _SELLER_SENT.search(plain):return 'seller','seller_sent'
    if _AT_PICKUP.search(plain) and re.search(r'\bпокупател(?:ь|ю)\b',subject+' '+body[:350]):
        return 'seller','seller_ready'
    if _SELLER_PAID_INVITE.match(subject) or _SELLER_PAID_INVITE.match(lead):return 'seller','seller_payout'
    if re.search(r'\b(?:у вас новый заказ|оформлен новый заказ)\b',subject):return 'seller','seller_new'
    if re.search(r'покупатель (?:оплатил|заказал|оформил|выбрал)|вам заказ|у вас новый заказ|'
                 r'оформлен новый заказ|вы продали|вы отправили|отправьте (?:товар|заказ|посылку)|ваш товар|'
                 r'заказ у вас|вы передали|получите деньги|получить деньги|переведем вам|передайте (?:заказ|посылку)|'
                 r'доставлен[ао]? покупателю|покупателю нужно забрать|вы отправляете|вы сдали заказ|'
                 r'посылка покупателю|покупатель.{0,35}покупател|покупатель.{0,30}(?:заберет|получит)',words):
        return 'seller',''
    if re.search(r'\bвы (?:получили|забрали) (?:свой )?(?:заказ|товар|посылку)\b',words):return 'buyer','collected'
    if _PICKUP.search(plain):return 'buyer','pickup'
    if re.search(r'\bпродавец (?:уже )?(?:отправил|передал) (?:вашу? )?(?:заказ|товар|посылку)\b',words):
        return 'buyer','buyer_sent'
    if re.search(r'\b(?:вы (?:заказали|купили|оплатили) (?:свой )?(?:заказ|товар|посылку)|'
                 r'продавец (?:уже )?(?:подтвердил|отправил|передал|принял)|ваша покупка|'
                 r'ваш заказ\b.{0,38}\b(?:готов к выдаче|доставлен|принят|ждет вас)|'
                 r'доставим вам|доставили вам|заказ доставлен вам)\b',words):
        return 'buyer',''
    if _AT_PICKUP.search(plain) or re.search(r'\b(?:заказ|посылка)\b.{0,35}\b(?:доставили|доставлен[а]?|выдан[а]?|получен[а]?|готов к выдаче|в пути)\b|'
                 r'\bдоставили (?:заказ|посылку)\b',words):return 'delivery','dispatch'
    return ('seller' if 'заказ' in words else ''),''


def avito_side(row):
    """Не выдаём задания продавцу и банковские выплаты за заказы покупателя."""
    return avito_event(row)[0]


def _merge_avito(by_id,stages):
    """Разные этапы одной стороны с одним номером учитываются один раз."""
    for code,seen in stages.items():
        targets=[]
        for chain in _AVITO_STAGES:
            matches=[(stage,'Авито',code) for stage in chain if stage in seen]
            if not matches:continue
            target=matches[-1]
            targets.append(target)
            for key in matches[:-1]:by_id[target].extend(by_id.pop(key))
        if len(targets)==1:
            by_id[targets[0]].extend(by_id.pop(('dispatch','Авито',code),[]))


def _avito_update(row,src):
    """Этапы внутри нумерованного заказа сохраняют даты исходных писем."""
    _,stage=avito_event(row)
    if not stage:
        words=_words(row.get('subject') or '')
        if re.search(r'\b(?:доставлен|выдан|получен)\b',words) and 'будет' not in words:stage='delivered'
        elif re.search(r'\b(?:готов к выдаче|ждет вас|заберите)\b',words):stage='ready'
        elif 'оплачен' in words:stage='paid'
        else:stage='ordered'
    elif stage=='pickup':stage='ready'
    return dict(date=row['date'],source=src,status=stage)


def attached_order(domain,subject,row):
    """Документы от посредника не идентифицируют продавца или факт оплаты."""
    return bool((domain=='crpo.su' or domain.endswith('.crpo.su')) and row.get('attachment') is True
                and re.search(r'\border\b',subject,re.I) and not newsletters.is_promo(subject)
                and not re.search(r'\b(?:promo|offer|verify|cancel\w*|refund\w*|failed|password|otp|order now)\b|'
                                  r'парол|возврат|отмен|скидк|закажите|код доступа',subject,re.I))


def gateway_order(row,payment):
    """В личном отчёте уже нет исходных номеров. Берём их только из проверенной оплаты."""
    if (payment['status']!='confirmed' or payment['amount']<=0 or payment.get('event')
            or payment['category']=='Подписки' or health.is_health(row)):return None
    try:checked=extract(normalize(row))
    except (TypeError,ValueError,OverflowError):return None
    if (not checked.gateway or checked.status!='confirmed' or not checked.order_seller
            or (checked.amount,checked.currency)!=(payment['amount'],payment['currency'])):return None
    from .orders import _ids
    if _ids(checked.words,checked.order_seller,False)!={checked.order}:return None
    return checked.order_seller,key('purchase',checked.order_seller,checked.order)


def add_records(report,rows,confirmed,*,link=False,shared=None,payments=None,order_codes=None):
    """Подтверждённые номера, кассовые чеки без номера и сообщения Авито храним раздельно."""
    from .orders import market, _day, _ids, order_fact, _CATALOGUE, _CHECK_STAGE, _new_stage, _requires_stage
    from .life.schema_org import facts, Purchase
    result=[]
    if payments is None:
        payments={src:op for op in report.get('operations',[]) for src in op['sources']}
    payment_orders=defaultdict(set)
    for src,(shop,code) in confirmed.items():
        op=payments.get(src)
        if op and op['status']=='confirmed' and op['amount']>0:
            payment_orders[shop,op['id']].add(code)
    selected={}
    by_id=defaultdict(list)
    avito_roles=defaultdict(set)
    prior=defaultdict(dict)
    for row in rows:
        if (row.get('sent') or row.get('medical') or not row.get('id') or not _day(row.get('date'))
                or row['date']>report['asof']):continue
        src=key('mail',str(row['id']))
        if src in selected:continue
        subject=row.get('subject') or ''
        domain=newsletters.address(row.get('sender','')).partition('@')[2]
        if attached_order(domain,subject,row) and not health.is_health(row):
            result.append(dict(title='crpo.su',date=row['date'],kind='notice',status='attached',category='Покупки',
                               summary='',amount=None,currency='',sources=[src]))
            report.setdefault('sources',{})[src]=dict(subject='Документы к заказу',domain=domain,date=row['date'],
                                                       body=bool(row.get('text')))
            if link and re.fullmatch(r'\d{5,23}',str(row['id'])):
                report.setdefault('mailLinks',{})[src]=str(row['id'])
            continue
        receipt=has_receipt(domain,subject,row.get('text') or '')
        op=payments.get(src)
        refund=bool(op and op['status']=='confirmed' and op['amount']<0)
        if src not in confirmed and not receipt and 'avito.' not in domain and not refund:continue
        shop=confirmed[src][0] if src in confirmed and gateway(domain) else market(row)
        if not shop or health.is_health(row):continue
        text=row.get('text') or ''
        head=_words(subject)
        if src in confirmed:
            name,code=confirmed[src]
            if name!=shop:
                if (name,shop)!=('Яндекс Лавка','Яндекс Еда'):continue
                shop=name
            bucket=('order',shop,code)
        elif refund and not receipt and (shop in _CHECK_STAGE or (shop,op.get('refund_of')) in payment_orders):
            numbers=_ids(head,shop,False) | _ids(_words(text_only(text[:6500])),shop,False)
            if len(numbers)!=1:continue
            if shop not in _CHECK_STAGE and payment_orders[shop,op['refund_of']]!={key('purchase',shop,numbers.pop())}:continue
            bucket=('return',shop,op['id'])
        elif shop=='Авито':
            side,stage=avito_event(row)
            if side=='buyer' and (fact:=order_fact(row)) and not fact['cancelled']:
                # После возврата первая часть цепочки уже исключена из покупок.
                prior[fact['code']][src]=row
                continue
            if not stage:continue
            body=re.sub(r'https?://\S+',' ',text_only(text[:6500]),flags=re.I)
            ids=_ids(head,shop,False) | _ids(_words(body),shop,False)
            # Подтверждённая покупка с номером уже попала в confirmed. Нельзя
            # воскрешать отфильтрованный ранее заказ, например после отмены.
            if len(ids)>1 or (ids and side=='buyer'):continue
            bucket=(stage,shop,key('purchase',shop,ids.pop()) if ids else src)
        elif receipt and shop in _CATALOGUE:
            # В письме Ozon без реквизитов магазина может скрываться Premium.
            # Кассовый чек оператора с конкретным продавцом — отдельный случай.
            if shop=='Ozon':
                if not _CASHBOX.search(domain):continue
            if _NEG.search(head) or newsletters.is_promo(subject) or memberships.subscription_notice(head+' '+text[:1200]):continue
            try: checked=extract(normalize(row))
            except (TypeError, ValueError, OverflowError):continue
            if shop=='Ozon' and not checked.fiscal:continue
            if not (checked.fiscal or checked.receipt or checked.status=='confirmed' or 'кассовый чек' in head):continue
            refund=bool(re.search(r'возврат прихода|чек (?:на )?возврат|возврат средств',head+' '+_words(text[:540])))
            # Копии одной оплаты могут прийти в разные дни, с номером заказа и без.
            op=payments.get(src)
            payment=op['id'] if op and op['status']=='confirmed' and not settled_by_advance(checked.words) else ''
            targets=payment_orders.get((shop,payment))
            if not refund and targets and len(targets)==1:
                bucket=('order',shop,next(iter(targets)))
            else:
                bucket=('return' if refund else 'receipt',shop,payment or checked.fiscal or checked.receipt or src)
        else:continue
        selected[src]=row
        by_id[bucket].append(src)
        if shop=='Авито':avito_roles[bucket[2]].add(bucket[0])
    for code,earlier in prior.items():
        if 'buyer_return' in avito_roles.get(code,()):
            selected.update(earlier)
            by_id['buyer_return','Авито',code].extend(earlier)
    _merge_avito(by_id,avito_roles)
    for (kind,shop,code),sources in by_id.items():
        sources.sort(key=lambda src:selected[src]['date'])
        texts=[_words(text_only(selected[s].get('text') or '')) for s in sources]
        headings=[_words(selected[s].get('subject') or '') for s in sources]
        subjects=' '.join(headings)
        date=selected[sources[0]]['date']
        summary=''
        amount=None
        currency=''
        structured = [p for src in sources for p in facts(selected[src], Purchase)
                      if kind == 'order' and p.shop == shop and src in confirmed and p.code == confirmed[src][1]]
        documents=[heading+' '+text for heading,text in zip(headings,texts)]
        settled=any(settled_by_advance(doc) for doc in documents)
        if shop=='Авито' and kind!='order':
            status=kind
            if kind!='sale':kind='delivery'
        elif kind=='return':status='refund'
        elif kind=='receipt':
            prepaid=any(re.search(r'\b(?:предоплат[ауые]|аванс)\b',doc) and 'полный расчет' not in doc for doc in documents)
            status='settled' if settled else 'advance' if prepaid else 'receipt'
        else:
            delivered=any(re.search(r'заказ.{0,30}(?:доставлен|выдан|получен)|вы (?:забрали|получили) (?:свой )?(?:заказ|товар|посылку)',s)
                          and not re.search(r'\b(?:будет|будут|ожидается)\b',s) for s in headings)
            if shop=='Золотое Яблоко':
                delivered=delivered or any(re.search(r'\b(?:order|заказ)\b.{0,88}\b(?:delivered|доставлен|выдан|получен|вручен)\b',s)
                                           and not re.search(r'will be|to be|not delivered|будет|ожидается',s) for s in headings)
            ready=bool(re.search(r'заберите|готов к выдаче|ждет вас|ждет в',subjects))
            paid_order='оплачен' in subjects
            if _requires_stage(shop):
                stages={stage for head,text in zip(headings,texts)
                        for sample in (head,before_promo(text[:800])) for stage in _new_stage(sample)}
                delivered='delivered' in stages
                ready='ready' in stages
                paid_order='paid' in stages or any(
                    (op:=payments.get(s)) and op['status']=='confirmed' and op['amount']>0
                    and op['category']!='Подписки' for s in sources)
            delivered = delivered or any(p.status == 'OrderDelivered' for p in structured)
            ready = ready or any(p.status == 'OrderPickupAvailable' for p in structured)
            if shop=='Авито':
                lead=' '.join(headings+[text[:380] for text in texts])
                if re.search(r'\bвы (?:забрали|получили) (?:свой )?(?:заказ|товар|посылку)\b',lead):delivered=True
                elif _PICKUP.search(lead) or re.search(r'\b(?:заберите|готов к выдаче|ждет вас)\b',lead):
                    delivered=False
                    ready=True
            status=('delivered' if delivered else
                    'ready' if ready else
                    'paid' if paid_order else 'ordered')
        if kind in ('order','receipt','return') and (kind=='order' or not settled):
            paid={payments[s]['id']:payments[s] for s,t in zip(sources,documents) if s in payments and not settled_by_advance(t) and payments[s]['status']=='confirmed'
                  and payments[s]['category']!='Подписки'}
            if len(paid)==1:
                op=next(iter(paid.values()))
                if (op['amount']<0)==(kind=='return') and op['amount']:
                    amount,currency=op['amount'],op['currency']
        if shop!='Авито' or kind=='order':
            # В общем заказе несколько чеков могут относиться к разным покупкам.
            detail=bool(len(sources)==1 and amount and amount>0 and not settled and status!='advance'
                        and (_RECEIPT.search(subjects) or 'кассовый чек' in texts[0]))
            summaries={value for text in texts if (value:=_summary(text,shop,detail=detail))}
            if len(summaries)==1:summary=summaries.pop()
        # Общее подтверждение связываем после расчётов. Его полную сумму и
        # состав корзины нельзя повторять в каждой из отдельных покупок.
        if kind=='order' and shared and (group:=shared.get((shop,code))):
            selected.update(group)
            sources.extend(group)
            sources.sort(key=lambda src:selected[src]['date'])
            date=selected[sources[0]]['date']
        for src in sources:
            row=selected[src]
            domain=newsletters.address(row['sender']).partition('@')[2]
            if shop not in _CATALOGUE:domain=shop
            op=payments.get(src)
            if (op and not op.get('event') and op['category']!='Подписки' and
                    receipt_shop(domain,row.get('subject') or '',row.get('text') or '')):
                op.update(title=shop,category=expense_category(shop,op['category']))
            report.setdefault('sources',{})[src]=dict(date=row['date'],domain=domain,subject=shop,body=bool(row.get('text')))
            if link and re.fullmatch('[0-9]{5,23}',str(row['id'])):
                report.setdefault('mailLinks',{})[src]=str(row['id'])
        result.append(dict(title=shop,date=date,kind=kind,status=status,category=category(shop),
                           summary=summary,amount=amount,currency=currency,sources=sources))
        if kind=='order' and order_codes is not None:
            order_codes[id(result[-1])]=code
        if shop=='Авито' and len(sources)>1:
            updates=[_avito_update(selected[s],s) for s in sources]
            if len({u['status'] for u in updates})>1:result[-1]['updates']=updates
        if (kind=='order' and amount is None and shop in _CHECKOUT
                and (shop=='Яндекс Лавка' or status in ('ordered','ready'))):
            totals={v for s in sources for v in _checkout_amounts(shop,selected[s])}
            totals.update(p.kopecks for p in structured if p.kopecks is not None)
            if len(totals)==1 and 0 not in totals:
                total=result[-1]['checkoutRUB']=totals.pop()
                # Схема проезда в магазин может дать ложную категорию «Дорога».
                # Меняем её только у цены именно этого заказа, без подтверждения оплаты.
                for src in sources:
                    op=payments.get(src)
                    if (op and op['status']=='pending' and op['category']=='Дорога'
                            and op['title']==shop and not op.get('event')
                            and op['currency']=='RUB' and op['amount']==total):
                        op['category']=expense_category(shop)
    report['shopRecords']=sorted(result,key=lambda r:r['date'],reverse=True)
