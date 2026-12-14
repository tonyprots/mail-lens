// Год определяет дата события. Письмо с подтверждением могло прийти раньше.
import {groupsBy,labels,leisure,personal} from './model.mjs'
import {titleOf} from './shows.mjs'
import {cityName} from './journeys.mjs'

const days=(a,b)=>(Date.parse(b)-Date.parse(a))/86400000
const key=s=>s.trim().toLowerCase().replace(/ё/g,'е')
const chronological=(a,b)=>a.date.localeCompare(b.date)||a.time.localeCompare(b.time)
const byLetter=(a,b)=>a.booked.localeCompare(b.booked)||chronological(a,b)
const leg=e=>!leisure(e)&&e.kind!=='hotel'
const category=e=>e.show_kind&&!['Другие события','Без категории'].includes(e.show_kind)?
  e.show_kind:({excursion:'Экскурсии',culture:'Жанр не указан'}[e.kind]||labels[e.kind])

function ranking(rows,field){
  return groupsBy(rows.filter(row=>row[field]),row=>key(row[field]))
    .map(([,entries])=>({name:entries[0][field],count:entries.length}))
    .sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name,'ru'))
}

function facts(report,edits,year){
  const items=[]
  for(const e of report.events||[]){
    if(!e.date?.startsWith(year+'-')||e.date>report.asof||!personal(e,edits))continue
    const sources=(e.sources||[]).filter(id=>report.sources?.[id]?.date<=report.asof)
      .sort((a,b)=>report.sources[a].date.localeCompare(report.sources[b].date))
    if(!sources.length)continue
    const source=sources[0]
    items.push({id:e.id,kind:e.kind,title:leisure(e)?titleOf(e):e.title,date:e.date,time:e.time||'',end:e.end||'',end_time:e.end_time||'',
      city:cityName(e.city||''),origin:cityName(e.origin||''),venue:e.venue||'',category:category(e),ticketCount:e.ticket_count||0,
      source,sources,booked:report.sources[source].date,visited:edits[e.id]?.mark==='visited'})
  }
  return items.sort(chronological)
}

// Пребывание подтверждается интервалом брони или парой встречных билетов.
// По одному билету в город нельзя определить, сколько человек там пробыл.
function paths(report,items){
  const events=new Map(items.map(e=>[e.id,e]))
  const trips=[],intervals=[]
  for(const t of report.trips||[]){
    const path=t.events.map(id=>events.get(id)).filter(e=>e&&!leisure(e)).sort(chronological)
    if(!path.length)continue
    const stay=path.find(e=>e.kind==='hotel')
    const first=path[0],last=path.at(-1)
    const city=stay?.city||first.city
    const end=path.reduce((d,e)=>(e.end||e.date)>d?e.end||e.date:d,first.date)
    const trip={id:t.id,city,date:first.date,end,items:path}
    trips.push(trip)
    const round=first!==last&&first.origin===last.city&&first.city===last.origin
    const start=stay?.date||first.end||first.date
    const stop=stay?.end||(round?last.date:'')
    if(city&&stop>=start)intervals.push({start,stop,trip})
  }
  // Сопоставляем и те билеты, которые распознаны после сборки поездок.
  // Если есть пересечение, событие остаётся только в культурной афише.
  const openings=intervals.sort((a,b)=>a.start.localeCompare(b.start))
  const closings=intervals.slice().sort((a,b)=>a.stop.localeCompare(b.stop))
  const cities=new Map()
  let enter=0,exit=0
  for(const show of items){
    if(!leisure(show)||!show.city)continue
    while(enter<openings.length&&openings[enter].start<=show.date){
      const {trip}=openings[enter++]
      const city=key(trip.city)
      if(!cities.has(city))cities.set(city,new Set())
      cities.get(city).add(trip)
    }
    while(exit<closings.length&&closings[exit].stop<show.date){
      const {trip}=closings[exit++]
      cities.get(key(trip.city)).delete(trip)
    }
    const matches=cities.get(key(show.city))
    if(matches?.size===1)matches.values().next().value.items.push(show)
  }
  for(const trip of trips)trip.items.sort(chronological)
  return trips.sort((a,b)=>a.date.localeCompare(b.date))
}

