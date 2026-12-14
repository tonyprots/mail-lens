import {invitation} from './wrapped.mjs'
import {rhythms,leaders,highlights} from './hub.mjs'

const number = new Intl.NumberFormat('ru-RU')
const n = v => number.format(v)
const plural = new Intl.PluralRules('ru')
const words = (value,one,few,many) => n(value)+' '+({one,few,many}[plural.select(value)]||many)
const mail = v => words(v,'письмо','письма','писем')
const dayText = new Intl.DateTimeFormat('ru-RU',{year:'numeric',month:'long',day:'numeric',timeZone:'UTC'})
const day = s => s && Number.isFinite(Date.parse(s)) ? dayText.format(new Date(s)).replace(/ г\.$/,'').replace(' ',' '):''
const months='Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь'.split(' ')
const yearSpan=(first,last)=>{
  if(!first||!last) return 'Моя почта'
  const years=Number(last.slice(0,4))-Number(first.slice(0,4))-(last.slice(5)<first.slice(5)?1:0)
  return years>0?'Ваша почта за '+words(years,'год','года','лет'):'Моя почта'
}

// Год на оттиске берётся из первого найденного письма.
function envelope(first){
  const year=first?.slice(0,4)
  const digits=['M1 3Q1 0 5 0T9 3V11Q9 14 5 14T1 11Z','M2 3 6 0V14M2 14H9','M1 3Q2 0 5 0C11 0 10 5 7 8L1 14H9','M1 1Q9-2 9 3Q9 7 4 7Q9 7 9 11Q9 16 1 13','M7 14V0L0 10H10','M9 0H2L1 7Q9 5 9 10T1 13','M8 0Q1 0 1 9C1 16 9 16 9 10C9 5 2 5 1 9','M1 0H9L3 14','M5 7C-1 7 0 0 5 0S11 7 5 7C-1 7-1 14 5 14S11 7 5 7Z','M2 14Q9 14 9 5C9-2 1-2 1 4C1 9 8 9 9 5']
  return `<svg class="db-post" aria-hidden="true" viewBox="0 0 360 180" xmlns="http://www.w3.org/2000/svg">
    <g transform="translate(113 30) rotate(-12 90 60)">
      <path d="M4 20 85-9Q94-12 103-8L190 31V127H4Z" fill="#204ecc"/>
      <path d="m8 22 75-37q12-6 22 1l81 44-86 61Z" fill="#193daa"/>
      <g transform="rotate(18 100 50)">
        <rect x="20" y="-8" width="154" height="115" rx="10" fill="#accbff"/>
        <rect x="26" y="-16" width="152" height="116" rx="9" fill="#edf4ff" stroke="#cfdefc" stroke-width="2"/>
        <path d="M44 21h62M44 34h94M44 47h78" stroke="#a1bef9" stroke-width="6" stroke-linecap="round"/>
        <path d="M137 0h24v23h-24z" fill="#ff6855" stroke="#ff6855" stroke-width="4" stroke-dasharray="2.8 2"/>
        <path d="m141 18 7-11 4 6 3-4 5 9" fill="#fff5ed"/>
      </g>
      <path fill="#679bff" d="M2 23 98 85 191 32v93q0 11-11 11H13Q2 136 2 125Z"/>
      <path fill="#3676fb" d="M2 23 98 85 9 134q-7-2-7-11Z"/>
      <path fill="#2352da" d="m4 130 81-59q10-8 22 0l82 59q-3 6-10 6H14q-7 0-10-6Z"/>
      <path fill="#285ef4" d="m4 131 82-56q10-7 22 1l81 55q-3 5-10 5H14q-7 0-10-5Z"/>
      <path d="m2 23 80 51M191 32l-77 46" stroke="#8db5ff" stroke-width="2"/>
    </g>
    ${/^\d{4}$/.test(year)?`<g transform="translate(92 104) rotate(-14)" stroke="currentColor" fill="none" stroke-width="2">
      <circle r="42"/><circle r="36" stroke-dasharray="1 3"/>
      <path d="M-32-14H32M-32 14H32M-20-23H20M-20 23H20"/>
      ${[...year].map((c,i)=>`<path stroke-linecap="round" stroke-linejoin="round" transform="translate(${i*13-24.5} -7)" d="${digits[c]}"/>`).join('')}
      <path d="M-90-12q12-7 24 0t24 0M-90 0q12-7 24 0t24 0M-90 12q12-7 24 0t24 0"/>
    </g>`:''}
  </svg>`
}
function totals(p){
  const incoming=p.totals?.incoming??p.received
  const outgoing=p.totals?.outgoing??p.sent
  const cells=[
    incoming>0?`<div><strong>${n(incoming)}</strong><small>Получено писем</small></div>`:'',
    outgoing>0?`<div><strong>${n(outgoing)}</strong><small>Отправлено писем</small></div>`:'',
    p.last_sent&&incoming+outgoing>1?`<div class="db-last"><strong>${day(p.last_sent)}</strong><small>Последнее отправленное письмо</small></div>`:'',
  ].join('')
  return cells?`<div class="db-counters">${cells}</div>`:''
}
function chart(p,selection){
  const years=(p.years||[]).filter(y=>y.sent>0||y.received>0)
  if(!years.length||p.received+p.sent===1)return ''
  const byYear=new Map(years.map(x=>[x.year,x]))
  const byMonth=new Map((p.months||[]).map(x=>[x.month,x]))
  const year=byYear.has(selection.year)?selection.year:years.length===1&&byMonth.size?years[0].year:''
  const month=year&&byMonth.has(selection.month)&&selection.month.startsWith(year+'-')?selection.month:''
  const yearly=!year
  const low=Number(years[0].year)
  const high=Number(years.at(-1).year)
  const labels=yearly ? high-low<100?Array.from({length:high-low+1},(_,i)=>String(low+i)):years.map(x=>x.year)
    : months.map((_,i)=>year+'-'+String(i+1).padStart(2,'0'))
  const rows=labels.map(k=>(yearly?byYear:byMonth).get(k))
  const directions=[['received','Входящие'],['sent','Отправленные']].filter(([key])=>rows.some(row=>row?.[key]>0))
  if(!directions.length)return ''
  const flow=directions.find(([key])=>key===selection.flow)?.[0]||directions[0][0]
  const peak=Math.max(1,...rows.map(x=>x?.[flow]||0))
  const bars=labels.map((k,i)=>{
    const row=rows[i]
    const count=row?.[flow]||0
    const name=yearly?k:months[i]
    const aria=name+(count?' · '+mail(count):yearly&&row?row.sent?' · Только отправленные':' · Только входящие':' · Нет данных')
    const h=count?Math.max(3,132*count/peak):2
    const top=count===peak
    return `<button type="button" class="db-bar${top?' db-peak':''}" data-act="${yearly?'period':'piece'}" data-val="${k}" aria-label="${aria}" aria-pressed="${month===k}" ${row&&(yearly||count)?'':'disabled'}>
      <span class="db-tip">${count?n(count):'—'}</span><svg aria-hidden="true" viewBox="0 0 40 136" preserveAspectRatio="none">
      <rect x="4" y="${134-h}" width="32" height="${h}" rx="${Math.min(5,h/2)}" fill="currentColor"/></svg>
      <span class="db-tick">${yearly?k:name.slice(0,3)}</span></button>`
  }).join('')
  const options=`<div class="hx-select"><select aria-label="Глубина истории" id="period-select"><option value="">По годам</option>${p.years.slice().reverse().map(x=>`<option value="${x.year}" ${year===x.year?'selected':''}>${x.year} по месяцам</option>`).join('')}</select><svg width="16" height="16" aria-hidden="true" viewBox="0 0 16 16" stroke="currentColor" stroke-width="1.7" fill="none"><path d="M3 6l5 5 5-5"/></svg></div>`
  const tabs=directions.length===1?`<strong>${directions[0][1]}</strong>`:'<div class="db-switch">'+directions.map(([key,title])=>
    `<button aria-pressed="${flow===key}" data-act="flow" data-val="${key}">${title}</button>`).join('')+'</div>'
  const row=byMonth.get(month)||byYear.get(year)
  const top=years.reduce((a,b)=>(a[flow]||0)>=(b[flow]||0)?a:b)
  const heading=month?months[Number(month.slice(5))-1]+' '+year:year+' год'
  const summary=row?`<b>${heading}</b><span>${[row.received?'Получено '+n(row.received):'',row.sent?'Отправлено '+n(row.sent):''].filter(Boolean).join(' · ')}</span>`:
    top[flow]?`<b>Пик в ${top.year} году</b><span>${mail(top[flow])} ${flow==='sent'?'отправлено':'получено'}</span>`:'<span>Для выбранных писем даты неизвестны.</span>'
  return `<div class="db-chart"><div class="row"><h2>История писем</h2>${years.length>1?options:''}</div>
    <div class="row">${tabs}<div class="db-pager" hidden><button data-act="shift" data-val="-1" aria-label="Раньше">←</button><small></small><button data-act="shift" data-val="1" aria-label="Позже">→</button></div></div>
    <div data-period="${year||'all'}" class="db-plot ${flow==='sent'?'db-out':''}"><div class="db-bars">${bars}</div></div>
    <div class="db-summary" aria-live="polite">${summary}${year&&years.length>1?'<button data-act="period" data-val="" class="db-reset">Все годы</button>':''}</div></div>`
}

