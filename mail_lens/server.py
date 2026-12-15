"""Однопользовательский сервер на случайном порту IPv4 loopback."""
from __future__ import annotations

import base64
from contextlib import contextmanager
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from .engine import report
from .connection import claude_connection
from .mailbox import scan
from .intake import read_local, InputError
from .sample import demo
from .yandex import YandexMail, YandexError, mail_session

_ASSETS = {
    'everyday.mjs':'text/javascript; charset=utf-8','everyday.css':'text/css; charset=utf-8',
    **{f'{name}.{ext}':mime for name in ['journeys','billing','shows','hub','wrapped'] for ext,mime in [
        ('mjs','text/javascript; charset=utf-8'), ('css','text/css; charset=utf-8')]},
    **{f'{name}.mjs':'text/javascript; charset=utf-8' for name in ['moments','annual','stamp','scenes','art','brands','cbr','cbrdata','exchange','highlights','recording','slidepng']},
    'dashboard.mjs':'text/javascript; charset=utf-8', 'dashboard.css':'text/css; charset=utf-8',
    'sections.mjs':'text/javascript; charset=utf-8', 'sections.css':'text/css; charset=utf-8',
    'index.html': 'text/html; charset=utf-8', 'style.css': 'text/css; charset=utf-8',
    'model.mjs':'text/javascript; charset=utf-8', 'app.mjs':'text/javascript; charset=utf-8', 'vault.mjs':'text/javascript; charset=utf-8',
    'kazan.svg':'image/svg+xml', 'cinema.svg':'image/svg+xml', 'petersburg.svg':'image/svg+xml',
}
_LIMIT = 24 * 1024 * 1024
_IDLE = 30 * 60
_RESUME_TTL = 30
_CODE = re.compile(r'[a-f0-9]{64}')


class Stopped(Exception):
    pass


def _mode(req):
    if req.get('mode') not in ('general', 'health'):
        raise InputError('Выберите обычный или медицинский раздел.')
    return req.get('mode') == 'health'


def _read_files(specs):
    if not isinstance(specs,list) or not 1 <= len(specs) <= 100:
        raise InputError('За один раз можно открыть от 1 до 100 файлов.')
    entries = []
    for item in specs:
        data = base64.b64decode(item['data'], validate=True)
        entries.extend(read_local(data,item['kind']))
        if len(entries)>5000:
            raise InputError('Разделите выборку на части до 5000 писем.')
    return entries


def _prepare(req, api):
    token = req.pop('token', None)
    if not isinstance(token,str) or not token.strip():
        raise InputError('Введите токен Почты в локальном окне.')
    return api(token.strip())


class Job:
    """Результат выдаётся один раз. После остановки он недоступен даже до завершения запроса."""
    def __init__(self):
        self.id = secrets.token_hex(16)
        self.stop = threading.Event()
        self.status = {'state':'running', 'coverage':{}}
        self.last = time.monotonic()

    def update(self, coverage):
        if self.stop.is_set() or time.monotonic()-self.last > 90:
            raise Stopped()
        self.status = {'state':'running','coverage':coverage}

    def pause(self, seconds):
        if self.stop.wait(seconds):
            raise Stopped()

    def run(self, req, api, *, from_claude=False):
        try:
            medical = _mode(req)
            history = req.get('history') is True
            bodies = req.get('bodies')
            if history and (medical or any(k in req for k in ('folder','queries','start','end','limit'))):
                raise InputError('Для выбранной папки, периода или раздела здоровья укажите отдельную подборку.')
            if 'bodies' not in req or not (history and bodies is None or type(bodies) is int and bodies>=0):
                raise InputError('Укажите, сколько текстов писем разобрать.')
            if not history and (type(req.get('limit')) is not int or req['limit']<1 or bodies>req['limit']):
                raise InputError('Число текстов не должно превышать лимит писем.')
            connector = claude_connection() if from_claude else _prepare(req,api)
            with mail_session(connector):
                if history:
                    result = scan(connector, max_bodies=bodies, progress=self.update,
                                  link=True, pause=self.pause)
                    self.status = {'state': 'done', 'report': result}
                    return
                found = connector.collect(req['start'], req['end'], req['queries'],
                                          max_messages=req['limit'], max_bodies=bodies, pause=self.pause,
                                          folder_id=req.get('folder') or None, progress=self.update,
                                          allow_health=medical)
            del connector
            self.update(found['coverage'])
            result = report(found['messages'], medical=medical, coverage=found['coverage'])
            result['period'] = [req['start'], req['end']]
            from .insights import decorate
            decorate(result,found['messages'],link=True)
            self.status = {'state':'done','report':result}
        except Stopped:
            self.status = {'state':'stopped'}
        except (InputError,YandexError) as err:
            self.status = {'state':'error','message':str(err)}
        except Exception:
            self.status = {'state':'error','message':'Не удалось разобрать ответ. Прежняя сводка сохранена в окне.'}
        finally:
            req.clear()
            if self.stop.is_set():
                self.status = {'state':'stopped'}


