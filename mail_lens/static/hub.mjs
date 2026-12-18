import {counted,groupsBy,sum} from './model.mjs'
import {inRubles} from './exchange.mjs'
import {rides,duration,orders as orderLabel,shopYears,hasOrders,shopStages} from './everyday.mjs'
import {brandMark} from './brands.mjs'
import {latestShow,hasShows} from './shows.mjs'
import {journeySummary} from './journeys.mjs'
import {upcoming,paymentChecks} from './billing.mjs'
import {esc} from './model.mjs'
const n=v=>new Intl.NumberFormat('ru-RU').format(v)
const plural=new Intl.PluralRules('ru')
const pluralize=(v,a,b,c)=>n(v)+' '+({one:a,few:b,many:c}[plural.select(v)]||c)
const mail=v=>pluralize(v,'письмо','письма','писем')
const month=new Intl.DateTimeFormat('ru-RU',{year:'numeric',month:'long',day:'numeric',timeZone:'UTC'})
const compact=new Intl.DateTimeFormat('ru-RU',{month:'long',day:'numeric',timeZone:'UTC'})
const day=(stamp,short=false)=>Number.isFinite(Date.parse(stamp))?(short?compact:month).format(new Date(stamp)).replace(/ г\.$/,'').replace(' ',' '):''
const money=(v,c)=>v!=null&&c?(v%100?(v/100).toLocaleString('ru-RU',{minimumFractionDigits:2}):n(v/100))+' '+({RUB:'₽',EUR:'€',USD:'$',KZT:'₸'}[c]||c):''
const arrow='<svg aria-hidden="true" width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M7 4l6 6-6 6"/></svg>'
const line=(v,max)=>`<svg class="hx-rule" viewBox="0 0 250 6" preserveAspectRatio="none" aria-hidden="true"><rect width="250" height="6" rx="3" fill="var(--track)"/><rect width="${Math.round(250*v/Math.max(1,max))}" height="6" rx="3" fill="currentColor"/></svg>`

export function verification(report,links={},letter){
  const c=report.coverage
  if(c?.evidence_failed)return '<p>Не удалось завершить сверку с письмами. Итоги обзора сохранены.</p>'
  const rows=[]
  let conflicts=0
  for(const [key,label] of [['amounts','Суммы платежей'],['dates','Даты событий'],['orders','Номера заказов']]){
    const values=['matched','conflict','unknown'].map(s=>c?.[key+'_'+s])
    if(!values.every(v=>Number.isSafeInteger(v)&&v>=0)||!values.some(Boolean))continue
    const [same,different,unknown]=values
    conflicts+=different
    rows.push(`<div class="fix-summary"><strong>${label}</strong><span>Совпало ${n(same)} · расхождений ${n(different)} · не хватило данных ${n(unknown)}</span></div>`)
  }
  if(!rows.length)return ''
  const buttons=new Map()
  if(conflicts){
    for(const [group,subject] of [['operations','Платёж'],['events','Событие'],['shopRecords','Заказ'],['ozonOrders','Заказ']]){
      for(const row of report[group]||[]){
        if(row.evidence_conflict!==true)continue
        const refs=[...row.sources,...(row.updates||[]).map(u=>u.source)]
        for(const ref of refs){
          const src=report.sources?.[ref]
          if(src&&!buttons.has(ref)&&typeof links[ref]==='string'&&/^\d{5,23}$/.test(links[ref])){
            buttons.set(ref,letter(subject+' · письмо от '+day(src.date),ref))
          }
        }
      }
    }
  }
  const title='Сверка с письмами'+(conflicts?' · Расхождений '+n(conflicts):'')
  return `<details data-id="verification"><summary>${title}</summary><div class="stack">
    <p>Проверили поля на момент сбора по письмам и доступным вложениям. Для отелей заезд и выезд считаем отдельно.</p>
    ${rows.join('')}
    ${conflicts?'<p>Расхождения не меняют итоги автоматически. Проверьте спорные записи по оригиналам.</p>':''}
    ${buttons.size?'<p>При открытии в Почте письмо может стать прочитанным.</p><div class="actions">'+[...buttons.values()].join('')+'</div>':''}
    </div></details>`
}

