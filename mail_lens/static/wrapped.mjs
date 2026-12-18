import {eligible,mailYear,expenseLinks} from './annual.mjs'
import {cabArt,rides,orders,shopRows,duration,taxiTotals} from './everyday.mjs'
import {brandMark} from './brands.mjs'
import {labels} from './model.mjs'
import {momentMap} from './journeys.mjs'
import {envelopeArt,cityArt} from './art.mjs'
import {projectURL,postcard,pictureURL,designsFor,selectedFacts} from './stamp.mjs'
import {dailyHeadline} from './highlights.mjs'
import {cycleMs,movie,movieFormats} from './recording.mjs'

const titles={cover:'Обложка',mail:'Письма',days:'Календарь',services:'Сервисы',travel:'География',everyday:'Такси',shopping:'Магазины',
  city:'По городу',culture:'Афиша',money:'Расходы',next:'Планы',stamp:'Открытка',project:'Поделиться проектом'}
import {esc} from './model.mjs'
const n=value=>value.toLocaleString('ru-RU')
const rules=new Intl.PluralRules('ru')
const words=(value,one,few,many)=>n(value)+' '+({one,few,many}[rules.select(value)]||many)
const mail=v=>words(v,'письмо','письма','писем')
const days=v=>words(v,'день','дня','дней')
const day=(v,full=false)=>new Date(v).toLocaleDateString('ru-RU',{day:'numeric',month:'long',year:full?'numeric':undefined,timeZone:'UTC'}).replace(/ г\.$/,'').replace(' ',' ')
const fmt=(v,c)=>(v/100).toLocaleString('ru-RU',{minimumFractionDigits:v%100?2:0})+' '+esc(({RUB:'₽',EUR:'€',USD:'$',KZT:'₸'})[c]||c)
const names='Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь'.split(' ')
const ticks='янв фев мар апр май июн июл авг сен окт ноя дек'.split(' ')
const button=(act,body,value='',attrs='')=>`<button type="button" data-act="${act}" data-val="${esc(value)}" ${attrs}>${body}</button>`
const jump=(preview,target,label)=>preview?'':button('wr-jump',label+arrow(1),target,'class="wr-jump"')
const group=(key,values,pos,aria)=>`<div role="group" aria-label="${aria}" class="wr-group">${values.map((v,i)=>button('wr-'+key,esc(v),i,`aria-pressed="${pos===i}"`)).join('')}</div>`
const icon=(path,sz=22)=>`<svg aria-hidden="true" width="${sz}" height="${sz}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${path}"/></svg>`
const arrow=sign=>icon(sign>0?'M4 12h16m-7-7 7 7-7 7':'M20 12H4m7-7-7 7 7 7')
const intro=(title,text,extra='')=>`<div class="wr-copy"><h1>${title}</h1>${text?`<p>${text}</p>`:''}${extra}</div>`
const fact=(name,value)=>`<div class="wr-line"><span>${esc(name)}</span><b>${value}</b></div>`
const fields=list=>list?`<div class="wr-facts">${list}</div>`:''
const rhythm=m=>m.series.map(row=>row.received)
const dateAt=(year,i)=>new Date(Date.UTC(+year,0,i+1)).toISOString().slice(0,10)
const maxAt=values=>values.indexOf(Math.max(...values))
const when=m=>m.complete?'С 1 января по '+day(m.through):'По выбранным письмам до '+day(m.through)
const label=e=>e.origin&&e.city?e.origin+' → '+e.city:e.title||e.city||labels[e.kind]

export function invitation(r,edits,year){
  if(!eligible(r,edits,year))return ''
  const mail=mailYear(r,year)
  return `<button class="wr-invite" data-go="wrapped"><span><strong>Мой ${mail.year}</strong><span>Открыть итоги ${arrow(1)}</span></span>${envelopeArt(rhythm(mail),'invite',mail.year)}</button>`
}

function cover({preview,mail:m,demo,travel,culture}){
  const summary=m.received?`В этом году вам пришло ${mail(m.received)}.`:m.sent?`Вы отправили ${mail(m.sent)}.`:''
  const teaser=travel&&culture?'Вспомните поездки и события по билетам из почты.':
    travel?'Посмотрите, какие маршруты сохранились в почте.':
    culture?'В почте сохранилась ваша афиша.':'Посмотрите, каким получился этот год.'
  return intro('Ваш год<br>в письмах',[summary,teaser].filter(Boolean).join(' '),
    preview?'<small class="wr-prompt">Когда программа закончит разбор прошлых лет, полный обзор откроется отдельно.</small>':
      demo?'<small>Вымышленный пример</small>':'')+
    `<div class="wr-picture">${envelopeArt(rhythm(m),'post',m.year)}</div>`
}

function timeline({mail:m},s){
  const sent=!!m.sent&&(!m.received||s.flow===1), key=sent?'sent':'received'
  const values=m.series.map(x=>x[key])
  const peak=Math.max(...values)
  const i=values.indexOf(peak)
  const partial=m.through<m.year+'-12-31'
  const last=Number(m.through.slice(5,7))-1
  const unfinished=partial&&new Date(Date.parse(m.through)+86400000).getUTCDate()!==1
  const bar=values.map((v,j)=>{
    const height=peak?Math.round(v*172/peak):0
    return `<div class="wr-month${j===i&&peak?' wr-peak':''}"><svg aria-hidden="true" viewBox="0 0 32 180" preserveAspectRatio="none">
      <rect x="1" width="30" y="${178-height}" height="${v?Math.max(2,height):0}" rx="6" fill="currentColor" ${j===last&&unfinished?'opacity=".5"':''}/>
      </svg><span title="${names[j]}">${ticks[j][0].toUpperCase()}<span class="wr-tick-end">${ticks[j].slice(1)}</span></span></div>`
  }).join('')
  const desc=m[key]>peak?'Пик '+(sent?'отправленных':'входящих')+' писем пришёлся на '+names[i].toLowerCase()+'.':''
  const singleDay=!sent&&m.daily.filter(Boolean).length===1&&m.daily.includes(m.received)
  const output=singleDay?dayLabel(m,maxAt(m.daily)):`${names[i]} · ${mail(peak)}`
  const cmp=m.compare
  let change=''
  if(!sent&&cmp?.finished&&cmp.now){
    const pct=Math.round((cmp.now-cmp.before)*100/cmp.before)
    const period=cmp.finished===1?'За январь':'За '+(cmp.finished===12?'год':'январь – '+names[cmp.finished-1].toLowerCase())
    change=pct?period+' на '+Math.abs(pct)+'% '+(pct>0?'больше':'меньше')+', чем за тот же период '+(+m.year-1)+' года.':
      period+' почти столько же писем, сколько годом ранее.'
  }
  return intro(mail(m[key])+'<br>'+(sent?'отправлено':'получено'),change||desc,
    m.sent&&m.received?group('flow',['Входящие','Отправленные'],sent?1:0,'Направление'):'')+
    `<div class="wr-chart"><strong>${output}</strong><div class="wr-bars" aria-hidden="true">${bar}</div></div>`
}

