import assert from 'node:assert/strict'
import test from 'node:test'
import {activity,taxiPage,ordersPage,hasOrders,shopYears,shopSpending} from '../mail_lens/static/everyday.mjs'
import {highlights} from '../mail_lens/static/hub.mjs'
import {assemble} from '../mail_lens/static/annual.mjs'
import {newStory,wrapped,information,stampOptions} from '../mail_lens/static/wrapped.mjs'
import {selectedFacts,postcard} from '../mail_lens/static/stamp.mjs'
import {billing} from '../mail_lens/static/billing.mjs'
import {logo} from '../mail_lens/static/brands.mjs'

const empty={mode:'general',events:[],trips:[],lists:[],subscriptions:[],asof:'2026-12-13',sources:{},operations:[]}
const taxi={source:'a',date:'2026-01-03',type:'Эконом',amount:25000,currency:'RUB',hour:0,minutes:20,meters:1100}
const rides=[taxi,{...taxi,source:'b',type:'Комфорт',hour:20,amount:30000},
  {...taxi,source:'c',date:'2026-02-02',type:'',hour:null,amount:0,minutes:0,meters:0,currency:''},
  {...taxi,source:'d',date:'2026-12-14'},{...taxi,source:'e',date:'2025-11-02'}]
const shops=[{year:'2026',title:'Ozon',count:0,receipts:5},{year:'2026',title:'Яндекс Маркет',count:2,receipts:2}]
const r={...empty,taxiRides:rides,marketOrders:shops}

test('Заказ, аванс, его зачёт и цена при оформлении дают разные показатели',()=>{
  const date='2026-03-10'
  const row=(title,status,id,amount)=>({title,status,sources:[id],amount,date,currency:amount?'RUB':'',
    kind:status==='paid'||status==='ordered'?'order':'receipt'})
  const shopRecords=[row('А','paid','a',13600),row('Б','advance','b',29700),row('Б','settled','c',null),
    {...row('В','ordered','d',null),checkoutRUB:35100},row('В','receipt','e',88400),row('А','receipt','f',13600)]
  const operations=shopRecords.slice(0,-1).filter(o=>o.amount).map(o=>({...o,id:o.sources[0],status:'confirmed'}))
  operations[2].status='review'
  operations[0].sources=['a','f']
  operations.push({...operations[0]},{...operations[1],id:'settled',sources:['c']})
  const data={...empty,shopRecords,operations}
  const stats=shopSpending(data)
  assert.equal(stats.total,43300)
  assert.deepEqual(stats.groups,[{title:'Б',count:1,amount:29700,advance:29700,refund:0},
    {title:'А',count:1,amount:13600,advance:0,refund:0}])
  assert.deepEqual(stats.largest,{title:'Б',amount:29700,advance:true})
  assert.deepEqual(stats.checkout,{title:'В',amount:35100})
  assert.deepEqual(shopSpending(data,'2026',{},'Б').largest,stats.largest)
  assert.equal(shopSpending(data,'2026',{a:{mark:'hide'}}).total,29700)
  assert.equal(shopSpending(data,'2025').checkout,null)
  assert.equal(shopSpending(empty).largest,null)
})

test('Крупнейшая оплата на слайде учитывает аванс, но не зачёт и не сумму корзины',()=>{
  const date='2026-03-10'
  const shopRecords=['advance','settled','receipt'].map((status,i)=>({
    kind:'receipt',status,title:i===2?'Лента':'Яндекс Маркет',date,sources:[String(i)],
    currency:i===1?'':'RUB',amount:[300040,null,98500][i]
  }))
  const operations=shopRecords.map((s,i)=>({...s,id:String(i),status:'confirmed',amount:s.amount||300040,currency:'RUB'}))
  const marketOrders=[...shops,{title:'Магазин без чека',year:'2026',count:1}]
  const deck=assemble({...empty,shopRecords,operations,marketOrders})
  const state={...newStory(),id:'shopping'}
  const html=wrapped(deck,state)
  assert.match(html,/Крупнейшая оплата/)
  assert.match(html,/3\s000,40\s₽<\/strong><span>Яндекс Маркет · предоплата/)
  assert.match(html,/По числу заказов[\s\S]*По сумме оплат/)
  assert.match(information(deck,state),/Без суммы в рублях — Магазин без чека/)
  assert.doesNotMatch(html+information(deck,state),/с учётом возвратов/i)
  assert.equal(deck.everyday.spending.total,398540)
  const onlyReceipts=assemble({...empty,shopRecords,operations})
  assert.ok(onlyReceipts.slides.includes('shopping'))
  assert.match(wrapped(onlyReceipts,state),/По чекам · 2\sмагазина/)
  assert.doesNotMatch(wrapped(onlyReceipts,state),/0\sзаказов|По числу заказов/)
  assert.doesNotMatch(information(onlyReceipts,state),/По заказам/)
  assert.equal(assemble({...empty,shopRecords,operations:[]}),null)
})

