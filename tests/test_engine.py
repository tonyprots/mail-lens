"""Проверки на границах разделов, все письма вымышлены."""

from copy import deepcopy
from email.message import EmailMessage
import json
import unittest

from mail_lens import engine, health, intake, newsletters

ASOF = "2026-12-13"


def letter(key, subject, text="", *, sender="notice@sample.example", day="2026-02-01"):
    return {"id": key, "sender": sender, "subject": subject, "date": day, "text": text}


def report(rows, **kwargs):
    return engine.report(rows, today=ASOF, **kwargs)


def receipt(key="pay", sender="notice@sample.example"):
    return letter(key, "Заказ № AB-123 оплачен", "Итого 800 ₽. ФН 123456, ФД 1234, ФП 3199.",
                  sender=sender, day="2026-03-01")


def wire_message():
    msg = EmailMessage()
    msg["From"] = "Example <sender@sample.example>"
    msg["Subject"] = "Билеты в кино"
    msg["Message-ID"] = "<synthetic@sample.example>"
    msg["Date"] = "Sun, 1 Feb 2026 23:34:12 +0300"
    msg.set_content("Фильм: Полдень\nСеанс: 12.02.2026 20:05")
    msg.add_alternative("<p>Не выбирать эту часть</p>", subtype="html")
    msg.add_attachment(b"do-not-extract", maintype="application", subtype="pdf", filename="ticket.pdf")
    return msg.as_bytes()


class LocalInputTests(unittest.TestCase):
    def test_local_import_without_message_id_reaches_order_and_ride_details(self):
        from mail_lens import engine, insights
        from email.message import EmailMessage
        email = EmailMessage()
        email['Subject'] = 'Your bike ride receipt'
        email['From'] = 'billing@ride-test.example'
        email['Date'] = 'Sun, 1 Feb 2026 20:00:00 +0300'
        email.set_content('Ride ID 5678. Vehicle type: bike. Duration 12 min. Distance 3 km. Total 2 EUR.')
        order = dict(subject='Заказ № 829411 доставлен',sender='orders@local-shop.example',date='2026-02-02')
        rows = intake.read_local(email.as_bytes(), 'eml')
        rows += intake.read_local(json.dumps([order, order]).encode(), 'json')
        data = insights.decorate(engine.report(rows,today='2026-03-01'),rows)
        self.assertEqual(data['coverage']['repeated'], 1)
        self.assertEqual(len(data['shopRecords']), 1)
        self.assertEqual(len(data['cityRides']), 1)
        self.assertEqual(set(data['sources']), {intake.normalize(row)['id'] for row in rows})
        self.assertFalse(data.get('mailLinks'))

    def test_json_single_object_envelope_array_and_utf8_bom(self):
        row = letter("m", "Заказ")
        for value in (row, [row], {"messages": [row]}):
            data = json.dumps(value, ensure_ascii=False).encode("utf-8-sig")
            self.assertEqual(intake.read_local(data, "json"), [row])

    def test_unknown_format_empty_or_large_input_rejected(self):
        for data, format_name in [(b"", "zip"), (b"[]", "json"), (b"null", "json"),
                                  (b'{"messages":42}', "json"), (b"no separator", "mbox"),
                                  (b"[" + b"{}," * 5000 + b"{}]", "json"),
                                  (b"x" * 4_000_001, "eml"), (b"x" * 16_000_001, "json")]:
            with self.subTest(format_name=format_name, length=len(data)):
                with self.assertRaises(intake.InputError):
                    intake.read_local(data, format_name)

    def test_mail_uses_plain_text_and_skips_actual_attachments(self):
        message, = intake.read_local(wire_message(), "eml")
        normalized = intake.normalize(message)
        self.assertIn("Полдень", normalized["text"])
        self.assertNotIn("эту часть", normalized["text"])
        self.assertNotIn("do-not-extract", str(message))
        self.assertIn("[вложение]", normalized["subject"])
        self.assertEqual(normalized["date"], "2026-02-01")
        self.assertNotIn("synthetic", normalized["id"])

    def test_mbox_keeps_mail_boundaries_and_detects_repeated_message_id(self):
        block = b"From user@example.org Sun Feb 01 23:34:12 2026\n" + wire_message() + b"\n"
        rows = intake.read_local(block * 2, "mbox")
        self.assertEqual(len(rows), 2)
        coverage = report(rows)["coverage"]
        self.assertEqual((coverage["selected"], coverage["repeated"]), (1, 1))

    def test_invalid_eml_date_never_exposes_user_supplied_header(self):
        with self.assertRaises(intake.InputError) as caught:
            intake.read_local(b"Date: secret-fixture\n\nhello", "eml")
        self.assertNotIn("secret-fixture", str(caught.exception))

    def test_normalization_extracts_visible_text_and_preserves_rows(self):
        body = ("<html><head><title>не показывать</title></head><body>"
                "<script>не показывать</script><style>не показывать</style>"
                "<iframe src='https://invalid.example'>не показывать</iframe>"
                "<p>Казань &amp; Москва</p><tr><td>Билет</td><td>100 ₽</td></tr></body></html>")
        self.assertEqual(intake.text_only(body), "Казань & Москва\nБилет 100 ₽")
        self.assertLessEqual(len(intake.text_only("я" * 125_000)), 48_000)

    def test_missing_external_id_falls_back_to_normalized_content(self):
        row = letter("", "  Дайджест   недели  ", " одна\n  строка  ", day="2026-01-03T19:00:00Z")
        same = dict(row, subject="Дайджест недели", text="одна\nстрока", date="2026-01-03")
        self.assertEqual(intake.normalize(row), intake.normalize(same))
        self.assertNotEqual(intake.normalize(row)["id"], intake.normalize(dict(same, text="обновление"))["id"])


