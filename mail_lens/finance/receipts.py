"""Уточнения из строк товара. Имя ИП и адрес кассы не используются."""
import re
from dataclasses import dataclass
from decimal import Decimal
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit


_OFD = re.compile(r'(?:^|\.)(?:ofd\.ru|1-ofd\.ru|pofd\.ru|taxcom\.ru|taxcom-check\.ru|'
                  r'platformaofd\.ru|ofd\.kontur\.ru|ofd-api\.kontur\.ru|ofd\.yandex\.(?:ru|net)|ofd-ya\.ru)$')
_GATEWAY = re.compile(r'(?:^|\.)(invoicebox\.(?:ru|com)|pay\.yandex\.ru)$')
_CELL = r'(?: *[|\n] *| +)'
_RUB = r'(?:₽|руб\.?|RUB)'
_AMOUNT = r'(?:\d{1,3}(?: \d{3}){1,2}|\d{1,9})(?:[.,]\d{1,2})?'
_TOTAL = re.compile(
    rf'(?im)^[ |]*итого?(?: к оплате)?(?: *[:,=])?'
    rf'(?:{_CELL}(?:{_RUB}|\( *{_RUB} *\)){_CELL}({_AMOUNT})'
    rf'|{_CELL}({_AMOUNT}){_CELL}{_RUB})[ |]*$')


def gateway(host: str) -> str:
    match = _GATEWAY.search(host)
    return match[1] if match else ''


def receipt_cells(text: str) -> str:
    """В строке итога знак рубля может быть в заголовке или в соседней ячейке."""
    return _TOTAL.sub(lambda m: 'Итого ' + (m[1] or m[2]) + ' ₽', text)


_CHECK_PATH = {
    'consumer.1-ofd.ru': '/v1',
    'receipt.taxcom.ru': '/v01/show',
    'lk.platformaofd.ru': '/web/noauth/cheque',
    'check.ofd.ru': '/',
    'ofd-api.kontur.ru': '/',
    'ofd.yandex.ru': '/check',
}
_RECEIPT_KIND = re.compile(
    r'\b(?:признак расчета(?: \(1054\))?|кассовый чек|электронный чек|бсо) *[:/—–.-]? *'
    r'(возврат прихода|возврат расхода|приход|расход)\b')
_KINDS = {'приход': 1, 'возврат прихода': 2, 'расход': 3, 'возврат расхода': 4}


def receipt_kinds(words, body):
    kinds = {_KINDS[m] for m in _RECEIPT_KIND.findall(words)}
    if re.search(r'\b(?:чек|фн|фискальный документ)\b', words):
        for line in body.splitlines()[:24]:
            kind = _KINDS.get(line.strip(' .:').casefold())
            if kind:
                kinds.add(kind)
    return kinds


@dataclass(frozen=True)
class FiscalQR:
    """Реквизиты живут только до сверки. Ссылка не сохраняется."""
    fn: str
    fd: str
    fp: str
    amount: int | None
    kind: int


def qr_params(query: str) -> FiscalQR | None:
    """Строго один набор параметров кассового QR. Сумма в копейках."""
    if len(query) > 2048:
        return None
    try:
        fields = parse_qs(query, keep_blank_values=True, max_num_fields=24)
    except ValueError:
        return None
    patterns = {'fn': r'[0-9]{10,16}', 'fp': r'[0-9]{1,10}', 'i': r'[0-9]{1,10}',
                's': r'[0-9]{1,9}(?:\.[0-9]{1,2})?', 'n': r'[1-4]', 't': r'[0-9]{8}T[0-9]{4}(?:[0-9]{2})?'}
    if not {'fn','fp'} <= fields.keys() or not {'i','s'} & fields.keys():
        return None
    for k in patterns.keys() & fields.keys():
        if len(fields[k]) != 1 or not re.fullmatch(patterns[k], fields[k][0]):
            return None
    fn, fd, fp = (fields.get(k,[''])[0].lstrip('0') for k in ('fn','i','fp'))
    if not fn or not fp or ('i' in fields and not fd):
        return None
    amount = int(Decimal(fields['s'][0]) * 100) if 's' in fields else None
    return FiscalQR(fn, fd, fp, amount, int(fields.get('n',['0'])[0]))


