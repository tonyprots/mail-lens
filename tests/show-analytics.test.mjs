import assert from 'node:assert/strict'
import test from 'node:test'
import {shows,latestShow} from '../mail_lens/static/shows.mjs'

const ticket={kind:'culture',title:'Звездопад',ticket:true,status:'planned',
  date:'2026-07-12',booked:'2026-07-02',id:'a',sources:['receipt','primary'],show_kind:'Выставки'}
const report={asof:'2026-12-13',mailLinks:{primary:'12345'},events:[
  ticket,{...ticket,id:'b',date:'2026-08-03',booked:'2026-08-03'},
  {...ticket,id:'c',date:'2025-11-07',booked:'2025-11-08',show_kind:'Стендап'},
  {...ticket,id:'d',date:'',booked:'2019-01-01',status:'review',show_kind:'Другие события'},
]}

test('Годы идут от ранних к поздним, основной переход ведёт к доступному письму',()=>{
  const html=shows(report)
  const years=Array.from(html.matchAll(/data-act="show-year" data-val="(\d+)"/g),m=>m[1])
  assert.deepEqual(years,['2025','2026'])
  assert.match(html,/3\sсобытия/)
  assert.match(html,/Билеты без даты события · 1/)
  assert.match(html,/data-act="letter" data-val="primary"/)
  assert.doesNotMatch(html,/Отметить посещение|Был на месте|Другие события/)
  assert.match(shows(report,{a:{mark:'star'}}),/В избранном/)
})

test('История сроков исключает письма после события, а день недели считается только по билету',()=>{
  const html=shows(report)
  assert.match(html,/10\sдней/)
  assert.match(html,/1 из 3/)
  const filtered=shows(report,{},{year:'2026'})
  assert.match(filtered,/1 из 2/)
  assert.match(filtered,/События по дням недели/)
  assert.match(filtered,/Воскресенье · 1\sсобытие/)
  assert.match(shows(report,{},{year:'2026',day:6}),/Воскресенье · 1\sсобытие/)
  const single=shows(report,{a:{mark:'gift'}},{year:'2026'})
  assert.doesNotMatch(single.split('data-id="sh-hidden"')[0],/10\sдней|События по дням недели/)
})

test('Старое название тарифа скрыто и на главной, и в билете',()=>{
  const old={...report,events:[{...ticket,title:'Бесплатно'}]}
  assert.doesNotMatch(latestShow(old).title,/Бесплатно/)
  assert.doesNotMatch(shows(old),/Бесплатно/)
})

test('Билет без жанра остаётся доступен и не снижает долю известного жанра',()=>{
  const fiction={...ticket,id:'other',title:'Неизвестный зал',show_kind:'Без категории'}
  const pair={...report,events:[ticket,fiction]}
  assert.match(shows(pair),/100\s%/)
  const filtered=shows(pair,{},{kind:'Жанр не указан'})
  assert.match(filtered,/Неизвестный зал/)
  assert.doesNotMatch(filtered,/Звездопад/)
})

test('При большой выборке дни недели и количества остаются точными',()=>{
  const many={...report,events:Array.from({length:60},(_,i)=>({...ticket,id:String(i)}))}
  const html=shows(many)
  assert.doesNotMatch(html,/Одно кресло|NaN|undefined/)
  assert.match(html,/60 из 60/)
  assert.match(html,/data-act="show-more"/)
  assert.doesNotMatch(html,/data-id="show-59"/)
  const expanded=shows(many,{},{limits:{dated:60}})
  assert.match(expanded,/data-id="show-59"/)
  assert.doesNotMatch(expanded,/data-act="show-more"/)
})

test('У билета видны только его учтённые платежи и возвраты с точностью до копейки',()=>{
  const pay={id:'pay',status:'confirmed',date:'2026-07-04',event:'a',amount:54050,currency:'RUB'}
  const data={...report,operations:[pay,{...pay,id:'refund',refund_of:'pay',amount:-5010},
    {...pay,id:'review',status:'review',amount:80000},{...pay,id:'other',event:'b',amount:92000}]}
  const view=shows(data)
  assert.equal(view.match(/540,50\s₽/g)?.length,1)
  assert.equal(view.match(/50,10\s₽/g)?.length,1)
  assert.doesNotMatch(view,/800\s₽/)
  const excluded=shows(data,{pay:{mark:'hide'}})
  assert.doesNotMatch(excluded,/540,50|50,10/)
  assert.match(excluded,/920\s₽/)
})
