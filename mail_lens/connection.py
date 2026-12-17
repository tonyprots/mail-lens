"""Запуск по явному запросу из чата, без передачи писем и секрета в контекст модели."""
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
from contextlib import closing
from pathlib import Path
from .intake import InputError
from .yandex import CertificateError, TemporaryError, YandexMail, _HOST, _TOOLS, _mail_tls_context

_ENDPOINT = b'https://mcp.360.yandex.net/v1/mail/mcp'
_ABSENT = b"Error: No MCP server named 'yandex_mail' found."
CONNECTION_MESSAGES = {
    'connection_check_failed': 'Не удалось проверить yandex_mail. Повторите запуск, когда команда агента '
                               'станет доступна. Получать новый токен не нужно.',
    'connection_invalid': 'Проверьте, включено ли yandex_mail и доступен ли программе заголовок OAuth. '
                          'Для разового входа можно попросить агента «Хочу выбрать ящик сам».',
}
_MAIL_ENV = (
    'YANDEX_MAIL_AUTHORIZATION', 'YANDEX_MAIL_OAUTH_TOKEN', 'YANDEX_MAIL_TOKEN',
    'YANDEX_360_MAIL_AUTHORIZATION', 'YANDEX_360_MAIL_OAUTH_TOKEN', 'YANDEX_360_MAIL_TOKEN',
)


class MissingConnection(InputError):
    """Команда агента отсутствует или явно подтвердила отсутствие yandex_mail."""


class ConnectionProblem(InputError):
    """Подключение могло сохраниться. Не запрашиваем повторный вход при сбое проверки."""

    def __init__(self, code):
        self.code = code
        super().__init__(CONNECTION_MESSAGES[code])


def check_mail_tls():
    """До ручного ввода проверяем только TLS. Запрос HTTP и токен не отправляются."""
    try:
        context = _mail_tls_context()
    except OSError:
        raise CertificateError() from None
    try:
        with closing(http.client.HTTPSConnection(_HOST, timeout=10, context=context)) as client:
            client.connect()
    except ssl.SSLCertVerificationError:
        raise CertificateError() from None
    except OSError:
        raise TemporaryError('Не удалось установить соединение с Почтой.') from None


def _unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError()
    return obj


def _codex_token(raw):
    data = json.loads(raw, object_pairs_hook=_unique_fields)
    if (not isinstance(data, dict) or data.get('name') != 'yandex_mail'
            or data.get('enabled') is not True or data.get('disabled_reason') is not None):
        raise ValueError()
    enabled, disabled = data.get('enabled_tools'), data.get('disabled_tools')
    if enabled is not None and (not isinstance(enabled, list) or not _TOOLS.issubset(enabled)):
        raise ValueError()
    if disabled is not None and (not isinstance(disabled, list) or not _TOOLS.isdisjoint(disabled)):
        raise ValueError()
    transport = data.get('transport')
    if (not isinstance(transport, dict) or transport.get('type') != 'streamable_http'
            or transport.get('url') != _ENDPOINT.decode('ascii')
            or transport.get('bearer_token_env_var') is not None
            or transport.get('http_headers_helper') is not None
            or transport.get('http_headers_helper_env_vars') not in (None, [])):
        raise ValueError()

    # Не подставляем содержимое произвольной переменной по имени из настроек.
    # Для env_http_headers Codex передаёт всё значение заголовка, включая OAuth.
    direct, env = transport.get('http_headers'), transport.get('env_http_headers')
    sources = [headers for headers in (direct, env) if headers not in (None, {})]
    if len(sources) != 1 or not isinstance(sources[0], dict) or len(sources[0]) != 1:
        raise ValueError()
    name, value = next(iter(sources[0].items()))
    if name.lower() != 'authorization':
        raise ValueError()
    if env:
        if value not in _MAIL_ENV:
            raise ValueError()
        value = os.environ.get(value)
    match = re.fullmatch(r'OAuth[ \t]+([a-zA-Z0-9._~+/\-=]{20,4096})', value) if isinstance(value, str) else None
    if not match:
        raise ValueError()
    return match[1]


def agent_connection() -> YandexMail:
    """Используем Claude Code только при отсутствии подключения Почты в Codex."""
    try:
        cli = shutil.which('codex')
        if cli:
            proc = subprocess.run([cli, 'mcp', 'get', 'yandex_mail', '--json'], cwd=Path.home(),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, timeout=25, check=False)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise ConnectionProblem('connection_check_failed') from None
    if not cli:
        return claude_connection()
    if proc.returncode == 0:
        try:
            return YandexMail(_codex_token(proc.stdout))
        except (ValueError, TypeError, RecursionError):
            raise ConnectionProblem('connection_invalid') from None
    # Любой иной сбой может скрывать уже настроенный аккаунт.
    errors = proc.stderr.strip().splitlines()
    if (proc.returncode != 1 or proc.stdout.strip() or not errors or errors[-1] != _ABSENT
            or any(not line.startswith(b'WARNING:') for line in errors[:-1])):
        raise ConnectionProblem('connection_check_failed')
    return claude_connection()


def claude_connection():
    # Только известный сервер. Не читаем файлы произвольных проектов и не запускаем
    # команды, указанные в конфигурации MCP. Ответ CLI и stderr не журналируются.
    try:
        cli=shutil.which('claude')
        if cli:
            proc=subprocess.run([cli,'mcp','get','yandex_mail'],cwd=Path.home(),
                                stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                timeout=25,check=False,env=dict(os.environ,NO_COLOR='1'))
    except (OSError,ValueError,subprocess.TimeoutExpired):
        raise ConnectionProblem('connection_check_failed') from None
    if not cli:
        raise MissingConnection('Команда Claude Code недоступна.')
    raw=proc.stdout
    if proc.returncode:
        response = (raw + b'\n' + (proc.stderr or b'')).strip()
        if proc.returncode == 1 and response in (_ABSENT, b'No MCP server found with name: yandex_mail'):
            raise MissingConnection('В Claude Code нет подключения yandex_mail.')
        raise ConnectionProblem('connection_check_failed')
    urls=re.findall(rb'(?im)^[ \t]*(?:url|server url)[ \t]*:[ \t]*(\S+)[ \t\r]*$',raw)
    headers=re.findall(rb'(?im)^[ \t]*Authorization[ \t]*:[ \t]*([^\r\n]*)',raw)
    auth=re.fullmatch(rb'(?i)OAuth[ \t]+([a-z0-9._~+/\-=]{20,4096})[ \t]*',headers[0]) if len(headers)==1 else None
    if urls!=[_ENDPOINT] or not auth:
        raise ConnectionProblem('connection_invalid')
    return YandexMail(auth[1].decode('ascii'))
