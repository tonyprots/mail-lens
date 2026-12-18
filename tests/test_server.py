"""Одноразовый сервер на 127.0.0.1. Все письма, токены и ответы клиента вымышлены."""

from __future__ import annotations

import base64
import http.client
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch
from urllib.parse import unquote, urlsplit

from mail_lens import server
from mail_lens.yandex import YandexError


_TOKEN = "test-token-for-loopback-only"
_PRIVATE = "synthetic-private-value"
_ROW = dict(id="synthetic-source-id", sender="box@example.invalid", date="2026-01-03",
            subject="Скидка на выходных", text=_PRIVATE)
_MEDICAL = dict(id="synthetic-medical-id", sender="lab@clinic.example", date="2026-01-04",
                subject="Результаты анализов", text=_PRIVATE)
_SPEC = dict(mode="general", token=_TOKEN, start="2026-01-01", end="2026-01-31",
             queries=["билет"], limit=10, bodies=2)


def upload(kind, raw):
    return {"kind": kind, "data": base64.b64encode(raw).decode()}


class FakeMail:
    """События дают тесту контроль над моментом завершения фонового запроса."""

    def __init__(self):
        self.opened = 0
        self.folders_requested = 0
        self.args = None
        self.error = None
        self.entered = threading.Event()
        self.release = threading.Event()
        self.release.set()
        self.finished = threading.Event()
        self.cancelled = threading.Event()

    def __call__(self, token):
        if token != _TOKEN:
            raise YandexError("Тестовый токен не подошёл.")
        self.opened += 1
        return self

    def inspect(self):
        if self.error:
            raise self.error
        return {"mail.search_messages": {"subject_query": "string"}, "mail.list_folders": {}}

    def folders(self):
        self.folders_requested += 1
        return [{"id": "17", "name": "Путешествия"}]

    def collect(self, start, end, queries, *, max_messages, max_bodies, allow_health, folder_id, progress, pause):
        self.args = (start, end, queries, max_messages, max_bodies, allow_health, folder_id)
        try:
            pause(0)
            progress({"examined": 1})
            self.entered.set()
            if not self.release.wait(5):
                raise TimeoutError("Не получен сигнал от теста.")
            if self.error:
                raise self.error
            progress({"examined": 2})
            return {"messages": [_ROW.copy(), _MEDICAL.copy()], "coverage": {"examined": 2}}
        except server.Stopped:
            self.cancelled.set()
            raise
        finally:
            self.finished.set()


