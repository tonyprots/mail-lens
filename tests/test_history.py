"""Проверки обзора папок. Источник ниже не открывает сетевых соединений."""
import json
import unittest

from mail_lens.history import first_in_folder, inventory, pages, totals
from mail_lens.yandex import _FOLDERS, _LIST, _Schema, YandexError


INBOX = {'id': '21', 'kind': 'inbox'}
END = '2026-03-05'
STRING = {'type':'string'}


def message(day, key=1, **fields):
    return {'message_id':key, 'received_at':day, 'subject':'Учебное письмо', **fields}


class Mailbox:
    """Та же схема аргументов, но ответы и записи вызовов остаются в памяти."""
    def __init__(self, replies=(), *, required=()):
        self.calls = []
        self.replies = iter(replies)
        self.schemas = {
            _FOLDERS:_Schema({'type':'object'}),
            _LIST:_Schema({
                'type':'object', 'required':list(required), 'properties':{
                    'folder_id':STRING, 'limit':{'type':'integer', 'maximum':50},
                    'cursor':STRING, 'min_received_at':STRING, 'max_received_at':STRING,
                }}),
        }

    def _schema(self, name):
        return self.schemas[name]

    def _call(self, name, arguments):
        self.calls.append((name, arguments))
        return next(self.replies)


class DateRange(Mailbox):
    def __init__(self, days):
        super().__init__()
        self.days = sorted(days, reverse=True)

    def _call(self, name, arguments):
        self.calls.append((name, arguments))
        low = arguments['min_received_at'][:10]
        high = arguments['max_received_at'][:10]
        days = [d for d in self.days if low <= d <= high]
        return {'items':[message(day) for day in days[:arguments['limit']]], 'has_more':len(days)>1}


class FolderTests(unittest.TestCase):
    def test_skip_special_folders_and_all_descendants_even_if_also_listed_at_top(self):
        nodes = [
            {'id':1, 'name':'Черновики'},
            {'id':2, 'type':'Spam', 'children':[{'id':3,'subfolders':[{'id':4}]}]},
            {'id':4, 'name':'Частная подпапка', 'messages_count':22},
            {'id':5, 'symbol':'trash'},
            {'id':6, 'parent_id':5, 'messages_count':3},
            {'id':7, 'parent_id':6, 'messages_count':8},
            {'id':8, 'type':'outbox'},
            {'id':9, 'messages_count':0},
            {'id':10, 'name':'Отправленные','messages_count':17,'unread_messages_count':1},
            {'id':11, 'name':'Личное имя папки','messages_count':8,'unread_messages_count':2},
            {'id':12, 'type':'inbox','messages_count':101,'unread_messages_count':29},
        ]
        for order in (nodes,list(reversed(nodes))):
            folders = inventory(Mailbox([{'items':order}]))
            self.assertEqual([x['id'] for x in folders],['10','11','12'])
            self.assertNotIn('Личное',json.dumps(folders,ensure_ascii=False))
            self.assertEqual(totals(folders),dict(incoming=109,outgoing=17,unread=31,folders=3))

    def test_partial_and_impossible_counts_are_not_reported_as_zero(self):
        for invalid in (None, -1, True, '2'):
            folders = inventory(Mailbox([{'folders':[{'id':'1','messages_count':invalid}]}]))
            self.assertEqual(totals(folders),dict(incoming=None,outgoing=None,unread=None,folders=1))
        folders = inventory(Mailbox([[{'id':'2','messagesCount':7,'unreadMessagesCount':8}]]))
        self.assertEqual(totals(folders)['incoming'],7)
        self.assertIsNone(totals(folders)['unread'])

    def test_duplicate_folder_does_not_duplicate_count_or_drop_metadata(self):
        folders = inventory(Mailbox([[{'id':8,'name':'sent','messages_count':22},{'fid':'8'}]]))
        self.assertEqual(len(folders),1)
        self.assertEqual(totals(folders)['outgoing'],22)


