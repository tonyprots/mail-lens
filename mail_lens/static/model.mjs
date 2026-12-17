// Чистые функции для сводки и повторного разбора. Сеть и DOM здесь недоступны по замыслу.
export const esc = value => String(value??'').replace(/[&<>"']/g,c=>({
  '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;',
}[c]))
export const labels = {
  train:'Поезд', flight:'Перелёт', transport:'Дорога', hotel:'Отель',
  cinema:'Кино', excursion:'Экскурсия', culture:'Досуг',
}
export const groups = ['events','trips','operations','subscriptions','lists','documents']
export const marks = {
  events:{visited:'Был на месте',gift:'Для другого',missed:'Не получилось',star:'В избранном'},
  lists:{keep:'Оставить',check:'Хочу отписаться',done:'Проверено вручную'},
  operations:{hide:'Исключить из расчёта',checked:'Сверено с банком'},
  subscriptions:{keep:'Оставить',check:'Проверить отмену',done:'Проверено вручную'},
  documents:{mine:'Мой документ',other:'Чужой документ',doctor:'В список для врача'},
}
const object = value => value && typeof value === 'object' && !Array.isArray(value)
const id = value => typeof value === 'string' && /^(?:event-|trip-)?[a-f0-9]{16,64}$/.test(value)
const date = value => typeof value === 'string' && /^\d{4}-\d\d-\d\d$/.test(value)
  && Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0,10) === value
const amount = value => Number.isSafeInteger(value) && Math.abs(value) <= 100_000_000_000
export const currencySymbols = new Map([
  ['RUB','₽'],['USD','$'],['EUR','€'],['KZT','₸'],['BYN','BYN'],['AED','AED'],['GBP','£'],
])
const whole = new Intl.NumberFormat('ru-RU')
const fractional = new Intl.NumberFormat('ru-RU',{minimumFractionDigits:2,maximumFractionDigits:2})
export const money = (value,code) => Number.isSafeInteger(value)&&currencySymbols.has(code)
  ? (value%100?fractional:whole).format(value/100)+'\u00a0'+currencySymbols.get(code)
  : 'Сумма неизвестна'
const optionalCurrency = code => code==='' || currencySymbols.has(code)
const checkoutStores = new Set(['PiterGSM','Мир Кубиков','SimpleWine','Золотое Яблоко','SELA','befree','ZARINA','Periodica'])
const carriers = new Set(['СДЭК','Boxberry','Почта России','Яндекс Доставка'])
const shipmentSteps = ['accepted','sent','ready','delivered','cancelled','returned']
const bikeNotices = new Map([
  ['Велобайк',['velobike.ru']], ['nextbike',['nextbike.de','nextbike.net','nextbike.at','nextbike.pl']],
  ['Donkey Republic',['donkey.bike']], ['Citi Bike',['citibikenyc.com']], ['velOH',['veloh.lu']],
  ['Villo',['villo.be']], ['Vélib',['velib-metropole.fr']], ['VéloV',['velov.grandlyon.com']],
  ['GRAOULIB',['graoulib-eurometropolemetz.eu']], ['Velo Antwerpen',['velo-antwerpen.be']],
])
const statuses = {
  events:['planned','changed','review','cancelled'], operations:['confirmed','review','pending'],
  subscriptions:['possible','active','review','cancelled','trial'], documents:['review','cancelled'],
}
const shopStatuses = new Map([
  ['shipment',shipmentSteps],
  ['notice',['attached']],
  ['order',['ordered','ready','paid','delivered']],
  ['receipt',['receipt','advance','settled']],
  ['return',['refund']], ['sale',['sale']], ['delivery',['dispatch','collected','pickup','seller_pickup','seller_visit',
    'seller_new','seller_cancelled','seller_sent','seller_ready','seller_payout','buyer_sent','seller_return','buyer_return']],
])
const fields = {
  events:'date end time city origin kind', trips:'date end',
  operations:'date event event_date category currency reason action refund_due refund_of',
  subscriptions:'next_date cancel_by access_until currency cycle reason action',
  documents:'date received', lists:'kind first last',
}
export function validate(r, decisions = {}) {
  validateReport(r, decisions, false)
}