const dayLabel=(m,i)=>day(dateAt(m.year,i))+' · '+mail(m.daily[i])
function calendar({mail:m}){
  const year=m.year
  const peak=maxAt(m.daily),max=m.daily[peak]
  const active=m.daily.filter(Boolean).length
  const cells=Array.from({length:Number(m.through.slice(5,7))},(_,month)=>{
    const start=new Date(Date.UTC(+year,month,1))
    const offset=(start.getUTCDay()+6)%7
    const base=(start-Date.UTC(+year,0,1))/86400000
    const size=new Date(Date.UTC(+year,month+1,0)).getUTCDate()
    const block=Array.from({length:size},(_,d)=>{
      const i=base+d,v=m.daily[i]
      const col=(d+offset)%7,row=Math.floor((d+offset)/7)
      return v==null?'':`<rect x="${col*16+1.5}" y="${row*16+1.5}" width="13" height="13" rx="3" data-day="${i}" class="wr-level-${Math.ceil(4*Math.sqrt(v/max))}${i===peak?' wr-picked':''}"/>`
    }).join('')
    const height=m.through.startsWith(year+'-01')?Math.ceil((offset+m.daily.length)/7)*16:96
    return `<div><span>${ticks[month]}</span><svg viewBox="0 0 112 ${height}" class="wr-dots" aria-hidden="true">${block}</svg></div>`
  }).join('')
  const lead=dailyHeadline(m)||days(active)+' с входящими'
  const subtitle=m.daily.filter(v=>v===max).length===active?
    `В каждый из этих дней пришло ${mail(max)}.`:`Самый оживлённый день — ${day(dateAt(m.year,peak))}: пришло ${mail(max)}.`
  return intro(lead,subtitle,
    '<small>Чем насыщеннее цвет, тем больше входящих.<span class="wr-hint"> Наведите на день или коснитесь его.</span></small>')+
    `<div class="wr-calendar"><div class="wr-year" role="slider" tabindex="0" aria-label="Письма по дням" aria-valuemin="1" aria-valuemax="${m.daily.length}" aria-valuenow="${peak+1}" aria-valuetext="${dayLabel(m,peak)}">${cells}</div>
      <output>${dayLabel(m,peak)}</output></div>`
}

function services({preview,mail:m,hasDirectory,yearDirectory}){
  const top=m.senders[0]
  const rows=m.senders.map(row=>`<div class="wr-rank"><div class="wr-line"><span>${brandMark(row.name)}${esc(row.name)}</span><b>${n(row.count)}</b></div>
    <svg viewBox="0 0 400 12" preserveAspectRatio="none" aria-hidden="true"><rect width="400" height="12" rx="6" fill="currentColor" opacity=".12"/><rect width="${Math.max(3,400*row.count/top.count)}" height="12" rx="6" fill="currentColor"/></svg></div>`).join('')
  return intro(m.senders.length===1?'Письма от сервиса':'Кто писал чаще всех',`${esc(top.name)} — ${mail(top.count)}. Это ${Math.round(100*top.count/m.received)||'меньше 1'}% входящих за год.`,
    yearDirectory?jump(preview,'services','Сервисы за '+m.year):hasDirectory?jump(preview,'services','Сервисы за всё время'):'')+
    `<div class="wr-ranking">${rows}</div>`
}

function travel({preview,travel:t},s){
  const list=t.trips.slice(0,s.trip||t.trips.length)
  const map=momentMap(list,610,375)
  const smallMap=map?momentMap(list,368,260):''
  const last=list.at(-1),many=t.trips.length>1,selected=many&&s.trip>0
  const count=!many?'Поездка года':map&&t.cities.length>1?'Ваш год на карте':'Ваши поездки'
  const facts=[t.cities.length?words(t.cities.length,'город','города','городов')+' в маршрутах':'',
    words(t.trips.length,'поездка','поездки','поездок')+' по билетам и броням',
    t.nights?words(t.nights,'ночь','ночи','ночей')+' в отелях':''].filter(Boolean).join(' · ')
  const summary=selected||!many?day(last.date)+' · '+esc(last.city||label(last.items[0])):'Все направления'
  const route=map?`<div class="wr-geo">${map}${smallMap}</div>`:fields(list.slice(-4).map(t=>fact(t.city||label(t.items[0]),day(t.date))).join(''))
  const switcher=many?`<label>${summary}<input aria-label="Маршруты в хронологическом порядке" type="range" min="1" max="${t.trips.length}" value="${list.length}" aria-valuetext="${summary}"></label>
    ${button('wr-trip',selected?'Показать все':'С первого маршрута',selected?0:1)}`:map?`<b>${summary}</b>`:''
  return intro(count,facts,jump(preview,'life','Мои поездки'))+
    `<div class="wr-routes">${route}${switcher}</div>`
}
function cabTime(minutes){
  const total=minutes/1440
  if(total<1)return ''
  const rounded=Math.ceil(total)
  const names=['','','двое','трое','четверо','пять','шесть','семь','восемь','девять','десять']
  if(total<rounded&&rounded-total<=.2&&names[rounded])return 'Почти '+names[rounded]+' суток в такси'
  if(total===1)return 'Сутки в такси'
  if(total<2)return 'Больше суток в такси'
  const hours=Math.floor(minutes/60)
  return words(hours,'час','часа','часов')+' в такси'
}
function ranks(items,action=''){
  const high=items[0]?.count
  if(!high)return ''
  return `<div class="wr-ranks">${items.map(({name,count})=>{
    const row=`<span>${esc(name)}</span><svg viewBox="0 0 160 10" preserveAspectRatio="none" aria-hidden="true"><rect width="160" height="10" rx="5" fill="currentColor" opacity=".12"/><rect width="${Math.max(3,160*count/high)}" height="10" rx="5" fill="currentColor"/></svg><b>${n(count)}</b>`
    return action?button(action,row,name,'class="wr-stat"'):`<div class="wr-stat">${row}</div>`
  }).join('')}</div>`
}

