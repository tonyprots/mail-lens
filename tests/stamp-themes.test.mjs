import test from 'node:test'
import assert from 'node:assert/strict'
import {assemble} from '../mail_lens/static/annual.mjs'
import {designsFor,selectionFor,selectedFacts,postcard} from '../mail_lens/static/stamp.mjs'
import {newStory,wrapped,stampOptions} from '../mail_lens/static/wrapped.mjs'

// Одинаковые показатели с разной личной информацией должны дать побайтово одинаковые открытки.
function synthetic(tag){
  const record={title:tag,subject:tag,body:tag,provider:tag,venue:tag,address:tag,
    sender:tag+'@example.invalid',url:'https://example.invalid/'+tag,source:tag,amount:98473109}
  const rows=n=>Array(n).fill(record)
  return {
    year:'2026',slides:['stamp'],mail:{received:51,sent:13,daily:[12,0,39],series:[{received:12},{received:39}],senders:rows(3)},
    travel:{cities:rows(4),trips:rows(3),nights:7},
    everyday:{all:rows(5),timeCount:5,distanceCount:5,minutes:188,distance:32.7,orderCount:16,
      shops:[{...record,count:10,receipts:21},{...record,title:tag+'2',count:6,receipts:8}]},
    city:{rides:rows(9)},
    culture:{items:rows(8),categories:[{name:tag},{name:tag},{name:tag+'2'},{name:'Жанр не указан'}]},
    money:rows(2),sources:rows(1),documents:rows(1),mailLinks:{[tag]:'54321098765'},
  }
}
const full=synthetic('PRIVATE_SYNTHETIC')
const scoped={
  3:{cities:4,routes:3,nights:7},
  4:{orders:16,shops:2},
  5:{rides:5,hours:3,distance:33,cityRides:9},
  6:{tickets:8,genres:2},
}
const indices=[0,3,4,5,6,1,2]
const story=(design=0)=>({...newStory(),id:'stamp',design})
const designs=html=>[...html.matchAll(/data-act="wr-design" data-val="(\d+)"/g)].map(m=>Number(m[1]))
const cards=html=>[...html.matchAll(/<img src="data:image\/svg\+xml;charset=utf-8,([^"]+)"/g)].map(m=>decodeURIComponent(m[1]))
const fields=svg=>[...svg.matchAll(/data-stat="(\w+)"/g)].map(m=>m[1]).sort()

const print=(data,index,keys)=>postcard(selectedFacts(data,{themes:{[index]:keys}},index).facts,true,index)

test('Ежедневные письма с начала года и за весь год требуют полного календаря до даты отчёта',()=>{
  const mail={received:31,complete:true,through:'2026-01-31',daily:Array(31).fill(1)}
  const card=(changes={})=>print({mail:{...mail,...changes}},0,['activeDays'])
  assert.match(card(),/каждый день с начала года/)
  assert.match(card({received:365,through:'2026-12-31',daily:Array(365).fill(1)}),/каждый день весь год/)
  for(const change of [{complete:false},{through:'2026-02-01'},{received:34},{daily:[0,2,...mail.daily.slice(2)]}]){
    assert.doesNotMatch(card(change),/каждый день|весь год/)
  }
  assert.doesNotMatch(print({mail},0,['received']),/каждый день|максимум за день/)
})

test('Покупки показывают известные магазины и единственный пиковый месяц. Чеки не меняют результат',()=>{
  const april=[1,0,0,4,...Array(8).fill(0)]
  const shop=(title,months=april)=>({title,count:5,receipts:312,months})
  const data=(months,through='2026-12-01')=>({mail:{through},everyday:{orderCount:10,
    shops:[shop('Wildberries',months),shop('PRIVATE_SYNTHETIC')]}})
  assert.match(print(data(),4),/Wildberries/)
  assert.match(print(data(),4),/апреле — 8 заказов/)
  assert.doesNotMatch(print(data(),4),/PRIVATE_SYNTHETIC|>312<|https?:\/\/(?!www.w3.org)/)
  assert.doesNotMatch(print(data(),4,['shops']),/Wildberries|апреле/)
  assert.doesNotMatch(print(data(),4,['orderPeak']),/Wildberries|data-stat=/)
  for(const sample of [data([1]),data([4,0,0,1,...Array(8).fill(0)]),data(april,'2026-02-01'),data(Array(12).fill(1))])
    assert.doesNotMatch(print(sample,4),/Больше всего/)
})

test('Участки в поездках считают по направлениям с повторами, километры зависят от координат',()=>{
  const leg={origin:'Казань',city:'Москва',kind:'train',count:2}
  const travel=city=>({travel:{trips:[{}],routes:[leg,{...leg,city,kind:'flight',count:1}]}})
  const art=print(travel('Калуга'),3)
  assert.match(art,/1 перелёт/)
  assert.match(art,/2 поездки на поезде/)
  assert.match(art,/по прямой между городами/)
  assert.doesNotMatch(art,/Москва|Казань|Калуга/)
  assert.doesNotMatch(print(travel('PRIVATE_SYNTHETIC'),3),/между городами|PRIVATE_SYNTHETIC/)
  assert.doesNotMatch(print(travel('Москва'),3,['routes']),/на поезде|перелёт|между городами/)
})

