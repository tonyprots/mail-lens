// Сведения из почты вставляем только как текст. Цены хранятся в сотых долях валюты.
import {titleOf,timeOf} from './shows.mjs'
import {brandMark} from './brands.mjs'
import {inRubles} from './exchange.mjs'
import {ozonReceiptRows} from './everyday.mjs'
import {categoryOf, counted, effective, groupsBy, sum, currencySymbols, money} from './model.mjs'

import {esc as escapeText} from './model.mjs'
const total=rows=>groupsBy(rows.filter(x=>x.currency&&Number.isSafeInteger(x.amount)),x=>x.currency)
  .map(([c,group])=>money(sum(group),c)).join(' + ')
const months='Янв Фев Мар Апр Май Июн Июл Авг Сен Окт Ноя Дек'.split(' ')
const monthNames='Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь'.split(' ')
const periodName=id=>id.length===7?monthNames[Number(id.slice(5))-1]+' '+id.slice(0,4):id
const date=(v,short=false)=>typeof v==='string'&&/^\d{4}-\d\d-\d\d$/.test(v)&&Number.isFinite(Date.parse(v))?
  new Date(v).toLocaleDateString('ru-RU',{day:'numeric',month:short?'short':'long',year:short?undefined:'numeric',timeZone:'UTC'})
    .replace(/\sг\.$/,'').replace(' ',' '):''
const button=(act,key,label)=>`<button data-act="${act}" data-val="${escapeText(key)}">${escapeText(label)}</button>`
const note=s=>s?`<p class="bl-note">${escapeText(s)}</p>`:''
const row=(a,b)=>`<div class="bl-line"><span>${escapeText(a)}</span><b>${escapeText(b)}</b></div>`
const hero=s=>`<p class="bl-total">${escapeText(s)}</p>`
const heading=s=>`<h2>${escapeText(s)}</h2>`
const stack=html=>`<div class="bl-stack">${html}</div>`
const group=html=>`<section class="bl-group">${html}</section>`
const details=(id,title,amount,body,sub='',brand='')=>`<details data-id="bl-${escapeText(id)}">
  <summary><span class="bl-name">${brand?planTitle(brand,title):escapeText(title)}${sub?`<small>${escapeText(sub)}</small>`:''}</span>
    ${amount?`<strong>${escapeText(amount)}</strong>`:''}</summary>${stack(body)}</details>`
const filters={year:'Год',currency:'Валюта',basis:'Как распределить расходы'}
const selector=(key,items,value)=>`<label class="hx-select"><select id="${key}" aria-label="${filters[key]}">${items.map(([id,text])=>
  `<option value="${escapeText(id)}"${id===value?' selected':''}>${escapeText(text)}</option>`).join('')}</select>
  <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="m3 6 5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg></label>`
const controls=(action,items,selected)=>`<div class="bl-switch" role="group" aria-label="${filters[action]}">${items.map(([id,text])=>
  `<button data-act="bill-${action}" data-val="${escapeText(id)}" aria-pressed="${id===selected}">${escapeText(text)}</button>`).join('')}</div>`
const palette=['var(--accent)','var(--teal)','var(--muted-blue)','var(--bl-aqua)','var(--bl-lilac)','var(--bl-sand)','var(--track)']
const dot=(color,size=12)=>`<svg width="${size}" height="${size}" aria-hidden="true"><circle cx="${size/2}" cy="${size/2}" r="${size/2}" fill="${color}"/></svg>`

// Окончание доступа само по себе не подтверждает продление. Более поздняя
// оплата или новая дата от сервиса важнее старого срока в письме.
const futureCharge=(p,asof)=>p.status==='active'&&date(p.next_date)&&p.next_date>=asof
const expired=(p,asof)=>p.access_until&&p.access_until<asof&&
  !(futureCharge(p,asof)&&!p.next_estimated)&&
  !p.confirmations?.some(d=>d>p.access_until)&&!p.renewals?.some(r=>r.date>p.access_until&&!r.review)
const pastPlan=(p,asof)=>p.history_only||p.status==='cancelled'||expired(p,asof)
const scheduled=(p,asof)=>futureCharge(p,asof)&&!pastPlan(p,asof)

export function reminderOn(item,asof){
  if(pastPlan(item,asof))return ''
  return [item.refund_due,item.cancel_by,item.next_date,item.access_until].find(d=>date(d)&&d>=asof)||''
}

function actions(item,report,subscription=false,assign=false,allLetters=false){
  const sources=[...new Set(item.sources||[])].filter(s=>report.sources?.[s])
    .sort((a,b)=>(report.sources[b].date||'').localeCompare(report.sources[a].date||''))
  const reminder=reminderOn(item,report.asof)
  const alreadyShown=subscription&&item.receipt_groups?.some(g=>g.sources.includes(sources[0]))
  const letters=allLetters&&sources.length>1?sources.map((source,i)=>button('letter',source,'Письмо '+(i+1))).join(''):
    sources.length&&!alreadyShown?button('letter',sources[0],'Показать письмо'):''
  return `<div class="bl-actions">${letters}
    ${button('edit',item.id,subscription?'Сделать пометку':assign?'Указать категорию':'Изменить категорию')}
    ${subscription&&reminder
      ?button('calendar',item.id,'Добавить в календарь'):''}
    ${subscription?management(item,report):''}</div>`
}

// Внешние адреса постоянны. Из отчёта берём только название и домен для сверки.
const serviceSettings=new Map([
  ['Boosty',['boosty.to','https://boosty.to/app/settings/subscriptions']],
  ['Иви',['ivi.ru','https://www.ivi.ru/profile/subscription']],
  ['Яндекс Плюс',['yandex.ru','https://plus.yandex.ru/my']],
])
function management(plan,report){
  const entry=serviceSettings.get(plan.title)
  if(!entry||pastPlan(plan,report.asof))return ''
  const [host,url]=entry
  const matched=(plan.sources||[]).some(id=>{
    const domain=report.sources?.[id]?.domain?.toLowerCase()
    return domain===host||domain?.endsWith('.'+host)
  })
  return matched?`<a class="bl-manage" href="${url}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer"
   aria-label="Перейти к отмене подписки ${escapeText(plan.title)} на сайте сервиса">К отмене
   <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 13 13 3M5 3h8v8" fill="none"
   stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg></a>`:''
}

