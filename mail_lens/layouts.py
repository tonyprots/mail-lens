"""Восстанавливаем пары полей одной строки после превращения таблицы в текст."""
from functools import lru_cache
import re

from .finance import taxi


_LABELS={
    'duration':r'длительность(?: поездки| аренды)?|продолжительность(?: поездки| аренды)?|'
               r'время (?:в пути|в поездке|аренды)|(?:(?:trip|ride|rental) )?duration',
    'distance':r'расстояние(?: поездки)?|дистанция|пробег|длина маршрута|(?:(?:trip|ride) )?distance',
    'order':r'номер заказа|заказ №|order (?:number|id|no\.?)',
    'receipt':r'номер чека|чек №|receipt (?:number|id|no\.?)',
    'status':r'статус(?: заказа)?|(?:order )?status',
    'amount':r'итого|оплачено|списано|стоимость (?:поездки|аренды)|'
             r'amount (?:paid|charged)|you paid|(?:(?:trip|ride|rental) )?total',
}
_LABEL=re.compile('|'.join(f'(?P<{name}>{rx})' for name,rx in _LABELS.items()),re.I)
_CODE=r'[№#]? *(?:[a-zа-я]{1,3}-?)?\d{5,20}(?:-\d{1,8})?'
_MINUTES=r' *(?:мин(?:ут(?:а|ы|у)?)?|min(?:ute)?s?)\.?'
_HOURS=r'\d{1,2} *(?:ч(?:ас(?:а|ов)?)?|h(?:ours?)?)\.?'
_PRICE=r'(?:\d{1,3}(?:[ \u00a0\u202f]\d{3}){1,2}|\d{1,9})(?:[,.]\d{1,2})?'
# Выражения и примеры заданы в программе. В ключ правила попадают только типы.
_CELLS={
    'duration':(rf'(?:{_HOURS}(?: *[0-5]?\d{_MINUTES})?|\d{{1,3}}{_MINUTES}|\d{{1,2}}:[0-5]\d(?::[0-5]\d)?)','14 мин'),
    'distance':(r'\d{1,4}(?:[.,]\d{1,3})? *(?:км|km|м|m|mi|miles?)','7,4 км'),
    'order':(_CODE,'AB45678'),
    'receipt':(_CODE,'178914'),
    'status':(r'принят|доставлен|подтвержд[её]н|оформлен|отправлен|confirmed|shipped|delivered','Оформлен'),
    'amount':(rf'(?:{_PRICE} *(?:[₽€$£]|руб\.?|rub|eur|usd|gbp)|(?:[€$£]|eur|usd|gbp) *{_PRICE})','1200 ₽'),
}
_STOP=re.compile(r'\b(?:ожидани|время подачи|до подачи|ориентировоч|пример|предварительн|отмен|возврат|'
                 r'отказ|не оплачен|ошибка оплаты|не доставлен|ожидает оплаты|скидк|бесплатн|подарок|'
                 r'waiting|pickup|estimated|example|cancel|refund|declined|pending|unpaid|failed|not paid|free\b)',re.I)
_OTHER_RIDE=re.compile(r'\d *(?:ч|час\w*|мин\w*|км|km|м|m|mi|miles?|hours?|h|min\w*)\b|'
                       r'\b(?:длительность|расстояние|пробег|дистанция|время в пути|duration|distance)\b',re.I)
_OTHER_PRICE=re.compile(r'[₽€$£]|\b(?:руб|rub|usd|eur|gbp)\b',re.I)
_RIDE_FOOTER=re.compile(r' *(?:скидка на следующую поездку|условия возврата|refund policy|'
                        r'discount on your next ride)[.! ]*',re.I)


@lru_cache(maxsize=64)
def _rule(fields,pipe):
    """Проверяем порядок столбцов на вымышленной строке один раз для каждой формы."""
    if len(set(fields))!=len(fields):
        return None
    names=set(fields)
    if names-{'amount'} not in ({'duration','distance'},{'order','status'},{'order'},{'receipt'}):
        return None
    separator=r' *\| *' if pipe else r' +'
    row=re.compile(separator.join(f'({_CELLS[k][0]})' for k in fields),re.I)
    example=tuple(_CELLS[k][1] for k in fields)
    join=(' | ' if pipe else ' ').join
    probe=row.fullmatch(join(example))
    if not probe or probe.groups()!=example or row.fullmatch(join(example[::-1])):
        return None
    return row


def _pairs(head,values):
    """HTML уже очищен. Между ячейками могли остаться только пробелы."""
    if not 2<=len(head)<=140 or len(values)>180:
        return None
    pipe='|' in head
    if pipe!=('|' in values):
        return None
    header=' '.join(head.split())
    cells=' '.join(values.split())
    if pipe:
        if (header.startswith('|'),header.endswith('|'))!=(cells.startswith('|'),cells.endswith('|')):
            return None
        header=header.removeprefix('|').removesuffix('|').strip()
        cells=cells.removeprefix('|').removesuffix('|').strip()
    fields=[]
    labels=[]
    while header:
        match=_LABEL.match(header)
        if not match or len(fields)==3:
            return None
        fields.append(match.lastgroup)
        labels.append(match[0])
        header=header[match.end():].removeprefix(':')
        if header:
            separator=re.match(r' *\| *' if pipe else r' +',header)
            if not separator:return None
            header=header[separator.end():]
            if not header:return None
    if len(fields)<2:return None
    rule=_rule(tuple(fields),pipe)
    parsed=rule.fullmatch(cells) if rule else None
    if not parsed:return None
    return fields,' | '.join(f'{name}: {value}' for name,value in zip(labels,parsed.groups()))


def recover(text: str, kind: str) -> str:
    """Не додумываем пропущенные ячейки и не смешиваем несколько строк документа."""
    if kind not in ('money','trips','subs','film') or '\n' not in text:return text
    lines=text.splitlines(keepends=True)
    for i in range(len(lines)-1):
        result=_pairs(lines[i],lines[i+1])
        if not result:continue
        fields,replacement=result
        tail=lines[i+2:]
        if 'duration' in fields:
            # В конце отчёта бывают ссылки на справку. Сохраняем их в тексте.
            tail=[line for line in tail if not _RIDE_FOOTER.fullmatch(line.strip())]
        rest=''.join(lines[:i]+tail)
        if _STOP.search(rest) or taxi._PROMO.search(rest.casefold()):return text
        if 'duration' in fields and (_OTHER_RIDE.search(rest) or taxi._MIN_SEC.search(rest)):return text
        if 'amount' in fields and _OTHER_PRICE.search(rest):return text
        if ('order' in fields or 'receipt' in fields) and re.search(r'\d{5}',rest):return text
        ending=lines[i+1][len(lines[i+1].rstrip('\r\n')):]
        lines[i:i+2]=[replacement+ending]
        return ''.join(lines)
    return text
