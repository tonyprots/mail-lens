"""Добровольный вклад. Конструктор принимает только коды из закрытого словаря."""
from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class _Format:
    title: str
    role: str
    domain: str
    subject: str
    fields: tuple[tuple[str,str], ...]
    options: str = ''


# Это независимые учебные примеры. Заголовки, суммы и даты никогда не берутся из отчёта.
_CASES = {
    'admission-en': _Format('Входной билет', 'tickets', 'venue.example', 'Your museum tickets',
        (('Venue','Museum of Tides'),('Visit date','18 May 2030'),('Order number','DX401')),
        'paid separate copy cancel promo'),
    'admission-ru': _Format('Входной билет', 'tickets', 'venue.example', 'Ваши билеты в музей',
        (('Место проведения','Музей приливов'),('Дата посещения','18 мая 2030'),('Номер заказа','DX401')),
        'paid separate copy cancel promo'),
    'receipt-en': _Format('Квитанция', 'receipts', 'cashier.example', 'Your receipt',
        (('Order number','DX401'),('Amount paid','EUR 25.00')), 'copy failed refund'),
    'receipt-ru': _Format('Кассовый чек', 'checks', 'cashier.example', 'Кассовый чек',
        (('Номер заказа','DX401'),('Оплачено','1200 ₽')), 'copy failed refund'),
    'renewal-ru': _Format('Продление подписки', 'billing', 'ivi.ru', 'Подписка успешно продлена',
        (('Срок','на месяц'),('Следующее продление','4 июня 2030')), 'generic cancel'),
    'renewal-en': _Format('Продление подписки', 'billing', 'notion.so', 'Test plan subscription renewed',
        (('Subscription','Monthly plan'),('Next billing date','June 4, 2030')), 'generic cancel'),
    'order-ru': _Format('Заказ без чека', 'orders', 'wildberries.ru', 'Заказ № 12345678 принят',
        (('Статус','Оформлен'),('Доставка','Самовывоз')), 'generic copy cancel'),
    'train-en': _Format('Билет на поезд', 'tickets', 'omio.com', 'Your train tickets',
        (('From','Amsterdam Centraal'),('To','Brussels Midi'),('Date','May 18, 2030'),('Time','09:30')), 'generic copy'),
    'flight-en': _Format('Авиабилет', 'tickets', 'airfrance.fr', 'Your flight ticket',
        (('Route','LHR - JFK'),('Departure','18 May 2030 10:00')), 'generic copy'),
    'hotel-en': _Format('Бронь отеля', 'booking', 'hilton.com', 'Reservation confirmed',
        (('Hotel','City Inn'),('City','Paris'),('Check-in','18 May 2030'),('Check-out','20 May 2030')), 'generic copy'),
    'ride-ru': _Format('Завершённая аренда автомобиля', 'notice', 'citydrive.ru', 'Аренда завершена',
        (('Транспорт','Автомобиль'),('Пробег','12 км'),('Длительность аренды','15 мин')), 'generic'),
    'newsletter-ru': _Format('Два выпуска рассылки', 'digest', 'digest.example', 'Дайджест недели', ()),
}
_OPTIONS = {
    'generic':'отправитель вне справочника', 'paid':'подтверждена оплата',
    'separate':'чек пришёл отдельно', 'reverse':'обратный порядок полей',
    'stack':'подпись и значение на разных строках', 'table':'поля в HTML-таблице',
    'copy':'второе письмо с копией документа', 'cancel':'затем пришла отмена',
    'failed':'отказ в оплате', 'refund':'затем пришёл возврат', 'promo':'предложение купить билет',
}
_LAYOUT = ('reverse','stack','table')
_BAD = 'Недопустимое сочетание. Список вариантов доступен по --contribute.'
_UNSAFE = re.compile(r'@|https?:|www\.|file:|[/\\]|[\x00-\x09\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]'
                     r'|[a-z0-9_-]{30,}|\d{9,}|(?:token|secret|password|bearer|oauth|пароль|паспорт|телефон)\b',re.I)


