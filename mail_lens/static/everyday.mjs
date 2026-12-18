// Считаем поездки и заказы отдельно от фискальных чеков.
import {brandMark as storeLogo} from './brands.mjs'
import {cityArt} from './art.mjs'
import {groupsBy,counted,categoryOf} from './model.mjs'
import {inRubles} from './exchange.mjs'

import {esc} from './model.mjs'
const n=v=>v.toLocaleString('ru-RU',{maximumFractionDigits:1})
const rules=new Intl.PluralRules('ru')
const num=(v,a,b,c)=>n(v)+' '+({one:a,few:b,many:c}[rules.select(v)]||c)
export const rides=v=>num(v,'поездка','поездки','поездок')
export const orders=v=>num(v,'заказ','заказа','заказов')
const distance=km=>km<1?n(Math.round(km*1000))+' м':n(km)+' км'
const monthNames='Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь'.split(' ')
const short='янв фев мар апр май июн июл авг сен окт ноя дек'.split(' ')
const nights=['Ночью','Утром','Днём','Вечером']
const money=v=>(v/100).toLocaleString('ru-RU',{minimumFractionDigits:v%100?2:0,maximumFractionDigits:2})+' ₽'
const sum=(list,field)=>list.reduce((v,r)=>v+r[field],0)
export const duration=mins=>[mins>=60?Math.floor(mins/60)+' ч':'',mins%60?mins%60+' мин':''].filter(Boolean).join(' ')
const group=(list,key)=>groupsBy(list,key).map(([title,g])=>({title,count:g.length})).sort((a,b)=>b.count-a.count)
const buckets=(list,size,key)=>{const a=Array(size).fill(0);for(const row of list)a[key(row)]++;return a}
function rideMetrics(selected){
  const priced=inRubles(selected.filter(t=>t.amount>0&&t.currency)).items
  const km=selected.filter(t=>t.meters>0),times=selected.filter(t=>t.minutes>0)
  const days=new Map()
  for(const t of selected)days.set(t.date,(days.get(t.date)||0)+1)
  return {selected,priced,days:days.size,ridePeak:Math.max(0,...days.values()),spent:sum(priced,'amount'),
    distance:sum(km,'meters')/1000,distanceCount:km.length,minutes:sum(times,'minutes'),timeCount:times.length}
}
// В разделе «Такси» у частичных сумм есть знаменатель. В историях и на
// открытках без такой подписи допустимы только полные итоги за год.
export function taxiTotals(activity){
  const count=activity?.all?.length
  return {
    minutes:count&&activity.timeCount===count?activity.minutes:0,
    distance:count&&activity.distanceCount===count?activity.distance:0,
  }
}
export function activity(r,year=r.asof.slice(0,4),month=''){
  const shops=(r.marketOrders||[]).filter(s=>s.year===year&&s.count>0).sort((a,b)=>b.count-a.count||a.title.localeCompare(b.title,'ru'))
  const all=(r.taxiRides||[]).filter(t=>t.date.startsWith(year+'-')&&t.date<=r.asof)
  if(!all.length&&!shops.length)return null
  const months=buckets(all,12,r=>Number(r.date.slice(5,7))-1)
  const index=Number(month)-1
  const selected=months[index]?all.filter(r=>Number(r.date.slice(5,7))===index+1):all
  const typed=selected.filter(t=>t.type)
  const classes=group(typed,t=>t.type)
  const known=selected.filter(t=>Number.isInteger(t.hour)&&t.hour>=0&&t.hour<24)
  const hours=buckets(known,4,r=>Math.floor(r.hour/6))
  const enoughForChart=rows=>rows.length*10>selected.length*9
  const hasHeadersOnly=selected.some(t=>r.sources?.[t.source]?.body===false)
  return {year,all,months,month:months[index]?index:-1,shops,classes,hours,...rideMetrics(selected),
    showHours:enoughForChart(known),showFares:enoughForChart(typed),
    classCount:typed.length,hourCount:known.length,hasHeadersOnly,
    orderCount:sum(shops,'count'),peak:months.indexOf(Math.max(...months))}
}