export function coverageWarning(c){
  if(!(c?.partial||c?.interrupted||c?.reading_stopped||c?.unread_stopped))return null
  const failure=[
    ['rate_limited','Почта временно ограничила число запросов.'],
    ['access_denied','Почта отказала в доступе.'],
    ['certificate_failed','Не удалось проверить сертификат Почты.'],
    ['connection_failed','Соединение с Почтой прервалось.'],
    ['unread_stopped','Не удалось подтвердить, что письмо осталось непрочитанным. Остальные непрочитанные пропущены.'],
    ['schema_failed','Не удалось надёжно разобрать ответ Почты. Сбор остановлен.'],
    ['mail_failed','Почта вернула ошибку.'],
    ['limited','Достигнут лимит выборки.'],
    ['pagination_unknown','Не удалось проверить, все ли страницы получены.'],
  ].find(([flag])=>c[flag])?.[1]
  const count=v=>Number.isSafeInteger(v)&&v>=0
  const fraction=(done,total)=>count(done)&&count(total)&&done<total?n(done)+' из '+n(total):''
  // В старых снимках нет body_processed. Запрос мог не завершиться, поэтому используем только полученные тексты.
  const bodies=fraction(c.body_processed??c.bodies,c.body_planned)
  const lists=fraction(c.newsletters_processed,c.newsletters_planned)
  const headers=fraction(c.headers_unique,c.total)
  const skipped=c.read_errors||c.connection_skipped||c.schema_skipped
  const fewTexts=c.body_planned>0&&count(c.bodies)&&c.bodies*2<=c.body_planned
  const minor=!!(skipped||c.read_status_unknown)&&!failure&&!c.interrupted&&!c.reading_stopped&&
    !headers&&!bodies&&!lists&&!fewTexts
  let title='Часть писем могла не попасть в обзор'
  if(c.interrupted||headers){
    title=count(c.headers_unique)?'Проверено заголовков — '+(headers||n(c.headers_unique)):'Сбор заголовков прервался'
  }else if(bodies){
    title=c.body_processed==null?'Получено текстов — '+bodies:
      'Обработано '+bodies+(plural.select(c.body_planned)==='one'?' выбранного письма':' выбранных писем')
  }else if(c.reading_stopped&&lists){
    title='Проверено рассылок — '+lists
  }else if(c.reading_stopped)title='Чтение писем прервалось'
  else if(c.unread_stopped)title='Проверка непрочитанных писем прервалась'
  else if(c.limited)title='В обзоре только выбранные письма'
  else if(skipped)title='Писем без текста — '+n(skipped)
  else if(c.read_status_unknown)title='Писем без отметки о прочтении — '+n(c.read_status_unknown)
  const reason=failure||(c.interrupted||headers?'Не все заголовки удалось получить.':
    c.reading_stopped?'Сбор прервался до конца проверки.':
    c.connection_skipped?'Из-за сбоя связи не удалось получить отдельные тексты.':
    c.schema_skipped?'Не все ответы Почты удалось надёжно разобрать.':
    c.read_status_unknown?'Тексты без отметки о прочтении пропущены.':'Часть данных недоступна.')
  const resume=c.resume_available?
    'Сбор можно продолжить с тем же подключением в течение суток с последней записи.'+
      (c.resume_limited?' При продолжении часть данных придётся получить заново.':''):''
  return {title,reason,resume,minor}
}

export function dots(values,asof){
  if(!values?.some(v=>v>0))return ''
  const start=Date.parse(asof)-(values.length-1)*86400000
  const peak=Math.max(1,...values)
  const weekday=(new Date(start).getUTCDay()+6)%7
  const pad=Array.from({length:weekday},(_,i)=>`<span class="hx-pad" title="${day(new Date(start-(weekday-i)*86400000).toISOString(),true)} за пределами 90 дней" aria-hidden="true"></span>`).join('')
  return pad+values.map((v,i)=>{
    const stamp=new Date(start+i*86400000).toISOString().slice(0,10)
    const description=day(stamp,true)+' · '+mail(v)
    return `<span role="img" class="hx-cell fill-${Math.ceil(v/peak*4)}" data-hint="${esc(description)}" aria-label="${esc(description)}"></span>`
  }).join('')
}

export function rhythms(p,asof){
  const values=p.last90
  if(!p.received||!p.active_days)return ''
  const recent=p.recent>0&&values?.length===90&&values.some(v=>v>0)
  const delta=p.recent-p.previous
  const compare=p.complete&&Date.parse(asof)-Date.parse(p.first_received)>=179*86400000?
    delta?'На '+mail(Math.abs(delta))+(delta>0?' больше':' меньше')+', чем за предыдущие 90 дней.':'Столько же, сколько за предыдущие 90 дней.':'По выбранным письмам.'
  const max=recent?Math.max(...values):0
  const start=new Date(Date.parse(asof)-89*86400000).toISOString().slice(0,10)
  const peak=recent?new Date(Date.parse(start)+values.lastIndexOf(max)*86400000).toISOString().slice(0,10):''
  const heat=!recent?'':`<section class="hx-heat"><div class="hx-stack"><h2>Последние 90 дней</h2><strong class="hx-number">${mail(p.recent)}</strong><p>${compare}</p></div>
    <div class="hx-chart"><div class="hx-key"><span>${['Вс','Пн','Вт','Ср','Чт','Пт','Сб'][new Date(start).getUTCDay()]}, ${day(start,true)}</span><span>${day(asof,true)}</span></div>
    <div class="hx-matrix"><div class="hx-weeknames" aria-hidden="true"><span>Пн</span><span>Вт</span><span>Ср</span><span>Чт</span><span>Пт</span><span>Сб</span><span>Вс</span></div><div tabindex="0" role="group" aria-label="Столбик — неделя с понедельника. Перемещайтесь стрелками" class="hx-grid">${dots(values,asof)}</div></div>
    <div class="hx-scale"><small>Меньше писем</small><span class="hx-legend">${[0,1,2,3,4].map(t=>`<i class="fill-${t}"></i>`).join('')}</span><small>Больше</small></div>
    <output id="hx-day" aria-live="polite">Пик — ${day(peak,true)} · ${mail(max)}</output></div></section>`
  const top=Math.max(0,...p.weekdays||[])
  if(!top)return heat?`<div class="hx-pair">${heat}</div>`:''
  const pos=p.weekdays.indexOf(top)
  const days='Пн Вт Ср Чт Пт Сб Вс'.split(' ')
  const week='понедельникам вторникам средам четвергам пятницам субботам воскресеньям'.split(' ')
  const labels=p.weekdays.map((v,i)=>`<span><b>${n(v)}</b><svg viewBox="0 0 44 112" aria-hidden="true"><rect x="3" y="${112-112*v/top}" width="38" height="${112*v/top}" rx="6" fill="${i===pos?'var(--accent)':'var(--muted-blue)'}"/></svg><small>${days[i]}</small></span>`).join('')
  return `<div class="hx-pair">${heat}<section class="hx-week"><div class="hx-stack"><h2>Больше всего писем приходит по ${week[pos]}</h2><p>${pluralize(p.active_days,'день','дня','дней')} с входящими. В среднем ${mail(Math.round(p.received/p.active_days))} за такой день.</p></div><div class="hx-daybars">${labels}</div></section></div>`
}