def _ofd_link(url):
    if len(url) > 2300 or re.search(r'[\s\\]',url):
        return None
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    path = _CHECK_PATH.get(parsed.netloc.lower())
    if parsed.scheme != 'https' or not path or parsed.fragment:
        return None
    if parsed.path.rstrip('/') != path.rstrip('/'):
        return None
    return qr_params(parsed.query)


class _FiscalLinks(HTMLParser):
    def __init__(self, checks):
        super().__init__()
        self.checks = checks

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            for name, value in attrs:
                if name == 'href' and value and (qr := _ofd_link(value.strip())):
                    self.checks.add(qr)


def capture_fiscal(row, *bodies):
    """Ищем реквизиты до удаления разметки. Не переходим по ссылкам."""
    candidates = [s[:120_000] for s in bodies if isinstance(s,str) and 'fn=' in s[:120_000] and 'fp=' in s[:120_000]]
    if not candidates:
        return
    from ..newsletters import address
    sender = row.get('sender')
    if not isinstance(sender, str) or sender.count('@') != 1:
        return
    domain = address(sender).partition('@')[2]
    if not _OFD.search(domain):
        return
    checks = set(row.get('_fiscal_qr', ()))
    for body in candidates:
        if '<' in body:
            parser = _FiscalLinks(checks)
            try:
                parser.feed(body)
                parser.close()
            except (ValueError, AssertionError, RecursionError):
                continue
        else:
            for url in re.findall(r'https://\S+',body):
                if qr := _ofd_link(url):
                    checks.add(qr)
            for line in body.splitlines():
                raw = re.fullmatch(r'(?i)(?:qr(?:-код)? *: *)?((?:t|fn|fp|i|n|s)=[^\s]{1,2046})',line.strip())
                if raw and (qr := qr_params(raw[1])):
                    checks.add(qr)
    if checks:
        row['_fiscal_qr'] = frozenset(checks)

# В ранних письмах операторов кассы те же поля напечатаны без сокращений.
_FISCAL_LABELS = (
    ('фн',r'(?:номер )?фискального накопителя'),
    ('фд',r'(?:номер )?фискального документа'),
    ('фп',r'фискальный признак документа'),
)
_FORMAT_LABEL = re.compile(
    r'\b(?:код\s+формы|верс(?:ия|ии)(?:\s+формата)?)\s+(?:фд|фискального\s+документа)\b',
    re.I)


def fiscal_labels(text):
    # Версия формата и код формы печатаются рядом с реквизитами чека.
    # Убираем только явные подписи, однозначный номер ФД остаётся допустимым.
    text = _FORMAT_LABEL.sub('формат', text)
    for label,pattern in _FISCAL_LABELS:
        text=re.sub(r'\b'+pattern+r'\b(?=\s*[:№#|-]?\s*\d)',label,text,flags=re.I)
    return text

# Оба поколения квитанций используют строку назначения. В подписи есть
# платёжные сервисы, а после суммы могут идти комиссия и остаток денег.
_WALLET = re.compile(r'(?:^|\.)(?:money\.yandex\.ru|yoomoney\.ru)$')
_PAYMENT_FIELDS = re.compile(
    r'\bназначение платежа\s*[:—-]?\s*(.{0,400}?)\b(?:со счета |с карты )?(списано|сумма(?: платежа)?)'
    r'\s*[:—-]?\s*(\d{1,3}(?: \d{3}){1,2}|\d{1,8})(?:[,.](\d{1,2}))?\s*'
    r'(?:руб(?:лей|ля|ль)?\.?|р\.|₽|rub)(?:\s*(\d{1,2})\s*коп)?(?!\w)')
_TRANSFER = re.compile(r'\b(?:перевод\w*|погашени\w*|кредит\w*|пополнени[ея] (?:своего )?кошелька|'
                       r'отправка денег|частному лицу|на карту|на кошелек|пожертвован\w*|благотворительн\w*)\b')