class Loopback(unittest.TestCase):
    app_class = server.App

    def setUp(self):
        self.fake = FakeMail()
        self.app = self.app_class(api=self.fake)
        self.thread = threading.Thread(target=self.app.serve_forever,
                                       kwargs={"poll_interval": .01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        with self.app.lock:
            self.app._forget()
        self.fake.release.set()
        if self.thread.is_alive():
            self.app.shutdown()
        self.thread.join(3)
        self.app.server_close()
        self.assertFalse(self.thread.is_alive())
        if self.fake.entered.is_set():
            self.assertTrue(self.fake.finished.wait(2))

    def request(self, path, body=None, *, method="POST", changes=None, extra=()):
        raw = body if isinstance(body, bytes) else json.dumps(body if body is not None else {}).encode()
        headers = {"Host": self.app.origin[7:]}
        if method == "POST":
            headers.update({"Origin": self.app.origin, "X-Lens": self.app.secret,
                            "Content-Type": "application/json", "Content-Length": str(len(raw))})
        headers.update(changes or {})
        client = http.client.HTTPConnection("127.0.0.1", self.app.server_port, timeout=4)
        try:
            client.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            for key, value in [*headers.items(), *extra]:
                if value is not None:
                    client.putheader(key, value)
            client.endheaders(raw if method == "POST" else None)
            with client.getresponse() as response:
                data = response.read()
                result = response.status, response.headers, data
        finally:
            client.close()
        for private in (_TOKEN, self.app.secret, _PRIVATE, _ROW["id"], _MEDICAL["id"]):
            self.assertNotIn(private.encode(), data)
            self.assertNotIn(private, str(result[1]))
        self.assertNotIn("Access-Control-Allow-Origin", result[1])
        return result

    def api(self, name, body=None, expected=200):
        status, headers, raw = self.request("/api/" + name, body)
        self.assertEqual(status, expected)
        self.assertEqual(headers.get_content_type(), "application/json")
        self.assertIn("no-store", headers["Cache-Control"])
        return json.loads(raw)

    def begin(self, **changes):
        return self.api("start", {**_SPEC, **changes})["job"]

    def wait_done(self, job):
        deadline = time.monotonic() + 3
        while self.app.job and self.app.job.status["state"] == "running":
            if time.monotonic() >= deadline:
                self.fail("Задание не завершилось за 3 секунды.")
            time.sleep(.005)
        self.assertIsNotNone(self.app.job)
        self.assertEqual(self.app.job.id, job)

    def finish(self, job):
        self.wait_done(job)
        return self.api("status", {"job": job})


class TestYearWindow(unittest.TestCase):
    request = Loopback.request

    def test_only_the_first_authenticated_request_gets_the_year(self):
        delivered = threading.Event()
        data = {'asof':'2028-04-04','coverage':{'year_preview':True}}
        with server._YearWindow(data, delivered.set) as self.app:
            worker = threading.Thread(target=self.app.serve_forever,args=(.01,),daemon=True)
            worker.start()
            try:
                status, headers, raw = self.request('/',method='GET')
                self.assertEqual(status,200)
                self.assertIn(b'data-year-preview',raw)
                self.assertNotIn(b'2028-04-04',raw)
                self.assertIn('no-store',headers['Cache-Control'])
                for headers in [{'X-Lens':None},{'X-Lens':'other'},{'Origin':'https://example.invalid'}]:
                    self.assertEqual(self.request('/api/open',changes=headers)[0],403)
                for name in ('start','cancel','status','import','resume','demo'):
                    self.assertEqual(self.request('/api/'+name)[0],403)
                self.assertFalse(delivered.is_set())
                with ThreadPoolExecutor(max_workers=2) as pool:
                    responses=list(pool.map(self.request,['/api/open']*2))
                self.assertEqual(sorted(status for status,_,_ in responses),[200,400])
                for status,headers,raw in responses:
                    if status==200:
                        self.assertEqual(json.loads(raw),{'report':data})
                        self.assertIn('no-store',headers['Cache-Control'])
                    else:
                        self.assertNotIn(b'2028-04-04',raw)
                self.assertTrue(delivered.wait(1))
                self.assertIsNone(self.app.report)
            finally:
                self.app.shutdown()
                worker.join()

    def test_unopened_preview_expires_and_cannot_start_a_mail_session(self):
        ready = Mock()
        with server._YearWindow({},ready) as self.app:
            self.app.deadline = 0
            self.assertFalse(self.app.authorized('/api/open',self.app.secret.encode()))
            ready.assert_not_called()
        with patch.object(server.webbrowser,'open',return_value=False), redirect_stdout(io.StringIO()) as out:
            with server.year_window({},ready):
                pass
        self.assertEqual(out.getvalue(),'')
        ready.assert_not_called()

    def test_collection_does_not_wait_for_browser_exit(self):
        started = threading.Event()
        closed = threading.Event()
        finished = threading.Event()
        def open_window(address):
            started.set()
            closed.wait(4)
            finished.set()
            return True
        try:
            with patch.object(server.webbrowser,'open',side_effect=open_window):
                with server.year_window({},Mock()):
                    self.assertTrue(started.wait(1))
                    self.assertFalse(finished.is_set())
                self.assertFalse(finished.is_set())
        finally:
            closed.set()
            self.assertTrue(finished.wait(1))


class TestConnect(Loopback):
    @staticmethod
    def app_class(*, api):
        return server._Prompt(120, api=api)

    def test_scope_keeps_unlimited_headers_and_explicit_limit_distinct(self):
        for count in (None, 0, 7000):
            self.app.texts = count
            status, _, info = self.request('/connect', {'open': True})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(info)['texts'], count)
        self.assertEqual(self.fake.opened, 0)

    def test_only_the_local_connection_form_is_available(self):
        status, headers, data = self.request('/', method='GET')
        self.assertEqual(status, 200)
        self.assertIn(b'type="password"', data)
        self.assertEqual(data.count(b'<input '), 1)
        self.assertIn(b'autocomplete="off"', data)
        self.assertNotIn(b'type="file"', data)
        self.assertNotIn(b'<select', data)
        self.assertIn('Как получить токен'.encode(), data)
        self.assertIn('Собрать обзор'.encode(), data)
        self.assertIn(b'https://yandex.ru/dev/yandex-360/mcp/ru/mail#connect', data)
        self.assertIn('no-store', headers['Cache-Control'])
        self.assertIn("connect-src 'self'", headers['Content-Security-Policy'])
        for name in ('style.css', 'connect.css', 'boot.mjs', 'connect.mjs'):
            self.assertEqual(self.request('/'+name, method='GET')[0], 200)
        self.assertEqual(self.request('/app.mjs', method='GET')[0], 404)
        self.assertEqual(self.request('/api/start', _SPEC)[0], 403)
        status, _, info = self.request('/connect', {'open': True})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(info)['texts'], 120)
        self.assertFalse(self.app.ready.is_set())
        self.assertEqual(self.fake.opened, 0)

    def test_clicking_twice_accepts_at_most_one_token(self):
        def submit(_):
            return self.request('/connect', {'token': _TOKEN})[0]
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(submit, [0, 1]))
        self.assertEqual(statuses[0], 200)
        self.assertIn(statuses[1], (400, 403))
        self.assertEqual(self.fake.opened, 1)
        self.assertIs(self.app.connection, self.fake)
        self.assertEqual(self.request('/connect', {'open': True})[0], 403)

    def test_cancel_rejects_late_submit_and_no_other_site_can_approve(self):
        accepted = {'token': _TOKEN}
        for changes in ({'Host': 'localhost'}, {'Origin': 'https://example.invalid'}, {'X-Lens': None}):
            self.assertEqual(self.request('/connect', accepted, changes=changes)[0], 403)
        self.assertEqual(self.request('/connect', {'token': 'OAuth '+_TOKEN})[0], 400)
        self.assertEqual(self.request('/connect', {'cancel': True})[0], 200)
        self.assertEqual(self.request('/connect', accepted)[0], 403)
        self.assertTrue(self.app.ready.is_set())
        self.assertIsNone(self.app.connection)
        self.assertEqual(self.fake.opened, 0)

    def test_expired_prompt_late_submit_is_rejected(self):
        self.app.deadline = 0
        self.assertEqual(self.request('/connect', {'token': _TOKEN})[0], 403)
        self.assertIsNone(self.app.connection)

    def test_session_url_and_errors_remain_private_and_listener_stops(self):
        for opened in (False, True):
            output = io.StringIO()
            with patch.object(server.webbrowser, 'open', return_value=opened) as browser, \
                    patch.object(server, '_PROMPT_TTL', 0), self.assertRaises(SystemExit) as failure, \
                    redirect_stderr(output), redirect_stdout(output):
                server.prompt_connection(0)
            browser.assert_called_once()
            message = output.getvalue()+str(failure.exception)
            self.assertNotIn(browser.call_args.args[0], message)
            self.assertNotIn('127.0.0.1', message)
            self.assertNotIn(_TOKEN, message)