// В узком окне оставляем достаточную ширину каждой колонки. Данные и шкала не меняются.
export function fitChart(plot,shift=0){
  if(!plot)return
  const columns=[...plot.querySelectorAll('.db-bar')]
  const pager=plot.parentElement.querySelector('.db-pager')
  // Отводим место под самое длинное число до появления подсказки.
  const maxChars=Math.max(0,...columns.map(el=>el.querySelector('.db-tip').textContent.length))
  const step=Math.max(window.innerWidth<900?44:40,Math.ceil(maxChars*8.6+16))
  const visible=Math.max(1,Math.floor(plot.clientWidth/step))
  const last=Math.max(0,columns.length-visible)
  const selected=columns.findIndex(x=>x.getAttribute('aria-pressed')==='true')
  const offset=Number((Number(plot.dataset.size)===visible?plot.dataset.start:undefined)??(selected>=0?Math.floor(selected/visible)*visible:columns.length===12&&columns[0].dataset.act==='piece'?0:last))
  const first=Math.min(last,Math.max(0,offset+shift*visible))
  plot.dataset.start=String(first)
  plot.dataset.size=String(visible)
  columns.forEach((el,i)=>{el.hidden=i<first||i>=first+visible})
  const caption=i=>columns[i]?.querySelector('.db-tick').textContent
  pager.querySelector('small').textContent=caption(first)+'–'+caption(Math.min(columns.length-1,first+visible-1))
  pager.hidden=!last
  pager.firstElementChild.disabled=first===0
  pager.lastElementChild.disabled=first===last
}