test('Состав крупнейшего платежа берётся только из связанных чеков и безопасного словаря',()=>{
  const date='2026-03-10'
  const receipt={title:'Магазин',date,sources:['abc'],kind:'receipt',status:'advance',currency:'RUB',amount:90000,summary:'Ноутбук'}
  const payment={...receipt,id:'test',status:'confirmed',sources:['abc','second']}
  const other={...receipt,summary:'Книги',sources:['other']}
  const story={...newStory(),id:'shopping'}
  const deck=assemble({...empty,shopRecords:[other,receipt],operations:[payment]})
  const html=wrapped(deck,story)
  assert.match(html,/900\s₽<\/strong><b>Ноутбук<\/b><span>Магазин · предоплата/)
  assert.doesNotMatch(html,/Книги|data-val="abc"/)
  assert.match(information(deck,story),/data-act="letter" data-val="abc"[^>]*>Открыть письмо об оплате/)
  for(const rows of [[receipt,{...other,sources:['second']}],[{...receipt,summary:'<PRIVATE>'}],[{...receipt,summary:''}]]){
    const mixed=assemble({...empty,shopRecords:rows,operations:[payment]})
    assert.deepEqual(mixed.everyday.spending.detail.goods,[])
    assert.doesNotMatch(wrapped(mixed,story)+information(mixed,story),/Ноутбук|Книги|PRIVATE/)
  }
})

test('Возврат относится к исходному платежу и учитывается на собственную дату',()=>{
  const payment={date:'2025-12-20',amount:12100,currency:'RUB',sources:['a']}
  const shopRecords=[{...payment,title:'А',kind:'receipt',status:'receipt'}]
  const op={...payment,id:'x',status:'confirmed'}
  const refund={...op,id:'y',sources:['b'],amount:-5400,refund_of:'x',date:'2026-01-02'}
  const data={...empty,shopRecords,operations:[refund,op]}
  assert.deepEqual(shopSpending(data).groups,[{title:'А',count:1,amount:-5400,advance:0,refund:5400}])
  assert.equal(shopSpending(data,'2025').total,12100)
  assert.equal(shopSpending(data,'2025').largest,null)
  assert.equal(shopSpending(data,'2026',{x:{mark:'hide'}}).total,0)
  assert.equal(shopSpending({...data,asof:'2026-01-01'}).total,0)
})

test('Цена крупного заказа видна рядом с меньшей оплатой и не увеличивает расходы',()=>{
  const date='2026-03-26'
  const quote={date,title:'Мир Кубиков',sources:['g'],kind:'order',status:'ordered',amount:null,currency:'',checkoutRUB:3141590}
  const receipt={date,title:'Лента',sources:['r'],kind:'receipt',status:'receipt',amount:94100,currency:'RUB',summary:'Ноутбук'}
  const operations=[{...receipt,id:'r',status:'confirmed'},{...quote,id:'g',amount:3141590,currency:'RUB',status:'pending'}]
  const marketOrders=[{title:quote.title,count:1,year:'2026'}]
  const deck=assemble({...empty,shopRecords:[quote,receipt],operations,marketOrders})
  const story={...newStory(),id:'shopping'}
  const html=wrapped(deck,story)
  assert.match(html,/Цена при оформлении[\s\S]*31\s415,90\s₽[\s\S]*Мир Кубиков · оплата не подтверждена/)
  assert.doesNotMatch(html,/Ноутбук/)
  assert.match(html,/Крупнейшая оплата[^<]*941\s₽[^<]*Лента/)
  assert.doesNotMatch(information(deck,story),/Без суммы в рублях — Мир Кубиков/)
  assert.equal(deck.everyday.spending.total,94100)
  assert.equal(deck.everyday.spending.largest.title,'Лента')
})

