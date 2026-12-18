"""Памятка должна открываться на чистом компьютере без учётных данных."""
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch
import zipfile

import build_pyz
from mail_lens import __main__ as cli, agent
from mail_lens.intake import InputError


class PublicGuide(unittest.TestCase):
    def test_setup_does_not_connect_or_start_a_browser(self):
        with patch.object(cli, 'start', side_effect=AssertionError), \
             patch.object(agent, 'agent_connection', side_effect=AssertionError), \
             patch('subprocess.Popen', side_effect=AssertionError), \
             patch('socket.socket.connect', side_effect=AssertionError), \
             patch('webbrowser.open', side_effect=AssertionError), \
             patch('sys.argv', ['mail-lens','--setup']), redirect_stdout(io.StringIO()) as out:
            cli.main()
        for keyword in ('платная подписка Яндекс 360', 'для бизнеса', 'Собрать обзор',
                        'https://yandex.ru/dev/yandex-360/mcp/ru/#access',
                        'https://yandex.ru/dev/yandex-360/mcp/ru/mail#connect',
                        'Как получить токен', 'Не отправляйте токен',
                        'https://id.yandex.ru/personal/data-access'):
            self.assertIn(keyword, out.getvalue())
        for jargon in ('python3', 'SHA-256', '--setup', 'Authorization', 'config.toml'):
            self.assertNotIn(jargon, out.getvalue())

    def test_technical_connection_details_are_in_reference(self):
        manual=(Path(__file__).resolve().parents[1]/'docs/chat.md').read_text(encoding='utf-8')
        for keyword in ('https://mcp.360.yandex.net/v1/mail/mcp','Authorization',
                        'OAuth ', 'YANDEX_MAIL_AUTHORIZATION','Codex','Claude Code','--agent'):
            self.assertIn(keyword, manual)

    def test_quick_start_delegates_the_whole_run(self):
        readme=(Path(__file__).resolve().parents[1]/'README.md').read_text(encoding='utf-8')
        start=readme.split('## Быстрый старт',1)[1].split('## ',1)[0]
        intro,block=start.split('```text',1)
        prompt=block.split('```',1)[0]
        for name in ('ChatGPT','Codex','Claude Code'):
            self.assertIn(name,intro)
        # Запрос иногда копируют в обычный чат без пояснений из README.
        for step in ('Codex','Claude Code','на моём компьютере','skills/mail-lens/SKILL.md',
                     'собери','проверь','Дождись','присылать файлы или токен'):
            self.assertIn(step,prompt)
        self.assertNotRegex(prompt.lower(),r'не\s+читай\b')
        for jargon in ('python3', 'SHA-256', '--setup', '--version', 'config.toml'):
            self.assertNotIn(jargon,start)

    def test_chat_launch_and_update_interval_agree_across_guides(self):
        root = Path(__file__).resolve().parents[1]
        for path in ('README.md', 'llms.txt', 'docs/chat.md', 'skills/mail-lens/SKILL.md'):
            with self.subTest(path=path):
                text = (root / path).read_text(encoding='utf-8')
                self.assertIn('--start --chat-progress', text)
                self.assertIn('10–15 минут', text)
                self.assertNotRegex(text.lower(), r'раз в (?:пять|5) минут')
                if path!='README.md':
                    self.assertIn('60 секунд', text)
        skill = (root / 'skills/mail-lens/SKILL.md').read_text(encoding='utf-8')
        self.assertIn('python3 -I -B ./mail-lens.pyz --start --chat-progress', skill)
        self.assertIn('python3 -B -m mail_lens --start --chat-progress', skill)
        self.assertIn('--agent --chat-progress', skill)
        self.assertIn('вместо `--chat-progress`', skill)
        self.assertNotIn('предложи проверить обновления программы', skill)

    def test_first_message_is_short_and_does_not_promise_a_deadline(self):
        root = Path(__file__).resolve().parents[1]
        skill = (root / 'skills/mail-lens/SKILL.md').read_text(encoding='utf-8')
        section = skill.split('### Что сказать перед сбором', 1)[1].split('### ', 1)[0]
        example = next(line for line in section.splitlines() if line.startswith('> '))
        self.assertLessEqual(len(example), 220)
        self.assertIn('Яндекс Почт', example)
        self.assertIn('итоги года', example)
        self.assertNotRegex(example.lower(), r'провайдер|pdf|mcp|oauth|шифров|в один клик|полчаса|--|\d+ минут')

    def test_agent_guides_distinguish_saved_stories_from_a_temporary_tab(self):
        root = Path(__file__).resolve().parents[1]
        for path in ('skills/mail-lens/SKILL.md', 'llms.txt'):
            with self.subTest(path=path):
                text = (root / path).read_text(encoding='utf-8')
                for marker in ('MAIL_LENS_YEAR_FILE', 'MAIL_LENS_YEAR_OPEN_FAILED',
                               'MAIL_LENS_YEAR_SAVE_FAILED', 'MAIL_LENS_YEAR_READY'):
                    self.assertIn(marker, text)
                self.assertIn('~/.mail-lens/reports/', text)
                self.assertIn('--output', text)

    def test_setup_cannot_be_combined_with_access(self):
        for other in (['--agent'], ['--claude'], ['--contribute'], ['--texts','0'],
                      ['--output','PRIVATE_MARKER'], ['--no-open'], ['--audit-templates'],
                      ['--agent=PRIVATE_MARKER'], ['--setup=PRIVATE_MARKER']):
            with self.subTest(other=other), patch('sys.argv',['mail-lens','--setup',*other]), \
                 patch.object(agent,'run',side_effect=AssertionError), patch.object(cli,'start',side_effect=AssertionError), \
                 redirect_stderr(io.StringIO()) as errors, redirect_stdout(io.StringIO()) as out, \
                 self.assertRaises(SystemExit) as exc:
                cli.main()
            self.assertEqual(exc.exception.code,2)
            self.assertNotIn('PRIVATE_MARKER', errors.getvalue()+out.getvalue())

    def test_archive_has_guide_and_agent_instructions(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'mail-lens.pyz'
            p.write_bytes(build_pyz.build())
            with zipfile.ZipFile(p) as z:
                skill=z.read('skills/mail-lens/SKILL.md').decode()
                guide=z.read('mail_lens/setup.md').decode()
                for word in ('ChatGPT','Codex','Claude Code','#быстрый-старт',
                             '--start','--choose-account','SHA-256','Почту не подключай',
                             'Все команды выполняй сам','Не проси открывать терминал',
                             'Дождись завершения того же процесса','--setup',
                             '--start --chat-progress','10–15 минут','12 минут','MAIL_LENS_WAIT rate_limited N',
                             'MAIL_LENS_PROGRESS headers 20 4 200 3','--no-progress','▰▰▱▱▱▱▱▱▱▱',
                             'платная подписка Яндекс 360','yandex_mail','mail#connect',
                             'https://mcp.360.yandex.net/v1/mail/mcp'):
                    self.assertIn(word,skill)
            proc=subprocess.run([sys.executable,'-I','-B','-S',str(p),'--setup'],
                env={'HOME':folder,'USERPROFILE':folder,'PATH':'','SYSTEMROOT':os.environ.get('SYSTEMROOT','')},
                cwd=folder,capture_output=True,timeout=10)
            self.assertEqual(proc.returncode,0)
            self.assertEqual(proc.stdout.decode().strip().replace('\r\n','\n'),guide.strip())
            self.assertEqual(list(p.parent.iterdir()),[p])

    def test_rejects_output_in_checkout_or_unpacked_project(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ('clone','worktree','source'):
                base=root/name
                (base/'nested').mkdir(parents=True)
                if name=='clone':(base/'.git').mkdir()
                elif name=='worktree':(base/'.git').touch()
                else:
                    (base/'build_pyz.py').touch()
                    (base/'mail_lens').mkdir()
                with self.subTest(name=name), self.assertRaises(InputError):
                    agent.output_path(str(base/'nested'/'example.html'))