export function cabArt(){
  const wheels=[134,365].map(x=>`<circle cx="${x}" cy="197" r="37" fill="#192849"/><circle cx="${x}" cy="197" r="22" fill="#f3f6ff"/><circle cx="${x}" cy="197" r="10" fill="#93b3eb"/>`).join('')
  return `<svg class="ev-cab" viewBox="0 0 510 248" aria-hidden="true">
    <circle cx="413" cy="58" r="44" fill="#ffe784"/>
    <path d="M22 208v-85h50V49h40v74h42V86h48v36h117V73h43v64h54v-35h47v106" fill="#bcd8ff"/>
    <path d="M79 72h24m-24 13h24m-24 13h24m220-5h34m-34 13h34m66 13h32m-32 13h32" stroke="#edf7ff" stroke-width="6" stroke-dasharray="7 5"/>
    <path d="M27 229h456" stroke="#9ebee9" stroke-width="9" stroke-linecap="round"/>
    <path d="M197 61l7-21q2-6 10-6h36q7 0 9 6l7 21" fill="#ffb400"/>
    <path d="M211 45h43" stroke="#192849" stroke-width="8" stroke-dasharray="7"/>
    <path d="M45 178l8-40q2-9 12-10l41-7 51-53q11-10 35-10h78q20 1 36 15l53 49 63 13q28 5 31 30l4 24q1 14-13 14H59q-20 0-14-25" fill="#ffcd12"/>
    <path d="M53 182l402-1 2 11q0 12-16 12H59q-17 0-14-12Z" fill="#f4a500"/>
    <path d="M130 121l40-41q6-7 19-7h29v48zm102 0V73h39q13 0 24 11l38 37z" fill="#1e3d7a"/>
    <path d="M192 74l-42 46h24l39-46m45 0-24 29v17h12l34-44-10-2" fill="#4579cf"/>
    <path d="M50 147h22l-5 18H46" fill="#e94a29"/><path d="M418 148h28l6 17h-25z" fill="white"/>
    <path d="M45 190h35m338 0h38" stroke="#223452" stroke-width="11" stroke-linecap="round"/>
    <path d="M188 147h108m-96 12h108" stroke="#162b52" stroke-width="12" stroke-dasharray="12"/>
    ${wheels}</svg>`
}
const hasTrend=s=>s.count>1&&s.months?.filter(v=>v>0).length>1
const oneMonth=s=>hasTrend(s)?'':monthNames[s.months?.findIndex(v=>v>0)]||''
function shopMonths(s,series='заказы'){
  if(!hasTrend(s))return ''
  const max=Math.max(1,...s.months)
  return `<div class="ev-spark" role="img" aria-label="${esc(s.title)} · ${series} · ${s.months.map((v,i)=>short[i]+' '+n(v)).join(', ')}">
    ${s.months.map((v,i)=>`<div title="${monthNames[i]} · ${v}"><b>${v||''}</b>
      <svg viewBox="0 0 24 48" preserveAspectRatio="none" aria-hidden="true"><rect width="24" height="${v?46*v/max:2}" y="${v?48-46*v/max:46}" rx="3" fill="currentColor" opacity="${v?1:.24}"/></svg>
      <span>${short[i][0].toUpperCase()}<span class="ev-month-end">${short[i].slice(1)}</span></span></div>`).join('')}</div>`
}
const letterDay=new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'long',year:'numeric',timeZone:'UTC'})
const messageDate=day=>letterDay.format(new Date(day)).replace(/\sг\.$/,'').replace(' ',' ')
const deliveryLabels=new Map([['accepted','Заказ принят'],['delayed','Доставку перенесли'],['delivered','Ozon сообщил о доставке']])
function orderTimeline(checks,updates,report){
  const notices=updates.filter(x=>deliveryLabels.has(x.status)&&report.sources?.[x.source]?.date===x.date&&x.date<=report.asof)
  if(!notices.length)return ''
  const receipts=checks.map((item,i)=>({...item,label:checks.length===1?'Чек':
    checks.length===2?(i?'Второй чек':'Первый чек'):'Чек '+(i+1)}))
  const rows=[...notices,...receipts].sort((a,b)=>a.date.localeCompare(b.date)).map(item=>{
    const day=messageDate(item.date)
    const text=deliveryLabels.get(item.status)||item.label
    return `<li class="${item.status?'oz-status':'oz-letters'}">
      <div><span>${esc(text)}</span><time datetime="${esc(item.date)}">${day}</time></div>
      <button data-act="letter" data-val="${esc(item.source)}" aria-label="Письмо Ozon от ${day} · ${esc(text)}">Письмо</button>
    </li>`
  }).join('')
  return `<div class="oz-receipt-row"><ol class="oz-timeline" role="list" aria-label="Письма об одном заказе">${rows}</ol></div>`
}
export function ozonReceiptRows(groups,report,withDelivery=false){
  const rows=groups.slice().sort((a,b)=>b.date.localeCompare(a.date)).map(group=>{
    const items=group.sources.map(source=>({source,date:report.sources?.[source]?.date}))
      .filter(x=>x.date&&x.date<=report.asof).sort((a,b)=>a.date.localeCompare(b.date))
    if(!items.length)return ''
    if(withDelivery&&group.updates?.length){
      const timeline=orderTimeline(items,group.updates,report)
      if(timeline)return timeline
    }
    const days=new Map(items.map(({date})=>[date,messageDate(date)]))
    const dates=[...days].map(([day,label])=>`<time datetime="${esc(day)}">${label}</time>`).join('')
    const letters=items.map(({source,date},i)=>{
      const label=items.length>1?'Письмо '+(i+1):'Открыть письмо'
      return `<button data-act="letter" data-val="${esc(source)}" aria-label="${label} с чеком Ozon от ${days.get(date)}">${label}</button>`
    }).join('')
    return `<div class="oz-receipt-row"><div>${dates}</div><div class="oz-letters">${letters}</div></div>`
  }).join('')
  return rows?`<div class="oz-receipts">${rows}</div>`:''
}
function orderLetters(report,year){
  const groups=report?.ozonOrders?.filter(o=>o.date.startsWith(year+'-')&&o.date<=report.asof)
  if(!groups?.length)return ''
  const rows=ozonReceiptRows(groups,report,true)
  const label=groups.some(g=>g.updates?.length)?'Чеки и доставка':'Чеки по заказам'
  return rows?`<details data-id="ozon-orders-${esc(year)}"><summary>${label}</summary>
    ${rows}</details>`:''
}
export function shopRows(shops,chart=false,report){
  return shops.filter(s=>s.count>0).map(s=>{
    const month=chart&&oneMonth(s)
    const label=month?`<small>${month}</small>`:''
    return `<div class="ev-shop-wrap"><div class="ev-shop">${storeLogo(s.title)}<strong>${esc(s.title)}</strong><span>${orders(s.count)}${label}</span></div>
      ${chart?shopMonths(s):''}${s.title==='Ozon'?orderLetters(report,s.year):''}</div>`
  }).join('')
}
const rentals=v=>num(v,'аренда','аренды','аренд')
function highlightsOf(a,rental=false){
  const count=a.selected.length
  const label=(title,known)=>known===count?title:title+' · '+n(known)+' из '+n(count)
  const parts=[]
  if(count)parts.push([rental?rentals(count):rides(count),count>1?'за '+num(a.days,'день','дня','дней'):fullDay.format(new Date(a.selected[0].date))])
  if(a.spent)parts.push([money(a.spent),label('Стоимость',a.priced.length)])
  if(a.distance)parts.push([distance(a.distance),label('Расстояние',a.distanceCount)])
  if(a.minutes)parts.push([duration(a.minutes),label(rental?'Время аренды':'Время в пути',a.timeCount)])
  return parts.map(([v,text])=>`<div><strong>${v}</strong><small>${text}</small></div>`).join('')
}
function rideInfo(a,rental=false){
  const single=a.selected.length===1&&a.selected[0]
  const tariff=single?.type?`<span>${esc(single.type)}</span>`:''
  const button=single?.source?`<button data-act="letter" data-val="${esc(single.source)}">${rental?'Открыть письмо':'Открыть отчёт'}</button>`:''
  const action=button||tariff?`<div class="actions">${tariff}${button}</div>`:''
  return `<div class="ev-numbers">${highlightsOf(a,rental)}</div>${action}`
}
function graph(a){
  if(a.months.filter(Boolean).length<2)return ''
  const peak=Math.max(1,...a.months)
  return `<section class="ev-box ev-year"><div class="row"><h2>Поездки на такси по месяцам</h2>${a.month>=0?'<button data-act="cab-month" data-val="">Весь год</button>':''}</div>
    <div class="ev-months">${a.months.map((v,i)=>`<button data-act="cab-month" data-val="${i===a.month?'':i+1}" aria-pressed="${i===a.month}" aria-label="${monthNames[i]} · ${rides(v)}" ${v?'':'disabled'}>
    <b>${v||'–'}</b><svg viewBox="0 0 36 112" preserveAspectRatio="none" aria-hidden="true"><rect width="36" rx="6" height="${110*v/peak}" y="${110-110*v/peak}" fill="currentColor"/></svg><span>${short[i]}</span></button>`).join('')}</div>
    <small>${a.month>=0?monthNames[a.month]+' · '+rides(a.selected.length)+'. Нажмите ещё раз, чтобы вернуться к году.':'Выберите месяц, чтобы посмотреть поездки за этот период.'}</small></section>`
}
function distribution(title,rows,total){
  rows=rows.filter(r=>r.count>0)
  if(!rows.length||total<2)return ''
  const max=Math.max(...rows.map(r=>r.count))
  return `<section class="ev-box"><h2>${title}</h2>${rows.map(r=>`<div class="ev-line"><span>${esc(r.title)}</span><b>${r.count}</b>
    ${rows.length<2?'':`<svg viewBox="0 0 300 9" preserveAspectRatio="none" aria-hidden="true"><rect width="300" height="9" rx="4" fill="var(--track)"/><rect width="${300*r.count/max}" height="9" rx="4" fill="var(--accent)"/></svg>`}</div>`).join('')}
    </section>`
}
const fullDay=new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'long',timeZone:'UTC'})
const taxiProvider=t=>t.provider||'Яндекс Go'
const modeNames={car:'Каршеринг',scooter:'Самокаты',bike:'Велосипеды',rental:'Прокат'}
function rideRow(t,rental=false){
  const time=fullDay.format(new Date(t.date))
  const labels=rental?[modeNames[t.mode],t.provider]:[taxiProvider(t),t.type]
  const detail=[...labels.map(esc),t.minutes?duration(t.minutes):'',t.meters?distance(t.meters/1000):''].filter(Boolean).join(' · ')
  const cost=t.amount&&t.currency?nPrice(t):''
  const action=rental?'Открыть письмо':'Открыть отчёт'
  return `<div class="ev-ride"><div><b>${time}</b><small>${detail}</small></div>
    ${cost?`<strong>${cost}</strong>`:''}${t.source?`<button data-act="letter" data-val="${esc(t.source)}" aria-label="${action} за ${time} · ${detail}${cost?' · '+cost:''}">${action}</button>`:''}</div>`
}
function rideList(a,state){
  if(a.selected.length===1)return ''
  const options=a.classes.map(c=>[c.title,c.title,c.count])
  const unknown=a.selected.length-a.classCount
  if(unknown)options.push(['?','Без тарифа',unknown])
  const active=options.some(([k])=>k===state.tariff)?state.tariff:''
  const rows=a.selected.filter(t=>!active||(t.type||'?')===active).sort((a,b)=>b.date.localeCompare(a.date)||(b.hour??-1)-(a.hour??-1))
  const limit=Math.max(10,Number(state.limit)||10)
  const filter=options.length<2?'':`<div class="actions" role="group" aria-label="По тарифам">${[['','Все',a.selected.length],...options].map(([key,title,v])=>
    `<button data-act="cab-class" data-val="${esc(key)}" aria-pressed="${active===key}">${esc(title)} · ${n(v)}</button>`).join('')}</div>`
  const lines=rows.slice(0,limit).map(t=>rideRow(t)).join('')
  const more=limit<rows.length?`<button data-act="cab-more">Показать ещё ${Math.min(20,rows.length-limit)}</button>`:''
  return `<section class="ev-box ev-list"><details data-id="cab-reports"><summary><span>Отчёты о поездках · ${n(a.selected.length)}</span></summary>
    <div class="ev-log">${filter}${lines}${more}</div></details></section>`
}
const nPrice=t=>(t.amount/100).toLocaleString('ru-RU',{maximumFractionDigits:2})+' '+esc(({RUB:'₽',EUR:'€',USD:'$',KZT:'₸'})[t.currency]||t.currency)