class TestAccess(Loopback):
    def test_reload_code_is_short_lived_and_not_an_api_key(self):
        calls=[]
        self.app.initial={'mode':'general'}
        self.app.restore=lambda: calls.append(1) or {'mode':'general'}
        self.assertTrue(self.api('open')['restore'])
        first=self.app.secret
        code='a'*64
        state={'current':'wrapped','story':{'id':'stamp','format':0}}
        self.api('pause',{'code':code,'state':state})
        self.assertEqual(self.request('/api/open',changes={'X-Lens':first})[0],403)
        auth={'X-Lens':code}
        self.assertEqual(self.request('/api/ping',changes=auth)[0],403)
        self.assertEqual(self.request('/api/resume',{'next':'b'*64},changes={**auth,'Origin':'https://example.org'})[0],403)
        self.assertEqual(self.request('/api/resume',{'next':'b'*64},changes={'X-Lens':'c'*64})[0],403)
        self.assertFalse(calls)
        status,_,raw=self.request('/api/resume',{'next':'b'*64},changes=auth)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)['state'],state)
        self.assertIsNone(self.app.handoff)
        self.assertEqual(self.request('/api/resume',{'next':'d'*64},changes=auth)[0],403)
        self.assertEqual(self.request('/api/ping',changes={'X-Lens':'b'*64})[0],200)
        self.assertEqual(calls,[1])

    def test_reload_expiry_discards_view_without_loading_snapshot(self):
        self.app.initial={'mode':'general'}
        self.app.restore=lambda: self.fail('Запрос с истёкшим кодом')
        self.api('open')
        self.api('pause',{'code':'e'*64,'state':{}})
        with self.app.lock:
            self.app.handoff=(time.monotonic()-1,*self.app.handoff[1:])
        self.assertEqual(self.request('/api/resume',{'next':'d'*64},changes={'X-Lens':'e'*64})[0],403)
        self.app.service_actions()
        self.assertIsNone(self.app.handoff)

    def test_no_handoff_for_one_time_report(self):
        self.app.initial={'mode':'general'}
        self.assertNotIn('restore',self.api('open'))
        self.api('pause',{'code':'e'*64,'state':{}},400)
        self.assertIsNone(self.app.handoff)

    def test_library_needs_explicit_request_and_active_session(self):
        calls=[]
        path='/api/library'
        self.assertEqual(self.request(path,{'open':True})[0],400)
        self.app.initial={'mode':'general'}
        self.app.library=lambda: calls.append(1) or {'mode':'health','documents':[]}
        initial=json.loads(self.request('/api/open')[2])
        self.assertEqual(initial,{'report':{'mode':'general'},'hasLibrary':True})
        self.assertFalse(calls)
        self.assertEqual(self.request(path,method='GET')[0],404)
        self.assertEqual(self.request(path,{'open':True},changes={'X-Lens':'other'})[0],403)
        self.assertEqual(self.request(path,{'open':1})[0],400)
        self.assertFalse(calls)
        status,headers,data=self.request(path,{'open':True})
        self.assertEqual(status,200)
        self.assertIn('no-store',headers['Cache-Control'])
        self.assertEqual(json.loads(data)['mode'],'health')
        self.assertEqual(calls,[1])

    def test_only_loopback_and_listed_static_files_with_private_headers(self):
        self.assertEqual(self.app.server_address[0], "127.0.0.1")
        self.assertEqual(self.app.origin, f"http://127.0.0.1:{self.app.server_port}")
        status, headers, data = self.request("/kazan.svg", method="GET")
        self.assertEqual(status, 200)
        self.assertIn(b"<svg", data)
        self.assertEqual(headers.get_content_type(), "image/svg+xml")
        self.assertEqual(int(headers["Content-Length"]), len(data))
        self.assertIn("no-store", headers["Cache-Control"])
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertEqual(headers["Cross-Origin-Resource-Policy"], "same-origin")
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        for rule in ("default-src 'none'", "frame-ancestors 'none'", "connect-src 'self'"):
            self.assertIn(rule, headers["Content-Security-Policy"])
        for path in ("/api/check", "/kazan.svg?other", "/server.py", "/unknown.svg", "/static/kazan.svg"):
            with self.subTest(path=path):
                self.assertEqual(self.request(path, method="GET")[0], 404)
        self.assertEqual(self.request("/kazan.svg", method="GET", changes={"Host": "localhost"})[0], 403)
        self.assertIn(self.request("/api/start", method="OPTIONS")[0], (403, 404, 405, 501))
        self.assertEqual(self.fake.opened, 0)

    def test_exact_host_origin_and_session_key_required_once(self):
        for name, value in [("Host", "localhost"), ("Origin", "null"),
                            ("Origin", "https://example.invalid"), ("X-Lens", "invalid")]:
            for changes, extra in (({name: value}, ()), ({name: None}, ()), ({}, ((name, value),))):
                with self.subTest(name=name, duplicate=bool(extra), missing=name in changes and not changes[name]):
                    response = self.request("/api/check", {"token": _TOKEN}, changes=changes, extra=extra)
                    self.assertEqual(response[0], 403)
        self.assertEqual(self.fake.opened, 0)

    def test_json_length_and_encoding_checked_before_action(self):
        for changes, expected in (({"Content-Type": "text/plain"}, 415),
                                  ({"Content-Type": None}, 415),
                                  ({"Transfer-Encoding": "chunked"}, 415),
                                  ({"Content-Length": str(server._LIMIT + 1)}, 413),
                                  ({"Content-Length": "-1"}, 413),
                                  ({"Content-Length": "abc"}, 400)):
            with self.subTest(changes=changes):
                status = self.request("/api/check", {"token": _TOKEN}, changes=changes)[0]
                self.assertEqual(status, expected)
        for length in (None, "0"):
            status = self.request("/api/check", changes={"Content-Length": length})[0]
            self.assertIn(status, (400, 411, 413))
        status = self.request("/api/check", {"token": _TOKEN}, extra=(("Content-Length", "1"),))[0]
        self.assertIn(status, (400, 411, 413))
        for raw in (b"[]", b"false", b"{", b"\xff"):
            self.assertEqual(self.request("/api/check", raw)[0], 400)
        self.assertIn(self.request("/api/unknown", {})[0], (400, 404))
        self.assertEqual(self.fake.opened, 0)

    def test_check_discloses_names_only_and_folders_on_explicit_request(self):
        for token in ("", " ", None, 42):
            self.assertIn("error", self.api("check", {"token": token}, 400))
        result = self.api("check", {"token": "  " + _TOKEN + "  "})
        self.assertEqual(set(result["names"]), {"mail.search_messages", "mail.list_folders"})
        self.assertEqual(result["folders"], [])
        self.api("check", {"token": _TOKEN, "folders": "true"})
        self.assertEqual(self.fake.folders_requested, 0)
        self.assertEqual(self.api("check", {"token": _TOKEN, "folders": True})["folders"],
                         [{"id": "17", "name": "Путешествия"}])
        self.assertEqual(self.fake.folders_requested, 1)
        self.assertIsNone(self.fake.args)

    def test_no_secret_echo_or_request_logs_on_failure(self):
        output = io.StringIO()
        with redirect_stderr(output), redirect_stdout(output):
            self.fake.error = RuntimeError(_TOKEN + _PRIVATE)
            self.assertIn("error", self.api("check", {"token": _TOKEN}, 400))
            self.assertEqual(self.request("/" + _PRIVATE, method="GET")[0], 404)
            self.assertEqual(self.request("/api/check", (_TOKEN + "{").encode())[0], 400)
        for private in (_TOKEN, _PRIVATE, self.app.secret):
            self.assertNotIn(private, output.getvalue())


