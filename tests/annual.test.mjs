import assert from 'node:assert/strict'
import test from 'node:test'
import {assemble,eligible,mailYear} from '../mail_lens/static/annual.mjs'
import {validate} from '../mail_lens/static/model.mjs'

function blank(asof='2026-12-13'){
  return {schema:1,mode:'general',asof,coverage:{},sources:{},events:[],trips:[],
    operations:[],subscriptions:[],lists:[],documents:[]}
}

function fixture(){
  const daily=Array(347).fill(0)
  daily[0]=4   // 1 января
  daily[58]=2  // 28 февраля
  daily[333]=3 // 30 ноября
  daily[346]=11
  const months=[
    ['2024-12',5,0],['2025-01',1,0],['2025-11',7,0],['2025-12',30,1],
    ['2026-01',4,6],['2026-02',2,0],['2026-11',3,0],['2026-12',11,3],
  ].map(([month,received,sent])=>({month,received,sent}))
  const years=[{year:'2024',received:5,sent:0},{year:'2025',received:38,sent:1},{year:'2026',received:20,sent:9}]
  return {...blank(),profile:{
    complete:true,first_received:'2024-12-01',last_received:'2026-12-13',months,years,
    received:63,sent:10,active_days:8,unread:0,recent:14,previous:0,weekdays:[4,0,9,0,6,0,44],
    last90:daily.slice(-90),senders:[],services:[],latest_services:[],lists:[],latest_lists:[],
    service_count:1,sender_count:1,yearActivity:{year:'2026',daily,senders:[{name:'Сервис',count:3}]},
  }}
}

test('Итог включает неполный декабрь, а сравнение охватывает одинаковые полные месяцы',()=>{
  const r=fixture()
  validate(r)
  const {mail,slides}=assemble(r)
  assert.equal(mail.received,20)
  assert.equal(mail.sent,9)
  assert.equal(mail.through,'2026-12-13')
  assert.deepEqual(mail.compare,{finished:11,before:8,now:9})
  assert.equal(mail.series.length,12)
  assert.equal(mail.series[2].received,0)
  assert.equal(mail.daily.length,347)
  assert.equal(mail.daily.at(-1),11)
  assert.deepEqual(mail.senders,[{name:'Сервис',count:3}])
  assert.ok(slides.includes('days')&&slides.includes('services'))
  assert.ok(!slides.some(k=>['memory','money','travel','culture','next'].includes(k)))
})

test('Последний день месяца входит в сравнение. Для снимков после декабря год заканчивается 31 декабря',()=>{
  const r=fixture()
  r.asof='2026-12-31'
  r.profile.yearActivity.daily.push(...Array(18).fill(0))
  validate(r)
  const full=mailYear(r)
  assert.equal(full.daily.length,365)
  assert.deepEqual(full.compare,{finished:12,before:38,now:20})
  r.asof='2027-01-01'
  r.profile.months.push({month:'2027-01',received:100,sent:100})
  r.profile.yearActivity={year:'2027',daily:[100],senders:[{name:'Январь',count:100}]}
  validate(r)
  const next=assemble(r)
  assert.equal(next.mail.through,'2026-12-31')
  assert.equal(next.mail.received,20)
  assert.equal(next.mail.sent,9)
  assert.deepEqual(next.mail.compare,full.compare)
  assert.ok(!next.slides.includes('days')&&!next.slides.includes('services'))
})

test('Старый снимок без календаря не заменяет год последними 90 днями и обрезает месяцы по дате снимка',()=>{
  const r=fixture()
  delete r.profile.yearActivity
  validate(r)
  const {mail,slides}=assemble(r)
  assert.equal(mail.daily.length,0)
  assert.ok(!slides.includes('days')&&!slides.includes('services'))
  r.asof='2026-02-28'
  assert.equal(mailYear(r).sent,6)
  assert.equal(mailYear(r).received,6)
  assert.deepEqual(mailYear(r).compare,{finished:2,before:1,now:6})
  r.asof='2026-02-27'
  assert.deepEqual(mailYear(r).compare,{finished:1,before:1,now:4})
  r.asof='2026-01-17'
  assert.equal(mailYear(r).compare,null)
})

