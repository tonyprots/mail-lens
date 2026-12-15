import test from 'node:test'
import assert from 'node:assert/strict'
import {ordersPage,taxiPage} from '../mail_lens/static/everyday.mjs'

test('Приложенные документы не добавляются к числу заказов или чеков',()=>{
  const row={title:'crpo.su',kind:'notice',status:'attached',date:'2026-05-01',amount:null,sources:['abc']}
  const html=ordersPage({asof:'2026-12-13',shopRecords:[row],operations:[],sources:{abc:{date:row.date}}})
  assert.match(html,/Документы к заказу во вложении/)
  assert.match(html,/1\sписьмо с документами/)
  assert.doesNotMatch(html,/1\sзаказ|1\sчек|₽|undefined|NaN|ev-receipt-trend/)
})

function data(statuses){
  const shopRecords=statuses.map((status,i)=>({kind:status==='refund'?'return':'receipt',status,title:'Лента',
    date:'2026-0'+(i+1)+'-03',sources:[String(i)],amount:status==='settled'?null:status==='refund'?-9300:9300,currency:'RUB'}))
  const operations=shopRecords.map(({sources,date,amount},i)=>({id:String(i),sources,date,amount,currency:'RUB',status:'confirmed'}))
  return {asof:'2026-12-14',shopRecords,operations}
}
test('График показывает только подтверждённые оплаты без номера заказа',()=>{
  const d=data(['receipt','receipt','settled','advance','refund','receipt'])
  d.operations[5].status='pending'
  d.operations.push(d.operations[0])
  const html=ordersPage(d)
  assert.match(html,/Оплаты по месяцам/)
  assert.doesNotMatch(html,/без номера заказа/i)
  assert.match(html,/2\sоплаты/)
  assert.match(html,/янв 1, фев 1, мар 0, апр 0, май 0, июн 0/)
  assert.doesNotMatch(html,/Заказы по месяцам/)
  assert.doesNotMatch(ordersPage(d,{},{0:{mark:'hide'}}),/ev-receipt-trend/)
  assert.doesNotMatch(ordersPage({...d,operations:[]}),/ev-receipt-trend/)
  assert.doesNotMatch(ordersPage(data(['advance','settled','refund'])),/ev-receipt-trend/)
})

test('Итог по магазинам разделяет оплату, аванс и возврат, доли считаются по чистым тратам',()=>{
  const d=data(['receipt','receipt','advance','refund'])
  d.shopRecords[1].title='Самокат'
  const html=ordersPage(d)
  assert.match(html,/279\s₽/)
  assert.match(html,/186\s₽/)
  assert.match(html,/Вернулось/)
  assert.match(html,/В том числе аванс/)
  assert.equal((html.match(/50\s%/g)||[]).length,2)
  const shop=ordersPage(d,{shop:'Самокат'})
  assert.doesNotMatch(shop,/Вернулось|Предоплата|50\s%/)
  const refund=ordersPage(data(['refund']))
  assert.match(refund,/Вернулось/)
  assert.match(refund,/Вернулось по чекам<\/h2><strong>93\s₽/)
  assert.doesNotMatch(refund,/NaN|Infinity|%<\/small>/)
})

test('Небольшая покупка не округляется до нуля, остальные магазины не получают все сто процентов',()=>{
  const d=data(['receipt','receipt'])
  d.shopRecords[1].title='Самокат'
  d.shopRecords[1].amount=d.operations[1].amount=25
  const html=ordersPage(d)
  assert.match(html,/&lt;1\s%/)
  assert.match(html,/&gt;99\s%/)
  assert.doesNotMatch(html,/>100\s%/)
})

test('Несколько платежей одного заказа требуют независимых подтверждений',()=>{
  const d=data(['receipt','receipt'])
  d.shopRecords=[{...d.shopRecords[0],kind:'order',status:'paid',sources:['0','1'],amount:null,currency:''}]
  assert.doesNotMatch(ordersPage(d),/186\s₽/)
  d.operations[1].amount=7100
  assert.match(ordersPage(d),/164\s₽/)
  d.operations[1].sources=['0']
  assert.doesNotMatch(ordersPage(d),/164\s₽/)
})
test('Уведомления о получении без номера отделены от продаж и неизвестной роли',()=>{
  const d=data(['sale','collected','dispatch'])
  d.shopRecords.forEach(o=>Object.assign(o,{title:'Авито',amount:null,currency:'',kind:o.status==='sale'?'sale':'delivery'}))
  const html=ordersPage(d)
  for(const heading of ['Покупки на Авито','Продажи на Авито','Доставка на Авито'])assert.match(html,new RegExp(heading))
  assert.doesNotMatch(html,/Заказы по месяцам|₽|undefined|NaN/)
})
test('В обоих длинных списках лет у стрелки есть отдельное место',()=>{
  const d=data(['receipt','receipt','receipt','receipt','receipt'])
  d.shopRecords.forEach((s,i)=>s.date=(2022+i)+'-02-01')
  const rides={asof:d.asof,taxiRides:d.shopRecords.map(({date})=>({date}))}
  for(const page of [ordersPage(d),taxiPage(rides)])assert.match(page,/class="hx-select ev-period"><select id="(?:cab|shop)-period"/)
})

test('Письма Авито покупателю и продавцу отображаются отдельно без покупки и продажи',()=>{
  const d=data(['pickup','seller_pickup','seller_visit'])
  d.shopRecords.forEach(o=>Object.assign(o,{title:'Авито',amount:null,currency:'',kind:'delivery'}))
  const html=ordersPage(d)
  for(const label of ['Вам пора забрать заказ','Покупатель выбрал самовывоз','К вам едет покупатель'])assert.ok(html.includes(label))
  assert.doesNotMatch(html,/евро|₽|продажа|заказа по месяцам|ev-purchases|undefined|NaN/)
})

test('Повторы одного этапа Авито не увеличивают число дней, сравнение не подмешивает другой год в заказы',()=>{
  const d=data(['seller_sent','seller_sent','seller_ready','pickup','sale','seller_payout','buyer_return'])
  for(const [i,o] of d.shopRecords.entries())
    Object.assign(o,{title:'Авито',amount:null,currency:'',kind:o.status==='sale'?'sale':'delivery',date:i===6?'2025-09-10':'2026-03-15'})
  const out=ordersPage(d,{shop:'Авито',year:'2026'})
  assert.match(out,/Вы отправили<small>[^<]+<\/small><\/span><b>1 день/)
  assert.match(out,/Можно получить оплату/)
  assert.match(out,/data-act="avito-year" data-val="2025"/)
  assert.doesNotMatch(out,/Вы вернули заказ|\d+\sзаказ|₽|undefined|NaN/)
  const prior=ordersPage(d,{shop:'Авито',year:'2025'})
  assert.match(prior,/Вы вернули заказ/)
  assert.doesNotMatch(prior,/Продажа подтверждена/)
})