test('Возврат по чеку не становится отрицательной оплатой в истории покупок',()=>{
  const date='2026-04-15'
  const shopRecords=[['Лавка',45000],['Книги',-8200],['Лавка',-3000],['Чай',1800],['Чай',-1800]]
    .map(([title,amount],i)=>({date,title,amount,currency:'RUB',sources:[String(i)],
      kind:amount>0?'receipt':'return',status:amount>0?'receipt':'refund'}))
  const operations=shopRecords.map((o,i)=>({...o,id:String(i),status:'confirmed'}))
  const deck=assemble({...empty,shopRecords,operations})
  const story={...newStory(),id:'shopping'}
  const html=wrapped(deck,story)
  assert.doesNotMatch(html,/Книги|Чай|По сумме оплат/)
  assert.match(html,/Расходы за вычетом возвратов[\s\S]*Лавка[\s\S]*420\s₽/)
  assert.match(html,/По чекам · 1\sмагазин/)
  const info=information(deck,story)
  assert.match(info,/Оплаты[\s\S]*Лавка[\s\S]*450\s₽/)
  assert.match(info,/Возвраты[\s\S]*Книги[\s\S]*82\s₽/)
  assert.equal(deck.everyday.spending.total,33800)
  const onlyReturn=assemble({...empty,marketOrders:shops,shopRecords,operations:[operations[1]]})
  assert.doesNotMatch(wrapped(onlyReturn,story),/Книги|По сумме оплат|wr-paid/)
  assert.match(information(onlyReturn,story),/Возвраты[\s\S]*Книги/)
})

test('У Ozon только подтверждённая сумма по чеку попадает в покупки',()=>{
  const date='2026-03-10'
  const ozonOrders=[{date,sources:['a','b','c'],updates:[{source:'notice',date,status:'accepted'}]}]
  const operations=['a','b','c','notice'].map(id=>({date,id,status:'confirmed',sources:[id],amount:200,
    category:id==='b'?'Подписки':'Покупки',currency:id==='c'?'KZT':'RUB'}))
  const result=shopSpending({...empty,ozonOrders,operations})
  assert.equal(result.total,200)
  assert.equal(result.missing,1)
  assert.deepEqual(result.largest,{title:'Ozon',amount:200})
  assert.equal(shopSpending({...empty,ozonOrders}).largest,null)
  const subscriptions=[{sources:['a']}]
  assert.equal(shopSpending({...empty,ozonOrders,operations,subscriptions}).total,0)
})

test('Одинаковые суммы в разных магазинах не доказывают связь с конкретным чеком',()=>{
  const receipt={date:'2026-03-05',amount:35500,currency:'RUB',kind:'receipt',status:'receipt'}
  const shopRecords=['А','Б'].map((title,i)=>({...receipt,title,sources:[String(i)]}))
  const payment={...receipt,id:'x',status:'confirmed',sources:['0','1']}
  const data={...empty,shopRecords,operations:[payment]}
  assert.equal(shopSpending(data).largest,null)
  assert.equal(shopSpending(data,'2026',{},'А').total,0)
  const changed={...payment,sources:['0'],currency:'USD'}
  assert.equal(shopSpending({...data,operations:[changed]}).total,0)
})

