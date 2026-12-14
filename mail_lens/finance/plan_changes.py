"""Подключение, смена тарифа и переименование. Ни одно не создаёт платёж."""
from datetime import date
import re

from .. import memberships
from .subscriptions import _BILL, _CANCEL, _CYCLES, _estimate, _when


_SWITCH = re.compile(
    r'\byour (?:subscription|plan) (?:has been|was) (?:upgraded|changed|switched|downgraded) '
    r'(?:from ([a-z0-9 -]{1,36}?) )?to |'
    r'\byou(?:.ve| have)? (?:successfully )?(?:subscribed|switched|upgraded) to |'
    r'\bвы (?:успешно )?(?:перешли на тариф|подключили подписку на) ')
_AUTO = re.compile(r'\b(?:will (?:automatically renew|renew automatically)|auto[- ]?renewal (?:is )?(?:on|enabled)|'
                   r'автопродление (?:включено|подключено)|продлится автоматически)\b')
_CONDITION = re.compile(r'\b(?:if|when|если|когда|чтобы|how to|как) [^.!?]{0,80}$')
_DISABLED = re.compile(r'без автопродления|автопродление не (?:включено|подключено|предусмотрено)'
                       r'|no auto[- ]?renewal\b|auto[- ]?renewal (?:is )?not (?:enabled|on)'
                       r'|(?:plan|membership|subscription) (?:does not|won.t) renew\b'
                       r'|\b(?:one[- ]time|разов\w*|подарочн\w*|бесплатн\w*|trial)\b')


def no_forecast(words):
    head=words[:650]
    return bool(_DISABLED.search(head) or _CANCEL.search(head))


def _auto(head):
    return any(not _CONDITION.search(head[:m.start()]) for m in _AUTO.finditer(head))


def _tier(provider,text):
    """Вернуть только название из справочника и только для своего провайдера."""
    for candidate in (text,provider.lower()+' '+text):
        if provider=='Claude' and (level:=re.match(r'(?:claude )?max (5|20) *[xх×]\b',candidate)):
            return 'Claude Max '+level[1]+'x'
        if m:=memberships._BRAND.match(candidate):
            title=memberships._TITLES[m.lastindex-1]
            if title==provider or title.startswith(provider+' '):
                return title
    return ''


def change(host,words):
    """Тариф после «to» отличается от предыдущего. Переименование требует отдельного свидетельства."""
    provider=next((v for k,v in memberships._DIRECT.items() if host==k or host.endswith('.'+k)), '')
    if not provider or no_forecast(words) or memberships.one_time(words):
        return None
    if provider=='OpenAI':provider='ChatGPT'
    head=words[:560]
    if m:=_SWITCH.search(head):
        if _CONDITION.search(head[:m.start()]):return None
        old=_tier(provider,m[1]) if m[1] else ''
        new=_tier(provider,head[m.end():])
        if new and _auto(head):
            return 'switch',old,new
    m=re.search(r'\byour ([a-z0-9 -]{1,36}?) plan is now (?:called )?',head)
    if m and not _CONDITION.search(head[:m.start()]) and re.search(
            r'\b(?:same price|price (?:stays|remains) the same|no change to your price)\b',head):
        old,new=_tier(provider,m[1]),_tier(provider,head[m.end():])
        if old and new and old!=new:
            return 'rename',old,new
    return None


