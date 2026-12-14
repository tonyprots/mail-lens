import test from 'node:test'
import assert from 'node:assert/strict'
import {moments} from '../mail_lens/static/moments.mjs'

const hotel={id:'stay',kind:'hotel',city:'Казань',date:'2026-05-08',end:'2026-05-10',
  title:'Отель у реки',status:'planned',sources:['stay']}
const train={id:'leg',kind:'train',origin:'Москва',city:'Казань',date:'2026-05-07',
  end:'2026-05-08',title:'Поезд',status:'planned',sources:['leg']}
const play={id:'play',kind:'culture',city:'Казань',date:'2026-05-09',time:'19:30',title:'Буря',
  show_kind:'Театр',venue:'Сцена',status:'changed',sources:['update','play']}
function sample(events,links=[]){
  const sources={stay:{date:'2026-04-04'},play:{date:'2026-04-01'},
    update:{date:'2026-05-01'},leg:{date:'2026-04-03'}}
  for(const e of events)for(const id of e.sources)sources[id]??={date:e.date}
  return {events,sources,asof:'2026-12-13',trips:links.map((events,i)=>({id:'j'+i,events}))}
}

test('Отдельное письмо о спектакле совпало с одним пребыванием. Даты писем и событий не смешиваются',()=>{
  const report=sample([hotel,play,train],[['stay','leg']])
  const original=structuredClone(report)
  const {travel,memory,culture}=moments(report,{play:{mark:'visited'}})
  assert.equal(travel.nights,2)
  assert.equal(culture.visited,1)
  assert.deepEqual(culture.venues,[{name:'Сцена',count:1}])
  assert.deepEqual(culture.categories,[{name:'Театр',count:1}])
  const episode=memory[0]
  assert.equal(episode.kind,'weekend')
  assert.equal(episode.days,36)
  assert.deepEqual(episode.items.map(x=>x.id),['leg','stay','play'])
  assert.deepEqual(episode.letters.map(x=>x.source),['play','leg','stay'])
  assert.deepEqual(episode.letters[0].sources,['play','update'])
  assert.equal(episode.letters[0].booked,'2026-04-01')
  assert.deepEqual(report,original)
})

test('Неявная связь не склеивает пересекающиеся поездки, чужие города и дни до приезда',()=>{
  const otherStay={...hotel,id:'other',sources:['other']}
  for(const report of [
    sample([play,hotel,otherStay],[['stay'],['other']]),
    sample([{...play,city:'Москва'},hotel],[['stay']]),
    sample([{...play,date:'2026-05-07'},train,hotel],[['stay','leg']]),
    sample([play,train],[['leg']]),
  ]){
    const r=moments(report)
    assert.ok(!r.memory?.some(m=>m.items.some(e=>e.id==='play')&&m.items.length>1))
    assert.equal(r.culture.visited,0)
  }
})

test('Два пассажира остаются разными билетами, но не удваивают участок пути. Повторный маршрут даёт новый эпизод',()=>{
  const passenger={...train,id:'other',sources:['other']}
  const another={...train,id:'next',date:'2026-06-07',end:'2026-06-08',sources:['next']}
  const report=sample([train,passenger,another],[['leg','other'],['next']])
  const {travel,memory}=moments(report)
  assert.equal(travel.routes.length,1)
  assert.equal(travel.routes[0].count,2)
  assert.deepEqual(travel.cities,[{name:'Казань',count:2}])
  assert.equal(travel.items.length,3)
  assert.equal(memory[0].kind,'return')
  assert.equal(memory[0].days,31)
  assert.equal(moments(report,{next:{mark:'missed'}}).travel.routes[0].count,1)
})

test('Исключения и отмены меняют все сводки. Отсутствие дат, писем или подробностей не создаёт воспоминаний',()=>{
  const report=sample([train,play,hotel],[['stay','leg','play']])
  const empty={travel:null,memory:null,culture:null}
  assert.deepEqual(moments(report,{leg:{mark:'gift'},stay:{mark:'missed'},play:{mark:'gift'}}),empty)
  assert.deepEqual(moments({profile:{}}),empty)
  assert.deepEqual(moments({...report,mode:'health'}),empty)
  assert.deepEqual(moments({...report,sources:{}}),empty)
  assert.deepEqual(moments(report,{},'2025'),empty)
  for(const edit of [{status:'cancelled'},{status:'review'},{date:''},{date:'2026-12-14'},{date:'2027-01-03'}]){
    assert.deepEqual(moments(sample([{...play,...edit}]),{play:{mark:'visited'}}),empty)
  }
})

test('Считаем только прошедшие ночи без завышения при пересекающихся бронях',()=>{
  const second={...hotel,id:'second',sources:['second'],date:'2026-05-09',end:'2026-05-20'}
  const report=sample([hotel,second],[['stay'],['second']])
  assert.equal(moments({...report,asof:'2026-05-11'}).travel.nights,3)
})

test('Для пары встречных билетов учитывается дата прибытия. Связанный сюжет важнее одиночного ожидания',()=>{
  const flight={...train,id:'out',kind:'flight',city:'Istanbul',date:'2026-03-03',end:'2026-03-04',sources:['out']}
  const back={...flight,id:'back',city:'Москва',origin:'Стамбул',date:'2026-03-08',end:'',sources:['back']}
  const tour={...play,id:'tour',kind:'excursion',city:'Стамбул',date:'2026-03-05',sources:['tour']}
  const report=sample([flight,back,tour,hotel,play],[['stay','play'],['out','back']])
  report.sources.out.date='2026-01-03'
  const {memory}=moments(report,{play:{mark:'star'}})
  assert.equal(memory[0].city,'Казань')
  assert.deepEqual(memory[1].items.map(e=>e.id),['out','tour','back'])
  assert.equal(memory[1].days,59)
})

test('Долгое ожидание может начаться в предыдущем году. Подтверждение после сеанса не даёт отрицательного ожидания',()=>{
  const report=sample([play])
  report.sources.play.date='2025-12-31'
  report.sources.play.subject='Не включать в итог'
  const {memory}=moments(report)
  assert.equal(memory[0].kind,'wait')
  assert.equal(memory[0].days,129)
  assert.ok(!JSON.stringify(memory).includes('Не включать'))
  report.sources.play.date=report.sources.update.date='2026-05-11'
  assert.equal(moments(report).memory,null)
})
