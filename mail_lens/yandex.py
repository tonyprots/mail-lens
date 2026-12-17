"""Ограниченный клиент предварительной версии публичного MCP Яндекс Почты."""

from __future__ import annotations

import hmac
import http.client
import json
import re
import ssl
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from .health import is_health
from .intake import _VisibleText, text_only
from .newsletters import is_promo
from .ozon import capture

_HOST = "mcp.360.yandex.net"
_PATH = "/v1/mail/mcp"
_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
_FOLDERS = "mail.list_folders"
_LIST = "mail.list_messages_in_folder"
_SEARCH = "mail.search_messages"
_GET = "mail.get_message"
_READ = "mail.read_message"
_TOOLS = frozenset((_FOLDERS, _LIST, _SEARCH, _GET, _READ))
_MAX_RESPONSE = 2 * 1024 * 1024
_MAX_PAGES = 200
_MOSCOW = timezone(timedelta(hours=3))
_SCHEMA = "Неизвестный формат MCP Почты. Обновите клиент или проверьте список инструментов."
_ACCESS = "Почта отклонила доступ. Проверьте аккаунт, подписку и токен."
_LIMIT = "Ответ MCP Почты превысил безопасный размер. Сократите период поиска."
_QUOTA = "Достигнут лимит запросов Почты. Повторите позже."
_TEMPORARY = "Не удалось получить ответ от сервера Почты."
_RECEIPT = re.compile(r"\bчек\b|квитанц|билет|бронирован|подтвержд|оплачен|возврат|receipt|ticket|invoice", re.I)


class YandexError(RuntimeError):
    """Только безопасные локальные сообщения, без ответа сервера и параметров."""


class RateLimitError(YandexError):
    """Достигнута квота запросов. Продолжение возможно после паузы."""


class TemporaryError(YandexError):
    """Сетевой сбой, таймаут или временная ошибка сервера."""


def _retry_read(fn, *args, pause, attempts=3):
    """Повторяем только временный сбой. Квота, права и формат требуют остановки."""
    _validate(attempts > 0)
    for delay in (2, 5)[:attempts-1]:
        try:
            return fn(*args)
        except TemporaryError:
            pause(delay)
    return fn(*args)


class CertificateError(YandexError):
    message = "Не удалось проверить сертификат MCP Почты. Проверьте дату и доверенные корневые сертификаты."
    if sys.platform == 'darwin':
        message += " Для Python с python.org в macOS запустите Install Certificates.command из папки Python."

    def __init__(self):
        super().__init__(self.message)


class _TextUnavailable(YandexError):
    """Локальный отказ инструмента чтения для одного выбранного сообщения."""


class _ResponseTooLarge(YandexError):
    """Лимит ответа одинаков для списка писем и одного текста."""


def failure_code(error):
    """В отчёт и журнал попадает только категория, даже при незнакомом ответе сервера."""
    if isinstance(error, RateLimitError):
        return 'rate_limited'
    if isinstance(error, TemporaryError):
        return 'connection_failed'
    if isinstance(error, CertificateError):
        return 'certificate_failed'
    if error.args == (_ACCESS,):
        return 'access_denied'
    if error.args == (_SCHEMA,):
        return 'schema_failed'
    return 'mail_failed'


def _tool_error(result, *, body=False):
    # Некоторые отказы сервер передаёт внутри результата инструмента, а не в JSON-RPC.
    # Не возвращаем и не журналируем ни тексты, ни поля ошибок.
    details = json.dumps(result, ensure_ascii=False, default=str).casefold()
    if re.search(r"certificate|cert.verify|сертификат", details):
        raise CertificateError()
    if re.search(r"\b(?:401|403)\b|auth|token|permission|forbidden|access.denied|"
                 r"subscription|\bдоступ|\bправ[ао]|авторизац|токен|подписк", details):
        raise YandexError(_ACCESS)
    if re.search(r"\b(?:400|422|3260[0123]|32700)\b|schema|protocol|argument|params|invalid.input|"
                 r"validation|missing.required|unsupported.tool|method.not.found|"
                 r"параметр|аргумент|схем|формат запроса", details):
        raise YandexError(_SCHEMA)
    if re.search(r"\b429\b|quota|rate.?limit|too.many.requests|квот|слишком много запрос|лимит запрос", details):
        raise RateLimitError(_QUOTA)
    if re.search(r"\b(?:408|5\d\d)\b|network|timeout|timed.out|connect|gateway|server.error|"
                 r"service.unavailable|transport|сеть|сетев|таймаут|соединен|ошибка сервера|"
                 r"(?:сервер|сервис) (?:временно )?недоступен", details):
        raise TemporaryError(_TEMPORARY)
    if body and re.search(r"\b(?:message(?: body)? (?:is )?(?:not found|unavailable|too large)|"
                          r"(?:письмо|сообщение) (?:не найдено|недоступно|слишком большое)|"
                          r"текст (?:письма|сообщения) недоступен)\b", details.replace("_", " ")):
        raise _TextUnavailable("Текст выбранного сообщения недоступен.")
    raise YandexError("Почта отклонила операцию. Проверьте права и версию MCP.")