class TestJobs(Loopback):
    def resume(self, job):
        old=self.app.secret
        code=server.secrets.token_hex(32)
        next_key=server.secrets.token_hex(32)
        self.api('pause',dict(code=code,job=job,state={'current':'year'}))
        self.assertEqual(self.request('/api/status',{'job':job},changes={'X-Lens':old})[0],403)
        auth={'X-Lens':code}
        self.assertEqual(self.request('/api/status',{'job':job},changes=auth)[0],403)
        status,_,data=self.request('/api/resume',{'next':next_key},changes=auth)
        self.assertEqual(status,200)
        self.assertEqual(self.request('/api/resume',{'next':next_key},changes=auth)[0],403)
        self.assertEqual(self.request('/api/recover',changes=auth)[0],403)
        self.assertEqual(self.request('/api/recover',changes={'X-Lens':old})[0],403)
        self.assertEqual(self.api('recover'),json.loads(data))
        return json.loads(data)

    def test_reload_and_lost_replies_do_not_repeat_mail_requests(self):
        self.fake.release.clear()
        ticket=server.secrets.token_hex(32)
        job=self.begin(ticket=ticket)
        self.assertEqual(job,ticket)
        self.assertTrue(self.fake.entered.wait(2))
        self.assertEqual(self.begin(ticket=ticket),job)
        with self.app.lock:self.app.job.last-=91
        self.app.service_actions()
        self.assertEqual(self.resume(job),{'job':job})
        self.assertEqual(self.api('status',{'job':job})['state'],'running')
        self.fake.release.set()
        result=self.finish(job)
        self.assertEqual(result['state'],'done')
        with self.app.lock:self.app.job.last-=91
        self.assertEqual(self.api('status',{'job':job}),result)
        self.api('ack',{'job':'different','keep':True})
        self.assertEqual(self.api('status',{'job':job}),result)
        for _ in range(2):self.api('ack',{'job':job,'keep':True})
        self.assertIsNone(self.app.job)
        self.assertEqual(self.api('open'),{})
        self.assertIn('error',self.api('status',{'job':job},400))
        self.assertIn('error',self.api('pause',dict(code='a'*64,job='foreign',state={}),400))
        resumed=self.resume(job)
        self.assertEqual(resumed['report'],result['report'])
        self.assertEqual(resumed['view'],job)
        self.assertEqual(self.fake.opened,1)
        with self.app.lock:
            self.app.resumed=(time.monotonic()-1,*self.app.resumed[1:])
        self.assertIn('error',self.api('recover',{},400))
        self.api('discard',{'job':job})
        self.assertIsNone(self.app.view)
        self.assertIn('error',self.api('pause',dict(code='b'*64,job=job,state={}),400))

    def test_abandoned_reload_stops_collection_and_invalidates_the_code(self):
        self.fake.release.clear()
        job=self.begin(ticket='a'*64)
        self.assertTrue(self.fake.entered.wait(2))
        self.api('pause',dict(job=job,code='b'*64,state={}))
        with self.app.lock:
            self.app.handoff=(time.monotonic()-1,*self.app.handoff[1:])
        self.app.service_actions()
        self.assertIsNone(self.app.job)
        self.assertIsNone(self.app.handoff)
        self.fake.release.set()
        self.assertTrue(self.fake.cancelled.wait(2))
        self.assertEqual(self.request('/api/resume',{'next':'c'*64},changes={'X-Lens':'b'*64})[0],403)

    def test_cancel_before_start_and_after_delivery_prevents_late_retries(self):
        first='a'*64
        self.api('cancel',{'job':first})
        self.assertIn('error',self.api('start',dict(_SPEC,ticket=first),400))
        job=self.begin(ticket='b'*64)
        self.finish(job)
        self.api('ack',{'job':job,'keep':True})
        self.api('cancel',{'job':first})
        self.assertIsNotNone(self.app.view)
        self.api('cancel',{'job':job})
        self.assertIsNone(self.app.view)
        self.assertIn('error',self.api('start',dict(_SPEC,ticket=job),400))
        self.assertEqual(self.fake.opened,1)

    def test_expired_or_replaced_view_cannot_be_restored(self):
        for i in range(2):
            job=self.begin(ticket=server.secrets.token_hex(32))
            self.finish(job)
            self.api('ack',{'job':job,'keep':True})
            if i:
                self.finish(self.begin())
            else:
                with self.app.lock:self.app.view.last-=server._VIEW_TTL+1
            self.assertIn('error',self.api('pause',dict(code='b'*64,job=job,state={}),400))
            self.assertIsNone(self.app.view)

    def test_health_never_allows_replay_even_with_a_ticket(self):
        job=self.begin(mode='health',ticket='a'*64)
        self.assertNotEqual(job,'a'*64)
        self.assertIn('error',self.api('pause',dict(code='b'*64,job=job,state={}),400))
        self.assertEqual(self.finish(job)['state'],'done')
        self.api('ack',{'job':job,'keep':True})
        self.assertIsNone(self.app.view)
        self.assertIn('error',self.api('status',{'job':job},400))

    def test_whole_history_is_the_only_scope_that_accepts_explicit_null(self):
        history = dict(mode='general', token=_TOKEN, history=True)
        with patch.object(server, 'scan', return_value={}) as scan:
            for count in (None, 0, 7000):
                job = self.api('start', dict(history, bodies=count))['job']
                self.assertEqual(self.finish(job)['state'], 'done')
                self.assertEqual(scan.call_args.kwargs['max_bodies'], count)
            self.assertEqual(scan.call_count, 3)
            scan.reset_mock()
            for spec in (history, dict(history, bodies=-1), dict(history, bodies=True),
                         dict(history, bodies=None, mode='health'), dict(history, bodies=None, folder='17'),
                         dict(_SPEC, bodies=None), dict(_SPEC, bodies=None, mode='health'),
                         dict(_SPEC, bodies=11), dict(_SPEC, bodies=True)):
                job = self.api('start', spec)['job']
                self.assertEqual(self.finish(job)['state'], 'error')
            scan.assert_not_called()
            self.assertEqual(self.fake.opened, 3)
            self.assertIsNone(self.fake.args)

    def test_focused_scope_accepts_more_than_500_with_an_explicit_message_limit(self):
        job = self.begin(limit=900, bodies=801)
        self.assertEqual(self.finish(job)['state'], 'done')
        self.assertEqual(self.fake.args[3:5], (900, 801))

    def test_running_status_busy_then_single_delivery(self):
        self.fake.release.clear()
        job = self.begin()
        self.assertTrue(self.fake.entered.wait(2))
        self.assertNotEqual(job, self.app.secret)
        self.assertIn("error", self.api("status", {"job": "wrong"}, 400))
        status = self.api("status", {"job": job})
        self.assertEqual(status["state"], "running")
        self.assertEqual(status["coverage"]["examined"], 1)
        self.assertIn("error", self.api("start", _SPEC, 400))
        self.assertEqual(self.fake.opened, 1)
        self.fake.release.set()
        result = self.finish(job)
        self.assertEqual(result["state"], "done")
        report = result["report"]
        self.assertEqual(report["mode"], "general")
        self.assertEqual(report["period"], [_SPEC["start"], _SPEC["end"]])
        self.assertEqual(report["coverage"]["selected"], 1)
        self.assertEqual(report["coverage"]["examined"], 2)
        self.assertFalse(report["documents"])
        self.assertEqual(self.fake.args, (_SPEC["start"], _SPEC["end"], ["билет"], 10, 2, False, None))
        self.assertIsNone(self.app.job)
        self.assertIn("error", self.api("status", {"job": job}, 400))
        self.assertNotEqual(self.begin(), job)

    def test_medical_folder_never_includes_general_report(self):
        job = self.begin(mode="health", folder="17", queries=[], bodies=0)
        result = self.finish(job)
        self.assertEqual(self.fake.args, (_SPEC["start"], _SPEC["end"], [], 10, 0, True, "17"))
        self.assertEqual(result["state"], "done")
        report = result["report"]
        self.assertEqual(report["mode"], "health")
        self.assertEqual(len(report["documents"]), 1)
        self.assertEqual(report["coverage"]["selected"], 1)
        for group in ("events", "trips", "lists", "operations", "subscriptions"):
            self.assertFalse(report[group])
        self.assertNotIn(_MEDICAL["subject"], str(report))

    def test_concurrent_collection_of_completed_report_is_atomic(self):
        job = self.begin()
        self.wait_done(job)
        ready = threading.Barrier(2, timeout=3)

        def fetch():
            ready.wait()
            status, _, data = self.request("/api/status", {"job": job})
            return status, json.loads(data)

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = [pool.submit(fetch) for _ in range(2)]
            results = [r.result(timeout=5) for r in responses]
        self.assertEqual(sorted(status for status, _ in results), [200, 400])
        self.assertEqual(sum("report" in result for _, result in results), 1)
        self.assertIsNone(self.app.job)

    def test_cancel_invalidates_job_before_inflight_response(self):
        self.fake.release.clear()
        job = self.begin()
        self.assertTrue(self.fake.entered.wait(2))
        self.assertEqual(self.api("cancel")["state"], "stopped")
        self.assertIsNone(self.app.job)
        self.assertIn("error", self.api("status", {"job": job}, 400))
        self.fake.release.set()
        self.assertTrue(self.fake.cancelled.wait(2))
        self.assertEqual(self.api("cancel")["state"], "stopped")
        self.assertIn("error", self.api("status", {"job": job}, 400))

    def test_expired_running_job_is_forgotten_by_periodic_cleanup(self):
        self.fake.release.clear()
        job = self.begin()
        self.assertTrue(self.fake.entered.wait(2))
        with self.app.lock:
            self.app.job.last = time.monotonic() - 91
        self.app.service_actions()
        self.assertIsNone(self.app.job)
        self.fake.release.set()
        self.assertTrue(self.fake.cancelled.wait(2))
        self.assertIn("error", self.api("status", {"job": job}, 400))

    def test_expired_report_not_revived_before_cleanup(self):
        job = self.begin()
        self.wait_done(job)
        with patch.object(self.app, "service_actions", return_value=None):
            with self.app.lock:
                self.app.job.last = time.monotonic() - 91
            self.assertIn("error", self.api("status", {"job": job}, 400))
            self.assertIsNone(self.app.job)

    def test_error_result_is_safe_and_one_time(self):
        for exc in (RuntimeError(_PRIVATE + _TOKEN), YandexError("Почта отклонила запрос.")):
            self.fake.error = exc
            job = self.begin()
            result = self.finish(job)
            self.assertEqual(result["state"], "error")
            self.assertTrue(result["message"])
            self.assertNotIn("report", result)
            self.assertIn("error", self.api("status", {"job": job}, 400))
        for fields in ({"mode": "bad"}, {"token": ""}):
            self.assertEqual(self.finish(self.begin(**fields))["state"], "error")

    def test_close_cancels_active_collection_and_stops_listening(self):
        self.fake.release.clear()
        self.begin()
        self.assertTrue(self.fake.entered.wait(2))
        self.assertTrue(self.api("close")["closed"])
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())
        self.assertIsNone(self.app.job)
        self.fake.release.set()
        self.assertTrue(self.fake.cancelled.wait(2))

    def test_idle_terminates_without_waiting_real_minutes(self):
        with self.app.lock:
            self.app.last = time.monotonic() - server._IDLE - 1
        self.app.service_actions()
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())