function everyday({preview,everyday:a,mail:m}){
  const count=a.all.length
  const {minutes,distance:km}=taxiTotals(a)
  const elapsed=1+(Date.parse(m.through)-Date.parse(m.year+'-01-01'))/86400000
  // Если известно время начала, подтверждена и дата самой поездки.
  const dated=a.hourCount===count
  const title=cabTime(minutes)||(dated&&elapsed>=30&&a.days>=elapsed*.8?'Такси почти каждый день':
    dated&&a.days>182?'На такси чаще, чем через день':count===1&&!a.hasHeadersOnly?'Одна поездка на такси':'Год на такси')
  const providers=new Set(a.all.map(t=>t.provider||'Яндекс Go'))
  const source=providers.size===1?' в '+esc([...providers][0]):''
  let lead=a.hasHeadersOnly?words(count,'отчёт','отчёта','отчётов')+' о поездках'+source+'.':
    rides(count)+source+(dated&&a.days<count?' за '+days(a.days):'')+'.'
  const coverage=v=>'для '+n(v)+' из '+n(count)
  if(!a.hourCount&&!a.classCount)lead+=' Время начала и тариф неизвестны.'
  else if(!dated&&a.classCount<count&&a.hourCount&&a.classCount)
    lead+=' Время начала известно '+coverage(a.hourCount)+', тариф — '+coverage(a.classCount)+'.'
  else{
    if(!dated)lead+=a.hourCount?' Время начала известно '+coverage(a.hourCount)+'.':' Время начала неизвестно.'
    if(a.classCount<count)lead+=a.classCount?' Тариф известен '+coverage(a.classCount)+'.':' Тариф неизвестен.'
  }
  const facts=[minutes?duration(minutes)+' в пути':'',distance(km)].filter(Boolean)
  const peak=dated?Math.max(...a.hours):0
  const hourNames=['Ночь','Утро','День','Вечер']
  const bands=peak?`<div class="wr-hours">${a.hours.map((v,i)=>`<div><b>${n(v)}</b>
    <svg viewBox="0 0 100 48" preserveAspectRatio="none" aria-hidden="true"><rect x="1" y="${48-48*v/peak}" width="98" height="${48*v/peak}" rx="5" fill="${v===peak?'#215ade':'#94baf2'}"/></svg><span>${hourNames[i]}</span></div>`).join('')}</div>`:''
  const types=a.classCount===count?a.classes.slice(0,3).map(g=>({name:g.title,count:g.count})):[]
  const rankings=types.length?`<div class="wr-fares"><strong>${a.classes.length>3?'Частые тарифы':'Тарифы'}</strong>${ranks(types)}</div>`:''
  return intro(title,lead,(facts.length?`<div class="wr-cab-total">${facts.join(' · ')}</div>`:'')+bands+jump(preview,'taxi','Поездки на такси'))+
    `<div class="wr-everyday-art">${cabArt()}${rankings}</div>`
}

function distance(km){
  if(!(km>0))return ''
  return km<1?n(Math.round(km*1000))+' м':n(Math.round(km))+' км'
}

function notices(letters=[]){
  const groups=new Map()
  for(const item of letters){
    if(!groups.has(item.provider))groups.set(item.provider,[])
    groups.get(item.provider).push(item)
  }
  return [...groups].map(([provider,items])=>{
    const fees=items.filter(t=>t.kind==='overage')
    const pass=items.some(t=>t.kind==='pass')
    const fee=fees.length===1?'доплата '+fmt(fees[0].amount,fees[0].currency):'доплаты'
    const label=pass?(fees.length?'Пропуск и '+fee:'Пропуск на велосипед'):
      fees.length?fee[0].toUpperCase()+fee.slice(1):'Письмо о парковке'
    return [provider,label]
  })
}

function city({preview,city:c}){
  const rows=c.rides
  const total=k=>rows.every(t=>t[k]>0)?rows.reduce((v,t)=>v+t[k],0):0
  const meters=total('meters')
  const km=meters>=1000?(meters/1000).toLocaleString('ru-RU',{maximumFractionDigits:1})+' км':distance(meters/1000)
  const minutes=total('minutes'),amount=total('amount')
  const price=amount&&rows.every(t=>t.currency&&t.currency===rows[0].currency)?fmt(amount,rows[0].currency):''
  const metrics=[[km,'Расстояние'],[minutes?duration(minutes):'','В пути'],[price,'За прокат']]
    .filter(([value])=>value).map(([value,label])=>`<div><b>${value}</b><span>${label}</span></div>`).join('')
  const count=rides(rows.length)+(c.days<rows.length?' за '+days(c.days):'')
  const top=c.modes[0]
  const providers=[...new Set(rows.map(t=>t.provider).filter(Boolean))]
  const source=providers.length===1?' · '+esc(providers[0]):''
  const many=c.modes.length>1
  const chart=many?`<div class="wr-fares">${ranks(c.modes)}</div>`:''
  const facts=metrics?`<div class="wr-mileage">${metrics}</div>`:''
  const letters=notices(c.mentions).slice(0,2).map(([name,text])=>
    `<div><b>${esc(name)}</b><span>${esc(text)}</span></div>`).join('')
  const caption=letters?`<div class="wr-notices">${letters}</div>`:''
  const title=many||top.mode==='rental'?'Город напрокат':top.name+' напрокат'
  return intro(top.mode==='car'&&!many?'Каршеринг':title,count+source,facts+chart+jump(preview,'taxi','Все поездки по городу'))+
    `<div class="wr-everyday-art">${cityArt(top.mode)}${caption}</div>`
}

function shopping({preview,everyday:a}){
  const counted=a.shops
  const {largest,detail,checkout}=a.spending||{}
  // В группах хранится остаток после возвратов, в том числе за покупки прошлых лет.
  const groups=(a.spending?.groups||[]).filter(g=>g.amount>0)
  const store=counted.length===1?counted[0].title:''
  const source=store==='Яндекс Маркет'?' на Яндекс Маркете':store?' · '+esc(store):' · '+words(counted.length,'магазин','магазина','магазинов')
  const lead=counted.length?orders(a.orderCount)+source:'По чекам · '+words(groups.length,'магазин','магазина','магазинов')
  const art=`<svg class="wr-parcel" viewBox="0 0 340 164" aria-hidden="true">
    <ellipse cx="176" cy="147" rx="150" ry="9" fill="#edc485"/>
    <path d="M56 48 143 14l92 25-92 34Z" fill="#ffb745"/><path d="M56 48l87 25v74l-87-26Z" fill="#f57b32"/>
    <path d="M143 73l92-34v75l-92 33Z" fill="#db592b"/><path d="m85 37 25-10 90 25-25 10Z" fill="#fff3cd"/>
    <path d="M175 62l25-10v29l-25 9Z" fill="#ffdf91"/>
    <path d="M73 80l49 15v20L73 100Z" fill="#fffaf0"/><path d="m79 87 22 7m-22 0 34 10" stroke="#812e27" stroke-width="3"/>
    <path d="M195 81h91l9 65H186Z" fill="#285de1"/><path d="M286 81l20 65h-11Z" fill="#143789"/>
    <path d="M218 93V72a19 19 0 0 1 38 0v21" stroke="#143789" stroke-width="7" stroke-linecap="round" fill="none"/>
    <path d="M224 112q16 23 32 0" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round"/>
    <path d="M33 8q0 18-18 18 18 0 18 18 0-18 18-18-18 0-18-18M292 22q0 16-16 16 16 0 16 16 0-16 16-16-16 0-16-16" fill="#ee562a"/></svg>`
  const quoted=checkout&&checkout.amount>(largest?.amount||0)
  const record=quoted?checkout:largest
  const goods=quoted?[]:detail?.goods||[]
  const purchase=goods.length?`<b>${esc(goods[0])}${goods.length>1?' и ещё '+n(goods.length-1):''}</b>`:''
  const caption=quoted?' · оплата не подтверждена':largest?.advance?' · предоплата':''
  const paid=quoted&&largest?`<span>Крупнейшая оплата · ${fmt(largest.amount,'RUB')} · ${esc(largest.title)}${largest.advance?' · предоплата':''}</span>`:''
  const highlight=record?`<div class="wr-record"><span>${quoted?'Цена при оформлении':'Крупнейшая оплата'}</span>
    <strong>${fmt(record.amount,'RUB')}</strong>${purchase}<span>${esc(record.title)}${caption}</span>${paid}</div>`:''
  const amounts=groups.slice(0,3).map(g=>{
    const showAdvance=g.advance&&!(g.title===largest?.title&&largest?.advance)
    const note=!showAdvance?'':g.advance===g.amount+g.refund?'Предоплата':'Включая предоплату'
    return `<div class="ev-shop">${brandMark(g.title)}<strong>${esc(g.title)}${note?'<small>'+note+'</small>':''}</strong><span>${fmt(g.amount,'RUB')}</span></div>`
  }).join('')
  const heading=groups.some(g=>g.refund)?'Расходы за вычетом возвратов':groups.length>3?'Лидеры по сумме оплат':'По сумме оплат'
  const payments=amounts?`<div class="wr-paid"><h2>${heading}</h2>${amounts}</div>`:''
  const shops=(payments&&counted.length?`<h2>${counted.length>3?'Лидеры по числу заказов':'По числу заказов'}</h2>`:'')+
    shopRows(counted.slice(0,payments?3:2),!payments)
  return intro('Покупки года',lead,highlight+(preview?'':button('wr-shopping','К магазинам'+arrow(1),'','class="wr-jump"')))+
    `<div class="wr-cart">${art}<div class="wr-shops">${shops}${payments}</div></div>`
}

