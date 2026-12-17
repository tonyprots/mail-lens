import assert from "node:assert/strict"
import { execFileSync } from "node:child_process"
import test from "node:test"
import {
  categoryOf, nights, renewals, annual, calendar, compare, counted, csv, effective, groups, groupsBy, leisure, periods, personal, sum, validate,
} from "../mail_lens/static/model.mjs"
import { seal, unseal } from "../mail_lens/static/vault.mjs"
import {ordersPage} from '../mail_lens/static/everyday.mjs'

// Клиент получает те же даты, суммы, ключи и связи, что и при штатном запуске.
// Сохранённая копия данных не нужна, во внешний ящик тесты не обращаются.
const python = [
  "from mail_lens import engine, sample",
  "import json",
  "def row(i, day, sub, text):",
  "    return dict(id=str(i), date='2026-02-0'+str(day), sender='ticket@sample.example', subject=sub, text=text)",
  "extra = [row(1,1,'Билет в кино. Заказ № A-23','Фильм: Полдень\\nГород: Казань'),",
  "         row(2,2,'Заказ № A-23 оплачен','Итого 800 ₽. ФН 123456, ФД 1001, ФП 3199.'),",
  "         row(3,3,'Чек возврата по заказу № A-23','Возврат прихода. Итого 200 ₽. ФН 123456, ФД 1002, ФП 4221.'),",
  "         row(4,4,'Чек возврата по заказу № A-23','Возврат прихода. Итого 100 ₽. ФН 123456, ФД 1003, ФП 4222.')]",
  "demos = [engine.report(sample.demo(2026, h), medical=h, today='2026-12-13') for h in (False, True)]",
  "print(json.dumps([*demos,engine.report(extra,today='2026-12-13')]))",
].join("\n")
const [general, medical, partial] = JSON.parse(execFileSync("python3", ["-B", "-c", python], {
  cwd: new URL("../", import.meta.url), encoding: "utf8", timeout: 15_000,
}))

test("Клиент принимает оба отчёта, а медицинские записи изолированы", () => {
  for (const data of [general, medical]) assert.doesNotThrow(() => validate(data))
  assert.equal(general.mode, "general")
  assert.equal(medical.mode, "health")
  assert.equal(general.documents.length, 0)
  assert.ok(medical.documents.length > 0)
  for (const group of groups.filter(group => group !== "documents")) {
    assert.ok(general[group].length > 0)
    assert.equal(medical[group].length, 0)
  }
  assert.deepEqual(periods(medical), ["2026"])
})

test("Защищённая копия с решениями сохраняет обе схемы и связи с источниками", async () => {
  for (const [report, decision] of [
    [general, { [general.events[0].id]: { mark: "visited", note: "С друзьями" } }],
    [medical, { [medical.documents[0].id]: { mark: "doctor" } }],
  ]) {
    const value = { report, decisions: decision }
    const password = "Локальный проверочный пример"
    const result = await unseal(await seal(value, password), password)
    validate(result.report, result.decisions)
    assert.deepEqual(result, value)
  }
})

test("Повреждённые или смешанные отчёты отклоняются до показа", () => {
  for (const invalid of [null, [], 1, "данные", { schema: 1 }]) assert.throws(() => validate(invalid))
  for (const mutate of [
    r => { r.schema++ },
    r => { r.mode = "health" },
    r => { r.asof = "2026-02-29" },
    r => { r.period = ["недавно", "2026-03-05"] },
    r => { r.period = ["2026-05-02", "2026-05-01"] },
    r => { r.period = false },
    r => { r.coverage = null },
    r => { r.coverage.texts = -2 },
    r => { delete r.events },
    r => { r.sources = {} },
    r => { Object.values(r.sources)[0].body = "личный текст" },
    r => { delete Object.values(r.sources)[0].body },
    r => { Object.values(r.sources)[0].text = "лишнее поле" },
    r => { r.events[0].kind = "constructor" },
    r => { r.events[0].status = "посещено" },
    r => { r.events[0].date = "2026-04-31" },
    r => { r.events[0].date = "" },
    r => { r.events[0].time = "99:88" },
    r => { r.events[0].sources = [] },
    r => { r.events[0].sources = [r.events[0].id] },
    r => { r.events[0].title = false },
    r => { r.events[0].id = r.events[1].id },
    r => { r.operations[0].amount = 123.45 },
    r => { r.operations[0].amount = Number.MAX_SAFE_INTEGER },
    r => { r.operations[0].date = "" },
    r => { r.operations[0].refund_of = "nonsense" },
    r => { r.operations[0].refund_of = r.operations[0].id },
    r => { r.operations[0].event_date = "2026-09-10" },
    r => { r.operations[0].currency = "XXX" },
    r => { r.operations[0].event = r.lists[0].id },
    r => { r.trips[0].events = [r.operations[0].id] },
    r => { r.trips[0].end = "2025-01-01" },
    r => { r.trips[0].events = [] },
    r => { delete r.trips[0].city },
    r => { r.subscriptions[0].previous_amount = 0.1 },
    r => { r.subscriptions[0].next_estimated = 0 },
    r => { r.subscriptions[0].price_from = "2026-00-00" },
    r => { r.lists[0].count = "12" },
    r => { r.lists[0].count = -1 },
    r => { r.lists[0].protected = -1 },
    r => { r.lists[0].templates = r.lists[0].count + 1 },
    r => { r.documents.push(medical.documents[0]) },
  ]) {
    const data = structuredClone(general)
    mutate(data)
    assert.throws(() => validate(data), /сводк|отчёт|формат|структур/i, String(mutate))
  }
})