def _options(form):
    return (*form.options.split(), *(_LAYOUT if form.fields else ()))


def _select(code):
    if type(code) is not str or len(code)>96:
        raise ValueError(_BAD)
    name,*flags=code.split('+')
    form=_CASES.get(name)
    if not form or not set(flags)<=set(_options(form)) or len(set(flags))!=len(flags):
        raise ValueError(_BAD)
    if (('stack' in flags and 'table' in flags)
        or ('separate' in flags and 'paid' not in flags)
        or ('promo' in flags and len(flags)>1)
        or ('failed' in flags and 'refund' in flags)):
        raise ValueError(_BAD)
    # Обратная сборка исключает произвольный порядок, повторы и скрытые данные в коде.
    return '+'.join([name,*(f for f in _OPTIONS if f in flags)]),form


def _layout(fields,flags):
    if 'reverse' in flags:
        fields=fields[::-1]
    if 'table' in flags:
        return '<table>'+''.join(f'<tr><td>{k}:</td><td>{v}</td></tr>' for k,v in fields)+'</table>'
    separator=':\n' if 'stack' in flags else ': '
    return '\n'.join(k+separator+v for k,v in fields)


def _examples(code,form):
    name,*flags=code.split('+')
    ru=name.endswith('-ru')
    fields=form.fields
    subject=form.subject
    charge=('Оплачено','1200 ₽') if ru else ('Amount paid','EUR 25.00')
    if 'promo' in flags:
        subject='Купите билеты в музей со скидкой' if ru else 'Buy museum tickets now'
        fields=(('Цена от','1200 ₽') if ru else ('Prices from','EUR 25.00'),)
    if 'failed' in flags:
        fields=fields[:1]+((('Ошибка оплаты','1200 ₽') if ru else ('Payment failed','EUR 25.00')),)
    if 'paid' in flags and 'separate' not in flags:
        fields=(*fields,charge)
    result=[(form.role,subject,_layout(fields,flags))]
    if 'copy' in flags:
        result.append(result[0])
    if 'separate' in flags:
        result.append(('receipts','Кассовый чек' if ru else 'Receipt',_layout((fields[-1],charge),flags)))
    if 'cancel' in flags:
        closing={'admission-ru':'Заказ № DX401 отменён','admission-en':'Order DX401 cancelled',
                 'order-ru':'Заказ № 12345678 отменён','renewal-ru':'Подписка отменена',
                 'renewal-en':'Your subscription was cancelled'}
        result.append((form.role,closing[name],''))
    if 'refund' in flags:
        result.append((form.role,'Возврат выполнен' if ru else 'Refund issued',
                       'Номер заказа: DX401. Возвращено 1200 ₽' if ru else 'Order number: DX401. Amount refunded EUR 25.00'))
    if name=='newsletter-ru':
        result.append((form.role,'Дайджест недели. Выпуск 2',''))
    return result


def _expected(code):
    name,*flags=code.split('+')
    expected={'payments':[]}
    amount=(120000,'RUB') if name.endswith('-ru') else (2500,'EUR')
    if ('paid' in flags or name.startswith('receipt-')) and 'failed' not in flags:
        expected['payments']=[amount]
        if 'refund' in flags:
            expected['payments'].insert(0,(-amount[0],amount[1]))
    if name.startswith('admission-'):
        expected['events']=[] if 'cancel' in flags or 'promo' in flags else [('culture','2030-05-18','Выставки')]
        if 'paid' in flags and 'cancel' not in flags:
            expected['linked']=True
    if name.startswith('renewal-'):
        expected['plans']=[('cancelled','')] if 'cancel' in flags else [('active','2030-06-04')]
    if name in ('train-en','flight-en','hotel-en'):
        expected['events']=[(name.split('-')[0],'2030-05-18','')]
    if name=='order-ru':
        expected['orders']=int('cancel' not in flags)
    if name=='ride-ru':
        expected['rides']=[('car',15)]
    if name=='newsletter-ru':
        expected['issues']=[2]
    return expected


