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

from . import health
from .intake import text_only

_MAX_FILES = 4
_MAX_CHARS = 120_000
_MAX_BYTES = 3_000_000
_MAX_OUTPUT = 500_000
_HOST = 'webattach.mail.yandex.net'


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


def _download(file):
    """Только служебная ссылка MCP. У этого соединения нет токена, кук и переадресаций."""
    from .yandex import _mail_tls_context, _set_timeout, TemporaryError
    link = file.get('download_link')
    if not isinstance(link, dict) or link.get('method') != 'GET' or link.get('templated'):
        return b''
    url = link.get('href')
    size = file.get('size')
    if not isinstance(url, str) or not re.fullmatch(r'[\x21-\x7e]{1,8192}', url):
        return b''
    if not isinstance(size, (int, str)) or not re.fullmatch('[0-9]{1,7}', str(size)):
        return b''
    expected = int(size)
    if not 0 < expected <= _MAX_BYTES or not _pdftotext():
        return b''
    try:
        parts = urlsplit(url)
        if (parts.scheme != 'https' or parts.netloc != _HOST or not parts.query
                or not parts.path.startswith('/') or parts.path.startswith('//')
                or '#' in url or '\\' in url):
            return b''
        deadline = time.monotonic() + 15
        client = HTTPSConnection(_HOST, timeout=8, context=_mail_tls_context())
        try:
            client.request('GET', parts.path + '?' + parts.query, headers={'Accept': 'application/pdf'})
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


def _contents(file, mime):
    text = file.get('extracted_text') or file.get('text')
    if isinstance(text, str) and text.strip():
        return text
    encoded = file.get('content_base64')
    if isinstance(encoded, str) and len(encoded) <= _MAX_BYTES * 4 // 3:
        try:
            return _document(base64.b64decode(encoded, validate=True), mime)
        except ValueError:
            return ''
    if mime == 'application/pdf':
        return _document(_download(file), mime)
    return ''


def _files(raw, mid, *, require_read):
    from .yandex import _key, _single_item, _was_read
    if not isinstance(raw, dict):
        return []
    msg = _single_item(raw, mid)
    layers = [raw, msg] if msg is not raw else [msg]
    for key in ('metadata', 'message'):
        if isinstance(msg.get(key), dict):
            nested = msg[key]
            layers.append(nested)
            value = _single_item(nested, mid)
            if value is not nested:
                layers.append(value)
    confirmed = False
    files = []
    for layer in layers:
        flags = {k: v for k, v in layer.items()
                 if isinstance(k, str) and _key(k) not in ('message', 'metadata')}
        if not _was_read(flags, missing=True):
            return None
        confirmed |= _was_read(flags)
        if isinstance(layer.get('attachments'), list):
            files.extend(layer['attachments'])
    return files if confirmed or not require_read else None


def attach_available(item, raw, *, api=None):
    """Вызывается только при полном чтении писем с билетами и бронями."""
    from .yandex import _GET
    if (item.get('is_read') is not True or item.get('sent') or item.get('medical')
            or health.is_health(item)):
        return
    files = _files(raw, item['id'], require_read=False)
    if files == [] and item.get('attachment') and _GET in (getattr(api, '_tools', None) or {}):
        if callable(getattr(api, 'pause', None)):
            api.pause(.65)
        meta = api._call(_GET, api._schema(_GET).arguments(message=item['id']))
        files = _files(meta, item['id'], require_read=True)
    values = []
    for file in files or ():
        if not isinstance(file, dict) or len(values) >= _MAX_FILES:
            continue
        mime = str(file.get('content_type', '')).partition(';')[0].strip().lower()
        if mime == 'application/octet-stream' and str(file.get('file_name', '')).lower().endswith('.pdf'):
            mime = 'application/pdf'
        elif mime not in ('text/plain', 'application/pdf'):
            continue
        values.append(_contents(file, mime))
    if texts := checked_texts(values):
        item['_attachment_texts'] = texts
        item.pop('_attachment_missing', None)
    if (item.get('attachment') and not files) or any(not v for v in values):
        item['_attachment_missing'] = True