function showTicket(e,caption){
  const genre=/^(?:Электронный билет|Билеты? )/.test(e.title)?'':e.category
  const where=[e.venue,e.city,e.provider,e.time,genre].find(x=>x&&x!==e.title&&x!=='Жанр не указан')
  const open=button('letter',icon('M5 19 19 5M6 5h13v13',20),e.source,
    `aria-label="Открыть письмо о событии ${esc(e.title)}" title="Открыть письмо"`)
  return `<article class="wr-ticket">
    <div><span>${caption.replace(' событие','<span class="wr-kind"> событие</span>')}</span><b>${day(e.date)}</b></div>
    <strong>${esc(e.title)}</strong>
    <div class="wr-tear"><p>${esc(where)}</p>${open}</div>
  </article>`
}
// Кольцо показывает весь состав. Если часть событий без жанра или сегменты
// получаются слишком мелкими, сравниваем видимые жанры по количеству.
function genreChart(types,total){
  if(types.length<2)return ''
  if(types.length>3||types.reduce((sum,g)=>sum+g.count,0)!==total||types.some(g=>g.count/total<.045))
    return ranks(types.slice(0,3),'wr-genre')
  const colors=['#d94716','#2756bd','#087766']
  let start=0
  const slices=types.map(({count},i)=>{
    const share=count*100/total
    const arc=`<circle cx="60" cy="60" r="46" pathLength="100" stroke="${colors[i]}" stroke-dasharray="${share-1} 100" stroke-dashoffset="${-start-.5}"/>`
    start+=share
    return arc
  }).join('')
  const legend=types.map(({name,count},i)=>button('wr-genre',
    `<svg width="14" height="14" aria-hidden="true"><circle cx="7" cy="7" r="6" fill="${colors[i]}"/></svg><span>${esc(name)}</span><b>${n(count)}</b>`,
    name,'class="wr-genre-key"')).join('')
  return `<div class="wr-genres">
    <svg class="wr-wheel" viewBox="0 0 120 120" aria-hidden="true">
      <g transform="rotate(-72 60 60)" fill="none" stroke-width="24">${slices}</g>
      <g transform="rotate(-17 60 60)">
        <path d="M37 47h46v10a4 4 0 0 0 0 8v10H37V65a4 4 0 0 0 0-8Z" fill="#762c19"/>
        <path d="M37 45h46v10a4 4 0 0 0 0 8v10H37V63a4 4 0 0 0 0-8Z" fill="#ffb823" stroke="#632314" stroke-width="2" stroke-linejoin="round"/>
        <path d="M70 46v26" stroke="#632314" stroke-width="1.75" stroke-dasharray="3 2.75"/>
        <path d="m54 49 3 6 7 1-5 5 1 7-6-3.5-6 3.5 1-7-5-5 7-1Z" fill="#632314"/>
      </g>
    </svg>
    <div class="wr-genre-list">${legend}</div>
  </div>`
}
function culture({preview,culture:c}){
  const list=c.items
  const types=c.categories.filter(g=>g.name!=='Жанр не указан')
  const headline=list.length===1?'Событие года':'Ваша афиша'
  const amount=words(list.length,'событие','события','событий')
  const copy=types.length>1?amount+' · '+words(types.length,'жанр','жанра','жанров'):amount
  const events=list.length>1?showTicket(list[0],'Первое событие')+showTicket(list.at(-1),'Последнее событие'):showTicket(list[0],'Ваша афиша')
  const chart=preview&&types.length>1?ranks(types.slice(0,3)):genreChart(types,list.length)
  return intro(headline,copy,chart+jump(preview,'film','Вся афиша'))+`<div class="wr-film">${events}</div>`
}