// Ограничение для обычного импорта не подходит для копий полной истории.
// В .lens число строк по магазинам ограничено так же, как в остальных массивах.
export function validateCopy(r, decisions = {}) {
  validateReport(r, decisions, false, 50_000)
}

// Источник определяет вызывающий код. Сам файл не может снять ограничения импорта.
export function validateCollected(r, decisions = {}) {
  validateReport(r, decisions, r?.mode==='general')
}

function validateReport(r, decisions, collected, marketLimit=2000) {
  const check = condition => { if (!condition) throw new Error('Проверьте версию и структуру сводки.') }
  const count = v => Number.isSafeInteger(v) && v >= 0
  const rows = (v, limit=50_000) => Array.isArray(v) && (collected || v.length<=limit)
  const refs = v => rows(v) && v.length > 0 && new Set(v).size === v.length
  check(object(r) && object(decisions) && r.schema === 1 && date(r.asof) && ['general','health'].includes(r.mode))
  check(object(r.sources) && object(r.coverage) && Object.values(r.coverage).every(v=>typeof v==='boolean'||count(v)))
  check(!Object.hasOwn(r, 'period') || (Array.isArray(r.period) && r.period.length===2
    && r.period.every(date) && r.period[0] <= r.period[1]))
  for(const [key, s] of Object.entries(r.sources)){
    check(id(key) && object(s) && date(s.date) && s.date <= r.asof && typeof s.subject==='string'
      && typeof s.domain==='string' && typeof s.body==='boolean' && Object.keys(s).length===4)
  }
  if(r.travelHints!=null){
    check(Array.isArray(r.travelHints)&&r.travelHints.length<=2400)
    for(const hint of r.travelHints)check(object(hint)&&typeof hint.year==='string'&&date(hint.year+'-01-01')&&count(hint.count))
  }
  if(r.marketOrders!=null){
    // У каждого заказа может оказаться свой магазин, в том числе вне справочника.
    check(r.mode==='general'&&rows(r.marketOrders,marketLimit))
    for(const o of r.marketOrders)check(object(o)&&typeof o.title==='string'&&o.title.length>0&&o.title.length<=100&&
      typeof o.year==='string'&&date(o.year+'-01-01')&&o.year+'-01-01'<=r.asof&&count(o.count)&&count(o.receipts)&&
      (o.months==null||Array.isArray(o.months)&&o.months.length===12&&o.months.every(v=>count(v))&&
        o.months.reduce((a,b)=>a+b,0)===(o.count||o.receipts)))
  }
  if(Object.hasOwn(r,'paymentNotices')){
    check(r.mode==='general' && rows(r.paymentNotices) && rows(r.operations))
    const assigned=new Set(r.operations.flatMap(o=>o?.sources||[]))
    for(const entry of r.paymentNotices){
      check(object(entry)&&Object.keys(entry).length===2&&['receipt','refund'].includes(entry.kind)&&
        id(entry.source)&&Object.hasOwn(r.sources,entry.source)&&!assigned.has(entry.source))
      assigned.add(entry.source)
    }
  }
  if(Object.hasOwn(r,'shopRecords')){
    check(r.mode==='general' && rows(r.shopRecords))
    const used=new Map(),shared=new Set()
    for(const entry of r.shopRecords){
      const quoted=object(entry)&&Object.hasOwn(entry,'checkoutRUB')
      if(quoted)check(entry.kind==='order'&&entry.amount===null&&amount(entry.checkoutRUB)&&entry.checkoutRUB>0&&
        (entry.title==='Яндекс Лавка'||checkoutStores.has(entry.title)&&['ordered','ready'].includes(entry.status)))
      const updates=object(entry)&&Object.hasOwn(entry,'updates')
      const conflict=object(entry)&&Object.hasOwn(entry,'evidence_conflict')
      if(conflict)check(entry.kind==='order'&&entry.evidence_conflict===true)
      check(object(entry) && Object.keys(entry).length===9+Number(quoted)+Number(updates)+Number(conflict) &&
        typeof entry.title==='string' && entry.title.trim() && entry.title.length<=100 &&
        typeof entry.summary==='string' && entry.summary.length<=150 &&
        ['Покупки','Продукты'].includes(entry.category) && shopStatuses.get(entry.kind)?.includes(entry.status) &&
        date(entry.date) && entry.date<=r.asof && refs(entry.sources))
      if(entry.kind==='shipment'){
        check(carriers.has(entry.title)&&entry.category==='Покупки'&&entry.amount===null&&updates&&
          rows(entry.updates,shipmentSteps.length)&&entry.updates.length>0&&entry.updates.at(-1)?.status===entry.status)
        let previous=-1,stage=-1
        for(const u of entry.updates){
          check(object(u)&&Object.keys(u).length===3&&u.date===r.sources[u.source]?.date&&
            shipmentSteps.indexOf(u.status)>stage)
          const index=entry.sources.indexOf(u.source,previous+1)
          check(index>=0&&(previous>=0||index===0))
          previous=index
          stage=shipmentSteps.indexOf(u.status)
        }
      }else if(updates){
        const kinds=['order','delivery','sale']
        check(entry.title==='Авито'&&kinds.includes(entry.kind)&&Array.isArray(entry.updates)&&
          entry.sources.length>1&&entry.updates.length===entry.sources.length&&entry.updates.every((u,i)=>
            object(u)&&Object.keys(u).length===3&&u.source===entry.sources[i]&&
            u.date===r.sources[u.source]?.date&&date(u.date)&&u.date<=r.asof&&
            kinds.some(k=>shopStatuses.get(k).includes(u.status))))
      }
      if(entry.kind==='sale'||entry.kind==='delivery'){
        check(entry.title==='Авито' && entry.category==='Покупки' && entry.summary==='' && entry.amount===null)
      }
      if(entry.kind==='notice')check(entry.amount===null && entry.title==='crpo.su' && entry.summary==='')
      if(entry.amount===null)check(entry.currency==='')
      else check(entry.status!=='settled' && amount(entry.amount) && entry.amount!==0 &&
        (entry.amount<0)===(entry.kind==='return') && currencySymbols.has(entry.currency))
      // Один заказ может объединять несколько писем. Первое задаёт дату записи.
      let previous=entry.date
      for(const src of entry.sources){
        check(id(src) && Object.hasOwn(r.sources,src))
        if(used.has(src)){
          check([entry,used.get(src)].every(o=>o.kind==='order'&&o.title==='Яндекс Маркет')&&
            /(?:^|\.)(?:market\.yandex\.(?:ru|com)|beru\.ru)$/i.test(r.sources[src].domain))
          shared.add(src)
        }
        const stamp=r.sources[src].date
        check(src===entry.sources[0] ? stamp===entry.date : stamp>=previous)
        used.set(src,entry)
        previous=stamp
      }
    }
    // У каждого заказа должно остаться собственное подтверждение.
    if(shared.size)check(r.shopRecords.every(o=>o.sources.some(src=>!shared.has(src))))
  }
  const receiptSources=new Set()
  function checkReceipts(items,owned){
    check(r.mode==='general'&&rows(items))
    for(const group of items){
      check(object(group)&&date(group.date)&&group.date<=r.asof&&refs(group.sources))
      if(Object.hasOwn(group,'evidence_conflict'))check(!owned&&group.evidence_conflict===true)
      for(const src of group.sources){
        check(id(src)&&Object.hasOwn(r.sources,src)&&r.sources[src].date>=group.date&&
          (!owned||owned.has(src))&&!receiptSources.has(src))
        receiptSources.add(src)
      }
      if(Object.hasOwn(group,'updates')){
        check(!owned&&rows(group.updates))
        for(const u of group.updates){
          check(object(u)&&['accepted','delayed','delivered'].includes(u.status)&&
            id(u.source)&&Object.hasOwn(r.sources,u.source)&&r.sources[u.source].date===u.date&&
            !receiptSources.has(u.source))
          receiptSources.add(u.source)
        }
      }
    }
  }
  if(Object.hasOwn(r,'ozonOrders'))checkReceipts(r.ozonOrders)
  const rideSources=new Set()
  const validProvider=p=>typeof p==='string'&&/^[\p{L}0-9][\p{L}0-9 .-]{0,39}$/u.test(p)
  if(r.taxiRides!=null){
    check(r.mode==='general'&&rows(r.taxiRides))
    for(const ride of r.taxiRides){
      check(object(ride)&&id(ride.source)&&Object.hasOwn(r.sources,ride.source)&&!rideSources.has(ride.source)&&
        (ride.provider==null||validProvider(ride.provider))&&
        date(ride.date)&&ride.date<=r.asof&&typeof ride.type==='string'&&ride.type.length<=80&&
        count(ride.amount)&&optionalCurrency(ride.currency)&&
        [ride.meters,ride.minutes].every(x=>x==null||count(x))&&(ride.hour==null||count(ride.hour)&&ride.hour<24))
      rideSources.add(ride.source)
    }
  }
  if(r.cityRides!=null){
    check(r.mode==='general'&&rows(r.cityRides))
    const allowed=new Set(['source','date','mode','provider','amount','currency','meters','minutes'])
    for(const ride of r.cityRides){
      check(object(ride)&&Object.keys(ride).every(k=>allowed.has(k))&&validProvider(ride.provider)&&
        id(ride.source)&&Object.hasOwn(r.sources,ride.source)&&!rideSources.has(ride.source)&&
        date(ride.date)&&ride.date<=r.sources[ride.source].date&&ride.date<=r.asof&&
        ['car','bike','scooter','rental'].includes(ride.mode)&&count(ride.amount)&&
        (ride.amount?currencySymbols.has(ride.currency):ride.currency==='')&&
        count(ride.meters)&&count(ride.minutes))
      rideSources.add(ride.source)
    }
  }
  if(Object.hasOwn(r,'cityMentions')){
    check(r.mode==='general'&&rows(r.cityMentions))
    for(const entry of r.cityMentions){
      check(object(entry)&&id(entry.source)&&Object.hasOwn(r.sources,entry.source)&&!rideSources.has(entry.source))
      const size=Object.keys(entry).length
      if(entry.provider==='Lime'){
        check(size===3&&['bike','scooter','rental'].includes(entry.mode))
      }else{
        const {domain,body}=r.sources[entry.source]
        check(entry.mode==='bike'&&bikeNotices.get(entry.provider)?.some(host=>domain===host||domain.endsWith('.'+host)))
        check(entry.kind==='pass'&&size===4||entry.kind==='overage'&&size===6&&body&&
          amount(entry.amount)&&entry.amount>0&&entry.currency==='EUR')
      }
      rideSources.add(entry.source)
    }
  }
  if(r.shopping!=null||r.order_count!=null){
    check(r.mode==='general'&&count(r.order_count)&&Array.isArray(r.shopping)&&r.shopping.length<=12)
    check(r.shopping.every(item=>object(item)&&typeof item.title==='string'&&item.title.length>0&&count(item.count)&&item.count>0))
    check(r.shopping.reduce((v,s)=>v+s.count,0)<=r.order_count)
  }
  if(r.mailLinks!=null)check(object(r.mailLinks)&&Object.entries(r.mailLinks).every(([k,v])=>
    Object.hasOwn(r.sources,k)&&typeof v==='string'&&/^\d{5,23}$/.test(v)))
  if(r.profile!=null){
    const p=r.profile
    check(r.mode==='general'&&object(p)&&(!Object.hasOwn(p,'complete')||typeof p.complete==='boolean'))
    for(const k of ['first','last','first_received','last_received','first_sent','last_sent','earliest']){
      check(!p[k]||date(p[k]))
    }
    for(const k of ['received','sent','recent','previous','service_count','active_days','sender_count','unread']){
      check(count(p[k]))
    }
    if(p.totals!=null)check(object(p.totals)&&Object.values(p.totals).every(v=>v==null||count(v)))
    if(p.last90!==undefined)check(Array.isArray(p.last90)&&p.last90.length===90&&p.last90.every(count)
      &&p.last90.reduce((a,b)=>a+b,0)===p.recent)
    check(Array.isArray(p.weekdays)&&p.weekdays.length===7&&p.weekdays.every(count))
    const current=r.asof.slice(0,4)
    for(const [a,year] of [[p.yearActivity,current],[p.previousActivity,String(+current-1)]]){
      if(a==null)continue
      check(object(a)&&a.year===year)
      const end=year===current?r.asof:year+'-12-31'
      const start=Date.parse(a.year+'-01-01')
      check(Array.isArray(a.daily)&&a.daily.length===(Date.parse(end)-start)/86400000+1&&a.daily.every(count))
      check(Array.isArray(a.senders)&&a.senders.length<=5&&a.senders.every(row=>
        object(row)&&typeof row.name==='string'&&row.name.trim()&&row.name.length<=120&&count(row.count)&&row.count>0))
      check(new Set(a.senders.map(row=>row.name.trim().toLowerCase())).size===a.senders.length)
      check(a.senders.reduce((n,row)=>n+row.count,0)<=a.daily.reduce((s,n)=>s+n,0))
      if(a.services!=null){
        check(Array.isArray(a.services)&&a.services.length<=10000&&a.services.every(row=>
          object(row)&&typeof row.title==='string'&&row.title.trim()&&row.title.length<=120&&
          typeof row.category==='string'&&row.category.trim()&&row.category.length<=120&&
          count(row.count)&&row.count>0&&date(row.first)&&date(row.last)&&
          row.first>=a.year+'-01-01'&&row.first<=row.last&&row.last<=end))
        check(new Set(a.services.map(row=>row.title.trim().toLowerCase())).size===a.services.length)
        check(a.services.reduce((n,row)=>n+row.count,0)<=a.daily.reduce((s,n)=>s+n,0))
        check(a.services.every((row,i)=>!i||row.count<=a.services[i-1].count))
        check(a.senders.length===Math.min(a.services.length,5)&&a.senders.every((row,i)=>
          row.name===a.services[i].title&&row.count===a.services[i].count))
      }
      const totals=Array(12).fill(0)
      a.daily.forEach((v,i)=>{totals[new Date(start+i*86400000).getUTCMonth()]+=v})
      check(Array.isArray(p.months)&&totals.every((v,i)=>v===(p.months.find(row=>
        row?.month===a.year+'-'+String(i+1).padStart(2,'0'))?.received??0)))
    }
    for(const k of ['months','years']){
      check(Array.isArray(p[k])&&p[k].length<=2400)
      if(k==='months')check(new Set(p.months.map(m=>m?.month)).size===p.months.length)
      for(const row of p[k]){
        check(object(row)&&count(row.received)&&count(row.sent))
        if(k==='months')check(typeof row.month==='string'&&date(row.month+'-01'))
        else check(typeof row.year==='string'&&date(row.year+'-01-01'))
      }
    }
    for(const k of ['senders','services','latest_services','lists','latest_lists']){
      check(Array.isArray(p[k])&&p[k].length<=10000)
      for(const row of p[k])check(object(row)&&typeof row.title==='string'&&typeof row.domain==='string'
        &&typeof row.category==='string'&&date(row.first)&&date(row.last)
        &&count(row.count)&&count(row.recent)&&count(row.previous)
        &&(!Object.hasOwn(row,'confirmations')||count(row.confirmations))
        &&(!row.last_use||date(row.last_use)))
    }
  }
  const ids = new Map()
  const events = new Map()
  const payments = new Map()
  for (const g of groups) {
    check(rows(r[g]))
    if ((g==='documents') !== (r.mode==='health')) check(!r[g].length)
    for (const row of r[g]) {
      check(object(row) && id(row.id) && !ids.has(row.id))
      if(Object.hasOwn(row,'evidence_conflict'))check(['events','operations'].includes(g)&&row.evidence_conflict===true)
      ids.set(row.id,g)
      check(refs(row.sources) && row.sources.every(k=>id(k) && Object.hasOwn(r.sources,k)))
      check(['title',...fields[g].split(' ')].every(name=>typeof row[name]==='string'))
      for(const field of ['date','end','received','first','last','next_date','cancel_by','access_until','refund_due','event_date']){
        if(row[field]) check(date(row[field]))
      }
      if(statuses[g]) check(statuses[g].includes(row.status))
      if(g==='events') {
        check(Object.hasOwn(labels,row.kind) && (!row.time || /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(row.time)))
        if(row.end_time)check(typeof row.end_time==='string'&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(row.end_time))
        const active = row.status==='planned' || row.status==='changed'
        if(active) check(date(row.date) && (!row.end || row.end >= row.date))
        for(const field of ['venue','provider','show_kind','address'])if(Object.hasOwn(row,field))check(typeof row[field]==='string')
        if(Object.hasOwn(row,'booked'))check(date(row.booked)&&row.booked<=r.asof)
        for(const field of ['specific','ticket','ticket_file','route_hint'])if(Object.hasOwn(row,field))check(typeof row[field]==='boolean')
        events.set(row.id, active ? row.date : '')
      }
      if(g==='trips') {
        check(typeof row.city==='string' && date(row.date) && (!row.end || row.end >= row.date))
        check(refs(row.events) && row.events.every(k=>events.get(k)))
      }
      if(g==='operations') {
        check(date(row.date) && row.date<=r.asof && amount(row.amount))
        check(row.event ? events.get(row.event)===row.event_date : !row.event_date)
        payments.set(row.id,row)
      }
      if(g==='subscriptions') {
        if(Object.hasOwn(row,'tariff_notice')){
          const t=row.tariff_notice
          check(row.title==='Ozon Premium'&&object(t)&&row.sources.includes(t.source)&&
            r.sources[t.source].date===t.date&&[t.single,t.family].every(v=>amount(v)&&v>0))
        }
        if(Object.hasOwn(row,'receipt_groups')){
          check(row.title==='Ozon Premium')
          checkReceipts(row.receipt_groups,new Set(row.sources))
        }
        if(Object.hasOwn(row,'activations'))check(Array.isArray(row.activations)&&row.activations.length<=row.sources.length&&
          row.activations.every(x=>object(x)&&row.sources.includes(x.source)&&x.date===r.sources[x.source].date&&date(x.date)))
        if(row.renewal_amount!=null)check(count(row.renewal_amount)&&currencySymbols.has(row.renewal_currency))
        if(row.renewal_source!=null)check(row.sources.includes(row.renewal_source))
        if(row.rename_source!=null)check(row.sources.includes(row.rename_source))
        if(row.cancelled_by_owner!=null)check(typeof row.cancelled_by_owner==='boolean'&&(!row.cancelled_by_owner||row.status==='cancelled'))
        if(Object.hasOwn(row,'history_only'))check(typeof row.history_only==='boolean'&&(!row.history_only||['possible','cancelled'].includes(row.status)))
        if(Object.hasOwn(row,'plan_name'))check(typeof row.plan_name==='string'&&row.plan_name.length<=300)
        if(Object.hasOwn(row,'renewals')){
          const sources=new Set(row.sources)
          check(Array.isArray(row.renewals)&&row.renewals.length<=sources.size&&row.renewals.every(x=>
            object(x)&&['manual','review'].every(k=>!Object.hasOwn(x,k)||typeof x[k]==='boolean')&&sources.has(x.source)&&x.date===r.sources[x.source].date&&date(x.date)&&
            (x.amount===null||amount(x.amount)&&x.amount>=0)&&optionalCurrency(x.currency)))
        }
        check([row.amount,row.previous_amount].every(x=>x===null||amount(x)))
        if(Object.hasOwn(row,'confirmations'))check(Array.isArray(row.confirmations)&&row.confirmations.length<=4&&row.confirmations.every(d=>date(d)&&d<=r.asof))
        check(typeof row.next_estimated==='boolean' && typeof row.possible_duplicate==='boolean')
        check(typeof row.price_from==='string' && (!row.price_from || date(row.price_from)))
      }
      if(g==='documents') check(date(row.received) && row.received<=r.asof && typeof row.attachment==='boolean')
      if(['operations','subscriptions'].includes(g)) check(optionalCurrency(row.currency))
      if(g==='lists') {
        check(['count','protected','templates'].every(k=>count(row[k])))
        if(Object.hasOwn(row,'daily')){
          check(Array.isArray(row.daily)&&row.daily.length===30&&row.daily.every(count))
          check(['recent','unread','previous'].every(k=>count(row[k])))
          check(row.daily.reduce((a,b)=>a+b,0)===row.recent&&row.unread<=row.recent&&row.recent+row.previous<=row.count)
        }
        check(row.templates>=1 && row.templates<=row.count && row.sources.length<=row.count)
        check(date(row.first) && date(row.last) && row.first<=row.last && row.last<=r.asof)
      }
    }
  }
  // Возврат может идти в файле перед оплатой. Проверяем ссылки после сбора всех операций.
  const returned = new Map()
  for (const row of payments.values()) {
    if (!row.refund_of) continue
    const paid = payments.get(row.refund_of)
    check(paid && paid.status==='confirmed' && paid.amount>0 && row.amount<0
      && paid.currency===row.currency && paid.date<=row.date)
    if (row.status==='confirmed') {
      const total = (returned.get(paid.id) || 0) - row.amount
      check(total <= paid.amount)
      returned.set(paid.id,total)
    }
  }
  for(const [k,d] of Object.entries(decisions)){
    const group=ids.get(k)
    check(group && object(d) && Object.keys(d).every(field=>['mark','category','note'].includes(field)))
    check(!Object.hasOwn(d,'mark') || (typeof d.mark==='string' && (!d.mark || Object.hasOwn(marks[group]||{},d.mark))))
    check(!Object.hasOwn(d,'note') || (typeof d.note==='string' && d.note.length<=400))
    check(!Object.hasOwn(d,'category') || (group==='operations' && typeof d.category==='string' && d.category.length<=80))
  }
}

