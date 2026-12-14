import assert from 'node:assert/strict'
import test from 'node:test'
import {journeys,momentMap} from '../mail_lens/static/journeys.mjs'

const flight={id:'flight',kind:'flight',origin:'Лондон',city:'Рим',date:'2026-03-01',status:'planned',title:'Перелёт'}
const train={id:'train',kind:'train',origin:'Париж',city:'Берлин',date:'2026-05-01',status:'planned',title:'Поезд'}
const items=[flight,train]
const story=items.map(e=>({city:e.city,items:[e]}))
const trips=items.map(e=>({city:e.city,date:e.date,events:[e.id]}))
const maps=journeys({events:items,trips,asof:'2026-11-12'}).match(/<svg class="jr-map-[\s\S]*?<\/svg>/g)
const shore=svg=>svg.match(/<path class="jr-shore" d="([^"]*)"[^>]*\/>/)?.[1]

test('В истории года и поездках одна заливка суши, поверх неё только линии маршрутов и города',()=>{
  assert.equal(maps.length,2)
  for(const svg of [...maps,momentMap(story,610,375),momentMap(story,368,260)]){
    assert.equal((svg.match(/class="jr-shore"/g)||[]).length,1)
    assert.equal((svg.match(/<path /g)||[]).length,3)
    assert.match(svg,/fill="var\(--jr-land\)" fill-rule="evenodd"/)
    assert.doesNotMatch(svg,/--jr-visited|--jr-border|journey-country/)
    assert.match(svg,/stroke="var\(--teal\)"/)
    assert.match(svg,/stroke-dasharray="6 6"/)
    assert.match(svg,/<circle/)
    assert.match(svg,/<text /)
    for(const city of ['Париж','Берлин','Лондон','Рим'])assert.ok(svg.includes(city))
  }
})

test('При смене страны назначения силуэт берега не меняется',()=>{
  const svg=momentMap(story,670,312)
  const reverse=items.map(e=>({city:e.origin,items:[{...e,city:e.origin,origin:e.city}]}))
  assert.ok(shore(svg))
  assert.equal(shore(svg),shore(maps[0]))
  assert.equal(shore(svg),shore(momentMap(reverse,670,312)))
})

test('В контуре суши нет пар смежных рёбер и замыканий через соседнюю страну',()=>{
  const points=['Лиссабон','Владивосток','Кейптаун','Рейкьявик','Мехико','Токио']
  const shape=shore(momentMap(points.map(city=>({city,items:[]})),900,500))
  const edges=new Set()
  let crossings=0
  for(const subpath of shape.match(/M[^z]*z/g)){
    const coords=subpath.match(/-?\d+/g).map(Number)
    const start=coords.slice(0,2)
    let [x,y]=start
    for(let i=2;i<=coords.length;i+=2){
      const [a,b]=i===coords.length?start:[x+coords[i],y+coords[i+1]]
      const id=[x+','+y,a+','+b].sort().join('|')
      assert.ok(!edges.has(id),'Внутренняя линия между двумя полигонами')
      edges.add(id)
      // Поперечный срез Центральной Европы от 3° до 29° в.д. на широте 50°.
      const level=-Math.asinh(Math.tan(50*Math.PI/180))*18000/Math.PI
      if((y>level)!==(b>level)){
        const longitude=x+(a-x)*(level-y)/(b-y)
        if(longitude>300&&longitude<2900)crossings++
      }
      x=a
      y=b
    }
  }
  assert.ok(edges.size>2000)
  assert.equal(crossings,0)
})
