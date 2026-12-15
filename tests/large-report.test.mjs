import assert from 'node:assert/strict'
import test from 'node:test'
import {validate,validateCollected} from '../mail_lens/static/model.mjs'

const date='2026-05-04'
const empty={schema:1,mode:'general',asof:date,coverage:{unlimited:true},sources:{},
  events:[],trips:[],operations:[],subscriptions:[],lists:[],documents:[]}

test('Полный обзор проверяет каждую запись, включая последнюю за прежним пределом',()=>{
  const keys=Array.from({length:50_001},(_,i)=>i.toString(16).padStart(16,'0'))
  const source={date,subject:'',domain:'service.example',body:true}
  const r={...empty,sources:Object.fromEntries(keys.map(k=>[k,source])),
    events:keys.map(k=>({id:'event-'+k,sources:[k],title:'Билет',kind:'train',status:'planned',
      date,end:'',time:'',city:'Москва',origin:'Тверь'})),
    trips:keys.map(k=>({id:'trip-'+k,sources:[k],events:['event-'+k],date,end:'',city:'Москва',title:'Москва'})),
    operations:keys.map(k=>({id:k,sources:[k],title:'Оплата',status:'confirmed',date,amount:500,
      currency:'RUB',category:'Транспорт',reason:'',action:'',refund_due:'',refund_of:'',event:'event-'+k,event_date:date})),
    cityRides:keys.map(source=>({date,source,mode:'bike',provider:'Прокат',amount:0,currency:'',meters:100,minutes:1})),
    shopRecords:keys.map(k=>({sources:[k],date,kind:'order',title:'Магазин',status:'ordered',
      summary:'',category:'Покупки',currency:'',amount:null}))}
  assert.doesNotThrow(()=>validateCollected(r))
  assert.throws(()=>validate(r))
  r.operations.at(-1).event='event-ffffffffffffffff'
  assert.throws(()=>validateCollected(r))
})

test('Данные файла не могут отключить защиту импорта',()=>{
  const market={year:'2026',title:'Магазин',count:1,receipts:1}
  const r={...empty,live:true,collected:true,marketOrders:Array(2001).fill(market)}
  assert.throws(()=>validate(r))
  assert.doesNotThrow(()=>validateCollected(r))
  const doc={received:date,title:'Документ',attachment:false,status:'review'}
  const key='0123456789abcdef'
  const health={...empty,mode:'health',sources:{[key]:{date,domain:'',subject:'',body:false}},
    documents:Array.from({length:50_001},(_,i)=>({...doc,id:i.toString(16).padStart(16,'0'),sources:[key]}))}
  assert.throws(()=>validateCollected(health))
})
