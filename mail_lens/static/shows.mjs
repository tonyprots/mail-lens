// Из тем билетов извлекаем историю заказов. Только владелец подтверждает визит.
import {leisure,groupsBy,counted,money} from './model.mjs'
import {canCorrectDate} from './corrections.mjs'

import {esc as escape} from './model.mjs'
const dayText=new Intl.DateTimeFormat('ru-RU',{year:'numeric',month:'long',day:'numeric',timeZone:'UTC'})
const dateWeekday=new Intl.DateTimeFormat('ru-RU',{weekday:'long',timeZone:'UTC'})
const day=s=>s&&Number.isFinite(Date.parse(s))?dayText.format(new Date(s)).replace(/\sг\.$/,'').replace(' ',' '):''
const joined=parts=>parts.filter(Boolean).join(' · ')
const numbers=new Intl.NumberFormat('ru-RU')
const n=v=>numbers.format(v)
const plural=new Intl.PluralRules('ru')
const events=k=>n(k)+' '+({one:'событие',few:'события',many:'событий'}[plural.select(k)]||'событий')
const stamp=e=>e.date||e.booked||''
const unknown='Жанр не указан'
const tag=e=>e.show_kind&&!['Другие события','Без категории'].includes(e.show_kind)?
  e.show_kind:({cinema:'Кино',excursion:'Экскурсии'}[e.kind]||unknown)
// В старых отчётах вместо названия иногда записано «Билет на Выставки».
// Множественное число оставляем для статистики, а в карточке описываем конкретный билет.
const ticketType=new Map([
  ['Выставки','на выставку'],['Выставка','на выставку'],['Музеи','в музей'],
  ['Театр','в театр'],['Кино','в кино'],['Экскурсии','на экскурсию'],
  ['Концерты','на концерт'],['Концерт','на концерт'],['Фестивали','на фестиваль'],
  ['Классическая музыка','на концерт классической музыки'],['Опера','на оперу'],
  ['Балет','на балет'],['Мюзиклы','на мюзикл'],['Цирк','в цирк'],
  ['Перформансы','на перформанс'],['Стендап','на стендап'],['Лекции','на лекцию'],
  ['Форумы','на форум'],
  ['Ярмарки искусства','на ярмарку искусства'],['Парки развлечений','в парк развлечений'],
  ['Рэп-баттлы','на рэп-баттл'],['Спорт','на спортивное событие'],
])
function showName(e){
  if(e.specific===false)return ''
  const title=e.title?.trim()||''
  const name=title.replace(/^(?:электронн[а-яё]*\s+)?билет[ыа]? (?:на|в) /i,'')
  if(name.toLowerCase()===tag(e).toLowerCase()||/^(?:бесплатн[а-яё]*|(?:электронн[а-яё]*\s+)?билет[ыа]?|e-?ticket)$/i.test(title))return ''
  return title
}
export function titleOf(e){
  if(!leisure(e))return e.title?.trim()||e.venue||e.provider||''
  const title=showName(e)
  if(title)return title
  const type=ticketType.get(tag(e))
  if(type)return (e.ticket_count>1?'Билеты ':'Билет ')+type
  return e.venue||'Электронный билет'
}
export function timeOf(e){
  if(!e.time||!e.end_time)return e.time||''
  const next=e.end&&e.end>e.date?' ('+day(e.end).replace(/\s\d{4}$/,'')+')':''
  return e.time+'–'+e.end_time+next
}
const place=e=>joined([e.venue===titleOf(e)?'':e.venue,e.city].filter((x,i,a)=>x&&a.indexOf(x)===i))
const button=(act,val,text)=>`<button type="button" data-act="${act}" data-val="${escape(val)}">${escape(text)}</button>`
const format=e=>e.date?joined([day(e.date),timeOf(e)]):'Письмо от '+day(e.booked)
const sorted=rows=>rows.slice().sort((a,b)=>stamp(b).localeCompare(stamp(a)))
const tickets=(r,d)=>sorted((r.events||[]).filter(e=>leisure(e)&&e.status!=='cancelled'&&
  (e.ticket||e.status!=='review')&&stamp(e)&&!['gift','missed'].includes(d[e.id]?.mark)))