class App(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, *, api=YandexMail, initial=None, claude_texts=None, library=None, restore=None):
        super().__init__(('127.0.0.1',0),Handler)
        self.origin = 'http://127.0.0.1:' + str(self.server_port)
        self.secret = secrets.token_urlsafe(32)
        self.job = None
        self.lock = threading.Lock()
        self.api = api
        self.initial = initial
        self.restore = restore if initial and initial.get('mode')=='general' else None
        self.handoff = None
        self.launch = None
        self.library = library
        self.claude_texts = claude_texts
        self.last = time.monotonic()

    def handle_error(self, request, client_address):
        # Стандартный обработчик может включить пользовательские поля в traceback.
        pass

    def service_actions(self):
        if self.launch:
            started, cleanup = self.launch
            if self.last >= started or time.monotonic() - started > 90:
                cleanup()
                self.launch = None
        with self.lock:
            if self.handoff and time.monotonic()>=self.handoff[0]:
                self.handoff = None
            if self.job and time.monotonic()-self.job.last>90:
                self._forget()
            if time.monotonic()-self.last>_IDLE:
                self.last = time.monotonic()
                threading.Thread(target=self.shutdown,daemon=True).start()

    def _forget(self):
        if self.job:
            self.job.stop.set()
            self.job = None

    def authorized(self, path, credential):
        with self.lock:
            if path=='/api/resume':
                return bool(self.handoff and time.monotonic()<self.handoff[0]
                            and hmac.compare_digest(credential,self.handoff[1]))
            return hmac.compare_digest(credential,self.secret.encode())

    def action(self, path, body, credential=None):
        if path=='/api/pause':
            code=body.get('code')
            state=body.get('state')
            with self.lock:
                if (not self.restore or self.initial is not None or self.job or self.handoff
                    or not isinstance(code,str) or not _CODE.fullmatch(code)
                    or not isinstance(state,dict) or not hmac.compare_digest(credential,self.secret.encode())):
                    raise InputError('Не удалось подготовить обновление вкладки.')
                self.handoff=(time.monotonic()+_RESUME_TTL,code.encode(),state)
                self.secret=secrets.token_urlsafe(32)
            return {}
        if path=='/api/resume':
            fresh=body.get('next')
            with self.lock:
                # Повторно проверяем под блокировкой при одновременных запросах.
                if (not self.handoff or time.monotonic()>=self.handoff[0] or not self.restore
                    or not hmac.compare_digest(credential,self.handoff[1])
                    or not isinstance(fresh,str) or not _CODE.fullmatch(fresh) or fresh.encode()==credential):
                    raise InputError('Код обновления недействителен.')
                state=self.handoff[2]
                self.handoff=None
                self.secret=fresh
                self.last=time.monotonic()
            result=self.restore()
            if result.get('mode')!='general':
                raise InputError('Откройте сводку заново.')
            return dict(report=result,restore=True,state=state,hasLibrary=bool(self.library))
        self.last = time.monotonic()
        if path=='/api/ping':
            return {}
        if path=='/api/library':
            if not self.library or body.get('open') is not True:
                raise InputError('Для этого ящика выберите медицинские письма отдельно.')
            return self.library()
        if path=='/api/open':
            with self.lock:
                if self.initial is not None:
                    result,self.initial=self.initial,None
                    return {'report':result,**({'hasLibrary':True} if self.library else {}),
                            **({'restore':True} if self.restore else {})}
                if self.claude_texts is not None and not self.job:
                    count,self.claude_texts=self.claude_texts,None
                    req={'mode':'general','history':True,'bodies':count}
                    self.job=Job()
                    threading.Thread(target=self.job.run,args=(req,self.api),
                                     kwargs={'from_claude':True},daemon=True).start()
                    return {'job':self.job.id}
                return {}
        if path=='/api/demo':
            medical = _mode(body)
            year = 2026
            return dict(report(demo(year,medical),today='2026-12-13',medical=medical),demo=True)
        if path=='/api/import':
            from .insights import decorate
            rows=_read_files(body['files'])
            result=report(rows,medical=_mode(body))
            return decorate(result,rows) if rows and all(isinstance(row,dict) and all(isinstance(row.get(k,''),str) for k in ('sender','subject','id','text','date')) for row in rows) else result
        if path=='/api/check':
            with mail_session(_prepare(body, self.api)) as client:
                names = list(client.inspect())
                return {'names': names, 'folders': client.folders() if body.get('folders') is True else []}
        with self.lock:
            if path=='/api/start':
                if self.job:
                    raise InputError('Предыдущий разбор ещё не завершён.')
                self.job = Job()
                threading.Thread(target=self.job.run,args=(body,self.api),daemon=True).start()
                return {'job':self.job.id}
            if path=='/api/close':
                self._forget()
                threading.Thread(target=self.shutdown,daemon=True).start()
                return {'closed':True}
            if path=='/api/cancel':
                self._forget()
                return {'state':'stopped'}
            if path=='/api/status':
                if self.job and time.monotonic()-self.job.last>90:
                    self._forget()
                if not self.job or self.job.id != body.get('job'):
                    raise InputError('Результат больше недоступен. Запустите разбор снова.')
                self.job.last=time.monotonic()
                value = self.job.status
                if value['state']!='running':
                    self.job = None
                return value
        raise InputError('Неизвестное действие.')