const receiptDate=o=>[date(o.date),o.originalCurrency?money(o.originalAmount,o.originalCurrency):''].filter(Boolean).join(' · ')
function purchaseInfo(item,report){
  const event=item.event&&report.events?.find(e=>e.id===item.event)
  if(!event||event.status==='cancelled')return ''
  const title=event.origin&&event.city?event.origin+' → '+event.city:titleOf(event)
  const when=event.end&&event.kind==='hotel'?date(event.date)+' – '+date(event.end):[date(event.date),timeOf(event)].filter(Boolean).join(' · ')
  const where=[event.venue,!event.origin&&event.city,event.address].filter(Boolean).join(' · ')
  return stack((title&&title!==item.title?`<strong>${escapeText(title)}</strong>`:'')+note(when)+note(where))
}
function operations(report,items,context){
  const part=(rows)=>rows.map(o=>details(context+'-'+o.id,o.title,money(o.amount,o.currency),
    purchaseInfo(o,report)+note(o.reason)+note(o.action)+actions(o,report),receiptDate(o))).join('')
  return part(items.slice(0,12))+(items.length>12?
    details(context+'-more','Остальные операции',String(items.length-12),part(items.slice(12,120))+
      (items.length>120?note('Здесь показаны первые 120 операций. Для полной выгрузки за период выберите все категории и скачайте CSV.'):'')):'')
}

function ring(groups){
  const positive=groups.filter(g=>g.value>0)
  const total=positive.reduce((a,g)=>a+g.value,0)
  if(!total)return ''
  let offset=0
  const slices=positive.map((g,i)=>{
    const pct=g.value*100/total
    const arc=`<circle cx="92" cy="92" r="77" fill="none" stroke="${palette[Math.min(i,6)]}" stroke-width="24" pathLength="100"
      stroke-dasharray="${pct-Math.min(pct*.1,positive.length===1?0:.45)} 100" stroke-dashoffset="${-offset}" transform="rotate(-90 92 92)">
      <title>${escapeText(g.title)} · ${escapeText(percentage(g.value,total))}</title></circle>`
    offset+=pct
    return arc
  }).join('')
  const label=positive[0].title
  const share=percentage(positive[0].value,total)
  return `<figure class="bl-ring"><svg viewBox="0 0 184 184" role="img" aria-label="${escapeText(label)} · ${escapeText(share)}">
    ${slices}<text x="92" y="101" font-size="29" fill="currentColor" text-anchor="middle" font-weight="600">${escapeText(share)}</text></svg>
    <figcaption>${escapeText(label)}<small>от покупок с категорией</small></figcaption></figure>`
}

function percentage(value,base){
  if(!base)return '0%'
  const share=value*100/base
  return share<1&&value>0?'<1%':share>99&&value<base?'>99%':Math.round(share)+'%'
}

// Пропущенный месяц отличается от нулевого итога после возврата.
function periodPlot(rows,year,month,basis,unit){
  const data=new Map(groupsBy(rows,o=>effective(o,basis).slice(0,year?7:4)).map(([id,items])=>[id,sum(items)]))
  const prev=String(Number(year)-1)
  const series=year?months.map((label,i)=>{
    const end='-'+String(i+1).padStart(2,'0')
    return {id:year+end,label,value:data.get(year+end),previous:data.get(prev+end)}
  }):[...data.keys()].sort().map(id=>({id,label:id,value:data.get(id)}))
  const compare=series.some(o=>o.previous!=null)
  if(!compare&&series.filter(o=>o.value!=null).length<2)return ''
  const values=series.flatMap(o=>[o.value??0,o.previous??0])
  const high=Math.max(...values),low=Math.min(...values)
  const k=108/(high-low||1),baseline=high*k+4
  function bar(value,x,width,fill){
    if(value==null)return ''
    const height=Math.max(2,Math.round(Math.abs(value)*k))
    return `<rect x="${x}" y="${value<0?baseline:baseline-height}" width="${width}" height="${height}" rx="${Math.min(height/2,4)}" fill="${fill}"/>`
  }
  const amount=v=>v==null?'Нет данных':money(v,unit)
  const bars=series.map(({id,label,value,previous})=>{
    const title=periodName(id)+' · '+amount(value)+(compare?' / '+prev+' · '+amount(previous):'')
    const content=`<svg viewBox="0 0 44 116" preserveAspectRatio="none" aria-hidden="true">
      <path d="M0 ${baseline}h44" stroke="var(--line)" stroke-width="2"/>
      ${bar(value,compare?3:6,compare?17:32,'var(--accent)')}${bar(previous,24,17,'var(--teal)')}</svg>
      <span>${escapeText(label)}</span><span class="bl-tip">${escapeText(title)}</span>`
    const attr=`class="bl-col" aria-label="${escapeText(title)}"`
    if(value==null)return `<span ${attr} role="img"${previous!=null?' tabindex="0"':''}>${content}</span>`
    const command=year?`data-act="bill-month" data-val="${month===id?'':id}" data-month="${id}" aria-pressed="${month===id}"`:
      `data-act="bill-year" data-val="${escapeText(id)}"`
    return `<button ${command} ${attr}>${content}</button>`
  }).join('')
  const totals=series.filter(o=>o.value!=null||o.previous!=null).map(({id,value,previous})=>
    row(periodName(id),amount(value)+(compare?' / '+prev+' · '+amount(previous):''))).join('')
  const legend=compare?`<div class="bl-legend">${dot(palette[0])}${year}${dot(palette[1])}${prev}</div>`:''
  const title=year?'Расходы по месяцам':'Расходы по годам'
  const hint=month?'Повторное нажатие вернёт весь год':year?'Выберите месяц для разбора покупок':'Выберите год, чтобы увидеть расходы по месяцам'
  return stack(`<div class="bl-line">${heading(title)}${legend}</div>
    <div class="bl-plot${year?' bl-months':''}"><span class="bl-hint">${hint}</span>${bars}</div>`+
    details('periods','Точные суммы','',totals+(low<0?note('Ниже линии — периоды, когда вернули больше, чем потратили.'):'')))
}