test('Суммы и расстояние ограничены известными поездками, месяц меняет только такси',()=>{
  const a=activity(r)
  assert.deepEqual(a.months,[2,1,0,0,0,0,0,0,0,0,0,0])
  assert.equal(a.days,2)
  assert.equal(a.distance,2.2)
  assert.equal(a.minutes,40)
  assert.equal(a.priced.length,2)
  assert.equal(a.spent,55000)
  assert.deepEqual(a.hours,[1,0,0,1])
  assert.equal(a.orderCount,2)
  const feb=activity(r,'2026','2')
  assert.equal(feb.spent,0)
  assert.equal(feb.days,1)
  assert.equal(feb.orderCount,2)
  const out=taxiPage(r,{year:'2026',month:'2'})
  assert.match(out,/<h1>Такси<\/h1>/)
  assert.doesNotMatch(out,/Яндекс Маркет|Ozon|в среднем|заказа|0 ₽/)
  const orders=ordersPage(r)
  assert.match(orders,/<h1>Заказы<\/h1>/)
  assert.match(orders,/2\sзаказа/)
  assert.doesNotMatch(orders,/Ozon|Яндекс Go|cab-month|5\sзаказов/)
  assert.equal(activity(empty),null)
})

test('У отчётов есть переходы к письмам и фильтры, выбор тарифа не меняет статистику месяца',()=>{
  const out=taxiPage(r,{month:'1',tariff:'Комфорт'})
  assert.match(out,/275 ₽ в среднем/)
  assert.match(out,/data-act="letter" data-val="b"/)
  assert.doesNotMatch(out,/data-act="letter" data-val="a"/)
  assert.equal((out.match(/class="ev-ride"/g)||[]).length,1)
  assert.ok(!out.includes('https:'))
  assert.match(taxiPage({...r,taxiRides:[{...taxi,type:'<x>'}]}),/&lt;x&gt;/)
})

test('Карточки обзора независимы, у каждой свой год и свой переход',()=>{
  const earlier={...shops[1],year:'2024',title:'Wildberries'}
  const oldTaxi={...taxi,date:'2025-03-19'}
  const data={...empty,marketOrders:[earlier,...shops],taxiRides:[oldTaxi]}
  const summary=highlights(data,{})
  assert.match(summary,/data-go="taxi"[^>]*>[^]*?Такси за 2025 год[^]*?1\sпоездка/)
  assert.match(summary,/data-go="orders"[^>]*>[^]*?Заказы за 2026 год[^]*?2\sзаказа/)
  assert.doesNotMatch(summary,/data-go="everyday"|Wildberries|Ozon/)
  assert.match(taxiPage(data),/2025/)
  assert.doesNotMatch(taxiPage(data),/2024|2026|shop-year/)
  assert.match(ordersPage(data),/Яндекс Маркет/)
  assert.match(ordersPage(data,{year:'2024'}),/Wildberries/)
  assert.doesNotMatch(ordersPage(data,{year:'2024'}),/Яндекс Маркет|cab-year/)
  const reversed=highlights({...empty,taxiRides:rides,marketOrders:[earlier,shops[0]]},{})
  assert.match(reversed,/Такси за 2026 год/)
  assert.match(reversed,/Заказы за 2024 год/)
  const future={...empty,asof:'2027-06-05',taxiRides:[taxi,{...taxi,date:'2027-01-05'}],
    marketOrders:[shops[1],{...earlier,year:'2027'}]}
  assert.match(highlights(future,{}),/Такси за 2027 год/)
  assert.match(highlights(future,{}),/Заказы за 2027 год/)
  assert.match(ordersPage(future),/Wildberries/)
  assert.match(taxiPage(future),/data-act="cab-year" data-val="2027" aria-pressed="true"/)
})

test('Обзор не предлагает пустую страницу или поездку после даты среза',()=>{
  for(const [fields,taxiLink,orderLink] of [
    [{},false,false],
    [{marketOrders:[],taxiRides:[],shopRecords:[]},false,false],
    [{marketOrders:[shops[0]],taxiRides:[rides[3]]},false,false],
    [{marketOrders:shops},false,true],
    [{taxiRides:rides},true,false],
    [{taxiRides:rides,marketOrders:shops},true,true],
  ]){
    const data={...empty,...fields}
    const html=highlights(data,{})
    assert.equal(html.includes('data-go="taxi"'),taxiLink)
    assert.equal(html.includes('data-go="orders"'),orderLink)
    assert.equal(hasOrders(data),orderLink)
    assert.doesNotMatch(html,/undefined|NaN|<div class="hx-pair"><\/div>/)
    assert.equal((html.match(/class="hx-action"/g)||[]).length,Number(taxiLink)+Number(orderLink))
  }
})

