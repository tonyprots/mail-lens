import test from 'node:test'
import assert from 'node:assert/strict'
import {validate} from '../mail_lens/static/model.mjs'
import {taxiPage,activity} from '../mail_lens/static/everyday.mjs'
import {sectionsFor,transportTitle} from '../mail_lens/static/hub.mjs'

const source='a'.repeat(24)
const mention={source,mode:'bike',provider:'Lime'}
const report={
  schema:1,mode:'general',asof:'2026-12-14',coverage:{},events:[],trips:[],operations:[],subscriptions:[],lists:[],documents:[],
  sources:{[source]:{date:'2025-03-10',subject:'Уведомление о парковке',domain:'marketing.li.me',body:true}},
  cityMentions:[mention],
}

test('Уведомление о парковке не превращается в прокат с датой и ценой',()=>{
  validate(report)
  assert.equal(transportTitle(report),'По городу')
  assert.ok(sectionsFor(report).has('taxi'))
  assert.equal(activity(report,'2025'),null)
  const html=taxiPage(report)
  assert.match(html,/Велопрокат Lime/)
  assert.match(html,/Уведомление от 10\sмарта 2025/)
  assert.match(html,/data-act="letter"/)
  assert.doesNotMatch(html,/евро|₽|ev-rental|ev-months|ev-numbers|1\sаренда|1\sпоездка|undefined/)
  assert.equal(taxiPage({...report,cityMentions:[]}),"")
  assert.equal(taxiPage({...report,asof:'2024-12-31'}),"")
})

test('Год уведомления и год поездки выбираются отдельно',()=>{
  const ride={provider:'Bolt',date:'2026-04-04',mode:'bike',currency:'EUR',amount:342,meters:4210,minutes:15,source:'b'.repeat(24)}
  const data={...report,cityRides:[ride]}
  assert.match(taxiPage(data),/Велосипеды · 2026/)
  assert.doesNotMatch(taxiPage(data),/Велопрокат Lime/)
  const prev=taxiPage(data,{year:'2025'})
  assert.match(prev,/Велопрокат Lime/)
  assert.doesNotMatch(prev,/Bolt|евро|₽/)
})

test('Уведомления не содержат полей поездки, ссылки на чужое письмо или дубликатов',()=>{
  for(const item of [{...mention,date:'2025-01-01'},{...mention,amount:0},{...mention,mode:'car'},
    {...mention,source:'b'.repeat(24)},{...mention,provider:'Example'}]){
    assert.throws(()=>validate({...report,cityMentions:[item]}))
  }
  assert.throws(()=>validate({...report,cityMentions:[mention,mention]}))
  const ride={...mention,date:'2025-03-10',amount:0,currency:'',meters:0,minutes:0}
  assert.throws(()=>validate({...report,cityRides:[ride]}))
})

const access={source:'c'.repeat(24),mode:'bike',provider:'Villo',kind:'pass'}
const overage={...access,source:'e'.repeat(24),kind:'overage',amount:820,currency:'EUR'}
const rentals={...report,cityMentions:[mention,access,overage],sources:{...report.sources,
  [access.source]:{date:'2025-03-10',subject:'Доступ к прокату',domain:'villo.be',body:false},
  [overage.source]:{date:'2025-03-10',subject:'Доплата',domain:'mail.villo.be',body:true},
}}

test('Доступ, доплата и парковка ведут в свои письма, в число поездок они не входят',()=>{
  validate(rentals)
  assert.equal(activity(rentals,'2025'),null)
  const html=taxiPage(rentals)
  assert.match(html,/Велопрокат Lime/)
  assert.match(html,/Велопрокат Villo/)
  assert.equal(html.match(/ev-box ev-parking/g).length,2)
  assert.match(html,/Доступ к прокату подтверждён[^]*?data-val="c{24}"/)
  assert.match(html,/Доплата за превышение времени[^]*?8,2\s€[^]*?data-val="e{24}"/)
  assert.doesNotMatch(html,/ev-rental|ev-months|ev-numbers|1\sаренда|1\sпоездка|undefined/)
  const pass=taxiPage({...rentals,cityMentions:[access]})
  assert.doesNotMatch(pass,/доплат|€|чек|парковк|Lime/i)
})

test('Для доплаты обязательны подтверждающее письмо и однозначная сумма',()=>{
  for(const item of [{...access,amount:0},{...access,mode:'scooter'},{...access,provider:'nextbike'},
    {...overage,kind:'pass'},{...overage,source:access.source},{...overage,currency:'USD'},
    {...overage,amount:0},{...overage,amount:2.5},{...overage,amount:-820},{...overage,title:'Email'}]){
    assert.throws(()=>validate({...rentals,cityMentions:[item]}))
  }
  const bad={...rentals.sources[overage.source],domain:'villo.be.example'}
  assert.throws(()=>validate({...rentals,sources:{...rentals.sources,[overage.source]:bad}}))
})
