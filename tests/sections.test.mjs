import test from 'node:test'
import assert from 'node:assert/strict'
import {sectionView} from '../mail_lens/static/sections.mjs'

const asof='2026-09-10'
const base={mode:'general',asof}
const html=(name,patch={},edits={},options={})=>sectionView({name,report:{...base,...patch},edits,...options})
const text=s=>s.replace(/<[^>]+>/g,' ').replace(/\s+/g,' ').trim()
const top=s=>text(s.replace(/<details\b[\s\S]*?<\/details>/g,''))
const event={id:'a',kind:'cinema',date:'2026-09-01',city:'Москва',title:'Однажды',status:'planned'}
const ticket={id:'b',kind:'train',origin:'Тверь',city:'Москва',date:'2026-09-01',title:'Поезд',status:'planned'}
const payment={id:'p',amount:500000,currency:'RUB',date:'2026-08-03',event_date:'2026-09-01',status:'confirmed',category:'Кино',event:'a'}
const refund={...payment,id:'r',amount:-60000,refund_of:'p',date:'2026-09-07'}
const plan={id:'s',title:'Медиа',status:'active',amount:44900,currency:'RUB',next_date:'2026-09-15',cancel_by:'2026-09-13'}

test('Секция с пустой выборкой не показывает выдуманные суммы и личные события',()=>{
  for(const name of ['life','film','money','subscriptions','lists','health']){
    const result=html(name)
    assert.ok(text(result).length>20)
    assert.doesNotMatch(result,/NaN|undefined|Invalid Date|₽|Казань|Демонстрация/)
    assert.match(result,/<button/)
  }
})

test('У досуга отдельно учитываются подарки, отмены и реальные посещения',()=>{
  const events=[event,{...event,id:'b',title:'Отмена',status:'cancelled'},{...event,id:'c',title:'Подарок'}]
  const result=text(html('film',{events},{a:{mark:'visited'},c:{mark:'gift'}}))
  assert.match(result,/Однажды/)
  assert.match(result,/посещений — 1/)
  assert.doesNotMatch(result,/Отмена|Подарок/)
})

test('Последняя поездка выбирается по дате маршрута, будущая бронь показывается отдельно',()=>{
  const events=[ticket,{...ticket,id:'f',date:'2026-11-03',city:'Сочи'}]
  const trips=events.map(e=>({city:e.city,date:e.date,events:[e.id]}))
  const result=html('life',{events,trips})
  assert.match(text(result),/Москва.*Сочи/)
  assert.match(text(result),/Тверь/)
  assert.doesNotMatch(text(html('life',{events,trips},{b:{mark:'gift'}})),/Москва/)
})

test('Правка категории и скрытие покупки одновременно влияют на сумму возврата',()=>{
  const operations=[payment,refund,{...payment,id:'usd',currency:'USD',amount:30000}]
  const result=text(html('money',{operations},{p:{category:'Досуг'}},{currency:'RUB'}))
  assert.match(result,/4 400 ₽/)
  assert.match(result,/Досуг/)
  assert.doesNotMatch(result,/\$/)
  assert.doesNotMatch(html('money',{operations},{p:{mark:'hide'}},{currency:'RUB'}),/₽/)
})

test('По умолчанию ни один месяц расходов не раскрыт, переключение по датам меняет максимум',()=>{
  const operations=[payment,refund,{...payment,amount:900000,id:'q',status:'pending'}]
  const eventBasis=html('money',{operations})
  const cashBasis=html('money',{operations},{},{basis:'payment'})
  assert.doesNotMatch(eventBasis,/<details[^>]*\bopen\b/)
  assert.match(text(eventBasis),/сентябрь.*4 400 ₽/)
  assert.match(text(cashBasis),/август.*5 000 ₽/)
  assert.doesNotMatch(text(cashBasis),/9 000 ₽/)
})

test('В прогноз продлений входят только подтверждённые будущие списания за ближайшие 30 дней',()=>{
  const subscriptions=[plan,{...plan,id:'c',status:'cancelled',amount:50000},
    {...plan,id:'e',next_estimated:true,amount:70000},{...plan,id:'later',next_date:'2026-10-10',amount:90000}]
  const result=html('subscriptions',{subscriptions})
  assert.match(text(result),/^Ближайшие 30 дней 449 ₽/)
  assert.match(result,/data-act="calendar" data-val="s"/)
  assert.match(result,/aria-label="15 сентября 2026 — 449 ₽"/)
})

