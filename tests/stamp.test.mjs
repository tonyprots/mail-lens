import test from 'node:test'
import assert from 'node:assert/strict'
import {choices,publicFacts,postcard} from '../mail_lens/static/stamp.mjs'
import {assemble} from '../mail_lens/static/annual.mjs'

const hidden='PRIVATE_EXAMPLE'
const data={mail:{received:401,sent:9,senders:[hidden],series:[{received:401,subject:hidden}]},
  travel:{cities:[hidden]},culture:{items:[hidden,hidden]},money:[{net:93939}],sources:[hidden]}

test('Содержание открытки ограничено отмеченными полями',()=>{
  assert.deepEqual(publicFacts(data,[]),{stats:{},series:[]})
  assert.deepEqual(publicFacts(data,['sent','money','sources','travel']),{stats:{sent:9},series:[]})
  const picked=publicFacts(data,['received','sent','tickets','cities','rhythm'])
  assert.deepEqual(picked,{stats:{received:401,sent:9,cities:1,tickets:2},series:[401]})
  for(const portrait of [true,false]){
    const svg=postcard(picked,portrait)
    assert.doesNotMatch(svg,/PRIVATE_EXAMPLE|93939|href=|<image|<script/)
    assert.ok(svg.includes('>401<'))
    assert.ok(svg.includes('height="'+(portrait?1920:1080)+'"'))
  }
})
test('Строки, лишние категории и отрицательные числа не передаются на рисунок',()=>{
  const svg=postcard({stats:{received:hidden,cities:-2,price:93939},series:[hidden]})
  assert.doesNotMatch(svg,/PRIVATE_EXAMPLE|93939|Получено писем|Городов в маршрутах/)
})

const full={
  ...data,
  mail:{...data.mail,daily:[1,0,133,267]},
  travel:{...data.travel,trips:[hidden,hidden],routes:[{origin:hidden,city:hidden,count:2}],nights:6},
  culture:{...data.culture,categories:[{name:'Кино'},{name:'Кино'},{name:'Жанр не указан'},{name:'Театр'}]},
  everyday:{all:[hidden,hidden,hidden],minutes:151,distance:74.8,spent:93939,orderCount:7,
    shops:[{title:hidden,count:7,receipts:26},{title:hidden,count:0,receipts:49}]},
}
const list=choices(full)
const keys=list.map(x=>x.key)

test('У открытки двенадцать разрешённых показателей и отдельный выбор рисунка',()=>{
  assert.equal(list.length,12)
  assert.equal(new Set(keys).size,12)
  assert.deepEqual(publicFacts(full,keys),{stats:{
    received:401,sent:9,activeDays:3,cities:1,routes:2,nights:6,rides:3,hours:2,distance:75,tickets:2,genres:2,orders:7,
  },series:[]})
  assert.deepEqual(publicFacts(full,['rhythm']),{stats:{},series:[401]})
  assert.doesNotMatch(JSON.stringify(list),/PRIVATE_EXAMPLE|93939/)
  assert.deepEqual(choices({mail:{received:0,sent:0,daily:[0]},everyday:{all:[],minutes:0,distance:0,orderCount:0},
    travel:{cities:[],trips:[],routes:[],nights:0},culture:{categories:[{name:'Жанр не указан'}]}}),[])
  assert.deepEqual(choices({everyday:{minutes:'600',distance:'490',orderCount:'12'}}),[])
})

test('Открытка повторяет число поездок на карте, даже если направление одно',()=>{
  const events=['a','b'].map((id,i)=>({
    id,kind:'train',status:'planned',title:'Поезд',date:'2026-03-0'+(i+1),time:'15:00',
    ticket:true,origin:'Москва',city:'Казань',sources:[id],
  }))
  const deck=assemble({mode:'general',asof:'2026-12-10',sources:{a:{date:'2026-01-03'},b:{date:'2026-02-20'}},
    trips:events.map(e=>({id:'trip-'+e.id,events:[e.id]})),events,lists:[],operations:[],subscriptions:[]})
  assert.equal(deck.travel.routes.length,1)
  assert.equal(deck.travel.trips.length,2)
  assert.deepEqual(publicFacts(deck,['routes','cities']).stats,{routes:2,cities:1})
})

test('Годовая история не подменяет заказы чеками и учитывает только известные длительности',()=>{
  const report={mode:'general',asof:'2026-12-10',sources:{},events:[],trips:[],lists:[],operations:[],subscriptions:[],
    marketOrders:[{title:hidden,year:'2026',count:0,receipts:134},{title:hidden,year:'2025',count:11,receipts:21}],
    taxiRides:[{date:'2026-02-02',minutes:66,meters:7300},{date:'2026-02-03'},{date:'2025-12-23',minutes:300,meters:99400}]}
  const values=()=>publicFacts(assemble(report),keys).stats
  assert.deepEqual(values(),{rides:2,hours:1,distance:7})
  report.marketOrders.push({title:hidden,year:'2026',count:4,receipts:65})
  assert.deepEqual(values(),{rides:2,hours:1,distance:7,orders:4})
})

