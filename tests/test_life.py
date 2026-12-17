"""Проверки на искусственной почте. Ни одно письмо не обозначает факт посещения."""

import unittest
from copy import deepcopy

from mail_lens.life import analyze


def mail(key, subject, text="", sender="afisha.yandex.ru", posted="2026-02-01"):
    return {"id": key, "sender": f"Билеты <orders@{sender}>", "date": posted, "subject": subject, "text": text}


def example():
    return [
        mail("train", "Электронный билет на поезд № 024М. Заказ № 80111",
             "Москва — Казань\nОтправление: 07.05.2026 23:10\nПрибытие: 08.05.2026 08:15", "rzd.ru"),
        mail("hotel", "Бронирование отеля подтверждено № 80222",
             "Отель: Волга\nГород: Казань\nЗаезд: 08.05.2026\nВыезд: 10.05.2026", "travel.yandex.ru"),
        mail("walk", "Билет на экскурсию. Заказ № 80333",
             "Экскурсия: Ночной трамвай\nГород: Казань\nНачало: 09.05.2026 20:00", "tripster.ru"),
        mail("film", "Билет в кино. Заказ № 80444",
             "Фильм: Лето у реки\nГород: Казань\nСеанс: 09.05.2026 16:00"),
    ]


def only(message):
    event, = analyze([message])["events"]
    return event


class StoryTests(unittest.TestCase):
    def test_journey_calendar_and_provenance(self):
        letters = example()
        before = deepcopy(letters)
        result = analyze(letters)
        self.assertEqual(letters, before)
        self.assertEqual(result, analyze(letters[::-1] + letters))
        events = result["events"]
        trip, = result["trips"]
        self.assertEqual([it["kind"] for it in events], ["train", "hotel", "cinema", "excursion"])
        self.assertEqual([it["order"] for it in events], ["80111", "80222", "80444", "80333"])
        self.assertEqual((trip["date"], trip["end"], trip["city"]), ("2026-05-07", "2026-05-10", "Казань"))
        self.assertEqual(trip["events"], [it["id"] for it in events])
        self.assertEqual(set(trip["sources"]), {"train", "film", "walk", "hotel"})
        self.assertTrue(all(it["status"] == "planned" and "visited" not in it for it in events))

    def test_several_tickets_and_separate_check(self):
        movie = example()[-1]
        duplicate = dict(movie, id="second", text=movie["text"] + "\nМеста: 8, 9. Билетов: 2")
        check = mail("check", "Кассовый чек. Заказ № 80444", "Итого: 920 ₽")
        event, = analyze([movie, duplicate, check])["events"]
        self.assertEqual(set(event["sources"]), {"film", "second", "check"})
        self.assertNotIn("price", event)
        self.assertEqual(analyze([check])["events"], [])

    def test_date_can_change_even_if_subject_is_generic(self):
        ticket = example()[-1]
        moved = mail("moved", "Перенос сеанса. Заказ № 80444",
                     "Сеанс перенесён с 9 мая 2026 на 11 мая 2026 18:30", posted="2026-04-04")
        result = analyze([ticket, moved, example()[1]])
        event = next(e for e in result["events"] if e["kind"] == "cinema")
        self.assertEqual(event["id"], only(ticket)["id"])
        self.assertEqual((event["date"], event["time"], event["status"]), ("2026-05-11", "18:30", "changed"))
        self.assertNotIn(event["id"], result["trips"][0]["events"])

    def test_cancel_keeps_history_and_rejects_site_with_similar_domain(self):
        ticket = example()[-1]
        cancel = mail("cancel", "Заказ № 80444 отменён", posted="2026-03-10")
        impostor = dict(cancel, sender="noreply@afisha.yandex.ru.invalid")
        self.assertEqual(analyze([ticket, impostor])["events"], [only(ticket)])
        item, = analyze([cancel, ticket])["events"]
        self.assertEqual((item["status"], item["sources"]), ("cancelled", ["film", "cancel"]))

    def test_rescheduling_without_date_needs_review(self):
        changes = mail("unclear", "Заказ № 80444. Перенос сеанса", "Дату сообщим позже", posted="2026-02-02")
        item, = analyze([example()[-1], changes])["events"]
        self.assertEqual(item["status"], "review")

    def test_conflicting_versions_same_day_need_review(self):
        moved = mail("move", "Заказ № 80444. Сеанс перенесли на 14 мая 2026", posted="2026-02-03")
        cancel = mail("cancel", "Отменён заказ № 80444", posted="2026-02-03")
        items = [example()[-1], moved, cancel]
        self.assertEqual(analyze(items), analyze(items[::-1]))
        self.assertEqual(analyze(items)["events"][0]["status"], "review")

    def test_partial_refund_is_not_cancellation(self):
        partial = mail("partial", "Частичный возврат. Заказ № 80444", posted="2026-02-03")
        item, = analyze([example()[-1], partial])["events"]
        self.assertEqual(item["status"], "review")

    def test_multiple_city_or_date_candidates_are_excluded(self):
        first, movie = example()[1], example()[-1]
        other = dict(first, id="other", subject=first["subject"].replace("80222", "80223"))
        wrong = dict(movie, id="wrong", subject="Билет в кино. Заказ № 555", text=movie["text"].replace("Казань", "Уфа"))
        data = analyze([first, other, movie, wrong])
        self.assertEqual(len(data["trips"]), 2)
        for trip in data["trips"]:
            self.assertEqual(len(trip["events"]), 1)

    def test_no_trip_from_a_ticket_to_a_performance(self):
        show = mail("b", "Ваши билеты на спектакль «Каникулы»",
                    "Город: Казань\nДата мероприятия: 2026-10-14\nНачало: 19:00", "kassir.ru")
        event = only(show)
        self.assertEqual((event["kind"], event["title"], event["time"]), ("culture", "Каникулы", "19:00"))
        self.assertEqual(analyze([show])["trips"], [])

    def test_repeated_film_not_collapsed_across_showtimes(self):
        first = dict(example()[-1], subject="Ваш билет в кино")
        second = dict(first, id="new", text=first["text"].replace("16:00", "20:00"))
        self.assertEqual(len(analyze([first, second])["events"]), 2)

    def test_february_29_without_year_can_belong_to_the_next_year(self):
        film = dict(example()[-1], date='2023-12-20', text='Фильм: Полдень\nСеанс: 29 февраля, чт 16:00')
        self.assertEqual(only(film)['date'], '2024-02-29')
        self.assertFalse(only(dict(film, date='2024-12-20'))['date'])

    def test_order_and_letter_dates_are_not_events(self):
        ticket = mail("u", "Билеты в кино. Заказ № 55", "Фильм: Мак\nГород: Уфа\nДата покупки: 2026-05-04")
        event = only(ticket)
        self.assertEqual((event["date"], event["status"]), ("", "review"))
        for bad in ["31.02.2026", "31 февраля 2026", "12 мая", "0000-00-00", "2026-08-45"]:
            with self.subTest(bad=bad):
                self.assertEqual(only(dict(ticket, text=ticket["text"] + "\nСеанс: " + bad))["date"], "")

    def test_ads_and_transactions_are_different(self):
        self.assertEqual(analyze([
            mail("offer", "Скидка на билеты в кино", "Кино с 12 мая 2026"),
            mail("train", "Купите билеты на поезд", "Москва — Казань", "rzd.ru"),
            mail("other", "Майские праздники", "Хотите в музей или театр?"),
            mail("receipt", "Чек", "Заказ № 222\nК оплате: 300 ₽"),
            mail("personal", "Прогулки", "Казань — Москва\n13 июля 2026", "example.org"),
        ]), {"events": [], "trips": []})


