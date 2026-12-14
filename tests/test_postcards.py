"""Проверки на искусственных квитанциях без персональных данных."""

import unittest

from mail_lens.life import analyze
from mail_lens.life.postcards import booked_city, extract, heading, known


def confirmation(vendor, subject, body=""):
    return dict(id="test", date="2026-03-01", sender=f"Билеты <test@{vendor}>",
                subject=subject, text=body)


class PostcardTests(unittest.TestCase):
    def test_station_suffixes_and_two_timestamps(self):
        source = confirmation("rzd.ru", "Электронный билет 07.05.2026 23:10 Москва-Октябрьская "
                                        "08.05.2026 09:00 Казань-Пассажирская")
        event, = analyze([source])["events"]
        self.assertEqual((event["origin"], event["city"], event["time"], event["end"]),
                         ("Москва", "Казань", "23:10", "2026-05-08"))
        for bad in ["06.05.2026", "11.06.2026", "31.02.2026"]:
            changed = dict(source, subject=source["subject"].replace("08.05.2026", bad))
            self.assertFalse(heading(changed, "rzd.ru"))
        self.assertFalse(heading(source, "rzd.ru.invalid"))

    def test_city_in_prepositional_case_and_missing_checkout(self):
        source = confirmation("booking.com", "Ваша бронь в Перми подтверждена",
                              "Отель: Лесная гавань\nЗаезд: 12.06.2026\nВыезд: 14.06.2026")
        trip, = analyze([source])["trips"]
        self.assertEqual((trip["city"], trip["end"]), ("Пермь", "2026-06-14"))
        missing = dict(source, text="Отель: Лесная гавань\nЗаезд: 12.06.2026")
        self.assertFalse(analyze([missing])["trips"])
        self.assertEqual(booked_city("Проживание в Нижнем Новгороде подтверждено"), "Нижний Новгород")
        self.assertEqual(booked_city("Проживание в Омске или Перми"), "")

    def test_airport_pair_needs_a_date_and_a_valid_confirmation(self):
        route = "Рейс: MUC → VIE"
        source = confirmation("s7.ru", "Ваш билет на рейс", route + "\nВылет 04.06.2026")
        event, = analyze([source])["events"]
        self.assertEqual((event["origin"], event["city"]), ("Мюнхен", "Вена"))
        self.assertFalse(analyze([dict(source, text=route)])["trips"])
        for title in ["Билет отменён", "Рейс перенесён", "Частичный возврат"]:
            self.assertFalse(extract(dict(source, subject=title))["events"])
        self.assertFalse(analyze([dict(source, subject="Скидка на авиабилеты")])["trips"])

    def test_source_excluded_before_creating_an_event(self):
        itinerary = "AER → SVX\nВылет: 14.09.2026 14:25"
        for domain in ("kupitrip.com", "Orders.KupiTrip.com"):
            source = confirmation(domain, "Ваш билет на рейс", itinerary)
            self.assertFalse(extract(source)["events"])
            self.assertFalse(analyze([source])["events"])
        other = confirmation("kupibilet.ru", "Ваш билет на рейс", itinerary)
        event, = analyze([other])["events"]
        self.assertEqual((event["origin"], event["city"]), ("Сочи", "Екатеринбург"))

    def test_old_name_and_airports_are_canonical(self):
        for city in ("Братислав", "Bratislava", "Братислава", "Братиславе", "BTS"):
            self.assertEqual(known(city), "Братислава")
        for city in ("Osaka", "Осаке", "KIX", "ITM"):
            self.assertEqual(known(city), "Осака")

    def test_pdf_timetable_keeps_segments_and_rejects_reversed_dates(self):
        body = ("17.04.2026     18.04.2026\n"
                "22:20 SVO         PKX  10:35  AB 111\n"
                "18.04.2026     18.04.2026\n"
                "13:25 PKX          HND 17:55  BC 222")
        source = confirmation("aeroflot.ru", "Ваш авиабилет", body)
        legs = extract(source)["events"]
        self.assertEqual([(e["origin"], e["city"], e["end"]) for e in legs],
                         [("Москва", "Пекин", "2026-04-18"), ("Пекин", "Токио", "2026-04-18")])
        invalid = dict(source, text="18.04.2026 17.04.2026\n12:35 SVO HND 14:15")
        self.assertFalse(extract(invalid)["events"])

    def test_booking_pdf_with_transfers_and_weekday_but_no_year(self):
        body = ("AB 1234 22:20 17 апреля, пт 10:35 18 апреля, сб\n"
                "7ч 15м в пути\nМосква Пекин\nSVO Шереметьево PKX Дасин\n"
                "BA 2345 13:25 18 апреля, сб 17:55 18 апреля, сб\n"
                "3ч 30м в пути\nПекин Токио\nPKX Дасин HND Ханэда")
        source = confirmation("emails.tinkoff.ru", "Заказ № 123456, авиабилет", body)
        legs = extract(source)["events"]
        self.assertEqual([(e["origin"], e["city"], e["date"]) for e in legs],
                         [("Москва", "Пекин", "2026-04-17"), ("Пекин", "Токио", "2026-04-18")])
        broken = dict(source, text=body.replace("сб", "вс"))
        self.assertFalse(extract(broken)["events"])

    def test_airline_pass_with_train_advertising_is_not_a_railway_ticket(self):
        item = confirmation("aeroflot.ru", "Посадочный талон на перелёт",
                            "Москва — Казань\nВылет: 12.06.2026\nДо аэропорта идёт поезд")
        self.assertEqual([e["kind"] for e in extract(item)["events"]], ["flight"])