test('В трёх темах и обоих форматах любой набор от 0 до 12 полей умещается на открытке',()=>{
  for(const portrait of [false,true])for(const design of [0,1,2])for(let n=0;n<=12;n++){
    const facts=publicFacts(full,[...keys.slice(0,n),'rhythm'])
    const svg=postcard(facts,portrait,design)
    const height=portrait?1920:1080
    assert.ok(svg.includes(`width="1080" height="${height}" viewBox="0 0 1080 ${height}"`))
    assert.equal((svg.match(/<g data-stat=/g)||[]).length,n)
    assert.doesNotMatch(svg,/PRIVATE_EXAMPLE|93939|undefined|NaN|Infinity|<image|<script|href=|height="-|width="-/)
    for(const [key,value] of Object.entries(facts.stats)){
      assert.ok(svg.includes(`data-stat="${key}"`))
      assert.ok(svg.includes('>'+value.toLocaleString('ru-RU')+'</text>'))
    }
    const points=[...svg.matchAll(/<text x="([\d.]+)" y="([\d.]+)" font-size="([\d.]+)"/g)]
    assert.ok(points.length>=n*2+2)
    for(const [,x,y,size] of points){
      assert.ok(Number(x)>0&&Number(x)<1080&&Number(y)>0&&Number(y)<height)
      assert.ok(Number(size)>0)
    }
  }
})

test('Выбранный ритм меняет каждую тему, а без него распределение писем не раскрывается',()=>{
  const other={...full,mail:{...full.mail,series:[{received:5},{received:396}]}}
  const variants=new Set()
  for(const design of [0,1,2]){
    const make=(input,picked)=>postcard(publicFacts(input,picked),false,design)
    assert.equal(make(full,keys),make(other,keys))
    assert.notEqual(make(full,['rhythm']),make(other,['rhythm']))
    assert.notEqual(make(full,['rhythm']),make(full,[]))
    variants.add(make(full,[]))
    assert.equal(postcard({stats:{price:93939,received:'<script>'},series:[hidden]},false,design),make(full,[]))
  }
  assert.equal(variants.size,3)
  const facts=publicFacts(full,keys)
  assert.equal(postcard(facts,false,42),postcard(facts))
})

test('За пределами выбранной статистики в оттиск не попадут другие числа или служебные поля',()=>{
  const stats={received:74321,rides:58,distance:12456,orders:17}
  const extra={title:hidden,source:hidden,sender:hidden,receipt:hidden,price:93939}
  for(const portrait of [false,true])for(const design of [0,1,2]){
    const render=stats=>postcard({stats,series:[4,28,5]},portrait,design)
    const svg=render(stats)
    assert.match(svg,/<g data-stat="received" data-lead="true">/)
    assert.equal((svg.match(/data-lead=/g)||[]).length,1)
    assert.equal(svg,render({...stats,...extra}))
    assert.equal(svg,postcard({stats,series:[4,28,5],...extra},portrait,design))
    assert.doesNotMatch(svg,/href=|<image|<foreignObject|<script|<style|<animate|<metadata|NaN|undefined|₽/)
    assert.match(svg,/github\.com\/(?!username\/)[\w-]+\/mail-lens/)
    assert.ok(svg.length<100000)
    const ids=[...svg.matchAll(/ id="([^"]+)"/g)].map(m=>m[1])
    assert.equal(ids.length,new Set(ids).size)
    for(const match of svg.matchAll(/url\(([^)]+)\)/g))assert.ok(ids.includes(match[1].slice(1))&&match[1].startsWith('#'))
    assert.doesNotMatch(render({}),/data-lead=|data-stat=/)
    for(const key of keys){
      const card=render({[key]:Number.MAX_SAFE_INTEGER})
      assert.ok(card.includes(`data-stat="${key}" data-lead="true"`))
      assert.ok(card.includes('>'+Number.MAX_SAFE_INTEGER.toLocaleString('ru-RU')+'</text>'))
      assert.equal((card.match(/data-stat=/g)||[]).length,1)
    }
  }
})

test('Порядок сюжетов воспроизводим и не зависит от порядка ключей внутри объекта',()=>{
  const source=Object.freeze(publicFacts(full,[...keys,'rhythm']))
  const reversed=Object.fromEntries(Object.entries(source.stats).reverse())
  for(const design of [0,1,2]){
    const art=postcard(source,true,design)
    assert.equal(postcard({...source,stats:reversed},true,design),art)
    assert.notEqual(postcard(source,false,design),art)
    assert.notEqual(postcard(source,true,(design+1)%3),art)
  }
})
