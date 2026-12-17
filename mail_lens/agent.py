"""Однократный разбор с готовым подключением или разовым входом через браузер."""
import os
import sys
import webbrowser
from contextlib import ExitStack, nullcontext
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic

from .connection import agent_connection
from .intake import InputError
from .mailbox import scan
from .server import prompt_connection
from .standalone import _private_folder, check_destination, save_report, write_new_file
from . import templates
from .yandex import YandexError, CertificateError, failure_code, mail_session


_REASONS = {
    'rate_limited': 'Яндекс временно ограничил запросы. Дождитесь восстановления квоты.',
    'access_denied': 'Почта отклонила доступ. Проверьте ящик и права на чтение.',
    'certificate_failed': CertificateError.message,
    'connection_failed': 'Связь с Почтой прервалась. Проверьте подключение к интернету.',
    'schema_failed': 'Формат ответа Почты изменился. Проверьте, есть ли обновление программы.',
    'mail_failed': 'Не удалось получить ответ от Яндекс Почты.',
    'read_errors': 'Некоторые тексты недоступны.',
    'read_status_unknown': 'Для части писем неизвестна отметка о прочтении. Их тексты пропущены.',
    'partial': 'Получена только часть заголовков.',
    'save_failed': 'Проверьте доступ к папке и свободное место.',
    'cancelled': 'Сбор остановлен.',
    'connection_unavailable': 'Проверьте подключение к Яндекс Почте и права на чтение.',
}


def _resume(checkpoint):
    if not checkpoint or not checkpoint.index:
        return 'none'
    return 'limited' if checkpoint.limited else 'resume'


def _notice(code, resume, *, coverage=None, progress=False):
    """Метки и счётчики не содержат полей из писем или ответа сервера."""
    if coverage is None:
        print('MAIL_LENS_FAILED', code, resume, file=sys.stderr)
        print('Отчёт не создан.', _REASONS[code], file=sys.stderr)
    else:
        print('MAIL_LENS_PARTIAL', code, resume, file=sys.stderr)
        print('Сохранён неполный отчёт.', _REASONS[code], file=sys.stderr)
        if progress:
            if coverage.get('interrupted'):
                print('Проверено заголовков —', coverage.get('headers_unique', coverage.get('examined', 0)),
                      file=sys.stderr)
            elif 'body_planned' in coverage:
                print(f"Обработано текстов — {coverage.get('body_processed', 0)} из {coverage['body_planned']}. "
                      f"Из них восстановлено — {coverage.get('resumed', 0)}.", file=sys.stderr)
            if (coverage.get('newsletters_planned') and not coverage.get('interrupted')
                    and coverage.get('body_processed', 0) >= coverage.get('body_planned', 0)
                    and coverage['newsletters_processed'] < coverage['newsletters_planned']):
                print('Обработано рассылок —', coverage['newsletters_processed'], 'из',
                      coverage['newsletters_planned'], file=sys.stderr)
    if resume != 'none':
        if resume == 'limited':
            print('Удалось сохранить только часть промежуточных данных.', file=sys.stderr)
        print('Продолжение доступно с тем же подключением в течение суток с последней записи.', file=sys.stderr)


