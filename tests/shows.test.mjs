import test from 'node:test'
import assert from 'node:assert/strict'
import {latestShow,shows,titleOf} from '../mail_lens/static/shows.mjs'

const event={id:'a',kind:'cinema',title:'Фильм «Снег»',show_kind:'Кино',ticket:true,venue:'Экран',status:'review',date:'',booked:'2020-03-01',sources:['s']}
const upcoming={...event,id:'b',kind:'culture',title:'Круг',venue:'<script>',status:'planned',date:'2026-12-01',show_kind:'Театр'}
const report={asof:'2026-06-01',events:[event,upcoming]}

test('В приоритете предстоящие события',()=>{
  assert.equal(latestShow(report).title,'Круг')
  const s=shows(report)
  assert.ok(s.includes('Ближайшее событие')&&s.includes('&lt;script&gt;')&&!s.includes('<script>'))
  assert.match(s,/data-act="letter"/)
  assert.doesNotMatch(s,/data-act="(?:edit|show-restore)"|Изменить/)
  const hidden=shows(report,{b:{mark:'gift'}})
  assert.match(hidden,/data-act="show-restore" data-val="b">Вернуть в афишу/)
  assert.doesNotMatch(hidden,/data-act="edit"/)
  assert.doesNotMatch(s,/data-act="show-year"/)
  assert.match(s,/data-act="show-kind"/)
})
test('Билет без даты с известным названием не создаёт год и остаётся в отдельном списке',()=>{
  const s=shows(report,{},{year:'2020'})
  const [main,pending]=s.split('data-id="sh-undated"')
  assert.match(main,/Круг/)
  assert.match(main,/1\sсобытие/)
  assert.doesNotMatch(main,/data-val="2020"|2020\sгод|Снег/)
  assert.match(pending,/Письмо от/)
  assert.match(pending,/Снег/)
  assert.match(pending,/data-act="letter"/)
  assert.doesNotMatch(shows(report,{},{kind:'Театр'}),/Снег/)
})
test('Неотмеченные билеты не становятся посещениями',()=>{
  assert.doesNotMatch(shows(report),/Посещений отмечено/)
  assert.match(shows(report,{b:{mark:'visited'}}),/Посещений отмечено/)
  assert.doesNotMatch(shows(report,{a:{mark:'visited'}}),/Посещений отмечено/)
  assert.equal(latestShow(report,{a:{mark:'missed'},b:{mark:'gift'}}),null)
  assert.equal(latestShow({events:[]}),null)
})


test('Письмо без названия и даты остаётся доступным отдельно от статистики',()=>{
  const receipt={...event,id:'c',title:'Электронный билет',specific:false}
  const data={...report,events:[...report.events,receipt]}
  assert.ok(shows(data).includes('Билеты без даты события · 2'))
  assert.match(shows(data),/1\sсобытие/)
  assert.match(shows(data,{c:{mark:'visited'}}),/1\sсобытие/)
  assert.equal(latestShow({...report,events:[receipt]}),null)
})

test('После исключения единственного билета фильтр по исчезнувшему году сбрасывается',()=>{
  const html=shows(report,{b:{mark:'gift'}},{year:'2026',kind:'Театр'})
  assert.doesNotMatch(html,/sh-summary|sh-overview|sh-date/)
  assert.match(html,/Билеты без даты события · 1/)
  assert.match(html,/Фильм «Снег»/)
  assert.doesNotMatch(html,/Ближайшее событие/)
})

test('День недели определяется датой события и не подменяется датой письма',()=>{
  const first={...upcoming,date:'2026-11-24',show_kind:'Кино'}
  const second={...upcoming,id:'c',date:'2026-12-01'}
  const html=shows({...report,events:[first,second,{...event,kind:'culture',show_kind:'Концерты'}]})
  assert.match(html,/вторник \(2 из 2\)/)
  assert.match(html,/ноября/)
  assert.doesNotMatch(shows({...report,events:[event]}),/sh-date/)
})

test('Жанр форума остаётся в статистике, название берём из билета, когда оно известно',()=>{
  const forum={...upcoming,show_kind:'Форумы',title:'Форумы',specific:false}
  assert.equal(titleOf(forum),'Билет на форум')
  assert.equal(titleOf({...forum,title:'Города будущего',specific:true}),'Города будущего')
  assert.match(shows({...report,events:[forum]}),/data-act="show-kind" data-val="Форумы"/)
})