test('Для сравнения в ранних историях не требуется письмо ровно 1 января',()=>{
  const r=fixture()
  r.profile.months=r.profile.months.filter(m=>m.month>='2025')
  r.profile.first_received='2025-01-06'
  r.coverage={year_preview:true,earlier_mail_pending:true}
  assert.deepEqual(mailYear(r).compare,{finished:11,before:8,now:9})
  r.profile.complete=false
  assert.equal(mailYear(r).compare,null)
  r.profile.complete=true
  delete r.coverage.earlier_mail_pending
  assert.equal(mailYear(r).compare,null)
})

test('Без сопоставимой истории, при неполном охвате или нулевой базе сравнения нет',()=>{
  for(const change of [{complete:false},{first_received:'2025-07-01'},{first_received:''}]){
    const r=fixture()
    Object.assign(r.profile,change)
    assert.equal(mailYear(r).compare,null)
  }
  const r=fixture()
  r.profile.months=r.profile.months.filter(m=>!m.month.startsWith('2025-'))
  assert.equal(mailYear(r).compare,null)
})

test('Годовой каталог согласуется с рейтингом и датой среза',()=>{
  const r=fixture()
  const activity=r.profile.yearActivity
  const service={title:'Сервис',count:3,category:'Музыка',first:'2026-01-01',last:r.asof}
  activity.services=[service]
  validate(r)
  assert.equal(assemble(r).yearDirectory,true)
  for(const patch of [{count:2},{first:'2025-12-01'},{title:'Чужой сервис'},{last:'2026-12-14'},{category:''}]){
    activity.services=[{...service,...patch}]
    assert.throws(()=>validate(r))
  }
  delete activity.services
  validate(r)
  assert.equal(assemble(r).yearDirectory,false)
})

test('Календарь проверяется по каждому месяцу, а рейтинг согласован с общим числом входящих',()=>{
  for(const damage of [
    a=>{a.year='2025'},a=>a.daily.pop(),a=>a.daily.push(0),a=>{a.daily[1]=-1},
    a=>{a.daily[0]--;a.daily[31]++},a=>{a.senders[0].name=' '},
    a=>{a.senders[0].count=2.5},a=>a.senders.push({name:'Другая площадка',count:18}),
    a=>a.senders.push({name:'  сервис ',count:2}),a=>{a.senders[0].count=0},
    a=>{a.senders=Array.from({length:6},(_,i)=>({name:String(i),count:1}))},
  ]){
    const r=fixture()
    damage(r.profile.yearActivity)
    assert.throws(()=>validate(r))
  }
  const r=fixture()
  r.profile.months.push({...r.profile.months.at(-1)})
  assert.throws(()=>validate(r))
})

test('Без входящих не рисуем календарь. Для отправленных писем остаётся рассказ о почте',()=>{
  const r=fixture()
  r.profile.months=[{month:'2026-11',received:0,sent:1}]
  r.profile.yearActivity={year:'2026',daily:Array(347).fill(0),senders:[]}
  const {mail,slides}=assemble(r)
  assert.equal(mail.sent,1)
  assert.ok(slides.includes('mail'))
  assert.ok(!slides.includes('days')&&!slides.includes('services'))
})

const operation=(id,amount,category,extra={})=>({id,amount,category,currency:'RUB',date:'2026-02-14',
  status:'confirmed',sources:[id],...extra})

test('Медицинский режим, будущие даты и записи без подтверждения не дают пустую открытку',()=>{
  for(const r of [
    null,blank(),{...fixture(),mode:'health'},
    {...blank(),operations:[operation('a',100,'Кино',{status:'pending'})]},
    {...blank(),operations:[operation('a',100,'Кино',{date:'2026-12-14'})]},
    {...blank(),events:[{id:'a',kind:'cinema',date:'2026-03-01',status:'cancelled'}]},
  ]){
    assert.equal(eligible(r),false)
    assert.equal(assemble(r),null)
  }
  const r={...blank(),operations:[operation('a',100,'Кино')]}
  assert.equal(assemble(r,{a:{mark:'hide'}}),null)
})

