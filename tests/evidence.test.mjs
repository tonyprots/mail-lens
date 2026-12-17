import test from 'node:test'
import assert from 'node:assert/strict'
import {verification} from '../mail_lens/static/hub.mjs'

test('сверка показывает только проверенные числа, отдельные даты и доступные источники',()=>{
  const coverage={amounts_matched:8,amounts_unknown:3,amounts_conflict:1,
    dates_matched:2,dates_unknown:0,dates_conflict:0,orders_matched:1,orders_unknown:1,orders_conflict:1}
  const report={coverage,sources:{a:{date:'2026-03-08'},b:{date:'2026-03-09'}},
    operations:[{evidence_conflict:true,sources:['a','a','c'],title:'<script>'}],
    ozonOrders:[{evidence_conflict:true,sources:['c'],updates:[{source:'b'}]}]}
  const html=verification(report,{a:'12345',b:'54321'},(label,ref)=>'link-'+ref)
  for(const s of ['Суммы платежей','Даты событий','Номера заказов','Совпало 8','не хватило данных 3',
                  'Расхождений 2','link-b','прочитанным'])assert.ok(html.includes(s),s)
  assert.equal(html.split('link-a').length,2)
  assert.doesNotMatch(html,/<script>|link-c/)
  assert.doesNotMatch(verification(report,{},()=>assert.fail()),/прочитанным/)
})
test('нет ложных заверений при отсутствии данных, некорректных значениях или сбое',()=>{
  for(const coverage of [{},{amounts_matched:1},{dates_unknown:-1,dates_conflict:0,dates_matched:0},
    {orders_matched:'<img>',orders_unknown:0,orders_conflict:0}]){
    assert.equal(verification({coverage}),'')
  }
  assert.match(verification({coverage:{evidence_failed:true}}),/Не удалось/)
})
