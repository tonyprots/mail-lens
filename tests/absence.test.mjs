import test from 'node:test'
import assert from 'node:assert/strict'
import {overview} from '../mail_lens/static/dashboard.mjs'
import {sectionsFor,transportTitle,highlights,directory,listsPage,rhythms} from '../mail_lens/static/hub.mjs'
import {journeys} from '../mail_lens/static/journeys.mjs'
import {shows} from '../mail_lens/static/shows.mjs'
import {billing} from '../mail_lens/static/billing.mjs'
import {assemble} from '../mail_lens/static/annual.mjs'

const date='2025-03-16'
const base={mode:'general',asof:'2026-03-17',sources:{s:{date}},events:[],trips:[],lists:[],subscriptions:[],operations:[]}
const op={id:'a',title:'Книга',category:'Книги',status:'confirmed',date,currency:'RUB',amount:12300,sources:['s']}
const list={id:'n',title:'Новости',recent:0,unread:0,last:date,sources:['s']}
const sent={years:[{year:'2025',received:0,sent:4}],months:[{month:'2025-03',received:0,sent:4}],received:0,sent:4,last_sent:date}
const subscription={id:'p',title:'Подписка',history_only:true,status:'active',sources:['s']}
const rental={source:'s',mode:'rental',provider:'Прокат',date,minutes:20,meters:1100}
const taxi={source:'s',provider:'Такси',date,minutes:13,meters:450}
const trip={id:'train',kind:'train',title:'Поезд',date,status:'planned',sources:['s']}
const event={...trip,id:'e',title:'Фильм',kind:'cinema',ticket:true}

test('Пустой ящик не рисует фиктивную статистику и пустые действия. В файле нет ссылки на подключение',()=>{
  for(const profile of [undefined,{received:0,sent:0,months:[],years:[],totals:{incoming:0,outgoing:0}}]){
    const r={...base,profile}
    assert.deepEqual([...sectionsFor(r)],['year'])
    assert.equal(highlights(r,{}),'')
    assert.match(overview(r),/Собрать новый обзор/)
    const html=overview(r,{}, {},true)
    assert.match(html,/Писем пока нет/)
    assert.doesNotMatch(html,/data-go|db-counters|wr-invite|hx-first|db-bars|hx-pair|hx-action|undefined|NaN|>0</)
  }
})

test('В ящике только с исходящими видны отправленные письма и нет пустых переключателей',()=>{
  const html=overview({...base,profile:sent})
  assert.match(html,/Отправлено писем/)
  assert.match(html,/db-out/)
  assert.match(html,/Отправлено 4/)
  assert.doesNotMatch(html,/Получено|data-act="flow"|hx-leaders|hx-heat|Нет данных<\/strong>|NaN/)
})

test('Если в выбранном году есть только одно направление, график переключается на него',()=>{
  const profile={...sent,received:1,years:[...sent.years,{year:'2026',received:1,sent:0}],
    months:[...sent.months,{month:'2026-01',received:1,sent:0}]}
  const r={...base,profile}
  assert.match(overview(r),/data-act="flow"/)
  const outgoing=overview(r,{}, {year:'2025',flow:'received'})
  assert.match(outgoing,/db-out/)
  assert.doesNotMatch(outgoing,/Получено 0|data-act="flow"/)
  const incoming=overview(r,{}, {year:'2026',flow:'sent'})
  assert.doesNotMatch(incoming,/db-out|Отправлено 0|data-act="flow"/)
  assert.match(incoming,/Получено 1/)
})

test('По старым рассылкам и подпискам видны архивы, без пустых месячных виджетов',()=>{
  const r={...base,lists:[list],subscriptions:[subscription]}
  assert.deepEqual([...sectionsFor(r)],['year','lists','subscriptions'])
  const html=overview(r)
  assert.match(html,/История рассылок/)
  assert.match(html,/История подписок/)
  assert.doesNotMatch(html,/Ближайшие списания|за 30 дней|Карта поездок|data-go="money"|wr-invite/)
  const archive=listsPage(r,{}, {scope:'unread'})
  assert.match(archive,/Новости/)
  assert.doesNotMatch(archive,/hx-listhead|непрочитан|<figure|0 писем|нет\.<\/p>/)
  assert.doesNotMatch(listsPage({...r,lists:[{...list,recent:2}]},{}),/<figure|непрочитанных 0/)
  assert.doesNotMatch(billing(r,{}, {view:'subscriptions'}),/Календарь списаний|ближайшие 30/i)
})

