"""Возврат одного железнодорожного билета не отменяет весь маршрут."""
import unittest

from mail_lens.life import analyze


def ticket(number):
    return dict(id=number, sender="test@rzd.ru", date="2026-02-01",
                subject=f"Билет на поезд. Заказ № {number}",
                text="Казань — Пермь\nОтправление: 03.03.2026 10:00")


def notice(subject, text=""):
    return dict(id="notice", sender="test@rzd.ru", date="2026-02-02", subject=subject, text=text)


class RailRefundTests(unittest.TestCase):
    def test_denied_refund_does_not_cancel_booking(self):
        for subject, body in [
            ("Возврат билета № 12345 отклонён", ""),
            ("Возврат билета № 12345", "В возврате билета отказано."),
        ]:
            with self.subTest(subject=subject):
                result = analyze([ticket("12345"), notice(subject, body)])
                self.assertEqual([e["status"] for e in result["events"]], ["planned"])
                self.assertEqual(len(result["trips"]), 1)

    def test_return_status_applies_only_to_the_ticket_named_in_the_notice(self):
        for suffix, status in [(" на рассмотрении", "review"), ("", "cancelled")]:
            with self.subTest(suffix=suffix):
                result = analyze([ticket("12345"), ticket("12346"),
                                  notice("Возврат билета № 12345" + suffix)])
                self.assertEqual({e["order"]: e["status"] for e in result["events"]},
                                 {"12345": status, "12346": "planned"})
                trip, = result["trips"]
                self.assertEqual(trip["sources"], ["12346"])