export function overview(report,edits={},selection={},embedded=false,reviewYear){
  const p=report.profile||{}
  const first=[p.first,p.earliest,p.first_received,p.first_sent].filter(Boolean).sort()[0]
  const title=yearSpan(first,report.asof)
  const badge=first?(p.received+p.sent===1?'':p.complete?'Первое сохранившееся письмо от ':'Первое найденное письмо от ')+day(first):''
  const label=!report.profile||p.complete?'':p.totals&&p.received+p.sent?'График по '+n(p.received+p.sent)+' разобранным письмам. Итоги наверху — по счётчикам папок.':'В обзоре только выбранные письма.'
  const {frequent='',orders=''}=leaders(p,report,selection.recent)
  const history=chart(p,selection)+frequent
  const content=(history?`<div class="hx-first">${history}</div>`:'')+rhythms(p,report.asof)+highlights(report,edits,orders)
  const counters=totals(p),invite=invitation(report,edits,reviewYear)
  if(!content&&!counters&&!invite)return `<div class="db-page"><section class="db-hero db-empty"><div class="db-intro">
    <h1>Писем пока нет</h1><p>${p.complete?'Когда в ящике появятся письма, соберите обзор заново.':'Попробуйте выбрать другой период или собрать обзор по всей истории почты.'}</p>
    ${embedded?'':'<button data-go="access" class="primary">Собрать новый обзор</button>'}</div>${envelope()}</section></div>`
  return `<div class="db-page"><section class="db-hero">
    <div class="db-intro"><h1>${title}</h1>${badge?`<p>${badge}</p>`:''}</div>
    ${counters}${invite||envelope(first)}${label?`<small>${label}</small>`:''}</section>${content}</div>`
}
