"""Выдача историй до запроса старых заголовков. Все письма вымышлены."""
import unittest

from mail_lens import mailbox, standalone
from mail_lens.completion import pause_reason
from mail_lens.yandex import _FOLDERS, _LIST, _READ, RateLimitError
if __package__:
    from .test_full_scan import DAY, OLD, Inbox, header, ride
else:
    from test_full_scan import DAY, OLD, Inbox, header, ride


BOUNDARY = '2025-01-01'


class SavedTexts:
    """Запоминает успешные чтения между вымышленными запусками."""
    def __init__(self):
        self.index = {}
        self.restored = []

    def record(self, row, known):
        self.index[row['id']] = row['text']

    def restore(self, row, known):
        mid = row['id']
        if mid not in self.index:
            return False
        self.restored.append(mid)
        row['text'] = self.index[mid]
        return True


class CalendarInbox(Inbox):
    """Фильтр по дате получения и отдельная цепочка курсоров в каждом диапазоне."""
    def __init__(self, rows, sent=()):
        super().__init__(rows, {row['id']:ride(row['id']) for row in rows})
        self.folders = {'1': rows, '2': sent}
        self.requests = []
        self.cursors = {}

    def _schema(self, name):
        schema = super()._schema(name)
        if name == _LIST:
            schema.spec('limit')['maximum'] = 2
        return schema

    def _call(self, name, args):
        if name == _FOLDERS:
            return {'items': [dict(id=fid, name='sent' if fid == '2' else 'inbox', messages_count=len(rows))
                              for fid, rows in self.folders.items() if rows]}
        if name != _LIST:
            return super()._call(name, args)
        if 'cursor' in args:
            rows, limit = self.cursors.pop(args['cursor'])
        else:
            fid, limit = args['folder_id'], args['limit']
            start, end = args['min_received_at'][:10], args['max_received_at'][:10]
            self.requests.append((fid, start, end))
            rows = [r for r in self.folders[fid] if start <= r['date'] <= end]
        result = {'items':rows[:limit], 'next_cursor':None}
        if len(rows) > limit:
            cursor = f'page-{len(self.requests)}-{len(rows)}'
            self.cursors[cursor] = (rows[limit:], limit)
            result['next_cursor'] = cursor
        return result

    def collect(self, preview=None, **options):
        return mailbox.scan(self, today=DAY, max_bodies=None, pause=lambda _:None,
                            link=True, year_preview=preview, **options)


