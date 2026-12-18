"""Автономная сводка. При просмотре браузеру не нужны ни Python, ни доступ к MCP."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from importlib.resources import files

from .engine import safe_title
from .unsubscribe import checked, reviewed


# Отбираем поля для просмотра. Новая информация из анализатора не должна
# автоматически попадать в файл, который можно скопировать без пароля.
_ROOT = """schema asof mode period profile events trips lists subscriptions operations
           documents marketOrders shopping order_count taxiRides cityRides cityMentions travelHints ozonOrders shopRecords paymentNotices""".split()
_FIELDS = frozenset("""
    active_days complete earliest first first_received first_sent last last90 last_received
    last_sent latest_lists latest_services list_count list_messages lists months previous
    read_known received recent sender_count senders sent service_count services skipped totals
    unread weekdays yearActivity previousActivity years month year daily incoming outgoing folders
    id title name kind status date end end_time time city origin venue address provider
    show_kind boarding booked quote route_hint specific ticket ticket_count ticket_file
    events shared_route segments source sources count category domain confirmations last_use evidence_conflict
    protected templates event event_date reason action refund_due refund_of amount currency
    access_until cancel_by cancelled_by_owner cycle history_only next_date next_estimated
    plan_name possible_duplicate previous_amount price_from receipt_groups renewal_amount
    renewal_currency renewal_source renewal_sources renewals rename_source tariff_notice single family
    manual review activations receipts updates hour meters minutes type