_WALLET_GOODS = (
    ('Яндекс Директ','Реклама',r'яндекс[ .-]*директ'),
    ('МТС','Связь',r'мтс(?! банк| линк)'),
    ('Билайн','Связь',r'билайн|beeline'),
    ('МегаФон','Связь',r'мегафон|megafon'),
    ('Т2','Связь',r'теле2|tele2'),
    ('Ростелеком','Связь',r'ростелеком'),
    ('Мобильная связь','Связь',r'сотов\w* связ\w*|мобильн\w* (?:связ\w*|телефон\w*)'),
    ('Домашний интернет','Дом и связь',r'доступ\w* (?:в|к сети) интернет|домашн\w* интернет'),
    ('Пополнение транспортной карты','Транспорт',r'транспортн\w* карт\w*|тройк[ауи]|метрополитен\w*'),
    ('Парковка','Транспорт',r'парковк\w*'),
    ('Оплата ЖКХ','Дом и связь',r'жкх|коммунальн\w* услуг\w*|электроэнерги\w*'),
    ('Регистрация домена','Онлайн-сервисы',r'регистраци\w* домен\w*'),
    ('Хостинг','Онлайн-сервисы',r'хостинг\w*'),
    ('РЖД','Дорога',r'ржд'),
    ('Литрес','Книги',r'литрес|litres'),
    ('Билеты в кино','Кино',r'билет\w* (?:в кино|на киносеанс)'),
    ('Steam','Игры',r'steam'),
    ('ВКонтакте','Онлайн-сервисы',r'вконтакте|vkontakte'),
    ('Платёж через ЮMoney','Покупки',r'магазин[ае]?|покупка товара'),
)
_WALLET_GOODS=tuple((name,category,re.compile(r'\b(?:'+rx+r')\b')) for name,category,rx in _WALLET_GOODS)


def wallet_purpose(purpose,amount):
    """Используем только распознанный предмет платежа, реквизиты остаются в письме."""
    if _TRANSFER.search(purpose):return '','',0
    for title,category,rule in _WALLET_GOODS:
        if rule.search(purpose):return title,category,amount
    return 'Платёж через ЮMoney','Нужно уточнить покупку',amount


def wallet_payment(host,words):
    """None для другого шаблона, нулевая сумма для перевода или спорного платежа."""
    if not (_WALLET.search(host) and re.match(r'^вы (?:успешно )?заплатили\b',words)):return None
    content=words[:1800]
    head=content.partition('детали платежа')[0]
    fields=_PAYMENT_FIELDS.findall(head)
    if re.search(r'не списано|не прош(?:ло|ел)|не удалось|платеж отменен|отмена платежа|возврат|отклонен',content):
        return '','',0
    # Короткая квитанция о пополнении без таблицы. Сумма стоит сразу после глагола.
    if 'назначение платежа' not in head and not _TRANSFER.search(head):
        short=re.match(r'^вы (?:успешно )?заплатили (\d{1,3}(?: \d{3}){1,2}|\d{1,8})(?:[,.](\d{1,2}))? (?:₽|руб\.?|rub)(?!\w)',head)
        if short and re.search(r'яндекс[ .-]*директ.{0,45}пополнение (?:счета|баланса)',head[:200]):
            return wallet_purpose(head[:200],int(short[1].replace(' ',''))*100+int((short[2] or '').ljust(2,'0')))
    if len(fields)!=1:return '','',0
    purpose,field,whole,fraction,coins=fields[0]
    if not re.search(r'\w',purpose) or (coins and fraction):return '','',0
    if len(re.findall(r'\bсписано\s*[:—-]?\s*\d',head))>1:return '','',0
    if field!='списано' and re.search(r'\bсписано\b',head):return '','',0
    amount=int(whole.replace(' ',''))*100+int(fraction.ljust(2,'0'))+int(coins or 0)
    return wallet_purpose(purpose,amount)

# Алгоритм намеренно не классифицирует случайное «проезд» из адреса,
# «доставка» из ссылки и «интернет» из фискальных реквизитов.
_LINE = re.compile(
    r'(?:^| )(?:№? *\d{1,3} *[:.)]|наименование(?: товара| услуги| предмета расчета)? *:?) +'
    r'(.{2,170}?)(?= +(?:\d+(?:[.,]\d+)? *(?:шт\b|[xх×*]|ед\b|усл\b|кг\b)|стоимость\b|цена\b|итого?\b|'
    r'\d+ +\d+[.,]\d\d\b|\d+(?:[.,]\d{1,2})? *(?:₽|руб\b)|количество\b|'
    r'поставщик\b|инн\b|продавец\b|способ расчета\b|признак предмета\b))'
)
_DETAILS = re.compile(r'\b(?:поставщик\w*|продав[еа]ц\w*|пользователя|организации(?! доставки\b)|инн|огрн|'
                      r'кассир\w*|кассовый чек|ооо|ао|оао|пао|ип|адрес|оператор фискальных данных)\b')
