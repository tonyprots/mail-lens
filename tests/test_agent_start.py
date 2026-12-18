"""Автономный обзор из чата. Все точки доступа к почте, файлам и браузеру подменены."""
import io
import json
import os
import ssl
import subprocess
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import ANY, patch

from mail_lens import __main__ as cli
from mail_lens import agent, connection
from mail_lens.intake import InputError
from mail_lens.yandex import RateLimitError, YandexError


_PRIVATE = 'synthetic-mail-content'


class AgentStartTests(unittest.TestCase):
    def setUp(self):
        guard = ExitStack()
        self.addCleanup(guard.close)
        self.server = guard.enter_context(patch.object(cli, 'start'))
        self.connect = guard.enter_context(patch.object(agent, 'agent_connection'))
        self.https = guard.enter_context(patch('http.client.HTTPSConnection'))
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
        self.scan.assert_called_once_with(client, max_bodies=None, link=True, unsubscribe=True, year_preview=ANY)
        self.save.assert_called_once_with(self.scan.return_value, output=self.path)
        self.open.assert_called_once_with(self.path.as_uri())

    def test_skip_unread_is_forwarded_to_the_collector(self):
        self.launch('--agent','--skip-unread')
        self.assertTrue(self.scan.call_args.kwargs['skip_unread'])

    def test_header_progress_uses_whole_mailbox_denominator_only_in_history(self):
        with patch.object(agent,'monotonic',return_value=0) as clock:
            monitor=agent.Progress()
            monitor(dict(recent_headers=True,scanning_headers=True,headers_unique=12,total=600))
            clock.return_value=60
            monitor(dict(recent_headers=True,scanning_headers=True,headers_unique=60,total=600))
            monitor.emit()
            monitor(dict(scanning_headers=True,headers_unique=60,total=600,body_planned=30,body_processed=22))
            monitor.emit()
        self.assertEqual(self.stderr.getvalue().splitlines(),[
            'MAIL_LENS_PROGRESS recent_headers - - 60 0',
            'MAIL_LENS_PROGRESS headers 10 - 60 0'])

    def test_year_and_history_progress_have_independent_counts_and_estimates(self):
        with patch.object(agent, 'monotonic', return_value=0) as clock:
            monitor=agent.Progress()
            monitor(dict(reading_history=False,stage_processed=0,stage_planned=30))
            clock.return_value=60
            monitor(dict(reading_history=False,stage_processed=10,stage_planned=30))
            monitor.emit()
            monitor(dict(year_assembling=True))
            monitor.emit()
            monitor(dict(reading_history=True,stage_processed=0,stage_planned=600))
            monitor.emit()
        self.assertEqual(self.stderr.getvalue().splitlines(),[
            'MAIL_LENS_PROGRESS year 33 2 10 0',
            'MAIL_LENS_PROGRESS year_report - - - 0',
            'MAIL_LENS_PROGRESS history 0 - 0 0'])

    def test_limited_launch_skips_year_file(self):
        self.launch('--agent','--texts','50')
        self.assertNotIn('year_preview', self.scan.call_args.kwargs)

    def collect_with_year(self, *args, year_preview, **options):
        from mail_lens.engine import report
        sample=report([],today='2027-01-30')
        sample['coverage']['year_preview']=True
        sample['extra']=_PRIVATE
        year_preview(sample)
        return self.scan.return_value

    def test_year_file_is_ready_before_history_and_only_final_path_goes_to_stdout(self):
        from threading import Event
        entered,release,exited=Event(),Event(),Event()
        year=self.path.with_name('Итоги 2027.html')
        def browser(url):
            if url==year.as_uri():
                entered.set()
                release.wait(5)
                exited.set()
            return True
        def collect(*args,**options):
            result=self.collect_with_year(*args,**options)
            self.assertTrue(entered.wait(2))
            self.assertFalse(exited.is_set())
            self.assertEqual(self.stderr.getvalue().splitlines(),['MAIL_LENS_YEAR_FILE '+year.name])
            self.assertNotIn(_PRIVATE,year.read_text(encoding='utf-8'))
            self.assertFalse(self.stdout.getvalue())
            return result
        self.scan.side_effect=collect
        self.open.side_effect=browser
        try:
            self.launch('--start','--chat-progress')
        finally:
            release.set()
        self.assertTrue(exited.wait(2))
        self.assertEqual([c.args[0] for c in self.open.call_args_list],[year.as_uri(),self.path.as_uri()])
        self.assertEqual(self.stdout.getvalue().splitlines(),[str(self.path)])
        self.assertTrue(year.is_file())

    def test_no_open_saves_numbered_year_files_without_claiming_the_final_name(self):
        self.scan.side_effect=self.collect_with_year
        self.path=self.path.with_name('итоги 2027.HTML')
        self.save.return_value=self.path
        previous=self.path.with_name('Итоги 2027 (2).html')
        previous.write_text(_PRIVATE)
        self.launch('--agent','--no-open','--output',str(self.path))
        self.launch('--agent','--no-open','--no-progress','--output',str(self.path))
        self.open.assert_not_called()
        self.assertFalse(self.path.exists())
        self.assertEqual(previous.read_text(),_PRIVATE)
        for n in (3,4):
            self.assertTrue(self.path.with_name(f'Итоги 2027 ({n}).html').is_file())
        self.assertEqual(self.stderr.getvalue().splitlines(),['MAIL_LENS_YEAR_FILE Итоги 2027 (3).html'])
        self.assertEqual(self.stdout.getvalue().splitlines(),[str(self.path)]*2)

    def test_browser_refusal_and_later_pause_leave_the_year_available(self):
        from threading import Event
        notified=Event()
        write=self.stderr.write
        def watch(text):
            written=write(text)
            if 'MAIL_LENS_YEAR_OPEN_FAILED' in text:
                notified.set()
            return written
        self.scan.side_effect=self.collect_with_year
        self.scan.return_value['coverage']=dict(reading_stopped=True,connection_failed=True)
        self.open.return_value=False
        with patch.object(self.stderr,'write',side_effect=watch), patch('mail_lens.checkpoint.Checkpoint') as cache:
            cache.return_value.limited=False
            with self.assertRaises(SystemExit) as exc:
                self.launch('--agent')
            self.assertTrue(notified.wait(2))
        self.assertEqual(exc.exception.code,3)
        year=self.path.with_name('Итоги 2027.html')
        self.assertIn('MAIL_LENS_YEAR_FILE '+year.name,self.stderr.getvalue())
        self.assertNotIn(str(year.parent),self.stderr.getvalue())
        self.assertIn('MAIL_LENS_PAUSED',self.stderr.getvalue())
        self.assertTrue(year.is_file())
        self.assertFalse(self.path.exists())
        self.assertFalse(self.stdout.getvalue())
        self.save.assert_not_called()

    def test_failed_year_write_does_not_prevent_the_final_report(self):
        self.scan.side_effect=self.collect_with_year
        with patch('mail_lens.standalone.os.fsync',side_effect=OSError(_PRIVATE)):
            self.launch('--agent')
        self.assertEqual(self.stderr.getvalue().splitlines(),['MAIL_LENS_YEAR_SAVE_FAILED'])
        self.assertEqual(list(self.path.parent.iterdir()),[])
        self.open.assert_called_once_with(self.path.as_uri())
        self.assertEqual(self.stdout.getvalue().splitlines(),[str(self.path)])

    def test_skip_unread_is_explained_before_manual_input(self):
        with patch.object(agent, 'prompt_connection') as prompt:
            self.launch('--start', '--choose-account', '--skip-unread')
        prompt.assert_called_once_with(None, skip_unread=True)

    def test_verification_emits_only_counts_after_saving(self):
        coverage = dict(amounts_matched=7, orders_conflict=2, dates_unknown=4,
                        amounts_unknown=-1, orders_matched=_PRIVATE, dates_conflict=True, extra=5)
        self.scan.return_value['coverage'] = coverage
        self.launch('--agent')
        self.assertEqual(self.stderr.getvalue().splitlines(), [
            'MAIL_LENS_VERIFY amounts_matched=7 dates_unknown=4 orders_conflict=2'])
        coverage['evidence_failed'] = True
        self.launch('--start')
        self.assertEqual(self.stderr.getvalue().splitlines()[-1], 'MAIL_LENS_VERIFY evidence_failed=1')
        self.launch('--start', '--no-progress')
        self.assertEqual(len(self.stderr.getvalue().splitlines()), 2)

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
        self.scan.assert_called_once_with(self.connect.return_value, max_bodies=None, link=True, unsubscribe=True, year_preview=ANY,progress=ANY,template_hints=set())
        self.save.assert_called_once_with(self.scan.return_value, output=self.path)
        self.assertEqual(self.stdout.getvalue().splitlines(), [str(self.path)])
        self.open.assert_called_once_with(self.path.as_uri())

    def test_start_reuses_the_connection_without_a_prompt(self):
        with patch.object(agent, 'prompt_connection') as prompt:
            self.launch('--start')
        self.connect.assert_called_once_with()
        self.https.assert_not_called()
        prompt.assert_not_called()
        self.scan.assert_called_once_with(self.connect.return_value, max_bodies=None, link=True, unsubscribe=True, year_preview=ANY,progress=ANY,template_hints=set())
        self.open.assert_called_once_with(self.path.as_uri())

    def test_unavailable_cli_or_hidden_header_does_not_trigger_a_login(self):
        config = {'name': 'yandex_mail', 'enabled': True, 'transport': {
            'type': 'streamable_http', 'url': 'https://mcp.360.yandex.net/v1/mail/mcp',
            'http_headers': {'Authorization': 'OAuth ***'}}}
        self.connect.side_effect = connection.agent_connection
        with patch.object(agent, 'prompt_connection') as prompt, \
                patch.object(connection.shutil, 'which', return_value='test-cli'), \
                patch.object(connection.subprocess, 'run', side_effect=[
                    subprocess.TimeoutExpired('test-cli', 25, output=_PRIVATE),
                    subprocess.CompletedProcess([], 1, b'', _PRIVATE.encode()),
                    subprocess.CompletedProcess([], 0, json.dumps(config).encode(), b'')]):
            for code in ('connection_check_failed', 'connection_check_failed', 'connection_invalid'):
                self.stderr.seek(0)
                self.stderr.truncate()
                with self.subTest(code=code), self.assertRaises(SystemExit):
                    self.launch('--start')
                self.assertIn(f'MAIL_LENS_FAILED {code} none', self.stderr.getvalue())
        prompt.assert_not_called()
        self.https.assert_not_called()
        self.scan.assert_not_called()

    def test_missing_configuration_prompts_only_in_start_mode(self):
        self.connect.side_effect = connection.agent_connection
        with patch.object(agent, 'prompt_connection') as prompt, \
                patch.object(connection.shutil, 'which', return_value=None):
            with self.assertRaises(SystemExit):
                self.launch('--agent')
            self.assertIn('MAIL_LENS_FAILED connection_unavailable none', self.stderr.getvalue())
            prompt.assert_not_called()
            self.https.assert_not_called()
            self.launch('--start')
        prompt.assert_called_once_with(None)
        self.scan.assert_called_once()
        self.https.return_value.connect.assert_called_once_with()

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

    def test_chat_timer_reports_first_minute_then_every_twelve_across_stages(self):
        def scan(client, *, progress, **options):
            self.assertEqual(progress.interval, 12 * 60)
            return self.scan.return_value
        self.scan.side_effect = scan
        self.launch('--start', '--chat-progress')
        self.launch('--agent', '--chat-progress')
        self.assertNotIn('MAIL_LENS_PROGRESS',self.stderr.getvalue())
        for args in [('--chat-progress',), ('--start','--chat-progress','--no-progress')]:
            with self.assertRaises(SystemExit):
                self.launch(*args)
        with patch.object(agent, 'monotonic', return_value=0) as clock:
            p=agent.Progress(chat=True)
            def wait(seconds):
                self.assertEqual(seconds,60 if not clock.return_value else 720)
                clock.return_value += seconds
                p(dict(total=24000,headers_unique=6000) if clock.return_value==60 else
                  dict(body_processed=5,body_planned=50))
                return clock.return_value>1440
            with patch.object(p.stop,'wait',side_effect=wait):
                p.watch()
        self.assertEqual([s for s in self.stderr.getvalue().splitlines() if s.startswith('MAIL_LENS_PROGRESS')],[
            'MAIL_LENS_PROGRESS headers 25 - 6000 0','MAIL_LENS_PROGRESS texts 10 - 5 0'])

    def test_finished_queues_keep_reporting_assembly_without_an_estimate(self):
        with patch.object(agent, 'monotonic', return_value=0) as clock:
            p=agent.Progress(chat=True)
            for fields in (dict(stage_planned=42,stage_processed=42,reading_history=False),
                           dict(stage_planned=5,stage_processed=5,reading_history=True),
                           dict(body_planned=100,body_processed=100),
                           dict(newsletters_planned=8,newsletters_processed=8)):
                p(fields)
                clock.return_value+=720
                p.emit()
        self.assertEqual(self.stderr.getvalue().splitlines(),[
            'MAIL_LENS_PROGRESS year_report - - - 720',
            'MAIL_LENS_PROGRESS report - - - 720',
            'MAIL_LENS_PROGRESS report - - - 1440',
            'MAIL_LENS_PROGRESS report - - - 2160'])

    def test_saving_and_checkpoint_cleanup_are_monitored_before_printing_the_path(self):
        observed=[]
        def capture():
            monitor=self.scan.call_args.kwargs['progress']
            observed.append((monitor.worker.is_alive(),self.stdout.getvalue()))
            monitor.emit()
        def save(*args,**kwargs):
            capture()
            return self.path
        def close(*,complete=False):
            if complete:capture()
        with patch('mail_lens.checkpoint.Checkpoint') as cache, patch.object(agent,'monotonic',return_value=0):
            cache.return_value.close.side_effect=close
            self.save.side_effect=save
            self.launch('--agent','--chat-progress')
        self.assertEqual(observed,[(True,''),(True,'')])
        self.assertEqual(self.stderr.getvalue().splitlines(),['MAIL_LENS_PROGRESS saving - - - 0']*2)
        self.assertFalse(self.scan.call_args.kwargs['progress'].worker.is_alive())
        self.assertEqual(self.stdout.getvalue().strip(),str(self.path))

    def test_paused_scan_stops_periodic_progress_before_saving_a_draft(self):
        self.scan.return_value['coverage']=dict(reading_stopped=True,rate_limited=True)
        active=[]
        def save(*args,output):
            active.append(self.scan.call_args.kwargs['progress'].worker.is_alive())
            return output
        self.save.side_effect=save
        with patch('mail_lens.checkpoint.Checkpoint',return_value=None), self.assertRaises(SystemExit):
            self.launch('--agent','--chat-progress')
        self.assertEqual(active,[False])
        self.assertIn('MAIL_LENS_PAUSED rate_limited none',self.stderr.getvalue())
        self.assertNotIn('не раньше чем',self.stderr.getvalue())

    def test_quota_wait_is_immediate_and_restarts_the_same_stage_without_old_eta(self):
        with patch.object(agent,'monotonic',return_value=0) as clock:
            p=agent.Progress(chat=True)
            p(dict(body_processed=0,body_planned=60))
            clock.return_value=60
            p(dict(body_processed=20,body_planned=60))
            p.emit()
            p(dict(quota_wait=120,subject=_PRIVATE))
            self.assertTrue(self.stderr.getvalue().endswith('MAIL_LENS_WAIT rate_limited 120\n'))
            clock.return_value=85.2
            p.emit()
            clock.return_value=180
            p(dict(quota_wait=0))
            p.emit()
            clock.return_value=240
            p(dict(body_processed=30,body_planned=60))
            p.emit()
        self.assertEqual(self.stderr.getvalue().splitlines(),[
            'MAIL_LENS_PROGRESS texts 33 2 20 0',
            'MAIL_LENS_WAIT rate_limited 120',
            'MAIL_LENS_WAIT rate_limited 95',
            'MAIL_LENS_PROGRESS texts 33 - 20 0',
            'MAIL_LENS_PROGRESS texts 50 3 30 0'])

    def test_quota_wait_does_not_log_untrusted_strings_or_break_closed_stderr(self):
        p=agent.Progress()
        for value in (None,True,_PRIVATE,-2,10**5000):
            p(dict(quota_wait=value))
            agent._notice('rate_limited','none',retry_after=value)
        self.assertNotIn('MAIL_LENS_WAIT',self.stderr.getvalue())
        self.assertNotIn('не раньше чем',self.stderr.getvalue())
        with patch.object(self.stderr,'write',side_effect=BrokenPipeError):
            p(dict(quota_wait=60))

    def test_final_quota_delay_is_visible_even_without_progress(self):
        error=RateLimitError(_PRIVATE,retry_after=95)
        self.scan.side_effect=error
        with self.assertRaises(SystemExit):
            self.launch('--agent','--no-progress')
        self.assertIn('MAIL_LENS_FAILED rate_limited none',self.stderr.getvalue())
        self.assertIn('не раньше чем через 95 с.',self.stderr.getvalue())
        self.scan.side_effect=None
        self.scan.return_value['coverage']=dict(interrupted=True,rate_limited=True,retry_after=120)
        with patch('mail_lens.checkpoint.Checkpoint') as cache, self.assertRaises(SystemExit):
            cache.return_value.limited=False
            self.launch('--agent','--no-progress')
        self.assertIn('MAIL_LENS_PAUSED rate_limited resume',self.stderr.getvalue())
        self.assertIn('не раньше чем через 120 с.',self.stderr.getvalue())
        self.assertNotIn('MAIL_LENS_WAIT',self.stderr.getvalue())
        self.assertFalse(self.stdout.getvalue())

    def test_selection_reports_real_progress_without_mail_data(self):
        with patch.object(agent, 'monotonic', return_value=0) as clock:
            p=agent.Progress()
            p(dict(selecting=True,selection_processed=0,selection_total=10000))
            clock.return_value=60
            p(dict(selecting=True,selection_processed=2500,selection_total=10000,subject=_PRIVATE))
            p.emit()
        self.assertEqual(self.stderr.getvalue().strip(),'MAIL_LENS_PROGRESS select 25 3 2500 0')

    def test_missing_files_use_their_own_progress_before_new_texts(self):
        with patch.object(agent, 'monotonic', return_value=0) as clock:
            p=agent.Progress(chat=True)
            saved=dict(body_processed=70,body_planned=100)
            p(dict(saved,files_processed=0,files_planned=30))
            clock.return_value=60
            p(dict(saved,files_processed=10,files_planned=30))
            p.emit()
            p(saved)
            p.emit()
        self.assertEqual(self.stderr.getvalue().splitlines(),[
            'MAIL_LENS_PROGRESS files 33 2 10 0','MAIL_LENS_PROGRESS texts 70 - 70 0'])

    def test_schema_failure_explains_the_stage_without_sending_the_server_reply(self):
        self.scan.return_value['coverage']=dict(body_planned=3000,body_processed=420,resumed=110,
            partial=True,reading_stopped=True,schema_failed=True,schema_at_identity=True,
            schema_reason_items_multiple=True,schema_reason_id_conflict=_PRIVATE,**{'schema_reason_'+_PRIVATE:True})
        with self.assertRaises(SystemExit) as exc:
            self.launch('--agent')
        self.assertEqual(exc.exception.code,3)
        self.assertIn('MAIL_LENS_PAUSED schema_failed none',self.stderr.getvalue())
        self.assertFalse(self.stdout.getvalue())
        self.open.assert_not_called()
        self.assertIn('MAIL_LENS_SCHEMA identity',self.stderr.getvalue())
        self.assertIn('MAIL_LENS_SCHEMA_REASON items_multiple',self.stderr.getvalue())
        self.assertNotIn('id_conflict',self.stderr.getvalue())
        self.assertNotIn('обновлен',self.stderr.getvalue().lower())

    def test_header_progress_and_stop_notice_use_distinct_message_count(self):
        progress=agent.Progress()
        stats=dict(total=100,examined=102,headers_unique=91)
        progress(stats)
        progress.emit()
        agent._notice('connection_failed','none',coverage=dict(stats,interrupted=True),progress=True)
        self.assertIn('MAIL_LENS_PROGRESS headers 91 - 91 0',self.stderr.getvalue())
        self.assertIn('Проверено заголовков — 91',self.stderr.getvalue())
        self.assertNotIn('102',self.stderr.getvalue())

    def test_connection_stop_distinguishes_processed_letters_from_available_texts(self):
        stats=dict(reading_stopped=True,body_processed=16,body_planned=65,bodies=15,resumed=12,
                   headers_unique=180,read_errors=1,schema_skipped=1)
        agent._notice('connection_failed','limited',coverage=stats,progress=True)
        notice=self.stderr.getvalue()
        self.assertIn('MAIL_LENS_PARTIAL connection_failed limited',notice)
        self.assertIn('16 из 65',notice)
        self.assertIn('текстов — 15',notice)
        self.assertIn('Осталось обработать — 49',notice)
        self.assertIn('часть данных',notice)
        self.assertNotIn('интернет',notice)

    def test_one_skipped_text_does_not_label_the_whole_report_incomplete(self):
        self.scan.return_value['coverage']=dict(partial=True,body_processed=70,body_planned=70,
            bodies=69,schema_skipped=1,read_errors=1)
        self.launch('--agent')
        notice=self.stderr.getvalue()
        self.assertIn('MAIL_LENS_PARTIAL schema_skipped none',notice)
        self.assertIn('текстов — 69',notice)
        self.assertNotIn('неполный отчёт',notice)
        self.assertNotIn('Осталось обработать',notice)

    def test_isolated_connection_skip_is_not_reported_as_an_outage(self):
        self.scan.return_value['coverage']=dict(partial=True,body_processed=41,body_planned=41,
            bodies=40,connection_skipped=1,read_errors=1)
        self.launch('--agent')
        notice=self.stderr.getvalue()
        self.assertIn('MAIL_LENS_PARTIAL connection_skipped none',notice)
        self.assertIn('MAIL_LENS_SKIPPED body 1',notice.splitlines())
        self.assertIn('сбоя связи',notice)
        self.assertNotIn('прервалась',notice)

    def test_optional_network_skips_only_emit_safe_counts_with_progress(self):
        self.scan.return_value['coverage']=dict(attachment_connection_skipped=1,
            newsletter_connection_skipped=3,connection_skipped=_PRIVATE)
        self.launch('--agent','--no-progress')
        self.assertFalse(self.stderr.getvalue())
        self.launch('--agent')
        self.assertEqual(self.stderr.getvalue().splitlines(),[
            'MAIL_LENS_SKIPPED attachment 1','MAIL_LENS_SKIPPED newsletter 3'])
        self.assertEqual(self.stdout.getvalue().splitlines(),[str(self.path)]*2)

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
        self.scan.assert_called_once_with(prompt.return_value, max_bodies=None, link=True, unsubscribe=True, year_preview=ANY,progress=ANY,template_hints=set())
        self.open.assert_called_once_with(self.path.as_uri())

    def test_bad_certificate_aborts_before_any_login_or_request(self):
        self.connect.side_effect = connection.MissingConnection(_PRIVATE)
        handshake = self.https.return_value
        handshake.connect.side_effect = ssl.SSLCertVerificationError(_PRIVATE)
        with patch.object(agent, 'prompt_connection') as prompt:
            for args in ([], ['--start'], ['--start', '--choose-account']):
                self.stderr.seek(0)
                self.stderr.truncate()
                with self.subTest(args=args), self.assertRaises(SystemExit):
                    self.launch(*args)
                self.assertIn('MAIL_LENS_FAILED certificate_failed none', self.stderr.getvalue())
        self.assertEqual(handshake.close.call_count, 3)
        self.assertEqual(self.https.call_args.args, ('mcp.360.yandex.net',))
        self.assertTrue(self.https.call_args.kwargs['context'].check_hostname)
        self.assertGreater(self.https.call_args.kwargs['timeout'], 0)
        handshake.request.assert_not_called()
        prompt.assert_not_called()
        self.scan.assert_not_called()

    def test_offline_error_aborts_login_and_is_distinct_from_a_bad_certificate(self):
        self.https.return_value.connect.side_effect = TimeoutError(_PRIVATE)
        with patch.object(agent, 'prompt_connection') as prompt, self.assertRaises(SystemExit):
            self.launch('--start', '--choose-account')
        self.assertIn('MAIL_LENS_FAILED connection_failed none', self.stderr.getvalue())
        prompt.assert_not_called()
        self.scan.assert_not_called()

    def test_start_prompts_before_reading_and_keeps_the_requested_limit(self):
        self.connect.side_effect = connection.MissingConnection(_PRIVATE)
        with patch.object(agent, 'prompt_connection') as prompt:
            self.launch('--start', '--texts', '0', '--no-open', '--output', str(self.path))
        prompt.assert_called_once_with(0)
        self.https.return_value.connect.assert_called_once_with()
        self.https.return_value.close.assert_called_once_with()
        self.https.return_value.request.assert_not_called()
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

    def test_no_checkpoint_preserves_a_private_draft_and_leaves_output_free(self):
        from mail_lens import standalone
        from mail_lens.engine import report
        from mail_lens.sample import demo
        data=report(demo(2026),today='2026-03-20')
        data['coverage'].update(interrupted=True,access_denied=True,examined=123,amounts_matched=12)
        self.scan.return_value=data
        self.save.side_effect=standalone.save_report
        draft=self.path.with_name('Черновик — Разбор почты.html')
        draft.write_text(_PRIVATE)
        with self.assertRaises(SystemExit) as exc:
            self.launch('--start','--no-progress','--audit-templates','--output',str(self.path))
        self.assertEqual(exc.exception.code,3)
        self.assertFalse(self.stdout.getvalue())
        self.assertIn('MAIL_LENS_PAUSED access_denied none',self.stderr.getvalue())
        self.assertNotIn('123',self.stderr.getvalue())
        self.assertNotIn('в течение суток',self.stderr.getvalue())
        self.assertFalse(self.path.exists())
        self.assertFalse(self.path.with_suffix('.templates.json').exists())
        self.assertEqual(draft.read_text(),_PRIVATE)
        saved,=[f for f in self.path.parent.iterdir() if f!=draft]
        self.assertIn('Черновик',saved.name)
        self.assertIn(saved.name,self.stderr.getvalue())
        self.assertIn('id="snapshot"',saved.read_text())
        if os.name=='posix':
            self.assertEqual(saved.stat().st_mode & 0o077,0)
        self.open.assert_not_called()

    def test_draft_write_failure_does_not_suggest_a_report_or_expose_errors(self):
        self.scan.return_value['coverage']=dict(reading_stopped=True,connection_failed=True)
        self.save.side_effect=OSError(_PRIVATE)
        with self.assertRaises(SystemExit) as exc:
            self.launch('--agent')
        self.assertEqual(exc.exception.code,3)
        self.assertIn('MAIL_LENS_PAUSED connection_failed none',self.stderr.getvalue())
        self.assertIn('не удалось сохранить черновик',self.stderr.getvalue().lower())
        self.assertFalse(self.stdout.getvalue())
        self.open.assert_not_called()

    def test_incomplete_queues_and_widespread_read_errors_keep_encrypted_progress(self):
        examples=[
            (dict(headers_stopped=True,headers_unique=10,examined=11),'headers_stopped','10'),
            (dict(body_processed=6,body_planned=12),'queue_stopped','6 из 12'),
            (dict(body_processed=4,body_planned=4,newsletters_processed=5,newsletters_planned=21),
             'queue_stopped','5 из 21'),
            (dict(body_processed=8,body_planned=8,read_errors=5,connection_skipped=5),
             'many_read_errors','5 из 8'),
            (dict(body_processed=7,body_planned=7,unread_stopped=True),'unread_stopped','непрочитанным'),
        ]
        for stats,reason,detail in examples:
            self.stderr.seek(0)
            self.stderr.truncate(0)
            self.scan.return_value['coverage']=dict(stats,partial=True,amounts_matched=777)
            with self.subTest(reason=reason), patch('mail_lens.checkpoint.Checkpoint') as cache:
                cache.return_value.limited=True
                with self.assertRaises(SystemExit) as exc:
                    self.launch('--agent','--audit-templates')
                self.assertEqual(exc.exception.code,3)
                self.assertIn(f'MAIL_LENS_PAUSED {reason} limited',self.stderr.getvalue())
                self.assertIn(detail,self.stderr.getvalue())
                self.assertNotIn('MAIL_LENS_VERIFY',self.stderr.getvalue())
                self.assertFalse(self.stdout.getvalue())
                cache.return_value.close.assert_called_once_with()
        self.save.assert_not_called()
        self.open.assert_not_called()

    def test_completed_scan_with_empty_texts_or_isolated_errors_is_published(self):
        for extra in [dict(body_planned=1,body_processed=1,read_errors=1),
                      dict(body_planned=12,body_processed=12,read_errors=6),
                      dict(body_planned=9,body_processed=9,read_errors=7,body_read_errors=1,
                           newsletters_planned=8,newsletters_processed=8),
                      dict(headers_unique=88,total=89,read_status_unknown=1)]:
            self.scan.return_value['coverage']=dict(extra,partial=True,bodies=0)
            self.launch('--start')
        self.assertEqual(self.open.call_count,4)
        self.assertNotIn('MAIL_LENS_PAUSED',self.stderr.getvalue())

    def test_explicit_limit_can_still_save_and_open_a_partial_result(self):
        self.scan.return_value['coverage'] = dict(interrupted=True,access_denied=True,examined=123)
        with self.assertRaises(SystemExit) as exc:
            self.launch('--start','--no-progress','--texts','0')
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
        self.scan.assert_called_once_with(self.connect.return_value,max_bodies=None,link=True,unsubscribe=True, year_preview=ANY,progress=ANY)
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