const excludedTickets=(r,d)=>(r.events||[]).filter(e=>leisure(e)&&e.ticket&&['gift','missed'].includes(d[e.id]?.mark))
export const hasShows=(r,d={})=>!!(tickets(r,d).length||excludedTickets(r,d).length)
const group=(rows,key)=>groupsBy(rows,key).filter(([k])=>k).sort((a,b)=>b[1].length-a[1].length)
const upcoming=(rows,r)=>rows.filter(e=>e.date>r.asof).at(-1)
const focus=(rows,r)=>upcoming(rows,r)||rows.find(e=>e.specific!==false)||rows[0]
// Дата письма нужна только для сортировки и подписи в списке билетов без даты.
const datedTicket=e=>Boolean(e.date)&&Number.isFinite(Date.parse(e.date))
const caption=e=>joined([format(e),place(e)||e.provider])
export function latestShow(report,edits={}){
  const e=focus(tickets(report,edits).filter(datedTicket),report)
  return e?{title:titleOf(e),caption:caption(e)}:null
}
const dateButton=(e,local)=>local&&canCorrectDate(e)?button('fix-date',e.id,e.date?'Исправить дату':'Указать дату'):''
function links(e,d,r,local){
  const letter=e.sources?.find(s=>r.mailLinks?.[s])||e.sources?.[0]
  const restore=['gift','missed'].includes(d[e.id]?.mark)&&e.status!=='cancelled'&&stamp(e)
    ?button('show-restore',e.id,'Вернуть в афишу'):''
  const source=letter?button('letter',letter,'Открыть письмо'):''
  const fix=dateButton(e,local)
  return source||restore||fix?`<div class="sh-actions">${source}${restore}${fix}</div>`:''
}
function lead(e,d,r,payments,local){
  const title=e.date>r.asof?'Ближайшее событие':e.date===r.asof?'Сегодня':'Прошедшее событие'
  const date=new Date(e.date)
  const details=joined([dateWeekday.format(date),timeOf(e),place(e)||e.provider])
  const month=dayText.formatToParts(date).find(p=>p.type==='month')?.value
  const calendar=`<div class="sh-date"><strong>${date.getUTCDate()}</strong><span>${escape(month)}</span><span>${date.getUTCFullYear()}</span></div>`
  return `<section class="sh-ticket">
    <div class="sh-ticket-main">${calendar}<div class="sh-info">
      <p>${escape(joined([title,showName(e)&&tag(e)!==unknown?tag(e):'']))}</p>
      <h2>${escape(titleOf(e))}</h2><span>${escape(details)}</span>
      <details class="sh-extra" data-id="lead-${escape(e.id)}"><summary>Подробнее о билете</summary>${ticketFacts(e,r,payments)}${dateButton(e,local)}</details>
    </div></div>
    <div class="sh-stub">${links(e,d,r)}</div>
  </section>`
}
const bar=(v,max,active=false)=>`<svg width="150" height="9" viewBox="0 0 150 9" preserveAspectRatio="none" aria-hidden="true">
  <rect x="0" y="0" width="150" height="9" rx="4" fill="var(--track)"/>
  <rect x="0" y="0" width="${Math.max(1,150*v/max)}" height="9" rx="4" fill="${active?'var(--accent)':'var(--muted-blue)'}"/></svg>`

