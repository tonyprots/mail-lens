import assert from 'node:assert/strict'
import test from 'node:test'
import {activity,taxiPage,ordersPage,hasOrders,shopRows} from '../mail_lens/static/everyday.mjs'

const empty={asof:'2026-12-13',sources:{},operations:[]}
const taxi={source:'a',date:'2026-01-03',type:'Эконом',amount:25000,currency:'RUB',hour:0,minutes:20,meters:1100}
const car={source:'c',mode:'car',provider:'Ситидрайв',date:'2026-04-04',amount:85000,currency:'RUB',minutes:65,meters:14000}
const rental=(mode,provider,source)=>({source,mode,provider,date:'2026-04-06',amount:0,currency:'',minutes:0,meters:0})
const letters=html=>[...html.matchAll(/data-act="letter" data-val="([^"]+)"/g)].map(m=>m[1]).sort()

test('Пустой раздел транспорта отсутствует, будущие поездки не создают новую вкладку',()=>{
  assert.equal(taxiPage(empty),'')
  assert.equal(taxiPage({...empty,cityRides:[],taxiRides:[]}), '')
  const future={...car,date:'2026-12-15'}
  assert.equal(taxiPage({...empty,cityRides:[future]}),'')
  const html=taxiPage({...empty,taxiRides:[taxi],cityRides:[future]})
  assert.match(html,/<h1>Такси<\/h1>/)
  assert.match(html,/Яндекс Go · 2026/)
  assert.match(html,/Эконом/)
  assert.deepEqual(letters(html),['a'])
  assert.doesNotMatch(html,/По городу|ev-rental|среднем|data-go="money"|ev-months|ev-line|ev-grid|ev-list/)
})

test('Один год с прокатом, другой только с такси, общий выбор периода без пустых секций',()=>{
  const r={...empty,cityRides:[{...car,date:'2025-11-30'}],taxiRides:[taxi]}
  const now=taxiPage(r)
  assert.match(now,/<h1>По городу<\/h1>/)
  assert.match(now,/data-act="cab-year" data-val="2026" aria-pressed="true"/)
  assert.doesNotMatch(now,/ev-rental|Ситидрайв/)
  const old=taxiPage(r,{year:'2025',month:'1',tariff:'Эконом'})
  assert.match(old,/Каршеринг · 2025/)
  assert.match(old,/Ситидрайв/)
  assert.match(old,/class="wr-urban"/)
  assert.match(old,/850\s₽/)
  assert.match(old,/1\sч 5\sмин/)
  assert.match(old,/14\sкм/)
  assert.deepEqual(letters(old),['c'])
  assert.doesNotMatch(old,/Яндекс Go|Такси|Тарифы|ev-cab|ev-line|data-act="cab-month"/)
  assert.equal(activity(r,'2025'),null)
  assert.equal(taxiPage(r,{year:'2024'}),now)
  const past=['2022','2023','2024','2025'].map(y=>({...car,date:y+'-01-04'}))
  assert.match(taxiPage({...r,cityRides:past}),/id="cab-period"/)
})

test('Такси и аренда считаются независимо, фильтр такси оставляет все аренды выбранного года',()=>{
  const r={...empty,cityRides:[car,rental('bike','Велобайк','d')],
    taxiRides:[taxi,{...taxi,date:'2026-02-11',source:'b',provider:'Ситимобил',amount:40000}]}
  const html=taxiPage(r)
  assert.match(html,/Службы такси/)
  assert.match(html,/Яндекс Go/)
  assert.match(html,/Ситимобил/)
  assert.match(html,/2\sпоездки/)
  assert.match(html,/2\sаренды/)
  assert.match(html,/650\s₽/)
  assert.match(html,/325\s₽ в среднем/)
  assert.match(html,/2,2\sкм/)
  assert.match(html,/14\sкм/)
  assert.match(html,/Стоимость · 1 из 2/)
  assert.doesNotMatch(html,/16,2\sкм|1\s?500\s₽|data-go="money"/)
  assert.deepEqual(letters(html),['a','b','c','d'])
  const feb=taxiPage(r,{month:'2'})
  assert.match(feb,/Ситимобил · Февраль 2026/)
  assert.match(feb,/data-act="cab-month" data-val="">Весь год/)
  assert.deepEqual(letters(feb),['b','c','d'])
  assert.doesNotMatch(feb,/Службы такси|Яндекс Go|в среднем/)
})

