import {daily,firstDay,lastDay} from './cbrdata.mjs'

export const rateStart=firstDay
export const rateEnd=lastDay
const epoch=Date.parse(rateStart)

export function rate(code,date){
  if(typeof date!=='string'||!/^\d{4}-\d\d-\d\d$/.test(date)||date<rateStart||date>rateEnd)return null
  const time=Date.parse(date)
  if(!Number.isFinite(time)||new Date(time).toISOString().slice(0,10)!==date)return null
  if(code==='RUB')return 10000
  if(code!=='USD'&&code!=='EUR')return null
  const day=(time-epoch)/86400000
  return daily[day*2+(code==='EUR'?1:0)]||null
}
