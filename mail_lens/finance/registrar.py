"""REG.RU. Названия ресурсов нужны только для сопоставления писем в памяти."""
from collections import Counter, defaultdict
from datetime import date
import re

from .. import health, newsletters
from ..intake import key, normalize
from ..memberships import clean
from .extract import extract
from .renewals import history
from .subscriptions import _CYCLES, _when

_HOST = re.compile(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*reg\.ru')
_OFD = re.compile(r'(?:^|\.)(?:(?:ofd|1-ofd|ofd1|ofd-ya|ofd-yandex|yandexofd|ofdt|ofdru|'
                  r'platformaofd|taxcom|atol|kontur-f|checkkontur|evotor|ofdplus|ofd-tandem|check-online|'
                  r'ofd\.yandex|ofd\.kontur|ofd\.taxcom)\.ru|ofd\.yandex\.net)$', re.I)
_RECEIPT = re.compile(r'\b(?:кассовый |электронный |фискальный )?чек\b(?![- ]лист)|\bквитанция об оплате')
_SELLER = re.compile(r'\b(?:(?:ооо|регистратор доменных имен|чек от)[ .«"„]*|'
                     r'(?=(?:рег[ .-]*ру|reg[ .-]*ru)[ .,«»"—–-]*домен))'
                     r'(?:рег[ .-]*ру|reg[ .-]*ru)\b(?:[ .,«»"—–-]*(?:домены?|доменных имен)[ .,/&и-]*хостинг)?')
_DETAILS = re.compile(r'\b(?:заказ[ау]? *[№#]\s*\d|оплата по (?:счету|заказу|заявке|договору)|'
                      r'срок действия услуги|хостинг[ау]?[.: ,«"(—–-]+(?:тариф|reg\b))')
_HOSTING = re.compile(r'\bхостинг[ау]?[ .,:«"(—–-]{1,6}тариф[: «"]{1,5}'
                      r'(reg[._ -][a-zа-я0-9]{1,16}(?:[._-][a-zа-я0-9]{1,16}){0,2})(?:[»"]?\)|\b)')
_SUSPENDED = re.compile(r'\bприостановлен[аоы]?\b')
_EXPIRED = re.compile(r'\b(?:истек(?:ли|ла)?|закончился|завершился|окончился)\b')
_ADVANCE = re.compile(r'\b(?:аванс|предоплат|пополнени[ея] баланса)')
_SKIP = re.compile(r'^(?:re:|fw:|fwd:|ответ:)|парол|код (?:для|подтверждения)|безопасност|вход в|'
                   r'\b(?:скидк|промокод|подар|акци[яию]|выгодн|предложени|купите|оформите|подключите|'
                   r'продлите|сэконом|успейте|как продлить|что делать|рассылк|выигрыш|активация аккаунта)')
_SERVICES = (
    ('SSL-сертификат', r'\b(?:ssl|tls)\b|сертификат'),
    ('Виртуальный сервер', r'\b(?:vps|vds)\b|виртуальн\w* сервер'),
    ('Хостинг', r'\bхостинг'),
    ('Домен', r'\bдомен|регистраци\w* домен'),
)
_ENTITY = re.compile(r'услуг|сервис[а-я]*\b|домен|хостинг|сертификат|\b(?:ssl|tls|vps|vds)\b|сервер')
_RENEW = re.compile(r'продл(?:ен|ил|ить|яют|ится)|автоплатеж')
_EXPIRY = re.compile(r'истека|истеч|истек|заканчива|закончит|окончани\w* срока')
_AUTO = re.compile(r'авто(?:продлен|платеж|списан)|автоматическ\w* (?:продлен|списан)')
_STOPPED = re.compile(r'\b(?:отключен[оаы]?|отменен[аоы]?|выключен[аоы]?|отключили|отменили)\b')
_ENABLED = re.compile(r'\b(?:включено|подключено|настроено|включили)\b')
_ITEM = re.compile(r'\b(?:автоматическое )?продлени[ея] (?:регистраци|услуг|домен|хостинг|ssl|vps|vds|сервера|тариф)|'
                   r'\bоплачен[оа]? (?:авто)?продление\b')
_FAILED = re.compile(r'\b(?:не удалось|ошибка|не (?:был[оаи]? )?(?:продлен|списан|оплачен)|отклонен|'
                     r'недостаточно средств|не прош(?:ел|ла)|не хватает средств|не выполнен)')
_FUTURE = re.compile(r'\b(?:будет|будут|будем|если|когда|может быть|должен|должн\w+|скоро|после оплаты|планируется|'
                     r'спишем|спишется|предстоит|предстоящ\w+|необходим\w*)\b')
_DONE = re.compile(r'\b(?:продлен[аоы]?|продлили|(?:выполнено|успешное|произведено) (?:авто)?продление|'
                   r'(?:авто)?продление (?:успешно )?(?:выполнено|завершено|прошло))\b')
_PAID = re.compile(r'\b(?:списано|списали|списание прошло|оплачен[аоы]?|оплатили|'
                   r'оплата (?:прошла|получена|подтверждена|успешна)|кассовый чек|чек прихода|'
                   r'платеж (?:прошел|выполнен|принят|успешен|поступил)|успешн(?:ая оплата|ый платеж)|'
                   r'получили оплату|поступила оплата|квитанция об оплате|payment received)\b')
_PRICE = re.compile(r'(?:цена|стоимость|сумма) (?:за )?(?:авто)?(?:продлени[ея]|списания|платежа)|'
                    r'(?:авто)?продлен\w* (?:за|по цене)|спишем|спишется|будет списано')
_DOMAIN = re.compile(r'(?<![\w.@-])(?:[a-zа-я0-9][a-zа-я0-9-]{0,62}\.)+'
                     r'(?:[a-zа-я]{2,24}|xn--[a-z0-9-]{2,60})(?![\w-])')
_NUMBER = re.compile(r'\b(?:услуг[аиу]|хостинг[ау]?|сервер[ау]?|тариф reg[- \w]{1,24})\s*(?:№|#|id[: ]+)\s*([\w-]{2,50})')
_DEADLINE = (r'(?:действует до|оплачен[ао]? до|продлен[аоы]? до|срок действия до|'
             r'дата окончания(?: срока действия)?|истекает|истечет|заканчивается|закончится)')
_BILL = (r'\b(?:следующее списание|следующий платеж|дата (?:следующего )?списания|'
         r'спишем|спишется|спишутся|будут списаны|будет списано)')


def is_reg(domain):
    return bool(domain and _HOST.fullmatch(domain.lower()))


def receipt_candidate(domain, subject):
    if not _OFD.search(domain):
        return False
    head = clean(subject[:480])
    # Оператор может дописать предложение о подарке после юрлица.
    seller = _SELLER.search(head)
    return bool(seller and _RECEIPT.search(head[:seller.end()]) and not _SKIP.search(head[:seller.end()]))


def candidate(subject):
    """Проверка темы после проверки домена отправителя, без чтения текста."""
    head = clean(subject[:480])
    tariff = _HOSTING.search(head)
    if tariff:
        return not _SKIP.search(head[:tariff.end()])
    return bool(not _SKIP.search(head) and (_DETAILS.search(head) or
                (_ENTITY.search(head) or _AUTO.search(head)) and
                (_RENEW.search(head) or _EXPIRY.search(head) or _AUTO.search(head))))


def _service(words):
    # При нескольких ресурсах нельзя приписать сумму или дату каждому из них.
    tariffs = list(_HOSTING.finditer(words))
    if len(tariffs)==1:
        tariff, = tariffs
        # Имя после закрывающей скобки и номер услуги остаются в памяти.
        tail = words[tariff.end():]
        resource = re.match(r'\s*(?:№|#|id[: ]*)?\s*([a-z0-9_][a-z0-9_.-]{0,62})\b',tail)
        if not resource:
            resource = re.match(r'\s*([\w.-]{1,64})[»"]',tail)
        if resource:
            return 'Хостинг', (tariff[1],resource[1])
    labels = [title for title, rule in _SERVICES if re.search(rule, words)]
    domains = {v for v in _DOMAIN.findall(_HOSTING.sub(' ',words)) if not is_reg(v)}
    numbers = set(_NUMBER.findall(words))
    if len(labels)>1 or len(domains)>1 or len(numbers)>1:
        return 'Несколько услуг', ''
    label = labels[0] if labels else ('Домен' if domains else 'Услуга')
    return label, next(iter(domains or numbers), '')


def _past(pattern, words):
    match = pattern.search(words)
    if not match:
        return False
    before = words[max(0,match.start()-75):match.start()]
    return not (_FUTURE.search(before) or re.search(r'\b(?:не|не был[аои]?|не будет) $',before))


def _notice(item, subject, payment):
    head = _SELLER.sub(' ', clean(subject))
    words = _SELLER.sub(' ', clean(item.words)[:1200])
    if re.search(r'возврат|вернули',words[:200]) or _ADVANCE.search(words):
        return None
    if not candidate(head) and (_SKIP.search(head) or not candidate(words[:480])):
        return None
    description = head if any(re.search(rule,head) for _,rule in _SERVICES) else words[:240]
    label, resource = _service(description)
    if not resource and label!='Несколько услуг':
        _, resource = _service(words[:360])
    # В уведомлениях о приостановке кнопка «Продлите» и цена — предложение.
    deadline = _when(item, _DEADLINE)
    if not deadline:
        deadline = _when(item, r'(?:срок действия услуги .{1,100}? до|истекает срок регистрации домена [\w.-]+)')
    if label=='Хостинг' and _HOSTING.search(head):
        suspended = _past(_SUSPENDED,words[:450])
        expired = _past(_EXPIRED,words[:450])
        if not deadline:
            deadline = _when(item, r'срок действия услуги хостинга .{1,110}?[»") ]')
        reminder = _EXPIRY.search(head) or 'срок действия услуги' in head
        if suspended or expired or reminder and (deadline or _EXPIRY.search(head)):
            state = 'suspended' if suspended else 'expired' if expired else 'reminder'
            return dict(label=label,resource=resource,source=item.source,date=item.day.isoformat(),
                        cycle='',confirmed=False,cancelled=False,failed=False,next_date='',access_until=deadline,
                        amount=None,currency='',future=None,auto=False,hosting_state=state)
    auto = bool(_AUTO.search(words[:320]))
    off = auto and _past(_STOPPED,words[:320])
    failed = bool(_FAILED.search(words[:320]))
    confirmed = _past(_DONE,words[:320]) or bool(payment and _past(_ITEM,words[:320]))
    confirmed = confirmed and not failed
    due = _when(item, _BILL) if auto and not (off or failed) else ''
    if due <= item.day.isoformat():
        due = ''
    explicit = auto and _past(_ENABLED,words[:320])
    prices = {(p.amount,p.currency) for p in item.prices if p.amount>0}
    future = prices.pop() if len(prices)==1 and _PRICE.search(words) and not payment else None
    cycle = next((k for k,v in _CYCLES.items() if re.search(v,words[:320])), '')
    if not cycle and re.search(r'\bна 1 (?:год|месяц)\b',words):
        cycle = 'year' if 'на 1 год' in words else 'month'
    conditional = re.search(r'\b(?:подключить|включить|можете|если|при подключении)\b',words[:320])
    if conditional and not (confirmed or off or failed):
        return None
    if not (confirmed or off or failed or explicit or due or auto and future or
            deadline and (_EXPIRY.search(words[:320]) or 'срок действия услуги' in words[:320])):
        return None
    if label=='Несколько услуг':
        confirmed, failed, due, deadline, future = False, True, '', '', None
    return dict(label=label, resource=resource, source=item.source, date=item.day.isoformat(),
                cycle=cycle,
                confirmed=confirmed, cancelled=off, failed=failed, next_date=due, access_until=deadline,
                amount=payment['amount'] if payment else None, currency=payment['currency'] if payment else '',
                future=future, auto=auto)


def _past_notice(entry, today):
    """Старое напоминание с будущим сроком по-прежнему может быть актуально."""
    if max(entry['next_date'],entry['access_until'])>=today:
        return False
    age = (date.fromisoformat(today)-date.fromisoformat(entry['date'])).days
    return age>75


def _group_key(entry, today):
    if entry['resource']:
        return entry['resource']
    if not entry['confirmed'] and not entry['amount'] and _past_notice(entry,today):
        # Отдельная подборка писем. Она не доказывает существование одной подписки.
        return None
    # Без ресурса нельзя связать разные подтверждённые операции или даты списания.
    return entry['source']


def _plan(rows, label, today, *, notices=False):
    flags = {'reminder':1,'expired':2,'suspended':3}
    rows.sort(key=lambda x:(x['date'],flags.get(x.get('hosting_state'),0),x['source']))
    timeline = history(rows)
    latest = rows[-1]
    same_day = [r for r in rows if r['date']==latest['date']]
    status, reason = 'possible', 'Дата следующего списания неизвестна.'
    expiry = next((r['access_until'] for r in reversed(rows) if r['access_until'] or r['confirmed']), '')
    due = latest['next_date']
    amount, currency = (timeline[-1]['amount'],timeline[-1]['currency']) if timeline else (None,'')
    conflicting = (len({(r['cancelled'],r['failed'],r['next_date']) for r in same_day})>1 or
                   latest.get('hosting_state') and any(r['confirmed'] for r in same_day))
    if conflicting:
        status, reason = 'review', 'В один день пришли разные уведомления. Проверьте условия продления.'
    elif latest['cancelled']:
        status, reason = 'cancelled', 'Автопродление отключено.'
    elif latest['failed']:
        status, reason = 'review', 'Проверьте продление в личном кабинете регистратора.'
    elif due>=today:
        status, reason = 'active', 'Дата списания указана в письме регистратора.'
        amount, currency = latest['future'] or (None,'')
    elif latest['confirmed']:
        reason = 'Продление подтверждено. Дата следующего списания неизвестна.'
    elif latest['auto']:
        reason = 'Проверьте дату автопродления в личном кабинете.'
    elif expiry:
        reason = 'Регистратор сообщил о сроке действия услуги.'
    cycle = next((r['cycle'] for r in reversed(rows) if r['cycle']), '')
    age = (date.fromisoformat(today)-date.fromisoformat(latest['date'])).days
    expired = expiry<today if expiry else age>{'year':367,'month':42,'quarter':100}.get(cycle,75)
    archived = bool(status=='possible' and expired)
    if archived:
        reason = 'Сохранились прошлые уведомления. Текущий статус услуги неизвестен.'
    if latest.get('hosting_state') and not conflicting:
        if latest['hosting_state']=='suspended':
            archived = True
            reason = 'Регистратор сообщил о приостановке хостинга. Подтверждения возобновления нет.'
        elif latest['hosting_state']=='expired' or expiry and expiry<today:
            archived = True
            reason = 'Срок действия хостинга истёк. Подтверждения продления нет.'
        else:
            reason = 'Регистратор напомнил об окончании срока хостинга. Дата оплаты неизвестна.'
        amount, currency = None, ''
    if notices:
        status, archived = 'possible', True
        expiry, cycle, amount, currency = '', '', None, ''
        reason = ('В старых письмах есть сообщения о неудачном продлении. '
                  if any(r['failed'] for r in rows) else 'Сохранились старые уведомления. ')
        reason += 'По этим письмам нельзя определить число услуг.'
    elif status=='review' and _past_notice(latest,today) and max(expiry,due)<today:
        status, archived = 'possible', True
        reason = 'В старых письмах нет подтверждения продления. Текущий статус услуги неизвестен.'
    plan = dict(id=key('registrar-plan', rows[0]['source']),title='REG.RU',plan_name=label,
                status=status,amount=amount,currency=currency,previous_amount=None,cycle=cycle,
                history_only=archived,next_date=due if status=='active' else '',next_estimated=False,
                access_until=expiry,cancel_by='',price_from='',possible_duplicate=False,
                sources=[r['source'] for r in reversed(rows)],renewals=timeline,
                renewal_sources=[r['source'] for r in timeline],confirmations=[r['date'] for r in timeline[-4:]],
                reason=reason,action='' if archived else 'Сверьте условия услуги в личном кабинете регистратора.')
    if latest['future'] and status in {'possible','active'} and not archived and (not due or due>=today):
        plan.update(renewal_amount=latest['future'][0],renewal_currency=latest['future'][1],
                    renewal_source=latest['source'])
    return plan


def enhance(report, rows):
    """Заменить общий разбор REG.RU. Новые операции в расходах не создаём."""
    if report.get('mode')!='general':
        return report
    selected = {}
    for raw in rows:
        if not isinstance(raw,dict):
            continue
        sender = raw.get('sender','')
        if not isinstance(sender,str) or raw.get('sent') or raw.get('medical'):
            continue
        if 'reg.ru' not in sender.lower() and not _OFD.search(sender.rstrip('> ').replace('@','.')):
            continue
        domain = newsletters.address(sender).partition('@')[2]
        direct = is_reg(domain)
        if not direct and not _OFD.search(domain):
            continue
        try:
            row = normalize(raw)
        except (ValueError,TypeError,OverflowError,UnicodeError):
            continue
        if not direct:
            receipt = clean(row['subject']+' '+row['text'])[:1200]
            if not (_RECEIPT.search(receipt) and _SELLER.search(receipt)):
                continue
        if row['date']<=report['asof'] and not health.is_health(row):
            selected.setdefault(row['id'],(row,domain))
    if not selected:
        return report
    # Для признания суммы требуется уже подтверждённая операция с тем же источником.
    paid = {src:op for op in report['operations'] if op['status']=='confirmed' and op['amount']>0
            for src in op['sources'] if src in selected}
    groups = defaultdict(list)
    uncertain = set()
    for src,(row,domain) in selected.items():
        item = extract(row)
        head = item.words[:320]
        settled = _past(_PAID,head) or not is_reg(domain) or bool(item.fiscal or item.receipt)
        payment = paid.get(src) if settled and not _FAILED.search(head) else None
        if not payment and src in paid and is_reg(domain):
            uncertain.add(src)
        if payment:
            payment.update(title='REG.RU',category='Онлайн-сервисы')
        subject = row['subject']
        if not is_reg(domain):
            seller = _SELLER.search(clean(subject))
            if seller:
                # Для разбора услуг убираем только рекламный хвост темы ОФД.
                subject = clean(subject)[:seller.end()]
                item.words = clean(subject+' '+row['text'])
        entry = _notice(item,subject,payment)
        if entry:
            groups[entry['label'],_group_key(entry,report['asof'])].append(entry)
        if entry or src in report['sources']:
            report['sources'][src] = dict(domain=domain,date=row['date'],subject='Уведомление REG.RU',
                                          body=bool(row['text']))
    # «Сумма платежа» в счёте или напоминании о списании не подтверждает оплату.
    # Не разрываем уже проверенные связи между оплатой и возвратом по тому же заказу.
    refunded = {op.get('refund_of') for op in report['operations']}
    for op in report['operations']:
        if op['id'] not in refunded and all(s in uncertain for s in op['sources']):
            op.update(status='review',reason='В письме нет подтверждения оплаты услуги.',
                      action='Сверьте платёж с выпиской банка.')
    plans = report['subscriptions']
    plans[:] = [p for p in plans if not all(src in selected for src in p['sources'])]
    totals = Counter(label for label,resource in groups if resource is not None)
    ordinal = Counter()
    for (label,resource), entries in sorted(groups.items(),key=lambda g:min((x['date'],x['source']) for x in g[1])):
        if resource is None:
            title = 'Старые уведомления' if label=='Услуга' else f'{label} · уведомления'
        else:
            ordinal[label] += 1
            title = f'{label} {ordinal[label]}' if totals[label]>1 else label
        plans.append(_plan(entries,title,report['asof'],notices=resource is None))
    return report
