"""Выдача обзора в ручном режиме. Без сервера Почты и локальных сокетов."""
import unittest
from unittest.mock import patch

from mail_lens import server


class ManualHistoryTests(unittest.TestCase):
    def test_quota_wait_keeps_the_stage_without_resetting_the_count(self):
        job=server.Job()
        job.update(dict(headers_unique=204,scanning_headers=True))
        job.update(dict(quota_wait=120))
        self.assertEqual(job.status['coverage'],dict(headers_unique=204,scanning_headers=True,quota_wait=120))
        job.update(dict(quota_wait=0))
        self.assertEqual(job.status['coverage']['headers_unique'],204)
        self.assertFalse(job.status['coverage']['quota_wait'])

    def test_quota_delay_survives_a_stop_before_or_during_the_scan(self):
        from mail_lens.yandex import RateLimitError
        status = self.run_history(None,reading_stopped=True,rate_limited=True,retry_after=343)
        self.assertIn('343 с',status['message'])
        job = server.Job()
        with patch.object(server,'scan',side_effect=RateLimitError('PRIVATE_MARKER',retry_after=368)):
            job.run(dict(mode='general',history=True,bodies=None,token='fixture'),lambda _:object())
        self.assertIn('368 с',job.status['message'])
        self.assertNotIn('PRIVATE_MARKER',str(job.status))

    def test_manual_full_history_opens_stories_and_delivers_the_final_report_to_the_original_tab(self):
        from mail_lens.engine import report
        job = server.Job()
        final = report([],today='2027-03-16')
        first = report([],today='2027-03-16',coverage={'year_preview':True})
        def scan(client, *, year_preview, **options):
            year_preview(first)
            return final
        with patch.object(server,'scan',side_effect=scan), patch.object(server,'year_window') as window:
            job.run(dict(mode='general',history=True,bodies=None,token='fixture'),lambda _:object())
        self.assertEqual(job.status,{'state':'done','report':final})
        window.assert_called_once()
        self.assertTrue(window.call_args.args[0]['coverage']['year_preview'])
        window.return_value.__exit__.assert_called_once()

    def run_history(self, bodies, **coverage):
        job = server.Job('a' * 64)
        request = dict(mode='general', history=True, bodies=bodies, token='fixture')
        result = dict(coverage=coverage, sources={'example': 'PRIVATE_MARKER'})
        with patch.object(server, 'scan', return_value=result):
            job.run(request, lambda _: object())
        self.assertFalse(request)
        return job.status

    def test_interrupted_full_scan_does_not_deliver_a_report_or_promise_resume(self):
        status = self.run_history(None, partial=True, reading_stopped=True, connection_failed=True,
                                  body_processed=2, body_planned=7)
        self.assertEqual(status['state'], 'error')
        self.assertNotIn('report', status)
        self.assertNotIn('PRIVATE_MARKER', str(status))
        self.assertIn('Связь', status['message'])
        self.assertIn('заново', status['message'])

    def test_unfinished_queue_also_blocks_delivery_without_an_explicit_stop_signal(self):
        status = self.run_history(None, newsletters_processed=1, newsletters_planned=2)
        self.assertEqual(status['state'], 'error')
        self.assertNotIn('report', status)

    def test_explicit_limit_and_isolated_omissions_keep_the_report(self):
        for limit in (0, 8):
            status = self.run_history(limit, partial=True, reading_stopped=True)
            self.assertEqual(status['state'], 'done')
            self.assertIn('report', status)
        status = self.run_history(None, partial=True, read_errors=1, body_processed=7, body_planned=7)
        self.assertEqual(status['state'], 'done')
        self.assertIn('report', status)
