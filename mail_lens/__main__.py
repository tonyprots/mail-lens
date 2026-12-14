import argparse

from . import __version__
from .server import start


def _text_count(value):
    try:
        return int(value)
    except ValueError:
        raise argparse.ArgumentTypeError('Укажите целое число от 0 до 500.') from None


def main():
    parser = argparse.ArgumentParser(prog='mail-lens', description='Личная аналитика Яндекс Почты на этом компьютере',
                                     allow_abbrev=False, add_help=False, exit_on_error=False)
    parser.add_argument('-h','--help',action='help',help='Показать справку')
    parser.add_argument('--version',action='version',version=__version__,help='Показать версию')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--setup',action='store_true',
                        help='Показать инструкцию по подключению MCP Яндекс Почты без сети. Для личного ящика нужна платная подписка Яндекс 360.')
    source.add_argument('--agent',action='store_true',help='Собрать HTML-обзор через yandex_mail в Codex или Claude Code')
    source.add_argument('--claude',action='store_true',help='Открыть обзор через подключение yandex_mail в Claude Code')
    source.add_argument('--contribute',nargs='?',const='list',metavar='CASE',
                        help='Показать список или подготовить пример шаблона без доступа к почте и GitHub')
    parser.add_argument('--texts',type=_text_count,help='Лимит текстов уже прочитанных писем и выпусков рассылок (0–500, по умолчанию 120 для --agent и 0 для --claude)')
    parser.add_argument('--output', metavar='PATH', help='Сохранить обзор в новом файле .html (только с --agent)')
    parser.add_argument('--no-open', action='store_true', help='Сохранить обзор без открытия браузера (только с --agent)')
    parser.add_argument('--audit-templates', action='store_true', help='Сохранить рядом с HTML сводку по шаблонам писем (только с --agent)')
    # Не повторяем неизвестные аргументы в терминале, в них могут оказаться данные доступа.
    try:
        args, unknown = parser.parse_known_args()
    except argparse.ArgumentError:
        parser.error('Проверьте параметры команды. Справка доступна по --help.')
    if unknown:
        parser.error('Неизвестный параметр. Список доступных параметров приведён в --help.')
    if args.texts is not None and (not 0<=args.texts<=500 or not (args.claude or args.agent)):
        parser.error('Выберите --agent или --claude и укажите целое число от 0 до 500 после --texts.')
    if not args.agent:
        if args.no_open or args.output is not None or args.audit_templates:
            parser.error('Параметры --output, --no-open и --audit-templates доступны только с --agent.')
        if args.setup:
            from importlib.resources import files
            print(files('mail_lens').joinpath('setup.md').read_text(encoding='utf-8').rstrip())
            return
        if args.contribute is not None:
            from .contribute import render
            try:
                print(render(args.contribute))
            except ValueError:
                parser.error('Такого шаблона нет. Запустите --contribute для списка вариантов.')
            return
        return start(claude_texts=(args.texts or 0) if args.claude else None)
    from . import agent
    from .intake import InputError
    try:
        output = agent.output_path(args.output)
    except InputError as error:
        parser.error(str(error))
    options = {'audit_templates': True} if args.audit_templates else {}
    agent.run(120 if args.texts is None else args.texts, output, open_browser=not args.no_open, **options)


if __name__ == '__main__':
    main()