class Handler(BaseHTTPRequestHandler):
    server_version = 'MailLens'
    sys_version = ''
    body_limit = _LIMIT
    def setup(self):
        super().setup()
        self.connection.settimeout(12)

    def log_message(self, *args):
        pass

    def _send(self, status, data=b'', mime='text/plain; charset=utf-8'):
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store, max-age=0')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',
            "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cross-Origin-Opener-Policy','same-origin')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('X-Frame-Options','DENY')
        self.end_headers()
        if data:
            self.wfile.write(data)

    def _json(self, value, code=200):
        self._send(code,json.dumps(value,ensure_ascii=True,allow_nan=False).encode(),'application/json')

    def _host(self):
        return self.headers.get_all('Host') == [self.server.origin[7:]]

    def do_GET(self):
        if not self._host():
            return self._send(403)
        name = 'index.html' if self.path=='/' else self.path[1:]
        if name not in _ASSETS or self.path not in ('/', '/'+name):
            return self._send(404)
        self._send(200,(files('mail_lens')/'static'/name).read_bytes(),_ASSETS[name])

    def do_POST(self):
        if not self._host() or self.headers.get_all('Origin') != [self.server.origin]:
            return self._send(403)
        credential=self.headers.get('X-Lens','').encode()
        if len(self.headers.get_all('X-Lens',[])) != 1 or not self.server.authorized(self.path,credential):
            return self._send(403)
        if self.headers.get_content_type()!='application/json' or self.headers.get('Transfer-Encoding'):
            return self._send(415)
        if len(self.headers.get_all('Content-Length',[])) != 1:
            return self._send(400)
        try:
            length = int(self.headers.get('Content-Length','0'))
            limit=65536 if self.path in ('/api/pause','/api/resume') else self.body_limit
            if not 0<length<=limit:
                return self._send(413)
            data = json.loads(self.rfile.read(length))
            if not isinstance(data,dict):
                return self._send(400)
            response = self.server.action(self.path,data,credential)
            self._json(response)
        except (InputError,YandexError) as err:
            self._json({'error':str(err)},400)
        except Exception:
            self._json({'error':'Не удалось обработать данные. Проверьте формат и ограничения размера.'},400)