const spendingThemes=[
  [/проживан|отел/i,'M3 19V5m0 11h18v3m-17-8h5V8H4m5 8V9h8q4 0 4 4v3'],
  [/дорог|путешеств|поездк|перел[её]т|авиа/i,'M2 13l8-5V4a2 2 0 0 1 4 0v4l8 5v2l-8-2v5l3 2v1l-5-1-5 1v-1l3-2v-5l-8 2Z'],
  [/такси|транспорт|автомоб/i,'M3 12l3-6h12l3 6v6H3zm0 0h18M6 15h1m10 0h1M5 18v2m14-2v2'],
  [/подпис/i,'M4 10a8 8 0 0 1 14-3l2 2m0-5v5h-5m5 5a8 8 0 0 1-14 3l-2-2m0 5v-5h5'],
  [/кино|театр|культур|событ|концерт|выставк|музе/i,'M3 6h18v4a2 2 0 0 0 0 4v4H3v-4a2 2 0 0 0 0-4zm12 0v2m0 3v2m0 3v2'],
  [/продукт|еда|рестор/i,'M4 3v6q0 3 3 3t3-3V3M7 3v18M19 3q-6 2-4 11h4m0-11v18'],
  [/покуп|одежд|техник/i,'M5 7h14l2 14H3zm4 1V6a3 3 0 1 1 6 0v2'],
  [/экскурс/i,'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zm6-2v16m6 2V5'],
  [/образован|книг|^курс/i,'M4 4h6l2 2 2-2h6v15h-6l-2 2-2-2H4zm8 2v15'],
]
function money({preview,combined}){
  const {code,net,base,items,missing}=combined
  const shown=expenseLinks(combined)
  const theme=name=>spendingThemes.find(([rx])=>rx.test(name))
  const title=!items.length?'Нет курса для пересчёта':net<0?'Возвраты превысили траты':net===0?'Траты и возвраты совпали':'А что по расходам?'
  const keys=shown.map((g,i)=>{
    const pct=g.value/base*100
    const pic=g.more?'M4 5h2m4 0h10M4 12h2m4 0h10M4 19h2m4 0h10':theme(g.name)?.[1]||'M4 4h16v16H4zm4 5h8m-8 5h5'
    const bar=`<span class="wr-picto tone-${i}">${icon(pic,25)}</span>
      <div>${fact(g.name,fmt(g.value,code))}<svg width="300" height="8" viewBox="0 0 300 8" preserveAspectRatio="none" aria-hidden="true"><rect width="300" height="8" rx="4" fill="#e5edf9"/><rect width="${Math.max(2,pct*3)}" height="8" rx="4" fill="#295bea"/></svg></div>`
    if(preview)return `<div class="wr-expense">${bar}</div>`
    return `<button class="wr-expense" data-act="wr-expense" data-val="${i}"${g.more?' aria-haspopup="dialog"':''}>${bar}${arrow(1)}</button>`
  }).join('')
  const desc=items.length?`<b class="wr-sum">${fmt(net,code)}</b> по чекам и подтверждениям.${missing.length?' Некоторые суммы не вошли в итог, потому что для них не нашлось курса.':''}`:'Показываем суммы в исходной валюте.'
  const details=keys||(items.length?items:missing).filter(e=>e.amount).slice(0,4)
    .map(e=>fact(day(e.date),fmt(e.amount,e.currency))).join('')
  return intro(title,desc,jump(preview,'money','Разобрать расходы'))+
    `<div class="wr-receipt">${details}</div>`
}
function brandRow(services,plans=false){
  if(!services.length)return ''
  return `<div class="wr-brands">${services.map(({title,count})=>{
    const amount=plans?words(count,'тариф','тарифа','тарифов'):mail(count)
    const mark=brandMark(title)
    const short=plans?title.split(' · ')[0].replace(/^ElevenLabs .+$/,'ElevenLabs'):title
    return `<div class="wr-brand">${mark}<div><b title="${esc(title)}">${esc(short)}</b><span>${amount}</span></div></div>`
  }).join('')}</div>`
}
function next({preview,actions:a,brands}){
  const lists=a.messages?`<div>${fact('Рассылки к разбору за 30 дней',mail(a.messages))}${brandRow(brands.lists)}${jump(preview,'lists','Разобрать рассылки')}</div>`:''
  const plans=a.subscriptions?`<div>${fact('Подписки для проверки',n(a.subscriptions))}${brandRow(brands.subscriptions,true)}${jump(preview,'subscriptions','Проверить подписки')}</div>`:''
  return intro('Что взять в новый год?',a.streams?`${words(a.streams,'рассылка','рассылки','рассылок')} за месяц.<span class="wr-prompt"> Выберите, какие оставить.</span>`:'Проверьте, какие сервисы вы хотите продлевать.')+
    `<div class="wr-plans">${lists}${plans}</div>`
}
const factsGroups=[
  ['Почта',['received','sent','activeDays','rhythm','mailPeak']],
  ['Путешествия',['cities','routes','nights','flights','trains','routeKm']],
  ['По городу',['rides','hours','distance','rideDays','ridePeak','cityRides','band','typical']],
  ['Афиша',['tickets','genres','programme']],
  ['Покупки',['orders','shops','brands','orderPeak']],
]
export function stampOptions(data,s){
  const {source:list,allowed}=selectedFacts(data,s,s.design)
  const blocks=factsGroups.map(([title,keys])=>{
    const rows=list.filter(o=>keys.includes(o.key)).map(o=>
      `<label class="check"><input type="checkbox" data-print="${o.key}" ${allowed.includes(o)?'checked':''}><span>${esc(o.label)}</span>${o.value?'<b>'+n(o.value)+'</b>':''}</label>`).join('')
    return rows?`<section><h3>${title}</h3>${rows}</section>`:''
  }).join('')
  return `<div class="actions">${button('wr-all','Выбрать всё')+button('wr-none','Снять выбор')}</div>
    <div class="wr-picks">${blocks}</div><small>Выбор действует только для этой открытки. В картинку и видео попадут только отмеченные данные. Имена людей, места, суммы и тексты писем останутся за кадром.</small>`
}
function outputTools(){
  const video=movieFormats()[0]?.[0]
  let share=false
  try{
    share=!!globalThis.navigator?.share&&navigator.canShare?.({files:[new File(['png'],'card.png',{type:'image/png'})]})
  }catch{}
  const copy=typeof ClipboardItem==='function'&&globalThis.navigator?.clipboard?.write
  const label=share?'Поделиться':'Скопировать PNG'
  const symbol=share?'M12 15V3m-5 5 5-5 5 5M5 11H3v10h18V11h-2':'M8 8h13v13H8zM15 5V3H3v12h2'
  return button('wr-save','Сохранить PNG','','class="wr-save" title="Скачать статичную открытку в полном размере"')+
    (video?button('wr-video','Сохранить '+video,'','class="wr-video" data-caption="'+video+'" title="Скачать анимацию без звука"'):'')+
    (share||copy?button('wr-share',icon(symbol,20)+'<span>'+label+'</span>',share?'share':'copy','class="wr-share" title="'+label+'" aria-label="'+label+'"'):'')
}