test('Продажи и чеки открывают историю магазина и не увеличивают число заказов',()=>{
  const record={title:'Авито',date:'2025-02-02',kind:'sale',amount:12000,currency:'RUB',
    category:'Покупки',status:'sale',sources:['a']}
  const data={...empty,shopRecords:[record],sources:{a:{date:record.date}}}
  assert.deepEqual(shopYears(data),['2025'])
  assert.equal(hasOrders(data),true)
  assert.match(highlights(data,{}),/data-go="orders"[^>]*>[^]*?Заказы за 2025 год[^]*?1\sпродажа[^]*?Авито/)
  assert.match(ordersPage(data),/Авито/)
  const receipt={...record,kind:'receipt',status:'receipt',title:'ВинЛаб',date:'2026-03-19'}
  assert.match(highlights({...data,shopRecords:[receipt]},{}),/1\sчек<[^]*?ВинЛаб/)
  assert.doesNotMatch(highlights({...data,shopRecords:[{...receipt,date:'2027-01-01'}]},{}),/data-go="orders"/)
  const mix={...data,marketOrders:[{...shops[1],year:'2025'}]}
  assert.match(highlights(mix,{}),/2\sзаказа/)
  assert.doesNotMatch(highlights(mix,{}),/3\sзаказа/)
})

test('Для такси и магазинов отдельные истории. Пустые разделы пропускаются',()=>{
  const deck=assemble(r)
  assert.deepEqual(deck.slides,['cover','everyday','shopping','stamp','project'])
  assert.deepEqual(assemble({...empty,taxiRides:rides}).slides,['cover','everyday','stamp','project'])
  assert.deepEqual(assemble({...empty,marketOrders:shops}).slides,['cover','shopping','stamp','project'])
  const state={...newStory(),id:'everyday'}
  const cab=wrapped(deck,state)
  assert.match(cab,/data-act="wr-jump" data-val="taxi"/)
  assert.match(cab,/3 поездки в Яндекс Go/)
  assert.doesNotMatch(cab,/wr-hours|wr-fares/)
  assert.doesNotMatch(cab,/известн|2 из 3/i)
  assert.doesNotMatch(cab,/wr-shopping|Яндекс Маркет|Ozon/)
  assert.match(information(deck,state),/С длительностью/)
  assert.doesNotMatch(information(deck,state),/номером заказа/)
  state.id='shopping'
  const stores=wrapped(deck,state)
  assert.match(stores,/data-act="wr-shopping"/)
  assert.match(stores,/2\sзаказа на\sЯндекс\sМаркете/)
  assert.doesNotMatch(stores,/Ozon|уведомлен/i)
  assert.doesNotMatch(stores,/5 заказов|7 заказов|wr-hours|Яндекс Go/)
  assert.match(information(deck,state),/номером заказа/)
  assert.equal(deck.combined.net,0)
  assert.equal(assemble({...r,mode:'health'}),null)
})

test('В старой сводке одни уведомления не создают ни раздел, ни слайд',()=>{
  const months=[2,3,0,0,0,0,0,0,0,0,0,0]
  const sample={...empty,marketOrders:[{...shops[0],months},{...shops[1],count:0,receipts:0}]}
  assert.equal(activity(sample),null)
  assert.equal(assemble(sample),null)
  assert.equal(hasOrders(sample),false)
  assert.equal(taxiPage(sample),'')
  assert.equal(ordersPage(sample),'')
  assert.ok(!assemble({...sample,taxiRides:rides}).slides.includes('shopping'))
})

