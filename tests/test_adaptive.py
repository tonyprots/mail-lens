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

    def test_fast_replies_are_not_permission_to_increase_the_request_rate(self):
        for i in range(1000):
            self.client._call((_LIST, _GET, _READ)[i%3], {})
        gaps = self.mail.gaps()
        self.assertEqual(len(gaps), 999)
        self.assertEqual(gaps[0], .65)
        self.assertEqual(set(gaps), {.65})

    def test_rare_slow_responses_do_not_slow_the_entire_queue(self):
        baseline = 0.
        for i in range(1000):
            self.mail.delay = 1.4 if i%10 == 9 else .3
            baseline += max(.65, self.mail.delay)
            self.client._call(_READ, {})
        self.assertAlmostEqual(self.mail.now, baseline)

    def test_slow_pages_do_not_add_extra_wait_to_the_next_read(self):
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
        self.assertEqual((before,after),(.65,.65))

    def test_every_fifth_slow_reply_does_not_penalize_fast_replies(self):
        for i in range(1000):
            self.mail.delay = 1.2 if i%5==4 else .3
            self.client._call(_READ, {})
        self.assertAlmostEqual(self.mail.now, 200*(4*.65+1.2))

    def test_network_failure_keeps_the_existing_retry_delays(self):
        for _ in range(110):
            self.client._call(_GET, {})
        self.mail.errors = [TemporaryError(), TemporaryError()]
        self.client.read_or_defer({})
        self.client._call(_LIST, {})
        self.assertEqual(self.mail.gaps()[-3:], [2.2, 5.2, .65])
        for _ in range(25):
            self.client._call(_GET, {})
        self.assertEqual(self.mail.gaps()[-1], .65)

    def test_quota_wait_retries_only_the_failed_request_and_keeps_a_lower_rate(self):
        ticks = []
        client = mailbox._Retry(self.mail, self.mail.wait, progress=ticks.append)
        self.mail.errors = [RateLimitError(),RateLimitError()]
        client._call(_LIST, {})
        self.assertEqual(self.mail.gaps(), [60.2,120.2])
        self.assertEqual(ticks, [dict(quota_wait=n) for n in (60,0,120,0)])
        self.assertEqual(client.interval_ms, 1000)
        for _ in range(120):
            client._call(_GET, {})
        self.assertEqual(set(self.mail.gaps()[2:]), {1.})

    def test_longer_retry_after_is_respected_but_long_or_ambiguous_refusals_stop(self):
        self.mail.errors = [RateLimitError(retry_after=90), RateLimitError(retry_after=300)]
        self.client.read_or_defer({})
        self.assertEqual(self.mail.gaps(), [90.2,300.2])
        for error in (RateLimitError(retry_after=301), RateLimitError(retryable=False)):
            self.mail.errors = [error]
            with self.assertRaises(RateLimitError) as caught:
                self.client._call(_GET,{})
            self.assertIs(caught.exception,error)
        self.assertEqual(len(self.mail.starts),5)

    def test_quota_does_not_consume_connection_recovery_or_reset_at_a_new_stage(self):
        self.mail.errors = [RateLimitError(),TemporaryError(),TemporaryError(),TemporaryError()]
        self.client._call(_LIST,{})
        self.assertEqual(self.mail.gaps(), [60.2,2.2,5.2,15.2])
        self.mail.errors = [RateLimitError()]
        self.client._call(_GET,{})
        self.mail.errors = [RateLimitError()]
        self.client.read_or_defer({})
        self.mail.errors = [RateLimitError()]
        with self.assertRaises(RateLimitError):
            self.client._call(_LIST,{})
        self.assertEqual(self.mail.gaps()[-5:], [1.,60.2,1.,60.2,1.])

    def test_wait_can_be_cancelled_without_a_new_request(self):
        def cancel(delay):
            raise KeyboardInterrupt
        client=mailbox._Retry(self.mail,cancel)
        self.mail.errors=[RateLimitError()]
        with self.assertRaises(KeyboardInterrupt):
            client._call(_LIST,{})
        self.assertEqual(len(self.mail.starts),1)

    def test_guarded_reads_are_never_retried_by_the_pacer(self):
        self.mail.errors = [TemporaryError()]
        with self.assertRaises(TemporaryError):
            self.client.read_once({})
        self.assertEqual(len(self.mail.starts), 1)