export function compare(before, after, edits){
  const old = new Map(groups.flatMap(g=>before[g]).map(row=>[row.id,row]))
  const delta = {added:0,changed:0,removed:0,edits:{}}
  for(const g of groups) for(const row of after[g]){
    const prev = old.get(row.id)
    if(!prev) delta.added++
    else if(JSON.stringify(prev)!==JSON.stringify(row)
      || row.sources.some(key=>JSON.stringify(before.sources[key])!==JSON.stringify(after.sources[key]))) delta.changed++
    else if(edits[row.id]) delta.edits[row.id]=edits[row.id]
    old.delete(row.id)
  }
  delta.removed=old.size
  return delta
}

// Признак из локальной проекции не может прийти из JSON или сохранённой копии.
export const excludedLeg = Symbol('excludedLeg')
export const personal = (e,edits) => !e[excludedLeg]&&!['cancelled','review'].includes(e.status)
  && !['gift','missed'].includes(edits[e.id]?.mark)
export const leisure = row => ['cinema','excursion','culture'].includes(row.kind)
export function ticketLetters(r,d={}){
  return r.events.filter(e=>leisure(e)&&e.status==='review'&&!['gift','missed'].includes(d[e.id]?.mark))
    .map(e=>({event:e,letter:(e.sources||[]).map(id=>r.sources?.[id]).filter(Boolean)
      .sort((a,b)=>b.date.localeCompare(a.date))[0]}))
    .filter(x=>x.letter&&/(?:билет|подтвержд|ваш заказ|пригласительн|ticket)/i.test(x.letter.subject)
      && !/(?:купите|промокод|скидк|распродаж|отмен|возврат|розыгрыш|успейте|напоминание об оплате)/i.test(x.letter.subject))
    .sort((a,b)=>b.letter.date.localeCompare(a.letter.date))
}
export const sum = rows => rows.reduce((total,row)=>total + row.amount,0)
export const groupsBy = (rows,getKey) => {
  const map = new Map()
  for (const row of rows) {
    const key=getKey(row)
    if(!map.has(key)) map.set(key,[])
    map.get(key).push(row)
  }
  return [...map]
}
export const counted = (r,d) => r.operations.filter(o=>o.status==='confirmed'
  && d[o.id]?.mark!=='hide' && d[o.refund_of]?.mark!=='hide')
