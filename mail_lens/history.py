"""Постраничный обзор одного ящика. Идём от свежих к старым письмам в каждой папке."""
from collections import defaultdict
from datetime import date

from .yandex import (_LIST, _FOLDERS, _field, _identifier, _page, _page_info, _metadata, _date,
                     _was_read, _safe_text, _validate, _has_attachment, YandexError)
from .health import is_health
from .unread import confirmed

IGNORED = {'trash','deleted','junk','spam','draft','drafts','outbox','отправляемые','черновики',
           'удаленные','удалённые','корзина','спам','исходящие','исходящие (отложенные)'}
SENT = {'sent','sent mail','sent items','отправленные'}
INBOX = {'inbox','входящие'}


def _count(value):
    return value if type(value) is int and value >= 0 else None


def inventory(api):
    info = api._call(_FOLDERS, api._schema(_FOLDERS).arguments())
    folders = _field(info, 'items', 'folders', default=info)
    _validate(isinstance(folders, list))
    result = {}
    exclude = set()
    descendants = defaultdict(set)
    pending = [(node, '') for node in folders]
    visited = set()
    while pending:
        f, enclosing = pending.pop()
        _validate(isinstance(f, dict))
        fid = _identifier(_field(f, 'folder_id', 'fid', 'id'))
        _validate(fid)
        parent = _identifier(_field(f, 'parent_id')) or enclosing
        # Один узел может прийти и в плоском списке, и внутри родителя.
        # Не теряем связь с исключённой веткой независимо от порядка обхода.
        for key in (enclosing, parent):
            if key:
                descendants[key].add(fid)
        if id(f) in visited:
            continue
        visited.add(id(f))
        names = {str(f.get(k, '')).strip().casefold() for k in ('name', 'symbol', 'type')}
        kind = 'sent' if names & SENT else 'inbox' if names & INBOX else 'other'
        if names & IGNORED:
            exclude.add(fid)
        total = _count(_field(f, 'messages_count'))
        unread = _count(_field(f, 'unread_messages_count'))
        if total is not None and unread is not None and unread > total:
            unread = None
        if fid in result:
            existing = result[fid]
            if existing['kind'] == 'other':
                existing['kind'] = kind
            existing['parent'] = existing['parent'] or parent
            for key, value in (('count', total), ('unread', unread)):
                if existing[key] is None:
                    existing[key] = value
        else:
            _validate(len(result) < 1000)
            result[fid] = dict(id=fid, kind=kind, count=total, unread=unread, parent=parent)
        children = _field(f, 'children', 'subfolders', 'folders', default=[])
        if isinstance(children, list):
            pending.extend((child, fid) for child in children)
    hidden = list(exclude)
    while hidden:
        for child in descendants[hidden.pop()]:
            if child not in exclude:
                exclude.add(child)
                hidden.append(child)
    return sorted([f for f in result.values() if f['id'] not in exclude and f['count'] != 0],
                  key=lambda f: ({'sent':0, 'inbox':2, 'other':1}[f['kind']], f['count'] or 0))


def totals(folders):
    def total(items, key):
        value = 0
        for folder in items:
            number = _count(folder.get(key))
            count = _count(folder.get('count'))
            if number is None or (key == 'unread' and count is not None and number > count):
                return None
            value += number
        return value
    incoming = [f for f in folders if f['kind'] != 'sent']
    sent = [f for f in folders if f['kind'] == 'sent']
    return dict(incoming=total(incoming, 'count'), outgoing=total(sent, 'count') if sent else None,
                unread=total(incoming, 'unread'), folders=len(folders))


class MissingContinuation(YandexError):
    """В папке остались письма, но нет надёжного перехода к следующей странице."""


class UnconfirmedRange(MissingContinuation):
    """Последняя страница диапазона заполнена, а число писем известно только для всей папки."""


def pages(api, folder, end, on_header=None, *, start='1997-01-01', resume=None, limit=100,
          require_end=False, window=None):
    """Окно запроса может быть уже всего периода. Даты в письмах и даты получения могут различаться."""
    schema=api._schema(_LIST)
    lower,upper=window or (start,end)
    size=min(limit,schema.spec('limit').get('maximum',100))
    state=resume or {}
    seen=set()
    processed=0
    while True:
        marker=tuple(state.items())
        if marker in seen:
            raise YandexError('Почта повторно прислала те же письма. Загрузка остановлена.')
        seen.add(marker)
        args=(schema.arguments(**state) if 'cursor' in state and not schema.required else
              schema.arguments(folder=folder['id'],start=lower,end=upper,limit=size,**state))
        result=api._call(_LIST,args)
        raw=_field(result,'messages','items','results',default=result)
        _validate(isinstance(raw,list) and len(raw)<=size)
        processed+=len(raw)
        state,unknown=_page(result,schema,state,len(raw),processed,size)
        if require_end and unknown and _page_info(result,processed)[1] is not True:
            if window:
                # Нет ни признака продолжения, ни явного конца. Проверим папку
                # целиком, не принимая счётчик всех лет за размер диапазона.
                raise UnconfirmedRange()
            if folder.get('count') is not None and processed>=folder['count']:
                unknown=False
        rows=[]
        for item in raw:
            row=_metadata(item)
            if folder['kind']=='sent':
                row['date']=_date(_field(item,'sent_at')) or row['date']
                row['subject']=row['sender']=''
            if not row['id'] or not row['date'] or not start<=row['date']<=end:
                continue
            # Неизвестный статус отличаем от «не прочитано». Если обёртка
            # и вложенные метаданные расходятся, текст не запрашиваем.
            if isinstance(item,dict) and type(item.get('is_read')) is bool:
                row['is_read']=(item['is_read'] and _was_read(item)
                                and confirmed(item, row['id'], read=True))
                if not row['is_read']:
                    row['_unread_candidate'] = confirmed(item, row['id'])
            row['sent']=folder['kind']=='sent'
            row['attachment']=_has_attachment(item)
            if on_header and not row['sent']:
                on_header(row,_field(item,'message','metadata',default=item))
            rows.append(row)
        yield rows, state, bool(unknown or len(raw)!=len(rows))
        if require_end and unknown:
            raise MissingContinuation()
        if not state or unknown:
            return


def first_in_folder(api, folder, end):
    """Вернуть день первого найденного письма или пустую строку при ненадёжной границе."""
    low = date(1997, 1, 1).toordinal()
    high = date.fromisoformat(end).toordinal()
    if high < low:
        return ''
    while low < high:
        pivot = (low + high) // 2
        rows, _, partial = next(pages(api, folder, date.fromordinal(pivot).isoformat(), limit=1))
        if rows:
            high = min(pivot, date.fromisoformat(rows[0]['date']).toordinal())
        elif partial:
            return ''
        else:
            low = pivot + 1
    if low != high:
        return ''
    candidate = date.fromordinal(low).isoformat()
    rows, _, _ = next(pages(api, folder, candidate, start=candidate, limit=1))
    return candidate if rows else ''