def _merge_rename(plans,old,new,day,forecast,asof,blocked):
    """Одинаковая сумма без письма о смене имени не связывает разные подписки."""
    before=[p for p in plans if p['title']==old and p['renewals']]
    after=[p for p in plans if p['title']==new and p['renewals']]
    if len(before)!=1 or len(after)!=1:return None
    a,b=before[0],after[0]
    if any(p['status'] in ('review','cancelled','trial') for p in (a,b)):return None
    last,first=a['renewals'][-1],b['renewals'][0]
    if not (last['date']<=day<=first['date'] and last['date']<first['date']):return None
    if not last['amount'] or (last['amount'],last['currency'])!=(first['amount'],first['currency']):return None
    if (date.fromisoformat(first['date'])-date.fromisoformat(last['date'])).days not in range(27,34):return None
    b['plan_name']='Раньше '+old
    for field in ('sources','renewal_sources'):
        b[field]=list(dict.fromkeys(b[field]+a[field]))
    b['renewals']=a['renewals']+b['renewals']
    b['confirmations']=[r['date'] for r in b['renewals'][-4:]]
    plans.remove(a)
    if b['renewals'][-1]['source'] not in blocked and (not b['next_date'] or b['next_estimated']):
        due,n=forecast([date.fromisoformat(d) for d in b['confirmations']])
        if due>=asof:
            b.update(status='active',cycle='month',next_date=due,next_estimated=True,history_only=False,
                     reason=f'Сервис переименовал тариф. Прогноз по последним {n} продлениям.')
    return b


def apply_changes(plans,changes,report,forecast,blocked):
    for day,source,kind,old,new in sorted(changes):
        if kind=='rename':
            target=_merge_rename(plans,old,new,day,forecast,report['asof'],blocked)
            if target:
                target['sources'].append(source)
                target['rename_source']=source
            continue
        for p in plans:
            if p['title']!=old or p['status'] in ('review','cancelled'):continue
            if any(report['sources'][s]['date']>=day for s in p['sources']):continue
            p.update(history_only=True,status='possible',next_date='',next_estimated=False,
                     reason='В более позднем письме подтверждён переход на другой тариф.')


def explicit_cycle(words):
    matches=[k for k,rx in _CYCLES.items() if re.search(rx,words[:650])]
    return matches[0] if len(matches)==1 else ''


def term_prediction(item,access,confirmed):
    """Продлеваем ровно один явно заданный период. Срок доступа сам по себе ничего не обещает."""
    head=item.words[:650]
    if not confirmed or no_forecast(head):return ''
    cycle=explicit_cycle(head)
    if not cycle or not re.search(r'\b(?:подписк[ауи]|subscription|membership|абонемент\w*)\b',head):return ''
    if not _auto(head):return ''
    due=_estimate(item.day,cycle)
    return due if not access or access==due else ''


def link_reminders(plans,reminders,asof,blocked):
    """Предварительная цена остаётся условием тарифа. Сверяем срок с последующим продлением."""
    for (name,day),notices in reminders.items():
        if len(notices)!=1:continue
        item,cycle=notices[0]
        matches=[p for p in plans if p['title']==name and p['confirmations'] and p['confirmations'][-1]==day]
        if len(matches)!=1:continue
        p=matches[0]
        if not p['renewals'] or p['renewals'][-1]['source'] in blocked:continue
        if p['status']!='possible' or p['next_date'] or p['access_until']<asof:continue
        if _estimate(date.fromisoformat(day),cycle)!=p['access_until']:continue
        if p['cycle'] and p['cycle']!=cycle:continue
        p.update(cycle=cycle,status='active',history_only=False,next_date=p['access_until'],next_estimated=True,
                 reason='Сервис подтвердил срок доступа. Следующее списание ожидается в конце этого срока, если автопродление останется включено.')
        p['sources'].append(item.source)
        prices={(v.amount,v.currency) for v in item.prices if v.amount>0}
        if len(prices)==1 and not p['amount']:
            p['renewal_amount'],p['renewal_currency']=prices.pop()
            p['renewal_source']=item.source


def advance_notice(item):
    words=item.words[:1200]
    if not re.search(r'автопродлени|автоматическое продление|auto[ -]?renewal',words):return None
    if _CANCEL.search(words) or _DISABLED.search(words):return None
    due=_when(item,_BILL)
    cycle=explicit_cycle(words)
    if cycle and due>item.day.isoformat() and (date.fromisoformat(due)-item.day).days<=45:
        return due,cycle