const incompleteLabels=new Set(['','Без категории','Нужно уточнить покупку','Продавец не определён'])
function categoryName(label){
  const name=typeof label==='string'?label.trim():''
  return incompleteLabels.has(name)?'Без категории':name
}

function categoryFilter(value){
  const combined=Array.isArray(value)
  const names=new Set((combined?value:[value]).filter(s=>typeof s==='string'&&s.trim()).map(categoryName))
  if(!names.size)return null
  return {names,combined,title:combined?'Выбранные категории':[...names][0]}
}

const plurals=new Intl.PluralRules('ru')
const count=(n,one,few,many)=>n.toLocaleString('ru-RU')+' '+({one,few,many}[plurals.select(n)]||many)
const countChecks=n=>count(n,'чек','чека','чеков')

function unclassified(report,items,unit){
  if(!items.length)return ''
  const headers=items.filter(item=>item.sources?.length&&item.sources.every(s=>report.sources?.[s]?.body===false)).length
  const detail=headers===items.length?'Видны только темы писем. ':
    headers?`Для ${headers} из ${items.length} чеков видны только темы писем. `:''
  const entries=items.sort((a,b)=>b.date.localeCompare(a.date)).map(item=>{
    const title=item.title&&item.title!=='Сервис'?item.title:'Кассовый чек'
    return `<div class="bl-incomplete">
      <div class="bl-name"><b>${escapeText(title)}</b><small>${escapeText(receiptDate(item))}</small></div>
      <strong>${escapeText(money(item.amount,unit))}</strong>
      ${purchaseInfo(item,report)}${actions(item,report,false,true)}</div>`
  }).join('')
  return details('incomplete','Чеки без категории',money(sum(items),unit),
    note(detail+'Эти суммы входят в общие расходы. Укажите категорию, чтобы увидеть покупку на диаграмме.')+
    entries,countChecks(items.length))
}

// Строка подписки даёт только название. Суммы и даты берём из уже отобранных
// операций, чтобы уведомление о продлении не прибавилось к оплате ещё раз.
function subscriptionGroups(report,items){
  const bySource=new Map(),original=new Map(report.operations.map(o=>[o.id,o]))
  const normalize=s=>s.trim().replace(/\s+/g,' ').toLocaleLowerCase('ru')
  for(const plan of report.subscriptions||[]){
    const sources=[...plan.sources||[],...plan.renewal_sources||[],...(plan.renewals||[]).map(r=>r.source),
      ...(plan.receipt_groups||[]).flatMap(g=>g.sources)]
    for(const source of sources)if(source){
      if(!bySource.has(source))bySource.set(source,new Set())
      bySource.get(source).add(plan)
    }
  }
  const buckets=new Map()
  for(const item of items){
    const paid=original.get(item.refund_of)||item
    const matches=new Set((paid.sources||[]).flatMap(s=>[...bySource.get(s)||[]]))
    const plan=matches.size===1?[...matches][0]:null
    const title=paid.title?.trim()
    const service=plan?.title?.trim()||(!title||title==='Сервис'||title==='Кассовый чек'?'Подписка без названия':title)
    const tariff=plan?.plan_name?.trim()||(/(?:^|\s)(?:подписка на |тариф )/i.test(title)?title:'')
    const label=!tariff||normalize(service)===normalize(tariff)||normalize(service).endsWith(' '+normalize(tariff))?service:
      normalize(tariff).startsWith(normalize(service)+' ')?tariff:service+' · '+tariff
    const key=normalize(label)
    if(!buckets.has(key))buckets.set(key,{service,label,items:[],net:0})
    const bucket=buckets.get(key)
    bucket.items.push(item)
    bucket.net+=item.amount
  }
  return [...buckets.values()].sort((a,b)=>b.net-a.net||a.label.localeCompare(b.label,'ru'))
}

function subscriptionLedger(report,items,unit,basis='payment',inline=false){
  const groups=subscriptionGroups(report,items)
  const lines=groups.map(({service,label,items:rows,net})=>{
    const charges=rows.filter(o=>o.amount>0).length
    const refunds=rows.filter(o=>o.amount<0).length
    const subtitle=[charges?count(charges,'платёж','платежа','платежей'):'',
      refunds?count(refunds,'возврат','возврата','возвратов'):''].filter(Boolean).join(' · ')
    const single=rows.length===1
    const entries=rows.map(o=>{
      const dateLabel=[o.amount<0?'Возврат':'',receiptDate(o),basis==='event'&&o.event_date?'Событие '+date(o.event_date):'']
        .filter(Boolean).join(' · ')
      const title=single?planTitle(service,label):escapeText(dateLabel)
      const original=single?dateLabel:o.title&&o.title!==label&&o.title!==service&&o.title!=='Сервис'?o.title:''
      return `<li class="bl-purchase">
        <div class="bl-name"><b>${title}</b>${note(original)}${inline?purchaseInfo(o,report)+note(o.reason)+note(o.action):''}</div>
        <strong>${escapeText(money(o.amount,unit))}</strong>${actions(o,report,false,false,true)}
      </li>`
    }).join('')
    const ledger=`<ul class="${inline?'bl-receipts':'bl-ledger'}" aria-label="${escapeText(label)}">${entries}</ul>`
    return single?ledger:details('payments-'+rows[0].id,label,money(net,unit),ledger,subtitle,service)
  }).join('')
  return `<div class="bl-services">${lines}</div>`
}