const avatar=(title,domain)=>`<span class="hx-avatar">${brandMark(title,domain)}</span>`
function person(row,max){
  return `<div class="hx-person"><span>${esc(row.title)}</span><b>${n(row.count)}</b>${line(row.count,max)}</div>`
}
const more=(dest,title,lead,desc,action,extra='')=>`<button class="hx-action" data-go="${dest}"><span class="hx-kicker">${esc(title)}${arrow}</span><strong>${esc(lead)}</strong>${desc?`<span>${esc(desc)}</span>`:''}${extra}<em>${esc(action)}</em></button>`
export function leaders(p,r,recent=false){
  const people=p.services?.length?p.services:p.senders||[]
  const hasRecent=people.some(s=>s.recent>0)
  recent=!!recent&&hasRecent
  const field=recent?'recent':'count'
  const rows=people.map((item,idx)=>({...item,idx})).filter(x=>x[field]>0)
    .sort((a,b)=>b[field]-a[field]).slice(0,5)
  const tabs=[['all','Всё время'],['recent','90 дней']].map(([value,label])=>
    `<button data-act="sender-period" data-val="${value}" aria-pressed="${recent===(value==='recent')}">${label}</button>`).join('')
  const entries=rows.map(row=>`<button class="hx-rank" data-act="sender" data-val="${row.idx}">
    ${avatar(row.title,row.domain)}<span class="hx-rank-info"><span>${esc(row.title)}</span>${line(row[field],rows[0][field])}</span><b>${n(row[field])}</b></button>`).join('')
  const frequent=rows.length?`<section class="hx-leaders"><h2>${p.services?.length?'Какие сервисы пишут чаще':'Кто пишет чаще'}</h2>${hasRecent?`<div class="db-switch">${tabs}</div>`:''}
    <div class="hx-rows">${entries}</div>
    ${p.services?.length?`<button class="hx-service-link" data-go="services">Все сервисы${arrow}</button>`:''}</section>`:''
  const shops=r.marketOrders||!r.order_count?[]:r.shopping?.filter(s=>s.count>0).slice(0,3)||[]
  const orders=shops.length?`<section class="hx-leading"><h2>Заказы за 365 дней</h2><strong class="hx-number">${pluralize(r.order_count,'заказ','заказа','заказов')}</strong>${shops.map(shop=>person(shop,shops[0].count)).join('')}<small>По номерам заказов в темах писем.</small></section>`:''
  return {frequent,orders}
}
const serviceGroups=new Map([
  ['Интернет-сервисы',['Google','Google Play','Apple','Microsoft','Яндекс ID','Яндекс Диск','Яндекс Почта','Яндекс 360','Облако Mail','Dropbox']],
  ['Разработка',['GitHub','GitLab','Replit','Vercel','REG.RU','Yandex Cloud','Хабр','Atlassian','Twitter API','X API','TwitterAPI.io','Telemetr']],
  ['Искусственный интеллект',['OpenAI','ChatGPT','Claude','Anthropic','ElevenLabs','OpenRouter','Cursor','Midjourney','Perplexity']],
])
function serviceCategory(s){
  for(const [name,items] of serviceGroups)if(items.includes(s.title))return name
  return s.category
}
export function directory(p,state={},showLists=true){
  const all=(p.services||[]).map((s,idx)=>({...s,idx,gain:s.recent-s.previous})).filter(s=>s.count>0)
  const active=all.filter(s=>s.recent>0)
  const change=active.filter(s=>s.gain>0).sort((a,b)=>b.gain-a.gain)
  const use=all.filter(s=>s.confirmations>0).sort((a,b)=>(b.last_use||'').localeCompare(a.last_use||''))
  const activity=state.year&&state.year===p.previousActivity?.year?p.previousActivity:p.yearActivity
  const yearly=activity?.services||[]
  const options=all.length?[['count','За всё время',all]]:[]
  if(yearly.some(s=>s.count>0))options.push(['annual','За '+activity.year+' год',yearly.map((s,idx)=>({...s,idx,annual:s.count})).filter(s=>s.count>0)])
  if(!options.length)return ''
  if(active.length)options.push(['recent','За 90 дней',active])
  if(use.length)options.push(['confirmations','С подтверждениями',use])
  if(p.complete&&change.length)options.push(['gain','Пишут чаще',change])
  const [field,label,group]=options.find(([k])=>k===state.field)||options.find(([k])=>k==='annual')||options[0]
  const allTypes=groupsBy(group,serviceCategory).sort((a,b)=>b[1].length-a[1].length)
  const types=allTypes.map(([name,items])=>`<button class="hx-type" data-act="service-type" data-val="${esc(name)}" aria-pressed="${state.type===name}">
    ${person({title:name,count:items.length},allTypes[0][1].length)}</button>`).join('')
  const tabs=options.map(([k,name,rows])=>`<button data-act="service-mode" data-val="${k}" aria-pressed="${k===field}">${name} · ${n(rows.length)}</button>`).join('')
  const type=group.some(s=>serviceCategory(s)===state.type)?state.type:''
  const rows=group.filter(s=>!type||serviceCategory(s)===type)
  if(field!=='confirmations')rows.sort((a,b)=>b[field]-a[field])
  const limit=state.limit||15
  const lines=rows.slice(0,limit).map(s=>{
    const text=field==='confirmations'?'Последнее подтверждение · '+day(s.last_use):
      field==='gain'?mail(s.previous)+' → '+mail(s.recent):'Последнее письмо · '+day(s.last)
    return `<button class="hx-rank" data-act="${field==='annual'?'annual-sender':'sender'}" data-val="${s.idx}">${avatar(s.title,s.domain)}<span class="hx-rank-info"><strong>${esc(s.title)}</strong><small>${text}</small></span><b>${field==='gain'?'+':''}${n(s[field])}</b></button>`
  }).join('')
  const help=field==='gain'?'Сравниваем два последних периода по 90 дней. Справа указана разница в числе писем.':
    field==='confirmations'?'Считаем подтверждения в темах писем. У одного заказа их может быть несколько.':
    field==='annual'?'Письма с 1 января от компаний из справочника.':
    field==='recent'?'Сколько писем пришло за последние 90 дней.':'Сколько писем от каждого сервиса нашлось за всё время.'
  return `<div class="row"><h1>Сервисы</h1><button data-go="year">К обзору почты</button></div>
    <div class="row hx-service-intro"><p>Эти сервисы часто присылают вам уведомления, чеки и рассылки.</p>
      ${showLists?`<button data-go="lists">Перейти к рассылкам${arrow}</button>`:''}</div>
    ${options.length>1?`<div class="actions hx-modes">${tabs}</div>`:''}
    ${!group.length?'<p>По этому фильтру писем нет.</p>':`<div class="hx-catalog">
      <section><h2>По категориям</h2><div class="hx-types">${types}</div>
      ${type?'<button data-act="service-type" data-val="">Все категории</button>':''}</section>
      <section><h2>${esc(type||label)}</h2><small>${help}</small><div class="hx-stack">${lines}</div>
      ${rows.length>limit?'<button data-act="more-services">Показать ещё</button>':''}</section></div>`}`
}

