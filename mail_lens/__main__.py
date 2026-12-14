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
    source.add_argument('--start',action='store_true',help='Собрать обзор. Если Почта ещё не подключена, открыть окно для входа.')
    source.add_argument('--agent',action='store_true',help='Собрать HTML-обзор через yandex_mail в Codex или Claude Code без окна входа')
    parser.add_argument('--choose-account',action='store_true',help='Выбрать ящик в браузере без проверки готовых подключений (только с --start)')
    source.add_argument('--claude',action='store_true',help='Открыть обзор через подключение yandex_mail в Claude Code')
    source.add_argument('--contribute',nargs='?',const='list',metavar='CASE',
                        help='Показать список или подготовить пример шаблона без доступа к почте и GitHub')
    parser.add_argument('--texts',type=_text_count,help='Лимит текстов уже прочитанных писем и выпусков рассылок (0–500, по умолчанию 120 для --start и --agent, 0 для --claude)')
    parser.add_argument('--output', metavar='PATH', help='Сохранить обзор в новом файле .html (с --start или --agent)')
    parser.add_argument('--no-open', action='store_true', help='Не открывать готовый обзор (с --start или --agent)')
    parser.add_argument('--audit-templates', action='store_true', help='Сохранить рядом с HTML сводку по шаблонам писем (с --start или --agent)')
    # Не повторяем неизвестные аргументы в терминале, в них могут оказаться данные доступа.
    try:
        args, unknown = parser.parse_known_args()
    except argparse.ArgumentError:
        parser.error('Проверьте параметры команды. Справка доступна по --help.')
    if unknown:
        parser.error('Неизвестный параметр. Список доступных параметров приведён в --help.')
    standalone = args.agent or args.start
    if args.choose_account and not args.start:
        parser.error('Для выбора ящика используйте --start и --choose-account вместе.')
    if args.texts is not None and (not 0<=args.texts<=500 or not (args.claude or standalone)):
        parser.error('Выберите --start, --agent или --claude и укажите целое число от 0 до 500 после --texts.')
    if not standalone:
        if args.no_open or args.output is not None or args.audit_templates:
            parser.error('Параметры --output, --no-open и --audit-templates доступны с --start или --agent.')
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
    agent.run(120 if args.texts is None else args.texts, output, open_browser=not args.no_open,
              audit_templates=args.audit_templates, allow_prompt=args.start, choose_account=args.choose_account)


if __name__ == '__main__':
    main()