test("Пометки действуют в своём разделе и только для существующих записей", () => {
  const film = general.events[0].id
  const bill = general.operations[0].id
  const category = { category: "Книги", note: "Выбрано вручную", mark: "checked" }
  validate(general, { [film]: { mark: "gift" }, [bill]: category })
  for (const invalid of [
    { [film]: category }, { [bill]: { mark: "visited" } }, { [film]: { mark: "constructor" } },
    { [film]: { note: "ф".repeat(401) } }, { [bill]: { category: "я".repeat(81) } },
    { [film]: { note: 0 } }, { [film]: { mark: false } }, { [bill]: { category: null } },
    { [film]: { raw: "письмо" } }, { [medical.documents[0].id]: { mark: "mine" } },
    { [film]: null }, { bad: {} }, null, [],
  ]) assert.throws(() => validate(general, invalid))
})

test("Билет без даты остаётся на проверке, два частичных возврата учитываются по датам чеков", () => {
  validate(partial)
  const [event] = partial.events
  assert.equal(event.date, "")
  assert.equal(event.status, "review")
  const annualReport = annual(partial, {}, "2026", "event", "RUB")
  assert.equal(annualReport.events.length, 0)
  assert.equal(annualReport.paid.length, 3)
  assert.equal(sum(annualReport.months[1]), 50_000)
  const payment = partial.operations.find(x => x.amount > 0)
  const refunds = partial.operations.filter(x => x.amount < 0)
  assert.ok(refunds.every(x => x.refund_of === payment.id && x.event_date === ""))
  assert.equal(sum(counted(partial, { [payment.id]: { mark: "hide" } })), 0)
  const excessive = structuredClone(partial)
  const first = excessive.operations.find(x => x.amount < 0)
  first.amount = -70_000
  assert.throws(() => validate(excessive))
  first.status = "review"
  assert.doesNotThrow(() => validate(excessive))
  assert.ok(!counted(excessive, {}).includes(first))
})

test("Поступления, возвраты и расходы распределяются по двум календарям без дублирования", () => {
  const paid = annual(general, {}, "2026", "payment", "RUB")
  const event = annual(general, {}, "2026", "event", "RUB")
  const expected = 4_268_850
  assert.equal(sum(paid.paid), expected)
  assert.equal(sum(event.paid), expected)
  assert.equal(sum(paid.months[1]), 240_000)
  assert.equal(sum(event.months[1]), 0)
  assert.equal(sum(event.months[4]), (7_600 + 11_000 + 2_400 - 1_200) * 100)
  assert.ok(event.paid.every(o => o.status === "confirmed" && o.currency === "RUB"))
  assert.equal(new Set(event.months.flat().map(x => x.id)).size, event.paid.length)
  assert.equal(event.months.length, 12)
  const pending = general.operations.find(o => o.status === "pending")
  assert.ok(!event.paid.some(o => o.id === pending.id))
  assert.equal(effective(pending, "event"), pending.date)
  assert.deepEqual(periods(general), ["2026"])
})

test("Исключение покупки исключает её возврат, но не соседние траты", () => {
  const refund = general.operations.find(o => o.amount < 0 && o.status === "confirmed")
  const payment = general.operations.find(o => o.id === refund.refund_of)
  const source = counted(general, {})
  const remaining = counted(general, { [payment.id]: { mark: "hide" } })
  assert.equal(source.length - remaining.length, 2)
  assert.equal(sum(source) - sum(remaining), payment.amount + refund.amount)
  assert.equal(sum(counted(general, { [refund.id]: { mark: "hide" } })), sum(source) - refund.amount)
})

