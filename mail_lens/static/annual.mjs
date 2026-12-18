import {inRubles} from './exchange.mjs'
import {activity,shopSpending} from './everyday.mjs'
import {moments} from './moments.mjs'
import {choices} from './stamp.mjs'
import {groupsBy,counted,categoryOf,sum,personal,leisure} from './model.mjs'

const months=(p,y)=>Array.from({length:12},(_,i)=>{
  const month=y+'-'+String(i+1).padStart(2,'0')
  return {month,received:0,sent:0,...p?.months?.find(row=>row.month===month)}
})
const total=(rows,key)=>rows.reduce((n,r)=>n+r[key],0)

export function mailYear(r,year=defaultYear(r,reviewYears(r))){
  const start=year+'-01-01',end=year+'-12-31',priorYear=String(+year-1)
  const p=r.profile
  const series=months(p,year).map(m=>m.month<=r.asof.slice(0,7)?m:{month:m.month,received:0,sent:0})
  const received=total(series,'received'),sent=total(series,'sent')
  const through=r.asof>end?end:r.asof
  const days=(Date.parse(through)-Date.parse(start))/86400000+1
  const activity=received?[p?.yearActivity,p?.previousActivity].find(a=>a?.year===year):null
  const daily=activity?.daily?.slice(0,days)||[]
  const senders=daily.length===activity?.daily?.length?(activity.senders||[]).filter(s=>s.name?.trim()&&s.count>0&&s.count<=received):[]
  const last=new Date(Date.parse(through)+86400000)
  const finished=through===end?12:last.getUTCMonth()
  const previous=months(p,priorYear).slice(0,finished)
  const prior=total(previous,'received')
  // В годовом окне первые письма ящика ещё не загружены. Пустое 1 января
  // не мешает сравнению, если за границей окна осталась более ранняя почта.
  const earlier=r.coverage?.year_preview===true&&r.coverage.earlier_mail_pending===true&&year===r.asof.slice(0,4)
  const compare=p?.complete&&prior>0&&p.first_received&&(earlier||p.first_received<=priorYear+'-01-01')?
    {before:prior,now:total(series.slice(0,finished),'received'),finished}:null
  return {year,received,sent,daily,senders,series,through,compare,complete:!!p?.complete}
}

const modeNames={car:'Каршеринг',scooter:'Самокаты',bike:'Велосипеды',rental:'Прокат'}
function cityYear(report,through,year){
  const start=year+'-01-01'
  const rides=(report.cityRides||[]).filter(t=>Object.hasOwn(modeNames,t.mode)&&t.date>=start&&t.date<=through)
  if(!rides.length)return null
  const modes=groupsBy(rides,t=>t.mode).map(([mode,group])=>({mode,name:modeNames[mode],count:group.length}))
    .sort((a,b)=>b.count-a.count)
  const mentions=(report.cityMentions||[]).filter(item=>{
    const date=report.sources?.[item.source]?.date
    return date>=start&&date<=through
  })
  return {rides,modes,mentions,days:new Set(rides.map(t=>t.date)).size}
}

// Один проход по записям. Год доступен только при наличии хотя бы одного факта.
export function reviewYears(r,edits={}){
  if(!r||r.mode!=='general')return []
  const years=new Set()
  const add=day=>{
    if(day&&day<=r.asof&&/^\d{4}-/.test(day))years.add(day.slice(0,4))
  }
  for(const m of r.profile?.months||[])if(m.sent||m.received)add(m.month+'-01')
  for(const t of r.taxiRides||[])add(t.date)
  for(const t of r.marketOrders||[])if(t.count>0)add(t.year+'-01-01')
  for(const t of r.cityRides||[])if(Object.hasOwn(modeNames,t.mode))add(t.date)
  for(const o of counted(r,edits))if(o.currency&&o.amount)add(o.date)
  const routes=new Set(r.trips.flatMap(t=>t.events))
  for(const e of r.events)if(personal(e,edits)&&(leisure(e)||routes.has(e.id))&&
    e.sources?.some(k=>r.sources?.[k]?.date<=r.asof))add(e.date)
  // Ранние подтверждения нужны для расчёта, но старые годы ещё собираются.
  if(r.coverage?.year_preview===true){
    const current=r.asof.slice(0,4)
    return years.has(current)?[current]:[]
  }
  return [...years].sort().reverse()
}

export function defaultYear(r,years){
  const previous=String(Number(r?.asof.slice(0,4))-1)
  if(r?.asof.slice(5,7)==='01'&&years.includes(previous))return previous
  return years[0]||r?.asof.slice(0,4)
}

export function eligible(r,edits={},year){
  const years=reviewYears(r,edits)
  return year==null?years.length>0:years.includes(year)
}