class TemplateTests(unittest.TestCase):
    def test_hotels_with_booking_platform_templates(self):
        examples = [
            mail("tl", "Бронирование подтверждено. Бронь № B-001",
                 "Местоположение Волга\nАдрес Россия, г. Казань, Цветочная\nЗаезд 8 мая 2026\nВыезд 10 мая 2026",
                 "travelline-mail.com"),
            mail("trip", "Подтверждение проживания в г. Казань подтверждено",
                 "Волга — ваше проживание (заезд: 8 мая 2026 г., выезд: 10 мая 2026 г.) подтверждено\n№ бронирования: 123000",
                 "trip.com"),
        ]
        for letter in examples:
            with self.subTest(sender=letter["sender"]):
                event = only(letter)
                self.assertEqual((event["title"], event["date"], event["end"], event["city"]),
                                 ("Волга", "2026-05-08", "2026-05-10", "Казань"))

    def test_different_airline_layouts_and_local_dates(self):
        versions = [
            ("pobeda.aero", "SVO\nМосква\nKZN\nКазань\nDP 111\n08.05.26 23:25\n09.05.26 00:45"),
            ("u6.ru", "23:25\nU6-123\n00:45\nSVO KZN\n08.05.2026\n09.05.2026"),
            ("emails.tbank.ru", "SU 111\nАвиакомпания\n23:25\nМосква\nШереметьево SVO\n00:45\n"
                                "Казань\nКазань KZN\n8 мая, пт 9 мая, сб\n"),
        ]
        for sender, body in versions:
            with self.subTest(sender=sender):
                ticket = mail("air", "Маршрутная квитанция. Код брони: AZ1010", body, sender)
                event = only(ticket)
                self.assertEqual((event["date"], event["end"], event["time"], event["city"], event["order"]),
                                 ("2026-05-08", "2026-05-09", "23:25", "Казань", "AZ1010"))

    def test_terms_are_not_cancellation_and_time_can_precede_date(self):
        movie = mail("ticket", "Билеты в кино «Каникулы»", "Если сеанс отменён, свяжитесь с кассой.\n"
                     "Сеанс: 19:45\nДата: 17 июля 2026\nГород: Городец")
        event = only(movie)
        self.assertEqual((event["date"], event["time"], event["city"], event["status"]),
                         ("2026-07-17", "19:45", "Городец", "planned"))

    def test_s7_online_checkin_with_departure_time(self):
        ticket = mail("checkin", "Открыта регистрация", "На рейс S7 2052 , по маршруту Сочи — "
                      "Москва (Домодедово) . Время вылета по расписанию 11:35 15.11.2026", "s7.ru")
        event = only(ticket)
        self.assertEqual((event["origin"], event["city"], event["date"], event["time"]),
                         ("Сочи", "Москва", "2026-11-15", "11:35"))

    def test_ostrovok(self):
        letter = mail("o", "Бронирование подтверждено",
                      "Ваше бронирование подтверждено\nВолга\nАдрес\nРоссия, Казань, ул. Цветочная, д. 1\n"
                      "Бронирование №\n1234512\nДата заезда\nпт, 8 мая 2026 с 14:00\nДата выезда\nвс, 10 мая 2026 до 12:00",
                      "ostrovok.ru")
        item = only(letter)
        self.assertEqual((item["date"], item["end"], item["title"], item["city"], item["order"]),
                         ("2026-05-08", "2026-05-10", "Волга", "Казань", "1234512"))
        self.assertNotIn("Цветочная", str(item))

    def test_yandex_hotel_and_free_cancellation(self):
        letter = mail("y", "Ваша бронь подтверждена",
                      "Номер заказа:\nYA-001-02\nОбъект размещения:\nВолга\nАдрес: Россия, Казань, Центр\n"
                      "Заезд:\n8 мая 2026\nВыезд:\n10 мая 2026\nБесплатная отмена бронирования до 07.05.2026",
                      "travel.yandex.ru")
        event = only(letter)
        self.assertEqual((event["status"], event["title"], event["city"], event["order"]), ("planned", "Волга", "Казань", "YA-001-02"))

    def test_booking_dates(self):
        msg = mail("b", "Your booking at River Hotel is confirmed",
                   "Confirmation number: 123000\nCheck-in\nFriday, 8 May 2026\nCheck-out\nSunday, 10 May 2026\n"
                   "Location\nStreet, Paris, France", "booking.com")
        item = only(msg)
        self.assertEqual((item["title"], item["city"], item["end"]), ("River Hotel", "Paris", "2026-05-10"))

    def test_unknown_city_or_impossible_checkout(self):
        letter = example()[1]
        for body in [letter["text"].replace("Казань", ""), letter["text"].replace("10.05", "07.05")]:
            result = analyze([dict(letter, text=body)])
            self.assertEqual(result["events"][0]["status"], "review")
            self.assertEqual(result["trips"], [])

    def test_s7_flight(self):
        s7 = mail("s", "Оплата заказа",
                  "17 июня 2026, 11:30\nМосква, Домодедово,\nТерминал: 1\n17 июня 2026, 15:55\nЕкатеринбург, Кольцово,\nТерминал: А\nS7\n9001",
                  "s7.ru")
        event = only(s7)
        self.assertEqual((event["origin"], event["city"], event["date"], event["time"]), ("Москва", "Екатеринбург", "2026-06-17", "11:30"))

    def test_aeroflot_and_unknown_airport(self):
        ticket = mail("a", "Ваш рейс. Код бронирования: TST044",
                      "Пятница, 8 мая\nSU\n1234\nAirbus A319\n09∶00\nSVO\n1\nМосква\nKZN\n10:20\nКазань",
                      "aeroflot.ru")
        event = only(ticket)
        self.assertEqual((event["origin"], event["city"], event["date"], event["time"]), ("Москва", "Казань", "2026-05-08", "09:00"))
        self.assertEqual(only(dict(ticket, text=ticket["text"].replace("KZN", "XYZ")))["city"], "XYZ")

    def test_rzd_coupon_hides_personal_fields_and_handles_return(self):
        letter = mail("r", "Электронный билет № 000555777",
                      "ЭЛЕКТРОННЫЙ БИЛЕТ. КОНТРОЛЬНЫЙ КУПОН\n759АА 06.09.2026 09:00 06С 014 САНКТ-ПЕТЕРБУРГ-ГЛАВНЫЙ - МОСКВА ОКТЯБРЬСКАЯ ПН000000 ПРИМЕР\n"
                      "13:00\n13:00\n06.09.2026\nМестное время\nПрибытие", "rzd.ru")
        event = only(letter)
        self.assertEqual((event["origin"], event["city"], event["end"]), ("Санкт-Петербург", "Москва", "2026-09-06"))
        self.assertNotIn("ПРИМЕР", str(event))
        refund = mail("ref", "Возврат билета № 000555777", sender="rzd.ru", posted="2026-02-05")
        result = analyze([refund, letter])
        self.assertEqual(len(result["events"]), 1)
        self.assertEqual(result["events"][0]["status"], "cancelled")
        self.assertEqual(result["trips"], [])

    def test_two_passengers_stay_independent_on_one_route(self):
        from mail_lens.life import _trips
        first=dict(id="one",kind="train",date="2026-03-19",time="",origin="Рязань",
                   city="Москва",end="",status="planned",sources=["a"])
        second=dict(first,id="two",sources=["b"])
        single, = _trips([first,second])
        self.assertTrue(single['shared_route'])
        self.assertEqual(single['events'],['one','two'])
        self.assertEqual(single['sources'],['a','b'])
        self.assertEqual(len(_trips([first,dict(second,time='17:30')])),1)
        self.assertEqual(len(_trips([dict(first,time='09:00'),dict(second,time='17:30')])),2)

    def test_partial_leg_and_overnight_ticket_link_to_same_hotel(self):
        from mail_lens.life import _trips
        train,hotel = analyze(example()[:2])["events"]
        second=dict(train,id="summary",time="",end="",sources=["summary"])
        trip, = _trips([train,hotel,second])
        self.assertCountEqual(trip["sources"],["train","hotel","summary"])

    def test_train_return_in_bilingual_subject_matches_only_same_train(self):
        train=example()[0]
        for route in ("07.05.2026, 23:10, Москва — Казань",
                      "07.05.2026 в 23:10 Москва — 08.05.2026 08:15 Казань"):
            refund=mail("return",f"РЖД: {route}. Возврат | RZD REFUND","Сведения о поездке","rzd.ru","2026-03-01")
            result=analyze([refund,train])
            self.assertFalse(result["trips"])
            event,=result["events"]
            self.assertEqual(event["status"],"cancelled")
            self.assertEqual(event["sources"],["train","return"])
            different=dict(refund,subject=refund["subject"].replace("23:10","23:15"))
            self.assertEqual(len(analyze([different,train])["trips"]),1)

    def test_hotel_cancel_without_id_requires_unique_property_and_both_dates(self):
        dates="Check-in: 08.05.2026\nCheck-out: 10.05.2026"
        booking=mail("stay","Your booking at River Hotel is confirmed","City: Paris\n"+dates,"booking.com")
        for subject in ("Your booking at River Hotel was cancelled","Бронирование в River Hotel отменено"):
            notice=mail("notice",subject,dates,"booking.com","2026-03-01")
            result=analyze([booking,notice])
            self.assertFalse(result["trips"])
            self.assertEqual(result["events"][0]["sources"],["stay","notice"])
            other=dict(booking,id="other",text="City: Berlin\n"+dates)
            self.assertEqual(len(analyze([booking,other,notice])["trips"]),2)
            for change in (dict(text="Check-in: 08.05.2026"),dict(text=dates.replace("10.05","11.05")),
                           dict(subject=subject.replace("River","Forest")),dict(text="City: Berlin\n"+dates)):
                self.assertEqual(len(analyze([booking,dict(notice,**change)])["trips"]),1)

    def test_roundtrip_and_unspecified_cancellation(self):
        ticket = mail("rt", "Авиабилеты. Заказ № RT-2000",
                      "SVO → KZN\nВылет: 8 мая 2026 09:00\nПрилёт: 8 мая 2026 10:30\n"
                      "KZN → SVO\nВылет: 10 мая 2026 15:00\nПрилёт: 10 мая 2026 16:30", "aeroflot.ru")
        result = analyze([ticket, example()[-1]])
        trip, = result["trips"]
        self.assertEqual((trip["city"], trip["date"], trip["end"], len(trip["events"])), ("Казань", "2026-05-08", "2026-05-10", 3))
        unknown = mail("return", "Заказ № RT-2000. Рейс отменён", sender="aeroflot.ru", posted="2026-02-04")
        updated = analyze([ticket, unknown])
        self.assertEqual([it["status"] for it in updated["events"]], ["review", "review"])
        self.assertEqual(updated["trips"], [])


if __name__ == "__main__":
    unittest.main()