class ReportTests(unittest.TestCase):
    def test_invalid_letters_do_not_hide_usable_results_or_overwrite_coverage(self):
        row = letter("a", "Майские скидки")
        rows = [row, dict(row), None, dict(row, sender=""), dict(row, id=1), dict(row, date="2026-02-31")]
        before = deepcopy(rows)
        state = {"partial": False, "selected": 100, "reason": "проверка"}
        result = report(rows, coverage=state)
        self.assertEqual(rows, before)
        self.assertFalse(state["partial"])
        self.assertEqual((result["schema"], result["mode"], result["asof"]), (1, "general", ASOF))
        coverage = result["coverage"]
        self.assertEqual((coverage["selected"], coverage["repeated"], coverage["invalid"], coverage["texts"]),
                         (1, 1, 4, 0))
        self.assertTrue(coverage["partial"])
        self.assertEqual(coverage["reason"], "проверка")
        self.assertTrue(report([row], coverage={"partial": True})["coverage"]["partial"])
        self.assertEqual(len(result["lists"]), 1)

    def test_conflicting_import_keys_are_not_silently_dropped(self):
        row = letter("private-external-id", "Тестовое письмо")
        with self.assertRaises(intake.InputError) as caught:
            report([row, dict(row, text="другой текст")])
        self.assertNotIn("private-external-id", str(caught.exception))

    def test_sources_only_include_relevant_metadata_and_never_raw_body(self):
        bill = receipt("sensitive-id")
        bill["text"] += " Искусственный маркер тела."
        bill["subject"] += " https://invalid.example/link user@sample.example +79990000001"
        data = report([bill, letter("unused", "Обычное личное письмо")])
        self.assertEqual(len(data["sources"]), 1)
        self.assertTrue(next(iter(data["sources"].values()))["body"])
        raw = json.dumps(data, ensure_ascii=False)
        for part in ["AB-123", "sensitive-id", "Искусственный маркер", "Обычное личное письмо",
                     "user@sample.example", "invalid.example", "79990000001"]:
            self.assertNotIn(part, raw)
        self.assertNotIn("order", data["operations"][0])

    def test_codes_and_access_links_in_subjects_are_masked(self):
        for value, sensitive in [("Код доступа: 246810", "246810"), ("Бронь ABCDEF. PIN: 1234", "1234"),
                                 ("Бронь ABCDEF. PIN: 1234", "ABCDEF"), ("Вход по PIN 123456", "123456"),
                                 ("Код бронирования: TST044", "TST044"), ("Номер брони: ABCDEF", "ABCDEF"),
                                 ("Booking reference: ABCDEF", "ABCDEF"), ("PNR ABCDEF", "ABCDEF"),
                                 ("Код для входа: 123456", "123456"),
                                 ("Ссылка HTTPS://EXAMPLE.ORG/CODE", "EXAMPLE.ORG")]:
            with self.subTest(pattern=value.split()[0]):
                self.assertNotIn(sensitive, engine.safe_title(value))

    def test_receipt_cutoff_includes_today_and_preserves_known_future_events(self):
        flight = letter("f", "Авиабилет. Заказ № AB-123", "SVO → KZN\nВылет: 10 мая 2026 15:00")
        cancellation = letter("c", "Заказ № AB-123 отменён", day="2026-03-02")
        promo = letter("ad", "Скидка на выходных", day="2026-03-02")
        visit = letter("v", "Запись к врачу", "Дата приёма: 23.03.2026", day="2026-03-01")
        rows = [flight, cancellation, receipt(), promo, visit, dict(visit, id="later", date="2026-03-02")]
        before = engine.report(rows, today="2026-03-01")
        self.assertEqual(before["coverage"]["selected"], 2)
        self.assertFalse(before["lists"])
        self.assertEqual(before["events"][0]["status"], "planned")
        self.assertEqual(before["operations"][0]["event_date"], "2026-05-10")
        self.assertEqual(engine.report(rows, today="2026-03-02")["events"][0]["status"], "cancelled")
        medical = engine.report(rows, today="2026-03-01", medical=True)
        self.assertEqual([x["date"] for x in medical["documents"]], ["2026-03-23"])

    def test_ticket_and_payment_share_an_event_but_keep_their_own_dates(self):
        ticket = letter("ticket", "Билеты в кино. Заказ № AB-123",
                        "Фильм: Полдень\nГород: Казань\nСеанс: 09.05.2026 20:00")
        returned = letter("refund", "Чек возврата по заказу № AB-123",
                          "Возврат прихода. Итого 200 ₽. ФН 123456, ФД 1235, ФП 4221.", day="2026-03-02")
        rows = [ticket, receipt(), returned]
        data = report(rows)
        self.assertEqual(report(rows[::-1]), data)
        movie, = data["events"]
        self.assertEqual(movie["status"], "planned")
        self.assertNotIn("order", movie)
        refund, payment = data["operations"]
        self.assertEqual(payment["date"], "2026-03-01")
        self.assertEqual((payment["event_date"], refund["event_date"]), ("2026-05-09", "2026-05-09"))
        self.assertEqual(refund["refund_of"], payment["id"])
        self.assertEqual((payment["event"], refund["event"]), (movie["id"], movie["id"]))
        self.assertEqual(sum(it["amount"] for it in data["operations"]), 60_000)
        for item in [movie, payment, refund]:
            self.assertTrue(set(item["sources"]).issubset(data["sources"]))

    def test_cancelled_event_does_not_void_real_payment(self):
        ticket = letter("ticket", "Билеты в кино. Заказ № AB-123",
                        "Фильм: Полдень\nГород: Казань\nСеанс: 09.05.2026 20:00")
        cancelled = letter("cancel", "Заказ № AB-123 отменён", day="2026-04-04")
        data = report([ticket, receipt(), cancelled])
        event, = data["events"]
        payment, = data["operations"]
        self.assertEqual(event["status"], "cancelled")
        self.assertEqual((payment["status"], payment["event_date"], payment["amount"]), ("confirmed", "", 80_000))

    def test_no_guessing_if_several_segments_or_unrelated_vendor(self):
        outbound = "SVO → KZN\nВылет: 8 мая 2026 09:00\nПрилёт: 8 мая 2026 10:30"
        inbound = "KZN → SVO\nВылет: 10 мая 2026 15:00\nПрилёт: 10 мая 2026 16:30"
        for text, payment, count in [(outbound + "\n" + inbound, receipt(), 2),
                                     (outbound, receipt(sender="notice@other.example"), 1)]:
            data = report([letter("trip", "Авиабилеты. Заказ № AB-123", text), payment])
            self.assertEqual(len(data["events"]), count)
            operation, = data["operations"]
            self.assertEqual((operation["event"], operation["event_date"]), ("", ""))
            self.assertEqual(operation["amount"], 80_000)