const unknown=new Set(['','Без категории','Нужно уточнить покупку','Продавец не определён'])
function summarize(code,items,edits){
  const groups=groupsBy(items,row=>{
    const name=categoryOf(row,edits)?.trim()||''
    return unknown.has(name)?'Без категории':name
  }).map(([name,group])=>({name,value:sum(group)})).sort((a,b)=>b.value-a.value)
  const positive=groups.filter(g=>g.value>0)
  const base=total(positive,'value')
  const chart=expenseLinks({groups}).map(({name,value})=>({name,value}))
  return {code,net:sum(items),base,chart,groups,items:items.slice().sort((a,b)=>b.date.localeCompare(a.date))}
}

function topServices(rows,field){
  return groupsBy(rows.filter(row=>row.title?.trim()),row=>row.title.trim())
    .map(([title,group])=>({title,count:field?total(group,field):group.length}))
    .sort((a,b)=>b.count-a.count).slice(0,3)
}

const plural=new Intl.PluralRules('ru')
export function expenseLinks(combined){
  const groups=combined.groups.filter(g=>g.value>0)
  const unknown=groups.find(g=>g.name==='Без категории')
  const known=groups.filter(g=>g!==unknown)
  const slots=unknown?4:5
  const shown=known.length>slots?slots-1:known.length
  const links=known.slice(0,shown).map(g=>({...g,category:g.name}))
  if(known.length>shown){
    const more=known.slice(shown)
    const label=({one:'категория',few:'категории',many:'категорий'})[plural.select(more.length)]
    links.push({name:`Ещё ${more.length} ${label}`,value:total(more,'value'),more})
  }
  if(unknown)links.push({...unknown,category:unknown.name})
  return links
}

export function assemble(r,edits={},selected,years=reviewYears(r,edits)){
  const year=selected??defaultYear(r,years)
  if(!years.includes(year))return null
  const start=year+'-01-01',end=year+'-12-31'
  const mail=mailYear(r,year)
  const {travel,culture,memory}=moments(r,edits,year)
  const paid=counted(r,edits).filter(o=>o.date>=start&&o.date<=mail.through&&o.currency)
  const money=groupsBy(paid,o=>o.currency).map(([code,items])=>summarize(code,items,edits))
    .sort((a,b)=>Number(b.code==='RUB')-Number(a.code==='RUB')||b.items.length-a.items.length)
  const {items,converted,missing}=inRubles(paid.filter(o=>o.amount))
  const combined={...summarize('RUB',items,edits),converted,missing}
  // Текущие подписки и рассылки за 30 дней уже не относятся к старому обзору.
  const streams=r.asof>end?[]:r.lists.filter(l=>l.recent>0&&edits[l.id]?.mark!=='done'&&edits[l.id]?.mark!=='keep')
  const subscriptions=r.asof>end?[]:r.subscriptions.filter(s=>!s.history_only&&['active','trial','possible','review'].includes(s.status)&&
    !['done','keep'].includes(edits[s.id]?.mark))
  const actions={messages:total(streams,'recent'),streams:streams.length,subscriptions:subscriptions.length}
  const brands={lists:topServices(streams,'recent'),subscriptions:topServices(subscriptions)}
  let everyday=activity(r,year)
  if(everyday?.shops.length||r.shopRecords?.some(record=>record.date.startsWith(year+'-')&&record.date<=r.asof)){
    const spending=shopSpending(r,year,edits)
    if(everyday?.shops.length||spending.groups.some(g=>g.amount>0)){
      everyday??={year,shops:[],orderCount:0,all:[]}
      everyday.spending=spending
    }
  }
  const city=cityYear(r,mail.through,year)
  const slides=['cover']
  if(mail.received||mail.sent)slides.push('mail')
  if(mail.daily.filter(Boolean).length>1)slides.push('days')
  if(mail.senders.length)slides.push('services')
  if(travel)slides.push('travel')
  if(everyday?.all.length)slides.push('everyday')
  if(city)slides.push('city')
  if(everyday?.spending)slides.push('shopping')
  if(culture)slides.push('culture')
  if(paid.some(o=>o.amount))slides.push('money')
  if(actions.messages||actions.subscriptions)slides.push('next')
  const data={year,years,mail,hasDirectory:!!r.profile?.services?.length,yearDirectory:!!(mail.senders.length&&[r.profile?.yearActivity,r.profile?.previousActivity].some(a=>a?.year===year&&a.services?.length)),travel,culture,memory,everyday,city,money,combined,actions,brands,slides,demo:!!r.demo,preview:r.coverage?.year_preview===true}
  if(choices(data).length)slides.push('stamp')
  slides.push('project')
  return data
}