test('В обзоре без почтового профиля датированный билет ведёт к первому письму. Исключение последнего билета убирает обзор',()=>{
  const r=blank()
  r.sources={one:{date:'2025-12-30'}}
  r.events=[{id:'a',kind:'cinema',title:'Фильм',status:'planned',date:'2026-01-19',sources:['one']}]
  const {culture,memory,slides}=assemble(r)
  assert.ok(slides.includes('culture')&&!slides.includes('mail'))
  assert.equal(culture.items[0].source,'one')
  assert.equal(memory[0].days,20)
  assert.equal(assemble(r,{a:{mark:'gift'}}),null)
  r.sources={}
  assert.equal(assemble(r),null)
})

test('Чеки разных валют, возвраты и исправленные категории учитываются в своей группе',()=>{
  const r=blank()
  r.operations=[
    operation('pay',10000,'Книги'),
    operation('back',-2000,'Книги',{date:'2026-03-04',refund_of:'pay'}),
    operation('pending',-500,'Книги',{refund_of:'pay',status:'pending'}),
    operation('unconfirmed',100,'Книги',{status:'review'}),
    operation('foreign',500,'Обеды',{currency:'EUR'}),
    operation('unpriced',250,'Обеды',{currency:''}),
    operation('old',9000,'Билеты',{date:'2025-12-29'}),
    operation('late',-3500,'Билеты',{refund_of:'old'}),
    operation('future',6000,'Ужин',{date:'2026-12-14'}),
  ]
  const {money,slides}=assemble(r,{pay:{category:'Лекции'}})
  assert.ok(slides.includes('money')&&!slides.includes('mail'))
  assert.equal(money.length,2)
  const [rub,eur]=money
  assert.equal(rub.code,'RUB')
  assert.equal(rub.net,4500)
  assert.equal(rub.base,8000)
  assert.deepEqual(rub.chart,[{name:'Лекции',value:8000}])
  assert.equal(rub.items.length,3)
  assert.equal(eur.net,500)
  const refundOnly=assemble(r,{pay:{mark:'hide'}}).money.find(m=>m.code==='RUB')
  assert.equal(refundOnly.net,-3500)
  assert.equal(refundOnly.base,0)
  assert.equal(refundOnly.chart.length,0)
  assert.equal(assemble(r,{old:{mark:'hide'}}).money[0].net,8000)
})

test('Короткая диаграмма не теряет остаток от малых категорий и не включает нулевые суммы',()=>{
  const r=blank()
  r.operations=[6,5,4,3,2,1,0].map((n,i)=>operation(String(i),n*100,'Категория '+i))
  const [rub]=assemble(r).money
  assert.equal(rub.net,2100)
  assert.equal(rub.groups.length,7)
  assert.equal(rub.chart.length,5)
  assert.equal(rub.chart.at(-1).value,300)
  assert.equal(rub.chart.reduce((n,x)=>n+x.value,0),rub.base)
})

test('Разобранные рассылки и подписки исчезают из финала, доступные остаются',()=>{
  const r=fixture()
  r.lists=[{id:'news',recent:5},{id:'daily',recent:2},{id:'old',recent:0}]
  r.subscriptions=[{id:'sub',status:'active'},{id:'maybe',status:'possible'},{id:'no',status:'cancelled'}]
  const edits={news:{mark:'keep'},sub:{mark:'done'}}
  assert.deepEqual(assemble(r,edits).actions,{messages:2,streams:1,subscriptions:1})
  edits.maybe={mark:'keep'}
  edits.daily={mark:'done'}
  assert.ok(!assemble(r,edits).slides.includes('next'))
})
