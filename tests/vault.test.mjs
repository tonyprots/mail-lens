import assert from "node:assert/strict"
import test from "node:test"
import { seal, unseal } from "../mail_lens/static/vault.mjs"

const password = "придуманный пароль для теста 🌿"
const sample = {
  report: {
    schema: 1, mode: "general", events: [{ title: "Трамвай в Казани" }],
    sources: { "e-01": { body: true, date: "2026-03-22" } }, coverage: { selected: 1 },
  },
  decisions: { "e-01": "для другого" },
}

test("Точная обратимость для двух разделов, в том числе в представлении со смещением", async () => {
  for (const data of [sample, { report: { schema: 1, mode: "health", documents: [] }, decisions: [] }]) {
    const before = structuredClone(data)
    const file = await seal(data, password)
    assert.ok(file instanceof Uint8Array)
    const shifted = new Uint8Array(file.byteLength + 5)
    shifted.set(file, 3)
    const view = shifted.subarray(3, 3 + file.byteLength)
    assert.deepEqual(await unseal(view, password), data)
    assert.deepEqual(data, before)
    assert.deepEqual(view, file)
  }
})

test("Новая соль и новый вектор при каждой записи, без открытых названий и режима", async () => {
  const a = await seal(sample, password)
  const b = await seal(sample, password)
  assert.notDeepEqual(a.subarray(12, 28), b.subarray(12, 28))
  assert.notDeepEqual(a.subarray(28, 40), b.subarray(28, 40))
  assert.notDeepEqual(a.subarray(40), b.subarray(40))
  assert.doesNotMatch(new TextDecoder().decode(a), /Казани|general|придуманный|decisions/)
})

test("Подмена заголовка, шифротекста, тега или пароля не даёт получить данные", async () => {
  const file = await seal(sample, password)
  const failed = /Проверьте пароль и целостность файла/
  for (const index of [0, 5, 6, 8, 12, 28, 40, file.length - 1]) {
    const changed = file.slice()
    changed[index] ^= 1
    await assert.rejects(unseal(changed, password), failed)
  }
  await assert.rejects(unseal(file.subarray(0, -1), password), failed)
  await assert.rejects(unseal(file, password + "1"), failed)
  await assert.rejects(unseal(new Uint8Array(56), password), failed)
  await assert.rejects(unseal("hello", password), failed)
})

test("Лимиты пароля считают символы, крайние пробелы не превращают короткий пароль в длинный", async () => {
  for (const pass of ["🪶".repeat(11), "а".repeat(1025), "короткий     ", "а".repeat(20) + "\uD800", 123, null]) {
    await assert.rejects(seal(sample, pass), /Пароль/)
    await assert.rejects(unseal(new Uint8Array(), pass), /Пароль/)
  }
  const exact = "🪶".repeat(12)
  assert.deepEqual(await unseal(await seal(sample, exact), exact), sample)
})

test("Копия принимает только объект указанной схемы и чистые данные JSON", async () => {
  const cycle = {}
  cycle.bad = cycle
  for (const data of [
    null, {}, { ...sample, extra: true }, { ...sample, decisions: null }, { ...sample, report: [] },
    { ...sample, report: { schema: 2, mode: "general" } }, { ...sample, report: { schema: 1, mode: "other" } },
    ...[cycle, { x: Infinity }, { x: undefined }, { x: NaN }, { x: 10n }, new Date(), new Array(5),
        { toJSON() { return {} } }, Object.create({ bad: true }), { [Symbol("hidden")]: 1 },
        { get hidden() { throw new Error("Свойство не должно читаться") } },
        { a: { prototype: {} } }, { constructor: 1 }, JSON.parse('{"a":[{"__proto__":{}}]}'),
    ].map(decisions => ({ ...sample, decisions })),
  ]) {
    await assert.rejects(seal(data, password), /не соответствует формату/)
  }
})

test("Слишком большие файлы и поля отклоняются до вывода ключа", async () => {
  await assert.rejects(unseal(new Uint8Array(16 * 1024 * 1024 + 57), password), /слишком много данных/)
  let nested = {}
  for (let i = 0; i < 35; i++) nested = { nested }
  for (const decisions of [nested, { ["a".repeat(257)]: 1 }, { big: "я".repeat(16_385) }, Array(50_001).fill(0)]) {
    await assert.rejects(seal({ ...sample, decisions }, password), /слишком много данных/)
  }
})

// Независимый изготовитель копии первой версии с заданным числом итераций.
async function encryptedCopy(json, iterations) {
  const raw = new TextEncoder().encode(password)
  const header = new Uint8Array(40)
  header.set(new TextEncoder().encode("MLENS\x01\x00\x00"))
  new DataView(header.buffer).setUint32(8, iterations, false)
  crypto.getRandomValues(header.subarray(12))
  const base = await crypto.subtle.importKey("raw", raw, "PBKDF2", false, ["deriveKey"])
  const key = await crypto.subtle.deriveKey({
    name: "PBKDF2", salt: header.subarray(12, 28), hash: "SHA-256", iterations,
  }, base, { name: "AES-GCM", length: 256 }, false, ["encrypt"])
  const ciphertext = await crypto.subtle.encrypt({
    name: "AES-GCM", iv: header.subarray(28), additionalData: header, tagLength: 128,
  }, key, new TextEncoder().encode(json))
  return new Uint8Array([...header, ...new Uint8Array(ciphertext)])
}

test("Запись сохраняет совместимость, чтение использует число итераций из заголовка", async () => {
  const original = await seal(sample, password)
  assert.equal(new DataView(original.buffer).getUint32(8, false), 600_000)
  const file = await encryptedCopy(JSON.stringify(sample), 1_000_000)
  assert.deepEqual(await unseal(file, password), sample)
  new DataView(file.buffer).setUint32(8, 600_000, false)
  await assert.rejects(unseal(file, password), /Проверьте пароль и целостность файла/)
})

test("Число итераций ограничено до начала работы PBKDF2", async t => {
  const file = await seal(sample, password)
  const derive = t.mock.method(crypto.subtle, "deriveKey", async () => { throw new Error() })
  for (const n of [0, 599_999, 5_000_001, 0xffffffff]) {
    new DataView(file.buffer).setUint32(8, n, false)
    await assert.rejects(unseal(file, password), /Проверьте пароль и целостность файла/)
  }
  assert.equal(derive.mock.callCount(), 0)
  new DataView(file.buffer).setUint32(8, 5_000_000, false)
  await assert.rejects(unseal(file, password), /Проверьте пароль и целостность файла/)
  assert.equal(derive.mock.calls[0].arguments[0].iterations, 5_000_000)
})

test("Подлинная копия с запрещённым ключом не проходит проверку после расшифровки", async () => {
  const malicious = '{"report":{"mode":"general","schema":1},"decisions":{"x":{"__proto__":{"unsafe":true}}}}'
  const file = await encryptedCopy(malicious, 600_000)
  await assert.rejects(unseal(file, password), /не соответствует формату/)
  assert.equal({}.unsafe, undefined)
})
