// Сведения из писем подставляем только как текст. Все размеры диаграмм вычисляются из чисел.
import {ticketLetters, categoryOf, counted, effective, groupsBy, labels, leisure, nights, personal, renewals, sum, currencySymbols} from './model.mjs'

const months = 'Янв Фев Мар Апр Май Июн Июл Авг Сен Окт Ноя Дек'.split(' ')
const fullMonths = 'Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь'.split(' ')
const plural = new Intl.PluralRules('ru')
const numeric = new Intl.NumberFormat('ru-RU')
const amountFormat = new Intl.NumberFormat('ru-RU', {minimumFractionDigits:2, maximumFractionDigits:2})
const dateFormat = new Intl.DateTimeFormat('ru-RU',{day:'numeric', month:'long', year:'numeric', timeZone:'UTC'})
const compactDate = new Intl.DateTimeFormat('ru-RU',{day:'numeric', month:'long', timeZone:'UTC'})
const dayMillis = 86_400_000
const validDate = day => typeof day==='string' && /^\d{4}-\d\d-\d\d$/.test(day) && Number.isFinite(Date.parse(day))
const date = (day,short=false) => validDate(day)
  ? (short ? compactDate : dateFormat).format(new Date(day)).replace(/\sг\.$/,'').replace(' ',' ') : ''
const range = (start,end) => {
  if(!validDate(end) || start===end || !validDate(start)) return date(start)
  if(end<start)return date(start)
  return dateFormat.formatRange(new Date(start),new Date(end)).replace(/\sг\./g,'').replace(/ – /g,'–')
}
const count = (n,one,few,many) => numeric.format(n)+' '+({one,few,many}[plural.select(n)]||many)
const letters = n => count(n,'письмо','письма','писем')
const join = parts => parts.filter(Boolean).join(' · ')
import {esc} from './model.mjs'
const amount = (value, currency) => {
  if(!Number.isSafeInteger(value) || !currency) return ''
  const unit = currencySymbols.get(currency)
  return unit ? (value%100 ? amountFormat : numeric).format(value/100)+' '+unit : ''
}
const totals = rows => groupsBy(rows, r=>r.currency)
  .map(([currency,values]) => amount(sum(values),currency)).filter(Boolean).join(' + ')
const backwards = (a,b) => (b.date||'').localeCompare(a.date||'')
const byDate = (a,b) => (a.date||'').localeCompare(b.date||'')
const note = label => label ? `<p class="ml-caption">${esc(label)}</p>` : ''
const heading = label => `<h2 class="ml-title">${esc(label)}</h2>`
const display = label => `<p class="ml-display">${esc(label)}</p>`
const action = (act,label,id='') => `<button type="button" class="ml-action" data-act="${act}" data-val="${esc(id)}">${esc(label)}</button>`
const connect = '<button type="button" class="ml-action" data-go="access">Выбрать письма</button>'
const empty = (title,help,button=connect) => `<div class="ml-empty">${heading(title)}${note(help)}${button}</div>`
const line = (left,right) => `<div class="ml-row"><span>${esc(left)}</span><strong>${esc(right)}</strong></div>`
const details = (id, label, content, suffix='') => `<details class="ml-fold" data-id="ml-${esc(id)}">
  <summary><span class="ml-fold-title">${esc(label)}</span>${suffix?`<span class="ml-value">${esc(suffix)}</span>`:''}</summary>
  <div class="ml-body">${content}</div></details>`
const rowsOf = value => Array.isArray(value)?value.filter(row=>row && typeof row==='object'):[]
const safeReport = source => {
  const view = {asof:validDate(source.asof)?source.asof:'',sources:source.sources||{},
    historyComplete:source.profile?.complete===true, firstDay:source.profile?.first_received}
  for(const name of ['events','trips','operations','subscriptions','lists','documents']) {
    view[name]=rowsOf(source[name])
  }
  return view
}

function evidence(report, row, {edit='Добавить пометку', calendar=false, medical=false}={}) {
  const sources = (Array.isArray(row.sources)?row.sources:[]).slice(0,4)
    .map(key=>report.sources[key]).filter(Boolean)
  const links = sources.map(s => {
    const title = medical ? '' : String(s.subject||'')
    return `<li><span>${esc(join([s.domain,date(s.date)]))}</span>${title?`<strong>${esc(title)}</strong>`:''}</li>`
  }).join('')
  const controls = [edit && row.id ? action('edit',edit,row.id) : '',calendar && row.id ? action('calendar','В календарь',row.id) : ''].join('')
  return (links?`<ul class="ml-sources">${links}</ul>`:'')+
    (controls?`<div class="ml-actions">${controls}</div>`:'')
}

