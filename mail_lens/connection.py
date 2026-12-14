"""Запуск по явному запросу из чата, без передачи писем и секрета в контекст модели."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from .intake import InputError
from .yandex import YandexMail, _TOOLS

_ENDPOINT = b'https://mcp.360.yandex.net/v1/mail/mcp'
_FAIL = 'Не удалось использовать подключение yandex_mail в Claude Code. Откройте настройки Почты в приложении.'
_AGENT_FAIL = 'Не удалось использовать подключение из чата. Подключите Яндекс Почту в локальном окне.'
_ABSENT = b"Error: No MCP server named 'yandex_mail' found."
_MAIL_ENV = (
    'YANDEX_MAIL_AUTHORIZATION', 'YANDEX_MAIL_OAUTH_TOKEN', 'YANDEX_MAIL_TOKEN',
    'YANDEX_360_MAIL_AUTHORIZATION', 'YANDEX_360_MAIL_OAUTH_TOKEN', 'YANDEX_360_MAIL_TOKEN',
)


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
            if proc.returncode == 0:
                return YandexMail(_codex_token(proc.stdout))
            # Любой иной сбой может скрывать уже настроенный аккаунт.
            errors = proc.stderr.strip().splitlines()
            if (proc.returncode != 1 or proc.stdout.strip() or not errors or errors[-1] != _ABSENT
                    or any(not line.startswith(b'WARNING:') for line in errors[:-1])):
                raise ValueError()
        return claude_connection()
    except (OSError, ValueError, TypeError, RecursionError, subprocess.TimeoutExpired):
        raise InputError(_AGENT_FAIL) from None


def claude_connection():
    # Только известный сервер. Не читаем файлы произвольных проектов и не запускаем
    # команды, указанные в конфигурации MCP. Ответ CLI и stderr не журналируются.
    cli=shutil.which('claude')
    if not cli:
        raise InputError(_FAIL)
    try:
        proc=subprocess.run([cli,'mcp','get','yandex_mail'],cwd=Path.home(),
                            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            timeout=25,check=False,env=dict(os.environ,NO_COLOR='1'))
    except (OSError,subprocess.TimeoutExpired):
        raise InputError(_FAIL) from None
    raw=proc.stdout
    urls=re.findall(rb'(?im)^[ \t]*(?:url|server url)[ \t]*:[ \t]*(\S+)[ \t\r]*$',raw)
    headers=re.findall(rb'(?im)^[ \t]*Authorization[ \t]*:[ \t]*([^\r\n]*)',raw)
    auth=re.fullmatch(rb'(?i)OAuth[ \t]+([a-z0-9._~+/\-=]{20,4096})[ \t]*',headers[0]) if len(headers)==1 else None
    if proc.returncode or urls!=[_ENDPOINT] or not auth:
        raise InputError(_FAIL)
    return YandexMail(auth[1].decode('ascii'))
