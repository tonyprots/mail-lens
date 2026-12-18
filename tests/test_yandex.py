"""Синтетический сервер. Ни доступа к сети, ни настоящей почты в тестах нет."""

import hmac
import io
import http.client
import json
import os
import ssl
import unittest
from unittest.mock import Mock, patch

from mail_lens import yandex
from mail_lens.yandex import (CertificateError, RateLimitError, TemporaryError, YandexMail, YandexError,
                              _MAX_RESPONSE, _body, _read_response, mail_session)

SEARCH = "mail.search_messages"
LIST = "mail.list_messages_in_folder"
FOLDERS = "mail.list_folders"
GET = "mail.get_message"
READ = "mail.read_message"
TEXT = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}
RANGE = {"date_from": TEXT, "date_to": TEXT, "limit": INT}
SAMPLE = {"messageId": 10, "from": {"email": "sender@example.invalid"},
          "subject": "Билет", "receivedAt": "2026-01-03T08:00:00+03:00"}
TOKEN = "fixture-test-only"


def tool(name, *, required=(), **properties):
    return {"name": name, "description": "Служебное описание нельзя выводить",
            "inputSchema": {"type": "object", "properties": properties, "required": list(required)}}


def rpc(request, result):
    return {"jsonrpc": "2.0", "id": request["id"], "result": result}


def structured(value):
    return {"structuredContent": value}


def content(value):
    return {"content": [{"type": "text", "text": value}]}


class Fake:
    def __init__(self, tools, answers=()):
        self.tools = tools
        self.answers = iter(answers)
        self.calls = []
        self.methods = []

    def __call__(self, payload, headers):
        assert headers["Authorization"] == "OAuth " + TOKEN
        method = payload["method"]
        self.methods.append(method)
        if method == "initialize":
            return rpc(payload, {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}})
        assert headers["MCP-Protocol-Version"] == "2025-06-18"
        if method == "notifications/initialized":
            assert "id" not in payload
            return None
        if method == "tools/list":
            if "cursor" not in payload["params"]:
                return rpc(payload, {"tools": [tool("mail.delete_message", message_id=TEXT)],
                                     "nextCursor": "next"})
            assert payload["params"]["cursor"] == "next"
            return rpc(payload, {"tools": self.tools})
        assert method == "tools/call"
        args = payload["params"]
        self.calls.append((args["name"], args["arguments"]))
        return rpc(payload, next(self.answers))


def run(fake, *, queries=None, max_messages=10, max_bodies=0, pause=lambda _: None, **kwargs):
    return YandexMail(TOKEN, transport=fake).collect("2026-01-01", "2026-01-31",
        ["билет"] if queries is None else queries, max_messages=max_messages,
        max_bodies=max_bodies, pause=pause, **kwargs)