function distribution(report,purchases,unit,edits){
  if(!purchases.length)return ''
  const known=[]
  const missing=[]
  for(const item of purchases){
    const label=(categoryOf(item,edits)||'').trim()
    if(incompleteLabels.has(label))missing.push(item)
    else known.push(item)
  }
  const groups=groupsBy(known,o=>categoryOf(o,edits)).map(([title,items])=>({title,items,value:sum(items)})).sort((a,b)=>b.value-a.value)
  function category(g,i){
    const sub=countChecks(g.items.length)+' · '+percentage(g.value,covered)
    const latest=g.items.sort((a,b)=>b.date.localeCompare(a.date))
    const body=g.title.trim()==='Подписки'?subscriptionLedger(report,latest,unit,'payment',true):operations(report,latest,'category-'+i)
    return `<div class="bl-key">${dot(palette[Math.min(i,6)])}${details('category-'+g.title,g.title,money(g.value,unit),body,sub)}</div>`
  }
  const covered=sum(known)
  const gross=sum(purchases)
  const share=(covered/gross).toLocaleString('ru-RU',{style:'percent',maximumFractionDigits:1})
  const coverage=`<div class="bl-coverage">
    ${note('Чеков с категорией — '+known.length.toLocaleString('ru-RU')+' из '+purchases.length.toLocaleString('ru-RU')+
      '. Это '+share+' суммы покупок до вычета возвратов.')}</div>`
  const chart=groups.length?`<div class="bl-breakdown">${ring(groups)}${stack(groups.map(category).join(''))}</div>`:''
  return group(heading('На что уходили деньги')+coverage+chart+unclassified(report,missing,unit))
}

export function billingPeriod(all,{year='',month='',basis='payment'}){
  const years=[...new Set(all.map(o=>effective(o,basis).slice(0,4)))].sort()
  if(!years.includes(year))year=years.length===1?years[0]:''
  if(!year||!/^\d{4}-(0[1-9]|1[0-2])$/.test(month)||!month.startsWith(year+'-'))month=''
  return {years,year,month}
}

export function paymentChecks(report){
  const notices=(report.paymentNotices||[]).map(v=>({...v,date:report.sources[v.source].date}))
  const review=report.operations.filter(o=>o.status==='review'&&o.reason&&o.action&&o.sources?.some(s=>report.sources?.[s]))
  return [...review,...notices]
}

function checkLetters(report,items){
  if(!items.length)return ''
  const body=items.sort((a,b)=>b.date.localeCompare(a.date)).map(item=>{
    const label=item.kind==='receipt'?'Чек':item.kind==='refund'?'Возврат':item.title
    const src=item.source||item.sources.find(s=>report.sources[s])
    const amount=item.source?'Сумма неизвестна':money(item.amount,item.currency)
    return `<div class="bl-confirm"><div class="bl-name">
      <span><b>${escapeText(label)}</b> · ${amount}</span>
      ${note([date(item.date),report.sources[src].domain].filter(Boolean).join(' · '))}${note(item.reason)}
      </div>${button('letter',src,'Открыть письмо')}</div>`
  }).join('')
  return details('payment-checks','Нужно сверить · '+count(items.length,'запись','записи','записей'),'',
    body,'Не вошли в расходы')
}

function spendingScope(report,edits,selection){
  const {basis='payment',currency='all'}=selection
  const filter=categoryFilter(selection.category)
  const eligible=counted(report,edits).filter(o=>!filter||o.currency&&(!report.asof||o.date<=report.asof))
  const all=filter?eligible.filter(o=>filter.names.has(categoryName(categoryOf(o,edits)))):eligible
  const checks=filter?[]:paymentChecks(report)
  const period=billingPeriod([...eligible,...checks],selection)
  // После исключения последнего платежа выбранный год должен остаться пустым.
  if(filter&&/^\d{4}$/.test(selection.year)&&!period.years.includes(selection.year)){
    period.years.push(selection.year)
    period.years.sort()
    period.year=selection.year
    period.month=''
  }
  const units=[...new Set(eligible.map(o=>o.currency))].filter(Boolean)
  const selected=units.includes(currency)?currency:'all'
  const combined=selected==='all'
  const unit=combined?'RUB':selected
  const inPeriod=o=>effective(o,basis).startsWith(period.month||period.year)
  const {items:inCurrency,missing}=combined?inRubles(all):{items:all.filter(o=>o.currency===unit),missing:[]}
  return {...period,filter,all,basis,units,selected,unit,inCurrency,rows:inCurrency.filter(inPeriod),
    checks:checks.filter(o=>inPeriod(o)&&(combined||o.currency===selected)),
    skipped:missing.filter(inPeriod),inPeriod}
}

// В CSV оставляем исходную валюту, но берём те же чеки, что вошли в итог категории.
export function spendingRows(report,edits={},selection={}){
  const {filter,all,rows,inPeriod,selected}=spendingScope(report,edits,selection)
  if(!filter)return all.filter(o=>inPeriod(o)&&(selected==='all'||o.currency===selected))
  const included=new Set(rows.map(o=>o.id))
  return all.filter(o=>included.has(o.id))
}

function categorySpending(report,edits,scope,tools,excluded){
  const {filter,rows,skipped,unit,inCurrency,year,month,basis}=scope
  const name=month?periodName(month):year?year+' год':'Все годы'
  const back=month?button('bill-year',year,'Весь '+year+' год'):''
  const headingRow=`<div class="bl-line">${heading(filter.title)}
    <div class="bl-actions">${back}${button('clear-category','','Все категории')}</div></div>`
  if(!rows.length){
    const empty=skipped.length?'Нет курса для пересчёта этой категории в рубли.':
      'В выбранном периоде и валюте нет подтверждённых операций этой категории.'
    return group(headingRow+tools+note(empty)+excluded)
  }
  const purchases=rows.filter(o=>o.amount>0)
  const refunds=rows.filter(o=>o.amount<0)
  const breakdown=!purchases.length?'Только возвраты':refunds.length?
    'Покупки '+money(sum(purchases),unit)+' · Возвраты '+money(-sum(refunds),unit):countChecks(rows.length)
  const summary=`<div class="bl-category-total" aria-live="polite">
    ${hero(money(sum(rows),unit))}${note(name+' · '+breakdown)}</div>`
  const sorted=rows.slice().sort((a,b)=>effective(b,basis).localeCompare(effective(a,basis)))
  const grouped=!filter.combined&&filter.title==='Подписки'
  const entries=grouped?'':sorted.map(o=>{
    const category=categoryName(categoryOf(o,edits))
    const unknown=category==='Без категории'
    const label=[o.amount<0?'Возврат':'',filter.combined?category:'',receiptDate(o),
      basis==='event'&&o.event_date?'Событие '+date(o.event_date):''].filter(Boolean).join(' · ')
    const title=o.title&&o.title!=='Сервис'?o.title:'Кассовый чек'
    const cancelled=o.event&&report.events?.find(e=>e.id===o.event&&e.kind==='hotel'&&e.status==='cancelled')
    return `<li class="bl-purchase">
      <div class="bl-name"><b>${escapeText(title)}</b>${note(label)}${cancelled?note(o.reason)+note(o.action):''}</div>
      <strong>${escapeText(money(o.amount,unit))}</strong>${actions(o,report,false,unknown)}
    </li>`
  }).join('')
  const ledger=grouped?subscriptionLedger(report,sorted,unit,basis):
    `<ul class="bl-ledger" aria-label="Покупки и возвраты">${entries}</ul>`
  const conversion=rows.some(o=>o.originalCurrency)?
    note('Платежи и возвраты в иностранной валюте пересчитаны по курсу ЦБ на дату операции. Курс банка мог отличаться.'):''
  const csv=`<div class="bl-actions">${button('csv','','Скачать операции в CSV')}</div>`
  return group(headingRow+tools+summary+ledger+conversion+excluded+csv)+
    group(periodPlot(inCurrency,year,month,basis,unit))
}

