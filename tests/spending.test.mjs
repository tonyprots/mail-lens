import test from 'node:test'
import assert from 'node:assert/strict'
import {assemble,expenseLinks} from '../mail_lens/static/annual.mjs'
import {newStory,wrapped,information} from '../mail_lens/static/wrapped.mjs'
import {billing,spendingRows} from '../mail_lens/static/billing.mjs'
import {inRubles} from '../mail_lens/static/exchange.mjs'
import {sum} from '../mail_lens/static/model.mjs'

const operation=(id,amount,category,extra={})=>({
  id,title:'Магазин '+id,amount,category,date:'2026-03-16',status:'confirmed',currency:'RUB',sources:[id],...extra,
})
const sample=operations=>({mode:'general',asof:'2026-12-13',operations,subscriptions:[],events:[],trips:[],lists:[],
  sources:Object.fromEntries(operations.map(o=>[o.id,{date:o.date}]))})
const scope=category=>({view:'money',year:'2026',month:'',basis:'payment',currency:'all',category})
const money=cents=>(cents/100).toLocaleString('ru-RU',{minimumFractionDigits:cents%100?2:0})+' ₽'
const selected=(r,d,s)=>spendingRows(r,d,s).map(o=>o.id)
const ledger=text=>text.match(/<ul class="bl-ledger"[^>]*>([\s\S]+?)<\/ul>/)?.[1]||''

test('Категория совпадает с годовой историей после пересчёта валют и возвратов',()=>{
  const r=sample([
    operation('pay',12200,'Кино',{currency:'USD'}),
    operation('refund',-2750,'Кино',{currency:'USD',refund_of:'pay',date:'2026-06-02'}),
    operation('other',30000,' Билеты '),
    operation('different',10000,'Кино'),
    operation('no-currency',999,'Билеты',{currency:''}),
    operation('no-rate',5510,'Билеты',{currency:'KZT'}),
    operation('hidden',600,'Билеты'),
    operation('hidden-refund',-600,'Билеты',{refund_of:'hidden'}),
    operation('later',98900,'Билеты',{date:'2026-12-14'}),
    operation('last-year',56700,'Билеты',{date:'2025-03-11'}),
    operation('review',11100,'Билеты',{status:'review'}),
    operation('pending',12200,'Билеты',{status:'pending'}),
  ])
  const edits={pay:{category:'Билеты'},hidden:{mark:'hide'}}
  const value=assemble(r,edits).combined.groups.find(g=>g.name==='Билеты').value
  const filter=scope('Билеты')
  const text=billing(r,edits,filter)
  assert.ok(text.includes('<p class="bl-total">'+money(value)+'</p>'))
  assert.match(text,/<h2>Билеты<\/h2>/)
  assert.match(text,/data-act="clear-category"/)
  assert.match(text,/Без курса ЦБ/)
  assert.match(ledger(text),/Магазин refund[\s\S]+Магазин pay/)
  assert.match(ledger(text),/Возврат · /)
  assert.match(ledger(text),/122 \$/)
  assert.doesNotMatch(ledger(text),/<details|no-rate|hidden|later|different|last-year|pending|review|no-currency/)
  assert.deepEqual(selected(r,edits,filter),['pay','refund','other'])
  assert.equal(sum(inRubles(spendingRows(r,edits,filter)).items),value)
  assert.equal(r.operations[0].currency,'USD')
})

test('На слайде каждая категория ведёт к своим чекам, нераспознанные всегда отдельно',()=>{
  const names=['Одежда','Транспорт','Книги','Кино','Продукты','Подписки','Косметика','Образование']
  for(const n of [0,1,4,5,6,names.length])for(const unknown of [true,false]){
    const ops=names.slice(0,n).map((name,i)=>operation('p'+i,1234+i,name))
    if(unknown)ops.push(operation('u',19000,'Продавец не определён'))
    if(!ops.length)continue
    const r=sample(ops),deck=assemble(r),links=expenseLinks(deck.combined)
    assert.ok(links.length<=5)
    const rest=links.find(link=>link.more)?.more||[]
    assert.ok(!rest.some(g=>g.name==='Без категории')&&rest.length!==1)
    if(unknown)assert.equal(links.at(-1).category,'Без категории')
    const groups=links.flatMap(link=>link.more||[link])
    assert.equal(groups.length,ops.length)
    for(const g of groups)assert.equal(sum(spendingRows(r,{},scope(g.name))),g.value)
    assert.equal(links.reduce((n,g)=>n+g.value,0),deck.combined.base)
    const story={...newStory(),id:'money'}
    const html=wrapped(deck,story)
    assert.doesNotMatch(html+information(deck,story),/остальные расходы|в остальных расходах|с учётом возвратов/i)
    assert.equal(html.includes('aria-haspopup="dialog"'),!!rest.length)
  }
})

