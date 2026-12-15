import assert from 'node:assert/strict'
import test from 'node:test'
import {assemble} from '../mail_lens/static/annual.mjs'
import {newStory,wrapped,information,stampOptions} from '../mail_lens/static/wrapped.mjs'
import {brandMark,logo} from '../mail_lens/static/brands.mjs'
import {listsPage,unsubscribeTargets} from '../mail_lens/static/hub.mjs'
import {inRubles} from '../mail_lens/static/exchange.mjs'
import {billing,billingPeriod,reminderOn} from '../mail_lens/static/billing.mjs'
import {shows} from '../mail_lens/static/shows.mjs'

const date='2026-12-11'
const empty={mode:'general',events:[],trips:[],lists:[],subscriptions:[],asof:'2026-12-13',sources:{},operations:[]}
const op={id:'a',title:'Продавец',date,status:'confirmed',currency:'USD',amount:100,category:'Книги',sources:['s']}
const money={...empty,operations:[op,{...op,id:'b',currency:'EUR'},{...op,id:'c',currency:'RUB'},
  {...op,id:'d',date:'2026-12-13',amount:-100,refund_of:'a'},{...op,id:'e',status:'pending'}]}
test('Один итог, пересчёт возврата на его дату, исходный чек не меняется',()=>{
  const deck=assemble(money)
  assert.equal(deck.combined.net,8277+9006+100-8279)
  assert.equal(deck.combined.converted,3)
  assert.equal(deck.combined.missing.length,0)
  assert.equal(op.currency,'USD')
  const s={...newStory(),id:'money'}
  const html=wrapped(deck,s)
  assert.match(html,/<b class="wr-sum">91,04 ₽<\/b>/)
  assert.match(html,/wr-picto/)
  assert.doesNotMatch(html,/wr-currency|USD|EUR/)
  assert.match(information(deck,s),/\(1 \$\)/)
  assert.match(billing(money),/bl-total">91,04 ₽/)
  assert.equal(assemble(money,{a:{mark:'hide'}}).combined.net,9106)
})
test('Если нет курса, открывается исходная валюта и итог не притворяется нулём',()=>{
  const r={...empty,operations:[{...op,currency:'KZT'}]}
  const m=assemble(r)
  assert.equal(m.combined.missing.length,1)
  assert.match(wrapped(m,{...newStory(),id:'money'}),/Нет курса/)
  assert.match(billing(r),/1 ₸/)
  const pair=inRubles([{...op,amount:5000},{...op,amount:-5000}])
  assert.deepEqual(pair.items.map(o=>o.amount),[413859,-413859])
})

test('Открытка открывается с полным набором показателей. Снятые флажки не включаются при смене формата',()=>{
  const deck=assemble({...money,profile:{months:[{month:'2026-03',received:18,sent:6}]}})
  const story={...newStory(),id:'stamp'}
  const html=wrapped(deck,story)
  assert.equal(story.format,1)
  assert.equal(story.design,0)
  assert.deepEqual([...stampOptions(deck,story).matchAll(/data-print="(\w+)" checked/g)].map(m=>m[1]),['received','sent','rhythm'])
  assert.match(html,/data-act="wr-custom"/)
  assert.match(html,/Выбрать данные · 3 из 3/)
  assert.equal((html.match(/data-act="wr-design"/g)||[]).length,3)
  assert.doesNotMatch(html,/Telegram|data-act="wr-share"|data-act="wr-video"/)
  assert.match(html,/data-act="wr-zoom"/)
  assert.doesNotMatch(html,/t\.me\/|tg:\/\//)
  assert.equal((stampOptions(deck,story).match(/ checked/g)||[]).length,3)
  assert.doesNotMatch(html,/type="checkbox"/)
  assert.match(decodeURIComponent(html),/github\.com\/(?!username\/)[\w-]+\/mail-lens/)
  story.selected=['sent']
  story.format=0
  for(const design of [0,1,2]){
    story.design=design
    const updated=wrapped(deck,story)
    assert.equal((updated.match(/class="wr-choice wr-preview"/g)||[]).length,1)
    assert.ok(updated.includes('data-val="'+design+'" class="wr-choice wr-preview"'))
    assert.match(updated,/Выбрать данные · 1 из 3/)
    const options=stampOptions(deck,story)
    assert.match(options,/data-print="sent" checked/)
    assert.doesNotMatch(options,/data-print="(received|rhythm)" checked/)
    const svg=decodeURIComponent(updated)
    assert.match(svg,/width="1080" height="1080"/)
    assert.match(svg,/data-stat="sent"/)
    assert.doesNotMatch(svg,/data-stat="received"/)
  }
  story.selected=[]
  assert.match(wrapped(deck,story),/Выбрать данные · 0 из 3/)
  assert.doesNotMatch(stampOptions(deck,story),/ checked/)
})

test('Рассылки объединяются по сервису, исторические подписки не входят в активные, значки локальны',()=>{
  const r={...money,lists:[{id:'m',title:'Every',recent:4},{id:'n',title:'Every',recent:2},{id:'k',title:'<img>',recent:1}],
    subscriptions:[{id:'j',title:'Иви',status:'possible',history_only:true},{id:'l',title:'Иви',status:'active'}]}
  const d=assemble(r)
  assert.equal(d.actions.subscriptions,1)
  assert.equal(d.brands.lists[0].count,6)
  assert.equal(logo('__proto__'),'')
  const out=wrapped(d,{...newStory(),id:'next'})
  assert.equal((out.match(/viewBox="0 0 48 48"/g)||[]).length,3)
  assert.doesNotMatch(out,/<img|href=| src=|<script/)
  assert.match(out,/&lt;img&gt;/)
})

test('Безопасные домены, отдельное подтверждение для платформы и отсутствие фиктивной кнопки',()=>{
  const row={title:'Клуб',id:'list',sources:['m'],recent:1}
  const r={...empty,lists:[row],sources:{m:{domain:'news.example.org',subject:'Выпуск'}}}
  const check=link=>unsubscribeTargets({...r,optOutReview:{list:link}}).list
  assert.equal(check('https://foo.list-manage.com/unsubscribe/test').review,true)
  for(const url of ['https://list-manage.com.evil.example/unsubscribe','https://list-manage.com/path?unsubscribe=1',
    'https://list-manage.com/unsubscribe?next=test','https://list-manage.com/unsubscribe/../other',
    'https://list-manage.com/u/123','javascript:alert(1)','https://user@list-manage.com/unsubscribe']){
    assert.equal(check(url),undefined)
  }
  assert.doesNotMatch(listsPage(r,{}),/data-act="unsubscribe"|Отписаться в Почте/)
  const safe=unsubscribeTargets({...r,optOut:{list:'https://news.example.org/leave'}})
  assert.match(listsPage(r,{}, {},safe),/Отписаться ↗/)
})

test('История не предлагает напоминания, отмену и прогноз на месяц',()=>{
  const past={id:'a',status:'possible',title:'Клуб',history_only:true,next_date:'2027-01-01'}
  const stopped={...past,id:'b',status:'cancelled'}
  const out=billing({...empty,subscriptions:[past,stopped]},{},{view:'subscriptions',scope:'past'})
  assert.doesNotMatch(out,/календарь|К отмене|На ближайшие 30 дней/)
  assert.equal(reminderOn(past,empty.asof),'')
  assert.equal(reminderOn({...past,history_only:false,next_date:'2022-05-01',access_until:'2027-05-02'},empty.asof),'2027-05-02')
})
test('CSV и экран используют один период после смены даты учёта',()=>{
  const rows=[{...op,event_date:'2027-02-02'}]
  const view={year:'2026',month:'2026-12',basis:'event'}
  assert.deepEqual(billingPeriod(rows,view),{year:'2027',month:'',years:['2027']})
  assert.match(billing({...empty,operations:rows},{},{...view,view:'money'}),/2027 год/)
})
test('В истории продлений доступны все подтверждения, даже при смене цен',()=>{
  const yearly={id:'x',sources:['a','b'],status:'possible',history_only:true,cycle:'year',title:'Клуб',
    renewals:[{date:'2024-01-03',source:'a',amount:12300,currency:'RUB'},{date:'2025-01-03',source:'b',amount:45600,currency:'RUB'}]}
  const report={...empty,subscriptions:[yearly],sources:{a:{date:'2024-01-03'},b:{date:'2025-01-03'}}}
  const out=billing(report,{}, {view:'subscriptions',scope:'year',query:'123'})
  assert.match(out,/Годовая подписка/)
  assert.match(out,/Прошлые подписки/)
  assert.ok(out.indexOf('123 ₽')<out.indexOf('456 ₽'))
  assert.match(out,/data-val="a"/)
  assert.doesNotMatch(out,/Календарь списаний|Прогноз на/)
})
test('Внутри билета есть зал, адрес, связанная оплата и время окончания на следующий день',()=>{
  const event={id:'e',title:'Лунное затмение',kind:'culture',date,time:'22:00',end:'2026-12-12',end_time:'01:00',
    sources:['a'],ticket:true,status:'planned',city:'Москва',venue:'Главный зал',address:'ул. Зелёная, 1'}
  const html=shows({...empty,events:[event],operations:[{...op,event:'e'}]})
  assert.match(html,/22:00–01:00 \(12 декабря\)/)
  assert.match(html,/По чеку/)
  assert.match(html,/ул\. Зелёная/)
  assert.match(html,/События по городам/)
  assert.doesNotMatch(html,/Где проходили события/)
})

test('Для тарифов одного сервиса используется один встроенный значок',()=>{
  const groups=[
    ['Яндекс Плюс','Яндекс Плюс · Тестовая опция','Яндекс Плюс · Годовая подписка'],
    ['ChatGPT','ChatGPT Pro','Chat GPT – Plus','OpenAI','OpenAI API','ChatGPT Team'],
    ['Claude','Claude Ultra','Claude Max 5x','Claude Max 20×','Anthropic API'],
    ['ElevenLabs','ElevenLabs Starter','ELEVEN LABS Creator','ElevenLabs Business'],
    ['YouTube','YouTube Premium','YouTube Music Premium'],
    ['Tilda','Tilda Personal','Tilda Business'],['Облако Mail','Облако Mail.ru'],
    ['GitHub','GitHub Copilot'],['Иви','ivi'],['СберПрайм','Сбер Прайм']
  ]
  for(const [brand,...variants] of groups){
    const svg=logo(brand)
    assert.match(svg,/^<svg [^>]*viewBox="0 0 48 48"/,brand)
    assert.doesNotMatch(svg,/<(?:script|image|use|foreignObject)\b|\bhref=|url\(/i)
    for(const name of variants)assert.equal(logo(name),svg,name)
  }
  for(const name of ['Telegram Premium','Spotify Premium','Яндекс 360','МТС Premium',
    'Т-Банк Pro','VK Музыка','Netflix','Okko','KION','Perplexity Pro','Cursor Pro','Apple Music',
    'Apple One','iCloud+','Microsoft 365','Газпром Бонус','Telemetr','OpenRouter','Slack','Zoom']){
    assert.match(logo(name),/^<svg /,name)
  }
  for(const name of ['NotOpenAI','ChatGPT Prose','Claude Monet','Новый сервис','',null,{}]){
    assert.equal(logo(name),'')
  }
  assert.equal(logo('Яндекс Плюс · <test>'),logo('Яндекс Плюс'))
})

test('Аватар выбирается по известному имени, домену либо безопасным инициалам',()=>{
  assert.equal(brandMark('Яндекс Плюс','news.tbank.ru'),logo('Яндекс Плюс'))
  assert.equal(brandMark('Клуб','News.Aviasales.ru.'),logo('Aviasales'))
  assert.equal(brandMark('Яндекс Такси'),logo('Яндекс Go'))
  assert.equal(brandMark('mail.booking.com'),logo('Booking.com'))
  const initials=brandMark('«Мой театр»')
  assert.match(initials,/>МТ<\/text>/)
  assert.equal(brandMark('«МОЙ ТЕАТР»','notgithub.com'),initials)
  assert.equal(brandMark('«Мой театр»','github.com.example.org'),initials)
  for(const name of ['  ','&','<svg onload=bad()>','🧡','<script>','__proto__','Привет <img>']){
    const mark=brandMark(name)
    assert.match(mark,/^<svg [^>]+aria-hidden="true"/)
    assert.doesNotMatch(mark,/<(?:script|image|img|use|foreignObject)\b|\bhref=|url\(|onload=/i)
    assert.match(mark,/>[\p{L}\p{Nd}@]{1,2}<\/text>/u)
  }
})