test('У проката есть виды транспорта и сервисы. Метры не округляются до нуля',()=>{
  const cityRides=[car,rental('bike','Велобайк','b'),{...rental('scooter','Whoosh','w'),meters:37},
    rental('rental','A <script>','x')]
  const html=taxiPage({...empty,cityRides})
  assert.match(html,/Виды транспорта/)
  assert.match(html,/Сервисы проката/)
  for(const name of ['Велосипеды','Каршеринг','Самокаты','Без уточнения','Велобайк','Whoosh','Ситидрайв'])
    assert.ok(html.includes(name))
  assert.match(html,/37\sм/)
  assert.match(html,/A &lt;script&gt;/)
  assert.doesNotMatch(html,/<script>|0\sкм|>0\s₽|undefined|NaN|https?:/)
  assert.deepEqual(letters(html),['b','c','w','x'])
  const unknown=taxiPage({...empty,cityRides:[rental('rental','','q')]})
  assert.match(unknown,/Прокат · 2026/)
  assert.deepEqual(letters(unknown),['q'])
  assert.doesNotMatch(unknown,/Без названия|Каршеринг|Самокаты|Яндекс Go|Стоимость|Расстояние|Время аренды|ev-grid|ev-list|ev-line/)
})

test('Длинную историю проката можно раскрывать по месяцам, все письма доступны',()=>{
  const cityRides=Array.from({length:14},(_,i)=>({...car,source:'c'+i,date:'2026-0'+(i%2+1)+'-03'}))
  const html=taxiPage({...empty,cityRides})
  assert.match(html,/Февраль · 7\sаренд.*Январь · 7\sаренд/s)
  assert.deepEqual(letters(html),cityRides.map(t=>t.source).sort())
  assert.doesNotMatch(html,/Сервисы проката|Виды транспорта/)
})

test('Без заказов не строятся пустые графики. Продажи, доставка, чеки и возвраты названы прямо',()=>{
  const noOrders={...empty,marketOrders:[{title:'Ozon',year:'2026',count:0,receipts:1}]}
  assert.equal(ordersPage(noOrders),'')
  assert.equal(hasOrders(noOrders),false)
  assert.equal(ordersPage({...empty,marketOrders:[{title:'Самокат',year:'2027',count:1}]}),'')
  for(const [kind,status,title,headline] of [
    ['sale','sale','Авито',/Продажа подтверждена/],
    ['delivery','dispatch','Авито',/роль неизвестна · 1/],
    ['receipt','receipt','Самокат',/1\sчек/],
    ['return','refund','М.Видео',/1\sвозврат/],
    ['order','ordered','ВкусВилл',/1\sзаказ/],
  ]){
    const date='2026-05-04'
    const row={title,kind,status,date,sources:['q']}
    const html=ordersPage({...empty,shopRecords:[row],sources:{q:{date}}})
    assert.match(html,headline)
    assert.match(html,/ · 2026<\/h2>/)
    assert.deepEqual(letters(html),['q'])
    assert.doesNotMatch(html,/Покупки ·|В покупки не входят|ev-spark|ev-stores|undefined|NaN|<p><\/p>/)
  }
})

test('Возврат без покупки не называется оплатой, сумма остаётся отрицательной',()=>{
  const date='2026-03-16'
  const fields={date,amount:-21300,currency:'RUB',sources:['g']}
  const record={...fields,title:'Лавка',kind:'return',status:'refund'}
  const payment={...fields,id:'p',status:'confirmed'}
  const html=ordersPage({...empty,sources:{g:{date}},shopRecords:[record],operations:[payment]})
  assert.match(html,/Вернулось по чекам/)
  assert.match(html,/-213\s₽/)
  assert.doesNotMatch(html,/Оплачено по чекам|История заказов|ev-spark/)
})

test('Одна покупка показывает месяц без графика. Старый отчёт без месяцев не обещает динамику',()=>{
  const one={title:'ВкусВилл',year:'2026',count:1,months:[0,0,0,0,1,0,0,0,0,0,0,0]}
  const old={title:'Лавка',year:'2026',count:2}
  const html=ordersPage({...empty,marketOrders:[one]})
  assert.match(html,/Май/)
  assert.doesNotMatch(html,/ev-spark|Заказы по месяцам/)
  const both=ordersPage({...empty,marketOrders:[one,old]})
  assert.match(both,/Заказы по магазинам/)
  assert.doesNotMatch(both,/ev-spark|Заказы по месяцам/)
  assert.doesNotMatch(shopRows([one],true),/ev-spark/)
  const trend={...one,count:2,months:[1,0,0,0,1,0,0,0,0,0,0,0]}
  assert.match(shopRows([trend],true),/ev-spark/)
})
