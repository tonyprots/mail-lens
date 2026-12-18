"""Собирает «Разбор почты» из явного списка модулей и ресурсов."""
import argparse
from io import BytesIO
from pathlib import Path
import zipfile


_MODULES = {
    '': '''__init__ __main__ agent standalone admissions attachments billing checkpoint completion connection contribute culture date_evidence engine evidence health history insights intake sealing supplements
           layouts mailbox memberships newsletters orders ozon profile retail sample server shipments shows template_checks templates tls unread unsubscribe yandex''',
    'finance/': '__init__ city extract ledger matching plan_changes receipts registrar renewals subscriptions taxi',
    'life/': '__init__ air airport_codes fares international postcards providers rail read routes schema_org timetable',
}
_ASSETS = '''
    annual.mjs app.mjs art.mjs billing.css billing.mjs boot.mjs brands.mjs cbr.mjs cbrdata.mjs cinema.svg corrections.mjs
    dashboard.css dashboard.mjs everyday.css everyday.mjs exchange.mjs hub.css hub.mjs
    index.html journeys.css journeys.mjs kazan.svg model.mjs moments.mjs petersburg.svg
    highlights.mjs recording.mjs scenes.mjs sections.css sections.mjs shows.css shows.mjs slidepng.mjs stamp.mjs style.css vault.mjs wrapped.css wrapped.mjs
'''
_ENTRY = '''import sys
if sys.version_info < (3, 11):
    sys.exit('Для запуска «Разбора почты» нужен Python 3.11 или новее.')
from mail_lens.__main__ import main
main()
'''


def build() -> bytes:
    """Возвращает архив без локальных путей, дат изменения и файлов пользователя."""
    root = Path(__file__).resolve().parent
    paths = [f'mail_lens/{folder}{name}.py'
             for folder, names in _MODULES.items() for name in names.split()]
    paths.extend(f'mail_lens/static/{name}' for name in _ASSETS.split())
    paths.extend(('LICENSE','skills/mail-lens/SKILL.md','mail_lens/setup.md'))
    buf = BytesIO()
    buf.write(b'#!/usr/bin/env python3\n')
    with zipfile.ZipFile(buf, 'w') as archive:
        archive.writestr(zipfile.ZipInfo('__main__.py'), _ENTRY)
        for name in sorted(paths):
            source = root / name
            if source.resolve() != source or not source.is_file():
                raise ValueError(f'Отсутствует обычный файл приложения {name}')
            archive.writestr(zipfile.ZipInfo(name), source.read_bytes(),
                             compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='Путь к новому файлу mail-lens.pyz')
    path = parser.parse_args().output
    if path.suffix != '.pyz':
        parser.error('Укажите имя файла с расширением .pyz.')
    try:
        data = build()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as target:
            target.write(data)
        path.chmod(path.stat().st_mode | 0o100)
    except FileExistsError:
        parser.error('Такой файл уже есть. Укажите другое имя.')
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
