"""Темп полного сбора. Только виртуальные часы и ответы в памяти."""
import unittest
from unittest.mock import patch

from mail_lens import mailbox
from mail_lens.yandex import _GET, _LIST, _READ, RateLimitError, TemporaryError


class TimedMail:
    def __init__(self):
        self.now = 0.
        self.starts = []
        self.delay = .2
        self.errors = []

    def wait(self, seconds):
        self.now += seconds

    def _call(self, name, args):
        self.starts.append(self.now)
        self.wait(self.delay)
        if self.errors:
            raise self.errors.pop(0)
        return {}

    def gaps(self):
        return [round(b-a, 3) for a,b in zip(self.starts, self.starts[1:])]


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.mail = TimedMail()
        self.client = mailbox._Retry(self.mail, self.mail.wait)
        clock = patch.object(mailbox.time, 'monotonic', lambda:self.mail.now)
        clock.start()
        self.addCleanup(clock.stop)

    def test_fast_queue_accelerates_gradually_and_never_bursts(self):
        for i in range(1000):
            self.client._call((_LIST, _GET, _READ)[i%3], {})
        gaps = self.mail.gaps()
        self.assertEqual(len(gaps), 999)
        self.assertEqual(gaps[0], .65)
        self.assertEqual(min(gaps), .4)
        self.assertTrue(all(0 <= round(a-b, 3) <= .05 for a,b in zip(gaps, gaps[1:])))
        self.assertLess(self.mail.now, .7 * (999 * .65 + self.mail.delay))

    def test_rare_slow_responses_do_not_slow_the_entire_queue(self):
        baseline = 0.
        for i in range(1000):
            self.mail.delay = 1.4 if i%10 == 9 else .3
            baseline += max(.65, self.mail.delay)
            self.client._call(_READ, {})
        self.assertLess(self.mail.now, baseline)

    def test_slow_pages_also_slow_down_reading_without_waiting_twice(self):
        for _ in range(116):
            self.client._call(_LIST, {})
        self.mail.delay = 1.4
        for _ in range(4):
            self.client._call(_LIST, {})
        self.mail.delay = .1
        self.client._call(_GET, {})
        self.client.read_once({})
        before, *slow, after = self.mail.gaps()[-6:]
        self.assertEqual(slow, [1.4]*4)
        self.assertGreater(after, before)

    def test_network_failure_slows_recovery_without_changing_retry_delays(self):
        for _ in range(110):
            self.client._call(_GET, {})
        self.mail.errors = [TemporaryError(), TemporaryError()]
        self.client.read_or_defer({})
        self.client._call(_LIST, {})
        self.assertEqual(self.mail.gaps()[-3:], [2.2, 5.2, 1.])
        for _ in range(25):
            self.client._call(_GET, {})
        self.assertLess(self.mail.gaps()[-1], 1.)

    def test_quota_after_successful_acceleration_stops_without_a_retry(self):
        for _ in range(110):
            self.client._call(_LIST, {})
        self.mail.errors = [RateLimitError()]
        with self.assertRaises(RateLimitError):
            self.client._call(_LIST, {})
        self.assertEqual(len(self.mail.starts), 111)

    def test_guarded_reads_are_never_retried_by_the_pacer(self):
        self.mail.errors = [TemporaryError()]
        with self.assertRaises(TemporaryError):
            self.client.read_once({})
        self.assertEqual(len(self.mail.starts), 1)
