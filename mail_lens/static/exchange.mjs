import {rate} from './cbr.mjs'

// Считаем в копейках. Возврат пересчитываем по дате возврата, с тем же правилом округления.
export function inRubles(rows){
  const items=[],missing=[]
  let converted=0
  for(const row of rows){
    if(row.currency==='RUB'){items.push(row);continue}
    const quote=rate(row.currency,row.date)
    if(!quote){missing.push(row);continue}
    const cents=BigInt(Math.abs(row.amount))
    const amount=Math.sign(row.amount)*Number((cents*BigInt(quote)+5000n)/10000n)
    items.push({...row,amount,currency:'RUB',originalAmount:row.amount,originalCurrency:row.currency})
    converted++
  }
  return {items,missing,converted}
}
