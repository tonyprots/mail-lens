"""Распознавание подтверждений отправления. Храним только признаки расписаний."""
import re
from datetime import date
from .read import _clean,_clock,_day,_MONTHS,_CLOCK,_DAY

_STATIONS={
    'bruxelles':'Брюссель','brussel':'Брюссель','brussels':'Брюссель','amsterdam':'Амстердам',
    'antwerpen':'Антверпен','brugge':'Брюгге','gent':'Гент','paris':'Париж','lille':'Лилль',
    'luxembourg':'Люксембург','rotterdam':'Роттердам','frankfurt':'Франкфурт-на-Майне',
    'wien':'Вена','schiphol':'Амстердам','den haag':'Гаага','london':'Лондон','köln':'Кёльн',
    'londres':'Лондон','amsterdam-zuid':'Амстердам',
}
_STATION=re.compile(r'\b('+'|'.join(_STATIONS)+r')\b',re.I)
BOARD_DATES = re.compile(r'\d{4}-\d\d-\d\d(?: \d{4}-\d\d-\d\d)?')


def boarding_day(line,posted):
    """На посадочном день без года допустим только в пределах двух суток после письма."""
    found=[]
    source=date.fromisoformat(posted)
    for m in re.finditer(r'(?<!\d)(\d{1,2})[ .-]*([a-zа-я]{3,10})[ .,-]*(\d{4})?(?!\d)',line,re.I):
        month=_MONTHS.get(m[2].lower()[:3])
        if not month:continue
        for year in ([int(m[3])] if m[3] else [source.year,source.year+1]):
            try:day=date(year,month,int(m[1]))
            except ValueError:continue
            if 0<=(day-source).days<=2:found.append(day.isoformat())
    return found


def grid(text,posted,airline=False,*,sncb=False):
    from .air import boarding_pass
    from .postcards import locations
    from .international import airports,endpoint,personal_field,skip_line
    text=_clean(text)
    boarding=airline and boarding_pass('',text)
    if sncb:
        # У SNCB название станции может идти отдельной строкой после часов.
        text=re.sub(r'(?m)^(\d\d:\d\d)\n(?=[^\d\n])',r'\1 ',text)
    lines=text.splitlines()[:300]
    for i,line in enumerate(lines):
        if len(line)>720 or personal_field(line) or skip_line(line):continue
        dates=[x for m in _DAY.finditer(line) if (x:=_day(line[m.start():m.end()+6],posted)) and x>=posted]
        # У посадочного дата вылета может стоять под временем, рядом с датой прилёта.
        column=''
        if (boarding and dates and BOARD_DATES.fullmatch(line) and dates==line.split()
                and dates[0]<=dates[-1] and (date.fromisoformat(dates[-1])-date.fromisoformat(posted)).days<=2):
            column=dates[0]
        cities=[place] if sncb and (place:=endpoint(line)) else [_STATIONS[m[1].casefold()] for m in _STATION.finditer(line)]
        if not cities:cities=[name for name,_,_ in locations(line)]
        yield dict(i=i,t=[_clock(m[0]) for m in _CLOCK.finditer(line)],c=cities,
            a=airports(line) if airline else [],
            flight_date=airline and bool(re.match(r'^flight date[: ]',line,re.I) or
                i and lines[i-1].casefold()=='flight' and re.match(r'^date[: ]',line,re.I)),
            connection=airline and bool(re.match(r'^connection time\b',line,re.I)),
            board_date=column, d=dates or (boarding_day(line,posted) if airline else []))


def segments(doc,vendor,posted,board=(),kind=''):
    rows={x['i']:x for x in doc}
    def values(i,k):return rows.get(i,{}).get(k,[])
    def valid(day):
        return 0<=(date.fromisoformat(day)-date.fromisoformat(posted)).days<=410
    if kind in {'train','transport'} or vendor in ('belgiantrain.be','flixbus.com','eurostar.com'):
        for i,row in rows.items():
            days=row.get('d',[])
            if len(days)!=1 or not valid(days[0]):continue
            start=days[0]
            j=i+1
            while j<i+18:
                a,b=values(j,'c'),values(j+1,'c')
                t,u=values(j,'t'),values(j+1,'t')
                if len(a)!=1 or len(b)!=1 or a==b or len(t)!=1 or len(u)!=1:break
                if u[0]<t[0]:break
                yield a[0],b[0],start,start,t[0]
                j+=2
                if not values(j,'t'):j+=1
                if values(j,'c')!=b:break
        return
    if vendor not in ('turkishairlines.com','flypgs.com','e-flypgs.com'):return
    if vendor in ('flypgs.com','e-flypgs.com'):
        # Уведомление о вылете. Дата, затем по одной строке на аэропорт.
        # Для пересадки без второй даты не восстанавливаем вторую часть.
        for i,x in rows.items():
            days=x.get('d',[])
            if len(days)!=1 or not valid(days[0]) or not (x.get('flight_date') or 13 in x.get('g',[])):continue
            start,end=values(i+2,'a'),values(i+6,'a')
            clocks,arrive=values(i+4,'t'),values(i+8,'t')
            if not (len(start)==len(end)==len(clocks)==len(arrive)==1 and start!=end and clocks[0] and arrive[0]):continue
            yield start[0],end[0],days[0],'',clocks[0]
            if not rows.get(i+10,{}).get('connection'):continue
            onward,dest=values(i+12,'a'),values(i+16,'a')
            depart,land=values(i+14,'t'),values(i+18,'t')
            last=rows.get(i+21,{})
            # Время стыковки сравниваем в одном аэропорту. Через полночь дату не угадываем.
            if (last.get('flight_date') and last.get('d')==days and onward==end and dest!=end
                    and len(dest)==len(depart)==len(land)==1 and land[0] and depart[0]>arrive[0]):
                yield onward[0],dest[0],days[0],days[0],depart[0]
    for i,x in rows.items():
        airports=x.get('a',[])
        if len(airports)!=2 or airports[0]==airports[1]:continue
        for j in range(i+1,i+5):
            times=values(j,'t')
            if len(times)!=2:continue
            days=values(j,'d') or values(i,'d') or values(i-1,'d') or values(i-2,'d') or board
            if not days and vendor=='turkishairlines.com':
                nearby=[rows[k] for k in range(i+1,j+3) if k in rows]
                columns={r['board_date'] for r in nearby if r.get('board_date')}
                if len(columns)==1 and not any(len(r.get('a',[]))==2 for r in nearby):
                    days=list(columns)
            if not days or not valid(days[0]):break
            yield airports[0],airports[1],days[0],'',times[0]
            break