class NewsletterTests(unittest.TestCase):
    def test_template_ignores_variable_numbers_but_not_sender_or_kind(self):
        promos = [letter(str(i), f"Скидка {5 * i}% на май", day=f"2026-03-0{i}") for i in range(1, 6)]
        rows = [*promos, letter("d", "Дайджест. Выпуск № 33"),
                letter("alt", "Скидка 10% на май", sender="other@sample.example"),
                receipt(), letter("body", "Скидка 10%", "Код входа 123456")]
        streams = report(rows)["lists"]
        self.assertEqual(len(streams), 3)
        main = streams[0]
        self.assertEqual((main["kind"], main["count"], main["templates"], main["protected"]), ("Акции", 5, 1, 2))
        self.assertEqual((main["first"], main["last"]), ("2026-03-01", "2026-03-05"))
        self.assertEqual(len(main["sources"]), 2)
        self.assertIn("Дайджест", [i["kind"] for i in streams])

    def test_protected_messages_are_not_unsubscribe_candidates(self):
        rows = [letter("bill", "Лучшие предложения недели"), letter("lonely", "Личное письмо"),
                letter("news", "Новый выпуск", "Управлять рассылкой https://bad.example/unsubscribe"),
                letter("bad", "Скидка 90%", sender="Без адреса")]
        item, = newsletters.analyze(rows, {"bill"})
        self.assertEqual((item["kind"], item["count"], item["protected"], item["sources"]),
                         ("Другие выпуски", 1, 1, ["news"]))
        self.assertNotIn("bad.example", str(item))
        self.assertFalse(newsletters.is_promo("Скидка на оплату заказа"))
        self.assertTrue(newsletters.is_promo("Дайджест недели"))

    def test_authentication_letters_are_not_promotions(self):
        for marker in ["Код доступа: 123456", "Код подтверждения: 654321", "PIN: 3877", "OTP: 9000"]:
            subject = f"{marker}. Скидка на заказ"
            self.assertFalse(newsletters.is_promo(subject))
            self.assertEqual(newsletters.analyze([letter("secret", subject)], set()), [])
            self.assertEqual(newsletters.analyze([letter("secret", "Скидка", marker)], set()), [])


