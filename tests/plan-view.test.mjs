import assert from 'node:assert/strict'
import test from 'node:test'
import {billing,reminderOn,upcoming,plans} from '../mail_lens/static/billing.mjs'

const asof='2026-12-14'
const plan={id:'a',title:'Claude',plan_name:'Max',status:'possible',history_only:false,
  next_date:'',next_estimated:false,amount:7300,currency:'USD',sources:['s'],
  renewals:[{date:'2026-11-04',source:'s',amount:7300,currency:'USD'}]}
const report=subscriptions=>({subscriptions,asof,sources:{s:{date:'2026-11-04',domain:'ivi.ru'}}})
const render=(subscriptions,query='',scope='')=>billing(report(subscriptions),{},{view:'subscriptions',query,scope})

test('В закрытой строке одна дата и цена, история и управление видны после раскрытия',()=>{
  const active={...plan,title:'Иви',plan_name:'',status:'active',cycle:'month',next_date:'2026-12-18'}
  const view=render([active])
  const [summary,body]=view.split('</summary>')
  assert.match(summary,/1 списание с 14\sдекабря по 12\sянваря/)
  assert.match(summary,/datetime="2026-12-18" aria-label="Списание 18\sдекабря 2026">18\sдекабря<\/time>/)
  assert.match(summary,/73\s\$<small>в месяц/)
  assert.doesNotMatch(summary,/Продлено|ноября|К отмене|<button/)
  assert.match(body,/Продлено 4\sноября 2026/)
  assert.match(body,/data-act="calendar"/)
  assert.match(body,/class="bl-manage"[^]*К отмене[^]*<\/details>/)
  assert.doesNotMatch(render([{...active,sources:[]}]),/bl-manage/)
})