test('У такси медиана мало зависит от длинной поездки. При малом охвате и равенстве пиков выводы скрыты',()=>{
  const taxi=(minutes,hours)=>({everyday:{all:minutes.map(minutes=>({minutes})),hours}})
  const a=taxi([7,13,16,24,280],[0,2,0,3])
  const svg=print(a,5)
  assert.match(svg,/16 минут/)
  assert.match(svg,/Вечером — 3 поездки на такси/)
  assert.doesNotMatch(print(a,5,['rides']),/минут|Вечером/)
  assert.doesNotMatch(print(taxi([8,10,12,0,0],[0,2,0,2]),5),/минут|Вечером|Утром/)
  assert.doesNotMatch(print(taxi([8,10,12,18,0],[0,0,0,3]),5),/Вечером/)
  assert.match(print({city:{rides:[{},{}],modes:[{mode:'bike',count:2}]}},5),/велопоездки/)
})

test('Для афиши и магазинов подпись берётся только из словаря. Выключенные подробности исчезают из SVG',()=>{
  const data={culture:{items:[{},{}],categories:[{name:'Театр',count:1},{name:'PRIVATE_SYNTHETIC',count:1}]}}
  assert.match(print(data,6),/Театр/)
  assert.doesNotMatch(print(data,6),/PRIVATE_SYNTHETIC/)
  assert.doesNotMatch(print(data,6,['tickets','genres']),/Театр|PRIVATE_SYNTHETIC/)
  const row={id:'<script>',count:5}
  for(const i of [4,6]){
    const art=postcard({stats:{},extra:{programme:[row],brands:[row],orderPeak:row}},true,i)
    assert.doesNotMatch(art,/script|undefined|NaN|data-detail=/)
  }
})

test('В галерее есть только темы с показателями. Номера тем сохраняются при пропусках',()=>{
  const base={mail:{sent:1},slides:['stamp']}
  const pieces=[
    {travel:{trips:[{}],cities:[]}},
    {everyday:{orderCount:1}},
    {city:{rides:[{}]}},
    {culture:{items:[{}]}},
  ]
  for(let mask=0;mask<16;mask++){
    const data={...base},expected=[0]
    pieces.forEach((piece,i)=>{
      if(mask&(1<<i)){
        Object.assign(data,piece)
        expected.push(3+i)
      }
    })
    expected.push(1,2)
    assert.deepEqual(designsFor(data).map(d=>d.i),expected)
    const state=story(6)
    const html=wrapped(data,state)
    assert.deepEqual(designs(html),expected)
    assert.equal(state.design,expected.includes(6)?6:0)
    assert.equal(cards(html).length,expected.length)
    assert.equal((html.match(/class="wr-choice wr-preview"/g)||[]).length,1)
  }
  const empty={...base,travel:{cities:[],trips:[],nights:0},everyday:{all:[],orderCount:0,minutes:0,distance:0},
    city:{rides:[]},culture:{items:[],categories:[{name:'Жанр не указан'}]}}
  assert.deepEqual(designs(wrapped(empty,story())),[0,1,2])
})

test('Чеки без заказа, прошлогодние покупки и уведомления о парковке не открывают темы',()=>{
  const report={mode:'general',asof:'2026-12-14',events:[],trips:[],lists:[],subscriptions:[],operations:[],
    sources:{s:{date:'2026-05-01'}},profile:{months:[{month:'2026-04',received:5,sent:0}]},
    cityMentions:[{source:'s',mode:'bike',provider:'Lime'}],
    marketOrders:[{title:'A',year:'2026',count:0,receipts:94},{title:'B',year:'2025',count:7,receipts:8}]}
  assert.deepEqual(designs(wrapped(assemble(report),story())),[0,1,2])
  report.marketOrders.push({title:'C',year:'2026',count:2,receipts:5})
  const data=assemble(report)
  assert.deepEqual(designs(wrapped(data,story(4))),[0,4,1,2])
  assert.deepEqual(selectedFacts(data,story(4),4).facts,{year:'2026',stats:{orders:2,shops:1},series:[]})
})

test('История 9:16 начинается с почты, путешествий и покупок. Нет почты — первая доступная тема',()=>{
  const state=story()
  const html=wrapped(full,state)
  assert.equal(state.format,1)
  assert.equal(state.design,0)
  assert.deepEqual(selectedFacts(full,state,0).facts,
    {year:'2026',stats:{received:51,sent:13,activeDays:2},series:[12,39],extra:{mailPeak:39}})
  assert.match(html,/Выбрать данные · 5 из 5/)
  const gallery=cards(html)
  assert.deepEqual(designs(html),indices)
  for(const i of indices){
    const {facts}=selectedFacts(full,state,i)
    if(i>=3)assert.deepEqual(facts,{year:'2026',stats:scoped[i],series:[]})
    assert.ok(gallery[indices.indexOf(i)]===postcard(facts,true,i,0),'Исходный кадр '+i)
  }
  const small=story()
  const noMail={slides:['stamp'],mail:{},city:{rides:[{}]}}
  assert.deepEqual(designs(wrapped(noMail,small)),[5,1,2])
  assert.equal(small.design,5)
  assert.deepEqual(selectedFacts(noMail,small,5).facts.stats,{cityRides:1})
})

