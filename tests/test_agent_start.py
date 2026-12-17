"""Автономный обзор из чата. Все точки доступа к почте, файлам и браузеру подменены."""
import io
import json
import os
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import ANY, patch

from mail_lens import __main__ as cli
from mail_lens import agent
from mail_lens.intake import InputError
from mail_lens.yandex import YandexError


_PRIVATE = 'synthetic-mail-content'


class AgentStartTests(unittest.TestCase):
    def setUp(self):
        guard = ExitStack()
        self.addCleanup(guard.close)
        self.server = guard.enter_context(patch.object(cli, 'start'))
        self.connect = guard.enter_context(patch.object(agent, 'agent_connection'))
        self.scan = guard.enter_context(patch.object(agent, 'scan'))
        self.save = guard.enter_context(patch.object(agent, 'save_report'))
        self.open = guard.enter_context(patch.object(agent.webbrowser, 'open', return_value=True))
        self.stdout = guard.enter_context(redirect_stdout(io.StringIO()))
        self.stderr = guard.enter_context(redirect_stderr(io.StringIO()))
        self.scan.return_value = {'mode':'general', 'sources':{'example':_PRIVATE}}
        self.path = Path(guard.enter_context(tempfile.TemporaryDirectory()))/'Разбор почты.html'
        self.folder = guard.enter_context(patch.object(agent, '_private_folder', return_value=self.path.parent))
        self.save.return_value = self.path

    def tearDown(self):
        self.server.assert_not_called()
        self.assertNotIn(_PRIVATE, self.stdout.getvalue()+self.stderr.getvalue())

    def launch(self, *args):
        with patch('sys.argv', ['mail-lens', *args]):
            cli.main()

    def test_opening_the_file_only_prompts_for_a_token_before_collecting(self):
        def input_token(texts):
            self.scan.assert_not_called()
            self.connect.assert_not_called()
            self.open.assert_not_called()
            return client
        client = self.connect.return_value
        with patch.object(agent, 'prompt_connection', side_effect=input_token) as prompt:
            self.launch()
        prompt.assert_called_once_with(None)
        self.connect.assert_not_called()
        self.scan.assert_called_once_with(client, max_bodies=None, link=True, unsubscribe=True)
        self.save.assert_called_once_with(self.scan.return_value, output=self.path)
        self.open.assert_called_once_with(self.path.as_uri())

    def test_cancel_from_the_file_never_falls_back_to_saved_access_or_import(self):
        with patch.object(agent, 'prompt_connection', side_effect=SystemExit), self.assertRaises(SystemExit):
            self.launch()
        self.connect.assert_not_called()
        self.scan.assert_not_called()
        self.open.assert_not_called()
        self.save.assert_not_called()

    def test_default_scans_once_then_opens_the_saved_file(self):
        self.launch('--agent')
        self.connect.assert_called_once_with()
        self.scan.assert_called_once_with(self.connect.return_value, max_bodies=None, link=True, unsubscribe=True,progress=ANY,template_hints=set())
        self.save.assert_called_once_with(self.scan.return_value, output=self.path)
        self.assertEqual(self.stdout.getvalue().splitlines(), [str(self.path)])
        self.open.assert_called_once_with(self.path.as_uri())

    def test_start_reuses_the_connection_without_a_prompt(self):
        with patch.object(agent, 'prompt_connection') as prompt:
            self.launch('--start')
        self.connect.assert_called_once_with()
        prompt.assert_not_called()
        self.scan.assert_called_once_with(self.connect.return_value, max_bodies=None, link=True, unsubscribe=True,progress=ANY,template_hints=set())
        self.open.assert_called_once_with(self.path.as_uri())

    def test_long_scan_reports_safe_counts_and_stage_estimates_each_minute(self):
        def scan(client, *, progress, **options):
            def tick(at, **fields):
                clock.return_value = at
                progress(dict(subject=_PRIVATE, **fields))
                if at and at % 60 == 0:
                    progress.emit()
            tick(0, total=1000, examined=0)
            tick(30, total=1000, examined=100)
            tick(60, total=1000, examined=200)
            tick(61, total=1000, examined=210)
            tick(90, body_planned=500, resumed=200, body_requests=0)
            tick(120, body_planned=500, resumed=200, body_requests=50)
            tick(180, body_planned=500, resumed=200, body_requests=100)
            tick(240, newsletters_planned=10, newsletters_processed=0)
            return self.scan.return_value
        self.scan.side_effect = scan
        with patch.object(agent, 'monotonic', return_value=0) as clock:
            self.launch('--start')
        self.assertEqual(self.stderr.getvalue().splitlines(), [
            'MAIL_LENS_PROGRESS headers 20 4 200 0',
            'MAIL_LENS_PROGRESS texts 50 3 250 0',
            'MAIL_LENS_PROGRESS texts 60 3 300 0',
            'MAIL_LENS_PROGRESS lists 0 - 0 0',
        ])
        self.assertEqual(self.stdout.getvalue().splitlines(), [str(self.path)])

    def test_timer_reports_stalled_scan_without_another_callback_or_stale_eta(self):
        with patch.object(agent, 'monotonic', return_value=0) as clock:
            progress = agent.Progress()
            progress(dict(total=100, examined=0))
            clock.return_value = 40
            progress(dict(total=100, examined=20))
            def wait(seconds):
                self.assertEqual(seconds, 60)
                clock.return_value = next(times)
                return clock.return_value > 120
            times = iter((60, 120, 180))
            with patch.object(progress.stop, 'wait', side_effect=wait):
                progress.watch()
        self.assertEqual(self.stderr.getvalue().splitlines(), [
            'MAIL_LENS_PROGRESS headers 20 4 20 20',
            'MAIL_LENS_PROGRESS headers 20 - 20 80',
        ])

    def test_header_progress_and_stop_notice_use_distinct_message_count(self):
        progress=agent.Progress()
        stats=dict(total=100,examined=102,headers_unique=91)
        progress(stats)
        progress.emit()
        agent._notice('connection_failed','none',coverage=dict(stats,interrupted=True),progress=True)
        self.assertIn('MAIL_LENS_PROGRESS headers 91 - 91 0',self.stderr.getvalue())
        self.assertIn('Проверено заголовков — 91',self.stderr.getvalue())
        self.assertNotIn('102',self.stderr.getvalue())

    def test_read_stop_does_not_claim_newsletter_checks_completed(self):
        stats=dict(reading_stopped=True,body_processed=40,body_planned=240,
                   newsletters_processed=17,newsletters_planned=17)
        agent._notice('rate_limited','resume',coverage=stats,progress=True)
        self.assertIn('40 из 240',self.stderr.getvalue())
        self.assertNotIn('рассылок',self.stderr.getvalue())
        stats.update(body_processed=240,newsletters_processed=6)
        agent._notice('rate_limited','resume',coverage=stats,progress=True)
        self.assertIn('6 из 17',self.stderr.getvalue())

    def test_progress_does_not_report_completion_or_guess_during_local_work(self):
        progress = agent.Progress()
        for fields in (dict(body_planned=0),
                       dict(newsletters_planned=0, newsletters_processed=0),
                       dict(body_planned=10, body_requests=2, reading_stopped=True)):
            progress(fields)
            progress.emit()
        self.assertEqual(self.stderr.getvalue(), '')
        for fields in (dict(total=3, examined=4), dict(total=10**400, examined=11),
                       dict(selecting=True), dict(assembling=True, body_planned=10, body_requests=10)):
            progress(fields)
            progress.emit()
        self.assertEqual(self.stderr.getvalue().splitlines(), [
            'MAIL_LENS_PROGRESS headers - - 4 0',
            'MAIL_LENS_PROGRESS headers - - 11 0',
            'MAIL_LENS_PROGRESS select - - - 0',
            'MAIL_LENS_PROGRESS report - - - 0',
        ])

    def test_progress_does_not_guess_totals_or_report_fast_runs(self):
        with patch.object(agent, 'monotonic', return_value=0) as clock:
            progress = agent.Progress()
            progress(dict(total=0, examined=0))
            self.assertEqual(self.stderr.getvalue(), '')
            clock.return_value = 61
            progress(dict(total=0, examined=10))
            progress.emit()
            clock.return_value = 245
            progress(dict(body_planned=0))
            progress(dict(newsletters_planned=0, newsletters_processed=0))
        self.assertEqual(self.stderr.getvalue().splitlines(), ['MAIL_LENS_PROGRESS headers - - 10 0'])
        self.launch('--start','--no-progress')
        self.assertNotIn('progress', self.scan.call_args.kwargs)

    def test_explicit_choice_skips_the_saved_connection_entirely(self):
        with patch.object(agent, 'prompt_connection') as prompt:
            self.launch('--start', '--choose-account')
        self.connect.assert_not_called()
        prompt.assert_called_once_with(None)
        self.scan.assert_called_once_with(prompt.return_value, max_bodies=None, link=True, unsubscribe=True,progress=ANY,template_hints=set())
        self.open.assert_called_once_with(self.path.as_uri())

    def test_start_prompts_before_reading_and_keeps_the_requested_limit(self):
        self.connect.side_effect = InputError(_PRIVATE)
        with patch.object(agent, 'prompt_connection') as prompt:
            self.launch('--start', '--texts', '0', '--no-open', '--output', str(self.path))
        prompt.assert_called_once_with(0)
        self.connect.assert_called_once_with()
        self.scan.assert_called_once_with(prompt.return_value, max_bodies=0, link=True, unsubscribe=True,progress=ANY)
        self.save.assert_called_once_with(self.scan.return_value, output=self.path)
        self.open.assert_not_called()

    def test_start_never_opens_a_prompt_after_a_failed_read(self):
        with patch.object(agent, 'prompt_connection') as prompt:
            for error in (InputError(_PRIVATE), YandexError(_PRIVATE)):
                self.scan.side_effect = error
                with self.assertRaises(SystemExit):
                    self.launch('--start')
            self.connect.side_effect = InputError(_PRIVATE)
            with self.assertRaises(SystemExit):
                self.launch('--agent')
        prompt.assert_not_called()
        self.assertEqual(self.scan.call_count, 2)
        self.save.assert_not_called()
        self.open.assert_not_called()

    def test_private_folder_failure_stops_before_reading_any_mail(self):
        for error in (PermissionError, FileExistsError):
            self.stderr.truncate(0)
            self.stderr.seek(0)
            self.folder.side_effect = error(_PRIVATE)
            with self.subTest(error=error), self.assertRaises(SystemExit):
                self.launch('--agent')
            self.assertIn('0700', self.stderr.getvalue())
            self.assertIn('~/.mail-lens/reports', self.stderr.getvalue())
        self.connect.assert_not_called()
        self.scan.assert_not_called()

    def test_certificate_diagnostic_survives_agent_error_handling(self):
        self.scan.side_effect = agent.CertificateError()
        with self.assertRaises(SystemExit):
            self.launch('--agent')
        self.assertIn('сертификат', self.stderr.getvalue())
        self.assertIn('MAIL_LENS_FAILED certificate_failed none', self.stderr.getvalue())
        self.assertIn('Отчёт не создан', self.stderr.getvalue())
        self.assertFalse(self.stdout.getvalue())
        self.save.assert_not_called()

    def test_partial_headers_keep_path_and_stop_even_if_browser_opens(self):
        self.scan.return_value['coverage'] = dict(interrupted=True,access_denied=True,examined=123)
        with self.assertRaises(SystemExit) as exc:
            self.launch('--start','--no-progress')
        self.assertEqual(exc.exception.code,3)
        self.assertEqual(self.stdout.getvalue().splitlines(),[str(self.path)])
        self.assertIn('MAIL_LENS_PARTIAL access_denied none',self.stderr.getvalue())
        self.assertNotIn('123',self.stderr.getvalue())
        self.assertNotIn('Отчёт не создан',self.stderr.getvalue())
        self.open.assert_called_once_with(self.path.as_uri())
        self.scan.assert_called_once()

    def test_local_copy_is_checked_before_connecting(self):
        with patch('mail_lens.supplements.load_supplements',side_effect=InputError(_PRIVATE)), \
                self.assertRaises(SystemExit):
            self.launch('--start','--supplements','copy.eml')
        self.connect.assert_not_called()
        self.scan.assert_not_called()
        self.assertIn('файл локальных уточнений',self.stderr.getvalue())
        self.assertNotIn('права на чтение',self.stderr.getvalue())

    def test_attachment_options_are_forwarded_to_scan(self):
        self.launch('--agent','--no-attachments')
        self.assertIs(self.scan.call_args.kwargs['attachments'],False)
        with patch('mail_lens.supplements.load_supplements') as load:
            self.launch('--agent','--supplements','copy.eml')
        load.assert_called_once_with('copy.eml')
        self.assertIs(self.scan.call_args.kwargs['refine_rows'],load.return_value)

    @unittest.skipUnless(os.name == 'posix', 'В Windows для сохранения используется переименование')
    def test_unsupported_output_drive_fails_before_connecting(self):
        with patch.object(os, 'link', side_effect=OSError), self.assertRaises(SystemExit):
            self.launch('--start', '--output', str(self.path))
        self.connect.assert_not_called()
        self.scan.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_explicit_limit_and_output_without_a_browser(self):
        for texts in (0, 500, 501, 500_000):
            with self.subTest(texts=texts), patch.object(Path, 'exists', return_value=False), \
                    patch.object(Path, 'is_symlink', return_value=False):
                self.launch('--agent', '--texts', str(texts), '--no-open', '--output', str(self.path))
                options={'template_hints':set()} if texts else {}
                self.scan.assert_called_with(self.connect.return_value, max_bodies=texts, link=True, unsubscribe=True,progress=ANY,**options)
                self.save.assert_called_with(self.scan.return_value, output=self.path)
        self.open.assert_not_called()

    def test_invalid_options_and_paths_stop_before_connecting(self):
        for args in (['--choose-account'], ['--agent','--choose-account'], ['--setup','--choose-account'],
                     ['--check-templates'], ['--check-templates','order-ru',_PRIVATE],
                     ['--check-templates','ride-ru','--start'], ['--agent','--check-templates','taxi-ru'],
                     ['--check-templates','receipt-ru','--texts','2'], ['--no-template-hints'],
                     ['--manual','--start'], ['--manual','--agent'], ['--manual','--claude'],
                     ['--manual','--texts','0'], ['--manual','--no-open'], ['--manual','--choose-account'],
                     ['--start','--setup'], ['--start','--agent'], ['--start','--token',_PRIVATE],
                     ['--agent','--claude'], ['--start','--texts','1.5'], ['--agent','--texts','-1'],
                     ['--audit-templates'], ['--claude','--audit-templates'],
                     ['--agent','--token',_PRIVATE], ['--agent','--texts',_PRIVATE],
                     ['--output','a.html'], ['--no-open'], ['--claude','--no-open'],
                     ['--claude','--output','a.html'], ['--agent','--output','report.txt'],
                     ['--agent','--output','bad\nname.html'],
                     ['--agent','--output',str(Path(__file__)/'child.html')]):
            with self.subTest(args=args), self.assertRaises(SystemExit) as failure:
                self.launch(*args)
            self.assertEqual(failure.exception.code, 2)
        for exists, symlink in ((True,False), (False,True)):
            with patch.object(Path, 'exists', return_value=exists), \
                    patch.object(Path, 'is_symlink', return_value=symlink), self.assertRaises(SystemExit):
                self.launch('--agent','--output','existing.html')
        self.connect.assert_not_called()
        self.scan.assert_not_called()
        self.save.assert_not_called()
        self.open.assert_not_called()

    def test_agent_gets_only_catalogue_checks_after_a_successful_save(self):
        def scan(*args,**kwargs):
            kwargs['template_hints'].update({'taxi-ru+columns','order-ru+generic+stack',_PRIVATE,
                                             'receipt-ru+refund','order-ru+copy','taxi-ru\n'+_PRIVATE})
            return self.scan.return_value
        self.scan.side_effect=scan
        with patch.object(agent,'prompt_connection') as prompt, patch.object(agent,'write_new_file') as write:
            self.launch('--start')
        self.assertEqual(self.stdout.getvalue().splitlines(),[str(self.path)])
        self.assertEqual(self.stderr.getvalue().splitlines(),['MAIL_LENS_CHECK order-ru+generic+stack taxi-ru+columns'])
        prompt.assert_not_called()
        write.assert_not_called()
        self.assertEqual(self.scan.call_count,1)
        self.stderr.seek(0)
        self.stderr.truncate(0)
        self.save.side_effect=OSError(_PRIVATE)
        with self.assertRaises(SystemExit):
            self.launch('--agent')
        self.assertNotIn('MAIL_LENS_CHECK',self.stderr.getvalue())

    def test_no_hints_is_explicit_and_never_creates_a_sidecar(self):
        self.launch('--start','--no-template-hints')
        self.scan.assert_called_once_with(self.connect.return_value,max_bodies=None,link=True,unsubscribe=True,progress=ANY)
        self.assertEqual(self.stderr.getvalue(),'')

    def test_batch_does_not_connect_or_start_a_browser(self):
        self.launch('--check-templates','taxi-ru+columns','taxi-ru+columns','order-ru+generic+stack')
        self.assertEqual(self.stdout.getvalue().splitlines(),
                         ['taxi-ru+columns — совпало','order-ru+generic+stack — совпало'])
        self.connect.assert_not_called()
        self.scan.assert_not_called()
        self.open.assert_not_called()
        self.save.assert_not_called()

    def test_audit_writes_only_safe_counts_beside_html_and_never_opens_json(self):
        counts = dict(service='Другой отправитель', category='Заказы', candidates=2,
                      bodies=1, linked=1, unlinked=1, templates=1)
        def scan(*args, **kwargs):
            kwargs['template_counts'].append(counts)
            return self.scan.return_value
        self.scan.side_effect = scan
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'Обзор.html'
            audit = path.with_suffix('.templates.json')
            self.save.return_value = path
            self.launch('--agent', '--audit-templates', '--output', str(path))
            self.assertEqual(json.loads(audit.read_text('utf-8')), [counts])
            if os.name == 'posix':
                self.assertEqual(audit.stat().st_mode & 0o777, 0o600)
            self.open.assert_called_once_with(path.as_uri())
            self.assertEqual(self.stdout.getvalue().splitlines(), [str(path)])
            with self.assertRaises(SystemExit):
                self.launch('--agent', '--audit-templates', '--output', str(path))
            self.connect.assert_called_once_with()

    def test_audit_skips_taken_default_basenames_and_rejects_raw_fields(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(agent, '_private_folder', return_value=Path(folder)):
            (Path(folder) / 'Разбор почты.templates.json').write_text('[]')
            path = Path(folder) / 'Разбор почты (2).html'
            self.save.return_value = path
            def unsafe(*args, **kwargs):
                kwargs['template_counts'].append({'subject':_PRIVATE})
                return self.scan.return_value
            self.scan.side_effect = unsafe
            with self.assertRaises(SystemExit):
                self.launch('--agent', '--audit-templates')
            self.save.assert_called_once_with(self.scan.return_value, output=path)
            self.assertFalse(path.with_suffix('.templates.json').exists())
            self.assertIn('Обзор сохранён', self.stderr.getvalue())

    def test_audit_race_keeps_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'Обзор.html'
            audit = path.with_suffix('.templates.json')
            def save(report, output):
                audit.write_text(_PRIVATE)
                return path
            self.save.side_effect = save
            with self.assertRaises(SystemExit):
                self.launch('--agent', '--audit-templates', '--output', str(path))
            self.assertEqual(audit.read_text(), _PRIVATE)
            self.open.assert_not_called()

    def test_mcp_errors_never_open_a_login_or_print_error_payloads(self):
        for target, error in ((self.connect,InputError(_PRIVATE)), (self.scan,YandexError(_PRIVATE)),
                              (self.scan,RuntimeError(_PRIVATE))):
            target.side_effect = error
            with self.assertRaises(SystemExit) as failure:
                self.launch('--agent')
            self.assertEqual(failure.exception.code, 1)
            target.side_effect = None
        self.assertIn('Яндекс Почт', self.stderr.getvalue())
        self.assertEqual(self.stdout.getvalue(), '')
        self.save.assert_not_called()
        self.open.assert_not_called()

    def test_output_race_never_opens_an_existing_file(self):
        self.save.side_effect = FileExistsError(_PRIVATE)
        with self.assertRaises(SystemExit) as failure:
            self.launch('--agent')
        self.assertEqual(failure.exception.code, 1)
        self.assertEqual(self.stdout.getvalue(), '')
        self.open.assert_not_called()

    def test_default_race_reuses_scan_and_finds_another_pair(self):
        second = self.path.with_name('Разбор почты (2).templates.json')
        third = self.path.with_name('Разбор почты (3).html')
        def save(report, output):
            if output == self.path:
                self.path.write_text(_PRIVATE)
                second.write_text(_PRIVATE)
                raise FileExistsError
            return output
        self.save.side_effect = save
        self.launch('--agent', '--audit-templates')
        self.scan.assert_called_once()
        self.assertEqual([call.kwargs['output'] for call in self.save.call_args_list], [self.path, third])
        self.assertEqual(self.path.read_text(), _PRIVATE)
        self.assertEqual(second.read_text(), _PRIVATE)
        self.assertTrue(third.with_suffix('.templates.json').is_file())
        self.open.assert_called_once_with(third.as_uri())

    def test_explicit_race_does_not_change_filename(self):
        def save(report, output):
            output.write_text(_PRIVATE)
            raise FileExistsError
        self.save.side_effect = save
        with self.assertRaises(SystemExit):
            self.launch('--agent', '--output', str(self.path))
        self.save.assert_called_once()
        self.assertEqual(self.path.read_text(), _PRIVATE)
        self.open.assert_not_called()

    def test_incomplete_scan_and_failed_browser_keep_local_result(self):
        self.scan.return_value['coverage'] = {'partial':True}
        self.open.side_effect = OSError(_PRIVATE)
        self.launch('--agent')
        self.assertIn(str(self.path), self.stdout.getvalue())
        self.assertIn('часть', self.stderr.getvalue().lower())
        self.assertIn('MAIL_LENS_PARTIAL partial none', self.stderr.getvalue())
        self.assertIn('браузер', self.stderr.getvalue().lower())
