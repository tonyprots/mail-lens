"""Анализ локальных подтверждений платежей, возвратов и платных подписок."""

from datetime import date

from .extract import extract
from .ledger import operations
from .subscriptions import subscriptions


def analyze(messages: list[dict], today: str | None = None) -> dict:
    """Результат на указанную дату включительно. Вход уже прошёл нормализацию."""
    cutoff = date.fromisoformat(today) if today else date.today()
    seen = set()
    rows = []
    for message in messages:
        if message['id'] in seen or message['date'] > cutoff.isoformat():
            continue
        seen.add(message['id'])
        rows.append(extract(message))
    rows.sort(key=lambda r: (r.day, r.source))
    ledger = operations(rows, cutoff)
    return {'operations': ledger, 'subscriptions': subscriptions(rows, ledger, cutoff)}
