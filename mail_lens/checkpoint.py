"""Временные данные незавершённого чтения. Заголовки всегда запрашиваются заново."""
from __future__ import annotations

from dataclasses import astuple
import hmac
import json
import os
import stat
import struct
import time

from . import health, newsletters, ozon, sealing, templates
from .attachments import checked_texts
from .finance.receipts import FiscalQR
from .life.schema_org import Purchase, Reservation
from .standalone import _private_folder
from .yandex import YandexMail


# При несовместимом изменении структуры записей меняется и версия в заголовке.
_HEADER = b'ML-PROGRESS-1\n'
_ENTRY = struct.Struct('>32sI')
_MAX_RECORD = 1 << 20
_MAX_FILE = 256 << 20
_DAY = 86400


def _lock(stream):
    if os.name == 'nt':
        import msvcrt
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _private_stream(path):
    if path.is_symlink() or path.exists() and not path.is_file():
        raise PermissionError
    fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os,'O_NOFOLLOW',0) | getattr(os,'O_BINARY',0), 0o600)
    stream = os.fdopen(fd, 'r+b', buffering=0)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise PermissionError
        if os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise PermissionError
        _lock(stream)
        return stream
    except Exception:
        stream.close()
        raise


def _fields(row):
    data = {k:row[k] for k in ('text','_air_segments','ozon_ref','ozon_order') if k in row}
    if row.get('_attachment_texts'):
        values = row['_attachment_texts']
        texts = checked_texts(values)
        if not texts or len(texts)!=len(values) or any(templates._PRIVATE.search(s) for s in texts):
            raise ValueError
        data['_attachment_texts'] = texts
    for flag in ('_attachment_missing','_body_unavailable'):
        if row.get(flag):data[flag] = True
    if row.get('_schema_org'):
        data['_schema_org'] = [(type(obj).__name__,obj) for obj in row['_schema_org']]
    if row.get('_fiscal_qr'):
        data['_fiscal_qr'] = [astuple(obj) for obj in row['_fiscal_qr']]
    return data


def _restore(data):
    if not isinstance(data,dict) or not isinstance(data.get('text'),str):
        raise ValueError
    if health.is_health({'text':data['text']}) or templates._PRIVATE.search(data['text']):
        raise ValueError
    fields = {k:data[k] for k in ('text','ozon_ref','ozon_order') if k in data}
    if 'ozon_ref' in data and not ozon.valid_ref(data['ozon_ref']):raise ValueError
    if 'ozon_order' in data and not ozon.valid_order(data['ozon_order']):raise ValueError
    if '_attachment_texts' in data:
        texts = checked_texts(data['_attachment_texts'])
        if not texts or len(texts)!=len(data['_attachment_texts']) or any(templates._PRIVATE.search(s) for s in texts):
            raise ValueError
        fields['_attachment_texts'] = texts
    for flag in ('_attachment_missing','_body_unavailable'):
        if flag in data:
            if data[flag] is not True:raise ValueError
            fields[flag] = True
    if '_air_segments' in data:
        legs = data['_air_segments']
        if not isinstance(legs,list) or any(not isinstance(leg,list) or len(leg) not in (6,7)
                or not all(isinstance(s,str) for s in leg) for leg in legs):raise ValueError
        fields['_air_segments'] = [tuple(leg) for leg in legs]
    if '_schema_org' in data:
        types = {'Reservation':Reservation,'Purchase':Purchase}
        fields['_schema_org'] = tuple(types[name](*args) for name,args in data['_schema_org'])
    if '_fiscal_qr' in data:
        fields['_fiscal_qr'] = frozenset(FiscalQR(*args) for args in data['_fiscal_qr'])
    return fields


def _link_pair(value):
    return isinstance(value,list) and len(value)==2 and all(isinstance(s,str) for s in value)