function periodTabs(years,year,kind,label){
  if(years.length<2)return ''
  if(years.length>4)return `<div class="hx-select ev-period"><select id="${kind}-period" aria-label="${label}">${years.map(y=>
    `<option value="${y}"${y===year?' selected':''}>${y}</option>`).join('')}</select>
    <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" stroke="currentColor" stroke-width="1.7" fill="none"><path d="M3 6l5 5 5-5"/></svg></div>`
  return `<div class="actions" role="group" aria-label="${label}">${years.map(y=>
    `<button data-act="${kind}-year" data-val="${y}" aria-pressed="${y===year}">${y}</button>`).join('')}</div>`
}

function taxiSection(r,state,year){
  const a=activity(r,year,state.month)
  if(!a?.selected.length)return ''
  const taxi=a.selected.length
  const providers=group(a.selected,taxiProvider)
  const title=providers.length===1?esc(providers[0].title):'Такси'
  const headline=`<section class="ev-hero"><div class="ev-info"><h2>${title} · ${a.month<0?year:monthNames[a.month]+' '+year}</h2>${rideInfo(a)}</div>${cabArt()}</section>`
  const times=nights.map((name,i)=>({title:name+' · '+['00–06','06–12','12–18','18–24'][i],count:a.hours[i]}))
  const services=providers.length>1?distribution('Службы такси',providers,taxi):''
  const details=services+(a.showFares?distribution('Тарифы',a.classes,taxi):'')+
    (a.showHours?distribution('Время начала поездок',times,taxi):'')
  const avg=a.spent&&a.priced.length>1?`<section class="ev-box"><h2>Стоимость поездок</h2><strong class="hx-number">${money(Math.round(a.spent/a.priced.length))} в среднем</strong>
    ${a.priced.length<taxi?`<p>Цена известна для ${n(a.priced.length)} из ${n(taxi)} поездок.</p>`:''}
    ${r.operations?.length?'<button data-go="money">Перейти к расходам</button>':''}</section>`:''
  return headline+graph(a)+(details||avg?`<div class="ev-grid">${details}${avg}</div>`:'')+rideList(a,state)
}