""".split())
_TEXT = re.compile(r'(?i)https?://\S+|(?:oauth|bearer)\s+\S+|[\w.+-]+@[\w.-]+')


def _project(value):
    if isinstance(value, dict):
        return {k: _project(v) for k, v in value.items() if k in _FIELDS}
    if isinstance(value, (tuple, list)):
        return [_project(item) for item in value]
    if isinstance(value, str):
        return _TEXT.sub('…', value)
    if value is None or type(value) in (bool, int, float):
        return value
    raise ValueError('Неизвестный тип данных в сводке.')


def snapshot(report: dict) -> dict:
    if report.get('schema') != 1 or report.get('mode') != 'general' or report.get('documents'):
        raise ValueError('Для HTML подходит только общий обзор без медицинских записей.')
    result = {k: _project(report[k]) for k in _ROOT if k in report}
    for ride,raw in zip(result.get('cityRides',[]),report.get('cityRides',[])):
        ride['mode'] = _project(raw.get('mode') or 'rental')
    if 'cityMentions' in report:
        result['cityMentions']=[]
        for raw in report['cityMentions']:
            names=['source','provider','mode']
            if 'kind' in raw:names.append('kind')
            if raw.get('kind')=='overage':names.extend(('amount','currency'))
            result['cityMentions'].append({k:_project(raw[k]) for k in names})
    for record,raw in zip(result.get('shopRecords',[]),report.get('shopRecords',[])):
        record['summary']=_project(raw.get('summary',''))
        if type(raw.get('checkoutRUB')) is int:record['checkoutRUB']=raw['checkoutRUB']
    result['coverage'] = {k: v for k, v in report['coverage'].items()
                          if re.fullmatch('[a-z][a-z0-9_]{0,40}', k) and type(v) in (int, bool)}
    sources = {}
    for ref, row in report['sources'].items():
        if not re.fullmatch('[0-9a-f]{16,64}', ref):
            raise ValueError('Неизвестный формат источника.')
        sources[ref] = dict(date=row['date'], domain=_project(row['domain']),
                            subject=safe_title(_project(row['subject'])), body=bool(row['body']))
    result['sources'] = sources
    missing = 0
    stale = set()
    streams = []
    for row in result.get('lists', []):
        refs = row.get('sources')
        if not isinstance(refs, list) or not refs:
            missing += 1
            continue
        valid = list(dict.fromkeys(ref for ref in refs if isinstance(ref, str) and ref in sources))
        missing += len(refs) - len(valid)
        if not valid:
            continue  # Просмотр требует хотя бы один источник на запись.
        streams.append(row)
        if valid != refs:
            row['sources'] = valid
            if valid[0] != refs[0]:
                stale.add(row.get('id'))
        if row.get('title') == '…':
            domains = (sources[ref]['domain'] for ref in valid)
            row['title'] = next((d for d in domains if d and re.fullmatch(r'[\w.-]+', d)), 'Рассылка')
    result['lists'] = streams
    if missing:
        result['coverage']['missing_sources'] = missing
    result['mailLinks'] = {ref: mid for ref, mid in report.get('mailLinks', {}).items()
                           if ref in sources and isinstance(mid, str) and re.fullmatch('[0-9]{5,23}', mid)}
    # Исключение из правила «никаких URL» только для подтверждённых рассылок.
    # Пользователь открывает ссылку вручную, после повторной проверки в браузере.
    for stream in result.get('lists', []):
        refs=stream.get('sources') or []
        if not refs or stream.get('id') in stale or refs[0] not in result['mailLinks']:
            continue
        domain=sources[refs[0]]['domain']
        for field, validator in (('optOut', checked), ('optOutReview', reviewed)):
            mapping=report.get(field)
            if not isinstance(mapping,dict):
                continue
            url=validator(mapping.get(stream['id']),domain)
            if url:
                result.setdefault(field,{})[stream['id']]=url
                break
    return result


def year_snapshot(report):
    """Историям не нужны темы, переходы к письмам и справочники за весь срок."""
    data = snapshot(report)
    if data['coverage'].get('year_preview') is not True:
        raise ValueError('Ожидались итоги текущего года.')
    for source in data['sources'].values():
        source['subject'] = ''
    for key in ('mailLinks', 'optOut', 'optOutReview'):
        data.pop(key, None)
    if profile := data.get('profile'):
        for name in ('senders', 'services', 'latest_services', 'lists', 'latest_lists'):
            profile[name] = []
        profile.pop('previousActivity', None)
    return data


def _asset(name):
    return files('mail_lens').joinpath('static').joinpath(name).read_text(encoding='utf-8')


# У приложения только статические именованные импорты. Собираем каждый модуль
# в своё замыкание, чтобы file:// не загружал соседние файлы и не требовал CORS.
_IMPORT = re.compile(r"^import \{([\w ,]+)\} from '\./(\w+\.mjs)'$", re.M)
_EXPORT = re.compile(r'^export ((?:async )?function|const) (\w+)', re.M)
_ALIAS = re.compile(r'^export \{(\w+) as (\w+)\}$', re.M)


def _script():
    modules = {}
    pending = set()

    def include(name):
        label = 'module_' + name.removesuffix('.mjs')
        if name in modules:
            return label
        if name in pending:
            raise ValueError('Циклическая зависимость интерфейса.')
        pending.add(name)

        def dependency(match):
            fields = match[1].replace(' as ', ':')
            return 'const {' + fields + '}=' + include(match[2]) + ';'

        text = _IMPORT.sub(dependency, _asset(name))
        names = [m[2] for m in _EXPORT.finditer(text)]
        names.extend(m[2] + ':' + m[1] for m in _ALIAS.finditer(text))
        text = _EXPORT.sub(r'\1 \2', _ALIAS.sub('', text))
        if re.search(r'^\s*(?:import|export)\b|</script', text, re.M | re.I):
            raise ValueError('Неподдерживаемый модуль интерфейса.')
        modules[name] = ('const ' + label + '=(()=>{\n' + text +
                         '\nreturn {' + ','.join(names) + '};\n})();')
        pending.remove(name)
        return label

    include('app.mjs')
    return '\n'.join(modules.values())


def render_html(report: dict) -> str:
    early = report.get('coverage', {}).get('year_preview') is True
    view = year_snapshot(report) if early else snapshot(report)
    data = json.dumps(view, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    # В том числе исключаем выход из блока JSON через </script> в теме письма.
    data = data.replace('&', r'\u0026').replace('<', r'\u003c').replace('>', r'\u003e')
    script = _script()
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode('ascii')
    policy = (f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; "
              "img-src data: blob:; connect-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
    template = _asset('index.html')
    template = re.sub(r'<button data-go="privacy"[^>]*>.*?</button>', '', template)
    template = re.sub(r'<button data-act="save">.*?</button>', '', template)
    template, count = re.subn(r'<meta\s+charset="utf-8"\s*/?>',
                              lambda m: m[0] + f'\n<meta http-equiv="Content-Security-Policy" content="{policy}">',
                              template, flags=re.I)
    if count != 1:
        raise ValueError('Не удалось установить политику безопасности страницы.')
    template = re.sub(r'<link rel="stylesheet" href="/(\w+\.css)">',
                      lambda m: '<style>' + _asset(m[1]) + '</style>', template)
    entry = '<script type="module" src="/boot.mjs"></script>'
    if entry not in template or 'rel="stylesheet"' in template:
        raise ValueError('Проверьте ресурсы страницы.')
    return template.replace(entry, f'<script type="application/json" id="snapshot">{data}</script>\n'
                                   f'<script type="module">{script}</script>')


def _private_folder():
    parent = Path.home() / '.mail-lens'
    for folder in (parent, parent / 'reports'):
        folder.mkdir(mode=0o700, exist_ok=True)
        if folder.is_symlink() or not folder.is_dir():
            raise PermissionError('Проверьте папку для личных сводок.')
        if os.name == 'posix':
            info = folder.stat()
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise PermissionError('Нужна личная папка с доступом только для владельца.')
        if not os.access(folder, os.W_OK | os.X_OK):
            raise PermissionError('Нет доступа для записи обзора.')
    return parent / 'reports'


def check_destination(folder: Path) -> None:
    """Проверяем способ публикации до долгого сбора, не занимая имя отчёта."""
    if os.name == 'nt':
        return
    with tempfile.TemporaryDirectory(dir=folder, prefix='.mail-lens-') as work:
        part = Path(work) / 'part'
        part.touch(mode=0o600, exist_ok=False)
        os.link(part, Path(work) / 'probe')


def write_new_file(destination: Path, payload: bytes) -> None:
    """Готовый файл появляется сразу целиком. Чужое имя не заменяем даже при гонке."""
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.mail-lens-') as work:
        part = Path(work) / 'part'
        fd = os.open(part, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == 'nt':
            os.rename(part, destination)  # В Windows rename отказывает при занятом имени.
        else:
            os.link(part, destination)


def _save_numbered(folder: Path, stem: str, html: bytes, *, reserved: str = '') -> Path:
    for number in range(1, 10001):
        suffix = '' if number == 1 else f' ({number})'
        destination = folder / f'{stem}{suffix}.html'
        if destination.name.casefold() == reserved.casefold() or os.path.lexists(destination):
            continue
        try:
            write_new_file(destination, html)
        except FileExistsError:
            continue
        return destination
    raise FileExistsError('Выберите другое имя отчёта.')


def save_year_report(report: dict, output: Path) -> Path:
    """Сохраняем истории рядом с будущим обзором, оставляя его имя свободным."""
    if (report['coverage'].get('year_preview') is not True or
            not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', report['asof'])):
        raise ValueError('Ожидались итоги текущего года.')
    return _save_numbered(output.parent, 'Итоги ' + report['asof'][:4],
                          render_html(report).encode('utf-8'), reserved=output.name)


def save_report(report, output=None) -> Path:
    """Записывает файл только один раз, с закрытыми правами с момента создания."""
    path = Path(output).expanduser().absolute() if output is not None else None
    if path and path.suffix.lower() != '.html':
        raise ValueError('Укажите файл с расширением .html.')
    html = render_html(report).encode('utf-8')
    if path is None:
        return _save_numbered(_private_folder(), 'Разбор почты', html)
    write_new_file(path, html)
    return path