class Checkpoint:
    """Метка зависит от подключения и заголовка. На диске нет ключа, адресов или ID в открытом виде."""
    def __init__(self, client):
        self.stream = None
        self.index = {}
        self.failed = False
        self.limited = False
        self.path = None
        if not isinstance(client,YandexMail):
            return
        try:
            if not sealing.available():
                self.failed = True
                return
            parent = _private_folder().parent
            if any((p/'.git').exists() for p in (parent,*parent.parents)):
                raise PermissionError
            folder = parent/'progress'
            folder.mkdir(mode=0o700,exist_ok=True)
            if folder.is_symlink() or not folder.is_dir():
                raise PermissionError
            info = folder.stat()
            if os.name=='posix' and (info.st_uid!=os.getuid() or info.st_mode & 0o077):
                raise PermissionError
            name = client.resume_key(b'file').hex()[:32]
            self.path = folder/(name+'.part')
            self.stream = _private_stream(self.path)
            self._open(client)
            self.initial_size = os.fstat(self.stream.fileno()).st_size
        except (OSError,ValueError,ImportError):
            self.failed = True
            self.close()

    def __bool__(self):
        return self.stream is not None

    def _open(self, client):
        stream = self.stream
        info = os.fstat(stream.fileno())
        header = stream.read(len(_HEADER)+24)
        if header and not header.startswith(_HEADER) and not _HEADER.startswith(header):
            raise ValueError
        if len(header)!=len(_HEADER)+24 or time.time()-info.st_mtime>_DAY:
            stream.seek(0)
            stream.truncate()
            header = _HEADER+os.urandom(24)
            if stream.write(header)!=len(header):raise OSError
        self.secret = client.resume_key(b'content'+header)
        # Недописанную последнюю запись перечитаем из Почты.
        while True:
            pos = stream.tell()
            raw = stream.read(_ENTRY.size)
            if len(raw)!=_ENTRY.size:break
            marker, size = _ENTRY.unpack(raw)
            if not 28<=size<=_MAX_RECORD or stream.tell()+size>info.st_size:break
            # Не индексируем и не обрезаем хвост большого файла прежней версии.
            if stream.tell()+size>_MAX_FILE:
                self.limited = True
                return
            self.index[marker] = (stream.tell(),size)
            stream.seek(size,os.SEEK_CUR)
        if raw:
            stream.truncate(pos)

    def _marker(self, row, kind):
        fields = [kind,*(row.get(k,'') for k in ('id','date','sender','subject','attachment'))]
        if row.get('is_read') is False:
            fields.append('unread')
        return hmac.digest(self.secret,json.dumps(fields).encode(),'sha256')

    def _lookup(self, row, kind):
        marker = self._marker(row,kind)
        if marker not in self.index:return None
        offset, size = self.index[marker]
        try:
            self.stream.seek(offset)
            # У каждой позиции свой ключ. Перестановка записей не подменит письмо.
            key = hmac.digest(self.secret,b'record'+marker,'sha256')
            return json.loads(sealing.unseal(key,self.stream.read(size)))
        except (OSError,ValueError,RecursionError):
            self.index.pop(marker,None)
            return None

    def _save(self, row, kind, value):
        if self.failed:return
        marker = self._marker(row,kind)
        end = None
        try:
            end = self.stream.seek(0,os.SEEK_END)
            available = min(_MAX_RECORD,_MAX_FILE-end-_ENTRY.size)
            if available<=28:
                self.limited = True
                return
            key = hmac.digest(self.secret,b'record'+marker,'sha256')
            payload = json.dumps(value,ensure_ascii=False,separators=(',',':')).encode()
            if len(payload)+28>available:
                self.limited = True
                return
            protected = sealing.seal(key,payload)
            data = _ENTRY.pack(marker,len(protected))+protected
            if self.stream.write(data)!=len(data):raise OSError
            os.fsync(self.stream.fileno())
            self.index[marker] = (end+_ENTRY.size,len(protected))
        except (ValueError,TypeError,RecursionError):
            self.limited = True
        except OSError:
            # Не дописываем поверх повреждённого хвоста. Старые записи остаются доступны.
            self.failed = self.limited = True
            if end is not None:
                try:
                    self.stream.truncate(end)
                except OSError:
                    pass

    def record(self,row,known):
        if row.get('is_read') is False and row.get('_unread_verified') is not True:
            return
        if row.get('medical') or health.is_health(row) or templates._PRIVATE.search(row['text']):
            self.limited = True
            return
        domain = newsletters.address(row['sender']).partition('@')[2]
        links = known.get((row['id'],domain)) if known is not None else None
        try:
            fields = _fields(row)
        except (TypeError,ValueError):
            self.limited = True
            return
        self._save(row,'body',[fields,links])

    def restore(self,row,known):
        entry = self._lookup(row,'body')
        if entry is None:return False
        try:
            if not isinstance(entry,list) or len(entry)!=2:raise ValueError
            data,links = entry
            if links is not None and not _link_pair(links):raise ValueError
            fields = _restore(data)
        except (TypeError,ValueError,KeyError):
            # Состав полей мог измениться. Заново запросим только это письмо.
            self.index.pop(self._marker(row,'body'),None)
            return False
        row.update(fields)
        # Повторяем запрос пропавшего текста один раз при новом запуске.
        # Сохранённые вложения по-прежнему доступны, даже если сеть оборвётся.
        if fields.get('_body_unavailable') and self.index[self._marker(row,'body')][0] < self.initial_size:
            row['_retry_body'] = True
        if links and known is not None:
            domain = newsletters.address(row['sender']).partition('@')[2]
            known[row['id'],domain] = tuple(links)
        return True

    def record_links(self,row,url,external):
        self._save(row,'links',[url,external])

    def links(self,row):
        value = self._lookup(row,'links')
        if _link_pair(value):return value
        if value is not None:self.index.pop(self._marker(row,'links'),None)
        return None

    def close(self, *, complete=False):
        if self.stream is None:return
        try:
            if complete and os.path.samestat(self.path.lstat(),os.fstat(self.stream.fileno())):
                # Сначала очищаем содержимое под блокировкой, даже если удаление недоступно.
                self.stream.truncate(0)
                if os.name!='nt':self.path.unlink()
            elif not complete:
                os.fsync(self.stream.fileno())
        except OSError:
            self.failed = True
        finally:
            self.stream.close()
            self.stream = self.secret = None
            self.index.clear()
