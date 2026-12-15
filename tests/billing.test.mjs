import test from 'node:test'
import assert from 'node:assert/strict'
import {billing, upcoming} from '../mail_lens/static/billing.mjs'

const asof='2026-12-13'
const operation={id:'a',title:'Продавец',category:'Книги',status:'confirmed',date:'2026-12-02',amount:12300,currency:'RUB',sources:['s']}
const prior={...operation,id:'b',date:'2025-11-17',amount:10000}
const sub={id:'c',title:'Иви',sources:['s'],status:'active',next_date:'2026-12-18',next_estimated:true,amount:null,currency:'',
  confirmations:['2026-09-18','2026-10-18','2026-11-18']}
const report={asof,operations:[operation,prior,{...prior,id:'d',currency:'USD'}],subscriptions:[sub],sources:{s:{date:operation.date}}}

test('Общая сумма в рублях по умолчанию, с фильтрами исходной валюты и месяца',()=>{
  const text=billing(report)
  assert.match(text,/bl-total">8 335,76 ₽/)
  assert.match(text,/<option value="all" selected>Всё в рублях/)
  assert.match(text,/100 \$/)
  assert.match(billing(report,{},{currency:'RUB'}),/bl-total">223 ₽/)
  assert.match(text,/id="year".*<option value="2025"/s)
  assert.match(text,/id="currency".*<option value="USD"/s)
  const months=billing(report,{}, {year:'2026'})
  assert.match(months,/123 ₽/)
  assert.match(months,/Дек/)
  assert.doesNotMatch(months,/223 ₽/)
  assert.match(billing(report,{a:{mark:'hide'}}),/100 ₽/)
  assert.match(billing(report,{a:{category:'Лекции'}}),/Лекции/)
})

test('Обещание возврата не меняет расходы и не показывается как ожидаемый платёж',()=>{
  const uncertain={...operation,id:'p',amount:-50000,status:'pending'}
  const mess={...report,operations:[operation,uncertain]}
  assert.doesNotMatch(billing(mess),/Продавец сообщил о возврате/)
  assert.match(billing(mess),/123 ₽/)
  const view=billing({...mess,operations:[operation,{...uncertain,refund_of:'a'}]})
  assert.doesNotMatch(view,/Продавец сообщил о возврате|500 ₽/)
  const confirmed=billing({...mess,operations:[operation,{...uncertain,refund_of:'a',amount:-6000,status:'confirmed'}]})
  assert.match(confirmed,/Возвраты по письмам/)
  assert.match(confirmed,/63 ₽/)

})

test('Заголовки и категории не исполняют разметку',()=>{
  const row={...operation,category:'<img src=x>',title:'<script>'}
  const out=billing({...report,operations:[row]})
  assert.doesNotMatch(out,/<img|<script/)
  assert.match(out,/&lt;img/)
  assert.match(out,/data-act="letter"/)
})

test('Даты продлений разделены на подтверждённые и прогнозные',()=>{
  const actual={...sub,id:'u',title:'Аудио',next_date:'2026-12-15',next_estimated:false,amount:22000,currency:'RUB'}
  const data={...report,subscriptions:[sub,actual,{...sub,status:'cancelled'},{...sub,next_date:'2027-01-15'}]}
  assert.deepEqual(upcoming(data),[actual,sub])
  const view=billing(data,{}, {view:'subscriptions'})
  assert.match(view,/Прогноз на/)
  assert.match(view,/Списание 15/)
  assert.match(view,/Подписки без цены/)
  assert.match(view,/data-act="calendar"/)
  assert.match(view,/bl-time/)
})

test('Пустой отчёт не создаёт платежи и тарифы',()=>{
  for(const view of ['money','subscriptions']){
    assert.doesNotMatch(billing({operations:[],subscriptions:[]},{},{view}),/₽|undefined|NaN|Invalid Date/)
  }
})

test('Отмечаем отсутствие текста только если его нет у всех писем по чеку',()=>{
  const item={...operation,category:'Без категории'}
  const sources={s:{date:item.date,body:false},t:{date:item.date,body:true}}
  const data={...report,sources,operations:[item,{...item,id:'z',sources:['s','t']}]}
  assert.match(billing(data),/Для 1 из 2 чеков видны только темы писем/)
  assert.match(billing({...data,operations:[item]}),/Видны только темы писем/)
  assert.doesNotMatch(billing({...data,sources:report.sources}),/темы писем/)
})

test('В диаграмме только известные категории, в сумме все покупки. Пометка меняет распределение',()=>{
  const uncertain=['Продавец не определён','Без категории','Нужно уточнить покупку'].map((category,i)=>
    ({...operation,id:String(i),category,amount:4100}))
  const data={...report,operations:[operation,...uncertain,prior]}
  const selected={year:'2026'}
  const before=billing(data,{},selected)
  assert.match(before,/bl-total">246 ₽/)
  assert.match(before,/Чеков с категорией — 1 из 4. Это 50/)
  assert.match(before,/Книги · 100%/)
  assert.match(before,/Чеки без категории<small>3 чека/)
  assert.doesNotMatch(before,/Продавец не определён|Нужно уточнить покупку|Без категории/)
  const changed=billing(data,{'0':{category:'Полиграфия'}},selected)
  assert.match(changed,/bl-total">246 ₽/)
  assert.match(changed,/Чеков с категорией — 2 из 4/)
  assert.match(changed,/Полиграфия · 25%/)
  assert.match(changed,/Чеки без категории<small>2 чека/)
  assert.match(changed,/Книги · 75%/)
  const fixed=billing(data,Object.fromEntries(uncertain.map(x=>[x.id,{category:'Продукты'}])),selected)
  assert.doesNotMatch(fixed,/bl-incomplete/)
  assert.match(fixed,/Чеков с категорией — 4 из 4/)
})

test('У каждого неполного чека есть письмо и действие, даже за пределами первых 120',()=>{
  const operations=Array.from({length:164},(_,i)=>({...operation,id:'unknown-'+i,category:'Без категории'}))
  const view=billing({...report,operations})
  assert.doesNotMatch(view,/bl-ring|bl-key/)
  assert.match(view,/Чеков с категорией — 0 из 164/)
  assert.equal(view.match(/data-act="letter"/g).length,164)
  assert.equal(view.match(/Указать категорию/g).length,164)
  assert.match(view,/data-act="edit" data-val="unknown-163"/)
})

test('Выбранный месяц ограничивает итог и категории, предыдущий год остаётся только в сравнении',()=>{
  const second={...operation,id:'oct',date:'2026-10-15',category:'Одежда',amount:55500}
  const last={...prior,date:'2025-12-21',category:'Техника'}
  const data={...report,operations:[operation,last,second]}
  const view=billing(data,{}, {year:'2026',month:'2026-12'})
  assert.match(view,/bl-total">123 ₽/)
  assert.match(view,/Книги · 100%/)
  assert.doesNotMatch(view,/Техника|Одежда/)
  assert.match(view,/Декабрь 2026 · 123 ₽ \/ 2025 · 100 ₽/)
  assert.match(view,/data-act="bill-month" data-val="" data-month="2026-12" aria-pressed="true"/)
  assert.match(view,/data-act="bill-month" data-val="2026-10"/)
  const updated=billing(data,{b:{mark:'hide'}}, {year:'2026',month:'2026-12'})
  assert.doesNotMatch(updated,/100 ₽/)
})

test('Единственный год сразу раскрыт по месяцам, возврат учитывается в своём периоде',()=>{
  const refund={...operation,id:'back',refund_of:'a',date:'2026-12-07',amount:-6000}
  const data={...report,operations:[{...operation,date:'2026-10-12'},refund]}
  const view=billing(data,{}, {month:'2026-12'})
  assert.match(view,/bl-total">-60 ₽/)
  assert.match(view,/Октябрь 2026 · 123 ₽/)
  assert.match(view,/Ноябрь 2026 · Нет данных/)
  assert.match(view,/Декабрь 2026 · -60 ₽/)
  assert.doesNotMatch(view,/NaN|undefined/)
})

test('Календарь учитывает только ближайшие 30 суток, даты и валюты не смешиваются',()=>{
  const one={...sub,amount:19000,currency:'RUB',next_date:'2027-01-11'}
  const two={...sub,id:'u',amount:700,currency:'USD',next_date:asof,next_estimated:false}
  const later={...one,id:'v',amount:9900,next_date:'2027-01-12'}
  const data={...report,subscriptions:[later,one,two]}
  assert.deepEqual(upcoming(data),[two,one])
  const view=billing(data,{}, {view:'subscriptions'})
  assert.deepEqual([...view.matchAll(/bl-total">([^<]+)/g)].map(m=>m[1]),['7 $','190 ₽'])
  assert.doesNotMatch(view,/\$ \+|₽ \+/)
  const trio=billing({...report,subscriptions:[one,two,{...two,id:'e',currency:'EUR'},
    {...one,id:'k',amount:9800,next_estimated:false}]},{},{view:'subscriptions'})
  assert.equal((trio.match(/class="bl-unit"/g)||[]).length,3)
  assert.match(trio,/288 ₽<\/p>\s*<div[^>]*><span>Даты из писем · 1<\/span><b>98 ₽[^]*Прогноз · 1<\/span><b>190 ₽/)
  assert.match(view,/datetime="2027-01-11" aria-label="Прогноз на 11\sянваря 2027">Прогноз на 11\sянваря 2027<\/time>/)
  assert.match(view,/Позже/)
})