test('Письмо без подробностей подтверждает поездку, но не её длительность и расстояние',()=>{
  const taxiRides=Array.from({length:157},(_,i)=>({
    source:String(i),date:new Date(Date.UTC(2026,0,1+Math.floor(i/2))).toISOString().slice(0,10),
    minutes:i<5?23:0,meters:i<5?12000:0,
  }))
  const r={...empty,taxiRides},data=assemble(r),state={...newStory(),design:5}
  assert.match(taxiPage(r),/60 км.*Расстояние · 5 из 157.*1 ч 55 мин.*Время в пути · 5 из 157/)
  const slide=wrapped(data,{...state,id:'everyday'})
  assert.match(slide,/157 поездок/)
  assert.doesNotMatch(slide,/в пути|60 км/)
  assert.doesNotMatch(stampOptions(data,state),/data-print="(hours|distance)"/)
  for(const design of [1,2,5]){
    const themes={[design]:['rides','hours','distance']}
    const {facts}=selectedFacts(data,{themes},design)
    assert.deepEqual(facts.stats,{rides:157})
  }
  const {facts}=selectedFacts(data,state,5)
  assert.deepEqual(facts.stats,{rides:157,rideDays:79,ridePeak:2})
  for(const portrait of [true,false]){
    const svg=postcard(facts,portrait,5)
    assert.match(svg,/157<.*поездок на такси/s)
    assert.match(svg,/79<.*дней с поездками/s)
    assert.doesNotMatch(svg,/час в такси|км на такси/)
  }
})

test('Время и расстояние проверяются независимо даже при одном пропуске',()=>{
  const rows=Array.from({length:5},(_,i)=>({...taxi,minutes:23,meters:2000,source:String(i)}))
  const stats=patch=>{
    const data=assemble({...empty,taxiRides:[...rows.slice(1),{...rows[0],...patch}]})
    return selectedFacts(data,{themes:{5:['rides','hours','distance']}},5).facts.stats
  }
  assert.deepEqual(stats({minutes:0}),{rides:5,distance:10})
  assert.deepEqual(stats({meters:null}),{rides:5,hours:2})
  assert.deepEqual(stats({}),{rides:5,hours:2,distance:10})
})

test('Длительность объясняется числом отчётов. Для неполных выборок остаётся нейтральный заголовок',()=>{
  const taxiRides=Array.from({length:120},(_,i)=>({...taxi,source:'s'+i,minutes:70}))
  const show=items=>wrapped(assemble({...empty,taxiRides:items}),{...newStory(),id:'everyday'})
  assert.match(show(taxiRides),/Почти шесть суток в такси/)
  assert.match(show(taxiRides),/140 ч в пути/)
  assert.doesNotMatch(show([...taxiRides,{...taxi,minutes:0}]),/суток|140 ч/)
  assert.doesNotMatch(show(taxiRides.concat(taxiRides.map(t=>({...t,minutes:0})))),/суток/)
})

test('На слайде такси каждый график появляется только при доле данных выше 90 %',()=>{
  const state={...newStory(),id:'everyday'}
  for(const [hours,fares,showHours,showFares] of [
    [19,19,true,true],[19,18,true,false],[18,19,false,true],[18,18,false,false],[0,0,false,false]
  ]){
    const taxiRides=Array.from({length:20},(_,i)=>({...taxi,source:String(i),
      hour:i<hours?0:null,type:i<fares?'Эконом':''}))
    const data=assemble({...empty,taxiRides})
    const slide=wrapped(data,state)
    assert.equal(slide.includes('Ночь'),showHours)
    assert.equal(slide.includes('Эконом'),showFares)
    assert.doesNotMatch(slide,/известн|из 20|за 1 день/i)
    const info=information(data,state)
    assert.doesNotMatch(info,/С временем начала|С тарифом/)
    assert.equal(info.includes('Эконом'),showFares)
  }
})

test('В «Такси» порог графиков зависит от месяца, фильтр тарифа меняет только список',()=>{
  const taxiRides=Array.from({length:20},(_,i)=>({...taxi,source:String(i),
    date:i<10?'2026-01-03':'2026-02-02',hour:i===0?null:0,type:i===10?'':'Эконом'}))
  const report={...empty,taxiRides}
  const year=taxiPage(report)
  assert.match(year,/<h2>Тарифы<\/h2>[^]*?Эконом<\/span><b>19<\/b>/)
  assert.match(year,/<h2>Время начала поездок<\/h2>[^]*?Ночью[^]*?<b>19<\/b>/)
  assert.doesNotMatch(year,/С данными|19 из 20/)
  const jan=taxiPage(report,{month:'1'})
  assert.match(jan,/<h2>Тарифы<\/h2>/)
  assert.doesNotMatch(jan,/Время начала поездок|С данными/)
  const feb=taxiPage(report,{month:'2',tariff:'Эконом'})
  assert.match(feb,/Время начала поездок/)
  assert.doesNotMatch(feb,/<h2>Тарифы<\/h2>|С данными/)
  assert.match(feb,/Без тарифа · 1/)
  assert.doesNotMatch(taxiPage(r),/Время начала поездок|<h2>Тарифы<\/h2>|С данными/)
})