def _validate(ok, message=_SCHEMA):
    if not ok:
        raise YandexError(message)


def _json(raw):
    try:
        return json.loads(raw)
    except (ValueError, RecursionError, UnicodeError, TypeError):
        raise YandexError(_SCHEMA) from None


def _set_timeout(sock, deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        raise TemporaryError("Сервер Почты отвечает слишком долго.")
    timeout = min(15, left)
    if sock is not None:
        sock.settimeout(timeout)
    return timeout


def _read_response(response, request_id, sock, deadline):
    mime = response.getheader("Content-Type", "").partition(";")[0].strip().lower()
    _validate(mime in ("application/json", "text/event-stream"))
    _validate(response.getheader("Content-Encoding", "identity") == "identity")
    if response.length is not None:
        _validate(response.length >= 0)
        if response.length > _MAX_RESPONSE:
            raise _ResponseTooLarge(_LIMIT)
    buf = bytearray()
    size = 0
    data = []
    while True:
        if response.isclosed():
            chunk = b""
        else:
            _set_timeout(sock, deadline)
            chunk = response.read1(min(65536, _MAX_RESPONSE + 1 - size))
        size += len(chunk)
        if size > _MAX_RESPONSE:
            raise _ResponseTooLarge(_LIMIT)
        buf.extend(chunk)
        if mime == "application/json":
            if not chunk:
                return _json(bytes(buf))
            continue
        lines = buf.split(b"\n")
        buf = lines.pop()
        if not chunk:
            lines.extend((buf, b""))
        for raw in lines:
            line = raw.rstrip(b"\r")
            if line.startswith(b"data:"):
                data.append(line[5:].lstrip(b" "))
            elif not line and data:
                event = _json(b"\n".join(data))
                data.clear()
                _validate(isinstance(event, dict))
                if event.get("id") == request_id:
                    return event
                _validate("id" not in event and "method" in event)
        if not chunk:
            raise YandexError(_SCHEMA)


@lru_cache(maxsize=1)
def _mail_tls_context():
    # create_default_context учитывает SSLKEYLOGFILE. Для Почты не открываем
    # журнал ключей даже при включённой системной диагностике.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if sys.version_info >= (3, 13):
        context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN | ssl.VERIFY_X509_STRICT
    context.load_default_certs(ssl.Purpose.SERVER_AUTH)
    return context


class _HTTPS:
    """Прямое соединение с единственным сервером. Без прокси и переадресации."""

    def __init__(self):
        self._session = None
        self._connection = None
        self.before_retry = None

    def close(self):
        if self._connection is not None:
            conn, self._connection = self._connection, None
            conn.close()

    def __call__(self, payload, headers):
        deadline = time.monotonic() + 30
        if self._session:
            headers = {**headers, "Mcp-Session-Id": self._session}
        reused = self._connection is not None
        try:
            return self._send(payload, headers, deadline)
        except (ConnectionResetError, BrokenPipeError):
            # У чтения письма каждый повтор расходует бюджет. Его учитывает сборщик.
            if (not reused or payload["method"] not in ("tools/list", "tools/call")
                    or payload["params"].get("name") in (_READ, _GET)):
                raise
            if self.before_retry:
                self.before_retry()
            return self._send(payload, headers, deadline)

    def _send(self, payload, headers, deadline):
        if self._connection is None:
            timeout = _set_timeout(None, deadline)
            self._connection = http.client.HTTPSConnection(_HOST, timeout=timeout, context=_mail_tls_context())
        conn = self._connection
        keep = False
        try:
            _set_timeout(conn.sock, deadline)
            conn.request("POST", _PATH, json.dumps(payload, ensure_ascii=False).encode(), headers)
            # При Connection: close getresponse() отдаёт владение сокетом ответу.
            sock = conn.sock
            _set_timeout(sock, deadline)
            with conn.getresponse() as response:
                status = response.status
                if status in (401, 403):
                    raise YandexError(_ACCESS)
                if status == 429:
                    raise RateLimitError(_QUOTA)
                if status == 408 or 500 <= status < 600:
                    raise TemporaryError(_TEMPORARY)
                if 300 <= status < 400:
                    raise YandexError("Переадресация MCP Почты заблокирована.")
                if "id" not in payload and status in (200, 202, 204):
                    keep = response.length == 0 and not response.will_close
                    return None
                _validate(status == 200, "Сервер Почты не принял запрос.")
                if payload["method"] == "initialize":
                    sid = response.getheader("Mcp-Session-Id")
                    if sid is not None:
                        _validate(re.fullmatch(r"[!-~]{1,512}", sid))
                    self._session = sid
                result = _read_response(response, payload["id"], sock, deadline)
                # Из SSE иногда забирается одно событие до конца потока.
                keep = response.isclosed() and not response.will_close
                return result
        finally:
            if not keep:
                self.close()


@contextmanager
def mail_session(client, *, check=None):
    """Соединение принадлежит одному сбору. После остановки не остаётся открытых сокетов."""
    if isinstance(client, YandexMail):
        client.before_rpc = check
        if isinstance(client._transport, _HTTPS):
            client._transport.before_retry = check
    try:
        yield client
    finally:
        if isinstance(client, YandexMail):
            client.before_rpc = None
            client.close()


def _key(name):
    return name.replace("_", "").replace("-", "").lower()


def _field(obj, *names, default=None):
    if isinstance(obj, dict):
        fields = {_key(k): v for k, v in obj.items() if isinstance(k, str)}
        for name in names:
            if _key(name) in fields:
                return fields[_key(name)]
    return default


def _integer(value):
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 32:
        return int(value)
    _validate(type(value) is int)
    return value


def _type(schema):
    if not isinstance(schema, dict):
        return "unknown"
    kind = schema.get("type")
    if isinstance(kind, list):
        kinds = [t for t in kind if t != "null"]
        kind = kinds[0] if len(kinds) == 1 else None
    if not kind:
        union = schema.get("anyOf", schema.get("oneOf"))
        if isinstance(union, list):
            branches = [s for s in union if isinstance(s, dict) and s.get("type") != "null"]
            if len(branches) == 1:
                return _type(branches[0])
    return kind if kind in ("string", "boolean", "integer", "number", "array", "object") else "unknown"


# Никаких свободных имён параметров от модели или из писем.
_NAMES = {
    "query": "subject_query text query search_text search_query query_text q subject body_query",
    "folder": "folder_id fid folder",
    "message": "message_id mid id mail_id",
    "start": "min_received_at date_from from_date start_date start_time date_start start_date_time from_time "
             "received_from since start after received_after date_after",
    "end": "max_received_at date_to to_date end_date end_time date_end end_date_time to_time "
           "received_to until end before received_before date_before",
    "limit": "limit page_size per_page max_results max_messages count size",
    "offset": "offset skip",
    "page": "page page_number",
    "cursor": "cursor page_token continuation_token next_page_token next_cursor",
    "peek": "peek preserve_unread keep_unread",
    "mark": "mark_as_read mark_read set_read mark_seen mark_as_seen",
}
_NESTED = ("filter", "filters", "daterange", "period", "pagination", "params", "search")


class _Schema:
    """Сопоставление известных смыслов с объявленными входами инструмента."""

    def __init__(self, schema):
        self.fields = {}
        self.required = set()
        self._walk(schema, ())

    def _walk(self, schema, path):
        _validate(isinstance(schema, dict) and schema.get("type") == "object" and len(path) <= 3)
        _validate(not any(k in schema for k in ("oneOf", "allOf", "anyOf", "$ref")))
        props = schema.get("properties", {})
        required = schema.get("required", [])
        _validate(isinstance(props, dict) and len(props) <= 100 and isinstance(required, list))
        _validate(all(isinstance(k, str) and k in props for k in required))
        for name, spec in props.items():
            _validate(isinstance(spec, dict) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,62}", name))
            field = _key(name)
            if not path and name=='body_query' and _type(spec)=='string':
                self.fields['body_query']=(0,(name,),spec)
            if field in _NESTED and _type(spec) == "object":
                self._walk(spec, path + (name,))
                continue
            if field in ("from", "to") and (spec.get("format") in ("date", "date-time")
                    or (path and _key(path[-1]) in ("period", "daterange"))):
                field = "date" + field
            for role, aliases in _NAMES.items():
                priority = [_key(a) for a in aliases.split()]
                if field in priority:
                    rank = priority.index(field)
                    if role not in self.fields or rank < self.fields[role][0]:
                        self.fields[role] = (rank, path + (name,), spec)
                    break
            if name in required:
                self.required.add(path + (name,))

    def spec(self, key):
        return self.fields.get(key, (0, (), {}))[2]

    def arguments(self, **values):
        out = {}
        passed = set()
        for role, value in values.items():
            if value is None:
                continue
            _validate(role in self.fields)
            _, path, spec = self.fields[role]
            kind = _type(spec)
            if role in ("start", "end"):
                _validate(kind == "string")
                if _key(path[-1]) in ("minreceivedat", "maxreceivedat") or spec.get("format") == "date-time":
                    value += "T00:00:00+03:00" if role == "start" else "T23:59:59+03:00"
            if kind in ("integer", "number"):
                value = _integer(value)
                lo, hi = spec.get("minimum", value), spec.get("maximum", value)
                _validate(type(lo) in (int, float) and type(hi) in (int, float) and lo <= value <= hi)
            elif kind == "string":
                _validate(isinstance(value, str))
            elif kind == "boolean":
                _validate(type(value) is bool)
            else:
                raise YandexError(_SCHEMA)
            _validate("enum" not in spec or (isinstance(spec["enum"], list) and value in spec["enum"]))
            _validate("const" not in spec or value == spec["const"])
            target = out
            for parent in path[:-1]:
                target = target.setdefault(parent, {})
            target[path[-1]] = value
            passed.add(path)
        _validate(self.required <= passed)
        return out


def _unpack(result, *, body=False):
    if isinstance(result, dict) and result.get("isError") is True:
        _tool_error(result, body=body)
    _validate(isinstance(result, dict) and not result.get("isError"),
              "Почта отклонила операцию. Проверьте права и версию MCP.")
    value = result.get("structuredContent")
    if value is None:
        blocks = result.get("content")
        _validate(isinstance(blocks, list) and 0 < len(blocks) <= 500)
        rows = []
        for block in blocks:
            _validate(isinstance(block, dict) and block.get("type") == "text")
            text = block.get("text")
            _validate(isinstance(text, str))
            if body and not text.lstrip().startswith(("{", "[")):
                _validate(len(blocks) == 1)
                return text
            rows.append(_json(text))
        value = rows[0] if len(rows) == 1 else rows
    for _ in range(3):
        if not isinstance(value, dict):
            break
        if _field(value, "error", "errors"):
            # Учитываем и статус рядом с ошибкой. До проверки ID письмо пропускать нельзя.
            local = body and not any(_key(k) in ("messageid", "mid", "id") for k in value)
            _tool_error(value, body=local)
        inner = _field(value, "result", "data")
        if inner is None:
            break
        if body:
            # При объединении словарей внутренний id иначе заменит внешний.
            ids = {_identifier(v) for k, v in value.items() if _key(k) in ("messageid", "mid", "id")}
            _validate(len(ids) <= 1 and "" not in ids)
            if ids:
                outer_id = ids.pop()
                if isinstance(inner, dict):
                    _check_message_id(inner, outer_id)
                elif isinstance(inner, str):
                    return {"message_id": outer_id, "body": inner}
        if isinstance(inner, dict):
            value = {**{k: v for k, v in value.items() if _key(k) not in ("result", "data")}, **inner}
        elif isinstance(inner, list):
            value = {**value, "items": inner}
            break
        else:
            value = inner
            break
    return value


def _identifier(value):
    if type(value) is int:
        value = str(value)
    return value if isinstance(value, str) and re.fullmatch(r"[!-~]{1,256}", value) else ""


def _safe_text(value, size=512):
    if not isinstance(value, str):
        return ""
    return " ".join(value[:size].encode("utf-8", "replace").decode().split())


def _date(value):
    try:
        if type(value) in (float, int):
            return datetime.fromtimestamp(value / 1000 if value > 10**11 else value, _MOSCOW).date().isoformat()
        if isinstance(value, str):
            dt = datetime.fromisoformat(value)
            return (dt.astimezone(_MOSCOW) if dt.tzinfo else dt).date().isoformat()
    except (ValueError, OverflowError, OSError):
        pass
    return ""


def _metadata(row):
    row = _field(row, "message", "metadata", default=row)
    sender = _field(row, "from") or _field(row, "sender", "from_address", "from_email")
    if isinstance(sender, list):
        sender = sender[0] if sender else ""
    display = ''
    if isinstance(sender, dict):
        display = _safe_text(_field(sender, "name", "display_name"), 72)
        local, domain = _safe_text(_field(sender, "local")), _safe_text(_field(sender, "domain"))
        sender = (local + "@" + domain if local and domain else
                  _field(sender, "email", "address", "mail", "email_address", "mailbox", "email_addr"))
    if display:
        from .profile import _classify
        from .insights import title_for
        host=_safe_text(sender).rpartition('@')[2].strip().lower()
        brand=_classify(host,'')
        # Не несём произвольные имена людей из заголовка в локальную историю.
        if not brand or title_for(brand[1],brand[0],display)!=display:
            display=''
    return {
        "id": _identifier(_field(row, "message_id", "mid", "id", "mail_id", default=row)),
        "date": _date(_field(row, "date", "received_at", "received_date", "timestamp",
                              "sent_at", "date_time", "received", "sent_date")),
        "sender": _safe_text(sender),
        **({"service_label":display} if display else {}),
        "subject": _safe_text(_field(row, "subject", "topic", "title"), 1024),
        "text": "",
    }


def _was_read(row, *, missing=False):
    row = _field(row, "message", "metadata", default=row)
    flags = []
    for field in ("read", "is_read", "seen", "is_seen", "unread", "is_unread"):
        value = _field(row, field)
        if value is not None:
            expected = "unread" not in field
            flags.append(value is expected)
    return all(flags) if flags else missing


def _has_attachment(row):
    row = _field(row, "message", "metadata", default=row)
    files = _field(row, "attachments")
    count = _field(row, "attachments_count")
    return (isinstance(files, list) and bool(files)) or (type(count) is int and count > 0)


def _check_message_id(value, mid):
    _validate(isinstance(value, dict))
    for key, identifier in value.items():
        if isinstance(key, str) and _key(key) in ("messageid", "mid", "id"):
            _validate(_identifier(identifier) == mid)


def _single_item(value, mid):
    _check_message_id(value, mid)
    if "items" in value:
        items = value["items"]
        _validate(isinstance(items, list) and len(items) == 1 and isinstance(items[0], dict))
        value = items[0]
        _check_message_id(value, mid)
    return value


_HTML_FIELDS = ("html", "htmlbody", "bodyhtml", "text/html")
_BODY_FIELDS = _HTML_FIELDS + ("body", "text", "content", "message", "plain", "textbody",
                               "bodytext", "plaintext", "textplain", "text/plain")


def _body_variants(value, mid):
    """Проверяем все варианты одного письма до извлечения текста или метаданных."""
    pending = [("", value)]
    variants = []
    containers = 0
    while pending:
        name, value = pending.pop()
        if isinstance(value, str):
            variants.append((name, value))
            continue
        containers += 1
        _validate(containers <= 6)
        value = _single_item(value, mid)
        fields = {}
        for key, part in value.items():
            if isinstance(key, str) and (name := _key(key)) in _BODY_FIELDS:
                _validate(name not in fields)
                fields[name] = part
        parts = [(key, fields[key]) for key in _BODY_FIELDS if fields.get(key) is not None]
        if not parts:
            # Явный null у текста одного проверенного письма отличается от неизвестной схемы.
            _validate("message" not in fields and any(key in fields for key in _BODY_FIELDS))
        pending.extend(reversed(parts))
    if not variants:
        raise _TextUnavailable("Текст выбранного сообщения недоступен.")
    return sorted(variants, key=lambda variant: variant[0] not in _HTML_FIELDS)


class _MailText(_VisibleText):
    """Исключаем скрытый предпросмотр, который иногда занимает весь HTML-вариант."""
    hidden = ""
    level = 0
    hidden_style = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b", re.I)

    def handle_starttag(self, tag, attrs):
        if self.level:
            self.level += int(tag == self.hidden)
        elif tag in ("p", "span", "div", "section", "table", "tr", "td", "body", "a") and any(
                k == "hidden" or k == "style" and self.hidden_style.search(v or "") for k, v in attrs):
            self.hidden, self.level = tag, 1
        else:
            super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self.level:
            self.level -= int(tag == self.hidden)
        else:
            super().handle_endtag(tag)

    def handle_data(self, data):
        if not self.level:
            super().handle_data(data)


def _visible_body(name, raw):
    sample = raw[:120_000].encode("utf-8", "replace").decode()
    if name in _HTML_FIELDS or re.search(r"<!--|<[^>]{0,800}\b(?:style|hidden)\b", sample, re.I):
        parser = _MailText()
        parser.feed(sample)
        parser.close()
        sample = "".join(parser.parts)
    text = text_only(sample)[:32000]
    return text if re.search(r"[^\s\x00-\x1f\u00ad\u200b-\u200f\u2060\ufeff]", text) else ""


def _body(value, mid, *, item=None):
    variants = _body_variants(value, mid)
    try:
        for name, value in variants:
            visible = _visible_body(name, value)
            if visible:
                break
        if item is not None:
            _check_message_id(item, mid)
            # Разметка и ссылки могут быть только в одной части. При конфликте
            # идентификаторов товара соответствующий анализатор отбросит связь.
            bodies = [part for field, part in variants if field != "message" or part is value]
            visible = capture(item, visible, *bodies)
            from .life import air
            from .finance.receipts import capture_fiscal
            air.capture(item,*bodies)
            capture_fiscal(item, *bodies)
        return visible
    except (ValueError, AssertionError, RecursionError):
        raise YandexError(_SCHEMA) from None


def _page(data, schema, state, count, processed, requested):
    """Следуем только подтверждённому продолжению, без догадок о полноте."""
    meta = _field(data, "pagination", "page_info", "meta", default={})
    meta = {**(data if isinstance(data, dict) else {}), **(meta if isinstance(meta, dict) else {})}
    more = _field(meta, "has_more", "has_next_page", "has_next", "more")
    total = _field(meta, "total_count", "total")
    if type(total) is int:
        more = processed < total
    for key, names in (("cursor", ("next_cursor", "next_page_token", "continuation_token")),
                       ("offset", ("next_offset",)), ("page", ("next_page",))):
        token = _field(meta, *names)
        if token not in (None, ""):
            _validate(key in schema.fields and (type(token) is int or
                      (isinstance(token, str) and len(token) <= 4096)))
            if key != "cursor" and _type(schema.spec(key)) in ("integer", "number"):
                token = _integer(token)
            return {key: token}, False
    if more is None and any(_key(k) in ("nextcursor", "nextpagetoken", "continuationtoken")
                             for k in meta):
        return None, False
    if more is False or not count:
        return None, more is True
    if more is True or (requested and count == requested):
        if "offset" in schema.fields or "page" in state:
            key = "offset" if "offset" in schema.fields else "page"
            value = _integer(state.get(key, 0)) + (count if key == "offset" else 1)
            return {key: str(value) if _type(schema.spec(key)) == "string" else value}, False
        return None, True
    return None, not requested or count >= requested


class YandexMail:
    """Один экземпляр — один пользователь. Не помещайте его в общее состояние."""

    def __init__(self, token: str, *, transport=None):
        _validate(isinstance(token, str) and re.fullmatch(r"[a-zA-Z0-9._~+/\-=]{1,4096}", token),
                  "Нужен токен Яндекс Почты без пробелов и префикса OAuth.")
        self._token = token
        self._transport = _HTTPS() if transport is None else transport
        self._version = None
        self._counter = 0
        self._tools = None
        self.before_rpc = None

    def resume_key(self, salt: bytes) -> bytes:
        """Отдельный ключ локального продолжения. Сам токен в файл не попадает."""
        return hmac.digest(self._token.encode("ascii"), b"mail-lens-resume-v1" + salt, "sha256")

    def close(self):
        if isinstance(self._transport, _HTTPS):
            self._transport.before_retry = None
            self._transport.close()

    def _rpc(self, method, params):
        if self.before_rpc:
            self.before_rpc()
        _validate(method in ("initialize", "notifications/initialized", "tools/list", "tools/call"))
        if method == "tools/call":
            _validate(params.get("name") in _TOOLS and params["name"] in (self._tools or {}))
        payload = {"jsonrpc": "2.0", "method": method, "params": params}
        if method != "notifications/initialized":
            self._counter += 1
            payload["id"] = self._counter
        headers = {"Authorization": "OAuth " + self._token, "Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream", "Accept-Encoding": "identity"}
        if self._version:
            headers["MCP-Protocol-Version"] = self._version
        reading = method == "tools/call" and params["name"] == _READ
        try:
            response = self._transport(payload, headers)
        except _ResponseTooLarge:
            if reading:
                raise _TextUnavailable(_LIMIT) from None
            raise
        except ssl.SSLCertVerificationError:
            raise CertificateError() from None
        except ssl.SSLError:
            raise YandexError("Не удалось установить защищённое соединение с Почтой.") from None
        except (OSError, http.client.IncompleteRead):
            raise TemporaryError(_TEMPORARY) from None
        except YandexError:
            raise
        except Exception:
            raise YandexError("Не удалось связаться с MCP Почты. Проверьте соединение.") from None
        if "id" not in payload:
            return None
        _validate(isinstance(response, dict) and response.get("jsonrpc") == "2.0" and
                  type(response.get("id")) is int and response["id"] == payload["id"])
        if "error" in response:
            error = response["error"]
            code = error.get("code") if isinstance(error, dict) else None
            local = (reading and "result" not in response and type(code) is int
                     and (code == 404 or -32099 <= code <= -32000))
            _tool_error(error, body=local)
        _validate(isinstance(response.get("result"), dict))
        return response["result"]

    def _discover(self):
        if self._tools is not None:
            return
        init = self._rpc("initialize", {"protocolVersion": _VERSIONS[0], "capabilities": {},
                                        "clientInfo": {"name": "mail-lens", "version": "1.0"}})
        _validate(init.get("protocolVersion") in _VERSIONS, "Версия протокола MCP не поддерживается.")
        self._version = init["protocolVersion"]
        self._rpc("notifications/initialized", {})
        tools, cursors = {}, set()
        params = {}
        for _ in range(10):
            page = self._rpc("tools/list", params)
            entries = page.get("tools")
            _validate(isinstance(entries, list) and len(entries) <= 500)
            for entry in entries:
                name = entry.get("name") if isinstance(entry, dict) else None
                if isinstance(name, str) and name in _TOOLS:
                    _validate(name not in tools and isinstance(entry.get("inputSchema"), dict))
                    tools[name] = entry["inputSchema"]
            cursor = page.get("nextCursor")
            if not cursor:
                self._tools = tools
                return
            _validate(isinstance(cursor, str) and len(cursor) <= 4096 and cursor not in cursors)
            cursors.add(cursor)
            params = {"cursor": cursor}
        raise YandexError(_SCHEMA)

    def inspect(self) -> dict[str, dict[str, str]]:
        self._discover()
        summary = {}
        for name, tool in self._tools.items():
            properties = tool.get("properties", {})
            _validate(isinstance(properties, dict) and len(properties) <= 100)
            summary[name] = {key: _type(spec) for key, spec in properties.items()
                             if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,62}", key)
                             and key != self._token}
        return summary

    def _schema(self, name):
        self._discover()
        _validate(name in self._tools, "В этой версии MCP Почты нет нужного инструмента для чтения.")
        return _Schema(self._tools[name])

    def _call(self, name, args):
        result = self._rpc("tools/call", {"name": name, "arguments": args})
        return _unpack(result, body=name == _READ)

    def folders(self) -> list[dict]:
        out = []
        result = self._call(_FOLDERS, self._schema(_FOLDERS).arguments())
        folders = _field(result, "folders", "items", default=result)

        def visit(nodes, depth):
            _validate(isinstance(nodes, list) and depth < 20)
            for node in nodes:
                fid = _identifier(_field(node, "folder_id", "fid", "id"))
                name = _safe_text(_field(node, "name", "display_name", "title"))
                _validate(fid and name and len(out) < 1000)
                out.append({"id": fid, "name": name})
                children = _field(node, "children", "subfolders", "folders")
                if children:
                    visit(children, depth + 1)

        visit(folders, 0)
        return out


    def collect(self, start: str, end: str, queries: list[str], *, max_messages: int,
                max_bodies: int, allow_health: bool = False, progress=None, folder_id=None, pause=None) -> dict:
        """Период включает обе даты. Запросы и папка взаимно исключают друг друга."""
        _validate(all(isinstance(x, str) and len(x) == 10 and _date(x) == x for x in (start, end))
                  and start <= end, "Укажите даты периода в формате ГГГГ-ММ-ДД.")
        _validate(type(max_messages) is int and 1 <= max_messages <= 5000 and
                  type(max_bodies) is int and 0 <= max_bodies <= max_messages
                  and type(allow_health) is bool, "Проверьте лимиты писем и текстов. Текстов не может быть больше, чем писем.")
        _validate(isinstance(queries, list) and len(queries) <= 50 and
                  all(isinstance(q, str) and q.strip() and q.isprintable() and len(q) <= 256
                      for q in queries) and ((folder_id is None and queries)
                      or (_identifier(folder_id) and not queries)),
                  "Выберите папку или задайте от 1 до 50 непустых поисковых фраз.")
        stats = dict(queries=0, pages=0, messages=0, bodies=0, skipped=0, duplicates=0,
                     unread_skipped=0, health_skipped=0, promo_skipped=0, limited=False, partial=False,
                     examined=0, metadata_requests=0, body_requests=0, body_limited=False,
                     pagination_unknown=False, read_errors=0, reading_stopped=False)
        messages = []
        seen = set()
        targets = [{"folder": str(folder_id)}] if folder_id is not None else []
        for query in dict.fromkeys(q.strip() for q in queries):
            if not allow_health and is_health({"subject": query}):
                stats["health_skipped"] += 1
            else:
                targets.append({"query": query})
        if not targets:
            raise YandexError("Поиск по здоровью выключен. Выберите другую тему.")
        name = _LIST if folder_id is not None else _SEARCH
        pause = pause or time.sleep
        schema = _retry_read(self._schema, name, pause=pause)
        read = self._schema(_READ) if max_bodies and _READ in self._tools else None
        guard = {}
        if read:
            if "mark" in read.fields:
                guard["mark"] = False
            if "peek" in read.fields:
                guard["peek"] = True
        if max_bodies and not read:
            stats["body_limited"] = True

        def notify():
            if progress is not None:
                progress(dict(stats))

        limits = {_READ: ("body_requests", max_bodies), _GET: ("metadata_requests", max_messages)}

        def request(tool, arguments):
            # Как в общем обзоре, выдерживаем паузу между обращениями к Почте.
            # До первой страницы и после последнего запроса ждать незачем.
            if stats["pages"]:
                pause(.65)
            counter, limit = limits.get(tool, (None, 3))

            def attempt():
                if counter:
                    notify()
                    stats[counter] += 1
                return self._call(tool, arguments)

            try:
                remaining = limit - stats[counter] if counter else limit
                result = _retry_read(attempt, pause=pause, attempts=remaining)
                _validate(result is not None)
                return result
            except TemporaryError:
                if not messages and tool != _READ:
                    raise
                # Сохраним уже полученные заголовки. Новых запросов не делаем.
                stats.update(partial=True, interrupted=True)
                return None

        consecutive_errors = 0

        def accept(row):
            nonlocal consecutive_errors
            item = _metadata(row)
            mid = item["id"]
            if not mid:
                stats["skipped"] += 1
                stats["partial"] = True
                return
            if mid in seen:
                stats["duplicates"] += 1
                return
            seen.add(mid)
            if item["date"] and not start <= item["date"] <= end:
                stats["skipped"] += 1
                return
            if not allow_health and is_health(item):
                stats["health_skipped"] += 1
                return
            known_read = _was_read(row)
            attachment = allow_health and _has_attachment(row)
            if ((not item["date"] or not item["sender"]) and _GET in self._tools and not stats.get("interrupted")
                    and stats["metadata_requests"] < max_messages):
                raw = request(_GET, self._schema(_GET).arguments(message=mid))
                if raw is None:
                    stats["skipped"] += 1
                    return
                extra = _single_item(raw, mid)
                attachment = attachment or (allow_health and _has_attachment(extra))
                detail = _metadata(extra)
                _validate(not detail["id"] or detail["id"] == mid)
                for key in ("date", "sender", "subject"):
                    item[key] = detail[key] or item[key]
                # Метаданные могут дополнить голый ID, но не отменить явную
                # пометку «не прочитано» из первой выдачи.
                known_read = _was_read(extra) and _was_read(row, missing=True)
            if not item["date"] or not item["sender"]:
                stats["skipped"] += 1
                stats["partial"] = True
                return
            if not start <= item["date"] <= end:
                stats["skipped"] += 1
                return
            if is_health(item) != allow_health:
                stats["health_skipped"] += 1
                return
            if attachment and "[вложение]" not in item["subject"]:
                item["subject"] = (item["subject"][:460] + " [вложение]").strip()
            if max_bodies and read:
                if is_promo(item["subject"]) and not _RECEIPT.search(item["subject"]):
                    stats["promo_skipped"] += 1
                elif stats["reading_stopped"] or stats.get("interrupted") or stats["body_requests"] >= max_bodies:
                    stats["body_limited"] = True
                elif not known_read:
                    stats["unread_skipped"] += 1
                else:
                    args = read.arguments(message=mid, **guard)
                    try:
                        raw = request(_READ, args)
                        if raw is None:
                            stats["read_errors"] += 1
                            stats["reading_stopped"] = True
                        else:
                            item["text"] = _body(raw, mid, item=item if not allow_health else None)
                    except _TextUnavailable:
                        stats["read_errors"] += 1
                        stats["partial"] = True
                        consecutive_errors += 1
                        if consecutive_errors >= 3:
                            stats["reading_stopped"] = stats["body_limited"] = True
                    else:
                        consecutive_errors = 0
                    if not allow_health and is_health(item):
                        stats["health_skipped"] += 1
                        return
                    stats["bodies"] += bool(item["text"])
            if not (item["subject"] or item["text"]):
                stats["skipped"] += 1
                stats["partial"] = True
                return
            messages.append(item)
            stats["messages"] += 1

        for target in targets:
            if stats.get("interrupted"):
                break
            if stats["examined"] >= max_messages or stats["pages"] >= _MAX_PAGES:
                stats["limited"] = stats["partial"] = True
                break
            stats["queries"] += 1
            state = {}
            if "offset" in schema.fields:
                state["offset"] = 0
            elif "page" in schema.fields:
                page_spec = schema.spec("page")
                state["page"] = 0 if page_spec.get("default", page_spec.get("minimum")) == 0 else 1
            previous = set()
            processed = 0
            while True:
                remain = max_messages - stats["examined"]
                if not remain or stats["pages"] >= _MAX_PAGES:
                    stats["limited"] = stats["partial"] = True
                    break
                key = tuple(state.items())
                if key in previous:
                    stats["partial"] = stats["pagination_unknown"] = True
                    break
                previous.add(key)
                requested = None
                if "limit" in schema.fields:
                    maximum = schema.spec("limit").get("maximum", 50)
                    _validate(type(maximum) is int and maximum > 0)
                    requested = min(50, maximum, remain)
                args = (schema.arguments(**state) if "cursor" in state and not schema.required
                        else schema.arguments(start=start, end=end, limit=requested, **target, **state))
                result = request(name, args)
                if result is None:
                    break
                rows = _field(result, "messages", "items", "results", "emails", "letters",
                              "message_ids", default=result)
                _validate(isinstance(rows, list))
                stats["pages"] += 1
                before = len(seen)
                for row in rows[:remain]:
                    stats["examined"] += 1
                    before_read = stats["body_requests"]
                    accept(row)
                    if stats["body_requests"] != before_read or stats["examined"] % 10 == 0:
                        notify()
                processed += len(rows)
                if len(rows) > remain:
                    stats["limited"] = stats["partial"] = True
                    break
                if rows and not seen:
                    raise YandexError(_SCHEMA)
                state, unknown = _page(result, schema, state, len(rows), processed, requested)
                if unknown or (state and len(seen) == before):
                    stats["partial"] = stats["pagination_unknown"] = True
                    break
                notify()
                if not state or stats.get("interrupted"):
                    break
        notify()
        return {"messages": messages, "coverage": stats}