function stamp(data,s){
  const designs=designsFor(data)
  if(!designs.some(o=>o.i===s.design))s.design=designs[0]?.i??0
  const {source:options,allowed:picked}=selectedFacts(data,s,s.design)
  const active=picked.length
  const description=picked.map(o=>o.label+(o.value?' '+n(o.value):'')).join('. ')
  const configure=options.length?button('wr-custom','Выбрать данные · '+active+' из '+options.length,'','class="wr-custom"'):''
  const cards=designs.map(({label:title,i})=>{
    const selected=i===s.design
    const {facts}=selectedFacts(data,s,i)
    const src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(postcard(facts,s.format===1,i))
    const chart=`<div class="wr-sheet"><img src="${src}" alt="" width="1080" height="${s.format===1?1920:1080}">${selected?'<canvas hidden aria-hidden="true"></canvas>':''}</div>`
    return button('wr-design',`${chart}<span>${selected?icon('M4 12l5 5L20 6',18):''}${title}</span>`,i,
      `class="wr-choice${selected?' wr-preview':''}" aria-pressed="${selected}" aria-label="${title}"${selected&&description?' aria-description="'+esc(description)+'"':''}`)
  }).join('')
  return `<div class="wr-cardhead"><h1>Открытка года</h1>${group('format',['Квадрат','История 9:16'],s.format,'Формат открытки')}</div>
    <div class="wr-gallery ${s.format?'portrait':'square'}" data-size="${designs.length}" role="group" aria-label="Выберите открытку">${cards}</div>
    <div class="wr-tools">${configure}
      ${button('wr-play',icon('M7 4L20 12 7 20Z'),'','aria-label="Включить анимацию" title="Включить анимацию"')}
      ${button('wr-zoom',icon('M15 15l6 6M5 10a6 6 0 1 0 12 0 6 6 0 1 0-12 0M8 10h6m-3-3v6'),'','aria-label="Увеличить открытку" title="Увеличить открытку"')}
      <div class="wr-output">${outputTools()}</div>
    </div>`
}
// Двигается только отдельный холст. Экспорт и увеличение всегда берут исходный печатный кадр.
export function playCard(main,data,s,manual=false){
  const canvas=main.querySelector('.wr-preview canvas')
  if(!canvas||!manual&&matchMedia('(prefers-reduced-motion: reduce)').matches)return
  if(canvas.active){
    canvas.active=false
    canvas.hidden=true
    return
  }
  const state={...s},index=state.design
  const {facts}=selectedFacts(data,state,index)
  const play=main.querySelector('[data-act=wr-play]')
  const playing=on=>{
    const label=on?'Остановить анимацию':'Повторить анимацию'
    play.title=label
    play.setAttribute('aria-label',label)
    play.innerHTML=icon(on?'M6 6H18V18H6Z':'M7 4L20 12 7 20Z')
  }
  const width=Math.min(1080,Math.max(300,Math.round(canvas.parentNode.clientWidth*(devicePixelRatio||1))))
  canvas.width=width
  canvas.height=state.format?Math.round(width*16/9):width
  const ctx=canvas.getContext('2d')
  const img=new Image()
  let start=0,last=-100
  const id=Symbol()
  canvas.active=id
  playing(true)
  function finish(){
    if(canvas.active&&canvas.active!==id)return
    canvas.hidden=true
    canvas.active=false
    playing(false)
  }
  async function frame(now){
    if(!canvas.isConnected||canvas.active!==id||document.hidden||main.ownerDocument.querySelector('dialog[open]'))return finish()
    if(!start)start=now
    const t=(now-start)/cycleMs
    if(t>=1)return finish()
    if(now-last<33)return requestAnimationFrame(frame)
    last=now
    try{
      img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(postcard(facts,state.format===1,index,t))
      await img.decode()
      if(canvas.active!==id||!canvas.isConnected)return finish()
      ctx.drawImage(img,0,0,width,canvas.height)
      canvas.hidden=false
      requestAnimationFrame(frame)
    }catch{finish()}
  }
  requestAnimationFrame(frame)
}
function project({year}){
  const outside='target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer"'
  const launch=icon('M6 18 18 6M7 6h11v11',18)
  const share=icon('M12 16V3m-5 5 5-5 5 5M4 13v7h16v-7')
  const actions=`<div class="wr-project-actions">
    ${button('wr-link',share+'Поделиться ссылкой')}
    <a href="${projectURL}" ${outside}>Поставить звезду на GitHub ${launch}</a>
    <a href="https://t.me/digital_review" ${outside}>Канал автора про ИИ ${launch}</a>
    <output class="project-result" hidden></output>
  </div>`
  return intro('А как прошёл год у друзей?','Отправьте им ссылку на «Разбор почты». Ваш отчёт останется у вас.',actions)+
    `<div class="wr-sendoff"><div aria-hidden="true">${envelopeArt([],'outro',year)}
      <svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="55" fill="#ffce39" stroke="white" stroke-width="6"/>
      <path d="M60 22 71 46 99 49 78 68 84 95 60 81 36 95 42 68 21 49 49 46Z" fill="#ce3b14"/></svg></div>
      <span>${projectURL.slice(8)}</span></div>`
}

export async function shareProject(main){
  const output=main.querySelector('.project-result')
  if(!output)return
  if(typeof navigator.share==='function'){
    try{await navigator.share({url:projectURL});return}
    catch(error){if(error?.name==='AbortError')return}
  }
  try{
    await navigator.clipboard.writeText(projectURL)
    output.textContent='Ссылка скопирована'
  }catch{
    output.hidden=false
    output.textContent=projectURL
    const range=document.createRange()
    range.selectNodeContents(output)
    window.getSelection()?.removeAllRanges()
    window.getSelection()?.addRange(range)
  }
  output.hidden=false
}

const views={project,cover,mail:timeline,days:calendar,services,travel,everyday,city,shopping,culture,money,next,stamp}

export function newStory(){
  return {id:'cover',flow:0,trip:0,design:0,format:1,selected:null}
}