_UNIT_PRICE = re.compile(r'^\d{1,4}(?:[.,]\d{1,4})? *(?:(?:шт|кг|ед)\.? *)?[×xх*] *\d')
_RULES = [
    ('Пакет интернет-трафика','Связь',r'\bпакет (?:интернет[ -]?)?трафика\s+\d+(?:[.,]\d+)?\s*(?:гб|gb|мб|mb)\b'),
    ('Билет в кино','Кино',r'\b\d{2}\.\d{2}\.\d{4} \d{1,2}:\d\d к/ф\b'),
    ('Поездка на такси','Такси',r'такси\b|перевозк\w* пассажир\w* легковым'),
    ('Аренда велосипеда','Транспорт',r'\b(?:аренд[ауые]|прокат[ау]?) (?:электро)?велосипед\w*|велопрокат'),
    ('Аренда самоката','Транспорт',r'\b(?:аренд[ауые]|прокат[ау]?) (?:электро)?самокат\w*'),
    ('Аренда автомобиля','Транспорт',r'\b(?:аренд[ауые]|прокат[ау]?) автомобил\w*|каршеринг'),
    ('Проживание в отеле','Проживание',r'\b(?:проживани[ея]|гостиничн\w* услуг\w*|бронирование (?:номера|отеля))'),
    ('Билет на поезд','Дорога',r'\b(?:ж[ /-]?д|железнодорожн\w*) билет|билет\w* на поезд\b|железнодорожн\w* перевозк'),
    ('Авиабилет','Дорога',r'\b(?:авиабилет|авиаперевозк|перелет|билет\w* на самолет)'),
    ('Оплата проезда','Транспорт',r'проезд(?:ной|а|у)?\b|метрополитен|транспортн\w* карт\w*|парковк'),
    ('Билет в кино','Кино',r'кинобилет|кинотеатр|киносеанс|кинофильм|билет на сеанс'),
    ('Билет в кино','Кино',r'\bбилет\w* в кино\b'),
    ('Билет на перформанс','Перформансы',r'\bбилет\w*\b.{0,60}\bперфо(?:р)?манс\b'),
    ('Билет в театр','Театр',r'спектакл|театрал|театр\b|балет'),
    ('Посещение музея','Культура',r'музе(?:й|я|е|ю)|выставк'),
    ('Экскурсия','Экскурсии',r'\bэкскурси'),
    ('Концерт','Культура',r'концерт|фестивал'),
    ('Доставка','Доставка',r'доставк|курьерск|пересылк'),
    ('Книги','Книги',r'книг|литератур|учебник'),
    ('Оплата обучения','Образование',r'урок|обучени|заняти[ея]|курс(?:а|ов|ы)?\b|лекци[ия]|онлайн-школ'),
    ('Спорт','Спорт',r'фитнес|тренировк|спортзал|бассейн|спортклуб'),
    ('Связь','Связь',r'мобильн\w+ связ|телефонн\w+ связ|доступ\w* (?:к|в) (?:сети? )?интернет'),
    ('Косметика','Косметика',r'\b(?:шампунь|духи|парфюмерная вода|туалетная вода|помада|тушь для ресниц|'
                             r'(?:крем|гель|маска|молочко|сыворотка) для (?:лица|тела|рук|волос))\b'),
    ('Питание','Еда',r'ресторан|кофе\b|эспрессо|пицц|булочк|бургер|ролл(?:ы)?\b|капучино|латте|обед\b|ужин\b'),
    ('Покупка продуктов','Продукты',r'молоко|хлеб|кефир|масло сливочн|яйц[оа]|овощи|яблок[ои]|банан|огурц'),
    ('Электроника','Техника',r'\b(?:наушник|планшет|смартфон|ноутбук|телевизор|видеокарт|монитор\b)'),
    ('Одежда и обувь','Одежда',r'\b(?:кроссовк|платье|брюки|футболк|джинсы|ботинки|куртк)'),
    ('Услуги сервиса','Онлайн-сервисы',r'хостинг|облачн\w* хранилищ|доменн\w* имен|программное обеспечение'),
    ('Услуги','Услуги',r'\b(?:оказание )?услуг[аи]\b|сервисный сбор'),
    ('Билеты','Билеты',r'\bбилет(?:ы|а|ов)?\b'),
]
_RULES = [(title,cat,re.compile(rule)) for title,cat,rule in _RULES]


