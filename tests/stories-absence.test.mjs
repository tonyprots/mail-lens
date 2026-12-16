import test from 'node:test'
import assert from 'node:assert/strict'
import {assemble} from '../mail_lens/static/annual.mjs'
import {invitation,wrapped,information,newStory,stampOptions} from '../mail_lens/static/wrapped.mjs'
import {choices,publicFacts,postcard} from '../mail_lens/static/stamp.mjs'

const date='2026-01-03'
const blank={mode:'general',events:[],trips:[],lists:[],subscriptions:[],asof:'2026-12-13',sources:{s:{date}},operations:[]}
const op={id:'a',title:'Книга',category:'Книги',status:'confirmed',date,currency:'RUB',amount:12300}
const ride={mode:'car',date,provider:'Прокат',source:'s'}
const report=patch=>assemble({...blank,...patch})
const render=(data,id,patch={})=>wrapped(data,{...newStory(),id,...patch})

test('Пустой год, одни уведомления и нулевой чек не оставляют ссылки на итоги',()=>{
  for(const patch of [{},{marketOrders:[{year:'2026',title:'Магазин',count:0,receipts:10}]},
    {cityRides:[{...ride,date:'2026-12-14'}]},
    {operations:[{...op,amount:0}]},{events:[{kind:'cinema',date,status:'planned'}]},
    {profile:{months:[{month:'2026-02',received:0,sent:0}]}},
  ]){
    assert.equal(report(patch),null)
    assert.equal(invitation({...blank,...patch}),'')
  }
})