def replay(case: str) -> dict:
    """Прогнать только заново созданные примеры через отбор и локальный анализатор."""
    from . import insights, mailbox
    code,form=_select(case)
    domain='fixture.example' if 'generic' in code.split('+') else form.domain
    examples=_examples(code,form)
    rows=[dict(id=str(10001+i),sender=role+'@'+domain,date=f'2030-05-0{4+i}',
               subject=subject,text='',is_read=True) for i,(role,subject,_) in enumerate(examples)]
    for row in mailbox.shortlist(rows,len(rows)):
        row['text']=examples[int(row['id'])-10001][2]
    data=insights.decorate(mailbox.detailed(rows,'2030-05-12',{}),rows)
    events=[e for e in data['events'] if e['status'] in ('planned','changed')]
    paid=[o for o in data['operations'] if o['status']=='confirmed']
    facts={
        'events':sorted((e['kind'],e['date'],e.get('show_kind','')) for e in events),
        'payments':sorted((o['amount'],o['currency']) for o in paid),
        'linked':len(events)==len(paid)==1 and paid[0]['event']==events[0]['id'],
        'plans':sorted((p['status'],p['next_date']) for p in data['subscriptions']),
        'orders':data['order_count'],
        'rides':sorted((r['mode'],r['minutes']) for r in data.get('cityRides',[])),
        'issues':sorted(r['count'] for r in data['lists']),
    }
    return {k:facts[k] for k in _expected(code)}


def _catalog():
    lines=['Выберите тип письма и добавьте варианты через «+». Например, admission-en+paid+copy.',
           'Отдельный чек требует +paid. Выберите один из +stack и +table. У +promo нет дополнений.',
           'При отказе в оплате возврат невозможен. Ничего не отправляется.','']
    for name,form in _CASES.items():
        lines.append(' · '.join((name,form.title,*('+'+f for f in _options(form)))))
    lines.append('')
    lines.extend('+'+flag+' — '+description for flag,description in _OPTIONS.items())
    return '\n'.join(lines)


def render(case: str='list') -> str:
    """Вернуть только канонический текст. Возможные результаты анализа ограничены двумя фразами."""
    if type(case) is str and case=='list':
        return _catalog()
    code,form=_select(case)
    expected=_expected(code)
    try:
        matched=replay(code)==expected
    except Exception:
        raise ValueError('Не удалось проверить учебный пример.') from None
    status=('Проверка уже проходит. Вклад с таким примером обычно не нужен.' if matched else
            'Результат отличается от ожидаемого. Перед предложением проверьте ожидания и причину расхождения.')
    lines=['# '+form.title,'','Учебный пример. Все значения вымышлены.',
           'Воспроизведение — `--contribute '+code+'`.','',status,'']
    for i,(_,subject,body) in enumerate(_examples(code,form),1):
        lines.extend([f'### Письмо {i}', '', '```text',subject,body,'```',''])
    lines.extend(['### Проверка', '', 'Суммы указаны в сотых долях валюты.', '',
                  '```python','import unittest','from mail_lens.contribute import replay','','',
                  'class TestTemplate(unittest.TestCase):',
                  '    def test_document(self):',
                  '        self.assertEqual(replay('+repr(code)+'), '+repr(expected)+')',
                  '```','','Черновик готов. Ничего не отправлено.'])
    result='\n'.join(lines)
    # Единственная разрешённая разметка — синтетическая таблица внутри блока примера.
    plain=re.sub(r'</?(?:table|tr|td)>','',result)
    if _UNSAFE.search(plain) or len(result)>5000:
        raise ValueError('Не удалось проверить учебный пример.')
    return result


def verify(case: str, proposal: str) -> bool:
    """Отказ при любом отличии, даже если добавленное поле похоже на безобидное."""
    if type(proposal) is not str or len(proposal)>5000 or type(case) is not str or case=='list':
        return False
    try:
        return proposal==render(case)
    except ValueError:
        return False