class YearRangeTests(unittest.TestCase):
    def test_quota_wait_on_old_cursor_preserves_the_open_year_and_processed_texts(self):
        class Limited(CalendarInbox):
            rejected=None
            def _call(self,name,args):
                if name==_LIST and 'cursor' in args and self.requests[-1][-1]==BOUNDARY:
                    if self.rejected is None:
                        self.rejected=args.copy()
                        raise RateLimitError(retry_after=83)
                    if self.rejected!=args:
                        raise AssertionError('После паузы нужен тот же курсор.')
                return super()._call(name,args)
        api=Limited([header(84090),*(header(i, OLD) for i in range(84091,84094))])
        shown,ticks=[],[]
        final=api.collect(shown.append,progress=ticks.append)
        self.assertEqual(len(shown),1)
        self.assertEqual([t['quota_wait'] for t in ticks if 'quota_wait' in t],[83,0])
        self.assertCountEqual(api.read,api.allowed)
        self.assertEqual(len(api.requests),2)
        self.assertFalse(final['coverage']['partial'])
        self.assertNotIn('quota_wait',final['coverage'])

    def test_arrival_after_inventory_cannot_mask_an_older_message(self):
        class Growing(CalendarInbox):
            def _call(self, name, args):
                result = super()._call(name, args)
                if name == _FOLDERS:
                    result['items'][0]['messages_count'] -= 1
                return result
        api = Growing([header(84001), header(84002), header(84003, OLD)])
        final = api.collect(lambda _:None)
        self.assertCountEqual(api.read, api.allowed)
        self.assertEqual(len(final['cityRides']), 3)
        self.assertTrue(final['coverage']['header_count_changed'])

    def test_full_last_page_without_a_cursor_checks_the_whole_folder(self):
        class NoMarker(CalendarInbox):
            def _call(self, name, args):
                result = super()._call(name, args)
                if name == _LIST and not result.get('next_cursor'):
                    result.pop('next_cursor')
                return result
        for days in ((DAY,DAY,OLD),(DAY,OLD,OLD)):
            with self.subTest(days=days):
                api = NoMarker([header(i,d) for i,d in enumerate(days,84010)])
                final = api.collect(lambda _:None)
                self.assertIsNone(pause_reason(final['coverage']))
                self.assertFalse(final['coverage']['partial'])
                self.assertCountEqual(api.read, api.allowed)
                self.assertEqual(len(final['cityRides']), 3)
                self.assertIn(('1','1997-01-01',DAY), api.requests)

    def test_ignored_upper_bound_does_not_stop_on_a_page_of_known_messages(self):
        class OpenEnd(CalendarInbox):
            def _call(self, name, args):
                if name == _LIST and 'max_received_at' in args:
                    args = dict(args,max_received_at=DAY)
                return super()._call(name, args)
        api = OpenEnd([header(84020),header(84021),header(84022),header(84023, OLD)])
        final = api.collect(lambda _:None)
        self.assertFalse(final['coverage']['partial'])
        self.assertCountEqual(api.read, api.allowed)

    def test_preview_precedes_old_headers_and_boundary_page_is_not_read_twice(self):
        sender = 'notice@airfrance.com'
        rows = [header(84101), header(84102, '2026-01-04', 'Оповещение об отмене', sender),
                header(84103, '2025-11-18', 'Your flight ticket. Booking reference: JKL271', sender),
                # Первая страница старого периода целиком состоит из уже знакомых писем.
                header(84104, BOUNDARY), header(84105, BOUNDARY),
                header(84106, '2024-12-31'), header(84107, OLD, 'Подписка продлена', 'billing@shop.example')]
        sent = [dict(header(84108, OLD), sent_at='2026-02-04')]
        api = CalendarInbox(rows, sent)
        api.allowed.update({'84102':'Your flight was cancelled. Booking reference: JKL271',
                            '84103':'LHR → CDG\nDeparture: 8 May 2026 19:45'})
        baseline = CalendarInbox(rows, sent)
        baseline.allowed.update(api.allowed)
        expected = standalone.snapshot(baseline.collect())
        shown = []
        def display(report):
            shown.append((api.requests.copy(), api.read.copy(), standalone.year_snapshot(report)))

        final = standalone.snapshot(api.collect(display))
        (ranges, read, year), = shown
        self.assertTrue(year['profile']['complete'])
        self.assertTrue(year['coverage']['earlier_mail_pending'])
        self.assertNotIn('earlier_mail_pending', final['coverage'])
        self.assertEqual([(a,b) for fid,a,b in ranges if fid == '1'], [(BOUNDARY,DAY)])
        self.assertEqual(sum(m['sent'] for m in year['profile']['months'] if m['month'].startswith('2026')), 1)
        self.assertTrue({'84101','84102','84103'} <= set(read))
        self.assertFalse({'84106','84107'} & set(read))
        self.assertEqual([e['status'] for e in year['events']], ['cancelled'])
        self.assertFalse(year['trips'])
        self.assertFalse(api.cursors)
        self.assertCountEqual(api.read, api.allowed)
        self.assertEqual(final['coverage']['headers_unique'], len(rows)+len(sent))
        for data in (expected, final):
            for counter in ('pages', 'examined'):
                data['coverage'].pop(counter, None)
        self.assertEqual(final, expected)

    def test_empty_recent_or_old_range_is_not_a_gap(self):
        for day in (DAY, OLD):
            with self.subTest(day=day):
                api = CalendarInbox([header(84201, day)])
                shown = []
                final = api.collect(shown.append)
                self.assertFalse(shown)
                self.assertFalse(final['coverage']['partial'])
                self.assertEqual(api.read, ['84201'])

    def test_unknown_folder_size_and_empty_recent_page_do_not_hide_old_mail(self):
        class NoCount(CalendarInbox):
            def _call(self, name, args):
                if name == _FOLDERS:
                    return {'items': [dict(id='1', name='inbox')]}
                return super()._call(name, args)
        api = NoCount([header(i, OLD) for i in range(84211,84214)])
        shown = []
        final = api.collect(shown.append)
        self.assertFalse(shown)
        self.assertEqual(api.requests, [('1',BOUNDARY,DAY), ('1','1997-01-01',BOUNDARY)])
        self.assertCountEqual(api.read, api.allowed)
        self.assertFalse(final['coverage']['partial'])
        self.assertTrue(final['coverage']['total_unknown'])
        self.assertEqual(len(final['cityRides']), 3)

    def test_missing_old_cursor_pauses_even_after_stories_opened(self):
        class Cut(CalendarInbox):
            def _call(self, name, args):
                result = super()._call(name, args)
                if name == _LIST and args.get('max_received_at','')[:10] == BOUNDARY:
                    result.pop('next_cursor')
                    result['has_more'] = True
                return result
        api = Cut([header(84301), *(header(i, OLD) for i in range(84302,84305))])
        shown = []
        final = api.collect(shown.append, skip_paused_report=True)
        self.assertEqual(len(shown), 1)
        self.assertEqual(pause_reason(final['coverage']), 'headers_missing')
        self.assertNotIn('profile', final)
        self.assertEqual(api.read, ['84301'])

    def test_interrupted_current_year_resumes_before_old_headers(self):
        class Paused(CalendarInbox):
            def _call(self, name, args):
                if name == _READ and self.read:
                    raise RateLimitError()
                return super()._call(name, args)
        rows = [header(84401), header(84402), header(84403, OLD)]
        cache = SavedTexts()
        shown = []
        first = Paused(rows)
        paused = first.collect(shown.append, checkpoint=cache)
        self.assertEqual(pause_reason(paused['coverage']), 'rate_limited')
        self.assertFalse(shown)
        self.assertEqual(len(cache.index), 1)
        self.assertEqual(first.requests, [('1',BOUNDARY,DAY)])
        second = CalendarInbox(rows)
        final = second.collect(lambda r:shown.append((len(r['cityRides']),second.requests.copy())),
                               checkpoint=cache)
        self.assertEqual(shown, [(2,[('1',BOUNDARY,DAY)])])
        self.assertCountEqual(first.read+second.read, second.allowed)
        c = final['coverage']
        self.assertEqual((c['resumed'],c['body_processed'],c['body_planned'],len(final['cityRides'])), (1,3,3,3))

    def test_restoring_old_mail_after_preview_keeps_year_counts_and_reads(self):
        rows = [header(84501), header(84502), header(84503, BOUNDARY),
                header(84504, '2024-12-31'), header(84505, OLD)]
        api = CalendarInbox(rows)
        cache = SavedTexts()
        cache.index.update({mid:api.allowed[mid] for mid in ('84501','84504')})
        shown, ticks = [], []
        def display(report):
            shown.append((len(report['cityRides']), cache.restored.copy(), api.read.copy()))
        final = api.collect(display, checkpoint=cache, progress=ticks.append)
        self.assertEqual(shown, [(2, ['84501'], ['84502'])])
        self.assertEqual(cache.restored, ['84501','84504'])
        self.assertCountEqual(api.read, ['84502','84503','84505'])
        self.assertEqual(len(final['cityRides']), 5)
        c = final['coverage']
        self.assertEqual((c['body_processed'], c['body_planned'], c['bodies']), (5,5,5))
        self.assertEqual((c['resumed'], c['body_requests']), (2,3))
        for field in ('body_processed','body_requests','resumed','bodies'):
            counts = [t[field] for t in ticks if field in t] + [c[field]]
            self.assertEqual(counts, sorted(counts), field)
