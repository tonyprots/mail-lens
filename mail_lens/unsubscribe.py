"""Разбираем явные ссылки в выпуске. Ни одного запроса к отправителю."""
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote
from .yandex import _field, _single_item

_MAIL_RU=(r'(?:получения )?(?:всех )?(?:(?:этой|этих|наших|нашей|ваших|данной|таких) )?'
          r'(?:(?:рекламных|информационных|электронных|новостных|маркетинговых|рекламной|новостной|почтовой|информационной|email|e-mail) )?'
          r'(?:рассыл(?:ки|ок)|писем|уведомлений|сообщений|рекламы|новостей)')
_MAIL_EN=(r'(?:(?:this|these|all|our|all our|the) )?(?:(?:marketing|promotional|email|mailing) )?'
          r'(?:e-?mails?|newsletters?|messages?|lists?|updates|notifications)')
_MARK=re.compile(r'(?:(?:отписаться|отписка)(?: от '+_MAIL_RU+r')?|отказаться от '+_MAIL_RU+
                 r'|(?:click here to |manage (?:your )?(?:email )?preferences or )?'
                 r'(?:unsubscribe|opt[ -]?out)(?: here| (?:from|of) '+_MAIL_EN+r')?|stop receiving '+_MAIL_EN+r')',re.I)
_NEGATION=re.compile(r"(?:^|\s)(?:не|не нужно|нельзя|не хотите|not|don't|don’t|never)\s*$",re.I)
_PATH=re.compile(r'(?:^|[^a-z])(?:unsub(?:scribe|scription)?|opt[-_]?out|отписаться)(?:[^a-z]|$)',re.I)
_PLATFORMS=('sendsay.ru','list-manage.com','kmail-lists.com','kit-mail3.com')
_SIBLINGS=('ozon.ru','turkishairlines.com')
_DENY=re.compile(r'[\s\\<>"\x00-\x1f\x7f]|(?:^|[?&#])(?:next|url|redirect|return|target|dest|to)=|://',re.I)
_HOST=re.compile(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}\Z',re.ASCII)
_SHARED={'gmail.com','yandex.ru','ya.ru','mail.ru','inbox.ru','outlook.com','icloud.com','rambler.ru',
         'yahoo.com','co.uk','com.ru','com.au','github.io','pages.dev','cloudfront.net','google.com'}

def _under(name,root):
    return name==root or name.endswith('.'+root)

def _valid(url,domain,review):
    if not isinstance(url,str) or not isinstance(domain,str) or len(url)>2048 or not url.startswith('https://'):
        return ''
    host=domain.lower()
    if not _HOST.fullmatch(host) or host in _SHARED or 'xn--' in host:
        return ''
    try:
        parts=urlsplit(url)
        name=parts.hostname or ''
        if parts.netloc.lower()!=name or not _HOST.fullmatch(name) or 'xn--' in name:
            return ''
        tail=url[8:]
        path=parts.path
        for i in range(3):
            if _DENY.search(tail) or '..' in path.split('/'):
                return ''
            if i<2:
                tail=unquote(tail,errors='strict')
                path=unquote(path,errors='strict')
        if not (parts.path.strip('/') or parts.query):
            return ''
        if review:
            if not _PATH.search(path):
                return ''
            if not (any(_under(name,root) for root in _PLATFORMS) or
                    any(_under(name,root) and _under(host,root) for root in _SIBLINGS)):
                return ''
        elif not _under(name,host):
            return ''
    except ValueError:
        return ''
    return url

def checked(url,domain):
    """Только домен отправителя или его поддомен. Не разворачиваем редиректы."""
    return _valid(url,domain,False)

def reviewed(url,domain):
    """Платформы рассылок и родственные адреса требуют подтверждения в интерфейсе."""
    return _valid(url,domain,True)

