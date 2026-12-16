import assert from 'node:assert/strict'
import test from 'node:test'
import {ordersPage,hasOrders,shopYears} from '../mail_lens/static/everyday.mjs'
import {validate} from '../mail_lens/static/model.mjs'
import {billing,spendingRows} from '../mail_lens/static/billing.mjs'
import {sectionsFor} from '../mail_lens/static/hub.mjs'

const source=i=>i.toString(16).padStart(16,'0')
const purchase=(i,fields={})=>({
  title:'Wildberries',date:'2026-02-20',kind:'order',status:'ordered',category:'Покупки',
  amount:null,currency:'',summary:'',sources:[source(i)],...fields,
})
const receipt=(i,fields={})=>purchase(i,{
  title:'Самокат',kind:'receipt',status:'receipt',category:'Продукты',amount:15750,
  currency:'RUB',summary:'Овощи и фрукты, Выпечка',...fields,
})
function data(records,orders=[]){
  const sources={}
  for(const item of records)for(const key of item.sources)
    sources[key]={date:item.date,domain:'store.example',subject:'Письмо из магазина',body:false}
  return {schema:1,mode:'general',asof:'2026-12-13',coverage:{},sources,
    events:[],trips:[],operations:[],subscriptions:[],lists:[],documents:[],
    marketOrders:orders,shopRecords:records}
}
const messages=html=>[...html.matchAll(/data-act="letter" data-val="([^"]+)"/g)].map(m=>m[1])

test('Статусы перевозчика показываем один раз без выдуманной покупки',()=>{
  const updates=['sent','ready','delivered'].map((status,i)=>({status,source:source(i+1),date:'2026-02-2'+i}))
  const r=data([purchase(1,{kind:'shipment',title:'СДЭК',status:'delivered',sources:[1,2,3,4].map(source),updates})])
  for(const u of updates)r.sources[u.source].date=u.date
  r.sources[source(4)].date='2026-02-23'
  validate(r)
  const html=ordersPage(r)
  assert.match(html,/1\sотправление/)
  assert.match(html,/В пути[\s\S]+Готово к выдаче[\s\S]+Доставлено/)
  assert.doesNotMatch(html,/1\sзаказ|История покупок|₽/i)
  assert.equal(messages(html).filter(id=>id===source(3)).length,1)
  assert.ok(sectionsFor(r).has('orders')&&!sectionsFor(r).has('money'))
  for(const patch of [{title:'Продавец'},{updates:[]},{updates:[updates[2],updates[1]]},{status:'ready'},
    {updates:[{...updates[2],source:source(4)}]},{amount:1050,currency:'RUB'}]){
    assert.throws(()=>validate({...r,shopRecords:[{...r.shopRecords[0],...patch}]}))
  }
})

test('У общего подтверждения Маркета есть отдельный источник каждого заказа',()=>{
  const r=data([1,2].map(i=>purchase(i,{title:'Яндекс Маркет',sources:[source(i),source(3)]})))
  assert.throws(()=>validate(r))
  r.sources[source(3)].domain='market.yandex.ru'
  validate(r)
  r.shopRecords[1].title='SELA'
  assert.throws(()=>validate(r))
  r.shopRecords[1].title='Яндекс Маркет'
  r.shopRecords[0].sources=[source(3)]
  assert.throws(()=>validate(r))
})

test('Сумма при оформлении сохраняет статус выдачи',()=>{
  for(const title of ['befree','SELA','ZARINA','Periodica']){
    const r=data([purchase(1,{status:'ready',title,checkoutRUB:73100})])
    validate(r)
    assert.match(ordersPage(r),/Готов к выдаче.*При оформлении 731/)
  }
})

test('Чеки без сумм доступны в своём году без операций и выгрузки',()=>{
  const r=data([])
  r.paymentNotices=['refund','receipt'].map((kind,i)=>({kind,source:source(i+1)}))
  for(const [i,v] of r.paymentNotices.entries()){
    r.sources[v.source]={date:'202'+(5+i)+'-02-03',domain:'shop.example',subject:'',body:true}
  }
  validate(r)
  assert.ok(sectionsFor(r).has('money'))
  const html=billing(r,{}, {year:'2025'})
  assert.match(html,/Возврат/)
  assert.match(html,/Нужно сверить · 1\sзапись/)
  assert.doesNotMatch(html,/CSV|₽/)
  assert.deepEqual(messages(html),[source(1)])
  assert.deepEqual(messages(billing(r,{}, {year:'2026',month:'2026-03'})),[])
  assert.deepEqual(spendingRows(r),[])
  const v=r.paymentNotices[0]
  for(const bad of [[v,v],[{...v,amount:6}],[{...v,kind:'charge'}],[{...v,source:source(42)}]]){
    assert.throws(()=>validate({...r,paymentNotices:bad}))
  }
})

