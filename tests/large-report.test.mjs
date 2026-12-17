import assert from 'node:assert/strict'
import test from 'node:test'
import {validate,validateCollected,validateCopy} from '../mail_lens/static/model.mjs'
import {seal,unseal,VaultError} from '../mail_lens/static/vault.mjs'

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

test('Копия с историей более 2 000 магазинов открывается с пометками, обычный импорт остаётся ограничен',async()=>{
  const key='0123456789abcdef'
  const report={...empty,sources:{[key]:{date,subject:'',domain:'service.example',body:false}},
    events:[{id:'event-'+key,sources:[key],title:'Билет',kind:'cinema',date,status:'planned',
      end:'',time:'',city:'',origin:''}],
    marketOrders:Array.from({length:2001},(_,i)=>({year:'2026',title:'Магазин '+i,count:1,receipts:1}))}
  const decisions={['event-'+key]:{mark:'star'}}
  const pass='Зимний пейзаж с ёлкой'.normalize('NFD')
  validateCollected(report,decisions)
  assert.throws(()=>validate(report,decisions))
  const file=await seal({report,decisions},pass,validateCopy)
  const copy=await unseal(file,pass)
  validateCopy(copy.report,copy.decisions)
  assert.deepEqual(copy,{report,decisions})
  report.marketOrders.at(-1).count=-1
  await assert.rejects(seal({report,decisions},pass,validateCopy))
  report.marketOrders=Array(50_001).fill(report.marketOrders[0])
  await assert.rejects(seal({report,decisions},pass,validateCopy),VaultError)
})