test("Разные валюты и покупка в другом году остаются раздельными", () => {
  const report = structuredClone(general)
  const op = report.operations.find(o => o.amount > 0 && o.event_date)
  op.date = "2025-12-30"
  op.currency = "USD"
  assert.deepEqual(periods(report), ["2026", "2025"])
  const byEvent = annual(report, {}, "2026", "event", "USD")
  assert.deepEqual(byEvent.paid, [op])
  assert.ok(byEvent.all.length > byEvent.paid.length)
  assert.equal(annual(report, {}, "2025", "payment", "RUB").paid.length, 0)
  assert.deepEqual(annual(report, {}, "2025", "payment", "USD").paid, [op])
  assert.deepEqual(annual(report, {}, "2026", "payment", "USD").paid, [])
})

test("Отмены, чужие билеты и пропущенные выходы не образуют личную поездку", () => {
  const itinerary = general.trips[0]
  const item = general.events.find(e => itinerary.events.includes(e.id))
  assert.ok(!personal({ ...item, status: "cancelled" }, {}))
  assert.ok(!personal({ ...item, status: "review" }, {}))
  assert.ok(!personal(item, { [item.id]: { mark: "missed" } }))
  const edits = Object.fromEntries(itinerary.events.map(id => [id, { mark: "gift" }]))
  const year = annual(general, edits, "2026", "event", "RUB")
  assert.ok(!year.trips.includes(itinerary))
  assert.ok(!year.events.some(e => itinerary.events.includes(e.id)))
  assert.equal(year.trips.length, general.trips.length - 1)
  assert.equal(sum(year.paid), sum(counted(general, {})))
  const activities = groupsBy(general.events.filter(leisure), e => e.kind)
  assert.equal(new Map(activities).get("cinema").length, 3)
  assert.equal(new Map(activities).get("excursion").length, 2)
  assert.equal(new Map(activities).has("train"), false)
})

test("Повторный разбор переносит только решения для неизменённых строк и источников", () => {
  const [same, modified, removed] = general.events
  const notes = Object.fromEntries([same, modified, removed].map(row => [row.id, { mark: "star" }]))
  const next = structuredClone(general)
  assert.deepEqual(compare(general, next, notes), { added: 0, removed: 0, changed: 0, edits: notes })
  next.events[1].title += " после переноса"
  next.events[2].id = "event-00000000000000000000"
  const changes = compare(general, next, notes)
  assert.deepEqual(changes, { added: 1, removed: 1, changed: 1, edits: { [same.id]: { mark: "star" } } })
  const corrected = structuredClone(general)
  corrected.sources[same.sources[0]].subject = "Исправленная версия билета"
  const result = compare(general, corrected, notes)
  assert.ok(result.changed >= 1)
  assert.ok(!Object.hasOwn(result.edits, same.id))
})

test("CSV содержит только выбранные финансовые поля и блокирует формулы", () => {
  const refund = general.operations.find(o => o.amount < 0 && o.event_date)
  for (const operator of ["=", "+", "-", "@", "＝", "＋", "－", "＠"]) {
    const edits = { [refund.id]: { category: '\t' + operator + '"формула";\nполе', note: "личная заметка" } }
    const output = csv([refund], edits, "event")
    const lines = output.split("\r\n")
    assert.equal(lines.length, 2)
    assert.ok(lines[1].includes('"\u0027 ' + operator + '""формула""; поле"'))
    assert.ok(lines[1].includes('"' + refund.date + '";"' + refund.event_date + '"'))
    assert.ok(lines[1].endsWith('"' + refund.amount + '";"RUB"'))
    assert.ok(!output.includes("личная заметка") && !output.includes(refund.id) && !output.includes(refund.title))
  }
})

test("Напоминание ICS не раскрывает тариф и блокирует посторонние строки", () => {
  const sub = general.subscriptions[0]
  const text = calendar(sub.cancel_by, sub.id, new Date("2026-12-13T23:15:00Z"))
  assert.match(text, /^BEGIN:VCALENDAR\r\n/)
  assert.match(text, /DTSTAMP:20261213T231500Z\r\n/)
  assert.match(text, /DTSTART;VALUE=DATE:20261218\r\n/)
  assert.match(text, /CLASS:PRIVATE\r\n/)
  assert.match(text, /END:VCALENDAR\r\n$/)
  assert.ok(!text.includes(sub.title))
  assert.ok(!text.includes(String(sub.amount)))
  for (const day of ["2026-02-29", "", "2026-12-18\nATTENDEE:a"]) assert.throws(() => calendar(day, sub.id))
  assert.throws(() => calendar(sub.cancel_by, sub.id + "\r\nSUMMARY:другое событие"))
})

