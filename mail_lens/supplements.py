"""Вложения из явно выбранной владельцем локальной копии писем."""
from collections import Counter
from pathlib import Path

from . import health, newsletters, templates
from .attachments import checked_texts
from .intake import InputError, read_local
from .mailbox import category


def _identity(row):
    subject = templates.redact_booking(row)['subject'].removesuffix(' [вложение]')
    return newsletters.address(row['sender']), row['date'], ' '.join(subject.split())


def load_supplements(path):
    """Совпадение должно быть единственным с обеих сторон. Тело письма не заменяем."""
    try:
        source = Path(path).expanduser()
        kind = source.suffix.lower().lstrip('.')
        if kind not in ('eml', 'mbox') or source.is_symlink() or not source.is_file():
            raise ValueError
        with source.open('rb') as stream:
            copies = read_local(stream.read(16_000_001), kind)
    except (OSError, RuntimeError, ValueError):
        raise InputError('Для вложений выберите доступный файл EML или MBOX до 16 МБ.') from None
    prepared = {}
    for copy in copies:
        if not copy or health.is_health(copy):
            continue
        key = _identity(copy)
        prepared[key] = () if key in prepared else copy.get('_attachment_texts', ())
    if not any(prepared.values()):
        raise InputError('В файле нет однозначных билетов или броней с доступным текстом вложения.')

    def refine(rows):
        candidates = [row for row in rows if row.get('is_read') is True and not row.get('sent')
                      and not row.get('medical') and category(row) in ('trips', 'film')]
        counts = Counter(map(_identity, candidates))
        for row in candidates:
            key = _identity(row)
            if counts[key] != 1 or not prepared.get(key):
                continue
            existing = tuple(row.get('_attachment_texts', ()))
            merged = tuple(dict.fromkeys(existing + prepared[key]))
            texts = checked_texts(merged)
            if texts and len(texts) == len(merged):
                row['_attachment_texts'] = texts
                row.pop('_attachment_missing', None)
                row['_supplemented'] = True

    return refine