class PagingTests(unittest.TestCase):
    def test_numeric_continuation_can_switch_to_has_more(self):
        for field in ('offset','page'):
            for kind in ('integer','string'):
                with self.subTest(field=field,kind=kind):
                    api = Mailbox([
                        {'items':[message(END)], 'next_'+field:'2'},
                        {'items':[message(END,2)], 'has_more':True},
                        {'items':[message(END,3)], 'has_more':False},
                    ])
                    api.schemas[_LIST].fields[field] = (0,(field,),{'type':kind})
                    steps = list(pages(api, INBOX, END))
                    self.assertEqual(len(steps), 3)
                    self.assertEqual([args[field] for _,args in api.calls[1:]],
                                     [2,3] if kind=='integer' else ['2','3'])

    def test_no_arithmetic_on_an_opaque_continuation(self):
        api = Mailbox([{'items':[message(END)], 'has_more':True}])
        api.schemas[_LIST].fields['page'] = (0,('page',),STRING)
        with self.assertRaises(YandexError):
            list(pages(api, INBOX, END, resume={'page':'opaque'}))

    def test_cursor_on_its_own_after_first_page_and_on_resume(self):
        api = Mailbox([
            {'items':[message(END)], 'next_cursor':'next-A'},
            {'items':[message('2026-01-03',2)], 'next_cursor':'next-B'},
            {'items':[message('2025-11-08',3)], 'next_cursor':None},
        ])
        steps = list(pages(api, INBOX, END, start='2025-10-12'))
        self.assertEqual(api.calls, [
            (_LIST, {'folder_id':'21','limit':50,'min_received_at':'2025-10-12T00:00:00+03:00',
                     'max_received_at':'2026-03-05T23:59:59+03:00'}),
            (_LIST, {'cursor':'next-A'}), (_LIST, {'cursor':'next-B'}),
        ])
        self.assertEqual([partial for _,_,partial in steps],[False]*3)
        resumed = Mailbox([{'items':[], 'next_cursor':None}])
        self.assertEqual(list(pages(resumed, INBOX, END, resume=steps[0][1])), [([],None,False)])
        self.assertEqual(resumed.calls,[(_LIST,{'cursor':'next-A'})])

    def test_required_folder_retained_when_schema_requires_it(self):
        api = Mailbox([{'items':[], 'next_cursor':None}],required=['folder_id'])
        list(pages(api,INBOX,END,resume={'cursor':'A'}))
        args = api.calls[0][1]
        self.assertEqual((args['folder_id'],args['cursor']),('21','A'))

    def test_cursor_cycle_is_stopped_before_the_same_request_repeats(self):
        api = Mailbox([{'items':[message(END)],'next_cursor':cursor} for cursor in ('A','B','A')])
        with self.assertRaises(YandexError):
            list(pages(api,INBOX,END))
        self.assertEqual(len(api.calls),3)

    def test_partial_page_preserves_metadata_but_discards_unrequested_fields(self):
        api = Mailbox([{'items':[
            message(END,3,is_read=True, firstline='секрет', body='подробности',
                    sender={'email':'shop@example.org'}, attachments=[{'url':'адрес файла'}]),
            message(END,4), message('2027-01-01',6), message('плохая дата',7), {'received_at':END},
        ],'has_more':False}])
        rows, state, partial = next(pages(api,INBOX,END))
        self.assertIsNone(state)
        self.assertTrue(partial)
        self.assertEqual([r['id'] for r in rows],['3','4'])
        self.assertTrue(rows[0]['attachment'] and rows[0]['is_read'])
        self.assertNotIn('is_read',rows[1])
        self.assertEqual(rows[0]['sender'],'shop@example.org')
        self.assertFalse(any(s in json.dumps(rows,ensure_ascii=False) for s in ('секрет','подробности','адрес файла')))

    def test_sent_rows_have_only_the_date_and_service_fields(self):
        api = Mailbox([{'items':[
            message(END,sent_at='2026-03-03T22:17:00Z',sender='private@example.org',
                    recipients=['person@example.org']),
            message('2026-02-01',2),
        ]}])
        rows, _, _ = next(pages(api, {'id':'22','kind':'sent'}, END))
        self.assertEqual([r['date'] for r in rows],['2026-03-04','2026-02-01'])
        self.assertTrue(all(r['sent'] and not any(r[k] for k in ('sender','subject','text')) for r in rows))
        self.assertNotIn('@',str(rows))

    def test_nested_status_cannot_override_an_unread_header(self):
        api=Mailbox([{'items':[{'is_read':False,'metadata':message(END,is_read=True)}]}])
        rows,_,_=next(pages(api,INBOX,END))
        self.assertFalse(rows[0]['is_read'])

    def test_truncated_result_without_a_cursor_marks_incomplete_coverage(self):
        api = Mailbox([{'items':[message(END)]}])
        rows, state, partial = next(pages(api, INBOX, END, limit=1))
        self.assertTrue(rows and partial)
        self.assertIsNone(state)


class FirstMessageTests(unittest.TestCase):
    def test_confirm_the_day_even_if_the_only_letter_was_received_on_last_day(self):
        for days in ([END], ['1997-01-01'], ['2016-02-29','2023-08-03',END]):
            api = DateRange(days)
            self.assertEqual(first_in_folder(api,INBOX,END),min(days))
            final = api.calls[-1][1]
            self.assertEqual(final['min_received_at'][:10],min(days))
            self.assertEqual(final['max_received_at'][:10],min(days))
            self.assertTrue(all(args['limit']==1 and name==_LIST for name,args in api.calls))
            self.assertLessEqual(len(api.calls),16)

    def test_empty_incomplete_or_disappearing_history_does_not_invent_a_start(self):
        self.assertEqual(first_in_folder(DateRange([]),INBOX,END),'')
        self.assertEqual(first_in_folder(DateRange(['2027-05-04']),INBOX,END),'')
        for response in ({'items':[{'message_id':5}]}, {'items':[], 'has_more':True}):
            self.assertEqual(first_in_folder(Mailbox([response]), INBOX, END),'')
        api = Mailbox([{'items':[message('1997-01-01')]},{'items':[]}])
        self.assertEqual(first_in_folder(api,INBOX,END),'')


if __name__ == '__main__':
    unittest.main()