function spending(report,edits,selection){
  const scope=spendingScope(report,edits,selection)
  const {filter,all,basis,year,month,years,units,selected,unit,inCurrency,rows,skipped}=scope
  const controlsRow=`<div class="bl-tools">${years.length===1&&year===years[0]?heading(year+' год'):selector('year',[['','Все годы'],...years.map(y=>[y,y])],year)}
    ${units.some(c=>c!=='RUB')?selector('currency',[['all','Всё в рублях'],...units.map(c=>[c,'Только '+c])],selected):''}</div>`
  const excluded=skipped.length?details('missing-rates','Без курса ЦБ',String(skipped.length),
    note('Эти операции не вошли в рублёвый итог. Суммы показаны в исходной валюте.')+operations(report,skipped,'skipped')):''
  const basisFilter=all.some(o=>o.event_date)||filter&&basis==='event'?controls('basis',[['payment','По дате оплаты'],['event','По дате события']],basis):''
  const tools=`<div class="bl-filters">${controlsRow}${basisFilter}</div>`
  if(filter)return categorySpending(report,edits,scope,tools,excluded)
  const pending=checkLetters(report,scope.checks)
  if(!rows.length&&skipped.length)return tools+heading('Нет курса для пересчёта в рубли')+excluded+pending+
    button('csv','','Скачать операции в CSV')
  if(!rows.length)return (all.length||years.length||month?tools:'')+heading(all.length&&!pending?'В этом периоде нет сумм в выбранной валюте':'Пока нет подтверждённых сумм')+
    (month?`<div class="bl-actions">${button('bill-year',year,'Весь '+year+' год')}</div>`:'')+
    (pending||note(all.length?'Выберите другой год или валюту.':'Для подсчёта нужны письма с суммой и подтверждением оплаты.'))
  const purchases=rows.filter(o=>o.amount>0)
  const refunds=rows.filter(o=>o.amount<0)
  const name=month?periodName(month):year?year+' год':'Все годы'
  const median=purchases.map(p=>p.amount).sort((a,b)=>a-b)
  const mid=Math.floor(median.length/2)
  const typical=!median.length?null:median.length%2?median[mid]:Math.round((median[mid]+median[mid-1])/2)
  const breakdown=(purchases.length?refunds.length?row('Покупки · '+countChecks(purchases.length),money(sum(purchases),unit)):row('Покупки',countChecks(purchases.length)):'')+
    (refunds.length?row('Вернулось',money(-sum(refunds),unit)):'')+
    (purchases.length>1?row('Медианный чек',money(typical,unit)):'')
  const returnsOnly=!purchases.length&&all.every(o=>o.amount<=0)
  const head=returnsOnly?stack(note('Вернулось за выбранный период')+hero(money(-sum(refunds),unit))+excluded):
    stack(`<div aria-live="polite" class="bl-stack">${note(name)}
    ${hero(money(sum(rows),unit))}</div>`+breakdown+
    note(rows.some(o=>o.originalCurrency)?'Оплаты и возвраты из писем пересчитаны по курсу ЦБ на дату каждой операции. Курс банка мог отличаться.':'Учтены только оплаты и возвраты из писем. Другие траты в сумму не входят.')+
    excluded+
    (month?`<div class="bl-actions">${button('bill-year',year,'Весь '+year+' год')}</div>`:''))
  const categories=distribution(report,purchases,unit,edits)
  const similar=(report.trips||[]).filter(t=>t.shared_route).flatMap(t=>
    groupsBy(purchases.filter(o=>t.events.includes(o.event)),o=>[o.date,o.originalCurrency||o.currency,o.originalAmount??o.amount].join('|'))
      .map(([,same])=>same).filter(a=>new Set(a.map(o=>o.event)).size>1&&a.some(o=>edits[o.id]?.mark!=='checked')))
  const check=similar.map((list,i)=>details('similar-'+i,'Похожие оплаты билетов в один день',total(list),
    note('Все суммы вошли в итог. Сверьте их с выпиской банка. Если платёж учтён дважды, откройте у лишней записи «Изменить категорию» и выберите «Исключить из расчёта».')+operations(report,list,'match-'+i))).join('')
  return tools+`<div class="bl-duo">${head}${returnsOnly?'':periodPlot(inCurrency,year,month,basis,unit)}</div>`+
    check+categories+(returnsOnly?operations(report,refunds,'refund'):refunds.length?details('refunds','Возвраты по письмам',total(refunds),operations(report,refunds,'refund')):'')+
    pending+`<div class="bl-actions">${button('csv','','Скачать операции в CSV')}</div>`
}

export function upcoming(report,days=30){
  return (report.subscriptions||[]).filter(x=>scheduled(x,report.asof)&&
    Date.parse(x.next_date)-Date.parse(report.asof)<days*86_400_000).sort((a,b)=>a.next_date.localeCompare(b.next_date))
}