test('Фильтр по группе категорий сохраняет переданный список и обозначения неизвестного продавца',()=>{
  const r=sample([
    ...['Вещи','Дорога','Книги','Кино','Продукты'].map((name,i)=>operation('p'+i,1000*(6-i),name)),
    ...['Без категории','Нужно уточнить покупку','Продавец не определён','',undefined]
      .map((name,i)=>operation('u'+i,150,name)),
    operation('refund',-500,'Продукты',{refund_of:'p4'}),
    operation('zero',0,'Ноль'),operation('negative',-500,'Связь'),
  ])
  const {base,groups}=assemble(r).combined
  const top=groups.filter(g=>g.value>0&&g.name!=='Без категории').slice(0,4)
  const rest=groups.filter(g=>g.value>0&&!top.includes(g)).map(g=>g.name)
  const value=base-top.reduce((v,g)=>v+g.value,0)
  const s=scope(rest)
  const text=billing(r,{},s)
  assert.match(text,/<h2>Выбранные категории<\/h2>/)
  assert.ok(text.includes('<p class="bl-total">'+money(value)+'</p>'))
  assert.match(ledger(text),/Продукты/)
  assert.match(ledger(text),/Без категории/)
  assert.equal(ledger(text).match(/Указать категорию/g).length,5)
  assert.deepEqual(selected(r,{},s),['p4','u0','u1','u2','u3','u4','refund'])
  assert.deepEqual(selected(r,{},scope('Без категории')),['u0','u1','u2','u3','u4'])
  assert.deepEqual(selected(r,{u0:{category:'Дорога'}},s),['p4','u1','u2','u3','u4','refund'])
})

test('На экране без раскрытия доступны все покупки, включая 121-ю и более поздние',()=>{
  const r=sample(Array.from({length:135},(_,i)=>operation('r'+i,2500,'Книги')))
  const items=ledger(billing(r,{},scope('Книги')))
  assert.equal(items.match(/data-act="letter"/g).length,135)
  assert.equal(items.match(/data-act="edit"/g).length,135)
  assert.match(items,/data-val="r134"/)
  assert.doesNotMatch(items,/<details/)
})

test('Пустой результат сохраняет сброс и не подменяет год единственным оставшимся',()=>{
  const r=sample([operation('old',33200,'Кино',{date:'2025-03-01'}),operation('new',15500,'Кино')])
  const filter=scope('Кино')
  const text=billing(r,{new:{mark:'hide'}},filter)
  assert.match(text,/data-act="clear-category"/)
  assert.match(text,/нет подтверждённых операций/)
  assert.doesNotMatch(text,/332 ₽|Магазин old/)
  assert.deepEqual(selected(r,{new:{mark:'hide'}},filter),[])
  const noRate=sample([operation('abroad',14300,'Кино',{currency:'KZT'})])
  assert.match(billing(noRate,{},filter),/Нет курса/)
  assert.deepEqual(selected(noRate,{},filter),[])
  assert.deepEqual(selected(noRate,{}, {...filter,currency:'KZT'}),['abroad'])
})

test('Выбор месяца и способа группировки работает внутри категории, текст экранируется',()=>{
  const category='<img src=x>'
  const r=sample([
    operation('jan',2000,category,{title:'<script>',date:'2026-01-03',event_date:'2026-04-04'}),
    operation('apr',3000,category,{date:'2026-04-04',event_date:'2026-05-04'}),
    operation('another',12300,'Другая категория',{date:'2026-04-04'}),
  ])
  const filter={...scope(category),month:'2026-04'}
  assert.deepEqual(selected(r,{},filter),['apr'])
  const byEvent={...filter,basis:'event'}
  assert.deepEqual(selected(r,{},byEvent),['jan'])
  const text=billing(r,{},byEvent)
  assert.match(text,/&lt;img src=x&gt;/)
  assert.match(text,/&lt;script&gt;/)
  assert.doesNotMatch(text,/<img|<script/)
  assert.match(text,/bl-total">20 ₽/)
})

test('Пустой фильтр и подписки сохраняют обычную разметку',()=>{
  const r=sample([operation('p',100,'Кино')])
  for(const category of [null,undefined,'','  ',[],['','   ']]){
    assert.equal(billing(r,{},scope(category)),billing(r,{},scope(undefined)))
  }
  assert.equal(billing(r,{}, {view:'subscriptions',category:'Кино'}),billing(r,{}, {view:'subscriptions'}))
})
