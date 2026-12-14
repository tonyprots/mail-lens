"""Проверка обновления курсов на искусственных XML, без доступа к сети."""
from datetime import date
import unittest
from unittest.mock import Mock

from tools import build_cbr


ORIGINAL = build_cbr.render([(123456, 225000)] * 11)
THROUGH = date(2008, 1, 14)


def fixture(query):
    if query.startswith('XML_daily'):
        return b'''<ValCurs Date="12.01.2008">
            <Valute ID="R01235"><CharCode>USD</CharCode><Nominal>1</Nominal><Value>13,0012</Value></Valute>
            <Valute ID="R01239"><CharCode>EUR</CharCode><Nominal>1</Nominal><Value>23,0500</Value></Valute>
        </ValCurs>'''
    currency = query.split('=')[-1]
    before, after = {'R01235': ('12,3456', '13,0012'), 'R01239': ('22,5000', '23,0500')}[currency]
    return f'''<?xml version="1.0" encoding="windows-1251"?>
        <ValCurs ID="{currency}" DateRange1="01.01.2008" DateRange2="14.01.2008" name="Курсы">
            <Record Date="11.01.2008" Id="{currency}"><Nominal>1</Nominal><Value>{before}</Value></Record>
            <Record Date="12.01.2008" Id="{currency}"><Nominal>1</Nominal><Value>{after}</Value></Record>
        </ValCurs>'''.encode('cp1251')


class CbrTests(unittest.TestCase):
    def test_deterministic_merge_and_confirmed_weekend(self):
        get = Mock(side_effect=fixture)
        updated = build_cbr.extend(ORIGINAL, THROUGH, get)
        self.assertEqual(updated, build_cbr.render([(123456, 225000)] * 11 + [(130012, 230500)] * 3))
        self.assertEqual(updated, build_cbr.extend(ORIGINAL, THROUGH, fixture))
        self.assertEqual([call.args[0] for call in get.call_args_list], [
            'XML_dynamic.asp?date_req1=01/01/2008&date_req2=14/01/2008&VAL_NM_RQ=R01235',
            'XML_dynamic.asp?date_req1=01/01/2008&date_req2=14/01/2008&VAL_NM_RQ=R01239',
            'XML_daily.asp?date_req=13/01/2008',
            'XML_daily.asp?date_req=14/01/2008',
        ])

    def test_rerun_is_offline_and_never_shrinks(self):
        get = Mock()
        for day in (date(2008, 1, 11), date(2008, 1, 10)):
            self.assertEqual(build_cbr.extend(ORIGINAL, day, get), ORIGINAL)
        get.assert_not_called()

    def test_rejects_malformed_local_table_before_fetch(self):
        get = Mock()
        with self.assertRaises(ValueError):
            build_cbr.extend(ORIGINAL.replace('123456,225000,', '', 1), THROUGH, get)
        get.assert_not_called()

    def test_rejects_mismatched_dynamic_or_daily(self):
        mutations = (
            ('R01235', b'12,3456', b'12,3455'),       # изменился ранее опубликованный курс
            ('R01239', b'12.01.2008', b'13.01.2008'), # разные даты для валют
            ('R01235', b'R01235', b'R01239'),         # другая валюта
            ('R01239', b'14.01.2008', b'15.01.2008'), # другой диапазон
            ('R01235', b'13,0012', b'13,00121'),      # лишний знак
            ('R01239', b'Nominal>1', b'Nominal>10'),
            ('XML_daily', b'12.01.2008', b'11.01.2008'),
            ('XML_daily', b'13,0012', b'13,0013'),
            ('XML_daily', b'EUR', b'GBP'),
        )
        for match, old, new in mutations:
            def get(query):
                data = fixture(query)
                return data.replace(old, new) if match in query else data

            with self.subTest(match=match, new=new), self.assertRaises(ValueError):
                build_cbr.extend(ORIGINAL, THROUGH, get)

    def test_works_with_embedded_calendar(self):
        text = build_cbr.TABLE.read_text(encoding='utf-8')
        get = Mock()
        self.assertEqual(build_cbr.extend(text, date(2026, 12, 15), get), text)
        get.assert_not_called()
