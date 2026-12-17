"""Выделение признаков. Сырые строки используются только внутри анализатора."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from ..intake import key
from ..memberships import digital_item, expense_category, product, no_charge, notice_text, online_service, online_plan, processor_vendor, receipt_plan
from .receipts import (_OFD, advance_payment, before_promo, booking_category, fiscal_labels, gateway,
                       receipt_cells, receipt_content, receipt_kinds, wallet_payment)


_CURRENCIES = {
    'RUB': r'₽|руб(?:лей|ля|ль)?\b|р\b|ru[rb]\b',
    'USD': r'(?:us *)?\$|usd\b|доллар(?:ов|а)?\b',
    'EUR': r'€|eur\b|евро\b',
    'KZT': r'₸|kzt\b|тенге\b',
    'BYN': r'byn\b',
    'AED': r'aed(?=\b|\d)|د\. ?إ\.?|дирхам(?:а|ов)? оаэ\b|uae dirhams?\b',
    'GBP': r'gbp(?=\b|\d)|£|фунт(?:а|ов)? стерлингов\b|pounds? sterling\b',
}
_CCY = '|'.join(_CURRENCIES.values())
_NUMBER = (r'(?:\d{1,3}(?:\.\d{3}){1,2},\d{2}|\d{1,3}(?:,\d{3}){1,2}(?:\.\d{2})?'
           r'|(?:\d{1,3}(?:[ ]\d{3}){1,2}|\d{1,9})(?:[,.]\d{1,2})?)')
_MONEY = re.compile(
    rf'(?<![\w.,])(?P<number>{_NUMBER}) *(?P<ccy>{_CCY})(?!\d)(?:\.? (?P<coins>\d{{1,2}}) коп\b)?'
    rf'|(?<!\w)(?P<prefix>{_CCY}) *(?P<minus>[-−] *)?(?P<value>{_NUMBER})(?!\d|[.,]\d)'
)
# Тема и тело склеиваются. В «Receipt Номер заказа» слово «заказа» не идентификатор.
_NOT_DATE_OR_PRICE = r'(?!\d{4}-\d\d-\d\d\b|\d{1,12}[./,]\d)'
_ORDER_CODE = r'[: №#]*' + _NOT_DATE_OR_PRICE + r'(?=[а-яa-z0-9-]{0,19}\d)([а-яa-z0-9][а-яa-z0-9-]{0,19})(?![\w-])'
_ORDER = re.compile(
    r'(?:\bномер (?:заказа|бронирования)|\b(?:заказ(?:а|у)?|бронь|бронирование)'
    r'(?: (?:оплачен|подтверждено?))? *[№#:]'
    r'|\b(?:booking|reservation|order) *(?:id\b|number\b|reference\b|no\b\.?|[№#])(?: is\b)?'
    r'|\b(?:n[°ºo]\.?|numéro|id) de (?:la )?commande'
    # Без маркера номера принимаем только буквенно-цифровой код, исключая даты и суммы.
    r'|\b(?:order|booking|reservation) (?=[a-z][a-z-]{0,18}\d))'
    + _ORDER_CODE
)
_TICKET = re.compile(r'\bбилет(?: (?:оплачен|подтвержден))? *[№#:]' + _ORDER_CODE)
_RECEIPT = re.compile(r'\b(?:чек(?:а)?|receipt) *(?:№|#|номер\b|number\b|id\b|no\b\.?|n\b)(?: is\b)?[: #]*'
                      + _NOT_DATE_OR_PRICE + r'(?=[\w-]{0,35}\d)([\w-]{1,36})\b')
# В ряде квитанций ID состоит только из заглавных букв. Проверяем строку до casefold.
_LETTER_RECEIPT = re.compile(r'(?i:\breceipt +id *: *)([A-Z]{5,16})(?=[ \t]*(?:[.\r\n]|$))')
_STRIPE_NUMBER = re.compile(r'\[#(\d{4}-\d{4}(?:-\d{4})?)\]')
_ROUTER_RECEIPT = re.compile(r'\breceipt from open[ -]?router(?:\.ai)?(?:,? inc\.?)? #([a-z0-9-]{4,36})\b')
_INVOICE = re.compile(r'\binvoice *(?:(?:number\b|no\b\.?|id\b|#|№|:)[ :#№]*|(?=[a-z\d_-]{1,30}[-_]))'
                      r'((?=[a-z\d_-]{0,40}\d)[a-z\d][a-z\d_-]{2,40})(?![\w-])')
_REFUND_ID = re.compile(
    r'\b(?:refund (?:number\b|reference\b|id\b|#)|'
    r'(?:(?:номер|идентификатор|id) возврата\b|возврат(?:а)? *(?:№|#|id\b))(?=[: №#]*[\w-]{0,47}\d))'
    r'[: №#]*' + _NOT_DATE_OR_PRICE + r'([\w-]{3,48})(?![\w-])')
_CREDIT_ID = re.compile(r'\b(?:(?:номер|идентификатор|id) платежа[: №#]*|платеж [№#] *)([a-z\d-]{4,48})\b')
_FISCAL = tuple(re.compile(rf'\b{field}[: №#|-]*(\d{{1,20}})\b') for field in ('фн', 'фд', 'фпд?'))
_AIRALO = re.compile(r'(?:^|\.)airalo\.com$')
_PURCHASE = re.compile(r'^(?:thank you|thanks) for your purchase\b',re.I)
_REQUEST = re.compile(r'\b(?:счет (?:на оплату\b|[№#])|выставлен счет\b|оплатите (?:счет|заказ)\b)')
_PAYMENT_PROOF = re.compile(r'^(?:подтверждение (?:успешной )?оплаты|подтверждение (?:успешного )?платежа)\b')
_PAY_FOOTER = re.compile(r'\b(?:скидка (?:на|для) следующ\w+ заказ\w*|выгода на следующий заказ|'
                         r'рекламн\w* предложени\w*|предложени[ея] (?:от партнеров|для вас))\b',re.I)
_PAID = re.compile(
    r'\b(?:оплачен[аоы]?|оплатили|получили оплату|оплата (?:прошла|получена|подтверждена|успешна)'
    r'|успешная оплата|списано|списали|списание прошло|платеж (?:принят|прошел|выполнен|успешен)'
    r'|сумма платежа|успешный платеж|платеж успешно (?:прошел|выполнен)|денежные средства списаны'
    r'|платеж (?:проведен|завершен|получен|подтвержден)|вы (?:успешно )?заплатили'
    r'|payment (?:was |has been )?(?:received|successful|succeeded|completed|confirmed|processed successfully)'
    r'|(?:you|your card) (?:were |was |have been |has been )?(?:successfully )?charged'
    r'|successfully charged|we(?:.ve| have)? received your payment|thanks? (?:you )?for your payment'
    r'|(?:amount|total) paid|paid (?:on|in full|by card|with)|you paid|paid invoice|invoice (?:was |has been )?paid'
    r'|paiement (?:accepté|confirmé)|(?:montant|total) payé'
    r'|your payment of .{1,95}? (?:was successful|has been received|succeeded)|your payment was successful'
    r'|status[: ]+paid|paid(?= (?:us)?[$€£]| (?:aed|gbp) *\d| د\. ?إ|\s+\d)|purchase successful)\b'
)
_CHECK = re.compile(r'\b(?:чек(?:а)?|кассовый приход|квитанция об оплате|receipt)\b')
_UNPAID = re.compile(
    r'\b(?:ожидает оплаты|ошибка (?:при оплате|оплаты)|оплатите|не оплачен\w*|не списан\w*|не удалось (?:списать|продлить|оплатить|провести)'
    r'|не прошел|не прошла|отклонен\w*|без предоплаты|оплата при|оплата на месте|к оплате до|payment failed'
    r'|payment (?:required|due|pending|declined)|awaiting payment|past due|payment unsuccessful|invoice cancelled|pay your invoice'
    r'|payment (?:was |is |has been )?not received|waiting for payment|complete (?:your )?payment'
    r'|not (?:yet )?paid|to be paid|unpaid|voided|payment (?:was |is |has been )?(?:unsuccessful|failed|pending|declined|refused|cancelled|canceled)'
    r'|(?:paiement|montant|total) (?:non (?:payé|confirmé|accepté)|refusé|annulé|échoué|en attente)'
    r'|en attente de paiement|(?:pas|non) payée?|paiement (?:n[\x27’]a pas été |n[\x27’]est pas )(?:confirmé|accepté)'
    r'|отмена (?:оплаты|платежа)|отменен платеж|отменена оплата'
    r'|оплата (?:не прошла|отменена|отклонена|ожидается)|платеж (?:отменен|отклонен|не прошел))\b'
)
_RETURN_CHECK = re.compile(r'\b(?:чек (?:на )?возврата?|возврат прихода|приход возврат|refund receipt)\b')
_RETURNED = re.compile(
    r'\b(?:возврат (?:выполнен|завершен|проведен)|вернули|возвратили|возвращено|деньги возвращены'
    r'|средства возвращены|деньги зачислены|refunded|refund (?:was |has been )?(?:completed|issued|processed|sent)'
    r'|(?:issued|processed) (?:a |your )?refund|(?:amount|total) refunded|your refund from)\b'
)
_REFUND_TERMS = re.compile(
    r"\b(?:(?:can|cannot|can['’]t|could|may|might|must|should|would) (?:not )?be"
    r"|(?:not|never)(?: yet)?(?: be| been)?|if(?: you are)?)"
    r" (?:fully |partially )?refunded\b"
)
_PROMISE = re.compile(r'\b(?:вернем|возвратим|верн[уе]тся|верн[еу]т|ожидайте возврата|буд[еу]т возвращен\w*|вернуть средства)\b')
_CREDIT_PAID = re.compile(r'\b(?:баланс|счет|бюджет) (?:(?:автоматически|успешно) )?пополнен\b|\bвы (?:успешно )?пополнили\b|'
                          r'\bпополнен на (?:сумму )?\d|'
                          r'\b(?:деньги|средства) зачислены на (?:ваш )?(?:счет|баланс)\b|'
                          r'\b(?:credits (?:have been |were )?added|top[- ]?up (?:was )?(?:successful|completed))\b')
_CREDIT_SKIP = re.compile(r'\b(?:refund\w*|возврат\w*|вернул\w*|отмен\w*|обещан\w*|бонус\w*|free|bonus|'
                          r'бесплатн\w*|промокод\w*|подарочн\w*|не удалось|не прошел|не пополнен)\b')
_CATEGORY = (
    ('Подписки', r'\b(?:подписк[ауи]|автопродлени\w*|абонентская плата|абонплата|subscription|membership|(?:monthly|annual|yearly) plan)\b(?! на (?:рассылк|новост))'),
    ('Проживание', r'отел[ьяею]|гостиниц|апартамент|хостел|проживан|hotel\b'),
    ('Дорога', r'поезд(?:а|ом|е)?\b|самолет|авиабилет|перелет|рейс\b|купе\b|ржд|автобус|flight\b'),
    ('Такси', r'такси\b|taxi\b'),
    ('Экскурсии', r'экскурси|прогулк[аеиу] (?:на|по)|гидом'),
    ('Кино', r'кино|сеанс\b|фильм|кинозал|cinema\b'),
    ('Культура', r'концерт|выставк|музе[йяе]|театр|спектакл|фестивал|балет'),
    ('Книги', r'книг|учебник|книжн'),
    ('Еда', r'ресторан|продукты|кафе\b|доставка еды|пицц'),
    ('Связь', r'мобильная связь|интернет-провайдер|сотовая связь'),
    ('Образование', r'обучени|заняти[ея]|курс(?:ы|а)?\b'),
)


def _identity(sender: str) -> tuple[str, str]:
    # Не выводим локальную часть адреса и не берём название из темы письма.
    label = sender.partition('<')[0].strip(' "«»')
    host = re.search(r'@([a-zA-Zа-яА-Я0-9.-]+)', sender)
    vendor = host.group(1).lower() if host else sender.casefold()
    labels = [label]
    if host:
        labels.append(vendor.split('.')[0].capitalize())
    for name in labels:
        if re.fullmatch(r'[A-Za-zА-Яа-яЁё]{1,16}(?:[ -][A-Za-zА-Яа-яЁё]{1,16}){0,2}', name):
            return key('vendor', vendor), name
    return key('vendor', vendor), 'Сервис'


@dataclass(frozen=True)
class Price:
    amount: int
    currency: str
    score: int
    future: bool


_AMOUNT_SPACES = str.maketrans({'\u00a0':' ', '\u202f':' ', '\u2009':' '})


def _prices(text: str, *, signed=False):
    text = text.translate(_AMOUNT_SPACES)
    for match in _MONEY.finditer(text):
        context = text[max(0, match.start() - 66):match.start()]
        negative = match['minus'] or context.rstrip().endswith(('-', '−'))
        if negative and not signed:
            continue
        before = context.rstrip(' :—=-−|')
        # Заголовок «Сумма, ₽» перед порядковым номером первой позиции.
        if match['prefix'] and re.search(r'(?:сумма|цена|стоимость),$',before) and text[match.end():].startswith('. '):
            continue
        if re.search(r'(?:бонус\w*|промокод|карта|остаток|скидка|баланс|ндс|кешбэк|кэшбэк|экономия|баллы|вместо|\b(?:tax|vat|discount|balance|subtotal|credit applied)(?: \d+(?:\.\d+)?%)?)$', before):
            continue
        if not match['prefix'] and re.search(r'\d[ ,.]$', text[max(0, match.start() - 2):match.start()]) and not re.search(
            r'\b\d{1,2}[./]\d{1,2}[./]\d{4}$|\d{4}-\d{2}-\d{2}$|[^\W\d]\d+$', before
        ):
            continue
        code = match['ccy'] or match['prefix']
        currency = next(iso for iso, pattern in _CURRENCIES.items() if re.fullmatch(pattern, code))
        raw = (match['number'] or match['value']).replace(' ', '')
        # £1,500 — целая сумма, но «1,500 ₽» неоднозначно.
        grouped = re.fullmatch(r'\d{1,3}(?:,\d{3}){1,2}', raw)
        if grouped and currency not in {'GBP', 'AED', 'USD'}:
            continue
        if '.' in raw and raw.rfind(',') > raw.rfind('.'):
            raw = raw.replace('.', '')
        raw = raw.replace(',', '' if '.' in raw or grouped else '.')
        whole, _, digits = raw.partition('.')
        amount = int(whole) * 100 + int(digits.ljust(2, '0'))
        if match['coins'] and not digits:
            amount += int(match['coins'])
        score = 0
        if re.search(r'\b(?:amount refunded|total refunded|refund amount|refunded|we refunded you)$',
                     _without_refund_terms(before)):
            score = 6
        elif re.search(r'\b(?:amount paid|total paid|(?:montant|total) payé|payment received|you paid|amount charged|you were charged|payment of|пополнен на(?: сумму)?)$',before):
            score = 5
        elif re.search(r'\b(?:итого?|всего)(?: к оплате)?$|сумма расчета$|\btotal$', before):
            score = 3
        elif re.search(r'\b(?:оплачено|списано|возвращено|вернули|вернем|сумма (?:платежа|возврата))$', before):
            score = 2
        elif re.search(r'\b(?:сумма|к оплате|стоимость|цена|на сумму|оплата|чек)$', before):
            score = 1
        future = bool(re.search(
            r'\b(?:новая (?:цена|стоимость)|новый тариф|будет стоить|следующее списание|спишем|станет|увеличится до|изменится до|затем|продлится|будет (?:автоматически )?продлена|'
            r'составит|будет составлять|по новой цене|с \d{1,2} [а-я]{3,10} (?:\d{4} (?:года )?)?(?:стоимость|цена))'
            r'[^.!?]{0,42}$|\bс \d+(?:[,.]\d{1,2})?(?: ₽)? до$|'
            r'\b(?:next (?:charge|payment|invoice)|will (?:be charged|charge|renew)|renews? (?:at|for))[^.!?]{0,28}$', before))
        yield Price(-amount if negative else amount, currency, score, future)


@dataclass
class Evidence:
    source: str
    day: date
    vendor: str
    title: str
    words: str
    order: str
    fiscal: str
    receipt: str
    category: str
    status: str
    amount: int
    currency: str
    prices: list[Price]
    reason: str
    invoice: str = ''
    balance_payment: bool = False
    fiscal_sign: str = ''
    reservation: bool = False
    order_seller: str = ''
    gateway: bool = False
    cashbox: bool = False
    grouped_orders: frozenset[str] = frozenset()


_REVERSAL = re.compile(r'\b(?:сторно|сторнирован\w*|чек коррекции|коррекци[ия] (?:расчета|прихода|расхода))\b')
_DATED_CHECK = re.compile(r'\bчек от \d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b(?: \d\d?:\d\d(?::\d\d)?)? (?:на (?:сумму )?|итого?[: ]+)\d')


def _without_refund_terms(words: str) -> str:
    # Условия возврата не меняют знак платежа и не обозначают сумму возврата.
    return _REFUND_TERMS.sub(' ', words) if 'refunded' in words else words


def _status(words: str, fiscal: str, receipt: str, kind: int = 0) -> tuple[str, int, str]:
    if no_charge(words) or re.match(r'^(?:ваш )?чек[ -]лист\b',words):
        return '',1,''
    if re.search(r'\b(?:не вернули|не возвращен[аоы]?|возврат отменен|отменен возврат|отмена возврата)\b', words):
        return '', 1, ''
    if _REVERSAL.search(words) or re.search(r'\b(?:полная предоплата|чек на аванс)\b', words):
        return 'review', 1, 'Сверьте сумму аванса или корректировки с итоговым чеком.'
    if kind == 2 and _UNPAID.search(words):
        return '', 1, ''
    if kind == 2 or _RETURN_CHECK.search(words):
        return 'confirmed', -1, 'Есть чек возврата. Дату зачисления нужно сверить с банком.'
    if re.search(r'\b(?:refund (?:failed|cancel+ed|declined|policy)|not refunded|no refund)\b',words[:160]) and not _PAID.search(words):
        return '', 1, ''
    if re.search(r'\b(?:refund (?:requested|pending|initiated|approved|in progress)|will (?:be refunded|refund)|refund will be)\b',words[:360]) and not re.search(r'amount refunded|refund issued', words):
        return 'pending', -1, 'Ожидается возврат. Зачисление пока не подтверждено.'
    if _UNPAID.search(words):
        return '', 1, ''
    if _PROMISE.search(words) or re.search(r'\b(?:возврат (?:оформлен|одобрен|принят)|заявка на возврат)\b', words):
        return 'pending', -1, 'Обещан возврат. Зачисление пока не подтверждено.'
    if _RETURNED.search(_without_refund_terms(words)):
        return 'confirmed', -1, 'Есть чек возврата или сообщение о завершённом возврате.'
    if re.match(r'^(?:partial )?refund\b', words):
        return 'pending', -1, 'Нет подтверждения возврата денег.'
    if re.match(r'^(?:частичный )?возврат\b', words) or 'к возврату' in words:
        return 'pending', -1, 'Нет подтверждения возврата денег.'
    if re.search(r'\b(?:чек пришлем|пришлем чек|чек будет|получите чек|пример чека)\b', words):
        return '', 1, ''
    if _PAID.search(words) or fiscal or receipt or re.search(r'\binvoice [a-z\d#-]{3,42} (?:was |has been )?paid\b',words):
        return 'confirmed', 1, 'Есть чек или явное подтверждение платежа.'
    if (_CHECK.search(re.sub(r'\b(?:получить|запросить) чек\b', '', words)) and
            not re.search(r'за чек\b|при покупк|скидка на|средн\w* чек|участвуйте|подарок за', words)
            and (not re.search(r'чек от \d',words) or _DATED_CHECK.search(words))):
        return 'confirmed', 1, 'В письме указан чек.'
    if re.search(r'\b(?:заказ (?:принят|создан|оформлен)|счет на оплату|подтверждение заказа|order confirmation)\b|\bзаказ *[№#]', words):
        return 'pending', 1, 'Заказ или счёт без подтверждения платежа.'
    return '', 1, ''


def _fiscal_evidence(row, words, body):
    text = fiscal_labels(words) if 'фискальн' in words or 'фд' in words else words
    fields = [{v.lstrip('0') for v in pattern.findall(text)} - {''} for pattern in _FISCAL]
    kinds = receipt_kinds(words, body)
    checks = row.get('_fiscal_qr', ())
    # У ссылки должна быть независимая опора в тексте. Рекламный пример не является чеком.
    if not (_CHECK.search(words) or kinds or fields[0]) or 'пример чека' in words:
        checks = ()
    totals = set()
    for qr in checks:
        for field, value in zip(fields, (qr.fn,qr.fd,qr.fp)):
            if value:
                field.add(value)
        if qr.kind:
            kinds.add(qr.kind)
        if qr.amount is not None:
            totals.add(qr.amount)
    if any(len(s)>1 for s in (*fields, kinds, totals)):
        return '', '', 0, None, True
    fn, fd, fp = (next(iter(s),'') for s in fields)
    signature = key('fiscal',fn,'fp',fp) if fn and fp else ''
    fiscal = key('fiscal',fn,'fd',fd) if fn and fd else signature
    return fiscal, signature, next(iter(kinds),0), next(iter(totals),None), False


_PUSHKIN = re.compile(r'\b(?:(?:оплачен[оаы]?|оплатили|способ оплаты|возврат|вернули) *[:—-]? *'
                      r'(?:(?:по|на|с) )?[«"]?пушкинск(?:ой|ую|ая) карт(?:ой|е|у|а)|'
                      r'пушкинск(?:ая|ой) карт(?:а|ой) *[:—-] *\d)')
_ON_CREDIT = re.compile(r'\b(?:(?:признак способа расчета|способ расчета)(?: \(?1214\)?)?|тег 1214)'
                        r'(?: *[:—-])? *(?:6|передача в кредит)\b')


def extract(row: dict) -> Evidence:
    vendor, title = _identity(row['sender'])
    body = row.get('subject', '')[:480] + '\n' + row.get('text', '')[:48000]
    body = re.sub(r'https?://\S+', ' ', body, flags=re.I)
    host = row['sender'].rpartition('@')[2].strip(' >').lower()
    body = notice_text(host,body)
    processor = gateway(host)
    if processor:
        body = _PAY_FOOTER.split(before_promo(body),maxsplit=1)[0]
        vendor = key('vendor',processor)
    if re.search(r'\bитого?\b',body,re.I):
        body = receipt_cells(body)
    words = ' '.join(re.sub('[\u00ad\u200b\u200c\u200d\u200e\u200f\ufeff]', '', body.casefold().replace('ё', 'е')).split())
    wallet=wallet_payment(host,words)
    if wallet is not None and not wallet[2]:
        # Неподтверждённое назначение не должно стать подпиской при повторном разборе.
        return Evidence(row['id'],date.fromisoformat(row['date']),vendor,title,words='',order='',fiscal='',
                        receipt='',category='',status='',amount=0,currency='',prices=[],reason='')
    online = online_service(host, words)
    item,kind=digital_item(host,words)
    if online:
        title, vendor = online, key('online', processor_vendor(online))
    elif item.startswith('ВКонтакте · '):
        vendor=key('vendor','vk.com')
    elif item:
        vendor=key('digital',item.partition(' · ')[0])
    # Противоречащие друг другу номера в теме и теле исключают автоматическую связь.
    references=before_promo(words) if _CHECK.search(words[:200]) else words
    orders={m[1]:m for m in _ORDER.finditer(references)}
    if not orders:orders={m[1]:m for m in _TICKET.finditer(references)}
    order=next(iter(orders.values())) if len(orders)==1 else None
    number = order[1].upper() if order and len(re.sub(r'\D', '', order[1])) <= 12 else ''
    # Длинный номер явно подписанной брони нужен для сверки возврата.
    # Сырые длинные последовательности цифр не переносим в историю платежей.
    if order and not number and order[0].startswith(('номер бронирования','бронь','бронирование','booking','reservation')):
        number = key('reservation',order[1])
    invoice = _INVOICE.search(words)
    if invoice and not number:
        number = key('invoice',invoice[1])
    fiscal, signature, calculation, qr_total, conflict = _fiscal_evidence(row,words,body)
    ref = _RECEIPT.search(words)
    order_seller=''
    carrier=False
    cashbox = False
    if number or ref or processor or fiscal or _CHECK.search(words) or _PAID.search(words):
        from .. import retail
        cashbox = bool(retail._CASHBOX.search(host))
        if cashbox or processor:
            head,content=row.get('subject','')[:480],row.get('text','')
            if processor:
                head,_,content=body.partition('\n')
            names,entities,_=retail.seller_details(retail._words(head),content)
            names.update(name for name,_ in entities)
            if len(names)==1:order_seller=names.pop()
            elif len(names)>1:number,ref='',None
        elif not (online or item):
            from ..profile import _classify
            from ..shipments import _CARRIERS
            brand=_classify(host,'')
            if brand and brand[2] in ('Покупки','Еда'):
                if brand[0] in _CARRIERS:carrier=True
                else:order_seller=brand[0]
    if not ref and 'receipt id' in words:
        ref = _LETTER_RECEIPT.search(body)
    if not ref and 'receipt' in words[:180]:
        ref = _STRIPE_NUMBER.search(words[:180])
        if not ref and online=='OpenRouter':ref=_ROUTER_RECEIPT.search(words[:180])
    receipt = key('check', vendor, ref[1].casefold()) if ref else ''
    status, sign, reason = _status(words, fiscal, receipt, calculation)
    if (sign>0 and processor
            and not (fiscal or receipt or _CHECK.search(words) or _PAID.search(words.replace('сумма платежа','')))):
        # У неоплаченного счёта тоже бывает «сумма платежа».
        status=''
        if (number and not re.search(
                r'\b(?:отмен\w*|аннулирован\w*|ошибка|отклонен\w*|не прош(?:ел|ла))\b',words)):
            if _PAYMENT_PROOF.match(words) and not (_UNPAID.search(words) or no_charge(words)):
                status,reason='confirmed','Получено подтверждение оплаты заказа.'
            elif processor.startswith('invoicebox.') and _REQUEST.search(words):
                status,reason='pending','Выставлен счёт. Подтверждение оплаты ещё не найдено.'
    # Номер платежа полезен для сверки копий, но выдаётся ещё до оплаты.
    if kind=='Пополнения' and not receipt and (payment:=_CREDIT_ID.search(words)):
        receipt=key('topup',vendor,payment[1])
    # В квитанции за рекламу есть ссылка «отменить уведомления». Это не отмена платежа.
    payment_context=re.sub(r'\bотменить (?:получение )?(?:уведомлени[яй]|оповещени[яй]|рассылку)\b',' ',words[:480])
    if (kind=='Пополнения' and _CREDIT_PAID.search(payment_context) and not _CREDIT_SKIP.search(payment_context)
            and not no_charge(words) and not _UNPAID.search(words) and status not in ('review','pending')):
        status,sign,reason='confirmed',1,'Сервис подтвердил пополнение баланса.'
    if kind=='Пополнения' and re.search(r'\b(?:бонусн\w* средства|бесплатные кредиты|free credits|bonus credits)\b',words[:200]):
        if not (receipt or fiscal or _CHECK.search(words[:200]) or _PAID.search(words[:200])):
            status=''
    # Напоминание о балансе может содержать рекомендуемую «сумму платежа».
    if online=='Яндекс Директ' and re.search(r'остаток средств|средств(?:а)? (?:на счете )?(?:мало|заканчива|осталось)|'
                                            r'пополните (?:счет|баланс)|осталось на счете|низкий баланс',words[:400]):
        if not (_CREDIT_PAID.search(words[:480]) or _CHECK.search(words[:480]) or fiscal):
            status=''
    if sign<0:
        # Номер исходного чека не объединяет два частичных возврата.
        refunds = set(_REFUND_ID.findall(words))
        if len(refunds) == 1:
            receipt = key('refund', vendor, refunds.pop())
        elif refunds:
            conflict = True
    if status and 'avito.' in row['sender'].lower():
        from .. import newsletters, retail
        domain=newsletters.address(row['sender']).partition('@')[2]
        if re.search(r'(?:^|\.)avito\.(?:ru|com)$',domain) and retail.avito_side(row) in ('seller','sale','delivery'):
            status=''
    # «Заказ № 721 390 ₽» не должен превращаться в платёж на 721 390 ₽.
    price_text = _RECEIPT.sub('чек', _TICKET.sub('билет', _ORDER.sub('заказ', words)))
    price_text = _INVOICE.sub('invoice', _STRIPE_NUMBER.sub(' ',price_text))
    if sign < 0:
        price_text = _REFUND_ID.sub('возврат', price_text)
    prices = list(_prices(price_text, signed=True))
    if _CHECK.search(words) and 'итог' in words:
        from .renewals import receipt_total
        if total := receipt_total(body):
            prices.append(Price(total, 'RUB', 4, False))
    candidates = [p for p in prices if not p.future]
    best = max(candidates, key=lambda p: p.score, default=None)
    if qr_total is not None:
        if best:
            conflict |= (abs(best.amount), best.currency) != (qr_total, 'RUB')
        elif calculation and not prices:
            best = Price(qr_total, 'RUB', 4, False)
            prices.append(best)
    if fiscal and best and best.score<2 and re.search(r'\bитого?\b',words):
        # Единственная цена позиции не заменяет итог без валюты.
        best=None
    if (not status and number and best and best.score>=3 and _PURCHASE.match(row.get('subject',''))
            and not (_UNPAID.search(words) or no_charge(words) or re.search(
                r'\b(?:refund\w*|cancel\w*|(?:pay(?:ment)?|cash) (?:on|upon) (?:delivery|arrival|collection))\b',words))):
        from ..orders import order_fact
        purchase=order_fact(row)
        if purchase and not purchase['cancelled']:
            status,reason='confirmed','Покупка подтверждена, указаны номер заказа и итог.'
    if sign<0 and _AIRALO.search(host) and not (number and best and best.score==6):
        # В возврате бывает исходная цена пакета. Сумму возврата обозначают отдельно.
        best=None
    if best and best.score<2 and len(candidates)>1 and sign>0 and (
            'билет' in words or 'площадка' in words or 'место проведения' in words):
        from ..shows import has_ticket_prices
        if has_ticket_prices(body):best=None
    if not best or not best.amount:
        status = ''
    elif status and any(
        p.score == best.score and (p.amount, p.currency) != (best.amount, best.currency) for p in candidates
    ):
        status, reason = 'review', 'В письме несколько сумм. Проверьте итог по чеку.'
    if best and best.amount < 0:
        # Знак в уведомлении банка сам по себе не доказывает направление операции.
        if status and sign > 0:
            status, reason = 'review', 'Сумма указана с минусом. Уточните, была ли это оплата или возврат.'
        best = Price(-best.amount, best.currency, best.score, best.future)
    prices = [p for p in prices if p.amount >= 0]
    purpose=' '.join(receipt_content(body).split()) if _OFD.search(host) else words+' '+title.lower()
    category = next((name for name, marker in _CATEGORY if re.search(marker, purpose)), 'Без категории')
    service=receipt_plan(host,words) or product(words)
    if online:
        category='Подписки' if online_plan(words) else 'Онлайн-сервисы'
    if item:
        title,category=item,kind
    elif service:
        title,category=service,'Подписки'
        if not online:
            vendor=key('plan-product',service)
    elif status=='confirmed' and category=='Подписки':
        from .renewals import receipt_description
        title=receipt_description(words) or title
    if wallet is not None:
        wallet_name,wallet_category,value=wallet
        if status=='confirmed' and sign>0:
            prices=[Price(value,'RUB',6,False)]
            best=prices[0]
            if not (item or service or online):
                title,category=wallet_name,wallet_category
                if category=='Нужно уточнить покупку':
                    status,reason='review','По назначению платежа нельзя определить, была ли это покупка.'
    # Расход и возврат расхода идут в обратном направлении. Списание за счёт
    # Пушкинской карты или передача в кредит не подтверждают личный платёж.
    credit = _ON_CREDIT.search(words) or ('передача в кредит' in words and
                                         re.search(r'^[ \t]*передача в кредит[ \t]*$', body, re.I | re.M))
    if calculation in (3,4) or _PUSHKIN.search(words) or credit:
        status = ''
    elif status and (conflict or calculation == 1 and sign < 0):
        status, reason = 'review', 'В чеке расходятся реквизиты, сумма или признак расчёта.'
    elif status=='confirmed' and sign>0 and best.currency=='RUB' and ('зачет' in words or 'аванс' in words):
        offset,paid=advance_payment(words,best.amount)
        if offset and not paid:
            status='review'
            reason=('Сумму покрывает ранее внесённый аванс.' if paid==0
                    else 'Не удалось определить доплату после зачёта аванса.')
        elif offset:
            best=Price(paid,'RUB',best.score,False)
            reason='В расходы входит только доплата после зачёта аванса.'
    reservation=booking_category(host,row.get('subject',''))
    category=reservation or expense_category(title,category)
    # Статус посылки может описывать сумму заказа и расчёты продавца с перевозчиком.
    # За личный расход принимаем только отдельное подтверждение от кассы.
    if carrier and not (fiscal or receipt or _CHECK.search(row.get('subject','')[:480].casefold())):
        status=''
    grouped_orders=frozenset()
    if order_seller=='Яндекс Маркет' and status and sign>0:
        from ..orders import market_numbers
        codes=market_numbers(before_promo(words))
        if len(codes)>1:
            grouped_orders=frozenset(codes)
            number=key('market-group',*sorted(codes))
    return Evidence(row['id'], date.fromisoformat(row['date']), vendor, title, words, number,
                    fiscal, receipt, category, status, sign * best.amount if best else 0,
                    best.currency if best else '', prices, reason,
                    key('invoice',vendor,invoice[1]) if invoice and online else '',
                    balance_payment=kind=='Пополнения',fiscal_sign=signature,reservation=bool(reservation),
                    order_seller=order_seller,gateway=bool(processor),cashbox=cashbox,grouped_orders=grouped_orders)


def unpriced_document(row: dict, item: Evidence | None = None) -> str:
    """Тип документа для ручной сверки. Вход уже прошёл нормализацию."""
    item=item or extract(row)
    if item.status or item.amount:
        return ''
    head=row.get('subject','').casefold().replace('ё','е')
    if not (item.fiscal or _RETURN_CHECK.search(head) or _RETURNED.search(_without_refund_terms(head)) and
            re.search(r'\b(?:refund\w*|возврат\w*|деньги|средства|оплат\w*)\b',head)):
        return ''
    kinds=receipt_kinds(item.words,row.get('text',''))
    if kinds.intersection({3,4}) or len(kinds)>1:
        return ''
    status,sign,_=_status(item.words,item.fiscal,item.receipt,next(iter(kinds),0))
    if status!='confirmed' or _PUSHKIN.search(item.words) or _ON_CREDIT.search(item.words):
        return ''
    if sign<0:return 'refund'
    if item.fiscal and (kinds or _CHECK.search(item.words) or 'фискальный документ' in head):
        return 'receipt'
    return ''