function rentalHistory(rows){
  if(rows.length===1)return ''
  const byMonth=groupsBy(rows,t=>Number(t.date.slice(5,7))-1)
  const content=rows.length>12&&byMonth.length>1?byMonth.map(([i,items])=>
    `<details data-id="rental-month-${i}"><summary>${monthNames[i]} · ${rentals(items.length)}</summary>${items.map(t=>rideRow(t,true)).join('')}</details>`).join(''):
    rows.map(t=>rideRow(t,true)).join('')
  return `<section class="ev-box ev-list"><details data-id="rental-reports"${rows.length<4?' open':''}>
    <summary>Аренда транспорта · ${n(rows.length)}</summary><div class="ev-log">${content}</div></details></section>`
}

function rentalSection(rows,year){
  if(!rows.length)return ''
  rows.sort((a,b)=>b.date.localeCompare(a.date))
  const modes=group(rows,t=>t.mode)
  const types=modes.map(m=>({...m,title:m.title==='rental'?'Без уточнения':modeNames[m.title]}))
  const providers=group(rows,t=>t.provider||'Без названия')
  const title=modes.length===1?modeNames[modes[0].title]:'Прокат транспорта'
  const subtitle=providers.length===1&&rows[0].provider?`<span>${esc(rows[0].provider)}</span>`:''
  const headline=`<section class="ev-hero ev-rental" id="city-rentals"><div class="ev-info"><h2>${title} · ${year}${subtitle}</h2>
    ${rideInfo(rideMetrics(rows),true)}</div>${cityArt(modes[0].title)}</section>`
  const details=(modes.length>1?distribution('Виды транспорта',types,rows.length):'')+
    (providers.length>1?distribution('Сервисы проката',providers,rows.length):'')
  return headline+(details?`<div class="ev-grid">${details}</div>`:'')+rentalHistory(rows)
}

function rentalNotices(items){
  if(!items.length)return ''
  const labels={bike:'Велопрокат',scooter:'Самокаты',rental:'Прокат'}
  return groupsBy(items,t=>t.mode+'-'+t.provider).map(([key,letters])=>{
    const {mode,provider,kind}=letters[0]
    const title=labels[mode]+' '+esc(provider)
    const rows=letters.map(item=>{
      const {date,source}=item,stamp=messageDate(date)
      const label=item.kind==='pass'?'Доступ к прокату подтверждён':'Доплата за превышение времени'
      const details=item.kind?`<div><b>${label}</b><small><time datetime="${date}">Письмо от ${stamp}</time></small></div>`:
        `<time datetime="${date}">Уведомление от ${stamp}</time>`
      const price=item.kind==='overage'?`<strong>${nPrice(item)}</strong>`:''
      return `<div class="ev-ride">${details}${price}
        <button data-act="letter" data-val="${esc(source)}" aria-label="Открыть письмо · ${title} · ${item.kind?label+' · ':''}${stamp}">Открыть письмо</button></div>`
    }).join('')
    const summary=num(letters.length,'письмо','письма','писем')+(kind?' о прокате':' о парковке')
    const list=letters.length>4?`<details data-id="notice-${esc(key)}"><summary>${summary}</summary><div class="ev-log">${rows}</div></details>`:rows
    const fee=letters.some(t=>t.kind==='overage')?' Без чека доплата в расходы не входит.':''
    const hint=kind?'Из писем неясно, сколько было поездок.'+fee:
      'По письмам о парковке нельзя определить дату и стоимость поездки. В статистику поездок и расходов они не входят.'
    return `<section class="ev-box ev-parking"><h2>${title}</h2><p>${hint}</p>${list}</section>`
  }).join('')
}
export function taxiPage(r,state={}){
  const city=(r.cityRides||[]).filter(t=>t.date<=r.asof&&Object.hasOwn(modeNames,t.mode))
  const mentions=(r.cityMentions||[]).map(t=>({...t,date:r.sources?.[t.source]?.date}))
    .filter(t=>t.date&&t.date<=r.asof&&['bike','scooter','rental'].includes(t.mode)).sort((a,b)=>b.date.localeCompare(a.date))
  const years=[...new Set([...(r.taxiRides||[]),...city,...mentions].filter(t=>t.date<=r.asof).map(t=>t.date.slice(0,4)))].sort()
  if(!years.length)return ''
  const year=years.includes(state.year)?state.year:years.at(-1)
  const tabs=periodTabs(years,year,'cab',mentions.length?'Год поездки или письма':'Год поездки')
  const heading=city.length||mentions.length?'По городу':'Такси'
  const rental=rentalSection(city.filter(t=>t.date.startsWith(year+'-')),year)
  return `<div class="row"><h1>${heading}</h1>${tabs}</div>`+taxiSection(r,state,year)+rental+
    rentalNotices(mentions.filter(t=>t.date.startsWith(year+'-')))
}

export function shopStages(row){
  if(row.title!=='Авито'||!row.updates?.length)return [row]
  return row.updates.map(({date,status,source})=>({
    title:row.title,kind:status==='sale'?'sale':'delivery',date,status,sources:[source],
  }))
}