def classify_pairs(pairs,domain):
    """Предпочитаем явную отписку. Не подменяем её чужими настройками профиля."""
    external=''
    for pair in pairs:
        if not isinstance(pair,(tuple,list)) or len(pair)!=2:
            continue
        url,label=pair
        if not isinstance(label,str) or len(label)>180:
            continue
        label=re.sub(r'[\u00ad\u200b\u2060\ufeff]','',label)
        label=' '.join(label.split()).strip(' .:–—-→↗›»')
        if _MARK.fullmatch(label):
            if checked(url,domain):
                return url,''
            external=external or reviewed(url,domain)
    return '',external

class _Links(HTMLParser):
    _void={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}

    def __init__(self):
        super().__init__()
        self.link=''
        self.label=[]
        self.pairs=[]
        self.ignored=[]
        self.before=''
        self.prefix=''

    def handle_starttag(self,tag,attrs):
        info=dict(attrs)
        if (self.ignored or tag in {'script','style','template','noscript','head'} or 'hidden' in info
                or (info.get('aria-hidden') or '').lower()=='true'
                or re.search(r'display\s*:\s*none|visibility\s*:\s*hidden',info.get('style') or '',re.I)):
            if tag not in self._void:
                self.ignored.append(tag)
            return
        if tag in {'p','div','td','li','br','hr','tr'}:
            self.before=''
        if tag=='a':
            self.link=(info.get('href') or '') if sum(k=='href' for k,v in attrs)==1 else ''
            self.label=[]
            self.prefix=' '.join(self.before.split())
            self.before=''
        if tag=='img' and self.link:
            self.label.append(info.get('alt') or '')

    def handle_data(self,text):
        if self.ignored:
            return
        if self.link:
            self.label.append(text)
        else:
            self.before=(self.before+text)[-180:]

    def handle_endtag(self,tag):
        if self.ignored:
            if self.ignored[-1]==tag:
                self.ignored.pop()
            return
        if self.link and tag=='a':
            label=' '.join(''.join(self.label).split())
            if label.lower() in ('здесь','тут','по этой ссылке','here','click here'):
                phrase=re.sub(r' (?:можно|можете|вы можете)$','',self.prefix.rstrip(' :,'),flags=re.I)
                if _MARK.fullmatch(phrase):
                    label=phrase
            if not _NEGATION.search(self.prefix):
                self.pairs.append((self.link,label))
            self.link=''

def _header_urls(item,domain):
    """Только явный List-Unsubscribe проверенного письма, не произвольные строки его текста."""
    headers=_field(item,'headers','message_headers')
    fields=[_field(item,'list_unsubscribe')]
    if isinstance(headers,dict):
        fields.append(_field(headers,'list_unsubscribe'))
    elif isinstance(headers,list):
        for header in headers:
            name=_field(header,'name','key')
            if isinstance(name,str) and name.casefold()=='list-unsubscribe':
                fields.append(_field(header,'value'))
    for field in fields:
        for value in field if isinstance(field,list) else [field]:
            if not isinstance(value,str):continue
            for url in re.findall(r'<(https://[^\s<>]+)>',value):
                if (checked(url,domain) or reviewed(url,domain)) and _PATH.search(unquote(urlsplit(url).path)):
                    yield url


def _extract(raw,mid,domain):
    from .health import is_health
    from .intake import text_only
    value=raw
    pairs=[]
    for _ in range(6):
        if not isinstance(value,dict):
            break
        item=_single_item(value,mid)
        pairs.extend((url,'unsubscribe') for url in _header_urls(item,domain))
        value=_field(item,'html','html_body','body_html','body','text','content','message','plain','text_body')
    if not isinstance(value,str):
        return classify_pairs(pairs,domain)
    body=value[:1000000]
    if is_health({'text':text_only(body)}):
        return '',''
    if re.search(r'<(?:!doctype|/?[a-z][\w-]*[\s/>])',body,re.I):
        parser=_Links()
        parser.feed(body)
        parser.close()
        pairs.extend(parser.pairs)
    else:
        for match in re.finditer(r'\[([^\]\n]{1,180})\]\(<?(https://[^\s)>]+)>?\)',body):
            if not _NEGATION.search(body[max(0,match.start()-36):match.start()]):
                pairs.append((match[2],match[1]))
        pairs.extend((url,label) for label,url in re.findall(r'(?:^|\n)([^\n<>]{1,180}?)[:–— -]+\s*<?(https://[^\s<>]+)',body))
    return classify_pairs(pairs,domain)