const preferredYear=years=>years.at(-1)
export function sectionsFor(r,d={}){
  if(!r||r.mode!=='general')return new Set()
  const sections=new Set(['year'])
  if([r.profile?.services,r.profile?.yearActivity?.services,r.profile?.previousActivity?.services].some(rows=>rows?.some(s=>s.count>0)))sections.add('services')
  if(r.lists.length)sections.add('lists')
  if(r.subscriptions.length)sections.add('subscriptions')
  if(counted(r,d).some(o=>o.currency&&o.amount)||paymentChecks(r).length)sections.add('money')
  if(journeySummary(r,d))sections.add('life')
  if(hasShows(r,d))sections.add('film')
  if(hasOrders(r))sections.add('orders')
  if([r.taxiRides,r.cityRides].some(rows=>rows?.some(t=>t.date<=r.asof))||hasRentalNotice(r))sections.add('taxi')
  return sections
}
const hasRentalNotice=r=>r?.cityMentions?.some(t=>r.sources?.[t.source]?.date<=r.asof)
export const transportTitle=r=>r?.cityRides?.some(t=>t.date<=r.asof)||hasRentalNotice(r)?'По городу':'Такси'
function taxiCard(r){
  const all=[...r.taxiRides||[],...r.cityRides||[]].filter(t=>t.date<=r.asof)
  const years=new Set(all.map(t=>t.date.slice(0,4)))
  const year=preferredYear([...years].sort())
  if(!year)return hasRentalNotice(r)?more('taxi','По городу','Письма о прокате',
    [...new Set(r.cityMentions.map(m=>m.provider))].join(', '),'Открыть письма',''):''
  const list=all.filter(t=>t.date.startsWith(year+'-'))
  const providers=[...new Set(list.map(t=>t.provider||(!t.mode?'Яндекс Go':'')).filter(Boolean))]
  const marks=providers.slice(0,3).map(brandMark).join('')
  const rentals=list.filter(t=>t.mode).length,taxi=list.length-rentals
  const lead=[taxi?rides(taxi)+(rentals?' на такси':''):'',rentals?pluralize(rentals,'аренда','аренды','аренд'):''].filter(Boolean).join(' · ')
  const total=key=>!(rentals&&taxi)&&list.every(t=>t[key]>0)?list.reduce((v,t)=>v+t[key],0):0
  const meters=total('meters'),minutes=total('minutes')
  const distance=meters>=1000?n(Math.round(meters/100)/10)+' км':meters?n(meters)+' м':''
  const summary=[distance,minutes?duration(minutes)+(rentals?' аренды':' в пути'):''].filter(Boolean).join(' · ')
  return more('taxi',transportTitle(r)+' за '+year+' год',lead,summary||providers.slice(0,3).join(', '),
    'История поездок',marks?`<span class="hx-logos">${marks}</span>`:'')
}
const shopUnits=new Map([
  ['shipment',['отправление','отправления','отправлений']],
  ['notice',['письмо с документами','письма с документами','писем с документами']],
  ['receipt',['чек','чека','чеков']],['sale',['продажа','продажи','продаж']],
  ['return',['возврат','возврата','возвратов']],
])
function ordersCard(r,legacy){
  const year=preferredYear(shopYears(r))
  if(!year)return legacy||''
  const shops=(r.marketOrders||[]).filter(s=>s.year===year&&s.count>0).sort((a,b)=>b.count-a.count)
  const count=shops.reduce((v,s)=>v+s.count,0)
  const records=(r.shopRecords||[]).flatMap(shopStages).filter(s=>s.date.startsWith(year+'-')&&s.date<=r.asof)
  const titles=[...new Set([...shops,...records].map(s=>s.title))]
  const marks=titles.slice(0,4).map(brandMark).join('')
  const kind=records[0]?.kind
  const unit=records.every(s=>s.kind===kind)&&shopUnits.get(kind)
  const lead=count?orderLabel(count):pluralize(records.length,...(unit||['уведомление','уведомления','уведомлений']))
  const summary=titles.slice(0,3).join(', ')+(titles.length>3?' и ещё '+n(titles.length-3):'')
  return more('orders','Заказы за '+year+' год',lead,summary,'Открыть историю заказов',
    marks?`<span class="hx-logos">${marks}</span>`:'')
}