class MedicalTests(unittest.TestCase):
    def test_documents_and_money_do_not_cross_the_selected_mode(self):
        private = letter("medical", "Результаты анализов [вложение]",
                         "Дата забора материала: 29.01.2026\nЗакрытая деталь. Оплачено 500 ₽.",
                         sender="alerts@clinic.example")
        private_promo = letter("private-promo", "Скидка 20% на анализы", sender="alerts@clinic.example")
        ordinary = [receipt(), letter("sale", "Скидка на февраль")]
        all_rows = [private, *ordinary, private_promo]
        self.assertEqual(report(all_rows), report(ordinary))
        medical = report(all_rows, medical=True)
        self.assertEqual(medical["mode"], "health")
        self.assertEqual(medical["coverage"]["selected"], 2)
        for group in ("events", "trips", "operations", "subscriptions", "lists"):
            self.assertFalse(medical[group])
        self.assertEqual(len(medical["sources"]), 2)
        document, = [d for d in medical["documents"] if d["attachment"]]
        self.assertEqual((document["date"], document["received"], document["title"]),
                         ("2026-01-29", "2026-02-01", "Анализы"))
        raw = json.dumps(medical, ensure_ascii=False)
        for term in ["Закрытая деталь", "Результаты анализов", "alerts@", "500 ₽", "AB-123"]:
            self.assertNotIn(term, raw)

    def test_medical_evidence_can_appear_in_subject_body_or_sender(self):
        cases = [
            {"subject": "КТ грудной клетки. Заказ № AB-123 оплачен"},
            {"subject": "Направление к кардиологу"},
            {"text": "Результаты анализов. Итого 800 ₽. ФН 123456, ФД 1234, ФП 3199."},
            {"sender": "contact@clinic.example"},
        ]
        for change in cases:
            row = dict(receipt(), **change)
            with self.subTest(field=next(iter(change))):
                self.assertTrue(health.is_health(row))
                self.assertEqual(report([row]), report([]))
                self.assertEqual(len(report([row], medical=True)["documents"]), 1)

    def test_cancelled_visit_invalid_dates_and_no_false_assumption_of_attendance(self):
        rows = [
            letter("visit", "Запись к врачу", "Приём отменён. Дата приёма: 12/03/2026"),
            letter("scan", "МРТ [вложение]", "Дата исследования: 31.02.2026"),
            letter("unknown", "Обратная связь", "Контакт", sender="service@clinic.example"),
        ]
        documents = report(rows, medical=True)["documents"]
        self.assertEqual(len(documents), 3)
        self.assertTrue(any(x["status"] == "cancelled" and x["date"] == "2026-03-12" for x in documents))
        self.assertTrue(all(x["date"] == "" for x in documents if x["status"] != "cancelled"))
        self.assertEqual(sum(x["title"] == "Исследование" for x in documents), 1)
        self.assertTrue(all(x["status"] in {"cancelled", "review"} for x in documents))



class ClassificationCounts(unittest.TestCase):
    def test_examples_are_not_all_newsletters(self):
        from mail_lens.engine import report
        from mail_lens.sample import demo
        data = demo(2026)
        data.append(dict(id='unknown', sender='kate@example.org', subject='Встреча в пятницу', date='2026-03-01'))
        actual = report(data, today='2026-12-13')
        self.assertEqual(actual['coverage']['classified'], 40)
        self.assertEqual(actual['coverage']['unclassified'], 1)
        self.assertLess(len(actual['sources']), actual['coverage']['classified'])


if __name__ == "__main__":
    unittest.main()