def extract(raw,mid,domain):
    """Прежний контракт для локальных скриптов, которым разрешён только свой домен."""
    return _extract(raw,mid,domain)[0]


def _candidate(row,*,header=False):
    from .health import is_health
    from .profile import _stream
    from .insights import protected_subject
    subject=row.get('subject') or ''
    return ((header or row.get('is_read') is True) and not row.get('sent') and not row.get('medical')
            and not re.match(r'^(?:re|fw|fwd|ответ|пересл)\s*:',subject,re.I)
            and not protected_subject(subject) and _stream(subject,'')!='Служебное' and not is_health(row))


class HeaderLinks:
    """Проверяем только заголовок. Ссылки не попадают в историю писем или контрольную точку."""
    def __init__(self):
        self.found={}

    def collect(self,row,item):
        from .yandex import _key
        if not isinstance(item,dict) or not any(isinstance(k,str) and _key(k) in
                ('headers','messageheaders','listunsubscribe') for k in item):return
        from .newsletters import address
        domain=address(row['sender']).partition('@')[2]
        if not domain:return
        pair=classify_pairs(((url,'unsubscribe') for url in _header_urls(item,domain)),domain)
        if any(pair):self.found.setdefault(row['id'],(row,domain,pair))

    def attach(self,summary,rows):
        if not self.found or summary.get('mode')!='general':return
        from .insights import _RECEIPT
        from .intake import key
        options={}
        for row in rows:
            mid=row['id']
            if mid not in self.found:continue
            original,domain,pair=self.found[mid]
            ref=key('mail',mid)
            if (original is row and summary.get('mailLinks',{}).get(ref)==mid
                    and summary['sources'][ref]['domain']==domain and not _RECEIPT.search(domain)
                    and _candidate(row,header=True)):
                options[ref]=pair
        for target in summary.get('lists',[]):
            links=[options[k] for k in target['sources'] if k in options]
            if not links:continue
            url,external=max(links,key=lambda pair:bool(pair[0]))
            table='optOut' if url else 'optOutReview'
            summary.setdefault(table,{})[target['id']]=url or external
            coverage=summary['coverage']
            coverage['newsletter_headers']=coverage.get('newsletter_headers',0)+1


def remember(known,row,raw):
    """До конца одного сбора держим только результат проверки ссылки, включая её отсутствие."""
    from .insights import _RECEIPT
    from .newsletters import address
    from .yandex import YandexError
    mid=row['id']
    domain=address(row['sender']).partition('@')[2]
    if not domain or _RECEIPT.search(domain) or not _candidate(row):return
    try:
        known[mid,domain]=_extract(raw,mid,domain)
    except (ValueError,RecursionError,AssertionError,YandexError):
        # Ошибка разбора не равна отсутствию ссылки. Оставляем штатную проверку.
        return