function timeline(plan,asof){
  const found=Array.isArray(plan.confirmations)?plan.confirmations.filter(d=>date(d)).slice(-4):[]
  const next=scheduled(plan,asof)?plan.next_date:''
  if(found.length<2)return ''
  const dates=next?[...found,next]:found
  const years=new Set(dates.map(d=>d.slice(0,4))).size>1
  return `<div class="bl-time">${dates.map((d,i)=>{
    const estimate=i===dates.length-1&&next&&plan.next_estimated
    const last=i===dates.length-1&&next
    return `<span class="bl-point${last?' bl-next':''}"><svg width="16" height="16" aria-hidden="true"><circle cx="8" cy="8" r="6"
      stroke="${last?'var(--accent)':'var(--teal)'}" stroke-width="2.5" fill="${estimate?'var(--surface)':last?'var(--accent)':'var(--teal)'}"/></svg><span class="bl-day">${date(d,true).replace(' ',' ')}</span>${years?'<small>'+d.slice(0,4)+'</small>':''}</span>`
  }).join('')}</div>`
}

const planTitle=(brand,label)=>`<span class="bl-brand">${brandMark(brand)}${escapeText(label)}</span>`
const planLabel=p=>[p.title,p.plan_name,p.cycle==='year'?'Годовая подписка':
  p.cycle==='halfyear'&&!/полгод|полугод|6 мес/i.test(p.plan_name||'')?'На полгода':''].filter(Boolean).join(' · ')
const renewalList=plan=>(plan.renewals||[]).slice().sort((a,b)=>a.date.localeCompare(b.date))
const latestRenewal=plan=>(plan.renewals||[]).reduce((last,r)=>!last||last.date<r.date?r:last,null)
const lastCharge=(plan,last=latestRenewal(plan))=>last&&!last.review?last:plan
function receiptHistory(plan,report){
  if(!plan.receipt_groups?.length)return ''
  const groups=plan.receipt_groups
  const rows=ozonReceiptRows(groups,report)
  if(!rows)return ''
  const days=groups.map(g=>g.date).sort()
  const regular=days.length>=3&&days.slice(1).every((day,i)=>Date.parse(day)-Date.parse(days[i])===30*86_400_000)
  const count=groups.reduce((total,g)=>total+g.sources.length,0)
  return details('receipts-'+plan.id,'Письма с чеками · '+count,'',rows,
    regular?'Чеки приходили каждые 30 дней':'')
}
function renewalLines(plan,report){
  const entries=renewalList(plan)
  const receipts=receiptHistory(plan,report)
  let history=receipts
  if(plan.activations?.length){
    const starts=note('Подключение само по себе не подтверждает оплату.')+
      plan.activations.map(e=>`<div class="bl-confirm"><span>${date(e.date)}</span>${button('letter',e.source,'Открыть письмо')}</div>`).join('')
    history+=receipts?details('starts-'+plan.id,'Письма о подключении · '+plan.activations.length,'',starts):
      stack('<b>Подключение подписки</b>'+starts)
  }
  if(!entries.length)return history
  return `<div class="bl-stack"><b>Подтверждения из писем</b>${entries.map(e=>
    `<div class="bl-confirm"><span>${date(e.date)}</span><b>${e.amount!=null?escapeText(money(e.amount,e.currency)):''}</b>
    ${button('letter',e.source,'Открыть письмо')}
    ${e.manual||e.review?note((e.manual?'Сумму указали вы. ':'')+(e.review?'Сверьте с банком. В расходы не включено.':'')):''}</div>`).join('')}</div>`+history
}

function yearHistory(plan,report){
  if(!Array.isArray(plan.renewal_sources))return ''
  const year=report.asof.slice(0,4)
  const dates=new Map()
  for(const src of plan.renewal_sources){
    if(!plan.sources?.includes(src))continue
    const day=report.sources?.[src]?.date
    if(date(day)&&day.startsWith(year+'-')&&day<=report.asof)dates.set(day,src)
  }
  if(dates.size<2)return ''
  const days=[...dates.keys()].sort()
  const cells=months.map((label,i)=>{
    const found=days.filter(d=>Number(d.slice(5,7))===i+1)
    const links=found.map(day=>`<button data-act="letter" data-val="${escapeText(dates.get(day))}"
      aria-label="Письмо о продлении ${escapeText(plan.title)} от ${date(day)}" title="Открыть письмо от ${date(day)}">${Number(day.slice(8))}</button>`).join('')
    return `<div class="bl-history-month"><span>${label}</span>${links||'<span class="bl-history-none" aria-hidden="true">–</span>'}</div>`
  }).join('')
  const {amount,currency}=lastCharge(plan)
  const label=planLabel(plan)+(amount?' · последняя цена '+money(amount,currency):'')
  return `<div class="bl-history">${row(label,year+' год')}<div class="bl-history-grid">${cells}</div></div>`
}

const morePlans=(rows,limit,key)=>rows.length>limit?
  button('plan-more',key,'Показать ещё '+Math.min(rows.length-limit,20)):''
function renewalsHistory(all,report,limit=20){
  const asof=report.asof
  const sorted=all.filter(p=>p.status!=='cancelled'&&Array.isArray(p.confirmations)&&p.confirmations.length>=2)
    .sort((a,b)=>String(b.confirmations.at(-1)).localeCompare(String(a.confirmations.at(-1))))
  if(!sorted.length)return ''
  const dates=sorted.slice(0,limit)
  const charted=new Set()
  const history=dates.map(p=>{
    const annual=yearHistory(p,report)
    if(annual){charted.add(p);return annual}
    const dateLine=timeline(p,asof)
    const recent=p.confirmations.at(-1)
    const label=recent&&date(recent)&&recent.slice(0,4)!==asof.slice(0,4)?p.title+' · '+recent.slice(0,4):p.title
    const {amount,currency}=lastCharge(p)
    return `<div class="bl-row">${stack(`<strong>${escapeText(label)}</strong>`+(amount?note(money(amount,currency)):''))}${dateLine}</div>`
  }).join('')
  const planned=dates.filter(x=>!charted.has(x)&&scheduled(x,asof))
  const legend=(charted.size?'Нажмите на число, чтобы открыть письмо о продлении. Прочерк означает, что подтверждения за месяц нет. ':'')+
    (planned.length?'Бирюзовым отмечены прошлые подтверждения, синим — ожидаемая дата списания.':
      charted.size?'':'Когда приходили письма о продлении подписок.')
  return group(heading('История продлений')+note(legend+
    (planned.some(x=>x.next_estimated)?' Пустой кружок обозначает прогноз.':''))+history+morePlans(sorted,limit,'history'))
}