test('Сомнительные оплаты не увеличивают итог и остаются доступны для сверки',()=>{
  const r=data([])
  r.sources[source(1)]={date:'2026-03-19',domain:'shop.example',subject:'',body:true}
  r.operations=[{id:'p',title:'Продавец',date:'2026-03-19',amount:94100,currency:'RUB',status:'review',
    reason:'Похожая оплата',action:'Сверьте с банком.',sources:[source(1)]}]
  assert.ok(sectionsFor(r).has('money'))
  const html=billing(r)
  assert.match(html,/Похожая оплата/)
  assert.doesNotMatch(html,/Скачать операции/)
  assert.deepEqual(messages(html),[source(1)])
  assert.deepEqual(spendingRows(r),[])
  r.paymentNotices=[{kind:'receipt',source:source(1)}]
  assert.throws(()=>validate(r))
})

test('Отправка и продажа одного товара могут быть в разных годах. У каждого этапа свой источник',()=>{
  const updates=[{source:source(1),date:'2025-12-30',status:'seller_sent'},
    {source:source(2),date:'2026-01-02',status:'sale'}]
  const r=data([purchase(1,{title:'Авито',kind:'sale',date:updates[0].date,status:'sale',sources:updates.map(u=>u.source),updates})])
  r.sources[source(2)].date=updates[1].date
  validate(r)
  assert.deepEqual(shopYears(r),['2025','2026'])
  for(const [i,year] of shopYears(r).entries())assert.deepEqual(messages(ordersPage(r,{year})),[source(i+1)])
  for(const patch of [{date:'2026-01-01'},{source:source(2)},{status:'settled'},{secret:'нет'}]){
    const changed=structuredClone(r)
    Object.assign(changed.shopRecords[0].updates[0],patch)
    assert.throws(()=>validate(changed))
  }
})

test('Один заказ, два письма и два чека без номера не превращаются в четыре покупки',()=>{
  const r=data([
    purchase(1,{status:'delivered',sources:[source(1),source(2)]}),receipt(3),receipt(4),
  ],[{year:'2026',title:'Wildberries',count:1,receipts:1}])
  r.sources[source(2)].date='2026-02-24'
  validate(r)
  const html=ordersPage(r)
  assert.match(html,/<strong>1\sзаказ<\/strong>/)
  assert.match(html,/2\sчека/)
  assert.doesNotMatch(html,/без номера заказа/i)
  assert.match(html,/Заказ доставлен/)
  assert.match(html,/овощи и фрукты, выпечка/)
  assert.match(html,/157,5\s₽/)
  assert.equal((html.match(/class="ev-record"/g)||[]).length,3)
  assert.deepEqual(messages(html).sort(),[1,2,3,4].map(source))
  const selected=ordersPage(r,{shop:'Самокат'})
  assert.match(selected,/<strong>2\sчека<\/strong>/)
  assert.doesNotMatch(selected,/Заказы по месяцам|Заказ доставлен/)
  assert.deepEqual(messages(selected),[source(3),source(4)])
  assert.deepEqual(messages(ordersPage(r,{shop:'Wildberries'})),[source(1),source(2)])
  assert.deepEqual(messages(ordersPage(r,{shop:''})),messages(html))
})

test('Фильтр по году исключает чужие записи, устаревший фильтр магазина снимается',()=>{
  const r=data([receipt(1),purchase(2,{date:'2025-12-31'})],
    [{year:'2025',title:'Wildberries',count:1,receipts:0}])
  validate(r)
  assert.deepEqual(shopYears(r),['2025','2026'])
  assert.equal(hasOrders(r),true)
  assert.deepEqual(messages(ordersPage(r)),[source(1)])
  const old=ordersPage(r,{year:'2025',shop:'Самокат'})
  assert.match(old,/data-act="shop-year" data-val="2025" aria-pressed="true"/)
  assert.doesNotMatch(old,/Самокат|shop-filter/)
  assert.deepEqual(messages(old),[source(2)])
})

test('Сначала видны 12 свежих записей, следующая страница добавляет 20',()=>{
  const rows=Array.from({length:34},(_,i)=>receipt(i+1,{
    date:'2026-'+(i<28?'01':'02')+'-'+String(1+i%28).padStart(2,'0'),
  }))
  const r=data(rows)
  validate(r)
  const newest=rows.map(o=>o.sources[0]).reverse()
  const first=ordersPage(r)
  assert.deepEqual(messages(first),newest.slice(0,12))
  assert.match(first,/data-act="shop-more">Показать ещё 20/)
  const next=ordersPage(r,{limit:32})
  assert.deepEqual(messages(next),newest.slice(0,32))
  assert.match(next,/data-act="shop-more">Показать ещё 2</)
  const last=ordersPage(r,{limit:52})
  assert.deepEqual(messages(last),newest)
  assert.doesNotMatch(last,/data-act="shop-more"/)
  assert.equal(r.shopRecords[0].sources[0],source(1))
})