test('По датам получения писем нельзя судить о частоте поездок',()=>{
  const taxiRides=Array.from({length:34},(_,i)=>({source:String(i),
    date:new Date(Date.UTC(2026,0,1+i%30)).toISOString().slice(0,10)}))
  const sources=Object.fromEntries(taxiRides.map(t=>[t.source,{date:t.date,body:false}]))
  const deck=assemble({...empty,asof:'2026-01-31',sources,taxiRides})
  const slide=wrapped(deck,{...newStory(),id:'everyday'})
  assert.match(slide,/34\sотчёта о поездках/)
  assert.doesNotMatch(slide,/каждый день|за 30\sдней/)
})

test('На слайде три частых тарифа, в подробностях все распознанные',()=>{
  const taxiRides=['Эконом','Комфорт','Бизнес','Минивэн'].flatMap((type,i)=>
    Array.from({length:4-i},(_,j)=>({...taxi,source:i+'-'+j,type})))
  const d=assemble({...empty,taxiRides})
  const state={...newStory(),id:'everyday'}
  const html=wrapped(d,state)
  assert.match(html,/Частые тарифы/)
  assert.match(html,/Эконом[\s\S]+Комфорт[\s\S]+Бизнес/)
  assert.doesNotMatch(html,/Минивэн/)
  assert.match(information(d,state),/Минивэн/)
})

test('Афиша показывает первое и последнее события, а жанры считает по show_kind каждого заказа',()=>{
  const kinds=['Театр','Выставка','Театр','Концерт']
  const events=['Север','Графика','Сцена','Квартет'].map((title,i)=>({id:String(i),title,date:'2026-03-0'+(i+1),
    city:'Москва',venue:'Зал',status:'planned',ticket:true,kind:'culture',show_kind:kinds[i],
    ticket_count:i===1?2:0,sources:['s'+i]}))
  const sources=Object.fromEntries(events.map((e,i)=>['s'+i,{date:'2026-01-19'}]))
  const d=assemble({...empty,events:events.reverse(),sources})
  const state={...newStory(),id:'culture'}
  const html=wrapped(d,state)
  assert.equal((html.match(/class="wr-ticket"/g)||[]).length,2)
  assert.match(html.replace(/<[^>]+>/g,''),/Первое событие[\s\S]+Север[\s\S]+Последнее событие[\s\S]+Квартет/)
  assert.doesNotMatch(html,/<strong>Графика<\/strong>|<strong>Сцена<\/strong>/)
  assert.equal((html.match(/data-act="letter"/g)||[]).length,2)
  assert.match(html,/data-act="letter" data-val="s0"/)
  assert.match(html,/data-act="letter" data-val="s3"/)
  assert.match(html,/4 события · 3 жанра/)
  assert.equal((html.match(/data-act="wr-genre"/g)||[]).length,3)
  assert.match(html,/class="wr-wheel"/)
  assert.match(html,/stroke-dasharray="49 100"/)
  assert.equal((html.match(/stroke-dasharray="24 100"/g)||[]).length,2)
  assert.match(html,/data-act="wr-genre" data-val="Театр"/)
  assert.match(html,/data-act="wr-jump" data-val="film"/)
  assert.deepEqual(d.culture.categories.map(g=>[g.name,g.count]),[['Театр',2],['Выставка',1],['Концерт',1]])
  const explanation=information(d,state)
  assert.match(explanation,/как минимум 5 билетов/)
  assert.match(explanation,/Графика/)
  assert.match(explanation,/Сцена/)
})