class TestFiles(Loopback):
    def test_bad_dates_are_counted_without_losing_the_rest_of_the_batch(self):
        head = b'From: notice@example.invalid\nSubject: News\n'
        good = head + b'Date: Wed, 4 Mar 2026 10:00:00 +0300\n\nHello\n'
        bad = head + b'Date: invalid\n\nSkipped\n'
        missing = head + b'\nSkipped\n'
        separator = b'From notice@example.invalid Wed Mar  4 10:00:00 2026\n'
        items = [missing, good, bad]
        for files in ([upload('eml', part) for part in items],
                      [upload('mbox', b''.join(separator + part for part in items))]):
            data = self.api('import', {'mode':'general', 'files':files})
            stats = data['coverage']
            self.assertEqual((stats['selected'], stats['invalid'], stats['partial']), (1, 2, True))
        invalid = [upload('eml', part) for part in (missing, bad)]
        self.assertIn('error', self.api('import', {'mode':'general', 'files':invalid}, 400))

    def test_multi_format_import_and_separate_medical_view(self):
        eml = (b"From: mail@example.invalid\r\nSubject: News\r\nMessage-ID: <a@example.invalid>\r\n"
               b"Date: Sat, 03 Jan 2026 10:00:00 +0300\r\n\r\n" + _PRIVATE.encode() + b"\r\n")
        mbox = b"From mail@example.invalid Sat Jan  3 10:00:00 2026\n" + eml
        files = [upload("json", json.dumps({"messages": [_ROW, _MEDICAL]}).encode()),
                 upload("eml", eml), upload("mbox", mbox)]
        general = self.api("import", {"mode": "general", "files": files})
        self.assertEqual(general["coverage"]["selected"], 2)
        self.assertEqual(general["coverage"]["repeated"], 1)
        self.assertFalse(general["documents"])
        medical = self.api("import", {"mode": "health", "files": files})
        self.assertEqual(medical["coverage"]["selected"], 1)
        self.assertEqual(len(medical["documents"]), 1)
        self.assertFalse(medical["lists"])
        self.assertEqual(self.fake.opened, 0)
        self.assertIsNone(self.app.job)

    def test_reject_invalid_files_and_aggregate_import_over_budget(self):
        valid = upload("json", json.dumps([_ROW]).encode())
        too_many = upload("json", json.dumps([{}] * 2501).encode())
        for files in ([], [valid] * 101, [too_many] * 2, [{"kind": "json", "data": "!#"}],
                      [upload("json", b"{")], [upload("zip", b"no")], [valid, {}]):
            self.assertIn("error", self.api("import", {"mode": "general", "files": files}, 400))
        self.assertIn("error", self.api("import", {"mode": "bad", "files": [valid]}, 400))
        self.assertEqual(self.fake.opened, 0)

    def test_demo_can_run_without_credentials(self):
        general = self.api("demo", {"mode": "general"})
        medical = self.api("demo", {"mode": "health"})
        self.assertTrue(general["events"])
        self.assertFalse(general["documents"])
        self.assertTrue(medical["documents"])
        self.assertFalse(medical["events"])
        self.assertIn("error", self.api("demo", {}, 400))
        self.assertEqual(self.fake.opened, 0)