test('Подписка без цены и логотипа сохраняет название, не добавляет сумму и не создаёт разметку',()=>{
  const view=render([{...plan,title:'<тест>',status:'active',next_date:'2026-12-18',amount:null,renewals:[]}])
  assert.match(view,/bl-plan-icon" aria-hidden="true"><svg [^]*?>Т<\/text>/)
  assert.match(view,/&lt;тест&gt; · Max/)
  assert.match(view,/Цена неизвестна/)
  assert.doesNotMatch(view,/<тест>|0\s₽|1 списание с/)
})

test('Лимит видимых подписок не уменьшает сумму прогноза по всем совпадениям',()=>{
  const data=report(Array.from({length:21},(_,i)=>({...plan,id:String(i),title:'Курс '+i,
    status:'active',amount:1000,next_date:'2026-12-18'})))
  const first=plans(data,{},{query:'Курс'},true)
  assert.match(first,/210\s\$/)
  assert.match(first,/data-act="plan-more"/)
  assert.doesNotMatch(first,/Курс 20/)
  const expanded=plans(data,{},{query:'Курс',limits:{soon:40}},true)
  assert.match(expanded,/Курс 20/)
  assert.doesNotMatch(expanded,/data-act="plan-more"/)
  assert.match(plans(data,{},{query:'Курс 20'},true),/Курс 20/)
})

test('Сервис, тариф, сумма и название компании находятся по частям без склейки разных продуктов',()=>{
  const plans=[plan,{...plan,id:'b',title:'ChatGPT Team',plan_name:''},
    {...plan,id:'c',title:'Эрарта',plan_name:''},{...plan,id:'d',title:'Иви',plan_name:''},
    {...plan,id:'e',title:'OpenAI API',plan_name:''},{...plan,id:'f',title:'Anthropic API',plan_name:''}]
  for(const [query,id] of [['Claude Max','a'],['max anthropic 73','a'],['OpenAI team','b'],
    ['chatgpt','b'],['erarta','c'],['IVI','d']]){
    const view=render(plans,query)
    assert.match(view,/Без даты списания/)
    assert.deepEqual([...view.matchAll(/data-id="bl-plan-([a-z])"/g)].map(m=>m[1]),[id])
    assert.doesNotMatch(view,/Прогноз на |Списание |Ближайшие 30 дней/)
  }
})

test('Оба названия ведут к одной карточке и письму о переименовании',()=>{
  const ultra={...plan,title:'Claude Ultra',plan_name:'Раньше Claude Max 5x',rename_source:'s'}
  for(const q of ['Max 5х','Ultra','Anthropic']){
    const view=render([ultra],q)
    assert.match(view,/Раньше Claude Max 5x/)
    assert.match(view,/data-act="letter" data-val="s">Письмо о смене названия/)
  }
})

test('Прогноз на полгода виден отдельно от последнего подтверждения',()=>{
  const current={...plan,status:'active',cycle:'halfyear',next_date:'2026-12-25',next_estimated:true,
    title:'Иви',plan_name:'',renewals:[{date:'2026-06-25',source:'s',amount:149900,currency:'RUB'}],
    amount:149900,currency:'RUB'}
  const view=render([current])
  assert.match(view,/Прогноз на 25\sдекабря 2026/)
  assert.match(view,/Продлено 25\sиюня 2026/)
  assert.match(view,/за полгода/)
  assert.doesNotMatch(view,/Списание 25|Даты из писем/)
  assert.deepEqual(upcoming(report([current])),[current])
})

test('Прошедшую дату оплаты нельзя показать как будущую или включить в прогноз',()=>{
  for(const next_estimated of [true,false]){
    const stale={...plan,status:'active',next_date:'2026-12-04',next_estimated,
      confirmations:['2026-10-04','2026-11-04'],cancel_by:'2026-12-02',amount:12000}
    const view=render([stale])
    assert.match(view,/Без даты списания/)
    assert.match(view,/Последнее подтверждение · 4\sноября 2026/)
    assert.match(view,/73\s\$/)
    assert.doesNotMatch(view,/Списание |Прогноз на |bl-next|Срок отказа — |120\s\$|data-act="calendar"/)
    assert.deepEqual(upcoming(report([stale])),[])
  }
})

test('Истёкший доступ без нового подтверждения не продлевается по прогнозу',()=>{
  const expired={...plan,title:'Иви',plan_name:'',status:'active',access_until:'2026-12-03',
    next_date:'2026-12-21',next_estimated:true}
  const view=render([expired,{...plan,id:'b'}],'ivi','past')
  assert.match(view,/Прошлые подписки/)
  assert.match(view,/Доступ до 3\sдекабря 2026/)
  assert.match(view,/срок прошёл/i)
  assert.doesNotMatch(view,/К отмене|Списание |Прогноз на |Без даты списания|data-act="calendar"/)
  assert.equal(reminderOn(expired,asof),'')
  assert.deepEqual(upcoming(report([expired])),[])
})

test('Доступ до сегодняшнего дня включительно не выдаём за платёж',()=>{
  const open={...plan,access_until:asof,renewals:[],amount:null,renewal_amount:15900,renewal_currency:'USD'}
  const view=render([open])
  assert.match(view,/Доступ до 14\sдекабря 2026/)
  assert.match(view,/Без даты списания/)
  assert.doesNotMatch(view,/Прошлые подписки|Прогноз на |Списание |Продление · 159/)
  assert.match(view,/списание не подтверждено/)
  assert.equal(reminderOn(open,asof),asof)
})

test('Более свежий платёж или явная будущая дата важнее старого срока доступа',()=>{
  const renewed={...plan,title:'Claude Max 5x',plan_name:'',access_until:'2026-10-04'}
  const view=render([renewed],'anthropic 5×')
  assert.match(view,/Без даты списания/)
  assert.doesNotMatch(view,/Прошлые подписки|Доступ до 4\sоктября/)
  const scheduled={...plan,status:'active',access_until:'2026-12-01',next_date:'2026-12-17'}
  assert.deepEqual(upcoming(report([scheduled])),[scheduled])
})
