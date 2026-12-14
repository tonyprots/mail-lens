"""Подготовка встроенной таблицы перед выпуском. В самом приложении не запускается."""
import argparse
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree as ET


TABLE = Path(__file__).resolve().parents[1] / 'mail_lens/static/cbrdata.mjs'
START = date(2008, 1, 1)
DAY = timedelta(days=1)
CURRENCIES = {'USD': 'R01235', 'EUR': 'R01239'}


def render(rows):
    end = START + DAY * (len(rows) - 1)
    lines = [
        f'// Официальные курсы Банка России с {START} по {end} включительно.',
        '// https://www.cbr.ru/scripts/XML_dynamic.asp · R01235 и R01239.',
        '// Для каждой календарной даты записаны USD, EUR в десятитысячных долях рубля.',
        '// Обновление перед выпуском: tools/build_cbr.py. Подробности в docs/rates.md.',
        'export const daily=new Uint32Array([',
    ]
    for i, (usd, eur) in enumerate(rows):
        day = START + i * DAY
        if day.day == 1:
            lines.append(f'  // {day:%Y-%m}')
        if day.day % 7 == 1:
            lines.append(' ')
        lines[-1] += f' {usd},{eur},'
    lines.extend(['])', f"export const firstDay='{START}'", f"export const lastDay='{end}'"])
    return '\n'.join(lines) + '\n'


def fetch(query):
    connection = HTTPSConnection('www.cbr.ru', timeout=20)
    try:
        connection.request('GET', '/scripts/' + query)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f'Банк России вернул HTTP {response.status}')
        limit = 2_000_000
        data = response.read(limit + 1)
        if len(data) > limit or b'<!DOCTYPE' in data.upper():
            raise ValueError('Неожиданный формат ответа Банка России')
        return data
    finally:
        connection.close()


def quote(node):
    value = node.findtext('Value', '')
    if node.findtext('Nominal') != '1' or not re.fullmatch(r'[0-9]{1,5},[0-9]{4}', value):
        raise ValueError('Неверный номинал или точность котировки')
    units = int(value.replace(',', ''))
    if not units:
        raise ValueError('Нулевой курс')
    return units


def xml_date(node):
    return datetime.strptime(node.get('Date', ''), '%d.%m.%Y').date()


def series(get, currency, start, end):
    data = get(f'XML_dynamic.asp?date_req1={start:%d/%m/%Y}&date_req2={end:%d/%m/%Y}&VAL_NM_RQ={currency}')
    root = ET.fromstring(data)
    if (root.tag != 'ValCurs' or root.get('ID') != currency
            or root.get('DateRange1') != f'{start:%d.%m.%Y}'
            or root.get('DateRange2') != f'{end:%d.%m.%Y}'):
        raise ValueError('XML_dynamic вернул другую валюту или период')
    result = {}
    for record in root:
        day = xml_date(record)
        if (record.tag != 'Record' or record.get('Id') != currency
                or not start <= day <= end or day in result):
            raise ValueError(f'Неожиданная запись XML_dynamic за {day}')
        result[day] = quote(record)
    return result


def verify_daily(get, day, effective, pair):
    root = ET.fromstring(get(f'XML_daily.asp?date_req={day:%d/%m/%Y}'))
    if root.tag != 'ValCurs' or xml_date(root) != effective:
        raise ValueError(f'XML_daily не подтвердил дату курса за {day}')
    for (code, currency), expected in zip(CURRENCIES.items(), pair):
        nodes = root.findall(f"Valute[@ID='{currency}']")
        if len(nodes) != 1 or nodes[0].findtext('CharCode') != code or quote(nodes[0]) != expected:
            raise ValueError(f'XML_daily не подтвердил курс {code} за {day}')


def extend(text, through, get=fetch):
    rows = [(int(a), int(b)) for a, b in re.findall(r'([0-9]+),([0-9]+),', text)]
    if not rows or render(rows) != text or any(not 0 < n < 2**32 for row in rows for n in row):
        raise ValueError('Неожиданный формат или длина встроенной таблицы')
    end = START + DAY * (len(rows) - 1)
    if through <= end:
        return text

    start = max(START, end - 14 * DAY)
    usd, eur = (series(get, currency, start, through) for currency in CURRENCIES.values())
    if usd.keys() != eur.keys() or not any(day <= end for day in usd):
        raise ValueError('Наборы дат USD и EUR различаются или нет пересечения со старой таблицей')
    effective = min(usd)
    day = effective
    while day <= through:
        if day in usd:
            effective = day
        pair = usd[effective], eur[effective]
        if day <= end:
            if rows[(day - START).days] != pair:
                raise ValueError(f'Встроенный курс за {day} расходится с XML_dynamic')
        else:
            # Подтверждаем каждый перенос, включая длинные январские каникулы.
            if day != effective or day == through:
                verify_daily(get, day, effective, pair)
            rows.append(pair)
        day += DAY
    return render(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--through', required=True, type=date.fromisoformat, metavar='ГГГГ-ММ-ДД',
                        help='последняя дата включительно, по московскому времени')
    through = parser.parse_args().through
    if through > datetime.now(timezone(timedelta(hours=3))).date():
        parser.error('Нельзя продлить таблицу на будущее')
    try:
        original = TABLE.read_text(encoding='utf-8')
        updated = extend(original, through)
        if original == updated:
            print('Даты уже покрыты. Таблица не менялась.')
            return
        with NamedTemporaryFile('w', dir=TABLE.parent, encoding='utf-8', newline='\n', delete=False) as out:
            out.write(updated)
        temporary = Path(out.name)
        temporary.chmod(TABLE.stat().st_mode & 0o777)
        temporary.replace(TABLE)
        print(f'Курсы USD и EUR проверены и добавлены по {through} включительно.')
    except (OSError, ValueError, HTTPException, ET.ParseError) as error:
        parser.error(f'Обновить таблицу не удалось. {error}')


if __name__ == '__main__':
    main()
