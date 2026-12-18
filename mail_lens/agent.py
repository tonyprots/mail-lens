"""Однократный разбор с готовым подключением или разовым входом через браузер."""
import os
import sys
import webbrowser
from contextlib import ExitStack
from math import ceil
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic

from .completion import PAUSE_MESSAGES, body_errors, pause_reason
from .connection import CONNECTION_MESSAGES, ConnectionProblem, MissingConnection, agent_connection, check_mail_tls
from .intake import InputError
from .mailbox import scan
from .server import prompt_connection
from .standalone import _private_folder, check_destination, save_report, save_year_report, write_new_file
from . import completion, templates
from .yandex import YandexError, CertificateError, failure_code, mail_session, SCHEMA_REASONS, SCHEMA_STAGES


_REASONS = {
    **PAUSE_MESSAGES,
    **CONNECTION_MESSAGES,
    'connection_skipped': 'Из-за сбоя связи не удалось получить отдельные тексты.',
    'schema_skipped': 'Программа пропустила отдельные тексты, которые не удалось надёжно разобрать.',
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


def _notice(code, resume, *, coverage=None, progress=False, paused=False, retry_after=None):
    """Метки и счётчики не содержат полей из писем или ответа сервера."""
    if coverage is not None:
        retry_after = coverage.get('retry_after', retry_after)
    reason = completion.pause_message(code, retry_after) if code == 'rate_limited' else _REASONS[code]
    if coverage is None:
        print('MAIL_LENS_FAILED', code, resume, file=sys.stderr)
        print('Отчёт не создан.', reason, file=sys.stderr)
    else:
        print('MAIL_LENS_PAUSED' if paused else 'MAIL_LENS_PARTIAL', code, resume, file=sys.stderr)
        print('Сбор приостановлен.' if paused else 'Обзор сохранён.', reason, file=sys.stderr)
        if progress:
            done, planned = coverage.get('body_processed', 0), coverage.get('body_planned', 0)
            if coverage.get('interrupted') or coverage.get('headers_stopped'):
                print('Проверено заголовков —', coverage.get('headers_unique', coverage.get('examined', 0)),
                      file=sys.stderr)
            elif code == 'many_read_errors':
                print('Писем с ошибкой чтения —', body_errors(coverage), 'из', planned, file=sys.stderr)
            elif coverage.get('files_processed', 0) < coverage.get('files_planned', 0):
                print('Проверено писем с вложениями —', coverage.get('files_processed', 0), 'из',
                      coverage['files_planned'], file=sys.stderr)
            elif done >= planned and coverage.get('newsletters_processed', 0) < coverage.get('newsletters_planned', 0):
                print('Обработано рассылок —', coverage.get('newsletters_processed', 0), 'из',
                      coverage['newsletters_planned'], file=sys.stderr)
            elif planned:
                # В обработанные входят и письма, для которых текст недоступен.
                counts = [f'Обработано писем — {done} из {planned}.']
                if 'bodies' in coverage:
                    counts.append(f"Получено текстов — {coverage['bodies']}.")
                if coverage.get('resumed'):
                    counts.append(f"Из прошлого запуска восстановлено записей — {coverage['resumed']}.")
                if done < planned:
                    counts.append(f'Осталось обработать — {planned - done}.')
                print(*counts, file=sys.stderr)
            for stage in SCHEMA_STAGES:
                if coverage.get('schema_at_' + stage) is True:
                    print('MAIL_LENS_SCHEMA', stage, file=sys.stderr)
            if coverage.get('schema_at_identity') is True:
                for reason in SCHEMA_REASONS:
                    if coverage.get('schema_reason_' + reason) is True:
                        print('MAIL_LENS_SCHEMA_REASON', reason, file=sys.stderr)
    if resume != 'none':
        if resume == 'limited':
            print('Для продолжения сохранилась только часть данных. Остальные придётся запросить заново.',
                  file=sys.stderr)
        print('Можно продолжить с тем же подключением в течение суток с последней записи.', file=sys.stderr)
    elif paused:
        print('Данных для продолжения нет. При следующем запуске сбор начнётся заново.', file=sys.stderr)


class Progress:
    """Один таймер на весь сбор. Смена этапа не порождает лишних сообщений."""
    def __init__(self, *, chat=False):
        self.interval = 720 if chat else 60
        self.lock = Lock()
        self.stop = Event()
        self.worker = Thread(target=self.watch, daemon=True)
        self.stage, self.done, self.total = 'folders', None, 0
        self.started = self.changed = monotonic()
        self.baseline = 0
        self.wait_until = None

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        if self.stop.is_set():
            return
        self.stop.set()
        self.worker.join()

    def watch(self):
        delay = 60
        while not self.stop.wait(delay):
            delay = self.interval
            try:
                self.emit()
            except (OSError, ValueError):
                # Закрытая консоль не должна мешать сохранению отчёта.
                return

    def quota_wait(self, seconds):
        if type(seconds) is not int or not 0 <= seconds <= sys.maxsize:
            return
        with self.lock:
            if seconds:
                self.wait_until = monotonic() + seconds
            elif self.wait_until is not None:
                # Очередь прежняя, темп после паузы измеряем заново.
                self.wait_until = None
                self.started = self.changed = monotonic()
                self.baseline = self.done or 0
        if seconds:
            try:
                print(f'MAIL_LENS_WAIT rate_limited {seconds}', file=sys.stderr, flush=True)
            except (OSError, ValueError):
                pass

    def __call__(self, stats):
        if 'quota_wait' in stats:
            self.quota_wait(stats['quota_wait'])
            return
        done, total = None, 0
        if stats.get('saving'):
            stage = 'saving'
        elif stats.get('year_assembling'):
            stage = 'year_report'
        elif stats.get('assembling'):
            stage = 'report'
        elif stats.get('interrupted') or stats.get('reading_stopped'):
            stage = None
        elif stats.get('recent_headers'):
            stage, done = 'recent_headers', stats['headers_unique']
        elif stats.get('scanning_headers'):
            stage, done, total = 'headers', stats['headers_unique'], stats.get('total', 0)
        elif stats.get('selecting'):
            stage = 'select'
            done, total = stats.get('selection_processed'), stats.get('selection_total', 0)
            if done is not None and done >= total:
                done, total = None, 0
        elif 'newsletters_planned' in stats:
            stage = 'lists'
            done = stats['newsletters_processed']
            total = stats['newsletters_planned']
        elif 'files_planned' in stats:
            stage = 'files'
            done, total = stats['files_processed'], stats['files_planned']
        elif 'stage_planned' in stats:
            stage = 'history' if stats['reading_history'] else 'year'
            done, total = stats['stage_processed'], stats['stage_planned']
        elif 'body_planned' in stats:
            stage = 'texts'
            done = stats.get('body_processed', stats.get('resumed', 0) + stats.get('body_requests', 0))
            total = stats['body_planned']
        elif 'priority_searches' in stats:
            stage = 'select'
        else:
            stage = 'headers'
            done = stats.get('headers_unique', stats.get('examined', 0))
            total = stats.get('total', 0)
        # После подсчёта писем в папках могли прийти новые.
        if done is not None and done >= total:
            if stage in ('headers','recent_headers'):
                total = 0
            elif total > 0:
                stage = 'year_report' if stage == 'year' else 'report'
                done, total = None, 0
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
            wait_until = self.wait_until
            elapsed, idle = now - self.started, int(now - self.changed)
            completed = (done or 0) - self.baseline
        if wait_until is not None:
            left = ceil(wait_until - now)
            if left > 0:
                print(f'MAIL_LENS_WAIT rate_limited {left}', file=sys.stderr, flush=True)
            return
        if not stage:
            return
        percent = minutes = '-'
        if done is not None and 0 < total <= sys.maxsize:
            percent = done * 100 // total
            if idle < 60 and elapsed >= 30 and completed >= 5:
                minutes = max(1, int(elapsed / 60 * (total - done) / completed + .5))
        print(f"MAIL_LENS_PROGRESS {stage} {percent} {minutes} {done if done is not None else '-'} {idle}",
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


def _open_file(path):
    try:
        return webbrowser.open(path.as_uri())
    except Exception:
        return False


def _progress_notice(message):
    try:
        sys.stderr.write(message + '\n')
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


def _publish_year(report, output, default_folder, open_browser, progress):
    try:
        if default_folder and _private_folder() != output.parent:
            raise PermissionError
        path = save_year_report(report, output)
    except Exception:
        _progress_notice('MAIL_LENS_YEAR_SAVE_FAILED' if progress else
                         'Не удалось сохранить итоги года отдельно. Сбор продолжается.')
        return
    if progress:
        _progress_notice(f'MAIL_LENS_YEAR_FILE {path.name}')
    if not open_browser:
        return

    def failed():
        _progress_notice('MAIL_LENS_YEAR_OPEN_FAILED' if progress else
                         f'Откройте «{path.name}» в папке с обзорами.')

    def launch():
        if not _open_file(path):
            failed()

    # Команда запуска браузера может ждать закрытия вкладки.
    try:
        Thread(target=launch, daemon=True).start()
    except RuntimeError:
        failed()


def _keep_draft(report, output, default_folder):
    """Если продолжать не из чего, сохраняем уже найденные записи отдельно от итогов."""
    try:
        if default_folder and _private_folder() != output.parent:
            raise PermissionError
        for number in range(1, 10001):
            suffix = '' if number == 1 else f' ({number})'
            draft = output.with_name(f'Черновик — {output.stem}{suffix}.html')
            if os.path.lexists(draft):
                continue
            try:
                save_report(report, output=draft)
            except FileExistsError:
                continue
            print(f'В папке для обзора оставлен черновик без пароля «{draft.name}».', file=sys.stderr)
            return
    except Exception:
        # Ошибка записи не должна заменить причину остановки или раскрыть данные.
        pass
    print('Не удалось сохранить черновик.', file=sys.stderr)


def _show_verification(coverage):
    if coverage.get('evidence_failed'):
        print('MAIL_LENS_VERIFY evidence_failed=1', file=sys.stderr)
        return
    fields = []
    for group in ('amounts', 'dates', 'orders'):
        for result in ('matched', 'conflict', 'unknown'):
            name = group + '_' + result
            value = coverage.get(name)
            if type(value) is int and value >= 0:
                fields.append(f'{name}={value}')
    if fields:
        print('MAIL_LENS_VERIFY', *fields, file=sys.stderr)


def _connection(texts, allow_prompt, choose_account, skip_unread=False, attachments=True):
    """Запрашиваем вход только до чтения писем, без повторного сбора при ошибке."""
    if not choose_account:
        try:
            return agent_connection()
        except MissingConnection:
            if not allow_prompt:
                raise
    check_mail_tls()
    options = {}
    if skip_unread:
        options['skip_unread'] = True
    if not attachments:
        options['attachments'] = False
    return prompt_connection(texts, **options)


def run(texts: int | None, output: Path | None, *, open_browser: bool, audit_templates: bool = False,
        allow_prompt: bool = False, choose_account: bool = False, template_hints: bool = True,
        progress: bool = False, supplements=None, attachments: bool = True, skip_unread: bool = False,
        chat_progress: bool = False) -> None:
    """В stdout попадает только путь. Предупреждения и коды проверок идут отдельно."""
    with ExitStack() as cleanup:
        try:
            _run(texts, output, open_browser, audit_templates, allow_prompt, choose_account, cleanup,
                 template_hints, progress, supplements, attachments, skip_unread, chat_progress)
        except KeyboardInterrupt:
            print('Сбор остановлен.', file=sys.stderr)
            raise SystemExit(130) from None


def _run(texts, output, open_browser, audit_templates, allow_prompt, choose_account, cleanup,
         template_hints, progress, supplements, attachments, skip_unread, chat_progress):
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
    if skip_unread:
        options['skip_unread'] = True
    if supplements is not None:
        from .supplements import load_supplements
        try:
            options['refine_rows'] = load_supplements(supplements)
        except (InputError, OSError):
            print('Проверьте файл локальных уточнений. Сбор не начался.', file=sys.stderr)
            raise SystemExit(1) from None
    try:
        with mail_session(_connection(texts, allow_prompt, choose_account, skip_unread, attachments)) as client:
            if texts is None:
                from .checkpoint import Checkpoint
                checkpoint = Checkpoint(client)
                if checkpoint:
                    cleanup.callback(checkpoint.close)
                    options['checkpoint'] = checkpoint
                    options['skip_paused_report'] = True

                def preview(report):
                    _publish_year(report, output, default_folder, open_browser, progress)

                options['year_preview'] = preview
            monitor = cleanup.enter_context(Progress(chat=chat_progress)) if progress else None
            if monitor:
                options['progress'] = monitor
            report = scan(client, max_bodies=texts, link=True, unsubscribe=True, **options)
        del client
    except KeyboardInterrupt:
        _notice('cancelled', _resume(checkpoint))
        raise SystemExit(130) from None
    except ConnectionProblem as error:
        _notice(error.code, _resume(checkpoint))
        raise SystemExit(1) from None
    except (InputError, YandexError) as error:
        code = failure_code(error) if isinstance(error, YandexError) else 'connection_unavailable'
        _notice(code, _resume(checkpoint), retry_after=getattr(error, 'retry_after', None))
        raise SystemExit(1) from None
    except Exception:
        _notice('mail_failed', _resume(checkpoint))
        raise SystemExit(1) from None
    coverage = report.get('coverage', {})
    if progress:
        for stage, field in (('body', 'connection_skipped'), ('attachment', 'attachment_connection_skipped'),
                             ('newsletter', 'newsletter_connection_skipped')):
            count = coverage.get(field)
            if type(count) is int and count > 0:
                _progress_notice(f'MAIL_LENS_SKIPPED {stage} {count}')
    if texts is None and (code := pause_reason(coverage)):
        if monitor:
            monitor.close()
        resume = _resume(checkpoint)
        _notice(code, resume, coverage=coverage, progress=progress, paused=True)
        if resume == 'none':
            coverage.update(partial=True, resume_available=False, resume_limited=False)
            _keep_draft(report, output, default_folder)
        raise SystemExit(3)
    stopped = coverage.get('interrupted') or coverage.get('reading_stopped')
    if stopped:
        coverage.update(partial=True, resume_available=False, resume_limited=False)
    if monitor:
        monitor(dict(saving=True))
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
        checkpoint.close(complete=True)
    if monitor:
        monitor.close()
    print(path, flush=True)
    if progress:
        _show_verification(coverage)
    if coverage.get('partial'):
        code = next((name for name in _REASONS if coverage.get(name)), 'partial')
        _notice(code, 'none', coverage=coverage, progress=progress)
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
    if open_browser and not _open_file(path):
        print('Обзор сохранён. Откройте HTML-файл в браузере.', file=sys.stderr)
    if stopped:
        raise SystemExit(3)
