import assert from 'node:assert/strict'
import test from 'node:test'
import {directory,leaders,listsPage,unsubscribeTargets} from '../mail_lens/static/hub.mjs'

const source=(date,subject)=>({date,subject,domain:'news.example.org'})
const report={
  asof:'2026-03-19',
  sources:{
    a:source('2026-02-14','Старый выпуск'),
    b:source('2026-03-18','Вчерашний выпуск'),
    c:source('2026-03-12','Мартовский выпуск'),
    d:source('2026-03-17','Билеты <в театр>')
  },
  lists:[{id:'one',title:'Клуб',recent:3,protected:1,last:'2026-03-18',sources:['a','b','d','c']}]
}
const links={a:'999999999',b:'недоступно',c:'123456789',d:'777777777'}
const fallback=/<button data-act="letter" data-val="d"[^>]*>Отписаться в Почте<\/button>/

test('Переход из рассылки открывает последний доступный выпуск по дате',()=>{
  const html=listsPage(report,{}, {},{},links)
  assert.match(html,fallback)
  assert.match(html,/class="hx-example" data-act="letter" data-val="d"[^>]*>Билеты &lt;в театр&gt;/)
  assert.doesNotMatch(html.replaceAll('xmlns="http://www.w3.org/2000/svg"',''),/data-act="unsubscribe"|777777777|999999999|https?:|href=|onclick=/)
  assert.deepEqual(report.lists[0].sources,['a','b','d','c'])
  assert.match(listsPage(report,{}, {query:'Билеты'}, {},links),fallback)
  assert.match(listsPage(report,{}, {scope:'all'}, {},links),fallback)
})

test('Нет доступного оригинала — нет кнопки отписки в Почте',()=>{
  for(const refs of [{},{a:'12'},{a:123456},{a:'https://other.example'},{unrelated:'123456'}]){
    const html=listsPage({...report,mailLinks:links},{},{},{},refs)
    assert.doesNotMatch(html,/Отписаться в Почте|data-act="unsubscribe"/)
  }
})

test('Поиск по рассылкам находит выпуски за первой страницей и ограничивает число видимых совпадений',()=>{
  const lists=Array.from({length:21},(_,i)=>({...report.lists[0],id:String(i),title:'Клуб '+i}))
  const results=(query,limit)=>listsPage({...report,lists},{},{query,limit},{},links,true)
  assert.match(results('Клуб'),/data-act="more-streams"/)
  assert.doesNotMatch(results('Клуб'),/Клуб 20/)
  assert.match(results('Клуб',40),/Клуб 20/)
  assert.match(results('Клуб 20'),/Клуб 20/)
  assert.doesNotMatch(results('Клуб 20'),/data-act="more-streams"/)
})

test('Переход к отправителю и подтверждение для платформы сохраняются',()=>{
  const approved=unsubscribeTargets({...report,optOut:{one:'https://news.example.org/out?id=abc'}})
  const review=unsubscribeTargets({...report,optOutReview:{one:'https://send.sendsay.ru/unsubscribe?token=abc'}})
  assert.equal(approved.one.review,false)
  assert.equal(review.one.review,true)
  for(const targets of [approved,review]){
    const html=listsPage(report,{}, {},targets,links)
    assert.match(html,/data-act="unsubscribe" data-val="one"/)
    assert.match(html,targets.one.review?/Проверить отписку/:/Отписаться ↗/)
    assert.doesNotMatch(html,/Отписаться в Почте|Отписка на|С этого адреса|example.org|sendsay.ru|abc/)
  }
  const rejected=unsubscribeTargets({...report,optOutReview:{one:'https://unrelated.example/unsubscribe'}})
  assert.match(listsPage(report,{}, {},rejected,links),fallback)
})

test('В сервисах виден период подсчёта и есть отдельный переход в рассылки',()=>{
  const p={services:[{title:'Магазин',category:'Покупки',count:30,recent:8,previous:5,last:'2026-03-18'}]}
  const html=directory(p)
  assert.match(html,/уведомления, чеки и\sрассылки/)
  assert.match(html,/data-go="lists"/)
  assert.match(html,/За всё время/)
  assert.match(directory(p,{field:'recent'}),/за последние 90 дней/)
  p.yearActivity={year:'2026',services:[{title:'Площадка',category:'Билеты',count:2,last:'2026-01-03'}]}
  const current=directory(p,{field:'annual'})
  assert.match(current,/За 2026 год/)
  assert.match(current,/data-act="annual-sender"[^>]+>.*Площадка.*<b>2<\/b>/)
  assert.doesNotMatch(current,/Магазин/)
  assert.match(leaders(p,{}).frequent,/Какие сервисы пишут чаще/)
  assert.match(leaders({senders:p.services},{}).frequent,/Кто пишет чаще/)
})
