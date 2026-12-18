"""Выдача обзора в ручном режиме. Без сервера Почты и локальных сокетов."""
import unittest
from unittest.mock import patch

from mail_lens import server


class ManualHistoryTests(unittest.TestCase):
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