function byYear(rows,year){
  const years=groupsBy(rows,e=>e.date.slice(0,4)).sort(([a],[b])=>a.localeCompare(b))
  const max=Math.max(1,...years.map(([,a])=>a.length))
  if(years.length===1)return ''
  const list=years.map(([y,items])=>{
    const h=Math.max(3,Math.round(85*items.length/max))
    const label=escape(y+' год · '+events(items.length))
    return `<button type="button" data-act="show-year" data-val="${year===y?'':escape(y)}" aria-pressed="${year===y}" aria-label="${label}">
      <strong>${items.length}</strong><svg viewBox="0 0 40 90" aria-hidden="true" preserveAspectRatio="none">
      <rect x="2" width="36" rx="5" height="${h}" y="${89-h}" fill="${year===y||(!year&&items.length===max)?'var(--accent)':'var(--muted-blue)'}"/>
      </svg>
      <span>${escape(y)}</span></button>`
  }).join('')
  return `<section class="sh-block"><div class="sh-title"><h2>События по годам</h2>${year?button('show-year','','Все годы'):''}</div>
    <div class="sh-years">${list}</div></section>`
}
function tastes(rows,groups,kind){
  const missing=groups.find(([k])=>k===unknown)?.[1].length||0
  const known=rows.length-missing
  if(!known)return ''
  const ranks=groups.filter(([k])=>k!==unknown).map(([k,a])=>`<button type="button" aria-pressed="${k===kind}" data-act="show-kind" data-val="${escape(k===kind?'':k)}">
    <span>${escape(k)}</span><small>${a.length*100<known?'&lt;1':Math.round(100*a.length/known)} %</small><b>${n(a.length)}</b>${bar(a.length,known,k===kind||!kind)}</button>`).join('')
  const extra=missing?`<small>Жанр известен для ${n(known)} из ${n(rows.length)}. Доли рассчитаны только по событиям с известным жанром.</small>
    <button class="sh-unknown" type="button" aria-pressed="${kind===unknown}" data-act="show-kind" data-val="${kind===unknown?'':unknown}">
      ${kind===unknown?'Показать все билеты':'Показать билеты без жанра · '+n(missing)}</button>`:''
  return `<section class="sh-block"><div class="sh-title"><h2>Что выбирали</h2>${kind&&kind!==unknown?button('show-kind','','Все жанры'):''}</div>
    <div class="sh-categories">${ranks}</div>${extra}</section>`
}
const week=['Пн','Вт','Ср','Чт','Пт','Сб','Вс']
const daysLabel=v=>n(v)+' '+({one:'день',few:'дня',many:'дней'}[plural.select(v)]||'дней')

const weekdayNames=['Понедельник','Вторник','Среда','Четверг','Пятница','Суббота','Воскресенье']
const dayIndex=e=>e.date?(new Date(e.date).getUTCDay()+6)%7:-1
function weekdays(rows,selected){
  const dated=rows.filter(e=>e.date)
  if(dated.length<2)return ''
  const buckets=week.map(()=>0)
  for(const e of dated)buckets[dayIndex(e)]++
  const peak=Math.max(...buckets)
  const labels=week.map((name,i)=>{
    const count=buckets[i],height=100*count/peak
    return `<button data-act="show-day" data-val="${i===selected?'':i}" aria-pressed="${i===selected}" ${count?'':'disabled'}
      aria-label="${weekdayNames[i]} · ${events(count)}"><b>${n(count)}</b>
      <svg viewBox="0 0 42 100" preserveAspectRatio="none" aria-hidden="true">
        <rect x="3" width="36" height="100" rx="6" fill="var(--track)"/>
        <rect x="3" width="36" height="${height}" y="${100-height}" rx="6" fill="${count===peak?'var(--accent)':'var(--muted-blue)'}"/>
      </svg><span>${name}</span><span class="sh-day-name">${weekdayNames[i]}</span>
        ${bar(count,peak,true)}</button>`
  })
  const weekend=buckets[5]+buckets[6]
  const note=selected>=0?weekdayNames[selected]+' · '+events(buckets[selected]):'В выходные — '+n(weekend)+' из '+n(dated.length)
  return `<section class="sh-block"><div class="sh-title"><h2>События по дням недели</h2>${selected>=0?button('show-day','','Все дни'):''}</div>
    <div class="sh-audience">${labels.join('')}</div>
    <p>${note}. Выберите день, чтобы увидеть билеты.${dated.length<rows.length?' Учитываем только билеты с датой события.':''}</p></section>`
}

