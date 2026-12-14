import test from 'node:test'
import assert from 'node:assert/strict'
import {rate,rateStart,rateEnd} from '../mail_lens/static/cbr.mjs'
import {inRubles} from '../mail_lens/static/exchange.mjs'

const nextDay=new Date(Date.parse(rateEnd)+86400000).toISOString().slice(0,10)

test('Действующий курс на выходных и в первый понедельник совпадает с последней публикацией ЦБ',()=>{
  const values=day=>['USD','EUR'].map(code=>rate(code,day))
  assert.deepEqual(values('2026-12-11'),[827717,900556])
  for(const date of ['2026-12-12','2026-12-13','2026-12-14']){
    assert.deepEqual(values(date),[827937,898726])
  }
  assert.deepEqual(values('2026-12-15'),[834818,903273])
  assert.deepEqual(values('2026-01-01'),[782267,920938])
  assert.deepEqual(values('2026-01-12'),values('2026-01-01'))
  assert.notDeepEqual(values('2026-01-13'),values('2026-01-12'))
})

test('Нет экстраполяции за пределы покрытия или пересчёта неизвестной валюты',()=>{
  assert.equal(rateStart,'2008-01-01')
  assert.ok(rateEnd>='2026-12-15')
  assert.equal(rate('USD',rateStart),245462)
  assert.equal(rate('EUR',rateStart),359332)
  assert.equal(rate('RUB',rateEnd),10000)
  for(const day of ['2007-12-31',nextDay,'2026-02-29','2026-04-31','2026-13-01','2026-2-03',
                    '2026-03-01T00:00:00Z',null,NaN,new Date()])assert.equal(rate('USD',day),null)
  for(const code of ['GBP','BYN','usd','',null,undefined,'toString'])assert.equal(rate(code,rateEnd),null)
})

test('Покупка и возврат сразу за границей таблицы остаются видны в исходной валюте',()=>{
  const missing=[
    {date:nextDay,currency:'USD',amount:1575},
    {date:nextDay,currency:'EUR',amount:-526},
  ]
  const rub={date:nextDay,currency:'RUB',amount:230}
  assert.deepEqual(inRubles([...missing,rub]),{items:[rub],missing,converted:0})
})

test('На каждый день, включая 29 февраля, обе котировки выражены целыми единицами',()=>{
  let n=0
  for(let t=Date.parse(rateStart);t<=Date.parse(rateEnd);t+=86400000){
    const day=new Date(t).toISOString().slice(0,10)
    for(const code of ['USD','EUR']){
      const value=rate(code,day)
      assert.ok(Number.isSafeInteger(value)&&value>0)
    }
    n++
  }
  assert.equal(n,1+(Date.parse(rateEnd)-Date.parse(rateStart))/86400000)
})