@contextmanager
def _browser_address(app):
    """В Linux в аргументы запуска браузера попадает только путь к закрытому файлу."""
    url = app.origin + '/#' + app.secret
    if not sys.platform.startswith('linux'):
        yield url
        return
    # Только адрес локального сервера со случайным ключом запуска. Данных ящика здесь нет.
    work = tempfile.TemporaryDirectory(prefix='mail-lens-')
    with work as folder:
        page = Path(folder) / 'start.html'
        fd = os.open(page, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(f"""<!doctype html><html lang="ru"><head>
<meta charset="utf-8"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath fill='%23ff6220' d='M1 4h22v16H1z'/%3E%3C/svg%3E">
<meta http-equiv="refresh" content="0;url={url}"><title>Разбор почты</title>
</head><body><a href="{url}">Открыть «Разбор почты»</a></body></html>""")
        # Убираем переходник после первого обращения к API, через 90 с или при остановке.
        app.launch = (time.monotonic(), work.cleanup)
        try:
            yield page.as_uri()
        finally:
            app.launch = None


_PROMPT_TTL = 600
_PROMPT_HTML = """<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>Подключите Яндекс Почту · Разбор почты</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 48 48'%3E%3Crect y='6' width='48' height='36' rx='8' fill='%23ffcc4d'/%3E%3Cpath d='M1 10Q3 6 8 6h32q5 0 7 4 2 4-2 7L27 32q-3 2-6 0L3 17q-4-3-2-7Z' fill='%23ff6210'/%3E%3C/svg%3E">
<link rel="stylesheet" href="/style.css"><link rel="stylesheet" href="/connect.css">
<script type="module" src="/connect.mjs"></script>
</head><body><main>
<h1>Подключите Яндекс Почту</h1>
<div id="steps" class="stack" hidden>
  <p>Для личной почты нужна платная подписка Яндекс 360. Для рабочей — Яндекс 360 для бизнеса. Администратор может отключить доступ.</p>
  <div class="stack">
    <h2>1. Получите токен</h2>
    <p>В инструкции Яндекса нажмите «Получить OAuth-токен». Проверьте адрес почты и права доступа. Скопируйте токен и вернитесь сюда.</p>
    <a target="_blank" rel="noopener noreferrer" href="https://yandex.ru/dev/yandex-360/mcp/ru/mail#connect">Открыть инструкцию Яндекса</a>
  </div>
  <div class="stack">
    <h2>2. Вставьте токен сюда</h2>
    <p>Токен может давать право изменять письма. Не отправляйте его в чат и не сохраняйте в браузере.</p>
    <label>Токен Яндекс Почты
      <input type="password" autocomplete="off" spellcheck="false" autocapitalize="off" placeholder="Без слова OAuth">
    </label>
    <p class="note" id="scope"></p>
    <div class="actions">
      <button class="primary" id="submit">Собрать обзор</button>
      <button id="cancel">Отмена</button>
    </div>
  </div>
</div>
<p role="status">Проверяем, что окно открыла программа на вашем компьютере…</p>
</main></body></html>"""

_PROMPT_CSS = """
@media(prefers-color-scheme:dark) {
  :root {color-scheme:dark;--ink:#f4f6fb;--dim:#b3bcca;--bg:#151619;--surface:#222429;
    --hover:#3a3f49;--accent:#96baff;--accent-hover:#b4d2ff;--focus:#98bdff}
}
body {padding:var(--outer);display:grid;min-height:100svh;place-items:center}
main {width:min(100%,36rem)}
main>.stack {gap:24px}
.stack>.stack {gap:12px}
.stack a {display:flex;align-items:center;min-height:44px;width:fit-content;font-weight:500}
input {width:100%}
[role=status]:empty {display:none}
"""

_PROMPT_JS = """
const key=location.hash.slice(1)
history.replaceState(null,'','/')
const input=document.querySelector('input'),steps=document.querySelector('#steps')
const submit=document.querySelector('#submit'),cancel=document.querySelector('#cancel')
const status=document.querySelector('[role=status]')
const expired='Окно подключения закрыто. Чтобы открыть новое, попросите агента снова запустить разбор.'
let active=false, timer
function send(body){
  // WebKit заменяет Origin на null при no-referrer. Для локального POST
  // передаём только собственный адрес, уже без ключа запуска.
  return fetch('/connect',{method:'POST',mode:'same-origin',referrerPolicy:'same-origin',credentials:'omit',redirect:'error',
    headers:{'X-Lens':key,'Content-Type':'application/json'},body:JSON.stringify(body),keepalive:true})
}
function finish(message){
  active=false
  clearTimeout(timer)
  input.value=''
  steps.hidden=true
  status.textContent=message
}
function stop(){
  if(active)send({cancel:true}).catch(()=>{})
  finish('Разбор отменён. Вкладку можно закрыть.')
}
async function connect(){
  if(!active)return
  const token=input.value.trim()
  input.value=''
  if(!/^[a-zA-Z0-9._~+/=-]{20,4096}$/.test(token)){
    status.textContent='Вставьте токен целиком, без пробелов и слова OAuth.'
    input.focus()
    return
  }
  active=false
  submit.disabled=cancel.disabled=true
  try{
    const response=await send({token})
    if(response.ok)return finish('Собираем обзор на вашем компьютере. Эту вкладку можно закрыть.')
  }catch{}
  finish(expired)
}
async function open(){
  if(!key)return finish(expired)
  const response=await send({open:true})
  if(!response.ok)return finish(expired)
  const {seconds,texts}=await response.json()
  let scope='Программа запросит только заголовки. В них могут быть фрагменты писем.'
  if(texts===null)scope='Программа разберёт все подходящие письма от сервисов и по одному выпуску каждой рассылки. Откроет только уже прочитанные письма. Чтобы продолжить после сбоя, она может временно сохранить их тексты в зашифрованном виде на этом компьютере.'
  else if(texts>0)scope='Программа запросит заголовки. Из писем от сервисов и выпусков рассылок, которые вы уже прочитали, откроет не больше '+texts+'.'
  document.querySelector('#scope').textContent=scope+' Токен нужен только на время разбора. Программа его не сохранит.'
  timer=setTimeout(()=>finish(expired),seconds*1000)
  submit.onclick=connect
  input.onkeydown=e=>{if(e.key==='Enter')connect()}
  cancel.onclick=stop
  window.addEventListener('pagehide',stop,{once:true})
  active=true
  status.textContent=''
  steps.hidden=false
}
open().catch(()=>finish(expired))
"""


class _PromptHandler(Handler):
    body_limit = 8192

    def do_GET(self):
        if not self._host():
            return self._send(403)
        if self.path == '/style.css':
            return super().do_GET()
        pages = {'/': (_PROMPT_HTML, 'text/html'), '/connect.css': (_PROMPT_CSS, 'text/css'),
                 '/connect.mjs': (_PROMPT_JS, 'text/javascript')}
        if self.path not in pages:
            return self._send(404)
        content, kind = pages[self.path]
        self._send(200, content.encode(), kind+'; charset=utf-8')


class _Prompt(App):
    """Один ввод в системном браузере. В этом режиме нет доступа к API обзора."""
    def __init__(self, texts, *, api=YandexMail):
        super().__init__(api=api)
        self.RequestHandlerClass = _PromptHandler
        self.texts = texts
        self.deadline = time.monotonic() + _PROMPT_TTL
        self.ready = threading.Event()
        self.connection = None

    def authorized(self, path, credential):
        return (path == '/connect' and not self.ready.is_set() and time.monotonic() < self.deadline
                and hmac.compare_digest(credential, self.secret.encode()))

    def action(self, path, body, credential=None):
        with self.lock:
            if not self.authorized(path, credential):
                raise InputError('Окно подключения закрыто.')
            self.last = time.monotonic()
            if body == {'open': True}:
                return {'seconds': max(0, int(self.deadline - self.last)), 'texts': self.texts}
            if set(body) == {'token'}:
                token = body.pop('token')
                if not isinstance(token, str) or not re.fullmatch(r'[a-zA-Z0-9._~+/=-]{20,4096}', token):
                    raise InputError('Проверьте токен.')
                self.connection = self.api(token)
            elif body != {'cancel': True}:
                raise InputError('Неизвестное действие.')
            self.ready.set()
            return {}


def prompt_connection(texts):
    """Перед обращением к Почте закрываем порт и отдаём клиент вызывающему коду."""
    with _Prompt(texts) as app, _browser_address(app) as address:
        worker = threading.Thread(target=app.serve_forever, args=(.1,), daemon=True)
        worker.start()
        try:
            if not webbrowser.open(address):
                raise SystemExit('Не удалось открыть окно подключения в браузере.')
            print('В браузере открылось окно «Подключите Яндекс Почту». Введите токен только там.',
                  file=sys.stderr, flush=True)
            if not app.ready.wait(max(0, app.deadline - time.monotonic())):
                raise SystemExit('Время на подключение истекло. Почту не читали.')
            if app.connection is None:
                raise SystemExit('Разбор отменён. Почту не читали.')
            connection, app.connection = app.connection, None
            return connection
        except KeyboardInterrupt:
            raise SystemExit('Разбор остановлен.') from None
        finally:
            app.shutdown()
            worker.join()


def start(open_browser=None, *, initial=None, claude_texts=None) -> None:
    with App(initial=initial,claude_texts=claude_texts) as app, _browser_address(app) as address:
        initial=None
        print('«Разбор почты» запущен на этом устройстве. Для остановки нажмите Ctrl+C.',flush=True)
        opened=(open_browser or webbrowser.open)(address)
        if not opened:
            if sys.stdout.isatty():
                print('Адрес текущего сеанса, не пересылайте его:', app.origin+'/#'+app.secret)
            else:
                raise SystemExit('Откройте приложение из локального терминала.')
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            app._forget()
