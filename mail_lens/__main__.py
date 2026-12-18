import argparse

from . import __version__
from .server import start


def _text_count(value):
    try:
        return int(value)
    except ValueError:
        raise argparse.ArgumentTypeError('Укажите целое число от 0.') from None


def main():
    parser = argparse.ArgumentParser(prog='mail-lens', description='Без параметров откроется окно для ввода токена Яндекс Почты.',
                                     allow_abbrev=False, add_help=False, exit_on_error=False)
    parser.add_argument('-h','--help',action='help',help='Показать справку')
    parser.add_argument('--version',action='version',version=__version__,help='Показать версию')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--setup',action='store_true',
                        help='Показать инструкцию по подключению MCP Яндекс Почты без сети. Для личного ящика нужна платная подписка Яндекс 360.')
    source.add_argument('--start',action='store_true',help='Собрать обзор. Если Почта ещё не подключена, открыть окно для входа.')
    source.add_argument('--manual',action='store_true',help='Открыть расширенный режим для импорта файлов, выбора периода или отдельного разбора здоровья.')
    source.add_argument('--agent',action='store_true',help='Собрать HTML-обзор через yandex_mail в Codex или Claude Code без окна входа')
    parser.add_argument('--choose-account',action='store_true',help='Выбрать ящик в браузере без проверки готовых подключений (только с --start)')
    source.add_argument('--claude',action='store_true',help='Открыть обзор через подключение yandex_mail в Claude Code')
    source.add_argument('--contribute',nargs='?',const='list',metavar='CASE',
                        help='Показать список или подготовить пример шаблона без доступа к почте и GitHub')
    source.add_argument('--check-templates',nargs='+',metavar='CASE',
                        help='Проверить коды шаблонов на вымышленных примерах без доступа к Почте')
    parser.add_argument('--texts',type=_text_count,metavar='N',
                        help='Разобрать тексты не более N писем. Для одних заголовков укажите 0. '
                             'По умолчанию --start и --agent разбирают все подходящие письма от сервисов '
                             'и прочитанные выпуски рассылок. Непрочитанные сервисные письма доступны '
                             'только при подтверждённом сохранении статуса. '
                             'С --claude по умолчанию нужны только заголовки.')
    parser.add_argument('--output', metavar='PATH', help='Сохранить обзор в новом файле .html (с --start или --agent)')
    parser.add_argument('--no-open', action='store_true', help='Сохранить итоги года и обзор без открытия в браузере (с --start или --agent)')
    timing = parser.add_mutually_exclusive_group()
    timing.add_argument('--no-progress', action='store_true', help='Не сообщать агенту ход долгого сбора')
    timing.add_argument('--chat-progress', action='store_true', help='Для чата сообщать ход сбора через минуту, затем каждые 12 минут')
    parser.add_argument('--no-attachments', action='store_true', help='Пропустить вложения при полном сборе')
    parser.add_argument('--skip-unread', action='store_true', help='Запрашивать тексты только уже прочитанных писем')
    parser.add_argument('--supplements', metavar='PATH', help='Дополнить полный сбор вложениями из локального EML или MBOX')
    parser.add_argument('--audit-templates', action='store_true', help='Сохранить рядом с HTML сводку по шаблонам писем (с --start или --agent)')
    parser.add_argument('--no-template-hints',action='store_true',
                        help='Не выводить агенту коды шаблонов для проверки (с --start или --agent)')
    # Не повторяем неизвестные аргументы в терминале, в них могут оказаться данные доступа.
    try:
        args, unknown = parser.parse_known_args()
    except argparse.ArgumentError:
        parser.error('Проверьте параметры команды. Справка доступна по --help.')
    if unknown:
        parser.error('Неизвестный параметр. Список доступных параметров приведён в --help.')
    standalone = args.agent or args.start
    if args.skip_unread and not standalone:
        parser.error('Для --skip-unread нужен --start или --agent.')
    if args.supplements is not None and (not standalone or args.no_attachments or args.texts is not None):
        parser.error('Для файла с вложениями нужен --start или --agent без --texts и --no-attachments.')
    if args.no_attachments and not standalone:
        parser.error('Параметр --no-attachments доступен с --start или --agent.')
    if args.choose_account and not args.start:
        parser.error('Для выбора ящика используйте --start и --choose-account вместе.')
    if args.texts is not None and (args.texts<0 or not (args.claude or standalone)):
        parser.error('Выберите --start, --agent или --claude. После --texts укажите целое число от 0.')
    if not standalone:
        if (args.no_open or args.output is not None or args.audit_templates or args.no_template_hints
                or args.no_progress or args.chat_progress):
            parser.error('Параметры сохранения и проверки при сборе доступны с --start или --agent.')
        if args.check_templates:
            from .contribute import check_cases
            try:
                print(check_cases(args.check_templates))
            except ValueError:
                parser.error('Проверьте коды шаблонов. Список доступен по --contribute.')
            return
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
        if args.manual or args.claude:
            return start(claude_texts=(args.texts or 0) if args.claude else None)
    # Без параметров разрешён только разовый вход. Сохранённое подключение
    # проверяем лишь при явном --start или --agent.
    direct = not standalone
    from . import agent
    from .intake import InputError
    try:
        output = agent.output_path(args.output)
    except InputError as error:
        parser.error(str(error))
    options = {}
    if args.chat_progress:
        options['chat_progress'] = True
    if args.skip_unread:
        options['skip_unread'] = True
    if args.no_attachments:
        options['attachments'] = False
    if args.supplements is not None:
        options['supplements'] = args.supplements
    agent.run(args.texts, output, open_browser=not args.no_open, **options,
              progress=standalone and not args.no_progress,
              template_hints=standalone and not args.no_template_hints and args.texts!=0,
              audit_templates=args.audit_templates, allow_prompt=direct or args.start,
              choose_account=direct or args.choose_account)


if __name__ == '__main__':
    main()