def before_promo(text):
    return re.split(r'\b(?:рекомендуем|реклама|получите скидку|отписаться|промокод)\b',text,maxsplit=1,flags=re.I)[0]


def receipt_content(text):
    """Адрес кассы и рекламный подвал не описывают покупку."""
    text=text.casefold().replace('ё','е')
    text=before_promo(text)
    return re.sub(r'\b(?:адрес(?: расчетов)?|место расчетов|улица|переулок|проспект)\b[^\n]*',' ',text)


_PURPOSE = re.compile(
    r'^(?:назначение платежа|наименование (?:услуги|предмета расчета|товара)|предмет расчета|описание покупки)'
    r'[ \t]*[:=—–-][ \t]*\n?[ \t]*([^\n]{2,170})$',re.M)


def _item_lines(text):
    text=receipt_content(text)
    # После итоговой суммы могут идти рекомендации с собственными списками цен.
    if total:=re.search(r'\bитого?\b(?=\s*(?:к оплате)?\s*[:=]?\s*\d)',text):
        text=text[:total.end()]
    words=' '.join(text.split())
    lines=_LINE.findall(words)
    lines.extend(_PURPOSE.findall(text))
    # В узких чеках название без номера и расчёт «количество × цена» стоят друг под другом.
    rows=[row.strip() for row in text.splitlines() if row.strip()]
    for i,row in enumerate(rows):
        if i and _UNIT_PRICE.match(row) and len(rows[i-1])<=170:
            if i>=2 and re.fullmatch(r'(?:поставщик|продавец|кассир|инн|организация) *:?',rows[i-2]):continue
            lines.append(rows[i-1])
    head=' '.join(text.partition('\n')[0].split())
    if purpose:=re.match(r'^(?:ваш )?(?:(?:кассовый|электронный|фискальный) )?чек за (?!\d)(.{2,110})', head):
        lines.append(re.split(r' на сумму | адрес | инн | итого | от |[.!?] ',purpose[1])[0])
    return [line for line in lines if not _DETAILS.search(line)]


def line_items(text):
    found=set()
    for line in _item_lines(text):
        for title,cat,rule in _RULES:
            if rule.search(line):
                found.add((title,cat))
                break
    if len(found)>1:
        found={p for p in found if p[1] not in ('Доставка','Услуги')}
    if len(found)==1:
        return found.pop()
    return '',''


_AVITO_ITEMS = (
    ('Доставка','Доставка',r'(?:услуг[аи] (?:по )?)?(?:организаци[яи] )?(?:авито[ -])?доставк[аиу]|пересылк[аиу] (?:заказа|товара)'),
    ('Продвижение объявления','Реклама',r'(?:продвижени[еяю]|подняти[ея]|выделени[ея]) объявлени[яй]|увеличени[ея] (?:числа )?просмотров'),
    ('Размещение объявления','Услуги',r'размещени[еяю] объявлени[яй]|пакет размещений'),
    ('Комиссия за продажу','Услуги',r'комисси[яию] (?:за продажу|с продажи|за успешную сделку)'),
    ('Оплата товара','Покупки',r'(?:оплат[ауы]|покупк[аиу]) товара(?: по заказу)?|товар по заказу'),
    ('Пополнение кошелька','Пополнения',r'пополнени[ея] (?:авито[ -])?кошелька'),
)
_AVITO_ITEMS=tuple((name,cat,re.compile(r'\b(?:'+rx+r')\b')) for name,cat,rx in _AVITO_ITEMS)


def avito_payment(subject,text):
    """Вызываем только для самого Авито или его юрлица. Назначение не доказывает заказ."""
    lines=_item_lines(subject+'\n'+text)
    if paid:=re.match(r'^(?:оплачено|оплачена|вы оплатили|оплата за) (.+)',receipt_content(subject)):
        lines.append(paid[1])
    unspecified=('Авито','Платежи на Авито')
    matches=set()
    for line in lines:
        if re.search(r'\b(?:без|не|возврат\w*|отмен\w*|подарок|бесплатн\w*|скидк\w*|попробуйте|рекоменд\w*)\b',line):
            return unspecified
        kinds={(name,cat) for name,cat,rule in _AVITO_ITEMS if rule.search(line)}
        if len(kinds)!=1:return unspecified
        matches.update(kinds)
    if len(matches)!=1:return unspecified
    name,cat=matches.pop()
    return 'Авито · '+name,cat


