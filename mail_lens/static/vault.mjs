// Заголовок первой версии целиком входит в аутентифицируемые данные AES-GCM.
const encoder = new TextEncoder()
const prefix = encoder.encode("MLENS\x01\x00\x00")
const minRounds = 600_000
const maxRounds = 5_000_000
const writeRounds = minRounds
const headerSize = 40
const tagSize = 16
const maxPayload = 16 * 1024 * 1024
export const maxCopyBytes = maxPayload + headerSize + tagSize
export const VaultError = class extends Error {}
const forbidden = new Set(["__proto__", "constructor", "prototype"])
const invalid = "Копия не соответствует формату отчёта."
const damaged = "Не удалось открыть копию. Проверьте пароль и целостность файла. Если буквы выглядят одинаково, попробуйте вставить исходный пароль целиком."
const tooLarge = "В копии слишком много данных. Попробуйте выбрать меньше писем или сократить период."
const noCrypto = "Браузер не поддерживает защищённую копию. Откройте приложение на localhost или по HTTPS."

function requireCrypto(passphrase) {
  if (!globalThis.crypto?.subtle || !globalThis.crypto.getRandomValues) throw new VaultError(noCrypto)
  if (typeof passphrase !== "string" || passphrase.length > 2048 || /[\uD800-\uDFFF]/u.test(passphrase)
      || [...passphrase.trim()].length < 12 || [...passphrase].length > 1024) {
    throw new VaultError("Пароль должен содержать от 12 до 1024 символов. Пробелы по краям не учитываются при проверке минимума.")
  }
}

function plainObject(value) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) return false
  const proto = Object.getPrototypeOf(value)
  return proto === Object.prototype || proto === null
}

// Проверка симметрична. Даже обладатель пароля может подсунуть в приложение
// подлинно зашифрованный JSON со сломанной структурой или опасными ключами.
function validate(value) {
  let nodes = 0
  let size = 0
  const active = new Set()
  function visit(item, depth) {
    if (++nodes > 1_000_000 || depth > 32 || ++size > maxPayload) throw new VaultError(tooLarge)
    if (item === null || typeof item === "boolean" || Number.isFinite(item)) return
    if (typeof item === "string") {
      size += item.length
      if (item.length > 16_384 || size > maxPayload) throw new VaultError(tooLarge)
      return
    }
    const array = Array.isArray(item)
    if (array ? Object.getPrototypeOf(item) !== Array.prototype : !plainObject(item)) throw new VaultError(invalid)
    if (active.has(item)) throw new VaultError(invalid)
    active.add(item)
    const keys = Reflect.ownKeys(item)
    if (keys.length > 50_000 + Number(array)) throw new VaultError(tooLarge)
    if (array && keys.length !== item.length + 1) throw new VaultError(invalid)
    for (const key of keys) {
      if (array && key === "length") continue
      if (typeof key !== "string" || forbidden.has(key)) throw new VaultError(invalid)
      if (array && (!/^(?:0|[1-9]\d*)$/.test(key) || Number(key) >= item.length)) throw new VaultError(invalid)
      if (key.length > 256) throw new VaultError(tooLarge)
      if (!array) size += key.length
      const field = Object.getOwnPropertyDescriptor(item, key)
      if (!field?.enumerable || !Object.hasOwn(field, "value")) throw new VaultError(invalid)
      visit(field.value, depth + 1)
    }
    active.delete(item)
  }
  visit(value, 0)
  if (!plainObject(value) || Object.keys(value).length !== 2
      || !Object.hasOwn(value, "report") || !Object.hasOwn(value, "decisions")
      || !plainObject(value.report) || !Object.hasOwn(value.report, "schema") || value.report.schema !== 1
      || !Object.hasOwn(value.report, "mode") || !["general", "health"].includes(value.report.mode)
      || (!plainObject(value.decisions) && !Array.isArray(value.decisions))) throw new VaultError(invalid)
}

async function derive(header, passphrase, usage, iterations) {
  const raw = encoder.encode(passphrase)
  try {
    const base = await crypto.subtle.importKey("raw", raw, "PBKDF2", false, ["deriveKey"])
    return await crypto.subtle.deriveKey({
      name: "PBKDF2", hash: "SHA-256", salt: header.subarray(12, 28), iterations,
    }, base, { name: "AES-GCM", length: 256 }, false, [usage])
  } finally {
    raw.fill(0)
  }
}

function cipher(header) {
  return { name: "AES-GCM", iv: header.subarray(28, 40), additionalData: header, tagLength: tagSize * 8 }
}

export async function seal(value, passphrase, verifyReport) {
  requireCrypto(passphrase)
  validate(value)
  verifyReport?.(value.report, value.decisions)
  const plain = encoder.encode(JSON.stringify(value))
  try {
    if (plain.length > maxPayload) throw new VaultError(tooLarge)
    const out = new Uint8Array(headerSize + plain.length + tagSize)
    const header = out.subarray(0, headerSize)
    header.set(prefix)
    new DataView(header.buffer).setUint32(8, writeRounds, false)
    try {
      crypto.getRandomValues(header.subarray(12))
      const key = await derive(header, passphrase, "encrypt", writeRounds)
      out.set(new Uint8Array(await crypto.subtle.encrypt(cipher(header), key, plain)), headerSize)
    } catch {
      throw new VaultError("Не удалось зашифровать копию на этом устройстве.")
    }
    return out
  } finally {
    plain.fill(0)
  }
}

export async function unseal(bytes, passphrase) {
  requireCrypto(passphrase)
  if (!(bytes instanceof Uint8Array) || bytes.byteLength <= headerSize + tagSize) throw new VaultError(damaged)
  if (bytes.byteLength > maxCopyBytes) throw new VaultError(tooLarge)
  const input = new Uint8Array(bytes)
  const header = input.subarray(0, headerSize)
  // До проверки тега заголовку нельзя доверять. Ограничиваем стоимость вывода ключа.
  const iterations = new DataView(input.buffer).getUint32(8, false)
  if (!prefix.every((byte, i) => byte === header[i])
      || iterations < minRounds || iterations > maxRounds) throw new VaultError(damaged)
  let plain, value
  try {
    const key = await derive(header, passphrase, "decrypt", iterations)
    plain = new Uint8Array(await crypto.subtle.decrypt(cipher(header), key, input.subarray(headerSize)))
    value = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(plain))
  } catch {
    throw new VaultError(damaged)
  } finally {
    plain?.fill(0)
  }
  validate(value)
  return value
}
