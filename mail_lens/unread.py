"""Чтение служебного письма с проверкой, что оно осталось непрочитанным."""
from .yandex import (_BODY_FIELDS, _GET, _IdentityError, _MessageFormat, _TextUnavailable, RateLimitError, TemporaryError,
                     _check_message_wrappers, _identifier, _key, _single_item)


def confirmed(raw, mid, *, require_status=True, read=False):
    """Требуем явные идентификатор и статус без расхождений между слоями."""
    if not require_status and not isinstance(raw, dict):
        return True
    pending = [raw]
    identity = status = False
    while pending:
        layer = pending.pop()
        if not isinstance(layer, dict):
            return False
        for key, value in layer.items():
            name = _key(key)
            if name in ('id', 'mid', 'messageid', 'mailid'):
                if _identifier(value) != mid:
                    return False
                identity = True
            elif name in ('read', 'isread', 'seen', 'isseen', 'unread', 'isunread'):
                expected = not read if 'unread' in name else read
                if value is not expected:
                    return False
                status = True
            elif (name == 'metadata' or name in _BODY_FIELDS) and isinstance(value, dict):
                pending.append(value)
            elif name == 'items':
                if not isinstance(value, list) or len(value) != 1:
                    return False
                pending.extend(value)
    return (identity and status) or not require_status


def allowed(api, row):
    return (getattr(api, 'preserves_unread', False) is True and _GET in api._tools
            and row.get('is_read') is False and row.get('_unread_candidate') is True
            and not row.get('sent') and not row.get('medical'))


def usable(row):
    return row.get('is_read') is True or row.get('_unread_verified') is True


def fetch(api, row, args, stats):
    """При расхождении запрещаем следующие чтения непрочитанных в этом проходе."""
    mid = row['id']
    params = api._schema(_GET).arguments(message=mid)

    def metadata():
        try:
            result = api._call(_GET, params)
            _single_item(result, mid)
        except TemporaryError:
            stats.update(unread_stopped=True, partial=True)
            raise
        return result if confirmed(result, mid) else None

    attempt = 0
    while metadata() is not None:
        stats['body_requests'] += 1
        # У каждого чтения своя пара проверок, в том числе у отложенного.
        try:
            raw = api.read_once(args)
            _check_message_wrappers(raw, mid=mid)
        except RateLimitError as error:
            # После паузы проверяем статус заново до запроса текста. Если
            # лимит сработал на самой проверке, повторяем только метаданные.
            api.wait_for_quota(error, attempt)
            attempt += 1
            continue
        except (_MessageFormat, _IdentityError, TemporaryError) as error:
            # Сервер мог выполнить запрос, даже если ответ не дошёл.
            try:
                if metadata() is None:
                    stats.update(unread_stopped=True, partial=True)
            except TemporaryError:
                # Сбой контрольного запроса не отменяет конфликт ID.
                raise error from None
            raise
        except _TextUnavailable:
            # Как и при явном null в ответе, после повторной сверки статуса
            # можно обработать билет, доступный только в метаданных.
            raw = {'id': mid, 'body': None}
        meta = metadata()
        if meta is not None and confirmed(raw, mid, require_status=False):
            stats['unread_checked'] = stats.get('unread_checked', 0) + 1
            row['_unread_verified'] = True
            return raw, meta
        stats['unread_stopped'] = True
        break
    else:
        if attempt:
            stats['unread_stopped'] = True
        stats['read_status_unknown'] = stats.get('read_status_unknown', 0) + 1
    stats['partial'] = True
    stats['unread_skipped'] = stats.get('unread_skipped', 0) + 1
    return None, None