class TestYandex(unittest.TestCase):
    def test_resume_key_is_local_and_bound_to_token_and_salt(self):
        transport = Mock()
        client = YandexMail(TOKEN, transport=transport)
        salt = b'fixture-local-salt'
        expected = hmac.digest(TOKEN.encode('ascii'), b'mail-lens-resume-v1' + salt, 'sha256')
        self.assertTrue(hmac.compare_digest(expected, client.resume_key(salt)))
        self.assertFalse(hmac.compare_digest(expected, client.resume_key(salt + b'x')))
        other = YandexMail(TOKEN + 'x', transport=transport)
        self.assertFalse(hmac.compare_digest(expected, other.resume_key(salt)))
        transport.assert_not_called()

    def test_explicit_budget_above_500_for_search_and_folder(self):
        rows = [dict(SAMPLE, messageId=n, isRead=True) for n in range(1000, 1505)]
        rows[500]['isRead'] = False
        rows[501]['subject'] = 'Клиника'
        answers = []
        for offset in range(0, len(rows), 50):
            batch = rows[offset:offset+50]
            answers.append(structured({'items':batch, 'hasMore':offset+50<len(rows)}))
            answers.extend(content('Билет') for row in batch if row['messageId'] not in (1500, 1501, 1504))
        for name, fields, options in ((SEARCH, {'text':TEXT}, {}),
                                      (LIST, {'folder_id':TEXT}, {'folder_id':'9', 'queries':[]})):
            with self.subTest(name=name):
                fake = Fake([tool(name, offset=INT, **fields, **RANGE),
                             tool(READ, id=INT, markAsRead=BOOL, peek=BOOL)], answers)
                waits = []
                data = run(fake, max_messages=505, max_bodies=502, pause=waits.append, **options)
                coverage = data['coverage']
                self.assertEqual((coverage['body_requests'], coverage['bodies']), (502, 502))
                self.assertEqual((coverage['health_skipped'], coverage['unread_skipped']), (1, 1))
                self.assertTrue(coverage['body_limited'])
                self.assertEqual([args['limit'] for op,args in fake.calls if op == name], [50]*10+[5])
                self.assertEqual([args for op,args in fake.calls if op == READ],
                                 [dict(id=n, markAsRead=False, peek=True)
                                  for n in [*range(1000, 1500), 1502, 1503]])
                self.assertEqual(waits, [.65]*(len(fake.calls)-1))

    @patch('mail_lens.yandex.time.sleep')
    def test_pace_metadata_and_body_and_allow_cancelling_in_pause(self, wait):
        tools = [tool(SEARCH, text=TEXT, **RANGE), tool(GET, messageId=TEXT), tool(READ, mid=INT)]
        answers = [structured({'messageIds':[10]}), structured(dict(SAMPLE, isRead=True)), content('Билет')]
        fake = Fake(tools, answers)
        run(fake, max_bodies=1, pause=None)
        self.assertEqual([op for op,_ in fake.calls], [SEARCH, GET, READ])
        self.assertEqual([call.args for call in wait.call_args_list], [(.65,), (.65,)])
        fake = Fake(tools, answers)
        with self.assertRaises(InterruptedError):
            run(fake, max_bodies=1, pause=Mock(side_effect=InterruptedError))
        self.assertEqual([op for op,_ in fake.calls], [SEARCH])

    def test_discovery_only_advertises_read_tools_and_safe_types(self):
        fake = Fake([tool(SEARCH, text={"type": "string", "default": TOKEN}, limit=INT),
                     tool("mail.create_draft", body=TEXT)])
        client = YandexMail(TOKEN, transport=fake)
        self.assertEqual(client.inspect(), {SEARCH: {"text": "string", "limit": "integer"}})
        client.inspect()
        self.assertEqual(fake.methods, ["initialize", "notifications/initialized", "tools/list", "tools/list"])
        with self.assertRaises(YandexError):
            client._call("mail.delete_message", {})
        self.assertEqual(fake.calls, [])

    def test_search_cursor_duplicates_and_metadata_only(self):
        fake = Fake([tool(SEARCH, text=TEXT, cursor=TEXT, **RANGE)], [
            structured({"messages": [{**SAMPLE, "snippet": "скрыто", "body": "скрыто"}], "nextCursor": "x"}),
            content(json.dumps({"items": [SAMPLE, {**SAMPLE, "messageId": 11}], "hasMore": False}))])
        reports = []
        result = run(fake, progress=reports.append)
        self.assertEqual([x["id"] for x in result["messages"]], ["10", "11"])
        self.assertEqual(result["messages"][0], dict(id="10", sender="sender@example.invalid",
            subject="Билет", text="", date="2026-01-03"))
        self.assertEqual(fake.calls[0], (SEARCH, {"text": "билет", "date_from": "2026-01-01",
                                                "date_to": "2026-01-31", "limit": 10}))
        self.assertEqual(fake.calls[1][1]["cursor"], "x")
        self.assertEqual(result["coverage"]["duplicates"], 1)
        self.assertEqual(reports[-1], result["coverage"])
        self.assertTrue(all(type(v) in (bool, int) for s in reports for v in s.values()))

    def test_folder_tree_and_date_time(self):
        clock = {"type": "string", "format": "date-time"}
        tools = [tool(FOLDERS), tool(LIST, folderId=INT, startDate=clock, endDate=clock, limit=INT)]
        fake = Fake(tools, [structured({"folders": [{"id": 8, "name": "А", "children": [
            {"fid": 9, "name": "Б", "internal": TOKEN}]}]}), structured({"messages": [SAMPLE]})])
        client = YandexMail(TOKEN, transport=fake)
        self.assertEqual(client.folders(), [{"id": "8", "name": "А"}, {"id": "9", "name": "Б"}])
        client.collect("2026-01-01", "2026-01-02", [], max_messages=5, max_bodies=0, folder_id="9")
        self.assertEqual(fake.calls[1], (LIST, {"folderId": 9, "startDate": "2026-01-01T00:00:00+03:00",
                                                "endDate": "2026-01-02T23:59:59+03:00", "limit": 5}))

    def test_unread_and_unknown_never_read_without_guard(self):
        rows = [SAMPLE, {**SAMPLE, "messageId": 11, "unread": True},
                {**SAMPLE, "messageId": 12, "isRead": True},
                {**SAMPLE, "messageId": 13, "isRead": "false"}]
        fake = Fake([tool(SEARCH, query=TEXT, **RANGE), tool(READ, message_id=TEXT)], [
            structured({"messages": rows}), content("<p>Театр</p><script>удалить</script><img src='x'>")])
        result = run(fake, max_bodies=4)
        self.assertEqual(fake.calls[1:], [(READ, {"message_id": "12"})])
        self.assertEqual(result["coverage"]["unread_skipped"], 3)
        self.assertEqual(result["messages"][2]["text"], "Театр")

    def test_never_request_unread_or_unknown_with_guard(self):
        rows = [SAMPLE, {**SAMPLE, "messageId": 9, "isRead": False}]
        fake = Fake([tool(SEARCH, q=TEXT, **RANGE), tool(READ, mid=INT, markAsRead=BOOL)],
                    [structured({"messages": rows})])
        result = run(fake, max_bodies=2)
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(result["coverage"]["unread_skipped"], 2)

    def test_guard_and_exclusion_of_health_and_wrong_dates(self):
        rows = [{**SAMPLE, "messageId": 9, "isRead": True}, {**SAMPLE, "subject": "Клиника"},
                {**SAMPLE, "messageId": 11, "receivedAt": "2023-10-01"}]
        fake = Fake([tool(SEARCH, q=TEXT, **RANGE), tool(READ, mid=INT, markAsRead=BOOL)], [
            structured({"messages": rows}), structured({"html": "<p>Клиника</p>"})])
        result = run(fake, max_bodies=3)
        self.assertEqual(fake.calls[1:], [(READ, {"mid": 9, "markAsRead": False})])
        self.assertEqual(result["coverage"]["health_skipped"], 2)
        self.assertFalse(result["messages"])

    def test_health_explicit_and_bounded_body_reads(self):
        rows = [SAMPLE, {**SAMPLE, "messageId": 11, "subject": "Клиника", "isRead": True},
                {**SAMPLE, "messageId": 12, "subject": "Результаты анализов"}]
        fake = Fake([tool(SEARCH, query=TEXT, **RANGE), tool(READ, id=INT, peek=BOOL)],
                    [structured(rows), content("<p>Клиника</p>")])
        result = run(fake, allow_health=True, max_bodies=1)
        self.assertEqual(result["messages"][0]["text"], "Клиника")
        self.assertEqual(fake.calls[1:], [(READ, {"id": 11, "peek": True})])
        self.assertEqual(result["coverage"]["health_skipped"], 1)
        self.assertTrue(result["coverage"]["body_limited"])

    def test_ids_only_fetch_metadata_never_download_links(self):
        fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(GET, messageId=TEXT)],
                    [structured({"messageIds": [10]}), structured(
                        {**SAMPLE, "attachments": [{"url": "https://example.invalid/"}]})])
        result = run(fake)
        self.assertEqual(result["coverage"]["metadata_requests"], 1)
        self.assertEqual(fake.calls[1:], [(GET, {"messageId": "10"})])
        self.assertNotIn("https:", repr(result))

    def test_metadata_can_complete_an_id_after_the_hundredth_message(self):
        answers = []
        for start in range(1000, 1101, 50):
            ids = list(range(start, min(start + 50, 1101)))
            answers.append(structured({'messageIds':ids, 'hasMore':start<1100}))
            answers.extend(structured(dict(SAMPLE, messageId=n, isRead=n == 1100)) for n in ids)
        answers.append(content('Билет'))
        fake = Fake([tool(SEARCH, text=TEXT, offset=INT, **RANGE),
                     tool(GET, messageId=TEXT), tool(READ, id=INT)], answers)
        result = run(fake, max_messages=101, max_bodies=1)
        self.assertEqual(result['coverage']['metadata_requests'], 101)
        self.assertEqual(result['coverage']['unread_skipped'], 100)
        self.assertFalse(result['coverage']['partial'])
        self.assertEqual(result['messages'][-1]['text'], 'Билет')
        self.assertEqual(fake.calls[-1], (READ, {'id':1100}))

    def test_metadata_cannot_override_an_unread_flag(self):
        fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(GET, messageId=TEXT), tool(READ, id=INT)],
                    [structured({'items':[{'messageId':10, 'isRead':False}]}),
                     structured(dict(SAMPLE, isRead=True))])
        result = run(fake, max_bodies=1)
        self.assertEqual(result['coverage']['unread_skipped'], 1)
        self.assertEqual([op for op,_ in fake.calls], [SEARCH, GET])

    def test_health_attachment_is_only_a_presence_indicator(self):
        row = {**SAMPLE, "subject": "Клиника", "attachments_count": 1,
               "attachments": [{"filename": "file-secret.pdf", "url": "https://example.invalid/"}]}
        fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(GET, messageId=TEXT)],
                    [structured({"messageIds": [10]}), structured({"items": [row]})])
        result = run(fake, allow_health=True)
        self.assertEqual(result["messages"][0]["subject"], "Клиника [вложение]")
        self.assertNotIn("file-secret", repr(result))
        self.assertNotIn("https:", repr(result))

    def test_offset_bounded_repeated_cursor_stops(self):
        fake = Fake([tool(SEARCH, text=TEXT, offset=INT, **RANGE)], [
            structured({"messages": [SAMPLE], "hasMore": True}),
            structured({"messages": [{**SAMPLE, "messageId": 12}], "hasMore": True})])
        result = run(fake, max_messages=2)
        self.assertTrue(result["coverage"]["limited"])
        self.assertEqual([x[1]["offset"] for x in fake.calls], [0, 1])
        self.assertEqual([x[1]["limit"] for x in fake.calls], [2, 1])
        fake = Fake([tool(SEARCH, text=TEXT, cursor=TEXT, **RANGE)], [
            structured({"messages": [SAMPLE], "nextCursor": "a"}),
            structured({"messages": [{**SAMPLE, "messageId": 11}], "nextCursor": "a"})])
        self.assertTrue(run(fake)["coverage"]["partial"])
        self.assertEqual(len(fake.calls), 2)

    def test_unknown_schemas_or_missing_scope_never_trigger_wider_requests(self):
        for description in (tool(SEARCH, random=TEXT), tool(SEARCH, text=TEXT),
                            tool(SEARCH, required=["other"], text=TEXT, other=BOOL, **RANGE),
                            tool(SEARCH, text=INT, **RANGE)):
            fake = Fake([description])
            with self.assertRaises(YandexError):
                run(fake)
            self.assertFalse(fake.calls)
        fake = Fake([])
        for kwargs in ({"queries": []}, {"queries": [" \n"]}, {"queries": ["врач"]},
                       {"folder_id": "1"}, {"max_messages": 0}, {"max_messages": 5001},
                       {"max_bodies": True}, {"max_bodies": 20}):
            with self.assertRaises(YandexError):
                run(fake, **kwargs)
        self.assertFalse(fake.methods)

    def test_reject_unknown_outputs_and_mask_server_exceptions(self):
        for answer in (structured({"other": TOKEN}), content(TOKEN),
                       {"isError": True, "content": [{"type": "text", "text": TOKEN}]}):
            fake = Fake([tool(SEARCH, query=TEXT, **RANGE)], [answer])
            with self.assertRaises(YandexError) as failure:
                run(fake)
            self.assertNotIn(TOKEN, str(failure.exception))

        def error(*args):
            raise OSError(TOKEN)

        with self.assertRaises(YandexError) as failure:
            YandexMail(TOKEN, transport=error).inspect()
        self.assertNotIn(TOKEN, str(failure.exception))
        with self.assertRaises(YandexError):
            YandexMail("x\r\nHeader: injected")


    def test_public_item_projection_skips_promotions_and_keeps_transaction(self):
        row = dict(message_id="100", received_at="2025-12-31T21:10:00Z", subject="Акция декабря",
                   sender=[], is_read=True, firstline="Секретное превью", thread_id="111",
                   attachments=[{"url": "https://example.invalid/a"}])
        row["from"] = [{"local": "info", "domain": "example.invalid", "display_name": "Лишнее"}]
        items = [row, {**row, "message_id": "101", "subject": "Чек на билет со скидкой"},
                 {**row, "message_id": "102", "subject": "Результаты исследования"}]
        fake = Fake([tool(SEARCH, subject_query=TEXT, **RANGE), tool(READ, message_id=TEXT)],
                    [structured({"items": items, "next_cursor": None}), content("Оплачено")])
        result = run(fake, max_bodies=2)
        self.assertEqual(fake.calls[1:], [(READ, {"message_id": "101"})])
        self.assertEqual(result["coverage"]["promo_skipped"], 1)
        self.assertEqual(result["coverage"]["health_skipped"], 1)
        self.assertEqual(result["messages"][0], dict(id="100", sender="info@example.invalid",
            subject="Акция декабря", text="", date="2026-01-01"))
        self.assertNotIn("Лишнее", repr(result))
        self.assertNotIn("превью", repr(result))

    def test_read_requires_single_body_and_matching_explicit_message_id(self):
        tools = [tool(SEARCH, subject_query=TEXT, **RANGE), tool(READ, message_id=TEXT)]
        row = {**SAMPLE, "is_read": True}
        for items in ([{"body": "<p>Кино</p>"}], [{"message_id": "10", "body": "<p>Кино</p>"}],
                      [{"message_id":"10", "html":None, "text_body":"Кино"}]):
            fake = Fake(tools, [structured({"items": [row]}),
                                structured({"items": items, "request_id": "unrelated"})])
            self.assertEqual(run(fake, max_bodies=1)["messages"][0]["text"], "Кино")
        for invalid in ([], [{"body": "Один"}, {"body": "Два"}], [{"message_id": "99", "body": "Нет"}],
                        [None], ["Один"], [{"message_id": None, "body": "Нет"}]):
            fake = Fake(tools, [structured({"items": [row]}), structured({"items": invalid})])
            with self.assertRaises(YandexError):
                run(fake, max_bodies=1)

    def test_read_falls_back_to_one_visible_alternative_without_another_request(self):
        blank = ('', ' \n\t', '<html><head><title>Служебное</title></head><body><br></body></html>',
                 '<style>p{color:red}</style><img src="https://invalid.example/">',
                 '<script>нет</script>', '<!-- комментарий -->', '&nbsp;&#8203;\ufeff',
                 '<p style="display: none !important">Скрыто</p>', '<div hidden><b>Скрыто</b></div>')
        answers = [structured({"items": [dict(SAMPLE, messageId=n, isRead=True) for n in range(len(blank))]})]
        for n, html in enumerate(blank):
            answers.append(structured({"items": [{"message_id": n, "html": html, "text": "Итого 150 ₽"}]}))
        fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(READ, message_id=TEXT)], answers)
        data = run(fake, max_bodies=len(blank))
        self.assertEqual([r["text"] for r in data["messages"]], ["Итого 150 ₽"] * len(blank))
        self.assertEqual(data["coverage"]["bodies"], len(blank))
        self.assertEqual(data["coverage"]["body_requests"], len(blank))
        self.assertEqual(len(fake.calls), 1+len(blank))

    def test_variants_keep_html_priority_and_never_concatenate_text(self):
        for field in ("plain", "text_body", "text/plain", "plain_text"):
            self.assertEqual(_body({"html": "<br>", field: "Текст"}, "10"), "Текст")
        self.assertEqual(_body({"body": {"mid": "10", "html": "<p> </p>"}, "text": "Да"}, "10"), "Да")
        self.assertEqual(_body({"text": "Нет", "html": "<p>Да</p>", "plain": "Другое"}, "10"), "Да")
        self.assertEqual(_body({"html": "<span hidden>Нет</span><p>Да</p>", "plain": "Нет"}, "10"), "Да")
        self.assertEqual(_body({"html": "<br>", "text": "\u200b\ufeff"}, "10"), "")
        self.assertEqual(len(_body({"html": "", "text": "а"*60000}, "10")), 32000)

    def test_wrong_message_cannot_be_a_fallback_or_supply_metadata(self):
        for value in ({"message_id":"99", "html":"", "text":"Нет"},
                      {"id":10, "html":"", "body":{"mid":11, "text":"Нет"}},
                      {"message_id":"99", "messageId":"10", "html":"", "text":"Нет"},
                      {"html":"", "text_body":{"id":11, "text":"Нет"}, "textBody":"Да"},
                      {"html":"Да", "message":{"id":11, "text":"Нет"}},
                      {"html":"", "body":{"items":[{"text":"Нет"}, {"text":"Нет"}]}, "plain":"Да"},
                      {"html":[], "text":"Нет"}):
            item = {"id":"10", "sender":"shop@example.invalid"}
            with self.subTest(value=value), self.assertRaises(YandexError):
                _body(value, "10", item=item)
            self.assertEqual(set(item), {"id","sender"})

    def test_isolated_body_format_errors_are_distinct_from_protocol_failures(self):
        for value in ({"id":10, "attachments":[]}, {"body":[]}, {"body":False}, {"items":[None]},
                      {"id":10, "body":{"alternate":"PRIVATE"}}, {"items":[]},
                      {"id":10, "text":"PRIVATE", "message":{"id":10, "subject":"PRIVATE"}},
                      {"id":10, "text_body":"PRIVATE", "textBody":"PRIVATE"}):
            with self.subTest(value=value), self.assertRaises(yandex._MessageFormat) as caught:
                _body(value, "10")
            self.assertEqual(caught.exception.stage, "body_shape")
            self.assertEqual(yandex.failure_code(caught.exception), "schema_failed")
            self.assertNotIn("PRIVATE", str(caught.exception))

    def test_attachment_without_body_requires_a_verified_message_id(self):
        attachment = {"content_type":"application/pdf", "file_name":"ticket.pdf"}
        for value in ({"message_id":"10", "attachments":[attachment]},
                      {"id":10, "attachments_count":1}, {"items":[{"mid":"10", "attachments":[attachment]}]}):
            with self.subTest(value=value), self.assertRaises(yandex._TextUnavailable):
                _body(value, "10")
        with self.assertRaises(yandex._MessageFormat):
            _body({"attachments":[attachment]}, "10")
        with self.assertRaises(YandexError) as caught:
            _body({"id":"99", "attachments":[attachment]}, "10")
        self.assertEqual(caught.exception.stage, "identity")

    def test_body_parse_failure_cannot_partly_mutate_the_candidate(self):
        item = {"id":"10", "ozon_ref":{"before":True}, "_air_segments":[], "sender":"shop@example.invalid"}
        def partial(draft, *args):
            draft["_air_segments"].append("PRIVATE")
            draft["_schema_org"] = ("PRIVATE",)
            raise ValueError("PRIVATE")
        with patch("mail_lens.life.air.capture", side_effect=partial), self.assertRaises(yandex._MessageFormat) as caught:
            _body({"id":"10", "text":"PRIVATE"}, "10", item=item)
        self.assertEqual(item, {"id":"10", "ozon_ref":{"before":True}, "_air_segments":[], "sender":"shop@example.invalid"})
        self.assertEqual(caught.exception.stage, "body_parse")
        self.assertNotIn("PRIVATE", str(caught.exception))

    def test_identity_errors_are_fatal_even_with_another_malformed_alternative(self):
        for value in ({"id":99, "body":[]}, {"id":10, "html":[], "text":{"id":11}},
                      {"html":[], "body":{"items":[{},{}]}}, {"items":[{},{}]},
                      {"id":10, "body":[{"id":11}]}, {"id":10, "metadata":{"mail_id":11}}):
            with self.subTest(value=value), self.assertRaises(YandexError) as caught:
                _body(value, "10")
            self.assertNotIsInstance(caught.exception, yandex._MessageFormat)
            self.assertEqual(caught.exception.stage, "identity")
        for value in ({"body":[], "status":403}, {"body":{"error":"429"}},
                      {"items":[{"body":[], "error":"permission denied"}]}):
            with self.subTest(value=value), self.assertRaises(YandexError) as caught:
                _body(value, "10")
            self.assertIn(yandex.failure_code(caught.exception), ("access_denied","rate_limited"))

    def test_identity_diagnostics_preserve_the_stage_without_message_data(self):
        private = "PRIVATE_MARKER"
        def verify(reason, call, *args, **kwargs):
            with self.assertRaises(YandexError) as caught:
                call(*args, **kwargs)
            error = caught.exception
            self.assertNotIsInstance(error, yandex._MessageFormat)
            self.assertEqual(yandex.failure_code(error), "schema_failed")
            coverage = {}
            yandex.record_schema_stage(coverage, error)
            self.assertEqual(coverage, {"schema_at_identity":True, "schema_reason_" + reason:True})
            self.assertNotIn(private, str(error))
        verify("id_conflict", _body, {"id":10, "body":{"mid":private}}, "10")
        verify("id_invalid", _body, {"id":None, "body":private}, "10")
        verify("status_invalid", _body, {"id":10, "seen":private, "text":private}, "10")
        verify("status_conflict", _body, {"is_read":True, "metadata":{"unread":True}}, "10")
        verify("items_multiple", _body, {"items":[{},{}]}, "10")
        verify("items_shape", _body, {"items":private}, "10")
        verify("nested_error", _body, {"body":{"error":"invalid arguments " + private}}, "10")
        verify("body_list", _body, {"id":10, "content":[{"text":private},{"text":"B"}]}, "10")
        verify("response_list", _body, [{"id":10},{"id":11}], "10")
        verify("message_shape", yandex._single_item, private, "10")
        verify("id_conflict", yandex._single_item, {"items":[{"mail_id":private}]}, "10")
        verify("id_invalid", yandex._single_item, {"items":[{"message_id":None}]}, "10")
        verify("items_shape", yandex._single_item, {"items":[]}, "10")
        verify("items_multiple", yandex._single_item, {"items":[{},{}]}, "10")
        verify("id_conflict", yandex._unpack, structured({"mid":10,"data":{"id":private}}), body=True)
        verify("status_conflict", yandex._unpack, structured({"seen":True,"data":{"read":False}}), metadata=True)

    def test_only_known_identity_reasons_can_reach_coverage(self):
        error = YandexError("PRIVATE")
        error.stage = "identity"
        error.reason = "PRIVATE"
        usage = {}
        yandex.record_schema_stage(usage, error)
        self.assertEqual(usage, {"schema_at_identity":True})
        error.stage = "response"
        error.reason = "id_conflict"
        usage = {}
        yandex.record_schema_stage(usage, error)
        self.assertEqual(usage, {"schema_at_response":True})

    def test_bracketed_mail_is_neither_a_protocol_failure_nor_a_trusted_json_document(self):
        for text in ("[Билет] Ваше бронирование", "[Ticket](https://venue.example)"):
            with self.subTest(text=text), self.assertRaises(yandex._MessageFormat) as caught:
                yandex._unpack(content(text), body=True)
            self.assertEqual(caught.exception.stage, "body_parse")
        for value in (content('{"error":'), content('[{"id":99'), {"content":[]},
                      {"content":[{"type":"unknown"}]}, {"content":content("A")["content"]*2},
                      structured({"error":"invalid arguments"})):
            with self.subTest(value=value), self.assertRaises(YandexError) as caught:
                yandex._unpack(value, body=True)
            self.assertNotIsInstance(caught.exception, yandex._MessageFormat)
            self.assertEqual(caught.exception.stage, "unpack")

    def test_failure_stages_do_not_contain_input_or_server_values(self):
        client = YandexMail(TOKEN, transport=lambda *_: {"id":"PRIVATE"})
        with self.assertRaises(YandexError) as caught:
            client.inspect()
        self.assertEqual(caught.exception.stage, "response")
        schema = yandex._Schema(tool(READ, id=INT)["inputSchema"])
        with self.assertRaises(YandexError) as caught:
            schema.arguments(message="PRIVATE")
        self.assertEqual(caught.exception.stage, "arguments")

    def test_explicit_error_fields_outrank_local_format_errors(self):
        for response, code in ((dict(content("[Билет] Текст"), status=403), "access_denied"),
                               (dict(content("[Билет] Текст"), error="429"), "rate_limited"),
                               (structured({"isError":False, "body":[], "error":"permission denied"}), "access_denied")):
            with self.subTest(response=response), self.assertRaises(YandexError) as caught:
                _body(yandex._unpack(response, body=True), "10")
            self.assertEqual(yandex.failure_code(caught.exception), code)
        with self.assertRaises(yandex._TextUnavailable):
            yandex._unpack(structured({"result":{"error":"message not found"}}), body=True)

    def test_outer_message_id_cannot_be_replaced_by_a_result_wrapper(self):
        for value in ({"id":99, "data":{"id":10,"html":"", "text":"Нет"}},
                      {"message_id":"99", "result":"Нет"},
                      {"message_id":"99", "data":{"result":{"message_id":"10", "body":"Нет"}}}):
            fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(READ, id=INT)],
                        [structured([dict(SAMPLE, isRead=True)]), structured(value)])
            with self.subTest(value=value), self.assertRaises(YandexError):
                run(fake, max_bodies=1)

    def test_wrappers_cannot_overwrite_message_identity_or_status(self):
        for name in (GET, READ):
            for value in ({"id":99, "data":{"id":10, "is_read":False}},
                          {"mail_id":"99", "result":{"messageId":"10"}},
                          {"is_read":True, "data":{"is_read":False}},
                          {"metadata":{"is_read":True}, "result":{"metadata":{"unread":True}}},
                          {"seen":True, "data":{"result":[{"is_read":False}]}},
                          {"is_read":"false", "result":{"is_read":False}}):
                fake = Fake([tool(name, id=INT)], [structured(value)])
                client = YandexMail(TOKEN, transport=fake)
                client.inspect()
                with self.subTest(name=name, value=value), self.assertRaises(YandexError):
                    client._call(name, {"id":10})

    def test_consistent_metadata_and_text_wrappers_retain_their_flags(self):
        fake = Fake([tool(GET, id=INT), tool(READ, id=INT)],
                    [structured({"mail_id":"10", "is_read":False, "data":{"id":10, "is_unread":True}}),
                     structured({"id":10, "is_read":True, "result":"Текст"})])
        client = YandexMail(TOKEN, transport=fake)
        client.inspect()
        self.assertIs(client._call(GET, {"id":10})["is_read"], False)
        message = client._call(READ, {"id":10})
        self.assertEqual(_body(message, "10"), "Текст")
        self.assertIs(message["is_read"], True)
        with self.assertRaises(YandexError):
            _body({"mail_id":"99", "body":"Текст"}, "10")

    def test_unread_guarantee_must_be_unconditional_and_unambiguous(self):
        guarantee = "Не отмечает письмо как прочитанное"
        def permits(description):
            fake = Fake([tool(GET, id=INT), dict(tool(READ, id=INT), description=description)])
            client = YandexMail(TOKEN, transport=fake)
            client.inspect()
            return client.preserves_unread
        self.assertTrue(permits(guarantee))
        self.assertTrue(permits("Возвращает текст.\nНе отмечает письмо\nкак прочитанное. Выдаёт вложения."))
        for suffix in ("?", " только в режиме просмотра.", ". Marks the message as read.",
                       ". Меняет флаг seen.", ". Обновляет статус чтения.", ". Только если peek=true.",
                       ". Sets is_read=true.", ". При ошибке помечает письмо прочитанным."):
            with self.subTest(suffix=suffix):
                self.assertFalse(permits(guarantee + suffix))

    def test_fallback_still_respects_medical_exclusions_and_depth_limit(self):
        fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(READ, id=INT)],
                    [structured([dict(SAMPLE, isRead=True)]),
                     structured({"id":10, "data":{"html":"<br>", "text":"Клиника"}})])
        data = run(fake, max_bodies=1)
        self.assertEqual(data["coverage"]["health_skipped"],1)
        self.assertEqual(data["messages"],[])
        nested = "Текст"
        for _ in range(6):
            nested = {"body":nested}
        self.assertEqual(_body(nested,"10"), "Текст")
        with self.assertRaises(YandexError):
            _body({"body":nested},"10")

    def test_per_message_failure_preserves_metadata_and_limits_consecutive_errors(self):
        rows = [{**SAMPLE, "messageId": n, "is_read": True} for n in range(7)]
        unavailable = {**content("Message body unavailable"), "isError": True}
        fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(READ, message_id=TEXT)],
                    [structured({"items": rows}), unavailable, content("Билет"),
                     unavailable, unavailable, unavailable])
        reports = []
        result = run(fake, max_bodies=7, progress=reports.append)
        coverage = result["coverage"]
        self.assertEqual(len(result["messages"]), 7)
        self.assertEqual([m["text"] for m in result["messages"]], ["", "Билет", "", "", "", "", ""])
        self.assertEqual([call[1]["message_id"] for call in fake.calls[1:]], list("01234"))
        self.assertEqual(coverage["read_errors"], 4)
        self.assertTrue(coverage["reading_stopped"] and coverage["partial"])
        self.assertEqual({p["body_requests"] for p in reports}, set(range(6)))

    def test_skip_only_explicitly_missing_message_and_keep_reading(self):
        rows = [dict(SAMPLE, messageId=n, isRead=True) for n in (10, 11)]
        for reply in (structured({"error": "message not found"}),
                      structured({"error": {"code": "MESSAGE_NOT_FOUND"}}),
                      structured({"message_id": "10", "body": None}),
                      {"rpc_error": {"code": -32000, "message": "Письмо не найдено"}}):
            with self.subTest(reply=reply):
                fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(READ, id=INT)],
                            [structured(rows), reply, content("Билет")])

                def transport(payload, headers):
                    response = fake(payload, headers)
                    if response and response["result"] is reply and "rpc_error" in reply:
                        return {"jsonrpc":"2.0", "id":payload["id"], "error":reply["rpc_error"]}
                    return response

                result = run(transport, max_bodies=2)
                self.assertEqual([m["text"] for m in result["messages"]], ["", "Билет"])
                self.assertEqual(result["coverage"]["read_errors"], 1)
                self.assertTrue(result["coverage"]["partial"])
                self.assertFalse(result["coverage"]["reading_stopped"])

    def test_missing_body_does_not_override_id_access_or_protocol_errors(self):
        for reply in ({"message_id":"99", "body":None}, {"unexpected":None},
                      {"message":None}, {"html":None, "message":{"id":"99", "text":"Билет"}},
                      {"message_id":"99", "error":"message not found"},
                      {"status":403, "error":"message not found"},
                      {"body":[]}, {"error":"unexpected response"},
                      {"error":"403 message not found"}, {"error":"429 message not found"},
                      {"error":"invalid arguments: message not found"}):
            fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(READ, id=INT)],
                        [structured([dict(SAMPLE, isRead=True)]), structured(reply)])
            with self.subTest(reply=reply), self.assertRaises(YandexError):
                run(fake, max_bodies=1)

    def test_progress_can_cancel_before_first_read(self):
        fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(READ, message_id=TEXT)],
                    [structured([{**SAMPLE, "is_read": True}])])

        def cancel(_):
            raise InterruptedError()

        with self.assertRaises(InterruptedError):
            run(fake, max_bodies=1, progress=cancel)
        self.assertEqual([call[0] for call in fake.calls], [SEARCH])

    def test_permission_and_schema_failures_are_fatal_even_inside_tool_result(self):
        for error in ("403", "401", "Нет доступа", "Rate limit", "Invalid arguments",
                      "schema validation failed", "token expired"):
            fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(READ, message_id=TEXT)],
                        [structured([{**SAMPLE, "is_read": True}]),
                         {**content(error + " fixture"), "isError": True}])
            with self.assertRaises(YandexError) as failure:
                run(fake, max_bodies=1)
            self.assertNotIn("fixture", str(failure.exception))

    def test_permanent_failures_stop_without_repeating_the_request(self):
        for message, expected in (('429', RateLimitError), ('Rate limit exceeded', RateLimitError),
                                  ('Квота исчерпана', RateLimitError),
                                  ('403', YandexError), ('401 Unauthorized', YandexError),
                                  ('subscription required', YandexError), ('Invalid arguments', YandexError),
                                  ('certificate verification failed', CertificateError)):
            with self.subTest(message=message):
                error = message + ' ' + TOKEN
                fake = Fake([tool(SEARCH, text=TEXT, **RANGE), tool(READ, id=INT)],
                            [structured([dict(SAMPLE, isRead=True)]), dict(content(error), isError=True)])
                with self.assertRaises(YandexError) as failure:
                    run(fake, max_bodies=3)
                self.assertIs(type(failure.exception), expected)
                self.assertNotIn(TOKEN, str(failure.exception))
                self.assertEqual([op for op,_ in fake.calls], [SEARCH, READ])
                fake = Fake([tool(SEARCH, text=TEXT, **RANGE)], [structured({'error':error})])
                with self.assertRaises(YandexError) as failure:
                    run(fake)
                self.assertIs(type(failure.exception), expected)
                self.assertEqual(len(fake.calls), 1)

    def test_transient_failures_repeat_only_the_failed_request_within_limits(self):
        broken=dict(content('503 Service unavailable'),isError=True)
        for name, fields, options in ((SEARCH, {'text':TEXT}, {}),
                                      (LIST, {'folder_id':TEXT}, {'folder_id':'9','queries':[]})):
            with self.subTest(name=name):
                fake=Fake([tool(name, **fields, **RANGE),tool(GET,id=INT),tool(READ,id=INT,peek=BOOL)],
                          [broken,structured({'messageIds':[10]}),broken,structured(dict(SAMPLE,isRead=True)),
                           broken,broken,content('Билет')])
                waits=[]
                data=run(fake,max_bodies=3,pause=waits.append,**options)
                self.assertEqual([op for op,_ in fake.calls],[name,name,GET,GET,READ,READ,READ])
                for op in (name,GET,READ):
                    calls=[args for n,args in fake.calls if n==op]
                    self.assertTrue(all(args==calls[0] for args in calls))
                self.assertEqual([s for s in waits if s>1],[2,2,2,5])
                self.assertEqual(data['coverage']['body_requests'],3)
                self.assertEqual(data['coverage']['metadata_requests'],2)
                self.assertFalse(data['coverage']['partial'])
                self.assertEqual(data['messages'][0]['text'],'Билет')

    def test_reset_after_page_retries_same_cursor_and_preserves_partial_report(self):
        for failures in (1,3):
            fake=Fake([tool(SEARCH,text=TEXT,cursor=TEXT,**RANGE)],
                      [structured({'items':[SAMPLE],'next_cursor':'next'}),structured({'items':[]})])
            attempts=[]
            def reset(payload,headers):
                if payload['params'].get('arguments',{}).get('cursor'):
                    attempts.append(payload['params']['arguments'])
                    if len(attempts)<=failures:
                        raise ConnectionResetError()
                return fake(payload,headers)
            data=run(reset)
            self.assertEqual(attempts,[{'cursor':'next'}]*min(3,failures+1))
            self.assertEqual([r['id'] for r in data['messages']],['10'])
            self.assertEqual(data['coverage']['partial'],failures==3)

    def test_no_retry_past_body_budget_and_no_requests_after_interruption(self):
        failure=dict(content('Network timeout'),isError=True)
        for limit in (1,2):
            fake=Fake([tool(SEARCH,text=TEXT,**RANGE),tool(READ,id=INT)],
                      [structured([dict(SAMPLE,isRead=True)])]+[failure]*limit)
            data=run(fake,max_bodies=limit,queries=['билет','заказ'])
            self.assertEqual([op for op,_ in fake.calls],[SEARCH]+[READ]*limit)
            self.assertEqual(data['coverage']['body_requests'],limit)
            self.assertTrue(data['coverage']['partial'] and data['coverage']['reading_stopped'])
            self.assertEqual(data['messages'][0]['subject'],SAMPLE['subject'])

    def test_timeout_without_any_results_is_reported_after_two_retries(self):
        fake=Fake([tool(SEARCH,text=TEXT,**RANGE)],[structured({'error':'Сервис недоступен'})]*3)
        with self.assertRaises(TemporaryError):
            run(fake)
        self.assertEqual(len(fake.calls),3)

    def test_retry_quota_only_for_an_unambiguous_tool_refusal(self):
        for result, retryable in (
                (dict(content('Too many requests'), isError=True), True),
                (structured({'status': 429}), True),
                (structured({'code': 429, 'body': 'PRIVATE'}), False),
                (structured({'items': [{'text': 'PRIVATE'}, {'status': 429}]}), False),
                (structured({'id': 10, 'metadata': {'code': 429}}), False),
                (dict(content('PRIVATE'), structuredContent={'code': 429}), False),
                (dict(content('429'), isError=True, structuredContent={'id': 11}), False),
                (structured({'error': 'quota exhausted'}), False)):
            with self.subTest(result=result), self.assertRaises(RateLimitError) as caught:
                yandex._unpack(result, body=True, read_args={'message_id': '10'})
            self.assertIs(caught.exception.retryable, retryable)
            self.assertIsNone(caught.exception.retry_after)
            self.assertNotIn('PRIVATE', str(caught.exception))
        for extra in ({}, {'result': {'content': []}}):
            payload = {'jsonrpc': '2.0', 'id': 1, 'error': {'code': 429, 'message': TOKEN}, **extra}
            with self.assertRaises(RateLimitError) as caught:
                YandexMail(TOKEN, transport=Mock(return_value=payload)).inspect()
            self.assertIs(caught.exception.retryable, not extra)
        for err, code in [('429 permission denied', 'access_denied'), ('429 invalid arguments', 'schema_failed')]:
            with self.assertRaises(YandexError) as caught:
                yandex._unpack(dict(content(err), isError=True), body=True)
            self.assertEqual(yandex.failure_code(caught.exception), code)

    def test_rpc_and_network_errors_are_safe_to_classify(self):
        for code, expected in ((429, RateLimitError), (502, TemporaryError), (-32602, YandexError)):
            transport = Mock(return_value={'jsonrpc':'2.0', 'id':1, 'error':{'code':code, 'message':TOKEN}})
            with self.assertRaises(YandexError) as failure:
                YandexMail(TOKEN, transport=transport).inspect()
            self.assertIs(type(failure.exception), expected)
            self.assertNotIn(TOKEN, str(failure.exception))
            self.assertEqual(transport.call_count, 1)
        for error in (TimeoutError, ConnectionResetError, OSError):
            transport = Mock(side_effect=error(TOKEN))
            with self.assertRaises(TemporaryError) as failure:
                YandexMail(TOKEN, transport=transport).inspect()
            self.assertNotIn(TOKEN, str(failure.exception))
            self.assertEqual(transport.call_count, 1)

    def test_public_mail_schema_search_and_folder(self):
        period = dict(min_received_at=TEXT, max_received_at=TEXT, folder_id=TEXT, limit=INT, cursor=TEXT)
        tools = [tool(SEARCH, **period, body_query=TEXT, subject_query=TEXT, from_query=TEXT,
                      recipients_query=TEXT, search_only_with_attachments=BOOL),
                 tool(LIST, **period), tool(READ, is_markdown=BOOL, message_id=TEXT),
                 tool(GET, message_id=TEXT), tool(FOLDERS)]
        rows = [SAMPLE, {**SAMPLE, "messageId": 11, "is_read": False},
                {**SAMPLE, "messageId": 12, "is_read": True}]
        fake = Fake(tools, [structured({"messages": rows}), content("<p>Билет</p>")])
        result = run(fake, max_bodies=3)
        common = dict(min_received_at="2026-01-01T00:00:00+03:00", max_received_at="2026-01-31T23:59:59+03:00",
                      limit=10)
        self.assertEqual(fake.calls[0], (SEARCH, {**common, "subject_query": "билет"}))
        self.assertEqual(fake.calls[1:], [(READ, {"message_id": "12"})])
        self.assertEqual(result["coverage"]["unread_skipped"], 2)
        fake = Fake(tools, [structured({"messages": []})])
        run(fake, queries=[], folder_id="10")
        self.assertEqual(fake.calls, [(LIST, {**common, "folder_id": "10"})])


