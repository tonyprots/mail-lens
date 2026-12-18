"""Тексты приложенных билетов. Ссылки и имена из письма не открываем."""
from __future__ import annotations

import base64
from http.client import HTTPException, HTTPSConnection
import os
from pathlib import Path
import re
import subprocess
from threading import Thread, Timer
import time
from urllib.parse import urlsplit

from . import health, unread
from .intake import text_only

_MAX_FILES = 4
_MAX_CHARS = 120_000
_MAX_BYTES = 3_000_000
_MAX_OUTPUT = 500_000
_HOST = 'webattach.mail.yandex.net'
_NO_SOURCE = '_attachment_no_source'
_NO_READER = '_attachment_no_reader'
_UNAVAILABLE = '_attachment_unavailable'


def _pdftotext():
    # Не ищем исполняемый файл рядом с загруженным письмом или в текущей папке.
    paths = (r'C:\Program Files\poppler\Library\bin\pdftotext.exe',
             r'C:\Program Files\poppler\bin\pdftotext.exe') if os.name == 'nt' else (
        '/usr/bin/pdftotext', '/opt/homebrew/bin/pdftotext', '/usr/local/bin/pdftotext')
    return next((p for p in paths if Path(p).is_file() and os.access(p, os.X_OK)), None)


def _extract_pdf(data):
    tool = _pdftotext()
    if not tool:
        return ''
    env = {'LANG': 'C'}
    if os.name == 'nt':
        env['SystemRoot'] = os.environ.get('SystemRoot', r'C:\Windows')
    command = [tool, '-layout', '-f', '1', '-l', '4', '-nopgbrk', '-enc', 'UTF-8', '-', '-']
    with subprocess.Popen(command, env=env, cwd=Path(tool).parent, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as reader:
        def send():
            try:
                with reader.stdin:
                    reader.stdin.write(data)
            except OSError:
                pass

        # Ограничиваем и время, и объём вывода до декодирования. На диск PDF не пишем.
        timer = Timer(5, reader.kill)
        sender = Thread(target=send)
        timer.start()
        sender.start()
        try:
            output = reader.stdout.read(_MAX_OUTPUT + 1)
            if len(output) > _MAX_OUTPUT or reader.wait():
                return ''
            return output.decode('utf-8', 'replace')
        finally:
            if reader.poll() is None:
                reader.kill()
            timer.cancel()
            sender.join()


def _document(data, mime):
    if not data or len(data) > _MAX_BYTES:
        return ''
    if mime == 'text/plain':
        return data.decode('utf-8-sig', 'replace')
    if mime == 'application/pdf' and data.startswith(b'%PDF-'):
        try:
            return _extract_pdf(data)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return ''


def checked_texts(values):
    """В том числе для данных из временной копии. Внешний JSON сюда не попадает."""
    if not isinstance(values, (tuple, list)) or len(values) > _MAX_FILES:
        return ()
    result = []
    remaining = _MAX_CHARS
    for value in values:
        if not isinstance(value, str) or not 0 < len(value) <= remaining:
            continue
        text = text_only(value)
        if text and text not in result and not health.is_health({'text': text}):
            result.append(text)
            remaining -= len(text)
    return tuple(result)


def attach_local(row, message):
    if health.is_health(row):
        return
    from .mailbox import category
    if category(row) not in ('trips', 'film'):
        return
    values = []
    for part in message.iter_attachments():
        if len(values) == _MAX_FILES:
            break
        mime = part.get_content_type()
        if mime not in ('text/plain', 'application/pdf'):
            continue
        values.append(_document(part.get_payload(decode=True), mime))
    if texts := checked_texts(values):
        row['_attachment_texts'] = texts


def _pdf_request(file):
    """Проверяем ссылку и размер до выбора между описаниями одного файла."""
    link = file.get('download_link')
    if not isinstance(link, dict) or link.get('method') != 'GET' or link.get('templated'):
        return None
    url = link.get('href')
    size = file.get('size')
    if not isinstance(url, str) or not re.fullmatch(r'[\x21-\x7e]{1,8192}', url):
        return None
    if not isinstance(size, (int, str)) or not re.fullmatch('[0-9]{1,7}', str(size)):
        return None
    expected = int(size)
    if not 0 < expected <= _MAX_BYTES:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if (parts.scheme != 'https' or parts.netloc != _HOST or not parts.query
            or not parts.path.startswith('/') or parts.path.startswith('//')
            or '#' in url or '\\' in url):
        return None
    return parts.path + '?' + parts.query, expected


def _download(file):
    """Только служебная ссылка MCP. У этого соединения нет токена, кук и переадресаций."""
    from .yandex import _mail_tls_context, _set_timeout, TemporaryError
    request = _pdf_request(file)
    if not request:
        return b''
    if not _pdftotext():
        return None
    path, expected = request
    try:
        deadline = time.monotonic() + 15
        client = HTTPSConnection(_HOST, timeout=8, context=_mail_tls_context())
        try:
            client.request('GET', path, headers={'Accept': 'application/pdf'})
            sock = client.sock
            _set_timeout(sock, deadline)
            response = client.getresponse()
            if response.status != 200 or response.getheader('Content-Encoding') not in (None, 'identity'):
                return b''
            if response.length is not None and response.length != expected:
                return b''
            data = bytearray()
            while not response.isclosed() and len(data) <= expected:
                _set_timeout(sock, deadline)
                chunk = response.read1(min(65536, expected + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
            return bytes(data) if len(data) == expected else b''
        finally:
            client.close()
    except (OSError, ValueError, HTTPException, TemporaryError):
        return b''


def _ready_text(file):
    for key in ('extracted_text', 'text'):
        text = file.get(key)
        if isinstance(text, str) and text.strip():
            return text
    return ''


def _contents(file, mime):
    if text := _ready_text(file):
        return text, None
    encoded = file.get('content_base64')
    if isinstance(encoded, str) and 0 < len(encoded) <= _MAX_BYTES * 4 // 3:
        try:
            data = base64.b64decode(encoded, validate=True)
        except ValueError:
            return '', _UNAVAILABLE
        if mime == 'application/pdf' and data.startswith(b'%PDF-') and not _pdftotext():
            return '', _NO_READER
    elif mime == 'application/pdf' and file.get('download_link'):
        data = _download(file)
        if data is None:
            return '', _NO_READER
    else:
        return '', _UNAVAILABLE if encoded or file.get('download_link') else _NO_SOURCE
    text = _document(data, mime)
    return text, None if text.strip() else _UNAVAILABLE


def _files(raw, mid, *, require_read, guarded=False):
    from .yandex import _has_attachment, _key, _single_item, _was_read
    if not isinstance(raw, dict):
        return None if require_read else ([], False)
    if guarded and not unread.confirmed(raw,mid,require_status=require_read):
        return None
    msg = _single_item(raw, mid)
    layers = [raw, msg] if msg is not raw else [msg]
    for key in ('metadata', 'message'):
        if isinstance(msg.get(key), dict):
            nested = msg[key]
            layers.append(nested)
            value = _single_item(nested, mid)
            if value is not nested:
                layers.append(value)
    confirmed = has_files = False
    files = []
    for layer in layers:
        flags = {k: v for k, v in layer.items()
                 if isinstance(k, str) and _key(k) not in ('message', 'metadata')}
        if not guarded and not _was_read(flags, missing=True):
            return None
        confirmed |= _was_read(flags)
        has_files |= _has_attachment(flags)
        if isinstance(layer.get('attachments'), list):
            files.extend(layer['attachments'])
    return (files, has_files) if guarded or confirmed or not require_read else None


def _documents(files):
    for file in files or ():
        if not isinstance(file, dict):
            continue
        mime = str(file.get('content_type', '')).partition(';')[0].strip().lower()
        if mime == 'application/octet-stream' and str(file.get('file_name', '')).lower().endswith('.pdf'):
            mime = 'application/pdf'
        if mime in ('text/plain', 'application/pdf'):
            yield file, mime


def _source_priority(file, mime):
    if _ready_text(file):
        return 3
    encoded = file.get('content_base64')
    if isinstance(encoded, str) and 0 < len(encoded) <= _MAX_BYTES * 4 // 3:
        return 2
    return 1 if mime == 'application/pdf' and _pdf_request(file) else 0


def _preferred(documents):
    """Два описания части письма могут отличаться. Готовый текст предпочтительнее загрузки."""
    parts = {}
    complete = set()
    for file, mime in documents:
        rank = _source_priority(file, mime)
        name, hid = file.get('file_name'), file.get('hid')
        if rank and isinstance(name, str) and name:
            complete.add((name, mime))
        if isinstance(hid, str) and hid:
            key = (hid, mime)
            if key not in parts or rank >= parts[key][0]:
                parts[key] = rank, file
    for file, mime in documents:
        name, hid = file.get('file_name'), file.get('hid')
        if isinstance(hid, str) and hid:
            if file is not parts[hid, mime][1]:
                continue
        # Без идентификатора пропускаем только пустое описание. У нескольких
        # самостоятельных билетов может оказаться одинаковое имя файла.
        elif isinstance(name, str) and (name, mime) in complete and not _source_priority(file, mime):
            continue
        yield file, mime


def attach_available(item, raw, *, api=None, meta=None):
    """Вызывается только при полном чтении писем с билетами и бронями."""
    from .yandex import _GET, TemporaryError
    if (not unread.usable(item) or item.get('sent') or item.get('medical')
            or health.is_health(item)):
        return
    guarded = item.get('is_read') is False
    initial = _files(raw, item['id'], require_read=False, guarded=guarded)
    if initial is None:
        return
    files, has_files = initial
    listed = item.get('attachment') or item.get('_attachment_missing')
    documents = list(_documents(files))
    # Счётчик или неполное описание документа иногда есть только в ответе с текстом.
    missing = ((listed and not documents) or (has_files and not files)
               or any(not _source_priority(file, mime) for file, mime in documents))
    reasons = set()
    if (meta is None and missing
            and _GET in (getattr(api, '_tools', None) or {})):
        try:
            meta = api._call(_GET, api._schema(_GET).arguments(message=item['id']))
        except TemporaryError:
            # После повторов используем документы из уже проверенного ответа.
            # Проверка статуса непрочитанных выполняется отдельно, в unread.fetch.
            reasons.add('_attachment_connection_skipped')
    if meta is not None:
        extra = _files(meta, item['id'], require_read=True, guarded=guarded)
        if extra is None:
            return
        # В списке писем может не быть счётчика вложений, а в теле — только
        # название файла. Учитываем и подтверждённые метаданные того же письма.
        extra_files, extra_expected = extra
        documents.extend(_documents(extra_files))
        files = files or extra_files
        has_files |= extra_expected
    values = []
    used = []
    for file, mime in _preferred(documents):
        if len(used) >= _MAX_FILES:
            break
        if file in used:
            continue
        used.append(file)
        value, reason = _contents(file, mime)
        if reason:
            reasons.add(reason)
        values.append(value)
    if texts := checked_texts(values):
        existing = tuple(item.get('_attachment_texts', ()))
        merged = tuple(dict.fromkeys(existing + texts))[:_MAX_FILES]
        item['_attachment_texts'] = checked_texts(merged)
    if (listed or has_files) and not files and not item.get('_attachment_texts') and not reasons:
        reasons.add(_NO_SOURCE)
    for flag in (_NO_SOURCE, _NO_READER, _UNAVAILABLE, '_attachment_missing', '_attachment_connection_skipped'):
        item.pop(flag, None)
    if reasons:
        item['_attachment_missing'] = True
        for reason in reasons:
            item[reason] = True