test('Кольцо показывается для двух или трёх жанров, если известен весь состав',()=>{
  const state={...newStory(),id:'culture'}
  function chart(genres){
    const events=genres.map((show_kind,i)=>({id:String(i),title:'Афиша '+i,date:'2026-01-03',
      kind:'culture',ticket:true,status:'planned',show_kind,sources:['s']}))
    return wrapped(assemble({...empty,events,sources:{s:{date:'2026-01-01'}}}),state)
  }
  const pair=chart(['Форумы','Выставки'])
  assert.equal((pair.match(/stroke-dasharray="49 100"/g)||[]).length,2)
  assert.equal((pair.match(/class="wr-genre-key"/g)||[]).length,2)
  assert.doesNotMatch(chart(['Выставки','Выставки']),/wr-wheel|wr-ranks/)
  for(const groups of [['Театр','Форумы',''],['Театр','Выставки','Кино','Форумы'],[...Array(30).fill('Театр'),'Выставки']]){
    const html=chart(groups)
    assert.match(html,/wr-ranks/)
    assert.doesNotMatch(html,/wr-wheel/)
  }
})

test('Вместо жанра во множественном числе на билете показаны вид события и источник',()=>{
  const generic={kind:'culture',ticket:true,status:'planned',id:'a',specific:false,date:'2026-03-15',
    title:'Билет на Выставки',show_kind:'Выставки',provider:'Билетная касса',sources:['s']}
  const end={...generic,id:'b',date:'2026-06-03',title:'Концерты',show_kind:'Концерты',
    provider:'<Сервис>',venue:'Большой зал',sources:['t'],ticket_count:2}
  const sources={s:{date:'2026-03-01'},t:{date:'2026-04-04'}}
  for(const events of [[generic],[generic,end]]){
    const data=assemble({...empty,events,sources})
    const state={...newStory(),id:'culture'}
    const html=wrapped(data,state)
    assert.match(html,/<strong>Билет на выставку<\/strong>[\s\S]*Билетная касса/)
    assert.doesNotMatch(html,/<strong>(?:Билет на )?(?:Выставки|Концерты)<\/strong>|<Сервис>/)
    assert.match(information(data,state),/<strong>Билет на выставку<\/strong>/)
    if(events.length===2){
      assert.match(html,/<strong>Билеты на концерт<\/strong>[\s\S]*Большой зал/)
      assert.match(html,/data-val="Выставки"/)
    }
  }
})

test('Один билет без жанра не дублируется и не образует искусственную категорию',()=>{
  const event={id:'single',title:'Программа вечера',date:'2026-06-07',status:'planned',ticket:true,kind:'culture',sources:['s']}
  const d=assemble({...empty,events:[event],sources:{s:{date:'2026-05-04'}}})
  const html=wrapped(d,{...newStory(),id:'culture'})
  assert.equal((html.match(/class="wr-ticket"/g)||[]).length,1)
  assert.match(html,/Ваша афиша/)
  assert.doesNotMatch(html,/Первое событие|Последнее событие|wr-genre|Жанр не указан/)
})

test('Дата среза есть в объяснении, на слайде — число писем',()=>{
  const d=assemble({...empty,profile:{complete:true,months:[{month:'2026-04',received:32,sent:1}]}})
  const s={...newStory(),id:'mail'}
  assert.match(wrapped(d,s),/32 письма<br>получено/)
  assert.doesNotMatch(wrapped(d,s),/13 декабря/)
  assert.match(information(d,s),/13 декабря/)
})

test('Цена будущего продления ищется по сумме и названию и остаётся в истории',()=>{
  const plan={id:'a',title:'Mail Space',status:'possible',cycle:'year',history_only:true,renewal_amount:123400,
    renewal_currency:'RUB',access_until:'2026-01-01',sources:['s']}
  assert.match(logo(plan.title),/<svg/)
  for(const query of ['Мэйл','Mail.ru','1234','1 234']){
    const out=billing({...empty,subscriptions:[plan]},{},{view:'subscriptions',query})
    assert.match(out,/Доступ до/)
    assert.match(out,/списание не подтверждено/)
    assert.doesNotMatch(out,/Списание 1 |Ближайшие 30 дней/)
  }
})
