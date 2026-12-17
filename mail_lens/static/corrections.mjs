// Поправки владельца применяем поверх исходного снимка только в этой вкладке.
import {leisure,excludedLeg} from './model.mjs'
import {seal,unseal,VaultError} from './vault.mjs'

const invalid=()=>new VaultError('Файл не содержит допустимого списка поправок.')
const validDate=value=>typeof value==='string'&&/^\d{4}-\d\d-\d\d$/.test(value)&&!value.startsWith('0000')&&
  Number.isFinite(Date.parse(value))&&new Date(value).toISOString().slice(0,10)===value
export const canCorrectDate=e=>leisure(e)&&(['planned','changed'].includes(e.status)||e.status==='review'&&e.ticket===true)

function dated(e,date){
  if(!canCorrectDate(e)||!validDate(date))throw new VaultError('Укажите существующую дату события.')
  let end=''
  if(e.date&&e.end&&e.end>=e.date){
    end=new Date(Date.parse(date)+(Date.parse(e.end)-Date.parse(e.date))).toISOString().slice(0,10)
    if(!validDate(end))throw new VaultError('Дата окончания события выходит за пределы календаря.')
  }
  return {...e,date,end,status:e.status==='review'?'planned':e.status}
}

export function corrected(raw,changes){
  if(!changes.size)return raw
  const trips=raw.trips.filter(t=>changes.get(t.id)?.kind!=='exclude')
  const removed=new Set()
  if(trips.length!==raw.trips.length){
    for(const t of raw.trips)if(changes.get(t.id)?.kind==='exclude')for(const id of t.events)removed.add(id)
    for(const t of trips)for(const id of t.events)removed.delete(id)
  }
  const events=raw.events.map(e=>{
    // Участок может встречаться в нескольких маршрутах. Отдельные экскурсии остаются в афише.
    if(removed.has(e.id)&&!leisure(e))return {...e,[excludedLeg]:true}
    const fix=changes.get(e.id)
    return fix?.kind==='date'?dated(e,fix.date):e
  })
  // Даты чеков, суммы, привязки и исходные записи остаются нетронутыми.
  return {...raw,events,trips}
}

// Сопоставляем только те же исходные письма и тот же состав маршрута.
// В зашифрованный файл отправляем лишь хеш, вид поправки и новую дату.
function fingerprints(raw){
  const events=new Map(raw.events.map(e=>[e.id,e]))
  const encoder=new TextEncoder()
  function record(row){
    if(!row?.sources?.length)throw invalid()
    const sources=[...row.sources].sort().map(id=>{
      const source=raw.sources[id]
      if(!source)throw invalid()
      return [id,source.date,source.domain,source.subject]
    })
    return [row.id,row.kind,row.status,row.title,row.date,row.end,row.time,row.booked,row.ticket,row.city,row.origin,sources]
  }
  return async row=>{
    const members=row.events?[...row.events].sort().map(id=>record(events.get(id))):[]
    const data=encoder.encode(JSON.stringify([record(row),members]))
    const bytes=await crypto.subtle.digest('SHA-256',data)
    return Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('')
  }
}

function checkList(report,decisions){
  if(report.mode!=='general'||report.format!=='lensfix-1'||Object.keys(report).length!==3||
    !Array.isArray(decisions)||!decisions.length)throw invalid()
  const seen=new Set()
  for(const item of decisions){
    if(typeof item?.hash!=='string'||!/^[a-f0-9]{64}$/.test(item.hash)||seen.has(item.hash))throw invalid()
    if(item.kind==='date'?Object.keys(item).length!==3||!validDate(item.date):
      item.kind!=='exclude'||Object.keys(item).length!==2)throw invalid()
    seen.add(item.hash)
  }
}

export async function sealCorrections(raw,changes,pass){
  if(raw.mode!=='general')throw invalid()
  if(!globalThis.crypto?.subtle)throw new VaultError('Браузер не поддерживает шифрование файлов.')
  const hash=fingerprints(raw)
  const decisions=[]
  for(const row of [...raw.events,...raw.trips]){
    const fix=changes.get(row.id)
    if(!fix)continue
    const kind=row.events?'exclude':'date'
    if(kind!==fix.kind)throw invalid()
    if(kind==='date')dated(row,fix.date)
    decisions.push({hash:await hash(row),kind,...(kind==='date'?{date:fix.date}:{})})
  }
  if(decisions.length!==changes.size)throw invalid()
  return seal({report:{schema:1,mode:'general',format:'lensfix-1'},decisions},pass,checkList)
}

export async function loadCorrections(raw,changes,bytes,pass){
  if(raw.mode!=='general')throw invalid()
  const data=await unseal(bytes,pass)
  checkList(data.report,data.decisions)
  const pending=new Map(data.decisions.map(fix=>[fix.hash,fix]))
  const kinds=new Set(data.decisions.map(fix=>fix.kind))
  const rows=kinds.has('date')?raw.events.filter(canCorrectDate):[]
  if(kinds.has('exclude'))for(const trip of raw.trips)rows.push(trip)
  const hash=fingerprints(raw)
  const matches=new Map()
  for(let i=0;i<rows.length;i+=64){
    const batch=rows.slice(i,i+64)
    const keys=await Promise.all(batch.map(hash))
    keys.forEach((key,j)=>{
      if(pending.has(key))matches.set(key,matches.has(key)?null:batch[j])
    })
  }
  const merged=new Map(changes)
  for(const [key,row] of matches){
    if(!row||merged.has(row.id))continue
    const fix=pending.get(key)
    if(row.events&&fix.kind==='exclude')merged.set(row.id,{kind:'exclude'})
    if(!row.events&&fix.kind==='date'){
      dated(row,fix.date)
      merged.set(row.id,{kind:'date',date:fix.date})
    }
  }
  const added=merged.size-changes.size
  return {changes:merged,added,skipped:pending.size-added}
}
