import assert from 'node:assert/strict'
import test from 'node:test'
import {journeys,cityName,routeKilometers} from '../mail_lens/static/journeys.mjs'
import {moments} from '../mail_lens/static/moments.mjs'

const asof='2026-12-13'
const train={id:'a',kind:'train',origin:'Москва',city:'Казань',status:'planned',
  date:'2025-05-01',title:'Майский поезд',sources:['one']}
const flight={id:'b',kind:'flight',origin:'Москва',city:'Istanbul',status:'planned',
  date:'2026-10-12',title:'Осенний рейс',sources:['two']}
const hotel={id:'c',kind:'hotel',city:'Казань',status:'planned',title:'Северное сияние',
  date:'2025-05-02',end:'2025-05-04',sources:['three']}
const payment={id:'p',event:'c',status:'confirmed',amount:650000,currency:'RUB'}
const report=(events,operations=[])=>({events,asof,operations,
  trips:events.map(e=>({id:'j'+e.id,events:[e.id],city:e.city,date:e.date}))})
const text=s=>s.replace(/<[^>]+>/g,' ').replace(/\s+/g,' ').trim()

test('Год фильтрует карту, проживание и участки пути, обычное открытие показывает оба года',()=>{
  const all=report([flight,train,hotel],[payment])
  const content=journeys(all)
  assert.match(content,/Стамбул/)
  assert.match(content,/Турция/)
  assert.match(content,/Россия/)
  assert.match(content,/data-act="letter" data-val="two"/)
  const previous=text(journeys(all,{},{year:'2025'}))
  assert.doesNotMatch(previous,/Стамбул|Турция|Осенний/)
  assert.match(previous,/719 км/)
  assert.match(previous,/2 ночи/)
  assert.match(previous,/3 250 ₽ за ночь/)
  assert.doesNotMatch(text(journeys(all,{p:{mark:'hide'}})),/за ночь/)
})

test('Одинаковые билеты разных пассажиров в одном маршруте не удваивают расстояние',()=>{
  const second={...train,id:'a2',sources:['second']}
  const all=report([train,second])
  all.trips=[{id:'one',events:['a','a2'],shared_route:true}]
  const page=text(journeys(all))
  assert.match(page,/несколько билетов/)
  assert.match(page,/719 км/)
  assert.doesNotMatch(page,/1 438/)
  assert.match(journeys(all),/data-val="second"/)
})

test('Отчёт и открытка считают одинаковый пробег, даже если время есть лишь в одном письме',()=>{
  const second={...train,id:'a2',time:'13:10',sources:['second']}
  const all=report([train,second])
  all.sources={one:{date:'2025-04-01'},second:{date:'2025-04-02'}}
  const routes=moments(all,{},'2025').travel.routes
  assert.equal(routes[0].count,1)
  assert.equal(routeKilometers(routes),719)
  assert.match(text(journeys(all)),/Поезд · 1 участок 719 км/)
  const other=report([{...train,time:'08:00'},second])
  other.sources=all.sources
  assert.equal(moments(other,{},'2025').travel.routes[0].count,2)
  assert.match(text(journeys(other)),/Поезд · 2 участка/)
})

test('Отменённые брони, подарки и будущие маршруты не попадают в историю',()=>{
  const all=report([{...hotel,status:'cancelled'},train,{...flight,date:'2027-01-19'}])
  const page=text(journeys(all,{a:{mark:'gift'}}))
  assert.doesNotMatch(page,/Северное сияние|Майский поезд|Самый длинный путь|Россия/)
  assert.match(page,/Предстоящие поездки/)
  assert.match(page,/Стамбул/)
})

test('Нет координат — нет выдуманного расстояния, а заголовки остаются текстом',()=>{
  const other=report([{...hotel,title:'<a href="unsafe">Тест</a>',city:'<img onerror=alert(1)>'}])
  const page=journeys(other)
  assert.doesNotMatch(page,/<img|<a href|NaN|undefined|по прямой/i)
  assert.match(page,/&lt;img/)
  assert.match(page,/&lt;a href=/)
})

test('Поисковые совпадения по заголовкам не считаются поездками',()=>{
  const page=text(journeys({...report([]),travelHints:[
    {year:'2020',kind:'train',count:5},{year:'2020',kind:'flight',count:9},{year:'2023',kind:'train',count:1}
  ]}))
  assert.match(page,/2020 14 писем/)
  assert.match(page,/2023 1 письмо/)
  assert.ok(page.indexOf('2020 14')<page.indexOf('2023 1'))
  assert.doesNotMatch(page,/14 поездок/)
})

test('Отель на рубеже лет учитывается по началу маршрута, валюты не складываются',()=>{
  const all=report([flight,{...hotel,date:'2025-12-31',end:'2026-01-02'}],[payment,{...payment,id:'p2',currency:'EUR',amount:4000}])
  const page=text(journeys(all,{},{year:'2025'}))
  assert.match(page,/2 ночи/)
  assert.match(page,/6 500 ₽ \+ 40 €/)
  assert.doesNotMatch(page,/за ночь/)
})

test('Направление меняет карту, путь и отели и сохраняет выбор остальных городов',()=>{
  const all=report([flight,train,hotel],[payment])
  const page=journeys(all,{},{city:'Казань'})
  assert.match(page,/data-act="journey-city" data-val="Стамбул"/)
  assert.match(page,/Все города/)
  assert.match(text(page),/719 км/)
  assert.match(text(page),/3 250 ₽ за ночь/)
  assert.doesNotMatch(page,/Осенний рейс|data-val="two"/)
  const reset=journeys(all,{},{year:'2026',city:'Казань'})
  assert.match(reset,/Осенний рейс/)
  assert.doesNotMatch(reset,/Северное сияние/)
})