test('Реклама не выдаётся за всё содержимое адреса, счётчик охватывает только свежие выпуски',()=>{
  const lists=[{id:'a',title:'news@example.org',kind:'Акции',count:10,recent:3,previous:1,protected:2,last:asof},
    {id:'b',title:'hidden@example.org',kind:'Акции',count:12,recent:0,previous:1,last:'2026-04-04'}]
  const result=html('lists',{lists})
  assert.match(text(result),/^От рассылок за 90 дней 3 письма/)
  assert.match(result,/служебные письма/)
  assert.doesNotMatch(top(result),/@example.org/)
  assert.doesNotMatch(result,/hidden@example.org/)
})

test('Здоровье закрыто в обычном режиме, вывод скрывает темы и чужие документы',()=>{
  const documents=[{id:'a',title:'Заключение',date:'2026-09-08',received:asof,sources:['doc']},
    {id:'b',title:'Чужой результат',date:asof,received:asof}]
  const sources={doc:{date:asof,subject:'Тема личного письма',domain:'example.org'}}
  assert.doesNotMatch(html('health',{documents}),/Заключение/)
  const result=html('health',{mode:'health',documents,sources},{a:{mark:'doctor'},b:{mark:'other'}})
  assert.doesNotMatch(result,/Чужой результат|Тема личного письма/)
  assert.match(result,/Заключение/)
  assert.match(result,/data-act="doctor"/)
  assert.equal(html('film',{mode:'health',events:[event]}),'')
})

test('Письмо с разметкой остаётся текстом даже в подписи и атрибуте',()=>{
  const fragment='"><iframe src=https://example.org></iframe>'
  const sources={x:{domain:fragment,date:asof,subject:fragment}}
  const result=html('film',{events:[{...event,id:fragment,title:fragment,city:fragment,sources:['x']}],sources})
  assert.doesNotMatch(result,/<iframe|<script|\sstyle="/)
  assert.match(result,/&lt;iframe/)
})
test('Сравнение кварталов доступно при полном охвате, выпуски одного сервиса суммируются',()=>{
  const lists=[{id:'a',title:'Город',kind:'Акции',count:10,recent:3,previous:1,last:asof},
    {id:'b',title:'Город',kind:'Дайджест',count:12,recent:4,previous:1,last:asof}]
  const profile={first_received:'2025-01-02',complete:true}
  const result=text(html('lists',{lists,profile}))
  assert.match(result,/Город 7 писем/)
  assert.match(result,/5 писем больше/)
  assert.doesNotMatch(text(html('lists',{lists,profile:{...profile,complete:false}})),/5 писем больше/)
})

test('У цены подписки прогноз условен и сравним только при ежемесячном цикле',()=>{
  const subscription={...plan,previous_amount:39900,cycle:'month'}
  assert.match(text(html('subscriptions',{subscriptions:[subscription]})),/разница составит 600 ₽/)
  assert.doesNotMatch(text(html('subscriptions',{subscriptions:[{...subscription,cycle:'year'}]})),/разница составит/)
})

test('Без точной даты показываем письмо, сохраняя различие между билетом и визитом',()=>{
  const uncertain={...event,date:'',status:'review',sources:['one']}
  const letter={date:'2026-09-07',subject:'Ваши билеты на «Вечер»',domain:'venue.example'}
  const values={events:[uncertain],sources:{one:letter}}
  const result=text(html('film',values))
  assert.match(result,/Вечер/)
  assert.match(result,/дат[ауы] письма/)
  assert.doesNotMatch(result,/посещений — 1|Последний билет/)
  assert.doesNotMatch(text(html('film',values,{a:{mark:'gift'}})),/Вечер/)
  letter.subject='Купите билеты со скидкой'
  assert.doesNotMatch(text(html('film',values)),/Купите/)
})

test('Одинаковые покупки двух пассажиров видны отдельно, вторую можно исключить',()=>{
  const trips=[{shared_route:true,events:['e1','e2']}]
  const operations=[{...payment,id:'p1',event:'e1'},{...payment,id:'p2',event:'e2'}]
  const data={trips,operations}
  assert.match(text(html('money',data)),/Похожие оплаты/)
  assert.doesNotMatch(text(html('money',data,{p2:{mark:'hide'}})),/Похожие оплаты/)
})