export function shopYears(r){
  return [...new Set([...(r?.marketOrders||[]).filter(o=>o.count>0&&o.year+'-01-01'<=r.asof).map(o=>o.year),
    ...(r?.shopRecords||[]).flatMap(shopStages).filter(o=>o.date<=r.asof).map(o=>o.date.slice(0,4))])].sort()
}
export const hasOrders=r=>shopYears(r).length>0
const statusNames={ordered:'Заказ оформлен',ready:'Готов к выдаче',delivered:'Заказ доставлен',paid:'Заказ оплачен',
  receipt:'Кассовый чек',advance:'Предоплата',settled:'Зачёт предоплаты',refund:'Возврат',sale:'Продажа подтверждена',
  attached:'Документы к заказу во вложении',
  pickup:'Вам пора забрать заказ',seller_pickup:'Покупатель выбрал самовывоз',seller_visit:'К вам едет покупатель',
  dispatch:'Уведомление о доставке',collected:'Вы забрали заказ',buyer_sent:'Продавец отправил заказ',
  seller_new:'Поступил заказ',seller_sent:'Вы отправили заказ',seller_ready:'Заказ в пункте выдачи у покупателя',
  seller_payout:'Можно получить оплату',seller_return:'Товар вернулся к вам',buyer_return:'Вы вернули заказ',
  seller_cancelled:'Покупатель отменил заказ'}

const shipmentLabels={accepted:'Принято к доставке',sent:'В пути',ready:'Готово к выдаче',
  delivered:'Доставлено',cancelled:'Доставка отменена',returned:'Возвращено отправителю'}

function shipmentEntry(o){
  const last=o.updates.at(-1)
  const title=[o.title,o.summary].filter(Boolean).join(' · ')
  const path=o.updates.map(u=>shipmentLabels[u.status]).join(' → ')
  return `<article class="ev-record">${storeLogo(o.title)}
    <div><h3>${esc(title)}</h3><span>${path}</span><small>${messageDate(last.date)}</small></div>
    <div class="actions"><button data-act="letter" data-val="${esc(last.source)}"
      aria-label="${esc(title)} · ${shipmentLabels[last.status]} · ${messageDate(last.date)}">Письмо</button></div></article>`
}