test("Поездки считают ночи по броням, подписки учитывают только явное продление",()=>{
  assert.equal(nights(general.events),5)
  assert.equal(nights(general.events.filter(e=>e.city==="Казань")),2)
  const plan=general.subscriptions[0]
  assert.equal(sum(renewals(general)),49_900)
  assert.equal(renewals(general,6).length,0)
  const altered={...general,subscriptions:[{...plan,status:"cancelled"},{...plan,next_estimated:true},{...plan,amount:null}]}
  assert.deepEqual(renewals(altered),[])
})

test("Изменение категории покупки затрагивает возврат с тем же основанием",()=>{
  const refund=general.operations.find(o=>o.refund_of && o.status==="confirmed")
  const edits={[refund.refund_of]:{category:"Каникулы"}}
  assert.equal(categoryOf(refund,edits),"Каникулы")
  assert.ok(csv([refund],edits,"event").includes("Каникулы"))
  edits[refund.id]={category:"Поправка"}
  assert.equal(categoryOf(refund,edits),"Поправка")
})

test('Проверка дополнительных полей сводки и ссылок на оригиналы',()=>{
  const r=structuredClone(general)
  const k=Object.keys(r.sources)[0]
  r.mailLinks={[k]:'100000'}
  r.shopping=[{title:'Магазин',count:1}]
  r.order_count=1
  const stream=r.lists[0]
  Object.assign(stream,{recent:1,unread:1,previous:0,daily:[1,...Array(29).fill(0)]})
  validate(r)
  for(const field of [{order_count:0},{shopping:[{title:'Магазин',count:0}]},{mailLinks:{[k]:'https://example.invalid'}}]){
    assert.throws(()=>validate({...r,...field}))
  }
  stream.daily[1]=100
  assert.throws(()=>validate(r))
  stream.daily=[]
  assert.throws(()=>validate(r))
})

test('Прокат не дублирует такси, а цена при оформлении не заменяет списание',()=>{
  const source=Object.keys(general.sources)[0]
  const date=general.sources[source].date
  const ride={date,source,mode:'bike',provider:'Велобайк',meters:0,minutes:0,amount:0,currency:''}
  const view={...general,cityRides:[ride]}
  assert.doesNotThrow(()=>validate(view))
  for(const invalid of [{mode:'unknown'},{provider:'https://example.org'},{minutes:-3},{email:'hidden'},{currency:'RUB'}]){
    assert.throws(()=>validate({...general,cityRides:[{...ride,...invalid}]}))
  }
  assert.throws(()=>validate({...view,taxiRides:[{...ride,type:'',hour:12}]}))
  const order={date,sources:[source],title:'Яндекс Лавка',kind:'order',category:'Продукты',status:'ordered',
    amount:null,currency:'',summary:'',checkoutRUB:15220}
  assert.doesNotThrow(()=>validate({...general,shopRecords:[order]}))
  assert.doesNotThrow(()=>validate({...general,shopRecords:[{...order,evidence_conflict:true}]}))
  assert.throws(()=>validate({...general,shopRecords:[{...order,evidence_conflict:'yes'}]}))
  for(const title of ['PiterGSM','Мир Кубиков','SimpleWine','Золотое Яблоко']){
    const item={...order,title,status:'ready',category:'Покупки',checkoutRUB:2050000}
    const data={...general,marketOrders:[],shopRecords:[item],operations:[]}
    assert.doesNotThrow(()=>validate(data))
    assert.equal(sum(counted(data,{})),0)
    const html=ordersPage(data,{year:date.slice(0,4)})
    assert.match(html,/При оформлении 20\s500\s₽/)
    assert.equal((html.match(/20\s500\s₽/g)||[]).length,1)
    for(const invalid of [{status:'paid'},{amount:2050000,currency:'RUB'},{kind:'receipt',status:'receipt'},
                          {title:'Book24'},{title:'Ozon'},{checkoutRUB:0}]){
      assert.throws(()=>validate({...data,shopRecords:[{...item,...invalid}]}))
    }
  }
  for(const invalid of [{amount:15220,currency:'RUB'},{kind:'receipt'},{checkoutRUB:-1},{checkoutRUB:'700'}]){
    assert.throws(()=>validate({...general,shopRecords:[{...order,...invalid}]}))
  }
})