test('Если есть только траты или только возвраты, после расходов идёт ссылка на проект без пустой открытки',()=>{
  const refund={...op,id:'b',amount:-op.amount}
  for(const operations of [[op],[refund],[op,refund],[{...op,currency:'KZT'},{...op,id:'c',amount:0}]]){
    const data=report({operations})
    assert.deepEqual(data.slides,['cover','money','project'])
    const html=render(data,'money')
    assert.match(html,/123 [₽₸]/)
    assert.match(html,/Дальше/)
    assert.match(render(data,'project'),/К обзору/)
    assert.match(html,/data-act="wr-png"/)
    assert.doesNotMatch(html,/data-act="wr-save"/)
    assert.doesNotMatch(html,/wr-receipt"><\/div>|NaN|undefined/)
    assert.doesNotMatch(information(data,{id:'money'}),/Открыть письмо/)
    const state={...newStory(),id:'stamp'}
    wrapped(data,state)
    assert.equal(state.id,'cover')
  }
})

test('Единственное направление выбирается автоматически и без пустой второй вкладки',()=>{
  for(const sent of [0,1]){
    const data=report({profile:{months:[{month:'2026-01',sent,received:1-sent}]}})
    const html=render(data,'mail',{flow:1-sent})
    assert.match(html,sent?/отправлено/:/получено/)
    assert.doesNotMatch(html,/wr-flow|0 писем/)
    assert.doesNotMatch(information(data,{id:'mail'}),sent?/Получено|↓/:/Отправлено|↑/)
    assert.deepEqual(data.slides,['cover','mail','stamp','project'])
    if(sent)assert.doesNotMatch(stampOptions(data,newStory()),/rhythm|received|activeDays/)
  }
})

test('У первого дня нет пустых календарей будущих месяцев и обещания ежедневной почты',()=>{
  const data=report({asof:'2026-01-01',profile:{months:[{month:'2026-01',received:1,sent:0}],complete:true,
    yearActivity:{year:'2026',daily:[1],senders:[{name:'',count:1}]}}})
  assert.ok(!data.slides.includes('days'))
  assert.match(render(data,'mail'),/1 января/)
  const two=report({asof:'2026-01-03',profile:{months:[{month:'2026-01',received:2,sent:0}],complete:true,
    yearActivity:{year:'2026',daily:[1,0,1],senders:[]}}})
  const html=render(two,'days')
  assert.equal((html.match(/class="wr-dots"/g)||[]).length,1)
  assert.doesNotMatch(html,/каждый\sдень|фев|дек/)
  assert.ok(!data.slides.includes('services'))
})

test('Одна поездка без координат показывает дату и название билета вместо карты и ползунка',()=>{
  const data=report({events:[{id:'e',kind:'train',title:'Поезд',date,status:'planned',sources:['s']}],trips:[{events:['e']}]})
  const html=render(data,'travel')
  assert.match(html,/<span>Поезд<\/span>/)
  assert.match(html,/3 января/)
  assert.doesNotMatch(html,/wr-geo|type="range"|wr-trip|0 город|0 ноч/)
  assert.deepEqual(choices(data).map(f=>f.key),['routes'])
})

test('Аренда без такси получает собственную историю, без вымышленных времени и расстояния',()=>{
  for(const [mode,title] of [['car','Каршеринг'],['bike','Велосипеды'],['scooter','Самокаты']]){
    const data=report({cityRides:[{...ride,mode,provider:'<Прокат>'},{...ride,date:'2025-12-31'},{...ride,date:'2026-12-14'}]})
    assert.deepEqual(data.slides,['cover','city','stamp','project'])
    const html=render(data,'city')
    assert.ok(html.includes(title))
    assert.match(html,/&lt;Прокат&gt;/)
    assert.match(html,/data-val="taxi"/)
    assert.doesNotMatch(html,/такси|км|мин|NaN|undefined|wr-fares/)
    assert.deepEqual(publicFacts(data,['rides','cityRides','hours','distance']),{stats:{cityRides:1},series:[]})
  }
})

test('Смешанный транспорт не сливается с такси, неполные измерения не становятся итогом',()=>{
  const taxiRides=[{date,provider:'Такси',minutes:10,meters:500}]
  const data=report({cityRides:[{...ride,minutes:80,meters:12000},{...ride,mode:'bike'}],taxiRides})
  assert.deepEqual(data.slides,['cover','everyday','city','stamp','project'])
  assert.match(render(data,'city'),/wr-fares/)
  assert.doesNotMatch(render(data,'city'),/км|мин|Яндекс Go/)
  assert.match(render(data,'everyday'),/500 м/)
  assert.doesNotMatch(render(data,'everyday'),/Яндекс Go|wr-hours|wr-fares/)
  assert.match(information(data,{id:'city'}),/Прокат/)
  assert.doesNotMatch(information(data,{id:'everyday'}),/С тарифом|wr-facts"><\/div>/)
  assert.deepEqual(publicFacts(data,['rides','cityRides']).stats,{rides:1,cityRides:2})
})

test('Три дизайна и оба формата вмещают все показатели, включая отдельный счётчик аренд',()=>{
  const full={mail:{received:2,sent:1,daily:[1,1]},travel:{cities:[1],trips:[1],nights:1},
    culture:{items:[1],categories:[{name:'Кино'}]},everyday:{all:[1],distanceCount:1,timeCount:1,distance:1,minutes:60,orderCount:1},city:{rides:[ride]}}
  const keys=choices(full).map(f=>f.key)
  assert.equal(keys.length,13)
  for(const portrait of [false,true])for(const design of [0,1,2]){
    const svg=postcard(publicFacts(full,keys),portrait,design)
    assert.equal((svg.match(/data-stat=/g)||[]).length,keys.length)
    assert.match(svg,/data-stat="cityRides"/)
    assert.doesNotMatch(svg,/Прокат|NaN|undefined/)
  }
})

test('Уведомления отделены от поездок, время и стоимость считаются только по отчётам',()=>{
  const sources={s:{date},p:{date},b:{date},c:{date},last:{date:'2025-12-24'},future:{date:'2026-12-15'}}
  const cityMentions=[
    {source:'p',provider:'Lime',mode:'scooter'},
    {source:'b',provider:'Donkey Republic',mode:'bike',kind:'pass'},
    {source:'c',provider:'Donkey Republic',mode:'bike',kind:'overage',amount:845,currency:'EUR'},
    {source:'last',provider:'Старый'},{source:'future',provider:'Будущий'},
  ]
  assert.equal(report({sources,cityMentions}),null)
  const base={...ride,mode:'bike',minutes:9,meters:1250,amount:400,currency:'EUR'}
  const data=report({sources,cityMentions,cityRides:[base,base]})
  const html=render(data,'city')
  assert.match(html,/2,5 км/)
  assert.match(html,/18.мин/)
  assert.match(html,/8 €/)
  assert.match(html,/Lime/)
  assert.match(html,/Пропуск и доплата 8,45 €/)
  assert.doesNotMatch(html,/Старый|Будущий/)
  assert.deepEqual(publicFacts(data,['cityRides']).stats,{cityRides:2})
  assert.match(information(data,{id:'city'}),/Donkey Republic/)
  for(const other of [{...base,currency:'USD'},{...base,amount:0}]){
    assert.doesNotMatch(render(report({cityRides:[base,other]}),'city'),/За прокат|€/)
  }
})