function shopEntry(o,r){
  const refs=o.sources.filter(src=>r.sources?.[src])
  const more=refs.length>1
  const action=refs.map((src,i)=>`<button data-act="letter" data-val="${esc(src)}" aria-label="${esc(o.title)} · ${messageDate(r.sources[src].date)} · письмо ${i+1}">${more?'Письмо '+(i+1):'Письмо'}</button>`).join('')
  if(o.kind==='delivery'||o.kind==='sale'){
    return `<article class="ev-ride ev-avito-notice"><div><h3>${statusNames[o.status]}</h3>
      <small>${messageDate(o.date)}</small></div>${action?`<div class="actions">${action}</div>`:''}</article>`
  }
  const quote=o.checkoutRUB&&!o.amount?'При оформлении '+nPrice({amount:o.checkoutRUB,currency:'RUB'}):''
  const subtitle=[statusNames[o.status]||'Заказ',quote,o.summary?.toLocaleLowerCase('ru')].filter(Boolean).join(' · ')
  const price=o.amount&&o.currency?nPrice(o):''
  return `<article class="ev-record">${storeLogo(o.title)}
    <div><h3>${esc(o.title)}</h3><span>${esc(subtitle)}</span><small>${messageDate(o.date)}</small></div>
    ${price?`<b>${price}</b>`:''}${action?`<div class="actions">${action}</div>`:''}</article>`
}
function packageArt(){
  return `<svg class="ev-package" viewBox="0 0 310 168" aria-hidden="true">
    <path d="M37 141q92-23 245-2-26 24-211 16z" fill="#edb34d"/>
    <path d="m81 42 100-31 86 31-105 34z" fill="#fffdf3"/>
    <path d="m81 42 81 27 1 86-82-31z" fill="#ff7c32"/><path d="m162 69 105-27-4 84-100 29z" fill="#ff5429"/>
    <path d="m112 32 98 27v33l12-9 12 3V51L137 24z" fill="#ffcd33"/>
    <path d="m99 70 42 14v23l-42-15z" fill="#fff"/><path d="m107 78 24 8m-24 0 15 5" stroke="#262120" stroke-width="3"/>
    <g transform="translate(22 69) rotate(-12 35 40)"><path d="M19 38Q19-8 43 7q8 6 8 26" fill="none" stroke="#37302f" stroke-width="6"/>
      <path d="M4 23h61l8 57H0z" fill="#fff"/><path d="m6 24 25 25q4 4 8 0l24-25" stroke="#ff5c24" stroke-width="7" fill="none"/></g>
    <path d="M282 6q0 17 17 18-17 1-17 17-2-16-18-17 16-2 18-18" fill="#ff5b24"/></svg>`
}
function receiptTrend(payments){
  const series={title:'Оплаты по чекам',count:payments.length,months:buckets(payments,12,o=>Number(o.date.slice(5,7))-1)}
  if(!hasTrend(series))return ''
  return `<section class="ev-box ev-receipt-trend"><div class="row"><h2>Оплаты по месяцам</h2>
    <strong>${num(payments.length,'оплата','оплаты','оплат')}</strong></div>
    ${shopMonths(series,'подтверждённые оплаты')}
    <small>Без авансов, возвратов и оплат, учтённых в заказах.</small></section>`
}
// У одного заказа может быть несколько платежей. Одинаковые суммы в двух
// письмах могут быть повтором подтверждения или зачётом аванса.
function splitPayments(operations,store){
  const pending=new Map(),valid=new Set()
  for(const op of operations){
    if(op.amount<=0)continue
    for(const src of op.sources){
      const entry=store.get(src)
      if(entry?.kind!=='order'||entry.amount!==null)continue
      if(!pending.has(entry))pending.set(entry,new Map())
      pending.get(entry).set(op.id,op)
    }
  }
  for(const [entry,byId] of pending){
    const ops=[...byId.values()]
    if(ops.length<2||new Set(ops.map(o=>o.currency)).size!==1||new Set(ops.map(o=>o.amount)).size!==ops.length)continue
    const refs=ops.flatMap(o=>o.sources.filter(s=>store.get(s)===entry))
    if(new Set(refs).size===refs.length)valid.add(entry)
  }
  return valid
}
// Только названия групп и типов из словаря. Произвольный текст из старых файлов
// не должен оказаться в истории, которую можно сохранить как картинку.
const publicGoods=new Set([
  'Молочные продукты','Овощи и фрукты','Выпечка','Мясо и рыба','Напитки','Бакалея','Сладости','Вино',
  'Товары для дома','Готовая еда','Замороженные продукты','Бытовая техника','Электроника','Конструкторы',
  'Украшения','Книги','Настольные игры','Одежда и обувь','Парфюмерия','Макияж','Уход за волосами',
  'Уход за кожей','Наушники','Смартфон','Ноутбук','Планшет','Монитор','Телевизор','Электронная книга',
  'Холодильник','Стиральная машина','Микроволновая печь','Кофемашина','Пылесос'
])
function purchaseDetail(op,store,split){
  const refs=op.sources.filter(s=>store.get(s)?.title===op.title)
  const records=[...new Set(refs.map(s=>store.get(s)))]
  const descriptions=new Set(records.map(e=>e.summary).filter(Boolean))
  const summary=descriptions.size===1&&!records.some(e=>split.has(e))?[...descriptions][0]:''
  const goods=summary.split(', ')
  const source=refs.find(s=>store.get(s).kind==='receipt')||refs[0]
  return {date:op.date,source,goods:goods.every(s=>publicGoods.has(s))?goods:[]}
}
// В суммы попадает только подтверждённая операция. Цена корзины хранится отдельно.
export function shopSpending(r,year=r.asof.slice(0,4),edits={},active=''){
  const store=new Map(),paid=new Map(),returned=new Set()
  let checkout=null,largest=null,detail=null
  for(const entry of r.shopRecords||[]){
    if(entry.date>r.asof||!['order','receipt','return'].includes(entry.kind))continue
    if(entry.kind==='order'&&!entry.amount&&entry.checkoutRUB>(checkout?.amount||0)&&
      entry.date.startsWith(year+'-')&&(!active||active===entry.title))
      checkout={title:entry.title,amount:entry.checkoutRUB}
    for(const src of entry.sources)store.set(src,entry)
  }
  // Чеки Ozon связаны с заказом отдельно от доставки и чеков Premium.
  for(const group of r.ozonOrders||[]){
    if(group.date>r.asof)continue
    for(const src of group.sources)if(!store.has(src))store.set(src,{title:'Ozon',kind:'order'})
  }
  const plans=new Set((r.subscriptions||[]).flatMap(s=>s.sources||[]))
  const confirmed=counted({operations:r.operations||[]},edits).filter(op=>op.amount&&op.currency&&op.date<=r.asof&&
    op.category!=='Подписки'&&categoryOf(op,edits)!=='Подписки'&&!op.sources.some(src=>plans.has(src)))
  const split=splitPayments(confirmed,store)
  for(const op of confirmed){
    if(op.refund_of)returned.add(op.refund_of)
    if(paid.has(op.id))continue
    const records=op.sources.map(s=>store.get(s)).filter(Boolean)
    const title=records[0]?.title
    if(!title||records.some(e=>e.title!==title||e.status==='settled'||
      e.amount!==undefined&&!(op.amount>0&&split.has(e))&&(e.amount!==op.amount||e.currency!==op.currency)))continue
    paid.set(op.id,{...op,title,advance:records.some(e=>e.status==='advance'),
      receipt:records.every(e=>e.kind==='receipt'&&e.status==='receipt')})
  }
  // Возврат может прийти первым в списке или уже в следующем году.
  for(const op of confirmed){
    if(op.amount>=0||!op.refund_of||paid.has(op.id))continue
    const original=paid.get(op.refund_of)
    if(original&&original.currency===op.currency&&!op.sources.some(src=>store.has(src)))
      paid.set(op.id,{...op,title:original.title})
  }
  const selected=[...paid.values()].filter(o=>o.date.startsWith(year+'-')&&(!active||o.title===active))
  const receipts=selected.filter(o=>o.receipt&&o.amount>0).map(o=>({date:o.date}))
  const {items,converted,missing}=inRubles(selected)
  for(const op of items){
    // Предоплата — реальное списание. Зачёт уже исключён при сопоставлении с чеком.
    if(op.amount>(largest?.amount||0)&&!returned.has(op.id)){
      largest={title:op.title,amount:op.amount,...(op.advance?{advance:true}:{})}
      detail=purchaseDetail(op,store,split)
    }
  }
  const groups=groupsBy(items,o=>o.title).map(([title,ops])=>({title,amount:sum(ops,'amount'),count:ops.length,
    advance:sum(ops.filter(o=>o.advance),'amount'),refund:Math.abs(sum(ops.filter(o=>o.amount<0),'amount'))}))
    .sort((a,b)=>b.amount-a.amount)
  return {groups,largest,detail,checkout,total:sum(items,'amount'),receipts,converted,missing:missing.length}
}