_BOOKING = re.compile(r'(?:^|\.)booking\.com$')
_STAY = re.compile(
    r'\b(?:брон[ьи]|бронировани[ея]) (?:в |в вашем )?(?:отел[еяь]|гостиниц\w*|номера|жилья|апартамент\w*)\b'
    r'|\b(?:hotel|accommodation|room) (?:reservation|booking)\b|\b(?:booking|reservation) (?:at|for) (?:the )?hotel\b')
_TRIP = re.compile(r'\b(?:авиабилет\w*|маршрутная квитанция|(?:ж[ /-]?д|железнодорожн\w*) билет\w*|'
                   r'билет\w* на (?:самолет|поезд|автобус)|(?:train|flight|rail) (?:ticket|booking|reservation)s?)\b')


def booking_category(host, subject):
    """Разовые документы о поездке. Не ищем признаки в рекламе из подвала письма."""
    header=' '.join(subject[:240].casefold().replace('ё','е').split())
    booking=bool(_BOOKING.search(host.casefold()))
    if not booking and re.search(r'\b(?:абонемент\w*|продление подписки|subscription renewal|membership)\b',header):
        return ''
    if _TRIP.search(header):return 'Дорога'
    if booking and re.search(r'\b(?:flight|train|рейс\w*|перелет\w*|поезд[ае]?)\b',header):return 'Дорога'
    if booking or _STAY.search(header):return 'Проживание'
    if (re.search(r'(?:^|\.)(?:ostrovok\.ru|airbnb\.com|otelplus\.ru|otello\.ru|hotels\.com)$',host)
            and re.search(r'\b(?:брон[ьи]|бронировани[ея]|reservation|booking)\b',header)):
        return 'Проживание'
    return ''


_RUB_FIELD = r' *[:=]? *(\d{1,3}(?: \d{3}){1,2}|\d{1,9})(?:[.,](\d\d))?(?!\d|[.,]\d| \d)'
_OFFSET = (r'зачет (?:суммы? )?(?:предоплаты(?: \(аванса\))?|аванса|предварительной оплаты(?: \(аванс(?:а|ов)\))?)'
           r'|предоплатой \(зачет аванса и \(или\) предыдущих платежей\)')
_PAID = r'безналичными|электронными|безналичная оплата|картой|оплата картой'


def advance_payment(text, total=None):
    """Есть ли зачёт и сколько заплачено сейчас в копейках. None означает неясную доплату."""
    words=' '.join(text.casefold().replace('ё','е').split())
    if 'зачет' not in words and 'аванс' not in words:
        return False,None
    # «Аванс» на отдельной позиции не означает зачёт. В таблице он идёт сразу после итога.
    field = _OFFSET
    if not re.search(r'\b(?:'+field+r')(?!\w)', words):
        if not re.search(r'\bитого?'+_RUB_FIELD+r' *(?:₽|руб\.?)?[. ]+аванс\b', words):
            return False,None
        field='аванс'

    def amounts(label):
        return [int(whole.replace(' ',''))*100+int(cents or 0)
                for whole,cents in re.findall(r'\b(?:'+label+r')'+_RUB_FIELD, words)]

    credit=amounts(field)
    if credit==[0]:return False,None
    if len(credit)!=1 or 'возврат' in words:return True,None
    totals=amounts('итого?')
    if len(totals)>1 or totals and total is not None and totals[0]!=total:return True,None
    if totals:total=totals[0]
    cash,card=amounts('наличными'),amounts(_PAID)
    if len(cash)>1 or len(card)>1:return True,None
    paid=sum(cash)+sum(card)
    if total is not None and total==credit[0]+paid:
        return True,paid
    if total is None and cash==[0] and card==[0]:return True,0
    return True,None


def settled_by_advance(text):
    """Итоговый чек закрыт зачётом без новой оплаты."""
    return advance_payment(text)[1] == 0