// Каждую прошедшую ночь учитываем один раз даже при пересечении броней.
function nights(items,through){
  let count=0,last=''
  for(const e of items){
    if(e.kind!=='hotel'||!e.end)continue
    const start=e.date>last?e.date:last,end=e.end>through?through:e.end
    if(end<=start)continue
    count+=days(start,end)
    last=end
  }
  return count
}

function travelStats(trips,through){
  const byId=new Map()
  for(const trip of trips)for(const e of trip.items)if(!leisure(e))byId.set(e.id,e)
  const items=[...byId.values()].sort(chronological)
  const routes=groupsBy(items.filter(e=>leg(e)&&e.origin&&e.city&&e.origin!==e.city),
    e=>JSON.stringify([e.kind,key(e.origin),key(e.city)]))
    .map(([,rows])=>{
      const {id,city,origin,kind}=rows[0]
      // Несколько билетов на один рейс не удваивают путь.
      const count=new Set(rows.map(e=>e.date+' '+e.time)).size
      return {id,city,origin,kind,count}
    }).sort((a,b)=>b.count-a.count)
  return {trips,items,routes,cities:ranking(trips,'city'),nights:nights(items,through)}
}

function memories(trips,items,edits){
  const candidates=[]
  for(const trip of trips){
    const rows=trip.items
    if(new Set(rows.map(e=>e.source)).size<2)continue
    const shows=rows.filter(leisure)
    if(!shows.length&&!(rows.some(leg)&&rows.some(e=>e.kind==='hotel')))continue
    const weekend=days(trip.date,trip.end)<=4&&shows.some(e=>[0,6].includes(new Date(e.date).getUTCDay()))
    const letters=rows.slice().sort(byLetter)
    const gap=days(letters[0].booked,trip.date)
    const priority=Number(shows.length>0)*4+Number(rows.some(e=>edits[e.id]?.mark==='star'))*2+
      Number(rows.some(e=>e.visited))
    candidates.push({priority,kind:weekend?'weekend':'trip',city:trip.city,
      days:gap>=0?gap:null,items:rows,letters})
  }
  candidates.sort((a,b)=>b.priority-a.priority||b.items.length-a.items.length)
  const selected=[],used=new Set()
  function add(row){
    if(!row||selected.length>=3||row.items.some(e=>used.has(e.id)))return
    const {kind,city,days,items,letters}=row
    selected.push({kind,city,days,items,letters})
    for(const e of items)used.add(e.id)
  }
  add(candidates[0])
  for(const [,visits] of groupsBy(trips.filter(t=>t.city),t=>key(t.city))){
    const first=visits[0],last=visits.at(-1)
    if(first.end>=last.date)continue
    const arrivals=[first,last].map(t=>t.items.find(e=>!leisure(e)&&e.city===t.city))
    if(!arrivals.every(Boolean)||arrivals[0].source===arrivals[1].source)continue
    add({kind:'return',city:first.city,days:days(first.date,last.date),
      items:arrivals,letters:arrivals.slice().sort(byLetter)})
    if(selected.at(-1)?.kind==='return')break
  }
  // Если есть целая история, не заменяем её одним из тех же билетов.
  for(const candidate of candidates)add(candidate)
  let longest=0,wait
  for(const e of items){
    const gap=days(e.booked,e.date)
    if(used.has(e.id)||gap<7||gap<=longest)continue
    longest=gap
    wait={kind:'wait',city:e.city,days:gap,items:[e],letters:[e]}
  }
  add(wait)
  return selected.length?selected:null
}

export function moments(report,edits={},year=report.asof?.slice(0,4)){
  if(report.mode==='health'||!report.asof)return {travel:null,memory:null,culture:null}
  const items=facts(report,edits,year)
  const trips=paths(report,items)
  const tickets=items.filter(leisure)
  const next=String(Number(year)+1)+'-01-01'
  return {
    travel:trips.length?travelStats(trips,report.asof<next?report.asof:next):null,
    memory:memories(trips,items,edits),
    culture:tickets.length?{items:tickets,visited:tickets.filter(e=>e.visited).length,
      venues:ranking(tickets,'venue'),categories:ranking(tickets,'category')}:null,
  }
}