export const effective = (o,basis) => basis==='event' && o.event_date || o.date
export function periods(r) {
  const years = [...r.events,...r.trips,...r.operations].flatMap(o=>[o.date,o.event_date]).filter(Boolean)
  const result = [...new Set(years.map(day=>day.slice(0,4)))].sort().reverse()
  return result.length ? result : [r.asof.slice(0,4)]
}
export function annual(r,d,year,basis,ccy) {
  const events = r.events.filter(e=>e.date.startsWith(year) && personal(e,d))
  const ids = new Set(events.map(e=>e.id))
  const trips = r.trips.filter(t=>t.date.startsWith(year) && t.events.some(id=>ids.has(id)))
  const all = counted(r,d).filter(o=>effective(o,basis).startsWith(year))
  const paid = all.filter(o=>o.currency===ccy)
  const months = Array.from({length:12},()=>[])
  for (const row of paid) months[Number(effective(row,basis).slice(5,7))-1].push(row)
  return {events,trips,months,all,paid}
}

export function categoryOf(row,edits){
  return edits[row.id]?.category || edits[row.refund_of]?.category || row.category
}

export function nights(events){
  return events.filter(e=>e.kind==='hotel'&&e.date&&e.end&&e.end>e.date)
    .reduce((n,e)=>n+Math.round((Date.parse(e.end)-Date.parse(e.date))/86400000),0)
}