class TestStartup(unittest.TestCase):
    def test_cancellation_during_initialization_prevents_the_next_request(self):
        for options in (dict(_SPEC),dict(mode='general',token=_TOKEN,history=True,bodies=None)):
            job=server.Job()
            calls=[]
            def transport(payload,headers):
                calls.append(payload['method'])
                job.stop.set()
                return {'jsonrpc':'2.0','id':payload['id'],'result':{'protocolVersion':'2025-06-18'}}
            job.run(options,lambda token:server.YandexMail(token,transport=transport))
            self.assertEqual(job.status['state'],'stopped')
            self.assertEqual(calls,['initialize'])

    def test_wait_stops_on_cancellation(self):
        job = server.Job()
        job.stop.set()
        with self.assertRaises(server.Stopped):
            job.pause(.65)

    @unittest.skipUnless(os.name == 'posix', 'Проверка прав Unix')
    @patch.object(server.sys, 'platform', 'linux')
    def test_private_launch_file_on_linux_expires_after_open_or_timeout(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(Path, 'home', return_value=Path(home)))
        for opened in (True, False):
            app = Mock(origin='http://127.0.0.1:12345', secret='sample-name', last=0)
            app.lock, app.job, app.handoff = threading.Lock(), None, None
            with server._browser_address(app) as uri:
                self.assertEqual(urlsplit(uri).scheme, 'file')
                self.assertNotIn(app.secret, uri)
                path = Path(unquote(urlsplit(uri).path))
                self.assertEqual(path.parent.parent, Path(home))
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
                self.assertIn(app.origin+'/#'+app.secret, path.read_text())
                app.last = app.launch[0] + (1 if opened else -1)
                with patch.object(server.time, 'monotonic', return_value=app.launch[0]+(1 if opened else 91)):
                    server.App.service_actions(app)
                self.assertFalse(path.exists())

    @patch.object(server.sys, 'platform', 'darwin')
    def test_browser_url_uses_fragment_and_stdout_has_no_secret(self):
        urls = []
        output = io.StringIO()
        with patch.object(server.App, "serve_forever", return_value=None), redirect_stdout(output):
            server.start(open_browser=lambda url: urls.append(url) or True)
        url = urlsplit(urls[0])
        self.assertEqual(url.hostname, "127.0.0.1")
        self.assertEqual(url.path, "/")
        self.assertFalse(url.query)
        self.assertTrue(url.fragment)
        self.assertNotIn(url.fragment, output.getvalue())

    @patch.object(server.sys, 'platform', 'darwin')
    def test_no_terminal_start_failure_does_not_log_private_url(self):
        urls = []
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as failure:
            server.start(open_browser=lambda url: urls.append(url) or False)
        self.assertNotIn(urlsplit(urls[0]).fragment, output.getvalue() + str(failure.exception))