function merchantRows(groups,total){
  const shares=total>0&&groups.every(g=>g.amount>=0)
  return `<div class="ev-ranking">${groups.map(g=>{
    const pct=shares?100*g.amount/total:0
    const share=shares?(pct>0&&pct<1?'&lt;1':pct>99&&pct<100?'&gt;99':n(Math.round(pct)))+' %':''
    const meter=shares?`<svg aria-hidden="true" viewBox="0 0 100 6" preserveAspectRatio="none">
      <rect width="100" height="6" fill="var(--control)"/><rect width="${pct}" height="6" fill="currentColor"/></svg>`:''
    return `<button class="ev-merchant" data-act="shop-filter" data-val="${esc(g.title)}">
      ${storeLogo(g.title)}<span class="ev-seller"><b>${esc(g.title)}</b><small>${num(g.count,'операция','операции','операций')}</small></span>
      <span class="ev-share">${meter}${share?`<small>${share}</small>`:''}</span><b>${money(g.amount)}</b></button>`
  }).join('')}</div>`
}
function storePayments(r,year,edits,active){
  const {groups,total,receipts,converted,missing,largest}=shopSpending(r,year,edits,active)
  const trend=receiptTrend(receipts)
  if(!groups.length)return trend
  const advance=sum(groups,'advance')
  const refund=sum(groups,'refund'),gross=total+refund
  const note=[converted?'Валюту пересчитали по курсу ЦБ на дату платежа.':'',missing?'Платежи без курса в сумму не входят.':''].filter(Boolean).join(' ')
  const heading=!gross?'Вернулось по чекам':total<0?'Возвраты превысили траты на':'Расходы по чекам'
  const fact=(label,amount)=>`<div><dt>${label}</dt><dd>${money(amount)}</dd></div>`
  const facts=[
    refund&&gross&&fact('Оплачено',gross),
    advance&&fact('В том числе аванс',advance),
    refund&&gross&&fact('Вернулось',refund),
    largest&&largest.amount<gross&&fact(largest.advance?'Крупнейшая предоплата':'Крупнейшая оплата',largest.amount)
  ].filter(Boolean).join('')
  const rows=groups.length>1&&!active?merchantRows(groups,total):''
  return `<section class="ev-box ev-payments"><div class="ev-balance">
    <div class="ev-net"><h2>${heading}</h2><strong>${money(Math.abs(total))}</strong></div>
    ${facts?`<dl>${facts}</dl>`:''}${rows}</div>
    ${note?`<small>${note}</small>`:''}</section>`+trend
}

// Без номера заказа письма об одном этапе могут повторяться. Считаем дни
// с подтверждением каждого этапа и не складываем их в число сделок.
const avitoSteps=[
  ['Покупки на Авито',[
    ['ordered','Оформили заказ'],['paid','Оплатили'],['buyer_sent','Продавец отправил'],
    ['ready','Готово к выдаче'],['pickup','Можно забрать'],['delivered','Доставлено'],
    ['collected','Вы забрали'],['buyer_return','Вы вернули']]],
  ['Продажи на Авито',[
    ['seller_new','Поступил заказ'],['seller_pickup','Выбрали самовывоз'],['seller_visit','Покупатель выехал'],
    ['seller_sent','Вы отправили'],['seller_ready','В пункте выдачи'],['sale','Продажа подтверждена'],
    ['seller_payout','Можно получить оплату'],['seller_cancelled','Покупатель отменил'],['seller_return','Вернулось к вам']]],
]
const avitoDate=value=>new Date(value).toLocaleDateString('ru-RU',{day:'numeric',month:'short',timeZone:'UTC'})
const stageDays=rows=>new Set(rows.map(o=>o.date)).size
function avitoYears(r,year){
  const years=groupsBy(r.shopRecords.filter(o=>o.title==='Авито').flatMap(shopStages).filter(o=>o.date<=r.asof),o=>o.date.slice(0,4))
    .sort(([a],[b])=>a.localeCompare(b))
  if(years.length<2)return ''
  const stages=[['ordered','Заказы'],['buyer_sent','В пути'],['ready','Готово'],['pickup','К выдаче'],
    ['collected','Получено'],['delivered','Доставки'],['seller_sent','Отправки'],['sale','Продажи']]
  const trend=stages.filter(([key])=>years.some(([,rows])=>rows.some(o=>o.status===key))).map(([key,title])=>{
    const counts=years.map(([,rows])=>stageDays(rows.filter(o=>o.status===key)))
    const peak=Math.max(...counts)
    return `<tr><th scope="row">${title}</th>${counts.map((count,i)=>
      `<td${years[i][0]===year?' class="ev-chosen"':''}>${count?
        `<b>${count}</b><svg width="70" height="6" viewBox="0 0 70 6" preserveAspectRatio="none" aria-hidden="true"><rect width="${70*count/peak}" height="6" rx="3"/></svg>`:
        '<span aria-label="Нет подтверждений">—</span>'}</td>`).join('')}</tr>`
  }).join('')
  if(!trend)return ''
  const header=years.map(([value])=>`<th scope="col"><button data-act="avito-year" data-val="${value}" aria-pressed="${year===value}">${value}</button></th>`).join('')
  return `<div class="ev-comparison"><table><caption>Дни с подтверждениями по годам</caption>
    <thead><tr><th scope="col">Этап</th>${header}</tr></thead><tbody>${trend}</tbody></table></div>`
}
function marketplace(rows,r,year,focus){
  if(!rows.length)return ''
  const groups=avitoSteps.map(([title,steps])=>{
    const parts=steps.map(([status,name])=>{
      const found=rows.filter(o=>o.status===status)
      if(!found.length)return ''
      const days=[...new Set(found.map(o=>o.date))]
      const period=days.length>2?avitoDate(days.at(-1))+' – '+avitoDate(days[0]):days.reverse().map(avitoDate).join(', ')
      return `<details data-id="avito-${status}"><summary><span>${name}<small>${period}</small></span><b>${num(days.length,'день','дня','дней')}</b></summary>
        ${found.map(o=>shopEntry(o,r)).join('')}</details>`
    }).join('')
    return parts?`<section class="ev-stages"><h3>${title}</h3>${parts}</section>`:''
  }).join('')
  const unknown=rows.filter(o=>o.status==='dispatch')
  const receipts=rows.filter(o=>['receipt','return'].includes(o.kind))
  const extra=(title,part)=>part.length?`<details class="ev-extra" data-id="avito-${part[0].kind}"><summary>${title} · ${part.length}</summary>
    ${part.map(o=>shopEntry(o,r)).join('')}</details>`:''
  const chart=avitoYears(r,year)
  const open=chart&&!focus?'<button data-act="avito-compare">Сравнить по годам</button>':''
  return `<section class="ev-box ev-avito">
    <div class="row"><h2>${storeLogo('Авито')}Авито · ${year}</h2>${open}</div>
    ${focus?chart:''}
    ${groups?'<div class="ev-grid">'+groups+'</div>':''}
    ${groups?'<small>Для каждого этапа считаем дни, когда приходили подтверждения. В один день могло быть несколько сделок.</small>':''}
    ${extra('Чеки Авито',receipts)}${extra('Доставка на Авито · роль неизвестна',unknown)}
  </section>`
}

