import test from 'node:test'
import assert from 'node:assert/strict'
import {billing,spendingRows} from '../mail_lens/static/billing.mjs'
import {inRubles} from '../mail_lens/static/exchange.mjs'
import {sum} from '../mail_lens/static/model.mjs'

const op=(id,amount,patch={})=>({id,title:'Сервис',amount,date:'2026-03-16',status:'confirmed',currency:'RUB',
  category:'Подписки',sources:[id],...patch})
const view={view:'money',year:'2026',category:'Подписки'}
const report=(operations,subscriptions=[])=>({asof:'2026-12-13',operations,subscriptions,
  sources:Object.fromEntries(operations.flatMap(o=>o.sources.map(s=>[s,{date:o.date}])))})
const receiptIds=html=>[...html.matchAll(/data-act="edit" data-val="([^"]+)"/g)].map(m=>m[1]).sort()
const rub=value=>(value/100).toLocaleString('ru-RU',{minimumFractionDigits:value%100?2:0})+' ₽'

test('Итоги по тарифам совпадают с операциями и CSV. Подтверждения и прогнозы не прибавляются',()=>{
  const data=report([
    op('a',10000,{sources:['a','copy','a']}),op('b',20000),op('c',5000),
    op('refund',-5000,{refund_of:'a',date:'2026-04-04',title:'Платёжная система'}),
    op('d',9900,{title:'Подписка на кофе'}),op('pending',99999,{status:'pending'}),
  ],[
    {title:'Boosty',plan_name:'Клуб',amount:55555,sources:['a','b','copy'],renewals:[{source:'a',amount:10000}]},
    {title:'Boosty',plan_name:'Библиотека',renewal_sources:['c']},
    {title:'Старый тариф',sources:['absent'],amount:12345},
  ])
  data.sources.copy={}
  const html=billing(data,{},view)
  assert.match(html,/bl-total">399 ₽/)
  assert.match(html,/Boosty · Клуб[\s\S]*?2 платежа · 1 возврат[\s\S]*?<strong>250 ₽<\/strong>/)
  assert.match(html,/Boosty · Библиотека/)
  assert.match(html,/Подписка на кофе/)
  assert.match(html,/Возврат · 4 апреля/)
  assert.match(html,/data-act="clear-category"/)
  assert.match(html,/data-act="csv"/)
  assert.doesNotMatch(html,/Старый тариф|555,55|pending/)
  assert.deepEqual(receiptIds(html),spendingRows(data,{},view).map(o=>o.id).sort())
  assert.equal((html.match(/data-act="letter"/g)||[]).length,6)
  assert.equal((html.match(/data-act="letter" data-val="a"/g)||[]).length,1)
  assert.equal((html.match(/data-act="letter" data-val="copy"/g)||[]).length,1)
})

test('В общем распределении собраны только покупки. Возврат виден отдельно один раз',()=>{
  const data=report([op('a',15000),op('b',15000),op('c',-15000,{refund_of:'b'})],
    [{title:'Claude',plan_name:'Pro',sources:['a','b']}])
  const html=billing(data)
  assert.match(html,/Подписки[\s\S]*?300 ₽/)
  assert.match(html,/Claude · Pro[\s\S]*?2 платежа[\s\S]*?300 ₽/)
  assert.match(html,/Возвраты по письмам/)
  assert.deepEqual(receiptIds(html),['a','b','c'])
  assert.doesNotMatch(html,/bl-ledger/)
})

test('Единственный возврат за месяц подписан по исходному платежу из другого года',()=>{
  const data=report([op('a',7500,{date:'2025-12-13'}),op('b',-7500,{refund_of:'a'})],
    [{title:'Клуб',plan_name:'Год',sources:['a']}])
  const html=billing(data,{}, {...view,month:'2026-03'})
  assert.match(html,/Клуб · Год/)
  assert.match(html,/Только возвраты/)
  assert.match(html,/-75 ₽/)
  assert.doesNotMatch(html,/data-id="bl-payments-/)
  assert.deepEqual(receiptIds(html),['b'])
  assert.deepEqual(receiptIds(billing(data,{a:{mark:'hide'}},view)),[])
})

test('При пересчёте валют итог группы и сумма категории используют одни и те же даты',()=>{
  const data=report([op('a',1200,{title:'Claude',currency:'USD'}),op('b',-250,{currency:'USD',refund_of:'a',date:'2026-06-02'}),
    op('c',1900,{currency:'KZT'}),op('d',9900,{title:'Другое'})])
  const edits={d:{category:'Книги'}}
  const html=billing(data,edits,view)
  const rows=spendingRows(data,edits,view)
  assert.deepEqual(rows.map(o=>o.id),['a','b'])
  const amount=rub(sum(inRubles(rows).items))
  assert.ok(html.includes('bl-total">'+amount+'</p>'))
  assert.ok(html.includes('<strong>'+amount+'</strong>'))
  assert.match(html,/12 \$/)
  assert.match(html,/Без курса ЦБ/)
  const original=billing(data,edits,{...view,currency:'USD'})
  assert.match(original,/9,50 \$/)
  assert.doesNotMatch(original,/Другое/)
})

test('Длинная история сохраняет все письма, в том числе при неоднозначном тарифе',()=>{
  const data=report(Array.from({length:135},(_,i)=>op('x'+i,12300,{title:'<Сервис>'})),
    [{title:'Группа',plan_name:'Неверный',sources:['x1']},{title:'Группа',plan_name:'Другой',sources:['x1']}])
  const html=billing(data,{},view)
  assert.equal(receiptIds(html).length,135)
  assert.equal((html.match(/data-act="letter"/g)||[]).length,135)
  assert.match(html,/&lt;Сервис&gt;/)
  assert.doesNotMatch(html,/<Сервис>|Неверный|Другой|NaN|undefined/)
})

test('Оплата с полным возвратом остаётся видимой. Имена тарифов экранированы',()=>{
  const data=report([op('a',1200),op('b',-1200,{refund_of:'a'})],[{title:'<img>',plan_name:'<script>',sources:['a']}])
  const html=billing(data,{},view)
  assert.match(html,/&lt;img&gt; · &lt;script&gt;/)
  assert.doesNotMatch(html,/<img|<script/)
  assert.match(html,/1 платёж · 1 возврат/)
  assert.match(html,/<strong>0 ₽<\/strong>/)
  assert.deepEqual(receiptIds(html),['a','b'])
})