export function renewals(r,days=30){
  return r.subscriptions.filter(x=>x.status==='active' && !x.next_estimated &&
    x.next_date && x.next_date>=r.asof && (Date.parse(x.next_date)-Date.parse(r.asof))<days*86400000 &&
    x.amount!=null && x.currency)
}

export function csv(rows,d,basis){
  const cell = value => {
    const s=String(value).replace(/[\u0000-\u001f\u007f]/g,' ')
    const guarded = typeof value==='string' && /^\s*[=+\-@＝＋－＠]/u.test(s) ? "'"+s : s
    return '"'+guarded.replaceAll('"','""')+'"'
  }
  const lines=[['Дата оплаты','Дата группировки','Категория','Сумма в сотых долях','Валюта'],
    ...rows.map(o=>[o.date,effective(o,basis),categoryOf(o,d),o.amount,o.currency])]
  return lines.map(line=>line.map(cell).join(';')).join('\r\n')
}
export function calendar(day, uid, now = new Date()){
  if(!date(day)||!id(uid)) throw new Error('Проверьте дату.')
  const stamp=now.toISOString().replace(/[-:]/g,'').slice(0,15)+'Z'
  return ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Mail Lens//Local//RU','BEGIN:VEVENT',
    'UID:'+uid+'-'+day+'@mail-lens.invalid','DTSTAMP:'+stamp,'DTSTART;VALUE=DATE:'+day.replaceAll('-',''),
    'SUMMARY:Проверить срок в личном кабинете','CLASS:PRIVATE','END:VEVENT','END:VCALENDAR',''].join('\r\n')
}