export function ordersPage(r,state={},edits={}){
  const years=shopYears(r)
  if(!years.length)return ''
  const year=years.includes(state.year)?state.year:years.at(-1)
  const all=(r.marketOrders||[]).filter(o=>o.year===year&&o.count>0).sort((a,b)=>b.count-a.count)
  const rows=(r.shopRecords||[]).filter(o=>o.date.startsWith(year+'-')&&o.date<=r.asof).sort((a,b)=>b.date.localeCompare(a.date))
  const stages=(r.shopRecords||[]).filter(o=>o.title==='Авито').flatMap(shopStages)
    .filter(o=>o.date.startsWith(year+'-')&&o.date<=r.asof).sort((a,b)=>b.date.localeCompare(a.date))
  const stores=[...new Set([...all,...rows,...stages].map(o=>o.title))]
  const active=stores.includes(state.shop)?state.shop:''
  const shops=all.filter(o=>!active||o.title===active)
  const list=rows.filter(o=>!active||o.title===active)
  const total=sum(shops,'count')||list.filter(o=>o.kind==='order').length
  const checks=list.filter(o=>o.kind==='receipt').length
  const notices=list.filter(o=>o.kind==='notice').length
  const returns=list.filter(o=>o.kind==='return').length
  const sales=stageDays(list.filter(o=>o.kind==='sale'))
  const avito=!active||active==='Авито'?stages:[]
  const entries=list.filter(o=>o.title!=='Авито'&&o.kind!=='shipment')
  const shipments=list.filter(o=>o.kind==='shipment').sort((a,b)=>b.updates.at(-1).date.localeCompare(a.updates.at(-1).date))
  const focused=!!active||stores.length===1
  const unknown=avito.filter(o=>o.status==='dispatch')
  const limit=Math.max(12,Number(state.limit)||12)
  const shipmentLimit=Math.max(12,Number(state.shipmentLimit)||12)
  const tabs=periodTabs(years,year,'shop','Год')
  const hasCarriers=rows.some(o=>o.kind==='shipment')
  const filter=stores.length<2?'':`<div class="actions ev-filter" role="group" aria-label="${hasCarriers?'Магазины и службы доставки':'Магазины'}">${['',...stores].map(shop=>
    `<button data-act="shop-filter" data-val="${esc(shop)}" aria-pressed="${shop===active}">${shop?storeLogo(shop):''}${esc(shop||(hasCarriers?'Все':'Все магазины'))}</button>`).join('')}</div>`
  const collected=stageDays(avito.filter(o=>o.status==='collected'))
  const facts=[total&&orders(total),checks&&num(checks,'чек','чека','чеков'),
    shipments.length&&num(shipments.length,'отправление','отправления','отправлений'),
    returns&&num(returns,'возврат','возврата','возвратов'),sales&&!total&&(sales===1?'1 день с продажей':num(sales,'день','дня','дней')+' с продажами'),
    collected&&!total&&num(collected,'день','дня','дней')+' с получением заказа',
    !total&&!sales&&!collected&&unknown.length&&num(unknown.length,'уведомление','уведомления','уведомлений'),
    !total&&notices&&num(notices,'письмо','письма','писем')+' с документами'].filter(Boolean)
  const heading=active||(stores.length===1?stores[0]:total?'Покупки':shipments.length===list.length?'Доставка':'Магазины')
  const [headline,...others]=facts
  const subtitle=[!others.length&&shops.length===1&&oneMonth(shops[0]),...others].filter(Boolean).join(' · ')
  const stats=headline&&!(focused&&avito.length&&!total&&!checks&&!returns)?`<section class="ev-purchases"><div><h2>${esc(heading)} · ${year}</h2><strong>${headline}</strong>${subtitle?`<p>${subtitle}</p>`:''}</div>${packageArt()}</section>`:''
  const hasTimeline=shops.some(o=>o.title==='Ozon'&&r.ozonOrders?.some(g=>g.date.startsWith(year+'-')&&g.date<=r.asof))
  const breakdown=shops.length>1||shops.some(hasTrend)||hasTimeline
  const chartTitle=shops.some(hasTrend)?'Заказы по месяцам':shops.length>1?'Заказы по магазинам':'Заказы в Ozon'
  const charts=breakdown?`<section class="ev-box ev-stores"><h2>${chartTitle}</h2>${shopRows(shops,true,r)}</section>`:''
  const historyTitle=entries.every(o=>o.kind==='notice')?'Письма с документами':entries.every(o=>o.kind==='return')?'Возвраты':entries.every(o=>o.kind==='receipt')?'Чеки':entries.every(o=>o.kind==='order')?'История заказов':'История покупок'
  const history=entries.length?`<section class="ev-box ev-history"><h2>${historyTitle}</h2>
    ${entries.slice(0,limit).map(o=>shopEntry(o,r)).join('')}
    ${entries.length>limit?`<button data-act="shop-more">Показать ещё ${Math.min(20,entries.length-limit)}</button>`:''}</section>`:''
  const channel=marketplace(avito,r,year,focused)
  const deliveries=shipments.length?`<section class="ev-box ev-history"><h2>Отправления</h2>
    ${shipments.slice(0,shipmentLimit).map(shipmentEntry).join('')}
    ${shipments.length>shipmentLimit?`<button data-act="shop-more" data-val="shipment">Показать ещё ${Math.min(20,shipments.length-shipmentLimit)}</button>`:''}</section>`:''
  return `<div class="row"><h1>Заказы</h1>${tabs}</div>${filter}${stats}${storePayments(r,year,edits,active)}${focused?channel:''}${charts}${focused?'':channel}${deliveries}${history}`
}
