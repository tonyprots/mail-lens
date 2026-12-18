import test from 'node:test'
import assert from 'node:assert/strict'
import {corrected,canCorrectDate,sealCorrections,loadCorrections} from '../mail_lens/static/corrections.mjs'
import {coverageWarning} from '../mail_lens/static/hub.mjs'
import {reviewYears} from '../mail_lens/static/annual.mjs'
import {moments} from '../mail_lens/static/moments.mjs'
import {shows} from '../mail_lens/static/shows.mjs'
import {journeys} from '../mail_lens/static/journeys.mjs'
import {seal,unseal} from '../mail_lens/static/vault.mjs'

const password='Синтетический пароль 123'
const ticket={id:'ticket-id',kind:'cinema',title:'Пример фильма',status:'review',ticket:true,
  date:'',end:'',booked:'2025-11-02',sources:['letter-id']}
const train={id:'train-id',kind:'train',title:'Поезд в Тулу',status:'planned',date:'2025-11-10',city:'Тула',sources:['train-letter']}
const trip={id:'trip-id',title:'Тула',date:train.date,events:[train.id],sources:train.sources}
const original={mode:'general',asof:'2026-12-03',events:[ticket,train],trips:[trip],operations:[],
  sources:{'letter-id':{date:ticket.booked,domain:'example.org',subject:'Ваш билет'},
    'train-letter':{date:'2025-10-10',domain:'example.org',subject:'Ваш поезд'}}}
const fixes=new Map([[ticket.id,{kind:'date',date:'2026-01-19'}],[trip.id,{kind:'exclude'}]])

test('Билет без даты попадает в свой год, исключённый маршрут исчезает из итогов',()=>{
  const before=structuredClone(original)
  assert.deepEqual(reviewYears(original),['2025'])
  const view=corrected(original,fixes)
  assert.equal(moments(original,{},'2025').memory[0].kind,'wait')
  assert.equal(moments(view,{},'2025').memory,null)
  assert.deepEqual(reviewYears(view),['2026'])
  assert.equal(view.events[0].status,'planned')
  assert.equal(view.trips.length,0)
  assert.deepEqual(original,before)
  assert.equal(corrected(original,new Map()),original)
  assert.match(shows(original,{}, {},true),/Указать дату/)
  assert.match(shows(view,{}, {},true),/Исправить дату/)
  assert.match(journeys(original,{}, {},true),/Исключить поездку/)
  assert.doesNotMatch(shows(view)+journeys(original),/fix-date|exclude-trip/)
})

test('Меняется только одна поездка. Даты и суммы связанных платежей сохраняются',()=>{
  const event={...ticket,status:'changed',date:'2025-12-30',end:'2026-01-02'}
  const raw={...original,events:[event,train],trips:[trip,{...trip,id:'second'}],
    operations:[{id:'payment',amount:12345,event:event.id,date:ticket.booked,event_date:event.date}]}
  const view=corrected(raw,fixes)
  assert.deepEqual(view.trips,[raw.trips[1]])
  assert.equal(moments(view,{},'2025').travel.trips.length,1)
  assert.equal(view.operations,raw.operations)
  assert.equal(view.operations[0].event_date,'2025-12-30')
  assert.equal(view.events[0].end,'2026-01-22')
  assert.equal(view.events[0].status,'changed')
})

test('Отменённые билеты и неподтверждённые догадки не возвращаются. Календарная дата обязательна',()=>{
  for(const event of [{...ticket,status:'cancelled'},{...ticket,ticket:false},train]){
    assert.equal(canCorrectDate(event),false)
    assert.throws(()=>corrected({...original,events:[{...event,id:ticket.id}]},fixes))
  }
  for(const date of ['2025-02-29','2026-04-31','2026-1-11','0000-01-01','',null]){
    assert.throws(()=>corrected(original,new Map([[ticket.id,{kind:'date',date}]])))
  }
})