function resolve(data,state){
  const {slides}=data
  if(!slides.includes(state.id))state.id=slides[0]
  const trips=data.travel?.trips.length||0
  if(trips<2||state.trip>trips)state.trip=0
  return slides.indexOf(state.id)
}
export function wrapped(data,s){
  const index=resolve(data,s)
  const steps=data.slides
  const last=index===steps.length-1
  const progress=steps.map((key,i)=>button('wr-page','<i></i>',key,`class="wr-segment${i<=index?' wr-lit':''}" aria-label="${titles[key]}" title="${titles[key]}" ${i===index?'aria-current="step"':''}`)).join('')
  const png=button('wr-png',icon('M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',20)+'<span><span>Сохранить </span>PNG</span>','',
    'aria-label="Сохранить слайд в PNG" title="Сохранить слайд целиком, включая данные на экране"')
  const info=s.id==='stamp'?'<span role="status" id="wr-result" hidden></span>':(s.id==='next'||s.id==='project'?'':button('wr-details','Откуда это?'))+png
  const forward=last?(data.preview?'Готово':'К обзору'):index?'Дальше':'Открыть'
  const controls=`<div class="wr-controls">${info}<div class="wr-move">
    ${index?button('wr-page',arrow(-1),steps[index-1],'aria-label="Назад" class="wr-back"'):''}
    ${button(last?'wr-close':'wr-page','<span>'+forward+'</span>'+arrow(1),steps[index+1],'class="wr-forward" aria-label="'+forward+'"')}</div></div>`
  const heading=data.years?.length>1?`Мой <select id="wr-period" aria-label="Год итогов">${data.years.map(y=>
    `<option value="${y}"${y===data.year?' selected':''}>${y}</option>`).join('')}</select>`:'Мой '+data.year
  return `<div class="wr-top"><b>${heading}</b><div class="wr-progress" role="group" aria-label="Экраны итогов">${progress}</div>
    <span>${index+1} из ${steps.length}</span>${button('wr-close',icon('M6 6l12 12M18 6 6 18'),'','aria-label="Закрыть итоги"')}</div>
    <section data-year="${data.year}" class="wr-stage wr-${s.id}" aria-label="${titles[s.id]}"><div class="wr-content">${views[s.id](data,s)}</div></section>${controls}`
}
export function information(d,s){
  const m=d.mail
  const main=`<p>${when(m)} ${m.year} года. ${m.complete?'Учитываем входящие и отправленные по датам в ящике.':'Часть ящика могла не попасть в выборку.'}</p>`
  const reason={
    cover:(m.received?'На марке каждый столбик показывает один месяц. Чем больше входящих, тем он выше. ':'')+
      'В итогах собраны факты, которые удалось подтвердить по письмам.',
    days:'Один квадрат соответствует дню. Пустое место перед первым числом выравнивает недели по понедельникам. Будущие дни не закрашены.',
    services:'Здесь только распознанные сервисы. Отдельные адреса одной компании объединены. Частная переписка в рейтинг не входит.',
    travel:'Маршруты собраны по датам поездок в билетах и бронях. На карту попали города с известными координатами. Не учитываем распознанные отмены и билеты, которые вы отметили как чужие.',
    everyday:'Поездки считаем по отчётам такси. Если дата в отчёте не указана, берём день получения письма.',
    city:'Считаем поездки по отчётам о прокате. Время, расстояние и стоимость показываем, если они известны для каждой поездки. Для суммы нужна одна валюта.'+
      (d.city?.mentions?.length?' Письма о парковке, доступе к прокату и доплатах не добавляют поездок и расходов.':''),
    shopping:'Объединяем письма с одним номером заказа от одного магазина. Отмены и продления подписок пропускаем. Для суммы берём подтверждённые платежи, в том числе предоплаты. Зачёт аванса повторно не считаем. При выборе крупнейшей оплаты пропускаем платежи с возвратом.',
    culture:'Год выбираем по дате события. Билет не подтверждает посещение.',
    money:'Учитываем подтверждённые оплаты из писем и вычитаем возвраты. Доллары и евро пересчитываем в рубли по курсу ЦБ на дату каждой операции. Курс банка мог отличаться. Операции без курса в итог не входят. На диаграмме видны только категории, где покупки превысили возвраты.',
  }
  let body=reason[s.id]?`<p>${reason[s.id]}</p>`:''
  if(['mail','cover','days'].includes(s.id)){
    if(!m.received&&!m.sent)return main+body
    const directions=[m.received?'Получено ↓':'',m.sent?'Отправлено ↑':''].filter(Boolean)
    body+=fields(m.series.map((row,i)=>row.received||row.sent?fact(names[i],
      [row.received?n(row.received)+' ↓':'',row.sent?n(row.sent)+' ↑':''].filter(Boolean).join('   ')):'').join(''))
    return main+'<p>'+directions.join(' · ')+'</p>'+body
  }
  if(s.id==='services')return main+body+fields(m.senders.map(row=>fact(row.name,mail(row.count))).join(''))
  let items=[]
  if(s.id==='travel')items=d.travel.items.slice().reverse()
  if(s.id==='everyday'){
    const a=d.everyday
    return main+body+fields([['Все отчёты',a.all.length],['С временем начала',a.hourCount],['С длительностью',a.timeCount],
      ['С расстоянием',a.distanceCount],['С тарифом',a.classCount]].filter(([,v])=>v).map(([k,v])=>fact(k,n(v))).join(''))+
      fields(a.classes.map(t=>fact(t.title,rides(t.count))).join(''))+
      fields(a.months.map((v,i)=>v?fact(names[i],rides(v)):'').join(''))
  }
  if(s.id==='city'){
    const providers=new Map()
    for(const t of d.city.rides)if(t.provider)providers.set(t.provider,(providers.get(t.provider)||0)+1)
    return main+body+fields(d.city.modes.map(t=>fact(t.name,rides(t.count))).join(''))+
      fields([...providers].map(([name,count])=>fact(name,rides(count))).join(''))+
      fields(notices(d.city.mentions).map(([provider,label])=>fact(provider,esc(label))).join(''))
  }
  if(s.id==='shopping'){
    const {groups=[],checkout,converted,missing,largest,detail}=d.everyday.spending||{}
    if(largest&&detail){
      const description=[largest.title,...detail.goods].map(esc).join(' · ')
      body+=`<div class="wr-item"><strong>${description}</strong><span>${day(detail.date)} · ${fmt(largest.amount,'RUB')}${largest.advance?' · предоплата':''}</span>
        ${detail.source?button('letter','Открыть письмо об оплате',detail.source):''}</div>`
    }
    const paid=groups.filter(g=>g.amount+g.refund>0)
    const refunds=groups.filter(g=>g.refund>0)
    const unpriced=d.everyday.shops.filter(shop=>shop.title!==checkout?.title&&!paid.some(g=>g.title===shop.title))
    const gap=unpriced.length?'<p>Без суммы в рублях — '+unpriced.map(s=>esc(s.title)).join(', ')+'.</p>':''
    return main+body+(d.everyday.shops.length?'<h3>По заказам</h3>'+fields(shopRows(d.everyday.shops))+gap:'')+
      (paid.length?'<h3>Оплаты</h3>'+fields(paid.map(g=>fact(g.title,fmt(g.amount+g.refund,'RUB'))).join('')):'')+
      (refunds.length?'<h3>Возвраты</h3>'+fields(refunds.map(g=>fact(g.title,fmt(g.refund,'RUB'))).join('')):'')+
      (converted?'<p>Суммы пересчитаны по курсу ЦБ на дату операции.</p>':'')+
      (missing?'<p>Чеки без курса в расчёт не вошли.</p>':'')+
      (checkout?'<p>'+esc(checkout.title)+' · '+fmt(checkout.amount,'RUB')+' при оформлении. Подтверждения оплаты нет.</p>':'')
  }
  if(s.id==='money'){
    const other=d.combined.groups.find(g=>g.name==='Без категории')
    if(!d.preview&&other?.value>0)body+='<p>По чекам на '+fmt(other.value,'RUB')+' не удалось определить вид покупки. Их можно разобрать в разделе «Без категории».</p>'
  }
  if(s.id==='culture'){
    items=d.culture.items.slice().reverse()
    body+=fields(d.culture.categories.filter(g=>g.name!=='Жанр не указан').map(g=>fact(g.name,n(g.count))).join(''))
    if(items.some(t=>t.ticketCount>1)){
      const total=items.reduce((sum,t)=>sum+Math.max(1,t.ticketCount),0)
      body+='<p>По заказам найдено '+(items.every(t=>t.ticketCount)?'':'как минимум ')+words(total,'билет','билета','билетов')+'. В одном заказе может быть несколько билетов.</p>'
    }
  }
  if(s.id==='money')items=[...d.combined.items,...d.combined.missing].sort((a,b)=>b.date.localeCompare(a.date))
  const rows=items.slice(0,100).map(e=>`<div class="wr-item"><strong>${esc(e.kind?label(e):e.title)}</strong>
    <span>${day(e.date,true)}${e.currency?' · '+fmt(e.amount,e.currency):''}${e.originalCurrency?' ('+fmt(e.originalAmount,e.originalCurrency)+')':e.currency&&e.currency!=='RUB'?' · нет курса':''}</span>
    <div class="actions">${e.source||e.sources?.[0]?button('letter','Открыть письмо',e.source||e.sources[0]):''}${d.preview||s.id==='culture'?'':button('edit','Исправить',e.id)}</div></div>`).join('')
  return body+rows+(items.length>100?'<p>Здесь последние 100 записей. Все записи доступны в полном обзоре.</p>':'')
}