// Даты в календаре обозначают дни с письмами или билетами. Подсчёт событий ведём отдельно.
function dateGrid(items, year, caption, dayOf){
  const dates = new Set(items.map(dayOf))
  const monthViews = months.map((label,i)=>{
    const start=new Date(Date.UTC(Number(year),i,1))
    const last=new Date(Date.UTC(Number(year),i+1,0)).getUTCDate()
    const shift=(start.getUTCDay()+6)%7
    const active=[]
    const marks=Array.from({length:last},(_,index)=>{
      const current=new Date(start.getTime()+index*dayMillis).toISOString().slice(0,10)
      const cx=8+((index+shift)%7)*13
      const cy=8+Math.floor((index+shift)/7)*13
      if(dates.has(current)){
        active.push(index+1)
        return `<circle cx="${cx}" cy="${cy}" r="6.3" class="ml-bar"/>`
      }
      return `<circle cx="${cx}" cy="${cy}" r="3.1" class="ml-date-dot"/>`
    }).join('')
    const description=fullMonths[i]+(active.length?' — '+active.join(', '):' — нет событий')
    return `<div class="ml-mini" title="${esc(description)}">
      <span class="${active.length?'ml-hit':'ml-muted'}">${label}</span>
      <svg viewBox="0 0 94 82" role="img" aria-label="${esc(description)}">${marks}</svg></div>`
  })
  return `<figure class="ml-rhythm"><figcaption>${esc(caption)}</figcaption>
    <div class="ml-almanac">${monthViews.join('')}</div></figure>`
}

function spendingBars(values,currency) {
  const peak=Math.max(1,...values.map(Math.abs))
  return `<figure class="ml-rhythm"><figcaption>Расходы по месяцам</figcaption>
    <div class="ml-months">${values.map((n,i)=>{
      const h=Math.round(Math.abs(n)/peak*85)
      const label=amount(n,currency)
      const glyph=n
        ? `<rect x="4" y="${92-Math.max(2,h)}" width="32" height="${Math.max(h,2)}" rx="${Math.min(h/2,5)}" class="ml-${n<0?'refund':'bar'}"/>`
        : '<path class="ml-baseline" d="M7 91H33" stroke-width="2"/>'
      return `<div class="ml-month" title="${esc(fullMonths[i]+' '+label)}">
        <svg role="img" aria-label="${esc(label)}" viewBox="0 0 40 96" preserveAspectRatio="none">${glyph}</svg>
        <span>${months[i]}</span></div>`
    }).join('')}</div></figure>`
}

function bar(value,max){
  const n=Math.max(0,Math.min(100,max?value/max*100:0))
  return `<svg class="ml-track" aria-hidden="true" width="100%" height="8">
    <rect width="100%" height="8" rx="4" class="ml-baseline"/>
    <rect width="${n.toFixed(3)}%" height="8" rx="4" class="ml-bar"/></svg>`
}

function split(items, first, second){
  if(!second) return first
  return `<div class="ml-duo ml-${items}"><div class="ml-block">${first}</div><div class="ml-block">${second}</div></div>`
}

function priceIndex(report, edits){
  return new Map(groupsBy(counted(report,edits).filter(o=>o.event),o=>o.event))
}

// Схема соединяет только указанные в билете пункты. Город старта остаётся неизвестным, если есть только бронь.
function route(leg) {
  const air=leg.kind==='flight'
  const mode=air?'Перелёт':leg.kind==='train'?'Поезд':'Дорога'
  const vehicle=air
    ? '<path d="M0 -3 13 -2Q20 0 13 2L0 3 -8 16H-12L-9 3 -15 2 -19 7H-22L-21 0 -22 -7H-19L-15 -2 -9 -3 -12 -16H-8Z"/>'
    : '<path fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" d="M-19 9V-8H6Q12 -8 19 3V9H-19ZM-18 -1H14M-15 13H-8M7 13H14M-7 -8V-1M2 -8V-1"/>'
  const arc=air?'M13 68 Q63 19 129 16 M191 16 Q257 19 307 68':'M13 68 C40 68 64 26 129 26 M191 26 C256 26 280 68 307 68'
  return `<div class="ml-route">
    <svg viewBox="0 0 320 84" aria-hidden="true">
      <path d="${arc}" fill="none" stroke="currentColor" stroke-width="2" ${air?'stroke-dasharray="4 5"':''} stroke-linecap="round"/>
      <circle cx="13" cy="68" r="7" stroke="currentColor" stroke-width="3" fill="white"/>
      <circle cx="307" cy="68" r="8" fill="currentColor"/>
      <g transform="translate(160 ${air?17:24})" fill="currentColor">${vehicle}</g>
    </svg>
    <div class="ml-endpoints"><strong>${esc(leg.origin)}</strong><strong>${esc(leg.city)}</strong></div>
    ${note(join([mode,date(leg.date),leg.time]))}
  </div>`
}