function planning(rows,r){
  const groups=[['В день события',0],['За 1–7 дней',0],['За 8–30 дней',0],['За 31 день и раньше',0]]
  const gaps=[]
  for(const e of rows){
    if(!e.date)continue
    const first=e.booked||e.sources?.map(id=>r.sources?.[id]?.date).filter(Boolean).sort()[0]
    if(!first||first>e.date)continue
    const gap=(Date.parse(e.date)-Date.parse(first))/86400000
    if(!Number.isFinite(gap))continue
    groups[gap===0?0:gap<=7?1:gap<=30?2:3][1]++
    gaps.push(gap)
  }
  if(gaps.length<2)return ''
  const largest=Math.max(...gaps)
  const labels=groups.map(([name,count])=>`<li><span>${name}</span>${count?bar(count,gaps.length,true):''}<b>${n(count)}</b></li>`)
  const note=largest?'Самое долгое ожидание — '+daysLabel(largest)+' от первого письма до события.':
    'Первое письмо о каждом из этих событий пришло в день события.'
  return `<section class="sh-block"><h2>Когда приходили билеты</h2>
    <ol class="sh-advance">${labels.join('')}</ol><p>${note}</p></section>`
}

function places(rows,selected){
  const cities=group(rows,e=>e.city)
  if(!cities.length)return ''
  const count=cities.reduce((n,[,entries])=>n+entries.length,0)
  const top=cities.map(([city,items])=>`<button data-act="show-city" data-val="${escape(city===selected?'':city)}" aria-pressed="${city===selected}">
    <span>${escape(city)}</span><b>${events(items.length)}</b>${bar(items.length,count,true)}</button>`).join('')
  return `<section class="sh-block"><div class="sh-title"><h2>События по городам</h2>${selected?button('show-city','','Все города'):''}</div>
    <div class="sh-cities">${top}</div><small>Город известен для ${n(count)} из ${n(rows.length)}. Выберите город, чтобы увидеть билеты.</small></section>`
}

