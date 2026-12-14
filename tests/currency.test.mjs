import test from 'node:test'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {validate} from '../mail_lens/static/model.mjs'
import {billing,spendingRows} from '../mail_lens/static/billing.mjs'
import {inRubles} from '../mail_lens/static/exchange.mjs'

const source=[
  'import json',
  'from mail_lens import engine, insights, standalone',
  "rows=[dict(id=str(i),date='2026-03-04',sender='tickets@museum.example',subject='Your museum tickets',text='Total paid: '+v) for i,v in enumerate(['63 AED','GBP 12.50'],10001)]",
  "report=insights.decorate(engine.report(rows,today='2026-03-07'),rows)",
  "print(json.dumps(standalone.snapshot(report)))",
].join('\n')
const report=JSON.parse(execFileSync('python3',['-B','-c',source],{
  cwd:new URL('../',import.meta.url),encoding:'utf8',timeout:15000,
}))

test('Операции в дирхамах и фунтах проходят проверку отчёта, посторонний код отклоняется',()=>{
  assert.doesNotThrow(()=>validate(report))
  const invalid=structuredClone(report)
  invalid.operations[0].currency='BAD'
  assert.throws(()=>validate(invalid))
})

test('Без курса ЦБ сохраняются исходные суммы и валюты',()=>{
  const {items,missing}=inRubles(report.operations)
  assert.equal(items.length,0)
  assert.equal(missing.length,2)
  const page=billing(report)
  assert.match(page,/63\sAED/)
  assert.match(page,/12,50\s£/)
  assert.doesNotMatch(page,/Сумма неизвестна|undefined|NaN/)
  for(const [currency,amount] of [['AED',6300],['GBP',1250]]){
    const [op]=spendingRows(report,{},{currency})
    assert.deepEqual([op.amount,op.currency],[amount,currency])
  }
})