function hotelStrip(hotel,events){
  if(!hotel || !validDate(hotel.date) || !validDate(hotel.end))return ''
  const days=(Date.parse(hotel.end)-Date.parse(hotel.date))/dayMillis+1
  if(days<2 || days>7)return ''
  const eventsByDay = new Map(groupsBy(events.filter(leisure),e=>e.date))
  const dots=Array.from({length:days},(_,index)=>{
    const iso=new Date(Date.parse(hotel.date)+index*dayMillis).toISOString().slice(0,10)
    const items=eventsByDay.get(iso)
    const caption=index===0?'Заезд':index===days-1?'Выезд':items?.map(x=>x.title).join(', ')
    return `<div class="ml-stay-day${items?' ml-excursion':''}" title="${esc(join([date(iso),caption]))}">
      <span>${Number(iso.slice(8))}</span></div>`
  })
  return `<div class="ml-stay"><div class="ml-stay-days">${dots.join('')}</div>
    <div class="ml-stay-labels"><span>Заезд</span><span>Выезд</span></div></div>`
}

function travel(report,edits){
  const eventById=new Map(report.events.map(e=>[e.id,e]))
  const costs=priceIndex(report,edits)
  const trips=report.trips.map(t=>{
    const members=(Array.isArray(t.events)?t.events:[]).map(id=>eventById.get(id)).filter(e=>e&&personal(e,edits))
    return {...t,members,prices:members.flatMap(e=>costs.get(e.id)||[])}
  }).filter(t=>t.members.length && validDate(t.date))
  const prior=trips.filter(t=>t.date<=report.asof).sort(backwards)
  const ahead=trips.filter(t=>t.date>report.asof).sort(byDate)
  const latest=prior[0]||ahead[0]
  if(!latest) {
    const singles=report.events.filter(e=>!leisure(e)&&e.status!=='cancelled')
    return singles.length
      ? empty('Есть билеты без маршрута','Для привязки нужны даты и города. Сверьте маршрут с письмом.','')
      : empty('Маршрутов пока нет','Выберите письма с билетами, бронями отелей и подтверждениями поездок.')
  }
  const mainLeg=latest.members.find(e=>e.origin && e.city && ['train','flight','transport'].includes(e.kind))
  const lastNights=nights(latest.members)
  const place=latest.city || latest.title
  const label=prior.length ? (latest.end && latest.end>report.asof?'Текущая бронь':'Последняя бронь') : 'Ближайшая бронь'
  const lead=note(label)+display(place)+
    `<p>${esc(join([range(latest.date,latest.end),lastNights?count(lastNights,'ночь','ночи','ночей'):'']))}</p>`
  const stops=latest.members.slice(0,6).map(e=>{
    const text=join([labels[e.kind],date(e.date,true),e.time,e.status==='changed'?'Перенос':''])
    return details('leg-'+e.id,e.title||labels[e.kind],note(text)+evidence(report,e),totals(costs.get(e.id)||[]))
  }).join('')
  const routes=groupsBy(trips,t=>t.city||t.title).map(([city,items])=>({
    city,items,stays:nights(items.flatMap(t=>t.members)),
  })).sort((a,b)=>b.items.length-a.items.length||b.stays-a.stays)
  const comparison=routes.slice(0,6)
  const compareNights=comparison.every(x=>x.stays>0)
  const maxNights=Math.max(1,...comparison.map(x=>x.stays))
  const ranks=comparison.map(({city,items,stays})=>{
    const subtitle=join([count(items.length,'поездка','поездки','поездок'),stays?count(stays,'ночь','ночи','ночей'):''])
    const ratio=compareNights?bar(stays,maxNights):bar(items.length,routes[0].items.length)
    return `<div class="ml-rank">${line(city,subtitle)}${ratio}</div>`
  }).join('')
  const departments=(prior.length && ahead.length)?
    heading('Следующая поездка')+line(ahead[0].city,range(ahead[0].date,ahead[0].end)):''
  const summary=latest.prices.length?line('Расходы по этой поездке',totals(latest.prices)):''
  const hotel=latest.members.find(e=>e.kind==='hotel')
  const stay=hotel&&lastNights?groupsBy(costs.get(hotel.id)||[],o=>o.currency)
    .map(([currency,rows])=>amount(Math.round(sum(rows)/lastNights),currency)).join(' + '):''
  const first=lead+(mainLeg?route(mainLeg):hotelStrip(hotel,latest.members))+summary+(stay?note('По чекам отеля в среднем '+stay+' за ночь.'):'')
  const shared=t=>t.shared_route?note('Несколько билетов на один маршрут в один день. Это могут быть билеты разных пассажиров.'):'' 
  const second=heading('План поездки')+shared(latest)+stops
  const earlier=prior.slice(1,7).map(t=>{
    const route=t.members.find(e=>e.origin && e.city)
    const title=route?route.origin+' → '+route.city:t.city||t.title
    return details('past-'+t.id,title,shared(t)+t.members.map(e=>note(join([e.title,labels[e.kind],date(e.date),e.time]))+evidence(report,e)).join(''),range(t.date,t.end))
  }).join('')
  const itinerary=earlier?`<div class="ml-block">${heading('Предыдущие поездки')}${earlier}</div>`:''
  return split('trip',first,second)+departments+itinerary+(trips.length>1
    ?`<div class="ml-block">${heading(compareNights?'Ночи в отелях':'По направлениям')}${ranks}${note('По билетам и броням за весь период, включая будущие поездки.')}</div>`:'')
}
function culture(report,edits){
  const events=report.events.filter(e=>leisure(e)&&personal(e,edits)&&validDate(e.date))
  const past=events.filter(e=>e.date<=report.asof).sort(backwards)
  const future=events.filter(e=>e.date>report.asof).sort(byDate)
  const tentative=report.events.filter(e=>leisure(e)&&e.status==='review'&&validDate(e.date)&&e.time
    &&!['gift','missed'].includes(edits[e.id]?.mark)&&e.sources?.some(k=>report.sources[k]?.body&&report.sources[k].date<=e.date))
    .sort(backwards).slice(0,5)
  const uncertain=tentative.length?`<div class="ml-block">${heading('Возможные даты событий')}
    ${note('В текстах есть дата и время, но не все детали совпали. Откройте запись для сверки с письмом.')}
    ${tentative.map(e=>details('guess-'+e.id,e.title||labels[e.kind],evidence(report,e),join([date(e.date),e.time]))).join('')}</div>`:''
  const clues=ticketLetters(report,edits)
  const messages=clues.slice(0,8).map(({event,letter})=>details('letter-'+event.id,
    letter.subject.match(/[«“"]([^»”"]{2,85})[»”"]/)?.[1]||letter.subject||event.title,evidence(report,event),date(letter.date))).join('')
  const pending=messages?`<div class="ml-block">${heading('Письма о билетах')}${note('Рядом с темой указана дата письма. Данных недостаточно, чтобы показать событие в календаре.')}${messages}</div>`:''
  if(!events.length&&clues.length){
    const sources=groupsBy(clues,x=>x.letter.domain).sort((a,b)=>b[1].length-a[1].length)
    const year=clues[0].letter.date.slice(0,4)
    const list=clues.filter(x=>x.letter.date.startsWith(year))
    const recent=note('Последнее письмо о билете')+display(clues[0].letter.subject.match(/[«“"]([^»”"]{2,85})[»”"]/)?.[1]||clues[0].letter.domain||labels[clues[0].event.kind])+
      note(date(clues[0].letter.date))+sources.slice(0,4).map(([domain,items])=>line(domain||'Отправитель',letters(items.length))).join('')
    return split('culture',recent,dateGrid(list,year,'Когда приходили письма в '+year+' году',x=>x.letter.date))+uncertain+pending
  }
  if(!events.length&&uncertain)return uncertain
  if(!events.length) return empty('Билетов в этих письмах нет','Попробуйте поиск по темам «кино», «спектакль», «экскурсия» или «электронный билет».')
  const prices=priceIndex(report,edits)
  const recent=past[0]||future[0]
  const year=recent.date.slice(0,4)
  const season=events.filter(e=>e.date.startsWith(year))
  const groups=groupsBy(season,e=>e.kind).sort((a,b)=>b[1].length-a[1].length)
  const visited=season.filter(e=>edits[e.id]?.mark==='visited').length
  const byType=groups.map(([kind,items])=>line(kind==='excursion'?'Экскурсии':labels[kind],
    kind==='cinema'?count(items.length,'сеанс','сеанса','сеансов'):count(items.length,'событие','события','событий'))).join('')
  const calendar=dateGrid(season,year,'Дни с билетами за '+year+' год',e=>e.date)
  const intro=note(past.length?'Последний билет':'Ближайшее событие')+display(recent.title)+
    `<p>${esc(join([labels[recent.kind],recent.city,date(recent.date),recent.time]))}</p>`+
    `<div class="ml-actions">${action('edit',edits[recent.id]?.mark?'Изменить пометку':'Отметить посещение',recent.id)}</div>`
  const legend=note(visited?'Вы отметили посещений — '+numeric.format(visited)+'.':'Отметьте, где вы побывали.')
  const cards=(list,key)=>list.slice(0,6).map(e=>{
    const info=join([e.city,labels[e.kind],e.time,totals(prices.get(e.id)||[]),e.status==='changed'?'Перенос':''])
    return details(key+e.id,e.title,note(info)+evidence(report,e,{edit:'Изменить пометку'}),date(e.date))
  }).join('')
  return split('culture',intro+byType,calendar+legend)+
    (future.length?`<div class="ml-block">${heading('Впереди')}${cards(future,'upcoming')}</div>`:'')+
    (past.length?`<div class="ml-block">${heading('Недавние события')}${cards(past,'recent')}</div>`:'')+uncertain+pending
}

function operationList(report,rows){
  return rows.slice(0,8).map(o=>details('op-'+o.id,o.title,
    note(date(o.date)) + evidence(report,o,{edit:'Изменить категорию'}),amount(o.amount,o.currency))).join('')+
    (rows.length>8 ? note('Остальные операции можно найти через поиск.') : '')
}

function money(report,edits,year,basis,currency){
  const all=counted(report,edits).filter(o=>validDate(effective(o,basis))&&Number.isSafeInteger(o.amount))
  const period=String(year||report.asof?.slice(0,4)||'')
  const eligible=all.filter(o=>effective(o,basis).startsWith(period))
  const unit=currency||eligible[0]?.currency||'RUB'
  const rows=eligible.filter(o=>o.currency===unit)
  if(!rows.length) {
    if(all.length)return empty('За этот год нет сумм в выбранной валюте','Выберите другой год или валюту.','')
    return empty('Нет подтверждённых сумм','В темах писем цена бывает редко. Включите разбор текстов уже прочитанных чеков и писем об оплате.')
  }
  const expenses=rows.filter(o=>o.amount>0)
  const returns=rows.filter(o=>o.amount<0)
  const monthly=Array(12).fill(0)
  for(const payment of rows) monthly[Number(effective(payment,basis).slice(5,7))-1]+=payment.amount
  const peak=Math.max(0,...monthly)
  const lead=note('По чекам за '+period+' год')+display(amount(sum(rows),unit))+
    (returns.length ? line('Покупки',amount(sum(expenses),unit))+line('Возвраты',amount(-sum(returns),unit)) : '')+
    (peak>0 ? note('Самый дорогой месяц — '+fullMonths[monthly.indexOf(peak)].toLowerCase()+'. По чекам '+amount(peak,unit)+'.') : '')+
    `<div class="ml-actions">${action('csv','Скачать таблицу за год')}</div>`
  const chart=spendingBars(monthly,unit)
  const monthRows=groupsBy(rows,o=>Number(effective(o,basis).slice(5,7))-1)
    .sort(([i],[j])=>i-j).map(([m,items])=>line(fullMonths[m],amount(sum(items),unit))).join('')
  const rule=note((basis==='event'?'Для билетов и броней берём дату события, для остальных трат — дату оплаты.':'Суммы сгруппированы по датам оплаты.')+
    (monthly.some(n=>n<0)?' Зелёным отмечены месяцы, в которые возвраты превысили траты.':''))
  const categories=groupsBy(rows,o=>categoryOf(o,edits)||'Другое')
    .map(([key,items])=>({key,items,total:sum(items)})).sort((a,b)=>b.total-a.total)
  const max=Math.max(1,...categories.map(x=>Math.abs(x.total)))
  const ranks=categories.slice(0,8).map(({key,items,total},i)=>
    `<div class="ml-rank">${details('cat-'+i,key,operationList(report,items),amount(total,unit))}${bar(Math.abs(total),max)}</div>`
  ).join('')
  const pending=report.operations.filter(o=>o.status==='pending' && o.amount<0 && o.currency===unit &&
    o.date?.startsWith(period) && !edits[o.id]?.mark && edits[o.refund_of]?.mark!=='hide')
  const matches=report.trips.filter(t=>t.shared_route).flatMap(t=>{
    const candidates=expenses.filter(o=>t.events.includes(o.event))
    return groupsBy(candidates,o=>o.date+'|'+o.amount).map(([,same])=>same)
      .filter(same=>same.length>1&&new Set(same.map(o=>o.event)).size>1&&same.some(o=>edits[o.id]?.mark!=='checked'))
      .map(same=>details('similar-'+same[0].id,'Похожие оплаты билетов в один день',
        note('Обе суммы учтены. Сверьте с банком. Если операция одна, откройте повтор, нажмите «Изменить категорию» и выберите «Исключить из расчёта». У разных пассажиров могут быть одинаковые билеты.')+
        operationList(report,same),totals(same)))
  }).join('')
  const pendingInfo=pending.length?details('pending','Ожидаемые возвраты',note('Эти суммы ещё не вычтены. Сверьте зачисление с банком.')+
    operationList(report,pending),amount(-sum(pending),unit)):''
  return split('cash',lead,chart+details('months','Суммы по месяцам',monthRows+rule))+
    `<div class="ml-block">${heading('По категориям')}${ranks}</div>`+matches+pendingInfo
}

function calendarMarks(today,items){
  if(!validDate(today))return ''
  const first=new Date(today)
  const shift=(first.getUTCDay()+6)%7
  const end=new Date(first.getTime()+29*dayMillis).toISOString().slice(0,10)
  const due=new Map(groupsBy(items,p=>p.next_date))
  const days=['Пн','Вт','Ср','Чт','Пт','Сб','Вс']
  const content=Array.from({length:30},(_,i)=>{
    const current=new Date(first.getTime()+i*dayMillis)
    const key=current.toISOString().slice(0,10)
    const bills=due.get(key)
    const label=bills?date(key)+' — '+totals(bills):date(key)
    return `<span class="ml-day${bills?' ml-due':''}" title="${esc(label)}" aria-label="${esc(label)}">${current.getUTCDate()}</span>`
  }).join('')
  return `<figure class="ml-month-grid"><figcaption>${esc(range(today,end))}</figcaption>
    <div class="ml-week">${days.map(d=>`<span>${d}</span>`).join('')}${'<span aria-hidden="true"></span>'.repeat(shift)}${content}</div>
    </figure>`
}

function bill(report,item){
  const cycle=new Map([['month',' в месяц'],['year',' в год'],['week',' в неделю']]).get(item.cycle)||''
  const price=amount(item.amount,item.currency)
  const previous=amount(item.previous_amount,item.currency)
  const changed=previous&&price&&item.amount!==item.previous_amount
    ? 'Цена изменилась с '+previous+' до '+price+'.' : ''
  const signal=(item.sources||[]).map(id=>report.sources[id]?.date).filter(Boolean).sort().at(-1)
  const due=item.status==='cancelled'?'Продление отменено':item.status==='trial'?'Пробный период':
    date(item.next_date)?(item.next_estimated?'По расчёту ':'Следующее списание ')+date(item.next_date):'Дату продления стоит уточнить'
  const deadline=item.status!=='cancelled' && validDate(item.cancel_by)?'Отказ до '+date(item.cancel_by)+'.':''
  const reminder=item.cancel_by||item.next_date||item.access_until
  const label=price?price+cycle:'Цена неизвестна'
  const body=note([changed,item.possible_duplicate?'Возможно, есть похожий тариф.':'',item.action].filter(Boolean).join(' '))+note(signal?'Последнее письмо от '+date(signal)+'.':'')+
    evidence(report,item,{edit:'Принять решение',calendar:item.status!=='cancelled'&&validDate(reminder)&&reminder>=report.asof})
  return `<div class="ml-bill">${details('bill-'+item.id,item.title,body,label)}${note([due,deadline].filter(Boolean).join('. '))}</div>`
}

function subscriptions(report,edits){
  if(!report.subscriptions.length)return empty('В письмах пока нет сведений о подписках','Попробуйте найти уведомления о списании, продлении или конце пробного периода.')
  const current=report.subscriptions.filter(x=>x.status!=='cancelled')
  const upcoming=renewals(report).sort((a,b)=>a.next_date.localeCompare(b.next_date))
  const sortByNext=(a,b)=>(a.next_date||'9999').localeCompare(b.next_date||'9999')
  const known=current.filter(s=>s.status==='active').sort(sortByNext)
  const unclear=current.filter(s=>s.status!=='active').sort(sortByNext)
  const closed=report.subscriptions.filter(x=>x.status==='cancelled')
  const show=items=>items.slice(0,8).map(x=>bill(report,x)).join('')
  const next=upcoming[0]
  const higher=known.filter(s=>s.previous_amount>0 && s.amount>s.previous_amount && s.currency)
  let lead=next?note('Ближайшие 30 дней')+display(totals(upcoming))+
    `<p>${esc('Ближайшее списание — '+date(next.next_date)+'. '+next.title+', '+amount(next.amount,next.currency)+'.')}</p>`+
    note('В сумме только продления с явной датой и ценой в письме.'):
    note('Ближайшие 30 дней')+heading('Точных сумм продления пока нет')+
    note('Проверьте даты и условия продления в кабинете сервиса.')
  if(next && validDate(next.cancel_by)&&next.cancel_by>=report.asof){
    lead+=`<div class="ml-actions">${action('calendar','Напомнить об отказе '+date(next.cancel_by,true),next.id)}</div>`
  }
  if(higher.length){
    const first=higher[0]
    const difference=first.amount-first.previous_amount
    const twelve=first.cycle==='month'?' Если цена не изменится, за 12 месяцев разница составит '+amount(12*difference,first.currency)+'.':''
    lead+=`<div class="ml-block">${line(first.title+' · прежняя цена',amount(first.previous_amount,first.currency))}
      ${bar(first.previous_amount,first.amount)}${line('Новая цена',amount(first.amount,first.currency))}${bar(first.amount,first.amount)}
      ${note('Тариф вырос на '+amount(difference,first.currency)+'.'+twelve)}</div>`
  }
  const primary=current.length?split('bills',lead,next?calendarMarks(report.asof,upcoming):''):''
  const active=known.length?`<div class="ml-block">${heading('Продления по письмам')}${show(known)}</div>`:''
  const possible=unclear.length?`<div class="ml-block">${heading('Уточнить условия')}${show(unclear)}</div>`:''
  const ended=closed.length?details('closed','Отменённые продления',show(closed),numeric.format(closed.length)):''
  return primary+active+possible+ended+note('Пометка останется в обзоре. Отключить автопродление можно в личном кабинете сервиса.')
}
function newsletters(report,edits){
  const lists=report.lists.filter(x=>Number.isSafeInteger(x.count)&&x.count>0)
  if(!lists.length) return empty('Подходящих выпусков пока нет','Выберите папку с рассылками или поищите «дайджест», «акции» и «новости».')
  const volume=rows=>rows.reduce((n,x)=>n+x.count,0)
  const total=volume(lists)
  const cutoff=report.asof?new Date(Date.parse(report.asof)-89*dayMillis).toISOString().slice(0,10):''
  const hasRecent=lists.every(x=>Number.isSafeInteger(x.recent)&&x.recent>=0&&x.recent<=x.count)
  const current=lists.filter(x=>hasRecent?x.recent>0:cutoff&&x.last>=cutoff)
  const selected=lists.filter(x=>edits[x.id]?.mark==='check')
  const risk=lists.filter(x=>x.protected>0)
  const periodCount=x=>hasRecent?x.recent:x.count
  const recentVolume=items=>items.reduce((n,x)=>n+periodCount(x),0)
  const kind=groupsBy(lists,x=>x.kind||'Выпуски').map(([label,rows])=>[label,recentVolume(rows)]).filter(([,n])=>n)
    .sort((a,b)=>b[1]-a[1])
  const breakdown=kind.map(([label,n])=>
    `<div class="ml-rank">${line(label,letters(n))}${bar(n,recentVolume(lists))}</div>`).join('')
  const lastPeriod=lists.every(x=>Number.isSafeInteger(x.previous)&&x.previous>=0)?
    lists.reduce((n,x)=>n+x.previous,0):null
  const delta=recentVolume(lists)-(lastPeriod||0)
  const comparison=report.historyComplete && validDate(report.firstDay) && (Date.parse(report.asof)-Date.parse(report.firstDay))>=179*dayMillis
  const change=comparison&&hasRecent&&lastPeriod&&delta?note('На '+letters(Math.abs(delta))+(delta>0?' больше':' меньше')+', чем за предыдущие 90 дней.'):''
  const summary=note(hasRecent?'От рассылок за 90 дней':'От рассылок за весь период')+
    display(letters(hasRecent?recentVolume(lists):total))+change+
    note('Рассылок за весь период — '+numeric.format(lists.length)+'. Со свежими выпусками — '+numeric.format(current.length)+'.')
  const head=split('news',summary,breakdown)
  const volumeLabel=selected.length?heading('Вы выбрали для отписки')+line(count(selected.length,'рассылка','рассылки','рассылок'),letters(volume(selected)))+
    note('Столько писем пришло от них за весь период. Отписаться можно у самого отправителя.'):''
  const domain=s=>String(s.title||'').split('@').at(-1)||'Отправитель'
  const value=s=>current.length?periodCount(s):s.count
  function stream(s){
    const mark=edits[s.id]?.mark
    const tag=mark==='keep'?'Оставить':mark==='check'?'Выбрано для отписки':mark==='done'?'Проверено':''
    const alerts=s.protected?note('С этого адреса приходят и служебные письма. Проверьте примеры, прежде чем скрывать весь адрес.'):''
    const caption=join([String(s.title).includes('@')?s.title:'',s.kind,s.last?'Последнее письмо '+date(s.last):''])
    return note(caption)+(hasRecent?note('За весь период — '+letters(s.count)+'.'):'')+alerts+note(tag)+evidence(report,s,{edit:'Оставить или отписаться'})
  }
  const main=current.length?current:lists
  const senders=groupsBy(main,domain).map(([title,items])=>({
    title,items,total:items.reduce((n,r)=>n+value(r),0),
  })).sort((a,b)=>b.total-a.total)
  const rankings=senders.slice(0,8).map(({title,items,total})=>{
    const id=items[0].id
    const content=items.length===1 ? stream(items[0]) : items.slice(0,12).map(r=>
      details('stream-'+r.id,join([r.kind,date(r.last)]),stream(r),letters(value(r)))).join('')
    return `<div class="ml-rank">${details('news-'+id,title,content,letters(total))}${bar(total,senders[0].total)}</div>`
  }).join('')
  const currentRows=heading(current.length?'Кто пишет чаще':'Старые рассылки')+
    note(hasRecent&&current.length?'По числу выпусков за последние 90 дней.':'По числу выпусков за весь период.')+rankings
  const protectedInfo=risk.length?note('У части рассылок и служебных уведомлений общий адрес. Проверьте примеры перед блокировкой.'):''
  return head+volumeLabel+`<div class="ml-block">${currentRows}${protectedInfo}</div>`
}

function health(report,edits) {
  const docs=report.documents.filter(doc=>edits[doc.id]?.mark!=='other')
  if(!docs.length)return empty('В этом разделе пока нет документов','Выберите письма из клиники или лаборатории. Даты и наличие вложений появятся здесь.')
  const actual=doc=>doc.date||doc.received
  const items=docs.filter(doc=>validDate(actual(doc))).sort((a,b)=>actual(b).localeCompare(actual(a)))
  const upcoming=items.filter(d=>d.status!=='cancelled'&&d.date>report.asof).reverse()
  const recent=items.filter(d=>d.status!=='cancelled'&&actual(d)<=report.asof)
  const next=upcoming[0]||recent[0]
  const year=items.find(doc=>doc.status!=='cancelled'&&doc.received)?.received?.slice(0,4)
  const received=items.filter(d=>d.received?.startsWith(year)&&d.status!=='cancelled')
  const intro=next
    ? note(upcoming.length?'Ближайшая запись':'Последний документ')+
      display(next.title)+`<p>${esc(next.date?date(next.date):'Письмо от '+date(next.received))}</p>`+
      note(next.attachment?'В письме есть вложение. Откройте его в Почте.':''):''
  const chart=received.length?dateGrid(received,year,'Письма с документами за '+year+' год',d=>d.received):''
  const chosen=docs.filter(doc=>edits[doc.id]?.mark==='doctor')
  const byDate=items.slice(0,8).map(doc=>{
    const description=join([doc.status==='cancelled'?'Отмена':'',doc.title,doc.attachment?'Есть вложение':''])
    const caption=doc.date?date(doc.date):'Письмо от '+date(doc.received)
    return details('doc-'+doc.id,description,
      note(doc.date?'Письмо пришло '+date(doc.received)+'.':'Сверьте дату приёма или исследования с письмом.')+
      evidence(report,doc,{edit:'Чей документ',medical:true}),caption)
  }).join('')
  return split('health',intro,chart)+`<div class="ml-block">${heading('Документы и записи')}${byDate}</div>`+
    `<div class="ml-block">${heading('Список для врача')}
      ${chosen.length ? line('Вы выбрали',count(chosen.length,'документ','документа','документов'))+
        `<div class="ml-actions">${action('doctor','Посмотреть список')}</div>` : note('Откройте запись, проверьте, кому она принадлежит, и выберите «В список для врача».')}
      ${note('Через 5 минут бездействия личный раздел закроется.')}</div>`
}

export function sectionView({name,report,edits={},year,basis='event',currency}={}){
  const closed=name==='health' && report?.mode!=='health'
  const wrap=html=>`<div class="ml-section">${html}</div>`
  if(closed)return wrap(empty('Личные документы','Приёмы, исследования и письма из клиник соберём отдельно от общего обзора. Выберите медицинские письма, когда будете готовы.',
    action('medical','Выбрать медицинские письма')))
  if(report?.mode==='health' && name!=='health')return ''
  const data=safeReport(report||{})
  const choices={life:travel,film:culture,money,subscriptions,lists:newsletters,health}
  if(!Object.hasOwn(choices,name))return ''
  return wrap(choices[name](data,edits,year,basis,currency))
}