test('В переносимом файле нет тем, идентификаторов писем и карточек. Сверяем источник и состав маршрута',async()=>{
  const bytes=await sealCorrections(original,fixes,password)
  const plain=await unseal(bytes,password)
  assert.doesNotMatch(JSON.stringify(plain),/letter-id|ticket-id|train-id|trip-id|example\.org|Пример|Тула|Ваш билет|Ваш поезд/)
  assert.deepEqual(plain.decisions.map(fix=>Object.keys(fix)),[['hash','kind','date'],['hash','kind']])
  const restored=await loadCorrections(structuredClone(original),new Map(),bytes,password)
  assert.deepEqual(restored,{changes:fixes,added:2,skipped:0})
  const other=structuredClone(original)
  other.sources['letter-id'].subject='Другое письмо'
  other.events[1].date='2025-11-21'
  assert.deepEqual(await loadCorrections(other,new Map(),bytes,password),{changes:new Map(),added:0,skipped:2})
  const duplicate={...original,events:[ticket,ticket,train]}
  assert.equal((await loadCorrections(duplicate,new Map(),bytes,password)).added,1)
  const conflict=new Map([[ticket.id,{kind:'date',date:'2026-03-19'}]])
  const result=await loadCorrections(original,conflict,bytes,password)
  assert.equal(result.changes.get(ticket.id).date,'2026-03-19')
  assert.equal(result.skipped,1)
  assert.equal(conflict.size,1)
  const cancelled={...original,events:[{...ticket,status:'cancelled'},train]}
  assert.equal((await loadCorrections(cancelled,new Map(),bytes,password)).changes.has(ticket.id),false)
  await assert.rejects(loadCorrections(original,new Map(),bytes,password+'X'))
})

test('Нельзя загрузить обычную копию, повтор правки или посторонние поля',async()=>{
  const fix={kind:'date',date:'2026-08-03',hash:'a'.repeat(64)}
  const report={schema:1,mode:'general',format:'lensfix-1'}
  for(const value of [
    {report:{schema:1,mode:'general',events:[]},decisions:{}},
    {report,decisions:[fix,fix]},
    {report,decisions:[{...fix,subject:'Тема'}]},
    {report,decisions:[{...fix,date:'2026-11-31'}]},
  ]){
    const bytes=await seal(value,password)
    await assert.rejects(loadCorrections(original,new Map(),bytes,password),/списка поправок/)
  }
})

test('Охват незавершённого этапа виден до раскрытия причины остановки',()=>{
  assert.equal(coverageWarning({body_planned:5}),null)
  assert.match(coverageWarning({partial:true}).title,/часть писем/i)
  const warning=coverageWarning({reading_stopped:true,rate_limited:true,body_processed:0,body_requests:1,body_planned:35,
    newsletters_processed:4,newsletters_planned:7,read_status_unknown:16,read_errors:1,resume_available:true,resume_limited:true})
  assert.match(warning.title,/0 из 35/)
  assert.match(warning.reason,/ограничила/)
  assert.doesNotMatch(warning.reason,/0 из 35/)
  assert.doesNotMatch(warning.title,/4 из 7|Ошибок|16/)
  assert.match(warning.resume,/в течение суток.*часть/)
  const stopped=coverageWarning({interrupted:true,examined:57,headers_unique:52,total:50,connection_failed:true})
  assert.match(stopped.title,/52/)
  assert.doesNotMatch(stopped.title,/из 50|57/)
  assert.doesNotMatch(stopped.resume,/в течение суток/)
  assert.match(stopped.reason,/Соединение/)
  const unknown=coverageWarning({partial:true,body_requests:1,body_planned:10})
  assert.doesNotMatch(unknown.title,/1 из 10/)
})

test('Отдельный пропуск остаётся в обзоре без предупреждения в каждой истории',()=>{
  const c={partial:true,body_processed:61,body_planned:61,bodies:60,read_errors:1}
  for(const reason of [{connection_skipped:1},{schema_skipped:1},{}]){
    const warning=coverageWarning({...c,...reason})
    assert.equal(warning.minor,true)
    assert.match(warning.title,/1/)
  }
  for(const issue of [{reading_stopped:true},{unread_stopped:true},{interrupted:true},
    {headers_unique:20,total:100},{body_processed:10},{access_denied:true},{bodies:2,read_errors:59}]){
    assert.equal(coverageWarning({...c,...issue}).minor,false)
  }
  assert.match(coverageWarning({...c,connection_skipped:1}).reason,/связи/)
})

test('В старом снимке сравниваем тексты с планом, без повторов заголовков и сложения разных этапов',()=>{
  const warning=coverageWarning({partial:true,reading_stopped:true,examined:106,total:100,
    newsletters_processed:17,newsletters_planned:17,body_requests:26,resumed:37,bodies:59,body_planned:120})
  assert.match(warning.title,/59 из 120/)
  assert.doesNotMatch(JSON.stringify(warning),/106|100|17|26|37|63|Позже запустите|суток/)
  assert.equal(coverageWarning({header_count_changed:true,headers_unique:102,total:100}),null)
  assert.doesNotMatch(coverageWarning({interrupted:true,examined:106,total:100}).title,/106/)
  const lists=coverageWarning({reading_stopped:true,body_processed:4,body_planned:4,
    newsletters_processed:3,newsletters_planned:7})
  assert.match(lists.title,/3 из 7/)
  assert.doesNotMatch(lists.title,/4 из 4/)
})