test('Все сочетания флажков тематической открытки, включая пустой набор, замкнуты внутри темы',()=>{
  for(const design of [3,4,5,6]){
    const keys=Object.keys(scoped[design])
    assert.deepEqual(selectionFor(full,design).map(o=>o.key).sort(),[...keys].sort())
    for(let mask=0;mask<1<<keys.length;mask++){
      const selected=keys.filter((k,i)=>mask&(1<<i))
      const state={...story(design),selected:['sent'],themes:{[design]:[...selected,'received','rhythm','amount','sender']}}
      const stats=Object.fromEntries(selected.map(k=>[k,scoped[design][k]]))
      const {facts}=selectedFacts(full,state,design)
      assert.deepEqual(facts,{year:'2026',stats,series:[]})
      const controls=stampOptions(full,state)
      assert.deepEqual([...controls.matchAll(/data-print="(\w+)" checked/g)].map(m=>m[1]).sort(),selected.sort())
      assert.doesNotMatch(controls,/PRIVATE_SYNTHETIC|data-print="(?:received|rhythm|amount|sender)"/)
      for(const portrait of [true,false]){
        const svg=postcard(facts,portrait,design)
        assert.deepEqual(fields(svg),selected)
        for(const count of Object.values(stats))assert.match(svg,new RegExp('>'+count+'(?:\\s|<)'))
      }
    }
  }
})

test('Общие и тематические флажки независимы при переходе между карточками и смене формата',()=>{
  const state={...story(),themes:{0:['sent'],1:['cities'],2:['received'],3:['routes'],4:[],5:['cityRides'],6:['genres']}}
  const expected=[['sent'],['routes'],[],['cityRides'],['genres'],['cities'],['received']]
  for(const i of [3,4,5,6,0,2,1,3]){
    state.design=i
    state.format=1-state.format
    const html=wrapped(full,state)
    const gallery=cards(html)
    assert.deepEqual(gallery.map(fields),expected)
    assert.equal((html.match(/aria-description=/g)||[]).length,Number(i!==4))
    for(const svg of gallery)assert.ok(svg.includes('width="1080" height="'+(state.format?1920:1080)+'"'))
    assert.doesNotMatch(gallery[3],/такси|км на такси/)
    assert.doesNotMatch(gallery[2],/магазин|заказов/)
  }
})

test('Семь открыток не содержат адресов, мест, цен, заказов, текстов писем и внешних ресурсов',()=>{
  const other=synthetic('SECOND_EXAMPLE')
  for(const i of indices){
    const state={...story(i),selected:selectionFor(full,0).map(o=>o.key)}
    assert.deepEqual(selectedFacts(full,state,i),selectedFacts(other,state,i))
    const html=wrapped(full,state)
    assert.ok(html===wrapped(other,state),'Изменились данные активного превью '+i)
    assert.doesNotMatch(decodeURIComponent(html),/PRIVATE_SYNTHETIC|example\.invalid|54321098765|98473109|984\s?731|₽/)
    const {facts}=selectedFacts(full,state,i)
    const contaminated={...facts,stats:{...facts.stats,sender:'PRIVATE_SYNTHETIC',amount:98473109},source:'PRIVATE_SYNTHETIC'}
    const svg=postcard(facts,true,i)
    assert.ok(postcard(contaminated,true,i)===svg,'Лишнее поле на открытке '+i)
    assert.doesNotMatch(svg,/<(?:script|image|foreignObject|style|metadata|animate)\b|href=|url\((?!#)/i)
    assert.doesNotMatch(svg,/Неофициальный проект/)
    assert.match(svg,/Разбор почты · 2026/)
  }
})

test('В обоих форматах анимация сохраняет подписи, числа и размер. Конец цикла совпадает с печатным кадром',()=>{
  for(const portrait of [true,false])for(const i of indices){
    const {facts}=selectedFacts(full,story(i),i)
    const frame=t=>postcard(facts,portrait,i,t)
    const start=frame()
    const text=svg=>[...svg.matchAll(/<text\b[^>]*>([^<]*)<\/text>/g)].map(m=>m[1])
    for(const phase of [0,1,2,NaN,Infinity])assert.ok(start===frame(phase),'Исходный кадр '+i)
    const frames=[start,...[.125,.25,.625,.875].map(frame)]
    assert.ok(new Set(frames).size>=3,'Открытка должна меняться между кадрами '+i)
    for(const svg of frames){
      assert.deepEqual(text(svg),text(start))
      assert.deepEqual(fields(svg),[...Object.keys(facts.stats),...(i===0?['mailPeak']:[])].sort())
      assert.ok(svg.includes('viewBox="0 0 1080 '+(portrait?1920:1080)+'"'))
      assert.doesNotMatch(svg,/PRIVATE_SYNTHETIC|NaN|undefined|Infinity|height="-|width="-|<script/)
    }
  }
})