class Response(io.BytesIO):
    will_close = False

    def isclosed(self):
        return self.tell() == self.length

    def __init__(self, value, *, mime="application/json", status=200, session=None):
        super().__init__(value)
        self.status = status
        self.length = len(value)
        self.headers = {"Content-Type": mime, "Mcp-Session-Id": session}

    def getheader(self, name, default=None):
        return self.headers.get(name, default)


class TestHTTP(unittest.TestCase):
    @patch("mail_lens.yandex.time.time", return_value=0.25)
    @patch("mail_lens.yandex.http.client.HTTPSConnection")
    def test_quota_keeps_only_validated_retry_seconds(self, connection, clock):
        for header, seconds, retryable in (
                (None, None, True), ("  00120\t", 120, True), ("0", 0, True),
                ("86400", 86400, True), ("9" * 5000, None, False),
                ("Thu, 01 Jan 1970 00:01:31 GMT", 91, True),
                ("Thu, 01 Jan 1970 00:00:00 GMT", 0, True),
                ("Thu, 31 Feb 1970 00:00:00 GMT", None, False),
                ("Thu, 01 Jan 1970 00:01:31", None, False),
                ("30, 86400", None, False), ("-1", None, False), ("1.5", None, False),
                ("1\r\n" + TOKEN, None, False), ("１２３", None, False)):
            response = Response(TOKEN.encode(), status=429)
            response.headers["Retry-After"] = header
            connection.return_value.getresponse.return_value = response
            with self.subTest(seconds=seconds), self.assertRaises(RateLimitError) as caught:
                YandexMail(TOKEN).inspect()
            error = caught.exception
            self.assertEqual(error.retry_after, seconds)
            self.assertIs(error.retryable, retryable)
            self.assertEqual(error.args, (yandex._QUOTA,))
            self.assertNotIn(TOKEN, repr(vars(error)))
            self.assertEqual(yandex.failure_code(error), 'rate_limited')
        self.assertIsNone(RateLimitError().retry_after)
        self.assertTrue(RateLimitError().retryable)

    @patch("mail_lens.yandex.http.client.HTTPSConnection")
    def test_oversized_read_skips_one_message_with_or_without_length(self, connection):
        for advertised in (True, False):
            with self.subTest(advertised=advertised):
                def answer(n, data):
                    return Response(json.dumps(rpc({"id":n}, data)).encode())

                large = Response(b" " * (_MAX_RESPONSE + 1))
                if not advertised:
                    large.length = None
                rows = [dict(SAMPLE, messageId=n, isRead=True) for n in (10,11)]
                connection.return_value.getresponse.side_effect = [
                    answer(1, {"protocolVersion":"2025-11-25"}), Response(b"", status=202),
                    answer(2, {"tools":[tool(SEARCH, text=TEXT, **RANGE), tool(READ, id=INT)]}),
                    answer(3, structured(rows)), large, answer(5, content("Билет"))]
                result = run(None, max_bodies=2)
                self.assertEqual([m["text"] for m in result["messages"]], ["", "Билет"])
                self.assertEqual(result["coverage"]["read_errors"], 1)
                self.assertTrue(result["coverage"]["partial"])
                self.assertFalse(result["coverage"]["reading_stopped"])

    def test_deadline_limits_the_last_socket_read(self):
        response = Response(b'{}')
        sock = Mock()
        with patch('mail_lens.yandex.time.monotonic', return_value=29.75):
            self.assertEqual(_read_response(response, 1, sock, 30), {})
            sock.settimeout.assert_called_once_with(.25)
            with self.assertRaises(TemporaryError):
                _read_response(Response(b'{}'), 1, sock, 29)

    @patch("mail_lens.yandex.http.client.HTTPSConnection")
    def test_http_quota_timeout_and_server_failures_are_separate_from_permissions(self, connection):
        for status, expected in ((429, RateLimitError), (408, TemporaryError), (503, TemporaryError),
                                 (401, YandexError), (403, YandexError)):
            connection.reset_mock()
            connection.return_value.getresponse.return_value = Response(TOKEN.encode(), status=status)
            with self.assertRaises(YandexError) as failure:
                YandexMail(TOKEN).inspect()
            self.assertIs(type(failure.exception), expected)
            self.assertNotIn(TOKEN, str(failure.exception))
            self.assertEqual(connection.call_count, 1)

    def test_certificate_failure_keeps_private_details_out_of_the_diagnostic(self):
        transport = Mock(side_effect=ssl.SSLCertVerificationError(TOKEN))
        with self.assertRaises(CertificateError) as failure:
            YandexMail(TOKEN, transport=transport).inspect()
        self.assertIn('сертификат', str(failure.exception))
        self.assertNotIn(TOKEN, str(failure.exception))

    @patch("mail_lens.yandex.http.client.HTTPSConnection")
    def test_keepalive_reconnects_once_for_an_interrupted_read(self, connection):
        for error in (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError):
            with self.subTest(error=error):
                connection.reset_mock()
                old, new = Mock(), Mock()
                connection.side_effect = [old, new]
                init = json.dumps(rpc({"id": 1}, {"protocolVersion": "2025-11-25"})).encode()
                tools = json.dumps(rpc({"id": 2}, {"tools": [tool(FOLDERS)]})).encode()
                old.getresponse.side_effect = [Response(init, session='sample'), Response(b'', status=202), error()]
                new.getresponse.return_value = Response(tools)
                with mail_session(YandexMail(TOKEN)) as client:
                    self.assertEqual(client.inspect(), {FOLDERS: {}})
                self.assertEqual(connection.call_count, 2)
                self.assertIs(connection.call_args_list[0].kwargs['context'], connection.call_args.kwargs['context'])
                self.assertEqual(new.request.call_args.args[3]['Mcp-Session-Id'], 'sample')
                self.assertEqual(old.request.call_count, 3)
                old.close.assert_called_once()
                new.close.assert_called_once()

    @patch("mail_lens.yandex.http.client.HTTPSConnection")
    def test_closed_keepalive_cannot_repeat_a_body_read_outside_the_budget(self, connection):
        def answer(i,result):
            return Response(json.dumps(rpc({'id':i},result)).encode())
        connection.return_value.getresponse.side_effect=[
            answer(1,{'protocolVersion':'2025-11-25'}),Response(b'',status=202),
            answer(2,{'tools':[tool(SEARCH,text=TEXT,**RANGE),tool(READ,id=INT)]}),
            answer(3,structured([dict(SAMPLE,isRead=True)])),http.client.RemoteDisconnected()]
        result=run(None,max_bodies=1)
        self.assertTrue(result['coverage']['partial'])
        self.assertEqual(result['coverage']['body_requests'],1)
        self.assertEqual(connection.return_value.request.call_count,5)

    @patch("mail_lens.yandex.http.client.HTTPSConnection")
    def test_no_retry_on_new_connection(self, connection):
        connection.return_value.request.side_effect = BrokenPipeError()
        with self.assertRaises(YandexError):
            YandexMail(TOKEN).inspect()
        self.assertEqual(connection.call_count, 1)

    @patch("mail_lens.yandex.http.client.HTTPSConnection")
    def test_tls_keeps_certificate_checks_without_logging_session_keys(self, connection):
        connection.return_value.getresponse.return_value = Response(b"", status=403)
        with patch.object(os, "environ", {"SSLKEYLOGFILE": os.devnull}):
            with self.assertRaises(YandexError):
                YandexMail(TOKEN).inspect()
        context = connection.call_args.kwargs["context"]
        self.assertIsNone(getattr(context, "keylog_filename", None))
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        with patch.object(os, "environ", {}):
            default = ssl.create_default_context()
        for attr in ("verify_flags", "minimum_version", "maximum_version", "options"):
            self.assertEqual(getattr(context, attr), getattr(default, attr), attr)
        # У Python без собственных корневых сертификатов Mail Lens
        # дополнительно загружает доступный системный набор.
        if default.cert_store_stats()['x509_ca']:
            self.assertEqual(context.cert_store_stats(), default.cert_store_stats())
        self.assertEqual(context.get_ciphers(), default.get_ciphers())

    @patch("mail_lens.yandex.http.client.HTTPSConnection")
    def test_json_and_sse_fixed_server_and_session(self, connection):
        init = json.dumps(rpc({"id": 1}, {"protocolVersion": "2025-11-25"})).encode()
        response = json.dumps(rpc({"id": 2}, {"tools": [tool(FOLDERS)]})).encode()
        sse = b': ping\r\ndata: {"method":"notifications/progress"}\r\n\r\ndata: ' + response + b"\r\n\r\n"
        connection.return_value.getresponse.side_effect = [
            Response(init, session="testsid"), Response(b"", status=202),
            Response(sse, mime="text/event-stream; charset=utf-8")]
        self.assertEqual(YandexMail(TOKEN).inspect(), {FOLDERS: {}})
        for call in connection.call_args_list:
            self.assertEqual(call.args[0], "mcp.360.yandex.net")
            self.assertLessEqual(call.kwargs["timeout"], 30)
        calls = connection.return_value.request.call_args_list
        self.assertEqual(len(calls), 3)
        for call in calls:
            self.assertEqual(call.args[:2], ("POST", "/v1/mail/mcp"))
            self.assertNotIn(TOKEN.encode(), call.args[2])
        self.assertEqual(calls[-1].args[3]["Mcp-Session-Id"], "testsid")

    @patch("mail_lens.yandex.http.client.HTTPSConnection")
    def test_redirect_oversized_errors_and_mismatched_response_rejected(self, connection):
        for bad in [Response(TOKEN.encode(), status=n) for n in (301, 302, 307, 401, 403, 429, 502)] + [
                Response(b" " * (_MAX_RESPONSE + 1)), Response(b'{"jsonrpc":"2.0","id":9,"result":{}}'),
                Response(b"not-json"), Response(b"data: {}\n\n", mime="text/event-stream"),
                Response(b"{}", session="invalid\r\nvalue")]:
            connection.reset_mock()
            connection.return_value.getresponse.return_value = bad
            with self.assertRaises(YandexError) as failure:
                YandexMail(TOKEN).inspect()
            self.assertEqual(connection.call_count, 1)
            self.assertNotIn(TOKEN, str(failure.exception))