test('Значения кнопок выбора города экранированы',()=>{
  const other={...hotel,city:'Зима"><img src=x>'}
  const html=journeys(report([flight,other]))
  assert.doesNotMatch(html,/<img/)
  assert.match(html,/data-val="Зима&quot;&gt;&lt;img src=x&gt;"/)
})

test('Страна фильтрует карту, города и расходы, оставляя выбор других стран',()=>{
  const all=report([flight,train,hotel],[payment])
  const html=journeys(all,{},{country:'TR',city:'Казань'})
  assert.match(html,/data-act="journey-country" data-val="RU"/)
  assert.match(html,/data-act="journey-country" data-val="TR" aria-pressed="true"/)
  assert.match(text(html),/Все страны/)
  assert.match(text(html),/Осенний рейс/)
  assert.doesNotMatch(text(html),/Казань|Северное сияние|6 500/)
  assert.match(text(journeys(all,{},{country:'TR',year:'2025'})),/Северное сияние/)
  assert.doesNotMatch(text(journeys(all,{},{country:'TR',year:'2025'})),/Осенний рейс/)
})

test('На графике открытия учитываются и поездки до выбранного года',()=>{
  const second={...train,id:'next',date:'2026-03-15'}
  const html=journeys(report([train,flight,second]),{},{year:'2026'})
  assert.match(text(html),/впервые.* · 1 Повторные поездки · 1/i)
  assert.ok(html.indexOf('data-val="2025"')<html.indexOf('data-val="2026"'))
  assert.match(text(journeys(report([train,flight,second]))),/Частые маршруты Казань — Москва 2 раза/)
})

test('Две брони на пересекающиеся даты не добавляют лишнюю ночь в общий счётчик',()=>{
  const second={...hotel,id:'extra',date:'2025-05-03',end:'2025-05-05'}
  assert.match(text(journeys(report([hotel,second]))),/Ночи в отелях 3/)
})

test('Направление без даты остаётся только в отдельной подборке, без подмены датой письма',()=>{
  const hint={...flight,id:'x',date:'',title:'Рейс <без даты>',sources:['unknown'],status:'review',route_hint:true}
  const all={...report([train,flight,hint]),sources:{unknown:{date:'2024-01-02'}}}
  const html=journeys(all)
  assert.match(html,/Рейс &lt;без даты&gt;/)
  assert.match(html,/data-val="unknown"/)
  assert.match(text(html),/Поездки 2 Города 2/)
  assert.doesNotMatch(journeys(all,{},{year:'2026'}),/data-val="unknown"/)
  assert.doesNotMatch(journeys(all,{x:{mark:'gift'}}),/data-val="unknown"/)
})

test('Бронь вдали попадает в географию, но не создаёт несуществующий перелёт',()=>{
  const stay={...hotel,city:'Торонто',title:'Бронь'}
  const all=report([flight,train,stay])
  const page=text(journeys(all))
  assert.match(page,/Самый дальний город по прямой Торонто/)
  assert.match(page,/Самый длинный участок по билетам Москва → Стамбул/)
  assert.doesNotMatch(page,/Москва → Торонто/)
  const other={...flight,origin:'Казань'}
  assert.doesNotMatch(text(journeys(report([other,train,stay]))),/Самый дальний город по прямой/)
  const repeated=report([other,train,stay,{...train,id:'next',date:'2025-11-08'},
    {...other,id:'later',date:'2026-11-08'}])
  const tied=text(journeys(repeated))
  assert.match(tied,/Самый дальний город по прямой Торонто/)
  assert.match(tied,/один из самых частых пунктов отправления \(Казань\)/)
})

test('На старых снимках билеты KupiTrip не участвуют в географии и рекордах',()=>{
  const old={...report([flight,train]),sources:{two:{domain:'tickets.kupitrip.com'},one:{domain:'rzd.ru'}}}
  assert.doesNotMatch(journeys(old),/Стамбул|Осенний рейс|Турция/)
  assert.match(journeys(old),/Майский поезд/)
  assert.match(journeys({...old,sources:{two:{domain:'kupibilet.ru'}}}),/Осенний рейс/)
})

test('Старое название Братислав и коды аэропортов объединяются с названиями городов',()=>{
  for(const name of ['Братислав','Братислава','Bratislava','BTS'])assert.equal(cityName(name),'Братислава')
  for(const code of ['KIX','ITM','OSA'])assert.equal(cityName(code),'Осака')
  const page=journeys(report([{...flight,city:'Братислав',title:'Москва → Братислав'}]))
  assert.match(page,/Братислава/)
  assert.doesNotMatch(page,/Братислав(?!а)/)
})

test('Цена заказа привязана к источнику и уступает подтвержденной оплате',()=>{
  const booking={...hotel,sources:['three','tariff'],quote:{amount:699900,currency:'RUB',source:'tariff',segments:['c']}}
  const preview=journeys(report([booking]))
  assert.match(text(preview),/6 999 ₽ по брони/)
  assert.match(preview,/data-act="letter" data-val="tariff"/)
  const paid=text(journeys(report([booking],[payment])))
  assert.doesNotMatch(paid,/6 999/)
  assert.match(paid,/6 500/)
  const bad={...booking,quote:{...booking.quote,source:'foreign'}}
  assert.doesNotMatch(text(journeys(report([bad]))),/6 999/)
})

test('Цена пересадки скрыта при наличии списания по другому участку',()=>{
  const start={...train,quote:{amount:18000,currency:'EUR',source:'one',segments:['a','b']}}
  const page=text(journeys(report([start,flight])))
  assert.match(page,/За весь маршрут · 180 €/)
  const paid=text(journeys(report([start,flight],[{...payment,event:'b'}])))
  assert.doesNotMatch(paid,/За весь маршрут/)
})
