import test from 'node:test'
import assert from 'node:assert/strict'
import {billing} from '../mail_lens/static/billing.mjs'

const s={id:'p',title:'Boosty',amount:49000,currency:'RUB',status:'active',cycle:'quarter',
  next_estimated:true,next_date:'2027-02-25',confirmations:['2026-05-31','2026-08-29','2026-11-27'],
  sources:['a','b','c'],renewal_sources:['c','b','a','absent']}
const report={asof:'2026-12-01',subscriptions:[s],sources:{
  a:{date:'2026-11-27',domain:'notify.boosty.to'},b:{date:'2026-08-29'},c:{date:'2026-05-31'},
  absent:{date:'2026-09-15',domain:'invalid.example'}},coverage:{subscription_queries:12}}
const render=data=>billing(data,{}, {view:'subscriptions'})

test('По кнопке открываются только фиксированные адреса официальных настроек',()=>{
  const text=render(report)
  assert.match(text,/href="https:\/\/boosty\.to\/app\/settings\/subscriptions"/)
  assert.match(text,/target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer"/)
  for(const domain of ['evilboosty.to','boosty.to.example','ivi.ru','boosty.to/path','example.org']){
    const source={...report.sources.a,domain}
    assert.doesNotMatch(render({...report,sources:{...report.sources,a:source}}),/href=/)
  }
  const ivi=render({...report,sources:{a:{domain:'ivi.ru',date:'2026-11-27'}},
    subscriptions:[{...s,title:'Иви',status:'possible',next_date:''}]})
  assert.match(ivi,/href="https:\/\/www\.ivi\.ru\/profile\/subscription"/)
  assert.doesNotMatch(render({...report,subscriptions:[{...s,status:'cancelled'}]}),/href=/)
})

test('За каждым числом в годовой сетке есть подтверждение именно этой подписки',()=>{
  const html=render(report)
  assert.equal((html.match(/class="bl-history-month"/g)||[]).length,12)
  assert.equal((html.match(/aria-label="Письмо о продлении/g)||[]).length,3)
  assert.doesNotMatch(html,/data-val="absent"/)
  assert.match(html,/Продлено 27 ноября 2026/)
  assert.match(html,/Прогноз на 25 февраля 2027/)
  assert.match(html,/за 90 дней/)
  assert.match(html,/по 12 запросам/)
  assert.doesNotMatch(html,/На ближайшие 30 дней дат списания нет/)
})
