"""Однократный разбор с готовым подключением или разовым входом через браузер."""
import os
import sys
import webbrowser
from contextlib import ExitStack
from pathlib import Path

from .connection import agent_connection
from .intake import InputError
from .mailbox import scan
from .server import prompt_connection
from .standalone import _private_folder, save_report, write_new_file
from . import templates
from .yandex import YandexError, CertificateError, RateLimitError, TemporaryError, mail_session


def output_path(value: str | None) -> Path | None:
    """Проверяем путь до чтения почты. Сам файл создаётся исключительно в save_report."""
    if value is None:
        return None
    try:
        path = Path(value).expanduser().absolute()
        if path.suffix.lower() != '.html' or not str(path).isprintable():
            raise InputError('Укажите имя файла с расширением .html.')
        if not path.parent.is_dir() or not os.access(path.parent, os.W_OK | os.X_OK):
            raise InputError('Выберите существующую папку, в которую можно записать обзор.')
        for folder in path.resolve().parents:
            if (folder.name=='.git' or os.path.lexists(folder/'.git')
                    or (folder/'build_pyz.py').is_file() and (folder/'mail_lens').is_dir()):
                raise InputError('Сохраните личный обзор вне исходников и репозитория Git.')
        if path.is_symlink() or path.exists():
            raise InputError('Файл уже существует. Выберите другое имя для обзора.')
    except (OSError, RuntimeError):
        raise InputError('Проверьте путь к файлу обзора.') from None
    return path


def _choose_output(output: Path | None, audit: bool) -> Path:
    """Выбираем свободное имя или пару имён до обращения к почте."""
    if output is not None:
        if audit and os.path.lexists(output.with_suffix('.templates.json')):
            raise FileExistsError
        return output
    try:
        folder = _private_folder()
    except FileExistsError:
        # Имя каталога занято файлом. Выбор другого имени HTML здесь не поможет.
        raise NotADirectoryError from None
    for n in range(1, 10001):
        suffix = '' if n == 1 else f' ({n})'
        path = folder / f'Разбор почты{suffix}.html'
        if not os.path.lexists(path) and not (audit and os.path.lexists(path.with_suffix('.templates.json'))):
            return path
    raise FileExistsError


def _connection(texts, allow_prompt, choose_account):
    """Запрашиваем вход только до чтения писем, без повторного сбора при ошибке."""
    if not choose_account:
        try:
            return agent_connection()
        except InputError:
            if not allow_prompt:
                raise
    return prompt_connection(texts)


def run(texts: int | None, output: Path | None, *, open_browser: bool, audit_templates: bool = False,
        allow_prompt: bool = False, choose_account: bool = False, template_hints: bool = True) -> None:
    """В stdout попадает только путь. Предупреждения и коды проверок идут отдельно."""
    with ExitStack() as cleanup:
        try:
            _run(texts, output, open_browser, audit_templates, allow_prompt, choose_account, cleanup, template_hints)
        except KeyboardInterrupt:
            print('Сбор остановлен.', file=sys.stderr)
            raise SystemExit(130) from None


def _run(texts, output, open_browser, audit_templates, allow_prompt, choose_account, cleanup, template_hints):
    counts = []
    hints = set()
    checkpoint = None
    default_folder = output is None
    try:
        output = _choose_output(output, audit_templates)
    except FileExistsError:
        print('Файл сводки уже существует. Выберите другое имя для обзора.', file=sys.stderr)
        raise SystemExit(1) from None
    except OSError:
        print('Проверьте ~/.mail-lens и ~/.mail-lens/reports. Нужны ваши папки без символических ссылок '
              'с правом записи и доступом только для владельца (0700 в macOS и Linux).', file=sys.stderr)
        raise SystemExit(1) from None
    try:
        options = {'template_counts': counts} if audit_templates else {}
        if template_hints:
            options['template_hints'] = hints
        with mail_session(_connection(texts, allow_prompt, choose_account)) as client:
            if texts is None:
                from .checkpoint import Checkpoint
                checkpoint = Checkpoint(client)
                if checkpoint:
                    cleanup.callback(checkpoint.close)
                    options['checkpoint'] = checkpoint
            report = scan(client, max_bodies=texts, link=True, unsubscribe=True, **options)
        del client
    except CertificateError:
        print(CertificateError.message, file=sys.stderr)
        raise SystemExit(1) from None
    except RateLimitError:
        print('Яндекс временно ограничил запросы. Повторите сбор позже.',file=sys.stderr)
        raise SystemExit(1) from None
    except TemporaryError:
        print('Связь с Почтой прервалась. Повторите сбор, когда связь восстановится.',file=sys.stderr)
        raise SystemExit(1) from None
    except (InputError, YandexError):
        print('Не удалось получить письма. Проверьте доступ к Яндекс Почте и права на чтение.',
              file=sys.stderr)
        raise SystemExit(1) from None
    except Exception:
        print('Не удалось завершить разбор Яндекс Почты.', file=sys.stderr)
        raise SystemExit(1) from None
    try:
        if default_folder and _private_folder() != output.parent:
            raise PermissionError
        for attempt in range(10):
            try:
                path = save_report(report, output=output)
                break
            except FileExistsError:
                # Второй запуск мог занять выбранное имя, пока шёл сбор.
                if attempt == 9 or not default_folder or not os.path.lexists(output):
                    raise
                output = _choose_output(None, audit_templates)
    except FileExistsError:
        print('Файл уже существует. Выберите другое имя для обзора.', file=sys.stderr)
        raise SystemExit(1) from None
    except Exception:
        print('Не удалось сохранить обзор. Проверьте доступ к папке и свободное место.', file=sys.stderr)
        raise SystemExit(1) from None
    coverage = report.get('coverage', {})
    stopped = coverage.get('interrupted') or coverage.get('reading_stopped')
    if coverage.get('rate_limited'):
        print('Яндекс временно ограничил запросы. Сбор остановлен.', file=sys.stderr)
    if checkpoint:
        saved = bool(checkpoint.index)
        checkpoint.close(complete=not stopped)
        if stopped and saved and not checkpoint.failed:
            print('Чтобы продолжить, запустите сбор с тем же подключением в течение суток.',file=sys.stderr)
    print(path, flush=True)
    if coverage.get('template_check_failed'):
        print('Обзор сохранён. Не все форматы удалось проверить.', file=sys.stderr)
    if hints:
        from .template_checks import safe_codes
        codes = safe_codes(hints)
        if codes:
            print('MAIL_LENS_CHECK', *codes, file=sys.stderr)
    if audit_templates:
        try:
            payload = templates.encode(counts)
            write_new_file(path.with_suffix('.templates.json'), payload)
        except Exception:
            print('Обзор сохранён. Не удалось сохранить сводку по шаблонам.', file=sys.stderr)
            raise SystemExit(1) from None
    if report.get('coverage', {}).get('partial'):
        print('В обзор попала только часть доступных писем.', file=sys.stderr)
    if open_browser:
        try:
            if webbrowser.open(path.as_uri()):
                return
        except Exception:
            pass
        print('Обзор сохранён. Откройте HTML-файл в браузере.', file=sys.stderr)
