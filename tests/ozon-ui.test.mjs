import test from 'node:test'
import assert from 'node:assert/strict'
import {ordersPage} from '../mail_lens/static/everyday.mjs'
import {billing,upcoming} from '../mail_lens/static/billing.mjs'

const asof='2026-11-30'
const group=(date,...sources)=>({date,sources})
const letters=html=>[...html.matchAll(/data-act="letter" data-val="([^"]+)"/g)].map(m=>m[1]).sort()

test('У заказа видны все его письма, в том числе чек из следующего года',()=>{
  const report={asof,marketOrders:['2025','2026'].map(year=>({year,title:'Ozon',count:1})),
    ozonOrders:[group('2025-12-30','a','b'),group('2026-03-03','c')],
    sources:{a:{date:'2025-12-30'},b:{date:'2026-01-02'},c:{date:'2026-03-03'}}}
  const earlier=ordersPage(report,{year:'2025'})
  assert.deepEqual(letters(earlier),['a','b'])
  assert.match(earlier,/30\sдекабря/)
  assert.match(earlier,/2\sянваря/)
  assert.deepEqual(letters(ordersPage(report,{year:'2026'})),['c'])
  assert.deepEqual(letters(ordersPage({...report,ozonOrders:undefined})),[])
})

test('Оба переноса и оба чека остаются у одного заказа в порядке дат писем',()=>{
  const updates=[['delivery','2026-02-02','delivered'],['wait2','2026-01-30','delayed'],
    ['new','2026-01-18','accepted'],['wait1','2026-01-28','delayed']].map(([source,date,status])=>({source,date,status}))
  const report={asof,marketOrders:[{year:'2026',title:'Ozon',count:1}],
    ozonOrders:[{...group('2026-01-18','second','first'),updates}],
    sources:{...Object.fromEntries(updates.map(x=>[x.source,{date:x.date}])),
      first:{date:'2026-01-19'},second:{date:'2026-02-03'}}}
  const html=ordersPage(report)
  const dates=[...html.matchAll(/<time datetime="([^"]+)"[^>]*>[^<]+<\/time>[\s\S]*?data-act="letter" data-val="([^"]+)"/g)]
  assert.deepEqual(dates.map(([,day,key])=>[day,key]),['new','first','wait1','wait2','delivery','second']
    .map(key=>[report.sources[key].date,key]))
  assert.equal((html.match(/>Доставку перенесли</g)||[]).length,2)
  assert.match(html,/Первый чек[\s\S]+Ozon сообщил о\sдоставке[\s\S]+Второй чек/)
  assert.doesNotMatch(html,/выкуп|забрали|получен|₽|предоплат|зач[её]т/i)
  assert.match(html,/1\sзаказ(?![а-я])/u)
})

test('Чеки Premium и активации доступны отдельно, без прогноза и нулевой цены',()=>{
  const receipt_groups=[group('2026-05-01','a','b'),group('2026-06-30','d'),group('2026-05-31','c')]
  const activations=Array.from({length:19},(_,i)=>({source:'start'+i,date:'2022-01-'+String(i+1).padStart(2,'0')}))
  const sources=Object.fromEntries([...receipt_groups.flatMap(g=>g.sources.map(k=>[k,{date:g.date}])),
    ...activations.map(a=>[a.source,{date:a.date}])])
  const plan={id:'ozon',title:'Ozon Premium',status:'possible',history_only:false,
    amount:null,activations,sources:Object.keys(sources),receipt_groups}
  const report={asof,sources,subscriptions:[plan]}
  const render=()=>billing(report,{}, {view:'subscriptions',query:'Озон'})
  const html=render()
  assert.match(html,/Без даты списания/)
  assert.match(html,/каждые 30\sдней/)
  assert.doesNotMatch(html,/Продлено |0\s₽|Прогноз на |История продлений/)
  assert.deepEqual(upcoming(report),[])
  assert.deepEqual(letters(html),Object.keys(sources).sort())
  receipt_groups[1].date=sources.d.date='2026-07-01'
  assert.doesNotMatch(render(),/каждые 30\sдней/)
  receipt_groups.splice(1,1)
  assert.doesNotMatch(render(),/каждые 30\sдней/)
})