test('Продажи и уведомления Авито не попадают в покупки, возврат остаётся отрицательным',()=>{
  const r=data([purchase(1,{title:'Авито',kind:'sale',status:'sale'}),
    purchase(2,{title:'Авито',kind:'delivery',status:'dispatch'}),
    receipt(3,{kind:'return',status:'refund',amount:-5000})])
  validate(r)
  const html=ordersPage(r)
  assert.match(html,/Возврат/)
  assert.match(html,/-50\s₽/)
  assert.doesNotMatch(html,/Заказы по месяцам|<strong>\d+\sзаказ/)
  const sales=ordersPage(r,{shop:'Авито'})
  assert.match(sales,/Продажа подтверждена/)
  assert.match(sales,/Уведомление о доставке/)
  assert.doesNotMatch(sales,/ev-stores|Возврат|₽/)
  assert.deepEqual(messages(sales),[source(1),source(2)])
})

test('Суммы по магазинам учитывают отмену пользователем и не дублируют одно списание',()=>{
  const r=data([receipt(1),receipt(2),receipt(3,{title:'Перекрёсток',amount:10000})])
  const payment=(id,sources,amount)=>({id,date:'2026-02-20',sources,amount,currency:'RUB',status:'confirmed'})
  r.operations=[payment('a',[source(1),source(2)],15750),payment('b',[source(3)],10000)]
  assert.match(ordersPage(r),/257,50?\s₽/)
  assert.doesNotMatch(ordersPage(r,{shop:'Самокат'}),/257,50?\s₽/)
  assert.doesNotMatch(ordersPage(r,{},{a:{mark:'hide'}}),/257,50?\s₽/)
  r.shopRecords.push(...Array.from({length:6},(_,i)=>receipt(i+4,{date:(2020+i)+'-02-03'})))
  assert.match(ordersPage(r),/id="shop-period"/)
})

test('Название магазина и описание не создают собственные теги и кнопки',()=>{
  const title='A & B"><i>подмена</i>'
  const r=data([receipt(1,{title,summary:'<svg onload="bad()">'}),purchase(2)])
  const html=ordersPage(r,{shop:title})
  assert.match(html,/data-val="A &amp; B&quot;&gt;&lt;i&gt;подмена&lt;\/i&gt;" aria-pressed="true"/)
  assert.match(html,/&lt;svg onload=&quot;bad\(\)&quot;&gt;/)
  assert.doesNotMatch(html,/<i>подмена|<svg onload=/)
  assert.deepEqual(messages(html),[source(1)])
})

test('Валидация допускает старые сводки и все варианты записей из retail',()=>{
  const old=data([])
  delete old.shopRecords
  validate(old)
  validate(data([]))
  const r=data([
    ...['ordered','ready','paid','delivered'].map((status,i)=>purchase(i,{status})),
    receipt(11,{status:'advance'}),receipt(12,{status:'settled',amount:null,currency:''}),
    ...['RUB','USD','EUR','KZT','BYN'].map((currency,i)=>receipt(i+13,{currency})),
  ])
  validate(r)
  const html=ordersPage(r)
  assert.match(html,/Предоплата/)
  assert.match(html,/Зачёт предоплаты/)
})

test('Неверные поля, несовместимые статусы и суммы отбрасываются до показа',()=>{
  const reject=r=>assert.throws(()=>validate(r),/структуру сводки/)
  for(const invalid of [null,{},'запись',[null],Array(50001).fill(receipt(1))])
    reject({...data([]),shopRecords:invalid})
  reject({...data([receipt(1)]),mode:'health'})
  for(const bad of [
    {title:null},{title:' '},{title:'x'.repeat(101)},{summary:42},{summary:'x'.repeat(151)},
    {category:'Досуг'},{kind:'constructor'},{status:'delivered'},{status:'__proto__'},
    {date:'2026-02-31'},{date:'2026-12-14'},{orderNumber:'лишнее поле'},
    {amount:0},{amount:-1},{amount:1.5},{amount:'100'},{amount:Number.MAX_SAFE_INTEGER},
    {amount:null},{currency:''},{currency:'RUR'},{status:'settled'},
    {kind:'return',status:'refund'},{kind:'sale',status:'sale',title:'Авито'},
    {sources:[]},{sources:[source(1),source(1)]},{sources:[source(3)]},
  ]){
    const r=data([receipt(1)])
    Object.assign(r.shopRecords[0],bad)
    reject(r)
  }
})

test('Для каждого источника существует ровно одна запись магазина с датой первого письма',()=>{
  const r=data([receipt(1,{sources:[source(1),source(2)]})])
  const date=r.shopRecords[0].date
  r.sources[source(2)].date='2026-03-05'
  validate(r)
  r.shopRecords[0].date='2026-01-01'
  assert.throws(()=>validate(r))
  r.shopRecords[0].date=date
  r.sources[source(2)].date='2026-01-01'
  assert.throws(()=>validate(r))
  assert.throws(()=>validate(data([receipt(1),purchase(1)])))
})