class Progress:
    """Раз в минуту сообщаем только этап и числа, даже если следующий ответ задержался."""
    def __init__(self):
        self.lock = Lock()
        self.stop = Event()
        self.worker = Thread(target=self.watch, daemon=True)
        self.stage, self.done, self.total = 'folders', None, 0
        self.started = self.changed = monotonic()
        self.baseline = 0

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.worker.join()

    def watch(self):
        while not self.stop.wait(60):
            try:
                self.emit()
            except (OSError, ValueError):
                # Закрытая консоль не должна мешать сохранению отчёта.
                return

    def __call__(self, stats):
        done, total = None, 0
        if stats.get('assembling'):
            stage = 'report'
        elif stats.get('interrupted') or stats.get('reading_stopped'):
            stage = None
        elif 'newsletters_planned' in stats:
            stage = 'lists'
            done = stats['newsletters_processed']
            total = stats['newsletters_planned']
        elif 'body_planned' in stats:
            stage = 'texts'
            done = stats.get('body_processed', stats.get('resumed', 0) + stats.get('body_requests', 0))
            total = stats['body_planned']
        elif stats.get('selecting') or 'priority_searches' in stats:
            stage = 'select'
        else:
            stage = 'headers'
            done = stats.get('headers_unique', stats.get('examined', 0))
            total = stats.get('total', 0)
        # После подсчёта писем в папках могли прийти новые.
        if done is not None and done >= total:
            if stage == 'headers':
                total = 0
            else:
                stage = None
        with self.lock:
            now = monotonic()
            if stage != self.stage:
                self.started, self.baseline = now, done or 0
            if stage != self.stage or done != self.done:
                self.changed = now
            self.stage, self.done, self.total = stage, done, total

    def emit(self):
        with self.lock:
            stage, done, total = self.stage, self.done, self.total
            now = monotonic()
            elapsed, idle = now - self.started, int(now - self.changed)
            completed = (done or 0) - self.baseline
        if not stage:
            return
        percent = minutes = '-'
        if done is not None and 0 < total <= sys.maxsize:
            percent = done * 100 // total
            if idle < 60 and elapsed >= 30 and completed >= 5:
                minutes = max(1, int(elapsed / 60 * (total - done) / completed + .5))
        print('MAIL_LENS_PROGRESS', stage, percent, minutes, done if done is not None else '-', idle,
              file=sys.stderr, flush=True)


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
        allow_prompt: bool = False, choose_account: bool = False, template_hints: bool = True,
        progress: bool = False, supplements=None, attachments: bool = True) -> None:
    """В stdout попадает только путь. Предупреждения и коды проверок идут отдельно."""
    with ExitStack() as cleanup:
        try:
            _run(texts, output, open_browser, audit_templates, allow_prompt, choose_account, cleanup,
                 template_hints, progress, supplements, attachments)
        except KeyboardInterrupt:
            print('Сбор остановлен.', file=sys.stderr)
            raise SystemExit(130) from None


def _run(texts, output, open_browser, audit_templates, allow_prompt, choose_account, cleanup,
         template_hints, progress, supplements, attachments):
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
        check_destination(output.parent)
    except OSError:
        raise SystemExit('Не удалось проверить сохранение отчёта. Выберите локальную папку с правом записи '
                         'и поддержкой жёстких ссылок. Сбор не начался.') from None
    options = {'template_counts': counts} if audit_templates else {}
    if template_hints:
        options['template_hints'] = hints
    if not attachments:
        options['attachments'] = False
    if supplements is not None:
        from .supplements import load_supplements
        try:
            options['refine_rows'] = load_supplements(supplements)
        except (InputError, OSError):
            print('Проверьте файл локальных уточнений. Сбор не начался.', file=sys.stderr)
            raise SystemExit(1) from None
    try:
        with mail_session(_connection(texts, allow_prompt, choose_account)) as client:
            if texts is None:
                from .checkpoint import Checkpoint
                checkpoint = Checkpoint(client)
                if checkpoint:
                    cleanup.callback(checkpoint.close)
                    options['checkpoint'] = checkpoint
            with Progress() if progress else nullcontext() as monitor:
                if monitor:
                    options['progress'] = monitor
                report = scan(client, max_bodies=texts, link=True, unsubscribe=True, **options)
        del client
    except KeyboardInterrupt:
        _notice('cancelled', _resume(checkpoint))
        raise SystemExit(130) from None
    except (InputError, YandexError) as error:
        code = failure_code(error) if isinstance(error, YandexError) else 'connection_unavailable'
        _notice(code, _resume(checkpoint))
        raise SystemExit(1) from None
    except Exception:
        _notice('mail_failed', _resume(checkpoint))
        raise SystemExit(1) from None
    coverage = report.get('coverage', {})
    stopped = coverage.get('interrupted') or coverage.get('reading_stopped')
    resume = _resume(checkpoint) if stopped else 'none'
    if stopped:
        coverage.update(partial=True, resume_available=resume!='none', resume_limited=resume=='limited')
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
        _notice('save_failed', _resume(checkpoint))
        print('Файл уже существует. Выберите другое имя для обзора.', file=sys.stderr)
        raise SystemExit(1) from None
    except Exception:
        _notice('save_failed', _resume(checkpoint))
        raise SystemExit(1) from None
    if checkpoint:
        checkpoint.close(complete=not stopped)
    print(path, flush=True)
    if coverage.get('partial'):
        code = next((name for name in _REASONS if coverage.get(name)), 'partial')
        _notice(code, resume, coverage=coverage, progress=progress)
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
    if open_browser:
        opened = False
        try:
            opened = webbrowser.open(path.as_uri())
        except Exception:
            pass
        if not opened:
            print('Обзор сохранён. Откройте HTML-файл в браузере.', file=sys.stderr)
    if stopped:
        raise SystemExit(3)