const planAliases=new Map([
  ['Ozon Premium','Озон Премиум'],['WB Клуб','ВБ Клуб Wildberries Вайлдберриз WB Club'],
  ['Пакет от X5','Х5 Пакет'],['МТС Premium','МТС Премиум MTS'],['СберПрайм','Сбер Прайм SberPrime'],
  ['Boosty','Бусти'],['Epic Growth','Эпик Гроуз'],['Mail Space','Мейл Мэйл Майл Мейлспейс Мэйлспейс Mail.ru MailSpace'],
  ['Иви','ivi'],['Эрарта','Erarta'],['ChatGPT','OpenAI'],['Claude','Anthropic'],
])
const searchText=s=>s.toLowerCase().replaceAll('ё','е').replace(/(\d)[×х]/g,'$1x').replace(/(\d),(?=\d)/g,'$1.')

export function plans(report,edits,selection,resultsOnly=false){
  const all=report.subscriptions||[]
  if(!all.length)return planResults(report,edits)
  const query=selection.query||''
  const groups=[['','Все',all],['year','Годовые',all.filter(p=>p.cycle==='year')],
    ['past','История',all.filter(p=>pastPlan(p,report.asof))]].filter(([id,,rows])=>rows.length&&(!id||rows.length<all.length))
  const current=groups.find(([id])=>id===selection.scope)||groups[0]
  const tabs=groups.map(([id,label,rows])=>`<button data-act="plan-scope" data-val="${id}" aria-pressed="${id===current[0]}">${label} <span>${rows.length}</span></button>`).join('')
  const tokens=searchText(query.trim()).replace(/(\d)\s+(?=\d{3}\b)/g,'$1').split(/\s+/)
  const rows=current[2].filter(p=>{
    if(!tokens[0])return true
    const alias=planAliases.get(p.title)||planAliases.get(p.title.split(' ')[0])||''
    const amounts=[p.amount,p.renewal_amount,...(p.renewals||[]).flatMap(e=>[e.amount,e.renewal_amount])].filter(v=>v!=null).map(v=>String(v/100))
    const values=searchText([planLabel(p),alias,...amounts].join(' '))
    return tokens.every(token=>values.includes(token))
  })
  const results=rows.length?planResults({...report,subscriptions:rows},edits,selection.limits):
    note('Подходящих подписок нет. Попробуйте другое название или сумму.')
  if(resultsOnly)return results
  if(all.length===1&&!query)return `<div id="plan-results">${results}</div>`
  return `<div class="bl-tools bl-plan-tools">${groups.length>1?`<div class="bl-switch" role="group" aria-label="Подписки">${tabs}</div>`:''}
    <label class="bl-search"><svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><circle cx="8.5" cy="8.5" r="6"/><path d="m13 13 4.5 4.5" stroke-linecap="round"/></svg>
    <input id="plan-search" type="search" value="${escapeText(query)}" aria-label="Найти подписку" placeholder="Сервис, тариф или сумма" autocomplete="off"></label></div>
    <div id="plan-results">${results}</div>`
}

const dayMonth=iso=>date(iso).replace(/ \d{4}$/,'')
function budget(soon,asof){
  const amounts=groupsBy(soon.filter(o=>Number.isSafeInteger(o.amount)&&currencySymbols.has(o.currency)),o=>o.currency)
  const title=heading('Ближайшие 30 дней')
  if(amounts.length===1&&amounts[0][1].length===soon.length&&!soon.some(o=>o.next_estimated)){
    const end=new Date(Date.parse(asof)+29*86_400_000).toISOString().slice(0,10)
    const unit={one:'списание',few:'списания',many:'списаний'}[new Intl.PluralRules('ru').select(soon.length)]
    return stack(title+hero(money(sum(soon),amounts[0][0]))+
      note(soon.length+' '+unit+' с '+dayMonth(asof)+' по '+dayMonth(end)))
  }
  const currencies=amounts.map(([code,items])=>{
    const known=items.filter(o=>!o.next_estimated),forecast=items.filter(o=>o.next_estimated)
    const detail=(label,part)=>part.length?row(label+' · '+part.length,part.length===items.length?'':money(sum(part),code)):''
    return `<div class="bl-unit">${hero(money(sum(items),code))}
      ${detail('Даты из писем',known)}${detail('Прогноз',forecast)}</div>`
  }).join('')
  return stack(title+(currencies||hero('Цена неизвестна'))+
    (soon.some(o=>o.amount==null||!o.currency)?note('Подписки без цены не входят в сумму.'):'')+
    (soon.some(o=>o.next_estimated)?note('Даты и суммы в прогнозе могут измениться.'):'')+
    note('По письмам на '+date(asof)))
}