function ticketFacts(e,r,payments){
  const fields=[]
  const add=(name,value)=>{if(value)fields.push(`<div><dt>${name}</dt><dd>${escape(value)}</dd></div>`)}
  const first=e.booked||e.sources?.map(id=>r.sources?.[id]?.date).filter(Boolean).sort()[0]
  add(e.ticket_file?'Дата из PDF':'Событие',e.date?joined([dateWeekday.format(new Date(e.date)),day(e.date),timeOf(e)]):'Дату события определить не удалось')
  add('Площадка',e.venue)
  add('Адрес',joined([e.city,e.address]))
  add('Сервис',e.provider)
  const gap=(Date.parse(e.date)-Date.parse(first))/86400000
  add('Билет пришёл',joined([day(first),gap===0?'в день события':gap>0?'за '+daysLabel(gap)+' до события':'']))
  for(const {amount,currency,date} of payments.get(e.id)||[]){
    add(amount<0?'Возврат':'По чеку',joined([money(Math.abs(amount),currency),day(date)]))
  }
  return `<dl class="sh-facts">${fields.join('')}</dl>`
}
function line(e,d,r,payments,local){
  const venue=place(e)
  const mark={visited:'Посещение отмечено',star:'В избранном',gift:'Для другого',missed:'Пропущено'}[d[e.id]?.mark]
  const sub=joined([showName(e)&&tag(e)!==unknown?tag(e):'',venue||e.provider,mark])
  return `<details data-id="show-${escape(e.id)}" class="sh-line"><summary><span><strong>${escape(titleOf(e))}</strong>${sub?`<small>${escape(sub)}</small>`:''}</span><span>${escape(format(e))}</span></summary>
    <div class="sh-detail">${ticketFacts(e,r,payments)}${links(e,d,r,local)}</div></details>`
}
function overview(rows,genres,visited,kind,asof){
  const future=rows.filter(e=>e.date>asof).length
  const locations=group(rows,e=>e.venue)
  let note=''
  if(kind&&locations.length&&locations[0][1].length>1){
    note=locations[0][0]+' · '+events(locations[0][1].length)
  }else if(!kind&&genres.length&&genres[0][1].length>1&&genres[0][1].length>(genres[1]?.[1].length||0)){
    note='Чаще всего — '+genres[0][0].toLocaleLowerCase('ru')+' ('+n(genres[0][1].length)+' из '+n(rows.length)+')'
  }else if(rows.length>1){
    const dated=rows.filter(e=>e.date&&day(e.date))
    const days=group(dated,e=>dateWeekday.format(new Date(e.date)))
    if(days.length&&days[0][1].length>1&&days[0][1].length>(days[1]?.[1].length||0))
      note='Самый частый день — '+days[0][0]+' ('+n(days[0][1].length)+' из '+n(dated.length)+')'
  }
  const status=joined([future?'Впереди — '+n(future):'',visited?'Посещений отмечено — '+n(visited):''])
  const first=rows.at(-1).date.slice(0,4),last=rows[0].date.slice(0,4)
  const period=first===last?first+' год':first+'–'+last
  return `<div class="sh-summary" aria-live="polite">
    <span>${escape(joined([kind||'По билетам',period]))}</span>
    <strong>${events(rows.length)}</strong>
    ${note?`<p>${escape(note)}</p>`:''}
    ${status?`<small>${escape(status)}</small>`:''}
  </div>`
}
export function shows(report,edits={},selection={},local=false){
  const payments=new Map(groupsBy(counted({operations:report.operations||[]},edits),o=>o.event))
  function journal(rows,key){
    const limit=selection.limits?.[key]||20
    const lines=rows.slice(0,limit).map(e=>line(e,edits,report,payments,local)).join('')
    const more=limit<rows.length?button('show-more',key,'Показать ещё '+n(Math.min(20,rows.length-limit))):''
    return `<div class="sh-log">${lines}${more}</div>`
  }
  const booked=tickets(report,edits)
  const all=booked.filter(datedTicket)
  const year=all.some(e=>e.date.startsWith(selection.year+'-'))?String(selection.year):''
  const rows=all.filter(e=>!year||e.date.startsWith(year+'-'))
  const buckets=group(rows,tag)
  const kind=buckets.some(([k])=>k===selection.kind)&&(selection.kind!==unknown||buckets.length>1)?selection.kind:''
  const pending=booked.filter(e=>!datedTicket(e)&&(!kind||tag(e)===kind))
  const other=pending.length?`<details class="sh-more" data-id="sh-undated"${all.length?'':' open'}><summary>Билеты без даты события · ${n(pending.length)}</summary><p>Здесь указаны даты писем. Эти билеты в статистику событий не входят.</p>${journal(pending,'pending')}</details>`:''
  const hidden=excludedTickets(report,edits)
  const excluded=hidden.length?`<details data-id="sh-hidden" class="sh-more"><summary>Для других и пропущенные · ${hidden.length}</summary>${journal(hidden,'hidden')}</details>`:''
  if(!all.length)return `<div class="sh">${other||excluded?'':'<p>В письмах не нашлось билетов на события.</p>'}${other}${excluded}</div>`
  const genreRows=rows.filter(e=>!kind||tag(e)===kind)
  const city=genreRows.some(e=>e.city&&e.city===selection.city)?selection.city:''
  const inCity=genreRows.filter(e=>!city||e.city===city)
  const weekday=Number.isInteger(selection.day)&&selection.day>=0&&inCity.filter(e=>e.date).length>1&&
    inCity.some(e=>dayIndex(e)===selection.day)?selection.day:-1
  const selected=inCity.filter(e=>weekday<0||dayIndex(e)===weekday)
  const visited=selected.filter(e=>edits[e.id]?.mark==='visited').length
  const main=focus(selected,report)
  const genres=group(selected,tag).filter(([label])=>label!==unknown)
  const summary=overview(selected,genres,visited,kind,report.asof)
  const charts=[tastes(rows,buckets,kind),weekdays(inCity,weekday),planning(selected,report),places(genreRows,city)].filter(Boolean)
  const grid=!charts.length?'':charts.length>2&&buckets.length>=7?
    `<div class="sh-pair">${charts[0]}<div class="sh-side">${charts.slice(1).join('')}</div></div>`:
    `<div class="sh-pair">${charts.join('')}</div>`
  return `<div class="sh"><div class="sh-overview">${summary}${byYear(all,year)}</div>
    ${lead(main,edits,report,payments,local)}
    ${grid}
    <section class="sh-block"><h2>${escape(joined([kind||'Все билеты',city,weekday>=0?weekdayNames[weekday]:'']))}</h2>${journal(selected,'dated')}</section>
    ${other}${excluded}</div>`
}

