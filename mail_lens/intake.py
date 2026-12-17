"""Чтение локальных писем. Текст письма — вход анализатора, никогда не разметка страницы."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from itertools import islice


class InputError(ValueError):
    """Сообщение без фрагментов пользовательских данных."""


class _VisibleText(HTMLParser):
    skip = {'head', 'script', 'style', 'svg', 'iframe', 'object', 'template', 'noscript'}
    breaks = {'p', 'div', 'br', 'tr', 'hr', 'li', 'h1', 'h2', 'h3', 'h4', 'section', 'table'}

    def __init__(self):
        super().__init__()
        self.blocked = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.skip:
            self.blocked += 1
        if not self.blocked:
            if tag in self.breaks:
                self.parts.append('\n')
            elif tag in ('td', 'th'):
                self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in self.skip and self.blocked:
            self.blocked -= 1
        if not self.blocked and tag in self.breaks:
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.blocked:
            self.parts.append(data)


def text_only(value: str) -> str:
    sample = value[:120_000]
    if re.search(r'<(?:!doctype|/?[a-z][\w:-]*[\s/>])', sample, re.I):
        parser = _VisibleText()
        parser.feed(sample)
        parser.close()
        sample = ''.join(parser.parts)
    return '\n'.join(' '.join(s.split()) for s in sample.splitlines() if s.strip())[:48_000]


def key(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:24]


def normalize(row: dict) -> dict:
    if not isinstance(row, dict):
        raise InputError('В файле JSON укажите каждое письмо отдельным объектом.')
    data = {}
    for field in ('id', 'sender', 'subject', 'date', 'text'):
        val = row.get(field, '')
        if not isinstance(val, str):
            raise InputError('Проверьте текстовые поля записи.')
        data[field] = val.strip()
    data['date'] = date.fromisoformat(data['date'][:10]).isoformat()
    data['sender'] = ' '.join(data['sender'].split())[:250]
    data['subject'] = ' '.join(data['subject'].split())[:480]
    from . import ozon
    from .finance.receipts import capture_fiscal, FiscalQR
    raw = data['text']
    data['text'] = text_only(raw)
    if '_attachment_texts' in row:
        from .attachments import checked_texts
        if texts := checked_texts(row['_attachment_texts']):
            data['_attachment_texts'] = texts
    checks = row.get('_fiscal_qr')
    if isinstance(checks, frozenset) and checks and all(isinstance(c, FiscalQR) for c in checks):
        data['_fiscal_qr'] = checks
    capture_fiscal(data, raw)
    if '_air_segments' in row:
        data['_air_segments']=row['_air_segments']
    if isinstance(row.get('_schema_org'), tuple):
        data['_schema_org'] = row['_schema_org']
    if '<' in raw[:120_000] and '_schema_org' not in data:
        from .life.air import capture
        capture(data,raw)
    if ozon.has_links(raw):
        source = {**row, **data}
        data['text'] = ozon.capture(source, data['text'], raw)
        if 'ozon_ref' in source:
            data['ozon_ref'] = source['ozon_ref']
        elif 'ozon_order' in source:
            data['ozon_order'] = source['ozon_order']
    elif ozon.valid_ref(row.get('ozon_ref')) and ozon.candidate(row):
        data['ozon_ref'] = row['ozon_ref'].copy()
    elif ozon.valid_order(row.get('ozon_order')) and ozon.dispatch_status(row):
        data['ozon_order'] = row['ozon_order']
    if not data['sender'] or not (data['subject'] or data['text'] or data.get('_air_segments') or data.get('_schema_org')):
        raise InputError('Укажите отправителя и хотя бы одно из двух полей — тему или текст письма.')
    _ozon_id(data)
    _schema_id(data)
    if not data['id'] and data.get('_fiscal_qr'):
        data['id'] = _local_id(data)
    data['id'] = key('mail', data['id']) if data['id'] else key('content', data['sender'], data['date'],
                                                               data['subject'], data['text'])
    return data


def _local_id(row):
    """Один ключ во всех разделах для импортированного письма без Message-ID."""
    parts = [row.get(k, '').strip() for k in ('sender', 'date', 'subject', 'text')]
    if row.get('_attachment_texts'):
        parts.extend(key('attachment', text) for text in row['_attachment_texts'])
    # У писем без Message-ID текст кнопки часто один и тот же, чеки разные.
    if row.get('_fiscal_qr'):
        return key('receipt', *parts, *sorted(key(c.fn, c.fd, c.fp) for c in row['_fiscal_qr']))
    return key('content', *parts)


def eml(data: bytes, *, batch=False):
    try:
        return _parse_eml(data, batch=batch)
    except InputError:
        raise
    except Exception:
        raise InputError('Не удалось прочитать письмо. Проверьте дату и формат EML.') from None


def _content(part):
    if part is None:
        return ''
    try:
        return part.get_content()
    except (LookupError, UnicodeError):
        return (part.get_payload(decode=True) or b'').decode('utf-8', 'replace')


def _ozon_id(row):
    if row.get('id'):
        return
    if row.get('ozon_ref'):
        row['id'] = key('ozon-email', row['ozon_ref']['receipt'])
    elif row.get('ozon_order'):
        row['id'] = key('ozon-notice', row['ozon_order'], row.get('subject'), row.get('date'), row['text'])


def _schema_id(row):
    if (not row.get('id') and row.get('_schema_org') and not row.get('_fiscal_qr')
            and all(isinstance(row.get(k, ''), str) for k in ('sender', 'date', 'subject', 'text'))):
        row['id'] = key('schema', row['sender'], row.get('date', ''), row.get('subject', ''),
                        text_only(row.get('text', '')), *row['_schema_org'])


def _ozon_links(row, *alternatives):
    from .ozon import capture, has_links
    text = row.get('text', '')
    if not isinstance(text, str) or not has_links(text, *alternatives):
        return
    row['text'] = capture(row, text_only(text), text, *alternatives)
    _ozon_id(row)


def _parse_eml(data: bytes, *, batch=False):
    if len(data) > 4_000_000:
        raise InputError('Письмо больше 4 МБ. Выберите текстовую копию.')
    message = BytesParser(policy=policy.default).parsebytes(data)
    try:
        day = parsedate_to_datetime(str(message['date'])).date().isoformat()
    except (ValueError, TypeError, OverflowError):
        if not batch:
            raise InputError('Не удалось прочитать письмо. Проверьте дату и формат EML.') from None
        # Оставляем место в лимите и счётчике пропусков, без текста и служебных полей.
        return {}
    part = message.get_body(preferencelist=('plain', 'html'))
    text = _content(part)
    subject = str(message.get('subject', ''))
    if any(p.get_content_disposition() == 'attachment' for p in message.walk()):
        subject += ' [вложение]'
    row = dict(id=str(message.get('message-id', '')), subject=subject, sender=str(message.get('from', '')),
               date=day, text=text)
    if subject.endswith(' [вложение]'):
        from .attachments import attach_local
        attach_local(row, message)
    from .ozon import merchant
    from .finance.receipts import capture_fiscal
    html = message.get_body(preferencelist=('html',))
    alternative = _content(html) if html is not part else ''
    capture_fiscal(row, text, alternative)
    from .life import air
    air.capture(row, alternative or text)
    if merchant(row):
        _ozon_links(row, alternative)
    _schema_id(row)
    return row


def read_local(data: bytes, kind: str, *, batch=False) -> list[dict]:
    if len(data) > 16_000_000:
        raise InputError('Одна загрузка ограничена 16 МБ.')
    if kind == 'json':
        entries = json.loads(data.decode('utf-8-sig'))
        if isinstance(entries, dict):
            entries = entries.get('messages', [entries])
    elif kind == 'eml':
        entries = [eml(data, batch=batch)]
    elif kind == 'mbox':
        breaks = [m.start() for m in islice(re.finditer(br'(?m)^From \S+ [^\n]+\n', data), 5001)]
        if not breaks or len(breaks) > 5000:
            raise InputError('Проверьте формат MBOX и лимит 5000 писем.')
        entries = [eml(data[left:right], batch=batch or len(breaks)>1)
                   for left, right in zip(breaks, breaks[1:] + [len(data)])]
    else:
        raise InputError('Поддерживаются JSON, EML и MBOX.')
    if not isinstance(entries, list) or not 1 <= len(entries) <= 5000:
        raise InputError('Допустимо от 1 до 5000 писем.')
    if kind == 'json':
        from .ozon import merchant
        from .finance.receipts import capture_fiscal
        for row in entries:
            if not isinstance(row, dict):
                continue
            # Внешний файл не может передать готовую привязку, даже правильно оформленную.
            row.pop('ozon_ref', None)
            row.pop('ozon_order', None)
            row.pop('_fiscal_qr', None)
            if isinstance(row.get('sender'), str):
                capture_fiscal(row, row.get('text'), row.get('html'))
                if row.get('_fiscal_qr') and not row.get('text'):
                    row['text'] = row.get('html', '')
            row.pop('_air_segments',None)
            row.pop('_attachment_texts', None)
            row.pop('_schema_org', None)
            if isinstance(row.get('sender'), str):
                from .life import air
                air.capture(row, row.get('html'), row.get('text'))
            html = row.pop('html') if 'html' in row and merchant(row) else ''
            if isinstance(html, str) and html and not row.get('text'):
                row['text'] = html
                html = ''
            _ozon_links(row, html if isinstance(html, str) else '')
            _schema_id(row)
    for row in entries:
        if (row and isinstance(row, dict) and all(isinstance(row.get(k, ''), str)
                for k in ('id', 'sender', 'date', 'subject', 'text')) and not row.get('id', '').strip()):
            row['id'] = _local_id(row)
    return entries