def enrich(api, rows, summary, budget, notify=None, *, known=None, checkpoint=None):
    """Ищем ссылку только в уже прочитанном выпуске, не выходим за бюджет."""
    if not summary.get('mailLinks') or summary.get('mode')!='general':
        return
    from .completion import record_failure
    from .yandex import (_READ, _TextUnavailable, _MessageFormat, _AmbiguousItems, _check_message_wrappers,
                         record_schema_stage, TemporaryError, YandexError)
    from .intake import key
    from .insights import _RECEIPT
    links=summary['mailLinks']
    allowed=set(links.values())
    seen={key('mail',r['id']):r for r in rows if r.get('id') in allowed and _candidate(r)
          and not r.get('_body_rejected')}
    usage=summary['coverage']
    schema=None
    format_streak=0
    ready=summary.get('optOut',{}).keys() | summary.get('optOutReview',{}).keys()
    targets=[target for target in summary.get('lists',[]) if target['id'] not in ready]
    usage.update(newsletters_planned=len(targets),newsletters_processed=0)
    for target in targets:
        options=[k for k in target['sources'] if k in seen and k in links
                 and not _RECEIPT.search(summary['sources'][k]['domain'])]
        # Не тратим запрос, если в ходе того же разбора уже нашли явную отписку.
        restored={}
        def rank(k):
            cached=(known or {}).get((links[k],summary['sources'][k]['domain']))
            if cached is None and checkpoint:
                cached=checkpoint.links(seen[k])
                if cached is not None:restored[k]=cached
            if cached and any(cached):return 0 if cached[0] else 1
            return 2 if cached is None else 3
        ref=min(options,key=rank,default=None)
        if not ref:
            usage['newsletters_processed']+=1
            continue
        mid=links[ref]
        domain=summary['sources'][ref]['domain']
        try:
            if known is not None and (mid,domain) in known:
                url,external=known[mid,domain]
            elif ref in restored:
                url,external=restored[ref]
                usage['resumed_lists']=usage.get('resumed_lists',0)+1
            elif usage.get('interrupted') or usage.get('reading_stopped'):
                continue
            elif usage.get('newsletter_connection_skipped'):
                usage['newsletter_connection_skipped']+=1
                usage['newsletters_processed']+=1
                continue
            elif budget is not None and budget<=0:
                usage['newsletters_processed']+=1
                continue
            else:
                if schema is None:
                    schema=api._schema(_READ)
                guard={k:v for k,v in (('mark',False),('peek',True)) if k in schema.fields}
                if notify:notify(usage.copy())
                if budget is not None:budget-=1
                usage['body_requests']=usage.get('body_requests',0)+1
                raw=api._call(_READ,schema.arguments(message=mid,**guard))
                _check_message_wrappers(raw,mid=mid)
                url,external=_extract(raw,mid,domain)
                format_streak=0
                if checkpoint:checkpoint.record_links(seen[ref],url,external)
            if known is not None:known[mid,domain]=(url,external)
            if url:summary.setdefault('optOut',{})[target['id']]=url
            elif external:summary.setdefault('optOutReview',{})[target['id']]=external
        except (_MessageFormat, _AmbiguousItems) as error:
            if isinstance(error, _AmbiguousItems) and error.read is False:
                usage.update(partial=True,reading_stopped=True,schema_failed=True,
                             schema_at_identity=True,schema_reason_status_conflict=True)
                continue
            seen.pop(ref,None)
            record_schema_stage(usage,error)
            usage['schema_skipped']=usage.get('schema_skipped',0)+1
            usage['read_errors']=usage.get('read_errors',0)+1
            usage['partial']=True
            format_streak+=1
            if format_streak>=3 or budget is not None:
                usage.update(schema_failed=True,reading_stopped=True)
        except (_TextUnavailable,ValueError,RecursionError,AssertionError):
            format_streak=0
            usage['read_errors']=usage.get('read_errors',0)+1
            usage['partial']=True
        except YandexError as error:
            if budget is None and isinstance(error,TemporaryError):
                # После исчерпания повторов проверяем только уже известные
                # ссылки. Отсутствие ссылки не отменяет разбор самих писем.
                usage['newsletter_connection_skipped']=1
                usage['newsletters_processed']+=1
                continue
            record_failure(usage,error)
            usage.update(reading_stopped=True,partial=True)
            continue
        usage['newsletters_processed']+=1
        usage['newsletters_checked']=usage.get('newsletters_checked',0)+1
