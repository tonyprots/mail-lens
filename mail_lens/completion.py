"""Когда при полном сборе ещё рано показывать итоги."""
import sys

from .yandex import CertificateError, RateLimitError, failure_code, record_schema_stage


PAUSE_MESSAGES = {
    'unread_stopped': 'Не удалось подтвердить, что письмо осталось непрочитанным. Остальные непрочитанные пропущены.',
    'rate_limited': 'Яндекс временно ограничил запросы. Срок ожидания неизвестен. Попробуйте позже.',
    'access_denied': 'Почта отклонила доступ. Проверьте ящик и права на чтение.',
    'certificate_failed': CertificateError.message,
    'connection_failed': 'Связь с Почтой прервалась.',
    'schema_failed': 'Не удалось надёжно разобрать ответ Почты. Для диагностики достаточно кода ошибки и этапа. '
                     'Письма и токен передавать не нужно.',
    'mail_failed': 'Не удалось получить ответ от Яндекс Почты.',
    'headers_stopped': 'Почта вернула повторную страницу без новых заголовков.',
    'headers_missing': 'Не удалось получить все страницы с заголовками писем.',
    'queue_stopped': 'Не все выбранные письма удалось обработать.',
    'many_read_errors': 'Не удалось получить тексты большинства выбранных писем.',
}


def pause_message(code, retry_after=None):
    if code=='rate_limited' and type(retry_after) is int and 0<retry_after<=sys.maxsize:
        return f'Яндекс временно ограничил запросы. Повторите попытку не раньше чем через {retry_after} с.'
    return PAUSE_MESSAGES[code]


def record_failure(coverage, error):
    record_schema_stage(coverage,error)
    coverage[failure_code(error)]=True
    if isinstance(error,RateLimitError) and type(error.retry_after) is int and 0<error.retry_after<=sys.maxsize:
        coverage['retry_after']=error.retry_after


def body_errors(coverage):
    # В общий счётчик входят и ошибки проверки рассылок.
    # Если разбиения нет, учитываем только несомненные ошибки в очереди писем.
    if 'body_read_errors' in coverage:
        return coverage['body_read_errors']
    return max(0, coverage.get('read_errors', 0) - coverage.get('newsletters_processed', 0))


def pause_reason(coverage):
    """Один пропуск или изменение числа писем в папке не означают остановку."""
    if any(coverage.get(name) for name in ('interrupted', 'headers_stopped', 'reading_stopped', 'unread_stopped')):
        return next((name for name in PAUSE_MESSAGES if coverage.get(name)), 'queue_stopped')
    if any(coverage.get(stage+'_processed', 0) < coverage.get(stage+'_planned', 0)
           for stage in ('files', 'body', 'newsletters')):
        return 'queue_stopped'
    planned, errors = coverage.get('body_planned', 0), body_errors(coverage)
    if planned and errors > 1 and errors * 2 > planned:
        return 'many_read_errors'
    return None