export function bindViewer(main,access){
  let origin
  const active=()=>main.dataset.view==='wrapped'&&!document.querySelector('dialog[open]')
  function move(delta){
    const step=main.querySelector('.wr-segment[aria-current]')
    const next=delta>0?step?.nextElementSibling:step?.previousElementSibling
    next?.click()
  }
  document.addEventListener('keydown',e=>{
    if(!active()||e.metaKey||e.altKey||e.ctrlKey)return
    if(e.key==='Escape'){main.querySelector('[data-act=wr-close]')?.click();return}
    const grid=e.target.closest('.wr-year')
    if(grid){
      const offset={ArrowRight:1,ArrowDown:7,ArrowLeft:-1,ArrowUp:-7}[e.key]
      const day=Number(grid.getAttribute('aria-valuenow'))-1
      if(offset||e.key==='Home'||e.key==='End'){
        e.preventDefault()
        selectDay(grid,e.key==='Home'?0:e.key==='End'?access.data().mail.daily.length-1:day+offset)
      }
      return
    }
    if(e.target.closest('input,select,textarea,[contenteditable],[aria-pressed],[role=slider],[role=radiogroup],[role=tablist]'))return
    const delta={ArrowRight:1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1}[e.key]
    if(delta){e.preventDefault();move(delta)}
  })
  main.addEventListener('touchstart',e=>{
    origin=active()&&e.touches.length===1&&!e.target.closest('button,input,select,a,.wr-year,label')?e.touches[0]:null
  },{passive:true})
  main.addEventListener('touchend',e=>{
    if(!origin||!active())return
    const dx=e.changedTouches[0].clientX-origin.clientX
    const dy=e.changedTouches[0].clientY-origin.clientY
    if(Math.abs(dx)>55&&Math.abs(dx)>Math.abs(dy)*1.6)move(dx<0?1:-1)
    origin=null
  },{passive:true})
  function selectDay(grid,index){
    const m=access.data().mail
    const i=Math.max(0,Math.min(m.daily.length-1,index))
    grid.querySelector('.wr-picked')?.classList.remove('wr-picked')
    grid.querySelector('[data-day="'+i+'"]')?.classList.add('wr-picked')
    grid.nextElementSibling.textContent=dayLabel(m,i)
    grid.setAttribute('aria-valuenow',String(i+1))
    grid.setAttribute('aria-valuetext',dayLabel(m,i))
  }
  for(const name of ['pointermove','click'])main.addEventListener(name,e=>{
    if(e.target.dataset.day&&active())selectDay(e.target.closest('.wr-year'),Number(e.target.dataset.day))
  })
  main.addEventListener('input',e=>{
    if(!active()||!e.target.matches('.wr-routes input'))return
    const s=access.state()
    s.trip=Number(e.target.value)
    const tmp=document.createElement('template')
    tmp.innerHTML=travel(access.data(),s)
    const next=tmp.content.querySelector('.wr-routes')
    const old=e.target.closest('.wr-routes')
    old.firstElementChild.replaceWith(next.firstElementChild)
    const label=next.querySelector('input').getAttribute('aria-valuetext')
    e.target.setAttribute('aria-valuetext',label)
    e.target.parentNode.firstChild.textContent=label
    old.lastElementChild.replaceWith(next.lastElementChild)
  })
}

// Системному меню передаём только готовый файл. В адресе страницы есть ключ сеанса.
function pictureName(img){
  const year=img.closest('.wr-stage')?.dataset.year
  return 'my-mail'+(year?'-'+year:'')+'.png'
}
function pictureFile(img){
  const encoded=pictureURL(img)
  const prefix='data:image/png;base64,'
  if(!encoded.startsWith(prefix))throw new Error()
  const bytes=Uint8Array.from(atob(encoded.slice(prefix.length)),c=>c.charCodeAt(0))
  return new File([bytes],pictureName(img),{type:'image/png'})
}

export async function sharePicture(main,fallback){
  const img=main.querySelector('.wr-preview img')
  const result=main.querySelector('#wr-result')
  result.hidden=true
  let file
  try{file=pictureFile(img)}
  catch{
    result.textContent='Не удалось создать PNG'
    result.hidden=false
    return
  }
  const payload={files:[file]}
  const system=main.querySelector('[data-act=wr-share]')?.dataset.val==='share'
  try{
    if(system){
      if(!navigator.canShare?.(payload))return fallback(true)
      await navigator.share(payload)
      return
    }
    await navigator.clipboard.write([new ClipboardItem({'image/png':file})])
    result.textContent='PNG скопирован'
    result.hidden=false
  }catch(err){
    if(err?.name==='AbortError'||!img.isConnected)return
    fallback(system)
  }
}

export async function saveMovie(main,data,state){
  const control=main.querySelector('[data-act=wr-video]')
  if(!control)return
  if(control.job)return control.job.abort()
  const controller=control.job=new AbortController()
  const {signal}=controller
  const result=main.querySelector('#wr-result')
  const label=control.textContent
  const reset=()=>{if(document.hidden||!control.isConnected)controller.abort()}
  const observer=new MutationObserver(reset)
  observer.observe(main,{childList:true,subtree:true})
  document.addEventListener('visibilitychange',reset)
  const caption=control.dataset.caption
  control.dataset.caption='Отмена'
  control.textContent='Отменить'
  control.title='Прервать создание видео'
  result.hidden=false
  try{
    const {facts}=selectedFacts(data,state,state.design)
    const {file,format}=await movie(facts,state.format===1,state.design,signal,format=>{
      result.textContent='Запись '+format+'…'
    })
    if(!control.isConnected||signal.aborted)return
    const url=URL.createObjectURL(file)
    try{
      const link=document.createElement('a')
      link.href=url
      link.download='my-mail-'+data.year+'.'+format.toLowerCase()
      document.body.append(link)
      link.click()
      link.remove()
      result.textContent=format+' в загрузках'
    }finally{setTimeout(()=>URL.revokeObjectURL(url),60000)}
  }catch{
    result.textContent=signal.aborted?'Запись отменена':'Не удалось записать видео'
  }finally{
    document.removeEventListener('visibilitychange',reset)
    observer.disconnect()
    control.dataset.caption=caption
    control.textContent=label
    control.title='Скачать анимацию без звука'
    control.job=null
  }
}

export function savePicture(main){
  const img=main.querySelector('.wr-preview img')
  const result=main.querySelector('#wr-result')
  try{
    const link=document.createElement('a')
    link.href=pictureURL(img)
    link.download=pictureName(img)
    document.body.append(link)
    link.click()
    link.remove()
    result.textContent='PNG в загрузках'
  }catch{result.textContent='Не удалось сохранить PNG'}
  result.hidden=false
}