export function highlights(r,d,orders){
  const bills=upcoming(r)
  const paid=bills[0]
  const plans=r.subscriptions.filter(x=>!x.history_only&&x.status!=='cancelled')
  const list=bills.length?bills:plans.length?plans:r.subscriptions
  const knownLogos=[...new Set(list.map(p=>p.title))].slice(0,3).map(brandMark).join('')
  const bill=!list.length?'':more('subscriptions',paid?'Ближайшие списания':plans.length?'Подписки':'История подписок',
    paid?[day(paid.next_date,true),money(paid.amount,paid.currency)].filter(Boolean).join(' · '):pluralize(list.length,'подписка','подписки','подписок'),
    paid?paid.title+(paid.next_estimated?' · прогноз по сроку подписки':' · дата из письма'):list.slice(0,3).map(p=>p.title).join(', '),
    'Посмотреть подписки',knownLogos?`<span class="hx-logos">${knownLogos}</span>`:'')
  const streams=r.lists.filter(x=>x.recent>0)
  const all=streams.reduce((v,s)=>v+s.recent,0)
  const frequent=groupsBy(streams,s=>s.title).map(([title,items])=>({title,sources:items[0].sources,count:items.reduce((v,s)=>v+s.recent,0)}))
    .sort((a,b)=>b.count-a.count).slice(0,3)
  const featured=all?frequent:r.lists.slice(0,3)
  const icons=featured.map(s=>brandMark(s.title,r.sources?.[s.sources?.[0]]?.domain)).join('')
  const newsletters=!r.lists.length?'':more('lists',all?'Рассылки за 30 дней':'История рассылок',
    all?mail(all):pluralize(r.lists.length,'рассылка','рассылки','рассылок'),
    featured.map(x=>x.title).join(', '),'Разобрать рассылки',icons?`<span class="hx-logos">${icons}</span>`:'')
  const latest=journeySummary(r,d)
  const trip=!latest?'':more('life',!latest.date?'Письма о поездках':latest.date<=r.asof?'Последний маршрут':'Ближайшая поездка',
    latest.title||'Маршрут без даты',day(latest.date),'Открыть поездки')
  const show=latestShow(r,d)
  const film=show?more('film','Билеты и события',show.title,show.caption,'Посмотреть афишу'):''
  const allPayments=counted(r,d).filter(o=>o.currency&&o.amount)
  const year=allPayments.map(x=>x.date.slice(0,4)).sort().at(-1)
  const {items:rub,converted,missing}=inRubles(allPayments.filter(x=>x.date.startsWith(year)))
  const details=(converted?'По курсу ЦБ на даты операций.':'По найденным оплатам и возвратам.')+
    (missing.length?' Без курса осталось операций — '+n(missing.length)+'.':'')
  const values=Array.from({length:12},(_,i)=>sum(rub.filter(x=>Number(x.date.slice(5,7))===i+1)))
  const peak=Math.max(1,...values.map(Math.abs))
  const bars=values.map((v,i)=>{
    const h=Math.max(1,Math.round(56*Math.abs(v)/peak))
    return `<rect x="${i*24}" y="${57-h}" width="19" height="${h}" rx="3" fill="${v>0?'#315cf4':v<0?'#137765':'#e0e7f2'}"/>`
  }).join('')
  const returnsOnly=rub.length&&!missing.length&&rub.every(x=>x.amount<0)
  const moneyLink=!year?'':more('money',(returnsOnly?'Возвраты за ':'Расходы за ')+year+' год',rub.length?money(returnsOnly?-sum(rub):sum(rub),'RUB'):
    pluralize(missing.length,'операция','операции','операций'),rub.length?details:'Суммы в исходной валюте','Все годы и категории',values.filter(Boolean).length>1?`<svg class="hx-money" viewBox="0 0 284 58" role="img" aria-label="Операции с января по декабрь">${bars}</svg>`:'')
  const taxi=taxiCard(r),stores=ordersCard(r,orders)
  const cards=[newsletters,bill,trip,film,moneyLink,taxi,stores].filter(Boolean)
  return cards.length?`<div class="hx-pair hx-cards">${cards.join('')}</div>`:''
}
// Список платформ соответствует проверке в unsubscribe.py. Из сохранённой копии
// и импорта переходы к отписке не восстанавливаются.
const platforms=['sendsay.ru','list-manage.com','kmail-lists.com','kit-mail3.com']
const siblings=['ozon.ru','turkishairlines.com']
const shared=new Set('gmail.com yandex.ru ya.ru mail.ru inbox.ru outlook.com icloud.com rambler.ru yahoo.com co.uk com.ru com.au github.io pages.dev cloudfront.net google.com'.split(' '))
const validHost=host=>/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$/.test(host)&&!host.includes('xn--')
const under=(name,root)=>name===root||name.endsWith('.'+root)
function destination(raw,domain,review){
  if(typeof raw!=='string'||raw.length>2048||!/^https:\/\/[a-z0-9.-]+[/?]/i.test(raw))return
  try{
    const url=new URL(raw)
    const host=url.hostname
    if(!domain||!validHost(domain)||shared.has(domain)||!validHost(host)||url.username||url.password||url.port)return
    if(!url.pathname.replaceAll('/','')&&!url.search)return
    let value=raw.slice(8)
    let path=raw.slice(8+host.length).split(/[?#]/)[0]
    for(let i=0;i<3;i++){
      if(path.split('/').includes('..'))return
      if(i<2&&/%[a-f0-9]{2}/i.test(path))path=decodeURIComponent(path)
      if(/[\s\\<>"\x00-\x1f\x7f]|(?:^|[?&#])(?:next|url|redirect|return|target|dest|to)=|:\/\//i.test(value))return
      if(i<2&&/%[a-f0-9]{2}/i.test(value))value=decodeURIComponent(value)
    }
    if(review&&!/(?:^|[^a-z])(?:unsub(?:scribe|scription)?|opt[-_]?out|отписаться)(?:[^a-z]|$)/i.test(path))return
    const allowed=review?platforms.some(root=>under(host,root))||siblings.some(root=>under(host,root)&&under(domain,root))
      :under(host,domain)
    if(allowed)return {target:url.href,host,review}
  }catch{return}
}
export function unsubscribeTargets(report){
  const targets=Object.create(null)
  for(const s of report.lists){
    const domain=report.sources[s.sources[0]]?.domain?.toLowerCase()
    const link=destination(report.optOut?.[s.id],domain,false)||destination(report.optOutReview?.[s.id],domain,true)
    if(link)targets[s.id]=link
  }
  return targets
}

// В сохранённой копии нет ссылок. Список источников может быть не по дате.
function latestIssue(s,sources,links){
  let latest,live
  for(const key of s.sources||[]){
    const date=sources[key]?.date||''
    if(!latest||date>(sources[latest]?.date||''))latest=key
    if(sources[key]&&typeof links[key]==='string'&&/^\d{5,23}$/.test(links[key])&&
       (!live||date>sources[live].date))live=key
  }
  return {ref:live||latest,live}
}

export function listsPage(r,d,state={},optOut={},links={},resultsOnly=false){
  const items=r.lists||[]
  const recent=items.filter(x=>x.recent>0)
  const direct=items.filter(s=>optOut[s.id])
  const groups=[
    ['','За 30 дней',recent],
    ['open','Ещё не разобраны',recent.filter(x=>!d[x.id]?.mark||state.justKept===x.id)],
    ['unread','Есть непрочитанные',recent.filter(x=>x.unread>0)],
    ['all','За год',items],
    ['unsubscribe','Прямая отписка · '+n(direct.length),direct],
  ].filter(([, ,rows])=>rows.length)
  if(!groups.length)return ''
  const [scope,,top]=groups.find(([id])=>id===state.scope)||groups[0]
  const all=scope==='all'||scope==='unsubscribe'
  const q=(state.query||'').trim().toLowerCase()
  const limit=state.limit||20
  const lines=[]
  for(const s of top){
    const {ref,live}=latestIssue(s,r.sources,links)
    const letter=r.sources[ref]||{}
    if(q&&![s.title,letter.subject,s.kind].join(' ').toLowerCase().includes(q))continue
    if(lines.length===limit){
      lines.push('<div class="actions"><button data-act="more-streams">Показать ещё</button></div>')
      break
    }
    const status=d[s.id]?.mark
    const target=optOut[s.id]
    const unsubscribe=target?`<button data-act="unsubscribe" data-val="${esc(s.id)}" title="${target.review?'Сначала проверьте сайт рассылки':'Рассылка может отключиться сразу'}">${target.review?'Проверить отписку':'Отписаться ↗'}</button>`:
      live?`<button data-act="letter" data-val="${esc(ref)}" title="Откроется выпуск в Яндекс Почте. Отписаться можно в самом письме.">Отписаться в Почте</button>`:''
    lines.push(`<article class="hx-stream">${avatar(s.title,letter.domain)}<div class="hx-stack"><h3>${esc(s.title)}</h3>
      ${all?s.last||letter.date?`<small>Последнее письмо ${day(s.last||letter.date)}</small>`:'':`<small>${mail(s.recent)}${s.unread?' · непрочитанных '+n(s.unread):''}</small>`}
      ${ref?`<button class="hx-example" data-act="letter" data-val="${esc(ref)}">${esc(letter.subject||'Посмотреть письмо')}${arrow}</button>`:''}</div>
      <div class="actions"><button data-act="keep-stream" data-val="${esc(s.id)}" aria-pressed="${status==='keep'}">${status==='keep'?'✓ Оставлено':'Оставить'}</button>
      ${unsubscribe}</div></article>`)
  }
  const results=lines.join('')||'<p>Подходящих выпусков за этот период нет.</p>'
  if(resultsOnly)return results
  const total=recent.reduce((v,s)=>v+s.recent,0)
  const unread=recent.reduce((v,s)=>v+(s.unread||0),0)
  const bars=Array.from({length:30},(_,i)=>recent.reduce((v,s)=>v+(s.daily?.[i]||0),0))
  const max=Math.max(1,...bars)
  const start=new Date(Date.parse(r.asof)-29*86400000).toISOString().slice(0,10)
  const plot=bars.map((v,i)=>{
    const stamp=new Date(Date.parse(start)+i*86400000).toISOString().slice(0,10)
    const h=Math.round(v/max*84)
    return `<rect x="${i*16}" y="${85-h}" width="12" height="${Math.max(h,1)}" rx="2" fill="${h?'var(--accent)':'var(--track)'}"><title>${day(stamp,true)} · ${mail(v)}</title></rect>`
  }).join('')
  const figure=bars.some(Boolean)?`<figure><svg viewBox="0 0 476 86" role="img" aria-label="Писем от рассылок по дням">${plot}</svg><figcaption class="hx-key"><span>${day(start,true)}</span><span>${day(r.asof,true)}</span></figcaption></figure>`:''
  const hero=total?`<div class="hx-listhead"><div class="hx-stack"><h2>За последние 30 дней</h2><strong class="hx-number">${mail(total)}</strong><p>${pluralize(recent.length,'рассылка','рассылки','рассылок')}${unread?' · непрочитанных писем '+n(unread):''}</p></div>${figure}</div>`:''
  const tabs=groups.map(([key,title])=>`<button data-act="stream-scope" data-val="${key}" aria-pressed="${key===scope}">${title}</button>`).join('')
  const hint=direct.length?'<small>Прямая ссылка может сразу отключить рассылку.</small>':''
  return hero+hint+`<div class="hx-listtools">${groups.length>1?`<div class="db-switch">${tabs}</div>`:''}<input id="stream-search" value="${esc(state.query)}" autocomplete="off" spellcheck="false" aria-label="Поиск по рассылкам" type="search" placeholder="Найти рассылку"></div>
    <div id="streams">${results}</div>`
}
export function library(r,state={}){
  const docs=r.documents||[]
  if(!docs.length)return '<p>По выбранным письмам документов нет.</p>'
  const years=groupsBy(docs,x=>x.received.slice(0,4)).sort(([a],[b])=>b.localeCompare(a))
  const types=groupsBy(docs,x=>x.title).sort((a,b)=>b[1].length-a[1].length)
  const inPeriod=docs.filter(x=>(!state.year||x.received.startsWith(state.year))&&(!state.kind||x.title===state.kind)&&
    (!state.attachment||x.attachment))
  const filtered=inPeriod.filter(x=>!state.month||x.received.slice(5,7)===state.month)
  const timeline=groupsBy(filtered,x=>x.received.slice(0,4)).sort(([a],[b])=>b.localeCompare(a))
  const files=docs.filter(x=>x.attachment).length
  const filter=(key,val,text,style)=>`<button class="${style}" data-act="med-filter" data-field="${key}" data-val="${esc(val)}" aria-pressed="${state[key]===val}">${text}</button>`
  const cap=types[0][1].length
  const kinds=types.map(([title,list])=>filter('kind',title,person({title,count:list.length},cap),'hx-type')).join('')
  const peak=Math.max(...years.map(x=>x[1].length))
  const bars=years.map(([year,list])=>{
    const v=list.length
    const h=Math.max(3,Math.round(v/peak*84))
    const b=list.filter(x=>x.attachment).length
    return filter('year',year,`<strong>${n(v)}</strong><svg viewBox="0 0 46 90" aria-hidden="true"><rect x="4" y="${88-h}" width="38" height="${h}" rx="5" fill="var(--muted-blue)"/><rect x="4" y="${88-h*b/v}" width="38" height="${h*b/v}" rx="4" fill="var(--accent)"/></svg><span>${year}</span>`,'hx-medbar')
  }).join('')
  const last=docs.reduce((v,row)=>row.received>v?row.received:v,'')
  const cover=`<section class="hx-medhead"><div><h2>${mail(docs.length)}</h2><p>С вложениями — ${n(files)}. Последнее письмо — ${day(last)}.</p></div>
    ${files?filter('attachment','yes','Только с вложениями','hx-files'):''}</section>`
  const cells='Янв Фев Мар Апр Май Июн Июл Авг Сен Окт Ноя Дек'.split(' ').map((title,i)=>{
    const code=String(i+1).padStart(2,'0')
    const list=inPeriod.filter(x=>x.received.slice(5,7)===code)
    return {title,code,count:list.length,days:new Set(list.map(x=>x.received)).size}
  })
  const high=Math.max(1,...cells.map(x=>x.count))
  const months=cells.map(({title,code,count,days})=>{
    const v=Math.max(2,Math.round(54*count/high))
    const label=`<span>${title}</span><svg width="48" height="56" viewBox="0 0 48 56" aria-hidden="true"><rect x="3" y="${56-v}" width="42" height="${v}" rx="4" fill="${count?'var(--teal)':'var(--line)'}"/></svg><strong>${count?n(count):'–'}</strong>`
    return count?filter('month',code,label,'hx-medmonth'):`<span class="hx-medmonth">${label}</span>`
  }).join('')
  const legend=files?'<div class="hx-medlegend"><span>С вложениями</span><span>Без вложений</span></div>':''
  const plots=`<div class="hx-medplots"><section><h2>Письма по годам</h2><div class="hx-medbars">${bars}</div>${legend}</section>
    <section><h2>Виды писем</h2><div class="hx-types">${kinds}</div></section></div>`
  const daysCount=cells.reduce((a,b)=>a+b.days,0)
  const activity=daysCount?`<section class="hx-medcalendar"><div class="row"><h2>Письма по месяцам${state.year?' · '+esc(state.year):' за все годы'}</h2><small>Дней с письмами — ${n(daysCount)}${state.kind?' · '+esc(state.kind):''}${state.attachment?' · Только с вложениями':''}</small></div><div class="hx-medmonths">${months}</div></section>`:''
  const summary=`<div class="row"><h2>${filtered.length===docs.length?'Все письма':mail(filtered.length)}</h2>${state.kind||state.year||state.attachment||state.month?'<button data-act="med-reset">Сбросить фильтры</button>':''}</div>`
  return cover+plots+activity+summary+(timeline.map(([year,items],i)=>`<details data-id="med-${year}" class="hx-med" ${!i?'open':''}><summary>${year} · ${mail(items.length)}</summary>${items.sort((a,b)=>b.received.localeCompare(a.received)).map(x=>`<div class="hx-doc"><span class="hx-doctitle"><b>${esc(x.title)}</b><small>${day(x.received)}${x.status==='cancelled'?' · Отмена':''}${x.attachment?' · Есть вложение':''}</small></span><button data-act="letter" data-val="${esc(x.sources[0])}">Открыть письмо</button></div>`).join('')}</details>`).join('')||'<p>По этим фильтрам писем нет. Попробуйте выбрать другой год.</p>')
}
