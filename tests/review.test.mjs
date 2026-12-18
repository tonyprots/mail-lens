import test from 'node:test'
import assert from 'node:assert/strict'
import {assemble,reviewYears,eligible} from '../mail_lens/static/annual.mjs'
import {newStory,wrapped,invitation,shareProject,information} from '../mail_lens/static/wrapped.mjs'
import {dailyHeadline} from '../mail_lens/static/highlights.mjs'
import {esc} from '../mail_lens/static/model.mjs'
import {postcard,projectURL,selectedFacts} from '../mail_lens/static/stamp.mjs'

const report={mode:'general',events:[],trips:[],lists:[],subscriptions:[],operations:[],asof:'2029-01-05',
  profile:{complete:true,months:[{month:'2029-01',received:5,sent:0},{month:'2028-02',received:4,sent:0},
    {month:'2026-03',received:1,sent:2},{month:'2030-01',received:77,sent:0}],
    yearActivity:{year:'2029',daily:[1,1,1,1,1],senders:[]},
    previousActivity:{year:'2028',daily:Array.from({length:366},(_,i)=>i===59||i===60?2:0),senders:[]}}}

test('В январе можно открыть итоги прошлого года и перейти к текущему без смешения дней',()=>{
  assert.deepEqual(reviewYears(report),['2029','2028','2026'])
  const d=assemble(report)
  assert.equal(d.year,'2028')
  assert.equal(d.mail.daily.length,366)
  assert.match(wrapped(d,{...newStory(),id:'days'}),/29 февраля/)
  assert.match(invitation(report,{}),/Мой 2028/)
  const now=assemble(report,{},'2029')
  assert.equal(now.mail.received,5)
  assert.match(dailyHeadline(now.mail),/каждый день/i)
  assert.equal(assemble({...report,asof:'2029-02-01'}).year,'2029')
  const old=assemble(report,{},'2026')
  assert.equal(old.mail.sent,2)
  assert.deepEqual(old.mail.daily,[])
  assert.equal(assemble(report,{},'2027'),null)
  assert.equal(eligible(report,{},'2030'),false)
  assert.equal(assemble({...report,asof:'2026-12-31'}).year,'2026')
})

test('Первые итоги даже в январе показывают только текущий год, без переходов в незавершённый обзор',()=>{
  const first={...report,coverage:{year_preview:true},sources:{old:{date:'2028-12-01'}},
    events:[{id:'a',kind:'cinema',date:'2029-01-03',title:'Кино',status:'planned',sources:['old']}],
    operations:[{id:'b',date:'2029-01-02',title:'Книга',category:'Книги',status:'confirmed',amount:74000,currency:'RUB'}]}
  assert.deepEqual(reviewYears(first),['2029'])
  assert.equal(assemble(first,{},'2028'),null)
  const data=assemble(first)
  assert.equal(data.culture.items[0].source,'old')
  assert.equal(data.combined.net,74000)
  for(const id of data.slides){
    const html=wrapped(data,{...newStory(),id})
    assert.match(html,/Мой 2029/)
    assert.doesNotMatch(html,/wr-period|data-act="(?:wr-jump|wr-shopping|wr-expense|wr-genre|edit)"|К обзору/)
    if(['culture','money'].includes(id))assert.doesNotMatch(information(data,{id}),/data-act="edit"/)
  }
  assert.match(wrapped(data,newStory()),/прошлых лет/)
  assert.equal(assemble({...first,asof:'2031-02-01'}),null)
})

test('Первые итоги объясняют, где появятся действия для рассылок и подписок',()=>{
  const lists=[{id:'one',title:'Журнал',recent:5}]
  const subscriptions=[{id:'two',title:'Музыка',status:'active'}]
  const show=data=>wrapped(assemble({...report,asof:'2029-03-03',...data}),{...newStory(),id:'next'})
  for(const rows of [{lists},{subscriptions},{lists,subscriptions}]){
    const preview=show({...rows,coverage:{year_preview:true}})
    assert.match(preview,/полный отчёт[^.]*отдельн/i)
    assert.doesNotMatch(preview,/wr-jump|Выберите, какие оставить|Проверьте, какие сервисы/)
    assert.equal(preview.includes('отписаться от рассылок'),!!rows.lists)
    assert.equal(preview.includes('проверить подписки'),!!rows.subscriptions)
    const final=show(rows)
    assert.doesNotMatch(final,/полный отчёт/i)
    assert.equal(final.includes('data-act="wr-jump" data-val="lists"'),!!rows.lists)
    assert.equal(final.includes('data-act="wr-jump" data-val="subscriptions"'),!!rows.subscriptions)
  }
})

test('Первый январский снимок без прошлогодней почты и все варианты открыток используют год снимка',()=>{
  const data=assemble({...report,asof:'2027-01-05',profile:{months:[{month:'2027-01',received:3,sent:2}]}})
  assert.equal(data.year,'2027')
  assert.match(wrapped(data,newStory()),/Мой 2027/)
  assert.doesNotMatch(wrapped(data,newStory()),/id="wr-period"/)
  const {facts}=selectedFacts(data,newStory(),0)
  for(let i=0;i<7;i++){
    const svg=postcard(facts,true,i)
    assert.match(svg,/Разбор почты · 2027/)
    assert.doesNotMatch(svg,/2026|undefined/)
    assert.ok(svg.includes(projectURL.slice(8)))
    assert.ok(!postcard({...facts,year:'<PRIVATE>'},false,i).includes('PRIVATE'))
  }
})

test('Финальный экран содержит только публичные ссылки даже без открытки',()=>{
  const data=assemble({...report,profile:null,operations:[{id:'a',title:'PRIVATE',date:'2029-01-05',
    status:'confirmed',amount:11400,currency:'RUB'}]})
  assert.deepEqual(data.slides,['cover','money','project'])
  const html=wrapped(data,{...newStory(),id:'project'})
  assert.equal((html.match(/<a href=/g)||[]).length,2)
  assert.equal((html.match(/rel="noopener noreferrer"/g)||[]).length,2)
  assert.ok(html.includes('href="'+projectURL+'"'))
  assert.match(html,/Канал автора про ИИ/)
  assert.doesNotMatch(html,/Подписаться/i)
  assert.doesNotMatch(html,/PRIVATE|11400|wr-details|mail\.yandex/)
})

test('Поделиться ссылкой не передаёт адрес отчёта, статистику или файлы. Отмена не меняет буфер',async()=>{
  const saved=Object.getOwnPropertyDescriptor(globalThis,'navigator')
  const calls=[],output={hidden:true},main={querySelector:()=>output}
  const api={clipboard:{writeText:async text=>calls.push(text)},share:async value=>calls.push(value)}
  Object.defineProperty(globalThis,'navigator',{configurable:true,value:api})
  try{
    await shareProject(main)
    api.share=async()=>{throw new DOMException('cancel','AbortError')}
    await shareProject(main)
    assert.deepEqual(calls,[{url:projectURL}])
    delete api.share
    await shareProject(main)
    assert.deepEqual(calls,[{url:projectURL},projectURL])
    assert.equal(output.hidden,false)
  }finally{
    if(saved)Object.defineProperty(globalThis,'navigator',saved)
    else delete globalThis.navigator
  }
})

test('Текст письма экранируется один раз, включая кавычки и амперсанд',()=>{
  assert.equal(esc('<a href="x">&\'</a>'),'&lt;a href=&quot;x&quot;&gt;&amp;&#39;&lt;/a&gt;')
  assert.equal(esc(null),'')
})
