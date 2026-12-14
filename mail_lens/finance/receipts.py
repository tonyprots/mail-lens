"""Уточнения из строк товара. Имя ИП и адрес кассы не используются."""
import re
from dataclasses import dataclass
from decimal import Decimal
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit


_OFD = re.compile(r'(?:^|\.)(?:ofd\.ru|1-ofd\.ru|pofd\.ru|taxcom\.ru|taxcom-check\.ru|'
                  r'platformaofd\.ru|ofd\.kontur\.ru|ofd-api\.kontur\.ru|ofd\.yandex\.(?:ru|net)|ofd-ya\.ru)$')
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
        text=re.sub(r'\b'+pattern+r'\b(?=\s*[:№#-]?\s*\d)',label,text,flags=re.I)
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
    r'(?:^| )(?:№? *\d{1,3} *[:.]|наименование(?: товара| услуги| предмета расчета)? *:?) +'
    r'(.{2,170}?)(?= +(?:\d+(?:[.,]\d+)? +(?:шт\b|[xх×*]|ед\b|усл\b)|стоимость\b|цена\b|итого\b|'
    r'\d+ +\d+[.,]\d\d\b|способ расчета\b|признак предмета\b))'
)
_RULES = [
    ('Пакет интернет-трафика','Связь',r'\bпакет (?:интернет[ -]?)?трафика\s+\d+(?:[.,]\d+)?\s*(?:гб|gb|мб|mb)\b'),
    ('Билет в кино','Кино',r'\b\d{2}\.\d{2}\.\d{4} \d{1,2}:\d\d к/ф\b'),
    ('Поездка на такси','Такси',r'такси\b|перевозк\w* пассажир\w* легковым'),
    ('Оплата проезда','Транспорт',r'проезд(?:ной|а|у)?\b|метрополитен|транспортн\w* карт\w*|парковк'),
    ('Билет в кино','Кино',r'кинобилет|кинотеатр|киносеанс|кинофильм|билет на сеанс'),
    ('Билет на перформанс','Перформансы',r'\bбилет\w*\b.{0,60}\bперфо(?:р)?манс\b'),
    ('Билет в театр','Театр',r'спектакл|театрал|театр\b|балет'),
    ('Посещение музея','Культура',r'музе(?:й|я|е|ю)|выставк'),
    ('Концерт','Культура',r'концерт|фестивал'),
    ('Доставка','Доставка',r'доставк|курьерск|пересылк'),
    ('Книги','Книги',r'книг|литератур|учебник'),
    ('Оплата обучения','Образование',r'урок|обучени|заняти[ея]|курс(?:а|ов|ы)?\b|лекци[ия]|онлайн-школ'),
    ('Спорт','Спорт',r'фитнес|тренировк|спортзал|бассейн|спортклуб'),
    ('Связь','Связь',r'мобильн\w+ связ|телефонн\w+ связ|доступ\w* (?:к|в) (?:сети? )?интернет'),
    ('Питание','Еда',r'ресторан|кофе\b|эспрессо|пицц|булочк|бургер|ролл(?:ы)?\b|капучино|латте|обед\b|ужин\b'),
    ('Покупка продуктов','Продукты',r'молоко|хлеб|кефир|масло сливочн|яйц[оа]|овощи|яблок[ои]|банан|огурц'),
    ('Услуги сервиса','Онлайн-сервисы',r'хостинг|облачн\w* хранилищ|доменн\w* имен|программное обеспечение'),
    ('Услуги','Услуги',r'\b(?:оказание )?услуг[аи]\b|сервисный сбор'),
    ('Билеты','Билеты',r'\bбилет(?:ы|а|ов)?\b'),
]
_RULES = [(title,cat,re.compile(rule)) for title,cat,rule in _RULES]


def line_items(text):
    words=' '.join(text.casefold().replace('ё','е').split())
    lines=_LINE.findall(words)
    found=set()
    for line in lines:
        for title,cat,rule in _RULES:
            if rule.search(line):
                found.add((title,cat))
                break
    if len(found)>1:
        found={p for p in found if p[1] not in ('Доставка','Услуги')}
    if len(found)==1:
        return found.pop()
    return '',''


def settled_by_advance(text):
    """Итоговый чек закрыт зачётом. Зачёт сам по себе денег со счёта не снимает."""
    words=' '.join(text.casefold().replace('ё','е').split())
    # В чеке ОФД способ расчёта может быть подписан одним словом сразу за итогом.
    # В строках товаров слово «аванс» само по себе этого не доказывает.
    paid_by=re.findall(r'\bитого\s*[:=]?\s*([\d ]{1,13}[.,]\d\d)\s*(?:₽|руб\.?)?\s+'
                       r'аванс\s*[:=]?\s*([\d ]{1,13}[.,]\d\d)(?!\d)',words)
    if len(paid_by)==1 and not re.search(r'\b(?:безналичн\w*|электронными|наличными|картой|возврат)\b',words):
        total,credit=(Decimal(v.replace(' ','').replace(',','.')) for v in paid_by[0])
        if total>0 and total==credit:
            return True
    if not re.search(r'\b(?:полный расчет|зачет (?:предоплаты|аванса))\b',words):
        return False
    def amount(pattern):
        hits=re.findall(r'\b(?:'+pattern+r') *[:=]? *(\d{1,9}(?:[.,]\d\d)?)(?![\d.,]| \d)', words)
        return Decimal(hits[0].replace(',','.')) if len(hits)==1 else None
    paid=amount(r'безналичными|электронными|безналичная оплата')
    cash=amount(r'наличными')
    advance=amount(r'зачет (?:предоплаты(?: \(аванса\))?|аванса)')
    return bool(advance and cash==0 and paid==0)