test('Список сервисов работает без рассылок и недавних отправителей. Ритм скрывает пустые графики отдельно',()=>{
  const service={title:'Клуб',count:3,category:'Музыка',last:date,recent:0}
  const profile={services:[service],received:3,active_days:2,recent:0,weekdays:[1,0,0,2,0,0,0],last90:Array(90).fill(0)}
  const r={...base,profile}
  assert.deepEqual([...sectionsFor(r)],['year','services'])
  const html=overview(r,{}, {recent:true})
  assert.match(html,/Клуб/)
  assert.match(html,/hx-week/)
  assert.doesNotMatch(html,/hx-heat|sender-period|От этих отправителей|NaN/)
  assert.doesNotMatch(directory(profile,{field:'recent'},false),/data-go="lists"|За 90 дней|С подтверждениями/)
  assert.equal(rhythms({...profile,weekdays:[]},r.asof),'')
  const yearly={yearActivity:{year:'2026',services:[service]}}
  assert.match(directory(yearly,{},false),/annual-sender/)
})

test('Карта и пустые счётчики не появляются для билета без городов. Билеты на события не становятся поездками',()=>{
  const r={...base,events:[trip],trips:[{events:['train']}]}
  assert.deepEqual([...sectionsFor(r)],['year','life'])
  const html=journeys(r)
  assert.match(html,/Поезд/)
  assert.doesNotMatch(html,/jr-atlas|jr-geography|jr-destinations|Ночи в отелях|GeoNames|Страны/)
  assert.deepEqual([...sectionsFor(r,{train:{mark:'gift'}})],['year'])
  const ticket={...base,events:[event]}
  assert.deepEqual([...sectionsFor(ticket)],['year','film'])
  assert.match(highlights(ticket,{}),/Фильм/)
  assert.ok(sectionsFor(ticket,{e:{mark:'gift'}}).has('film'))
  assert.match(shows(ticket,{e:{mark:'gift'}}),/Вернуть в афишу/)
  assert.deepEqual([...sectionsFor({...ticket,events:[{...event,status:'cancelled'}]})],['year'])
})

test('Суммы без подтверждения скрыты, один возврат не выдумывает покупки',()=>{
  for(const operations of [[{...op,amount:0}],[{...op,status:'review'}],[{...op,currency:''}]]){
    const r={...base,operations}
    assert.ok(!sectionsFor(r).has('money'))
    assert.doesNotMatch(highlights(r,{}),/data-go="money"|hx-money/)
  }
  const r={...base,operations:[{...op,amount:-12300}]}
  assert.ok(sectionsFor(r).has('money'))
  assert.doesNotMatch(billing(r),/Покупки · 0|NaN/)
  assert.match(billing(r),/Вернулось/)
})

test('Смешанная карточка не складывает километры или минуты проката с такси',()=>{
  const r={...base,cityRides:[rental],taxiRides:[taxi]}
  assert.deepEqual([...sectionsFor(r)],['year','taxi'])
  const html=highlights(r,{})
  assert.match(html,/По городу за 2025 год/)
  assert.match(html,/1 поездка на такси · 1 аренда/)
  assert.doesNotMatch(html,/2 поездки|км|мин/)
  assert.equal(transportTitle({...base,taxiRides:[taxi]}),'Такси')
  assert.equal(transportTitle({...base,cityRides:[{...rental,date:'2027-01-01'}]}),'Такси')
  const unknown={...base,cityRides:[{...rental,date:'2026-01-01'}]}
  assert.deepEqual(assemble(unknown).slides,['cover','city','stamp','project'])
})

test('Один факт не порождает пустой график, фильтр или раздел поездок',()=>{
  const single={...base,profile:{...sent,sent:1,months:[{month:'2025-03',sent:1}],years:[{year:'2025',sent:1}]}}
  assert.doesNotMatch(overview(single),/db-bars|db-pager|db-last/)
  assert.ok(!sectionsFor({...base,travelHints:[{year:'2025',count:3}]}).has('life'))
  const onlyReturn={...base,operations:[{...op,amount:-12300}]}
  assert.doesNotMatch(billing(onlyReturn),/Расходы по месяцам|bl-plot/)
  assert.match(highlights(onlyReturn,{}),/Возвраты за 2025/)
  const past={...base,subscriptions:[{...subscription,status:'cancelled'}]}
  const html=billing(past,{},{view:'subscriptions'})
  assert.doesNotMatch(html,/plan-scope|plan-search|Календарь списаний/)
  assert.match(html,/Отменённые подписки/)
})