function planResults(report,edits,limits={}){
  const all=report.subscriptions||[]
  if(!all.length)return heading('Продлений пока не найдено')+note('Дату следующего списания берём из письма или рассчитываем по сроку подписки и прошлым платежам.')
  const soon=upcoming(report)
  const due=soon[0]
  const headline=due?budget(soon,report.asof):''
  const line=plan=>{
    const reminder=scheduled(plan,report.asof)
    const ended=expired(plan,report.asof)
    const stale=plan.next_date&&plan.next_date<report.asof
    const latest=(plan.sources||[]).map(s=>report.sources?.[s]?.date).filter(Boolean).sort().at(-1)
    const last=latestRenewal(plan)
    const renewed=date(last?.date||plan.confirmations?.at(-1))
    const renewal=renewed&&plan.status!=='cancelled'?(reminder?'Продлено ':'Последнее подтверждение · ')+renewed:''
    const access=plan.access_until?'Доступ до '+date(plan.access_until)+(ended?' · срок прошёл':''):''
    const caption=plan.cancelled_by_owner?'Вы отметили отмену':reminder?(plan.next_estimated?'Прогноз на ':'Списание ')+date(plan.next_date):
      ended?[access,renewal].filter(Boolean).join(' · '):plan.status==='trial'?'Пробный период':
      renewal||access||(latest?'Письмо от '+date(latest):'')
    const mark={keep:'Оставить',check:'Проверить отмену',done:'Проверено'}[edits[plan.id]?.mark]||''
    const termsDay=date(report.sources?.[plan.renewal_source]?.date)
    const offer=plan.renewal_amount&&plan.renewal_currency?note('В письме'+(termsDay?' от '+termsDay:'')+' указана цена продления '+money(plan.renewal_amount,plan.renewal_currency)+(plan.cycle==='year'?' за год':plan.cycle==='halfyear'?' за полгода':'')+'. Это условие тарифа, списание не подтверждено.')+
      (plan.renewal_source?button('letter',plan.renewal_source,'Письмо с условиями'):''):''
    const rates=plan.tariff_notice
    const tariff=rates?note('В письме от '+date(rates.date)+' Ozon указал цены за месяц. Обычная подписка — '+
      money(rates.single,'RUB')+', семейная — '+money(rates.family,'RUB')+'. Какой тариф у вас, в письме не сказано.')+
      button('letter',rates.source,'Письмо о тарифах'):''
    const reason=ended&&plan.status==='active'?'После окончания доступа подтверждений продления нет.':
      stale&&plan.status==='active'?'Дата ожидаемой оплаты прошла. Нового подтверждения в письмах нет.':plan.reason
    const text=note(reason)+offer+tariff+(plan.rename_source?button('letter',plan.rename_source,'Письмо о смене названия'):'')+
      (plan.cancel_by&&plan.cancel_by>=report.asof&&!pastPlan(plan,report.asof)?note('Срок отказа — '+date(plan.cancel_by)+'.'):'')+
      (access&&!caption.includes(access)&&plan.access_until>=report.asof?note(access+'.'):'')+
      note(mark)+renewalLines(plan,report)+actions(plan,report,true)
    const charge=reminder||plan.history_only&&!ended?plan:lastCharge(plan,last)
    const price=charge.amount==null&&plan.renewal_amount&&!pastPlan(plan,report.asof)?
      'По тарифу · '+money(plan.renewal_amount,plan.renewal_currency):
      charge.amount==null&&plan.activations?.length&&!last?'Нет подтверждения оплаты':money(charge.amount,charge.currency)
    const icon=brandMark(plan.title)
    const when=reminder&&plan.next_date.slice(0,4)===report.asof.slice(0,4)?dayMonth(plan.next_date):date(plan.next_date)
    const subtitle=reminder?`<time datetime="${escapeText(plan.next_date)}" aria-label="${escapeText(caption)}">${plan.next_estimated?'Прогноз на ':''}${when}</time>`:escapeText(caption)
    const periods=Array.isArray(plan.confirmations)?plan.confirmations.slice(-3):[]
    const step=n=>periods.length===3&&periods.slice(1).every((a,i)=>Date.parse(a)-Date.parse(periods[i])===n*86400000)
    const cycle=step(90)?'за 90 дней':step(30)?'за 30 дней':({month:'в месяц',year:'в год',week:'в неделю',quarter:'в квартал',halfyear:'за полгода'}[plan.cycle]||'')
    const period=reminder&&cycle&&plan.amount!=null?cycle:''
    const name=period?[plan.title,plan.plan_name].filter(Boolean).join(' · '):planLabel(plan)
    return `<div class="bl-plan-entry"><details data-id="bl-plan-${escapeText(plan.id)}">
      <summary><span class="bl-plan-icon" aria-hidden="true">${icon}</span>
        <span class="bl-plan-info">
          <span class="bl-name">${escapeText(name)}${subtitle?`<small>${subtitle}</small>`:''}</span>
          <strong>${escapeText(price)}${period?`<small>${escapeText(period)}</small>`:''}</strong>
        </span>
      </summary>${stack((reminder?note(renewal):'')+text)}</details></div>`
  }
  const scheduledSoon=new Set(soon)
  const past=all.filter(o=>pastPlan(o,report.asof)&&o.status!=='cancelled').sort((a,b)=>
    String(b.renewals?.at(-1)?.date||b.confirmations?.at(-1)||'').localeCompare(String(a.renewals?.at(-1)?.date||a.confirmations?.at(-1)||'')))
  const current=all.filter(o=>!pastPlan(o,report.asof))
  const others=current.filter(o=>!scheduledSoon.has(o))
  const closed=all.filter(o=>o.status==='cancelled')
  const history=renewalsHistory(current,report,limits.history)
  const lines=(rows,key)=>{
    const limit=limits[key]||20
    return rows.slice(0,limit).map(line).join('')+morePlans(rows,limit,key)
  }
  const schedule=heading('Календарь списаний')+lines(soon,'soon')
  const later=others.filter(o=>scheduled(o,report.asof)).sort((a,b)=>a.next_date.localeCompare(b.next_date))
  const undated=others.filter(o=>!scheduled(o,report.asof))
  const scope=report.coverage?.subscription_queries
  const searchCount=scope?.toLocaleString('ru-RU')+' '+(new Intl.PluralRules('ru').select(scope)==='one'?'запросу':'запросам')
  const coverage=scope?note('Поиск по '+searchCount+'. Подписки без уведомлений могут отсутствовать.'):''
  return (due?`<div class="bl-duo bl-plans">${headline}${group(schedule)}</div>`:'')+
    (later.length?group(heading(due?'Позже':'Ближайшие списания')+lines(later,'later')):'')+
    (undated.length?group(heading('Без даты списания')+note('По письмам пока нельзя определить дату следующей оплаты.')+lines(undated,'undated')):'')+
    history+
    (past.length?group(heading('Прошлые подписки')+note('В почте сохранились подтверждения. Новых списаний по этим письмам не прогнозируем.')+lines(past,'past')):'')+
    (closed.length===all.length?group(heading('Отменённые подписки')+lines(closed,'closed')):
      closed.length?details('ended','Отменённые подписки',String(closed.length),lines(closed,'closed')):'')+
    (all.some(p=>management(p,report))?note('Раскройте подписку и нажмите «К отмене», если такая кнопка есть. Подтвердите отмену на сайте сервиса.'):'')+coverage
}

export function billing(report,edits={},selection={}){
  return selection.view==='subscriptions'?`<div class="bl-view bl-subscriptions">${plans(report,edits,selection)}</div>`:
    `<div class="bl-view">${spending(report,edits,selection)}</div>`
}
