import {rateEnd} from './cbr.mjs'
import {assemble,eligible,expenseLinks,reviewYears,defaultYear} from './annual.mjs'
import {newStory,wrapped,bindViewer,information,savePicture,saveMovie,sharePicture,shareProject,stampOptions,playCard} from './wrapped.mjs'
import {saveSlide} from './slidepng.mjs'
import {projectURL} from './stamp.mjs'
import {overview,fitChart} from './dashboard.mjs'
import {listsPage,library,directory,unsubscribeTargets,sectionsFor,transportTitle,coverageWarning,verification} from './hub.mjs'
import {journeys} from './journeys.mjs'
import {taxiPage,ordersPage} from './everyday.mjs'
import {billing,billingPeriod,paymentChecks,reminderOn,spendingRows,plans} from './billing.mjs'
import {shows,titleOf} from './shows.mjs'
import {canCorrectDate,corrected,sealCorrections,loadCorrections} from './corrections.mjs'
import {sectionView} from './sections.mjs'
import {seal,unseal,maxCopyBytes,VaultError} from './vault.mjs'
import {categoryOf,nights,renewals,labels,groups,marks,validate,validateCollected,compare,personal,leisure,sum,groupsBy,counted,effective,periods,annual,csv,calendar} from './model.mjs'

const $ = selector => document.querySelector(selector)
const main = $('#reader')
const modal = $('dialog')
const nav = $('nav')
let story=newStory(),deck=null,optOut={},reviewYear,yearPreview=false
bindViewer(main,{data:()=>deck,state:()=>story})
let medicalFilter={}
let billMonth=''
const embedded = $('#snapshot')
const yearWindow = document.documentElement.hasAttribute('data-year-preview')
let original=null,corrections=new Map()
let key = embedded ? '' : location.hash.slice(1)
if(!embedded)history.replaceState(null,'','/')
let restorable=false,lastPing=0,viewTicket='',recovering=false,pendingView=''
const handoffSlot='mail-lens.refresh'
const randomCode=()=>Array.from(crypto.getRandomValues(new Uint8Array(32)),n=>n.toString(16).padStart(2,'0')).join('')
function takeHandoff(){
  try{
    const code=sessionStorage.getItem(handoffSlot)
    sessionStorage.removeItem(handoffSlot)
    if(performance.getEntriesByType('navigation')[0]?.type==='reload'&&/^[a-f0-9]{64}$/.test(code))return code
  }catch{}
  return ''
}
const reloadCode=embedded||yearWindow?'':takeHandoff()
if(reloadCode)key=''
let report, edits={}, current='year', year, currency, basis='payment', selection={},journey={},show={},streams={},links={},hasLibrary=false,medicalView=null,privateTimer
let generation=0, modified=false, idle, lastActivity=0, toastTimer, modalAction, search='', pageSize=40, mode='general'
let index = new Map(), filters={}, job='', historyStack=[]
const names={year:'Моя почта',taxi:'Такси',orders:'Заказы',services:'Сервисы',senders:'Отправители',life:'Поездки',film:'Билеты и события',money:'Деньги',subscriptions:'Подписки',
  lists:'Рассылки',test:'Решения',health:'Здоровье',access:'Подключение почты',privacy:'Настройки'}
const count=(n,one,few,many)=>String(n)+' '+({one,few,many}[new Intl.PluralRules('ru').select(n)]||many)
const kindName={planned:'Билет или бронь',cancelled:'Отмена',changed:'Перенос',review:'Нужно сверить',confirmed:'Учтено',
  pending:'Ждём подтверждения',trial:'Пробный период',active:'Продление',possible:'Проверить продление'}
const formatter=new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2})
const dateFormat = new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'long',year:'numeric',timeZone:'UTC'})
const date = value => value && Number.isFinite(Date.parse(value)) ? dateFormat.format(new Date(value)).replace(/ г\.$/,'') : 'Дата неизвестна'
const period = x => date(x.date)+(x.end && x.end!==x.date ? ' — '+date(x.end) : '')
const money = (cents,code) => cents===null || !code ? 'Цена неизвестна' :
  (cents%100 ? (cents/100).toLocaleString('ru-RU',{minimumFractionDigits:2}) : formatter.format(cents/100))
    + '\u00a0'+({RUB:'₽',EUR:'€',USD:'$'}[code]||(/^[A-Z]{3}$/.test(code)?code:'—'))
const totals = rows => groupsBy(rows,x=>x.currency).map(([code,items])=>money(sum(items),code)).join(' и ') || 'Нет подтверждённых сумм'
import {esc,validateCopy} from './model.mjs'
const noteHTML = value => `<p class="note">${value}</p>`
const note = value => noteHTML(esc(value))
const btn = (act,title,value='',style='')=>`<button type="button" class="${style}" data-act="${act}" data-val="${esc(value)}">${esc(title)}</button>`
const go = (to,title=names[to])=>`<button type="button" data-go="${to}">${esc(title)}</button>`
const actions = content => `<div class="actions">${content}</div>`
const fold = (title,html,id='')=>`<details data-id="${esc(id)}"><summary>${esc(title)}</summary><div class="stack">${html}</div></details>`
const select = (name,options,value,label) => `<select id="${name}" aria-label="${esc(label)}">${options.map(([k,v])=>
  `<option value="${esc(k)}" ${k===value?'selected':''}>${esc(v)}</option>`).join('')}</select>`
const switcher = (act,options,value,style='switch')=>`<div class="${style}">${options.map(([k,v])=>
  `<button type="button" data-act="${act}" data-val="${esc(k)}" aria-pressed="${k===value}">${esc(v)}</button>`).join('')}</div>`
const external = (url,text)=>`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>`
const linkAccess=external('https://yandex.ru/dev/yandex-360/mcp/ru/mail#connect','Инструкция Яндекса')
const linkRevoke=external('https://id.yandex.ru/personal/data-access','Отозвать доступ в Яндекс ID')
const mood = () => report?.demo?'Вымышленный пример':report?.mode==='health'?'Личный раздел':report?'Личная сводка':'Без данных'
const header = (text='',extras='')=>`<div class="row"><h1>${names[current]}</h1>${extras||`<small>${mood()}</small>`}</div>`
  +(text?`<p class="intro">${text}</p>`:'')
const empty = text => `<div class="panel"><h2 class="heading">${text}</h2><p>Попробуйте другой период, уточните темы поиска или выберите файлы.</p>${actions(go('access','Изменить выборку'))}</div>`

class UserError extends Error {}
async function api(action,payload={}){
  if(embedded)throw new UserError('Чтобы обновить данные, попросите агента собрать новый обзор.')
  const timed=['open','status','start','ack','resume','recover'].includes(action)
  const controller=timed?new AbortController():null
  const timer=timed?setTimeout(()=>controller.abort(),25000):null
  try{
    const res=await fetch('/api/'+action,{method:'POST',headers:{'X-Lens':key,'Content-Type':'application/json'},
      body:JSON.stringify(payload),credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'same-origin',
      signal:controller?.signal})
    if(res.status===413) throw new UserError('Общий размер файлов превышает 16 МБ. Загрузите их по частям.')
    if(res.status===403) throw new UserError('Запустите приложение заново, чтобы открыть новый сеанс.')
    const data=await res.json()
    if(!res.ok) throw new UserError(data.error || 'Проверьте параметры разбора.')
    return data
  }finally{clearTimeout(timer)}
}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
async function retryRequest(action,payload,stamp){
  const access=key
  for(let n=0;;n++){
    if(key!==access || (stamp!=null&&stamp!==generation))throw new UserError('Разбор остановлен.')
    try{return await api(action,payload)}catch(error){
      if(error instanceof UserError)throw error
      if(n>=3)throw new UserError('Нет связи с программой на этом компьютере. Проверьте, что она открыта.')
      await wait(300*2**n)
    }
  }
}
function notice(text){
  clearTimeout(toastTimer)
  $('#notice').textContent=text
  $('#notice').hidden=false
  toastTimer=setTimeout(()=>{ $('#notice').hidden=true },4700)
}
function failure(err){
  const msg=err instanceof UserError ? err.message : 'Операция не завершилась. Проверьте файл и работу локального приложения.'
  const spot=modal.open?$('#problem'):$('#error')
  if(!spot) return notice(msg)
  spot.textContent=msg
  spot.hidden=false
  spot.scrollIntoView({block:'nearest'})
}
function closeModal(){
  if(pendingView)api('discard',{job:pendingView}).catch(()=>{})
  pendingView=''
  modalAction=null
  modal.close()
  modal.replaceChildren()
}
function ask(title,content,confirm,fn){
  closeModal()
  modal.innerHTML=`<h2 id="modal-heading">${esc(title)}</h2>${content}<p role="alert" class="warning" id="problem" hidden></p>`+
    actions(btn('ok',confirm,'','primary')+btn('back','Назад'))
  modalAction=fn
  modal.showModal()
}
let outside=false
const backdrop=e=>{
  const b=modal.getBoundingClientRect()
  return e.target===modal&&(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)
}
modal.addEventListener('pointerdown',e=>{outside=backdrop(e)})
modal.addEventListener('click',e=>{if(outside&&backdrop(e))closeModal();outside=false})
modal.addEventListener('cancel',e=>{ e.preventDefault(); closeModal() })
modal.addEventListener('keydown',e=>{
  if(e.key!=='Tab'||!modal.open)return
  const items=[...modal.querySelectorAll('button,a[href],input,textarea,select,summary,[tabindex]')]
    .filter(x=>!x.disabled&&x.tabIndex>=0&&x.getClientRects().length)
  if(!items.length)return
  const edge=e.shiftKey?items[0]:items.at(-1)
  if(document.activeElement!==edge)return
  e.preventDefault()
  const next=e.shiftKey?items.at(-1):items[0]
  next.focus()
})
function idleReset(){
  if(embedded)return
  lastActivity=Date.now()
  if(restorable&&lastActivity-lastPing>=300000){
    lastPing=lastActivity
    api('ping',{job:viewTicket}).catch(()=>{})
  }
  clearTimeout(idle)
  idle=setTimeout(()=>job?idleReset():wipe('Время ожидания истекло. Данные убраны из окна.'),report?.mode==='health'||mode==='health'?300000:1200000)
}
function resetContents(){
  restorable=false
  viewTicket=''
  recovering=false
  generation++
  closeModal()
  deck=null
  optOut={}
  story=newStory()
  reviewYear=undefined
  yearPreview=false
  report=null
  original=null
  corrections=new Map()
  index=new Map()
  edits={}
  historyStack=[]
  modified=false
  mode='general'
  closeLibrary()
  links={}
  hasLibrary=false
  lastActivity=0
  job=''
  filters={}
  search=''
  $('#notice').hidden=true
}
function wipe(msg){
  if(yearPreview){
    resetContents()
    return endScreen('Итоги скрыты после 20 минут бездействия. Эту вкладку можно закрыть. Полный обзор откроется отдельно после завершения сбора.')
  }
  if(job) api('cancel',job==='starting'?{}:{job}).catch(()=>{})
  if(viewTicket) api('discard',{job:viewTicket}).catch(()=>{})
  resetContents()
  navigate('access')
  if(msg) notice(msg)
}
// Истории в файле или временной вкладке не управляют сбором.
function showYear(r){
  key=''
  validateCollected(r)
  if(r.mode!=='general'||r.coverage.year_preview!==true)throw new UserError('Не удалось открыть итоги года.')
  yearPreview=true
  report=r
  document.title='Мой '+r.asof.slice(0,4)+' · Разбор почты'
  document.documentElement.setAttribute('data-year-preview','')
  idleReset()
  navigate('wrapped')
}
function install(r,decisions={},live=false,verify=validate,ticket=''){
  verify(r,decisions)
  if(viewTicket)api('discard',{job:viewTicket}).catch(()=>{})
  resetContents()
  if(ticket){
    viewTicket=ticket
    restorable=true
    lastPing=Date.now()
  }
  const firstView=live&&[true,'stamp'].includes(r.showWrapped)&&eligible(r,decisions)?'wrapped':'year'
  if(firstView==='wrapped'&&r.showWrapped==='stamp')story.id='stamp'
  delete r.showWrapped
  links=live?r.mailLinks||{}:{}
  optOut=live?unsubscribeTargets(r):{}
  delete r.optOut
  delete r.optOutReview
  delete r.mailLinks
  report=r
  if(embedded&&r.mode==='general')original=r
  mode=r.mode
  edits=decisions
  for(const g of groups) for(const row of r[g]) index.set(row.id,{row,group:g})
  const currentYear=r.asof.slice(0,4)
  year=counted(r,decisions).some(o=>o.date.startsWith(currentYear+'-'))?currentYear:''
  billMonth=''
  currency='all'
  selection={}
  journey={year:currentYear};show={year:currentYear};streams={}
  basis='payment'
  idleReset()
  navigate(r.mode==='health'?'health':firstView)
}
function replace(r,decisions={},restored=false,live=false,ticket=''){
  const verify=live?validateCollected:restored?validateCopy:validate
  try{verify(r,decisions)}catch{throw new UserError('Не удалось открыть обзор. Данные не прошли проверку.'+(report?' Прежний обзор остался в окне.':''))}
  if(!report || (report.demo && !modified)) return install(r,decisions,live,verify,ticket)
  const allow=!restored && !r.demo && !report.demo && report.mode===r.mode
  const delta=allow?compare(report,r,edits):null
  const data=allow?`<p>Новых записей — ${delta.added}, изменилось — ${delta.changed}, вне новой выборки — ${delta.removed}.</p>
    <label class="check"><input type="checkbox" id="carry">Это тот же ящик. Перенести пометки для неизменившихся записей (${Object.keys(delta.edits).length})</label>`:''
  ask('Заменить текущую сводку?',`<p>В окне останется только новый разбор. ${modified?'Есть несохранённые правки. ':''}Если нужна копия, вернитесь назад и сохраните её.</p>`+data,'Заменить',()=>{
    const carry=$('#carry')?.checked
    pendingView=''
    install(r,carry?delta.edits:decisions,live,verify,ticket)
    modified=Boolean(carry && Object.keys(edits).length)
  })
  pendingView=ticket
}
function download(data,name,type){
  const url=URL.createObjectURL(new Blob([data],{type}))
  const a=document.createElement('a')
  a.href=url
  a.download=name
  a.click()
  setTimeout(()=>URL.revokeObjectURL(url),2000)
}
function exportText(title,text,name,type='text/plain'){
  ask(title,`<p>Так будет выглядеть весь файл. Он сохранится без пароля. Проверьте, где браузер хранит загрузки и синхронизирует ли их с облаком.</p><pre>${esc(text)}</pre>`,
    'Скачать файл',()=>{
      download((name.endsWith('.csv')?'\ufeff':'')+text,name,type+';charset=utf-8')
      closeModal()
    })
}
function vault(save){
  if(save && !report) return notice('Сначала откройте сводку.')
  const field=save?'':'<label>Файл .lens<input type="file" id="copy" accept=".lens"></label>'
  const repeat=save?'<label>Повторите пароль<input type="password" id="repeat" autocomplete="new-password"></label>':''
  ask(save?'Защитить копию':'Открыть копию',field+`<p>${save?'В файл войдут сводка, пометки и сведения об источниках. Задайте уникальный пароль от 12 до 1024 символов. Восстановить его нельзя.':embedded?'Выберите свою копию общего обзора. После ввода пароля она откроется в этой вкладке.':'Выберите собственную копию. После ввода пароля её содержимое откроется в этом окне, в том числе медицинские записи, если они есть.'}</p>
    <label>Пароль<input id="pass" type="password" autocomplete="new-password"></label>`+repeat,save?'Зашифровать и скачать':'Открыть',async()=>{
    const pass=$('#pass').value
    if(save && pass!==$('#repeat').value) throw new UserError('Пароли различаются.')
    if([...pass.trim()].length<12) throw new UserError('Нужно хотя бы 12 символов без учёта пробелов по краям.')
    const file=$('#copy')?.files[0]
    if(!save && (!file||file.size>maxCopyBytes)) throw new UserError('Выберите файл .lens размером до 16 МБ.')
    const active=modalAction
    try{
      if(save){
        const bytes=await seal({report,decisions:edits},pass,validateCopy)
        if(active===modalAction){
          download(bytes,'mail-lens.lens','application/octet-stream')
          modified=false
          closeModal()
          notice('Проверьте файл .lens в загрузках.')
        }
        bytes.fill(0)
      }else{
        const data=await unseal(new Uint8Array(await file.arrayBuffer()),pass)
        if(embedded&&data.report.mode!=='general')return failure(new UserError('Медицинские документы можно открыть только в отдельном режиме для здоровья.'))
        if(active===modalAction) replace(data.report,data.decisions,true)
      }
    }catch(error){
      if(error instanceof UserError)throw error
      if(error instanceof VaultError)throw new UserError(error.message)
      throw new UserError(save?'Не удалось сохранить копию. Обзор и пометки остались в окне.':'Не удалось прочитать файл копии.')
    }
  })
}
function applyCorrections(next,feedback,focusYear){
  try{report=corrected(original,next)}catch(err){
    if(err instanceof VaultError)throw new UserError(err.message)
    throw err
  }
  corrections=next
  for(const group of ['events','trips']){
    for(const row of original[group])index.delete(row.id)
    for(const row of report[group])index.set(row.id,{row,group})
  }
  if(focusYear)show={year:focusYear}
  closeModal()
  render(true)
  notice(feedback)
}
function fixDate(id){
  const event=index.get(id)?.row
  if(!original||!event||!canCorrectDate(event))return
  ask(event.date?'Исправить дату':'Указать дату',`<p>${esc(titleOf(event))}</p>
    <label>Дата события<input type="date" id="fix-date" min="0001-01-01" max="9999-12-31" value="${esc(event.date)}"></label>`+
    note('Итоги пересчитаются. Даты и суммы платежей останутся прежними. Чтобы сохранить изменения после закрытия, скачайте файл в разделе «Мои поправки».'),
    'Применить',()=>{
      const value=$('#fix-date').value
      const next=new Map(corrections)
      if(!value)throw new UserError('Укажите дату события.')
      if(original.events.find(e=>e.id===id).date===value)next.delete(id)
      else next.set(id,{kind:'date',date:value})
      applyCorrections(next,'Дата события — '+date(value)+'.',value.slice(0,4))
    })
}
function excludeTrip(id){
  const trip=index.get(id)
  if(!original||trip?.group!=='trips')return
  ask('Исключить поездку?',`<p>${esc(trip.row.title)} · ${period(trip.row)}</p>`+
    note('Эта поездка исчезнет из маршрутов и итогов. Расходы останутся прежними. Брони у перевозчика и в отеле сохранят свой статус.')+
    note('В разделе «Мои поправки» можно вернуть поездку или сохранить изменения в файл.'),'Исключить',()=>{
      applyCorrections(new Map(corrections).set(id,{kind:'exclude'}),'Поездка исключена. Вернуть её можно в разделе «Мои поправки».')
    })
}
function showCorrections(){
  if(!original)return
  const entries=[...original.events,...original.trips].filter(row=>corrections.has(row.id)).map(row=>{
    const fix=corrections.get(row.id)
    const text=fix.kind==='exclude'?'Поездка исключена · '+period(row):date(row.date)+' → '+date(fix.date)
    return `<div class="row"><div class="fix-summary"><strong>${esc(titleOf(row))}</strong>${note(text)}</div>${btn('undo-fix','Отменить',row.id)}</div>`
  })
  closeModal()
  modal.innerHTML=`<h2 id="modal-heading">Мои поправки</h2>`+
    (entries.length?'':note('Раскройте билет, чтобы исправить дату события, или маршрут, чтобы исключить поездку из итогов.'))+
    note('При перезагрузке страницы поправки сбросятся. Чтобы перенести их в другой обзор того же ящика, сохраните зашифрованный файл.')+
    actions((entries.length?btn('save-fixes','Сохранить в файл','','primary'):'')+btn('open-fixes','Загрузить из файла'))+
    entries.join('')+actions(btn('back','Закрыть'))
  modal.showModal()
}
function transferCorrections(save){
  if(!original)return
  const field=save?note('В файле .lensfix будут поправки и цифровые отпечатки записей. Восстановить пароль нельзя.'):
    `<label>Файл поправок<input id="fix-file" type="file" accept=".lensfix"></label>
    <label class="check"><input type="checkbox" id="same-mailbox">Поправки относятся к тому же ящику</label>`+
      note('Применим только поправки к неизменившимся записям. Поправки в этом окне останутся в силе.')
  const pass=`<label>Пароль от 12 до 1024 символов<input type="password" id="fix-pass" autocomplete="new-password"></label>`
  const repeat=save?'<label>Повторите пароль<input type="password" id="fix-repeat" autocomplete="new-password"></label>':''
  ask(save?'Сохранить поправки':'Загрузить поправки',field+pass+repeat,save?'Зашифровать и скачать':'Применить',async()=>{
    const active=modalAction
    const key=$('#fix-pass').value
    if(save&&key!==$('#fix-repeat').value)throw new UserError('Пароли различаются.')
    if(!save&&!$('#same-mailbox').checked)throw new UserError('Подтвердите, что это тот же почтовый ящик.')
    const file=$('#fix-file')?.files[0]
    if(!save&&(!file||file.size>maxCopyBytes))throw new UserError('Выберите файл .lensfix размером до 16 МБ.')
    try{
      if(save){
        const bytes=await sealCorrections(original,corrections,key)
        try{
          if(active!==modalAction)return
          download(bytes,'mail-lens.lensfix','application/octet-stream')
          closeModal()
          notice('Проверьте файл .lensfix в загрузках.')
        }finally{bytes.fill(0)}
      }else{
        const bytes=new Uint8Array(await file.arrayBuffer())
        if(active!==modalAction)return
        const result=await loadCorrections(original,corrections,bytes,key)
        if(active===modalAction)applyCorrections(result.changes,`Добавлено поправок — ${result.added}. Пропущено — ${result.skipped}.`)
      }
    }catch(error){
      if(active!==modalAction)return
      if(error instanceof VaultError)throw new UserError(error.message)
      throw error
    }
  })
}
function sources(row){
  return fold('Письма в основе записи · '+row.sources.length,`<ul class="sources">${row.sources.map(id=>{
    const s=report.sources[id]
    return `<li class="source"><b>${esc(s.subject||'Без темы')}</b><span>${date(s.date)} · ${esc(s.domain||'Домен неизвестен')} · ${s.body?'с текстом':'только заголовок'}</span></li>`
  }).join('')}</ul>`+note('Для сверки найдите письмо по дате и отправителю в Почте.'),'src'+row.id)
}
function markText(row){
  const choice=edits[row.id]
  if(!choice) return ''
  return `<p class="note">${esc([marks[index.get(row.id).group]?.[choice.mark],choice.category,choice.note].filter(Boolean).join(' · '))}</p>`
}
function applyEdit(id,value){
  historyStack.push([id,edits[id]])
  if(historyStack.length>100) historyStack.shift()
  if(Object.keys(value).length) edits[id]=value
  else delete edits[id]
  modified=true
  closeModal()
  render(true)
  if(!embedded&&index.get(id)?.group!=='lists')notice('Сводка изменена. Чтобы сохранить правки в файле, скачайте копию.')
}
function edit(id){
  const {row,group}=index.get(id)
  const d=edits[id]||{}
  const options=Object.entries(marks[group]).filter(([key])=>key!=='visited'||d.mark==='visited')
  const initialMark=d.mark||''
  const category=group==='operations'?`<label>Своя категория<input maxlength="80" id="category" list="known-categories" value="${esc(d.category)}" placeholder="Например, продукты"><datalist id="known-categories">${[...new Set(report.operations.map(x=>categoryOf(x,edits)))].filter(v=>v&&!['Нужно уточнить покупку','Продавец не определён','Без категории'].includes(v)).sort((a,b)=>a.localeCompare(b,'ru')).map(v=>`<option value="${esc(v)}"></option>`).join('')}</datalist></label>`:''
  const help={
    operations:'Если исключить покупку, из расчёта исчезнут и связанные с ней возвраты. Пометка о сверке не меняет статус платежа.',
    events:'События с пометками «Для другого» и «Не получилось» исчезнут из личной истории. Оплаты останутся в расходах.',
    documents:'Отправитель письма может прислать документы всей семьи. Убедитесь, кому принадлежит документ.',
    subscriptions:'Пометка не меняет тариф и не отключает продление.',
    lists:'Письма продолжат приходить, пока вы не измените настройки у отправителя.',
  }
  ask(row.title||'Пометка',`<p>${help[group]}</p><label>Пометка${select('mark',[['','Без пометки'],...options],initialMark,'Пометка')}</label>${category}
    <label>Заметка для себя<textarea id="memo" rows="3" maxlength="400">${esc(d.note)}</textarea></label>`,'Применить',()=>{
    const value={}
    if($('#mark').value) value.mark=$('#mark').value
    if($('#category')?.value.trim()) value.category=$('#category').value.trim()
    if($('#memo').value.trim()) value.note=$('#memo').value.trim()
    applyEdit(id,value)
  })
}
function opLine(o){
  const excluded=edits[o.id]?.mark==='hide'||edits[o.refund_of]?.mark==='hide'
  const context=o.event?index.get(o.event)?.row:null
  const label=esc(categoryOf(o,edits))
  const timing=context?`<p>${esc(context.title)} · ${period(context)}</p>`:''
  return `<article class="item"><div class="row"><strong>${esc(o.title)} · ${label}</strong><span class="number">${money(o.amount,o.currency)}</span></div>
    ${note(date(o.date)+' · '+(excluded?'Исключено':kindName[o.status])+(o.refund_due?' · Срок до '+date(o.refund_due):''))}
    ${markText(o)}${fold('Разобрать операцию',`<p>${esc(o.reason)} ${esc(o.action)}</p>${timing}${sources(o)}`+
      actions(btn('edit','Категория и пометка',o.id)+(o.refund_due&&reminderOn(o,report.asof)?btn('calendar','В календарь',o.id):'')),o.id)}</article>`
}
const linked = rows=>{
  const ids=new Set(rows.map(e=>e.id))
  return counted(report,edits).filter(o=>ids.has(o.event))
}
function eventLine(e){
  const costs=linked([e])
  const info=[labels[e.kind],period(e),e.time,e.city,kindName[e.status]].filter(Boolean).join(' · ')
  return `<article class="item"><div class="row"><strong>${esc(e.title)}</strong>${costs.length?`<b>${totals(costs)}</b>`:''}</div>
    ${note(info)}${markText(e)}
    ${actions(btn('edit','Добавить пометку',e.id))}${sources(e)}
    ${costs.length?fold('Связанные операции',costs.map(opLine).join(''),'cost'+e.id):''}</article>`
}
function subLine(s){
  const cycle={month:' в месяц',year:' в год',week:' в неделю'}[s.cycle]||''
  const price=(s.previous_amount!=null ? money(s.previous_amount,s.currency)+' → ':'') + money(s.amount,s.currency)+cycle
  const difference=s.amount!=null && s.previous_amount!=null && s.amount>s.previous_amount && s.cycle==='month' ?
    note('Если цена продержится год, разница за 12 месяцев составит '+money((s.amount-s.previous_amount)*12,s.currency)+'.'):''
  const dates=[kindName[s.status],s.next_date?(s.next_estimated?'Расчётная дата ':'Списание ')+date(s.next_date):'',
    s.cancel_by?'Отказ до '+date(s.cancel_by):'',s.access_until?'Доступ до '+date(s.access_until):''].filter(Boolean).join(' · ')
  return `<article class="item"><div class="row"><strong>${esc(s.title)}</strong><b>${esc(price)}</b></div>
    ${note(dates)}${difference}<p>${esc(s.reason)} ${esc(s.action)}</p>
    ${s.possible_duplicate?'<p class="warning">Проверьте, не платите ли вы за два похожих тарифа.</p>':''}${markText(s)}
    ${actions(btn('edit','Принять решение',s.id)+(reminderOn(s,report.asof)?btn('calendar','В календарь',s.id):''))}
    ${sources(s)}</article>`
}
function listLine(s){
  return `<article class="item"><div class="row"><strong>${esc(s.title)}</strong><b>Писем · ${s.count}</b></div>
    ${note(s.kind+' · '+date(s.first)+' — '+date(s.last)+' · Шаблонов тем — '+s.templates)}
    ${s.protected?`<p class="warning">Есть и служебные письма (${s.protected}). При блокировке всего адреса можно пропустить чек или бронь.</p>`:''}${markText(s)}
    ${actions(btn('edit','Что с ней делать',s.id))}${sources(s)}</article>`
}
function docLine(s){
  return `<article class="item"><div class="row"><strong>${esc(s.title)}${s.status==='cancelled'?' · отмена':''}</strong>
    <b>${date(s.date)}</b></div>${note('Письмо от '+date(s.received)+(s.attachment?' · Есть вложение':'')+' · '+report.sources[s.sources[0]].domain)}
    ${markText(s)}${actions(btn('edit','Чей документ',s.id))}</article>`
}
function tripLine(t){
  const events=t.events.map(id=>index.get(id).row)
  const costs=linked(events)
  const hotelCount=nights(events)
  const stay=events.find(e=>e.kind==='hotel')
  const charges=stay?linked([stay]):[]
  const perNight=hotelCount&&charges.length?note('Бронь на '+count(hotelCount,'ночь','ночи','ночей')+'. По чекам отеля за ночь в среднем '+
    groupsBy(charges,x=>x.currency).map(([code,items])=>money(Math.round(sum(items)/hotelCount),code)).join(' и ')+'.'):''
  return `<article class="item"><div class="row"><strong class="heading">${esc(t.title)}</strong><b>${totals(costs)}</b></div>
    ${note(period(t)+' · '+events.map(e=>labels[e.kind]).join(' → '))}
    ${perNight}${fold('Маршрут и расходы',events.map(eventLine).join(''),t.id)}</article>`
}
const builders={events:eventLine,trips:tripLine,operations:opLine,lists:listLine,subscriptions:subLine,documents:docLine}
function listOf(rows){
  if(!rows.length) return '<p>По вашему запросу ничего не нашлось.</p>'
  return rows.slice(0,pageSize).map(row=>builders[index.get(row.id).group](row)).join('')+
    (rows.length>pageSize ? actions(btn('more','Показать ещё · осталось '+(rows.length-pageSize))):'')
}
function matching(rows){
  const value=search.toLowerCase().trim()
  return rows.filter(x=>[x.title,x.city,x.category,edits[x.id]?.note,edits[x.id]?.category,
    labels[x.kind],x.kind,x.date,x.received,...x.sources.slice(0,20).map(k=>report.sources[k]?.subject)].filter(Boolean).join(' ').toLowerCase().includes(value))
}
function entries(){
  const {events,trips,operations,lists,subscriptions,documents}=report
  const used=new Set(trips.flatMap(t=>t.events))
  switch(current){
    case 'life': return [...trips,...events.filter(e=>!leisure(e)&&!used.has(e.id))]
    case 'film': return events.filter(leisure)
    case 'money': return operations
    case 'lists': return lists
    case 'subscriptions': return subscriptions
    case 'health': return documents
    case 'test': return [
      ...operations.filter(o=>o.status!=='confirmed'&&!edits[o.id]?.mark),
      ...subscriptions.filter(s=>!s.history_only&&s.status!=='cancelled'&&!['keep','done'].includes(edits[s.id]?.mark)),
      ...events.filter(e=>e.status==='review'&&!edits[e.id]?.mark),
      ...lists.filter(s=>edits[s.id]?.mark==='check'),
    ]
    default:return []
  }
}
function filtered(){
  const type=filters[current]
  return matching(entries().filter(x=>{
    if(!type) return true
    if(type==='marked') return Boolean(edits[x.id])
    if(type==='last90') return x.recent>0||(!Object.hasOwn(x,'recent')&&x.last&&Date.parse(report.asof)-Date.parse(x.last)<90*86400000)
    if(type==='protected') return x.protected
    if(type==='open') return !edits[x.id]?.mark
    if(type==='included') return x.status==='confirmed'&&edits[x.id]?.mark!=='hide'&&edits[x.refund_of]?.mark!=='hide'
    if(type==='refund') return x.amount<0
    return type===x.kind||type===x.status||edits[x.id]?.mark===type||index.get(x.id).group===type
  }))
}
function listSection(options=[],title='Все записи'){
  if(!entries().length) return current==='test'?'<p>Среди выбранных записей нечего проверять.</p>':empty('В этой выборке записей нет')
  return `<div class="panel"><div class="fields">
    <label>Поиск по разделу<input id="search" type="search" autocomplete="off" placeholder="Название или пометка" value="${esc(search)}"></label>
    <label>Показать${select('filter',[['',title],...options,['marked','С пометками']],filters[current]||'','Фильтр записей')}</label></div>
    <div class="stack" id="results">${listOf(filtered())}</div></div>`
}
function yearSelect(){
  const years=[...new Set(report.operations.flatMap(x=>[x.date,x.event_date]).filter(Boolean).map(d=>d.slice(0,4)))].sort().reverse()
  if(!years.length)return ''
  const codes=[...new Set(report.operations.map(x=>x.currency).filter(Boolean))]
  return actions((years.length>1 ? select('year',years.map(y=>[y,y]),year,'Год') : `<small>${year} · ${mood()}</small>`)
    +(codes.length>1?select('currency',codes.map(c=>[c,c]),currency,'Валюта графика'):''))
}
function yearData(){ return annual(report,edits,year,basis,currency) }
const topics={
  year:['электронный билет','бронирование','кино','экскурсия','чек','подписка','возврат'],
  life:['маршрутная квитанция','маршрут-квитанция','бронирование','электронный билет','посадочный талон','отель','авиабилет','ваучер','itinerary','boarding pass','booking confirmation','перенос рейса','отмена бронирования','авиаперелёт','электронный авиабилет','расписание рейса','ваш рейс','регистрация на рейс','e-ticket','eticket','flight confirmation','flight receipt','passenger receipt','booking reference','flight booking','flight itinerary','rail ticket','железнодорожный билет','контрольный купон','билет на поезд','railway ticket','train ticket','train booking','booking confirmed','hotel voucher','отель забронирован','подтверждение проживания','boarding card','SNCB','проездной документ','электронная регистрация'],
  shows:['билет на спектакль','сеанс','экскурсия','концерт','выставка','кинотеатр','фестиваль','театр','электронный билет','возврат билета','Яндекс Афиша','киноклуб','ticket order','museum admission','ticket confirmation','dated ticket','billet'],
  money:['чек','оплата','возврат','продление','подписка','новая цена','receipt','invoice','payment successful','amount paid','payment received','payment confirmed','пополнение','деньги поступили','зачисление','Яндекс Директ','ЮMoney','ЮKassa','контур.офд','платформа ОФД','покупка фильма','credit purchase','OpenRouter'],
  plans:['подписка продлена','подписка активирована','продление подписки','автопродление','абонемент','годовая подписка','следующее списание','отмена подписки','subscription','membership','Ozon Premium','WB Клуб','СберПрайм','Яндекс Плюс','Пакет от X5','МТС Premium','subscription renewal','subscription renewed','renewal','Звук','Иви','Кион','Okko','START','ElevenLabs','Claude','ChatGPT','Битрикс24','МТС Линк','Telemetr','OpenRouter'],
  orders:['заказ оформлен','заказ принят','заказ доставлен','заказ отменён','заказ готов','вы получили заказ','чек за заказ','order confirmation','your order','кассовый чек','чек прихода','оплата заказа','предоплата','чек на возврат','заказ получен','доставка заказа','Яндекс Лавка','Яндекс.Лавка','ВкусВилл','Перекрёсток','Пятёрочка','Самокат','Купер','СберМаркет','Магнит','Яндекс Еда','Яндекс Маркет','Ozon','Озон','Wildberries','Вайлдберриз','Авито','М.Видео','Эльдорадо','Лента','Азбука вкуса','Ашан','Глобус','Metro','Дикси','Утконос','Деливери','Красное и Белое','ВинЛаб','SimpleWine','Мир Кубиков','585 GOLD','585 Золотой','Подписные издания','PiterGSM'],
  taxi:['отчёт о поездке','чек за поездку','Яндекс Go','Яндекс Такси','your trip','поездка завершена','заказ такси','Ситимобил','Максим такси','Uber','Gett','ride receipt','каршеринг','аренда завершена','отчёт об аренде','чек за аренду','Яндекс Драйв','Ситидрайв','Citydrive','Делимобиль','BelkaCar','БелкаКар','YouDrive','Яндекс Самокаты','аренда самоката','Whoosh','Юрент','Urent','МТС Юрент','Велобайк','велопрокат','аренда велосипеда','прокат велосипеда','bike rental','scooter rental','Lime','last ride','ride summary','Bolt','Dott','Voi','Tier','Bird','nextbike'],
  lists:['дайджест','скидка','акция','предложение','подборка'],
  health:['анализы','лаборатория','клиника','приём','исследование','запись к врачу'],
}
function access(){
  const today=new Date()
  const day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Moscow'}).format(today)
  const medical=mode==='health'
  const queries=medical?topics.health:topics.year
  const picker=medical?'':'<label>Что найти'+select('topic',[
    ['year','Главное за год'],['life','Поездки'],['shows','Билеты и события'],['money','Деньги'],
    ['plans','Подписки'],['orders','Заказы и покупки'],['taxi','Такси и прокат'],['lists','Рассылки'],['custom','Свои запросы']
  ],'year','Что найти')+'</label>'
  return `<h1>${medical?'Здоровье':'Моя почта'}</h1>
    <p class="intro">${medical?'Выберите письма из клиник и лабораторий. Документы откроются отдельно.':'Посмотрите, с какого года сохранились письма, кто чаще пишет и что изменилось за последний год.'}</p>
    <p id="error" class="warning" role="alert" hidden></p>
    <section class="panel"><h2>Яндекс Почта</h2>
      <p>${linkAccess} · Для личного ящика нужна подписка Яндекс 360.</p>
      <form id="connect" autocomplete="off">
        <label>Токен Яндекс Почты<input type="password" id="token" autocomplete="new-password" spellcheck="false" required maxlength="8192"></label>
        ${note('Токен нужен только локальному приложению. Не передавайте его в чат.')}
        ${medical?'':`<label>Период и папки<select id="scope"><option value="all">Вся история</option><option value="focus">Выбранные темы или папка</option></select></label>`}
        <div id="allInfo" class="stack" ${medical?'hidden':''}>
          <p>Посчитаем входящие и отправленные письма во всех доступных папках, кроме спама, корзины и черновиков.</p>
          ${medical?'':'<label class="check"><input type="checkbox" id="allTexts">Разобрать все подходящие письма без ограничения</label>'}
        </div>
        <div class="stack" id="focused" ${medical?'':'hidden'}>
          ${actions(btn('check','Получить папки'))}
          <p id="connection" role="status" hidden></p>
          <label id="folderLabel" hidden>Источник<select id="folder"><option value="">Искать по темам</option></select></label>
          <div class="stack" id="themes">${picker}
            <label>Поисковые запросы, по одному в строке<textarea id="queries" rows="5" spellcheck="false">${queries.join('\n')}</textarea></label></div>
          <div class="fields">
            <label>С даты получения<input type="date" id="start" value="${day.slice(0,4)}-01-01" max="${day}"></label>
            <label>По дату включительно<input type="date" id="end" value="${day}" max="${day}"></label>
          </div>
          <label>Лимит писем<input type="number" id="limit" min="1" max="5000" value="100" required></label>
        </div>
        <label id="textLimit">Сколько прочитанных писем разобрать по тексту<input type="number" id="bodies" min="0" value="0" required></label>
        <p id="textHint" class="note">Укажите 0, чтобы разобрать только заголовки. Вложения не откроем.</p>
        <button class="primary" type="submit">Собрать обзор</button>
      </form></section>
    ${actions(btn('restore','Открыть копию .lens')+btn('localJump','Загрузить письма'))}
    <section class="panel"><h2>Файлы с компьютера</h2>
      <p>Выберите письма EML, архив MBOX или JSON из одного ящика. За раз — до 100 файлов общим размером до 16 МБ, не более 5 000 писем. Одно письмо EML — до 4 МБ.</p>
      <form id="local"><label>Локальные файлы<input type="file" id="files" multiple accept=".eml,.json,.mbox" required></label>
      ${actions('<button type="submit">Разобрать файлы</button>')}</form>
      ${fold('Пример записи JSON','<pre>'+esc(JSON.stringify([{id:'demo-1',date:'2026-03-11',sender:'shop@example.org',subject:'Чек за покупку',text:'Оплачено 350 ₽.'}],null,2))+'</pre>')}
    </section>${actions(btn("mode",medical?"К обычной почте":"Отдельно о здоровье",medical?"general":"health"))}`
}
function detailCounts(c){
  if(c.detail_linked==null||c.detail_unlinked==null)return []
  return [['Писем для подробного разбора',c.detail_linked+c.detail_unlinked],
    ['Связаны с карточками',c.detail_linked],['Остались без карточки',c.detail_unlinked],
    ['Проверено без отметки о прочтении',c.unread_checked],['Пропущено непрочитанных',c.unread_skipped],
    ['Писем с текстом вложений',c.attachment_messages],['Из них дополнены из файла',c.supplemented_messages],
    ['Писем с недоступными вложениями',c.attachments_missing],
    ['Писем без сведений о вложениях из-за сбоя связи',c.attachment_connection_skipped],
    ['Почта не передала файл или ссылку',c.attachment_no_source],
    ['Для PDF нужна программа pdftotext',c.attachment_no_reader],
    ['Не удалось прочитать файл',c.attachment_unavailable],
    ['Текстов, пропущенных из-за сбоя связи',c.connection_skipped],
    ['Пропущено проверок отписки из-за сбоя связи',c.newsletter_connection_skipped],
    ['Текстов, которые не удалось разобрать',c.schema_skipped]].filter(([,n])=>Number.isSafeInteger(n))
}
function unknownReadStatus(c){
  return c.read_status_unknown?note('Писем с неизвестным статусом прочтения — '+formatter.format(c.read_status_unknown)+
    '. Чтобы случайно не отметить их прочитанными, программа не запрашивала их тексты.'):''
}
function privacy(){
  const c=report?.coverage
  const p=report?.profile
  const counts=c&&detailCounts(c)
  const stats=c?[['Получено по датам писем',p?.received],['Отправлено по датам писем',p?.sent],['Папок в обзоре',p?.totals?.folders],['Непрочитанных по счётчикам',p?.totals?.unread],
    ...(counts.length?counts:[[c.local_snapshot?'Заголовков в истории':'Писем для разбора событий и покупок',c.selected],['Связано с записями',c.classified],['Без распознанных событий и рассылок',c.unclassified]]),
    [c.local_snapshot?'Новых текстов для разбора':'Из них с текстом',c.texts],['Отдельно проверено чеков',c.additional_receipts],['Пропущено',c.invalid+(c.skipped||0)],['Повторов',c.repeated+(c.duplicates||0)],
    ['Запросов поиска',c.queries],['Страниц',c.pages],['Строк выдачи',c.examined],['Запросов текста',c.body_requests],
    ['Рекламных тем без чтения',c.promo_skipped],['Ошибок чтения',c.read_errors],['Отсеяно по режиму',c.health_skipped]]
    .filter(([,n])=>n!=null).map(([name,value])=>`<div class="row"><span>${name}</span><b>${formatter.format(value)}</b></div>`).join(''):''
  const storage=viewTicket?'Обзор хранится в памяти программы на этом компьютере. Если обновить вкладку, на восстановление есть 30 секунд. Перед закрытием сохраните нужные пометки.':
    restorable?'Вкладка может восстановить сводку, если перезагрузка займёт меньше 30 секунд. Сводка хранится на этом Mac в зашифрованном виде. Ключ лежит в той же закрытой папке. Очистка окна оставит эту копию на диске. Перед закрытием сохраните пометки отдельно.':
    'Сводка и пометки живут в памяти окна. Закрытие или перезагрузка страницы завершит просмотр.'
  return header(storage)+
    actions((report?btn('save','Сохранить копию','','primary'):'')+btn('restore','Открыть копию')+(historyStack.length?btn('undo','Отменить правку'):''))
    +(report?`<section class="panel"><h2>Что попало в обзор</h2>
      <p>${report.period?report.period.map(date).join(' — '):'Сводка на '+date(report.asof)}. ${p?.totals?(p.complete?'Число заголовков совпало с числом писем в папках. ':'Часть заголовков могла не попасть в обзор. ')+'Спам, корзина и черновики исключены. ':''}${c.since_year?'События и платежи искали с '+Number(c.since_year)+' года. ':''}${c.body_limited?'Чтение текстов ограничено. ':''}</p>
      ${unknownReadStatus(c)}
      ${verification(report,links,(label,ref)=>btn('letter',label,ref))}
      ${p?.last_sent?'<p>Последнее исходящее письмо отправлено '+date(p.last_sent)+'. В эту статистику входят и автоматические письма.</p>':''}
      ${stats}${note('Даже без пропусков выводы относятся только к выбранным источникам. Для обновления заново выберите полный период. После сравнения можно перенести пометки.')}</section>`:'')+
    (`<section class="panel"><h2>Как защитить данные</h2>
      <p>Для копии используйте отдельную длинную фразу. Внутри остаются названия, суммы, заметки и сокращённые темы писем. В медицинской копии тема скрыта. Считайте все копии личными.</p>
      <p>Файлы для календаря, таблиц, близких и врача сохраняются без пароля. Если они больше не нужны, удалите их из загрузок.</p>
      <p>Очистка окна скроет сводку. Кнопка «Завершить работу» остановит приложение. Доступ приложения к Почте отзывается отдельно. ${linkRevoke}.</p>
      ${actions(btn('clear','Очистить окно')+btn('quit','Завершить работу'))}
    </section>`)
}
const choices={
  life:[['trips','Поездки'],['events','Отдельные события'],['cancelled','Отмены'],['review','Нужно сверить']],
  film:[['cinema','Кино'],['excursion','Экскурсии'],['culture','Другой досуг'],...Object.entries(marks.events)],
  money:[['included','В расчёте'],['refund','Возвраты'],['pending','Ожидают подтверждения'],['review','Требуют сверки'],['hide','Исключены']],
  subscriptions:[['active','Продление'],['trial','Пробные'],['possible','Возможные'],['cancelled','Отменённые'],['check','На проверку']],
  lists:[['last90','За последние 90 дней'],['protected','Есть служебные письма'],['open','Без решения'],...Object.entries(marks.lists)],
  health:[['open','Без решения'],...Object.entries(marks.documents)]
}
function page(){
  if(current==='wrapped')return wrapped(deck,story)
  if(current==='taxi')return taxiPage(report,selection.activity)
  if(current==='orders')return ordersPage(report,selection.orders,edits)
  if(current==='year')return overview(report,edits,selection,!!embedded,reviewYear)
  if(current==='services')return directory(report.profile,selection.directory,report.lists.length>0)

  if(current==='access')return access()
  if(current==='privacy')return privacy()+actions(go('access','Подключить почту или открыть файл')+(report&&report.mode==='general'?go('health','Медицинские письма'):'')+(report?go(mode==='health'?'health':'year','К обзору'):''))
  if(current==='life')return '<h1>Поездки</h1>'+journeys(report,edits,journey,!!original)
  if(current==='film')return '<h1>Билеты и события</h1>'+shows(report,edits,show,!!original)
  if(current==='lists')return '<h1>Рассылки</h1>'+listsPage(report,edits,streams,optOut,links)
  if(current==='subscriptions'||current==='money')return '<h1>'+names[current]+'</h1>'+billing(report,edits,{view:current,year,basis,currency,month:billMonth,...(current==='money'?{category:selection.expense}:selection.plans)})
  if(current==='health'&&report?.mode==='health'){
    const docs=report.documents.filter(d=>edits[d.id]?.mark!=='other')
    const selected=docs.filter(d=>edits[d.id]?.mark==='doctor').length
    const doctorMenu=selected?actions(btn('doctor','Список для врача · '+selected)):''
    return '<div class="row"><h1>Здоровье</h1>'+doctorMenu+'</div>'+library({documents:docs},medicalFilter)+
      '<details class="db-more" data-id="docs"><summary>Пометки и список для врача</summary>'+listSection(choices.health)+'</details>'
  }
  if(current==='health'&&report?.mode!=='health'&&hasLibrary){
    return medicalView?'<div class="row"><h1>Здоровье</h1>'+btn('lock-library','Скрыть документы')+'</div>'+library(medicalView,medicalFilter):
      '<h1>Здоровье</h1><section class="hx-protected"><svg width="48" height="48" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" aria-hidden="true"><rect x="7" y="19" width="34" height="25" rx="7"/><path d="M14 19v-5a10 10 0 0 1 20 0v5M24 28v6m-3-3h6"/></svg><h2>Письма от клиник и лабораторий</h2><p>Здесь собраны записи к врачу, анализы и результаты исследований. Тексты и вложения остаются в Почте.</p>'+actions(btn('library','Показать документы','','primary'))+note('Список скроется через пять минут или когда вы перейдёте в другой раздел.')+'</section>'
  }
  if(current==='test')return header('Что осталось уточнить')+
      listSection([['operations','Деньги'],['subscriptions','Подписки'],['events','События'],['lists','Рассылки']])
  const filter=current==='money'?`<div class="row">${yearSelect()}${switcher('basis',[['payment','По оплате'],['event','По событию']],basis)}</div>`:''
  const details=sectionView({name:current,report:report||{},edits,year,basis,currency})
  const count=report?entries().length:0
  const lookup=count?`<details data-id="search-all" class="db-more"><summary>Поиск по всем записям · ${count}</summary>${listSection(choices[current])}</details>`:''
  const extra=current==='lists'?noteHTML(external('https://yandex.ru/support/yandex-360/customers/mail/ru/web/preferences/manage-subscriptions','Как скрыть рассылку в Почте')+' · Отписка от писем не отменяет платный тариф. Его можно отключить в самом сервисе.'):''
  const hint=['money','life','film','subscriptions'].includes(current)&&report?.profile?.totals?
    note((report.coverage.since_year?'По письмам с '+Number(report.coverage.since_year)+' года. ':'')+'Изучено текстов сервисных писем — '+formatter.format(report.coverage.texts||0)+'. '+
      (report.coverage.attachment_messages?'Писем с текстом вложений — '+formatter.format(report.coverage.attachment_messages)+'. ':'')+'Здесь может быть лишь часть истории.'):''
  return `<h1>${names[current]}</h1>`+filter+details+lookup+extra+hint
}
// В сохранённой копии и локальных файлах нет адресов перехода к оригиналам.
function showSources(root){
  const refs=medicalView?medicalView.mailLinks||{}:links
  for(const button of root.querySelectorAll('button[data-act=letter],button[data-act=unsubscribe]')){
    const ref=button.dataset.val
    if(button.dataset.act==='unsubscribe'){
      if(!optOut[ref]&&!refs[index.get(ref)?.row.sources[0]])button.hidden=true
    }else if(!refs[ref]){
      if(button.matches('.hx-example,.bl-history-month button')){
        const label=document.createElement('span')
        label.className=button.matches('.hx-example')?'note':'bl-history-none'
        label.textContent=button.textContent
        button.replaceWith(label)
      }else button.hidden=true
    }
  }
}
function coverageBanner(){
  const warning=coverageWarning(report?.coverage)
  if(!warning)return ''
  const {title,reason,resume,minor}=warning
  if(minor)return current==='year'?note(title+'.'):''
  const detail=[reason,resume].filter(Boolean).join(' ')
  return `<details class="coverage-warning" data-id="coverage"><summary><strong>${esc(title)}</strong></summary>
    <p>${esc(detail)}</p></details>`
}
function render(preserve=false){
  const sections=yearPreview?new Set():sectionsFor(report,edits)
  const years=reviewYears(report,edits)
  if(yearPreview&&(current!=='wrapped'||!years.length)){
    current='year'
    story=newStory()
    deck=null
    main.dataset.view='year-end'
    main.innerHTML='<h1>Итоги '+report.asof.slice(0,4)+' года</h1>'+
      (embedded?'<p>Этот файл можно открыть снова. Полный обзор за все годы сохраняется отдельно.</p>':
        '<p>Эту вкладку можно закрыть. Когда программа закончит разбор прошлых лет, полный обзор откроется отдельно.</p>')+
      (years.length?actions(go('wrapped','Посмотреть ещё раз')):'')
    return
  }
  if(!years.includes(reviewYear))reviewYear=defaultYear(report,years)
  if(years.length)sections.add('wrapped')
  if(report&& !['health','access','privacy','test'].includes(current)&&!sections.has(current))
    current=report.mode==='health'?'health':'year'
  deck=current==='wrapped'?assemble(report,edits,reviewYear,years):null
  const scroll=window.scrollY
  const plotState=preserve?$('.db-plot')?.dataset:null
  const expanded=preserve?[...main.querySelectorAll('details[open]')].map(e=>e.dataset.id):[]
  const focus=preserve&&document.activeElement?.dataset
  for(const item of nav.querySelectorAll('[data-go]')){
    item.hidden=!sections.has(item.dataset.go)
    if(item.dataset.go==='wrapped')item.querySelector('span').textContent=reviewYear?'Мой '+reviewYear:'Мой год'
    if(item.dataset.go==='taxi')item.querySelector('span').textContent=transportTitle(report)
    if(item.dataset.go===current) item.setAttribute('aria-current','page')
    else item.removeAttribute('aria-current')
  }
  nav.hidden=!report||current==='wrapped'
  $('#menu').hidden=nav.hidden
  $('#asof').textContent=report?'Данные на '+new Intl.DateTimeFormat('ru-RU',{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'}).format(new Date(report.asof)).replace(/ г\.$/,''):''
  const settings=$('header [data-go=privacy]')
  if(current==='privacy')settings?.setAttribute('aria-current','page')
  else settings?.removeAttribute('aria-current')
  $('#badge').textContent=mood()
  main.dataset.view=current
  main.innerHTML=(current==='wrapped'?'':coverageBanner())+page()
  if(current==='wrapped'&&story.id==='stamp')playCard(main,deck,story)
  for(const item of main.querySelectorAll('[data-go],[data-act=wr-jump]')){
    const target=item.dataset.go||item.dataset.val
    if(!['health','access','privacy','test'].includes(target)&&!sections.has(target))item.hidden=true
  }
  if(embedded){
    if(original&&!nav.querySelector('[data-act=fixes]')){
      $('.nav-tools').insertAdjacentHTML('afterbegin',`<button type="button" data-act="fixes" aria-haspopup="dialog">
        <svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 5l5 5M3 21l5-1L21 7a2 2 0 0 0 0-3l-1-1a2 2 0 0 0-3 0L4 16Z"/></svg>
        <span>Мои поправки</span></button>`)
    }
    for(const button of main.querySelectorAll('[data-go=access],[data-act=medical]'))button.remove()
    // В историю вкладки не записываем суммы, запросы поиска или пометки.
    try{history.replaceState({view:current,reviewYear,slide:current==='wrapped'?story.id:null},'')}catch{}
  }
  showSources(main)
  const plot=$('.db-plot')
  if(plot&&plotState?.period===plot.dataset.period)Object.assign(plot.dataset,plotState)
  fitChart(plot)
  if(embedded&&current!=='wrapped'){
    const back=current==='year'||current==='services'?'':go('year','К обзору почты')
    main.insertAdjacentHTML('beforeend',`<div class="row db-footer">${back}${btn('scope','Что попало в обзор')}</div>`)
  }else if(report && !['access','privacy','year','wrapped','services'].includes(current))
    main.insertAdjacentHTML('beforeend',`<div class="row db-footer">${go(report.mode==='health'?'privacy':'year',report.mode==='health'?'Настройки':'К обзору почты')}${report.mode==='health'?'':go('privacy','Как собрана сводка')}</div>`)
  if(preserve){
    for(const el of main.querySelectorAll('details')) if(!el.matches('.hx-med'))el.open=expanded.includes(el.dataset.id)
    const next=[...main.querySelectorAll('[data-act]')].find(el=>focus?.month?
      el.dataset.month===focus.month : el.dataset.act===focus?.act && el.dataset.val===focus?.val)
    next?.focus({preventScroll:true})
    window.scrollTo(0,scroll)
  }
}
function menu(open){
  nav.classList.toggle('open',open)
  $('#menu').setAttribute('aria-expanded',String(open))
}
function navigate(name){
  menu(false)
  clearTimeout(toastTimer)
  $('#notice').hidden=true
  current=name
  pageSize=40
  if(name!=='health')closeLibrary()
  search=''
  render()
  if(current==='wrapped'&&!yearPreview){
    const warning=coverageWarning(report?.coverage)
    if(warning&&!warning.minor)notice(warning.title+'. Подробности в разделе «Моя почта».')
  }
  main.focus({preventScroll:true})
  window.scrollTo(0,0)
}
function updateList(){
  if($('#results')) $('#results').innerHTML=listOf(filtered())
}
function query(){
  if(!$('#connect').reportValidity()) return
  const all=$('#scope')?.value==='all'
  const bodies=all&&$('#allTexts').checked?null:Number($('#bodies').value)
  if(bodies!==null&&!Number.isSafeInteger(bodies))throw new UserError('Укажите целое число писем или выберите разбор без ограничения.')
  if(all){
    const coverage=bodies===null?'Разберём все подходящие письма от сервисов и прочитанные выпуски рассылок. Если Почта подтверждает сохранение статуса, проверим и непрочитанные письма от сервисов. Для билетов и броней можем загрузить PDF и разобрать их на компьютере.':
      bodies===0?'Тексты запрашивать не будем.':'Из писем от сервисов и выпусков рассылок, которые вы уже прочитали, откроем не больше '+bodies+'.'
    ask('Разобрать всю историю?',`<p>Запросим заголовки входящих и отправленных писем. ${coverage} ${bodies===0?'':'Ссылки для отписки открывать не будем.'}</p>`,'Собрать обзор',()=>{
      const payload={token:$('#token').value,mode:'general',history:true,bodies}
      $('#token').value=''
      closeModal()
      return collect(payload)
    })
    return
  }
  const folder=$('#folder').value
  const queries=folder?[]:$('#queries').value.split('\n').map(s=>s.trim()).filter(Boolean)
  const limit=Number($('#limit').value)
  const start=$('#start').value
  const end=$('#end').value
  if(start>end||bodies>limit||(!folder&&!queries.length)||queries.length>50) throw new UserError('Проверьте даты. Число текстов не должно превышать лимит писем. Для поиска без папки укажите от 1 до 50 тем.')
  const target=folder?'Папка «'+esc($('#folder').selectedOptions[0].textContent)+'»':'Поиск по темам · '+esc(queries.join(', '))
  ask('Начать разбор?',`<p>${mode==='health'?'Только здоровье':'Общий обзор'} · ${date(start)} — ${date(end)}.</p>
    <p>${target}</p><p>Лимит писем — ${limit}, запросов текста — ${bodies}. ${bodies?'Запросим текст только тех писем, которые отмечены как прочитанные. Статус может измениться между запросами.':'Ограничимся заголовками.'}</p>
    ${note('Почта получит ваши запросы. Разбор выполняется на этом компьютере. Сохраните нужные пометки до замены сводки.') }`,'Начать',()=>{
      const payload={folder,queries,start,end,limit,bodies,mode,token:$('#token').value}
      $('#token').value=''
      closeModal()
      return collect(payload)
    })
}
async function collect(payload,existing=''){
  const stamp=++generation
  recovering=Boolean(existing)||payload.mode==='general'
  job=existing||(recovering?randomCode():'starting')
  if(recovering)payload.ticket=job
  main.innerHTML=`<h1>Собираем обзор почты</h1>
    <div class="stack"><p role="status" id="progress">Подключаемся к Яндекс Почте…</p>
    <progress id="scan-meter" aria-label="Заголовки писем" hidden></progress></div>
    <p class="note">Обзор откроется здесь. Письма обрабатываются на этом компьютере.</p>
    ${actions(btn('stop','Остановить'))}`
  window.scrollTo(0,0)
  try{
    const started=existing?{job:existing}:recovering?await retryRequest('start',payload,stamp):await api('start',payload)
    payload.token=''
    if(stamp!==generation) return
    job=started.job
    if(viewTicket){viewTicket='';restorable=false}
    let disconnected=0
    while(stamp===generation){
      await wait(disconnected?2500:650)
      if(stamp!==generation) return
      let result
      try{
        result=await api('status',{job})
        disconnected=0
      }catch(err){
        if(stamp!==generation)return
        if(err instanceof UserError)throw err
        if(!recovering)throw err
        disconnected=disconnected||Date.now()
        if(Date.now()-disconnected>=1800000)throw new UserError('Не удалось восстановить связь. Откройте программу заново.')
        $('#progress').textContent='Связь с программой прервалась. Пробуем подключиться снова…'
        continue
      }
      if(stamp!==generation) return
      if(result.state==='done'){
        const ticket=recovering?job:''
        job=''
        recovering=false
        if(report)navigate('access')
        try{replace(result.report,{},false,true,ticket)}
        catch(error){
          if(ticket)api('discard',{job:ticket}).catch(()=>{})
          throw error
        }
        if(ticket)retryRequest('ack',{job:ticket,keep:true}).catch(()=>{})
        return
      }
      if(result.state!=='running') throw new UserError(result.message||'Разбор остановлен.')
      const c=result.coverage
      const meter=$('#scan-meter')
      const received=c.headers_unique??c.examined??0
      const total=c.selecting?c.selection_total:c.total
      const done=c.selecting?c.selection_processed:received
      meter.hidden=!!c.quota_wait||!total||done>=total||c.recent_headers||(c.body_requests!=null&&!c.scanning_headers)||!!c.assembling||!!c.year_assembling
      if(!meter.hidden){
        meter.setAttribute('aria-label',c.selecting?'Отбор писем':'Заголовки писем')
        meter.max=total
        meter.value=done
      }
      if(c.quota_wait){
        $('#progress').textContent='Яндекс временно ограничил запросы. Продолжу автоматически после паузы в '+formatter.format(c.quota_wait)+' с.'
      }else if(c.recent_headers){
        $('#progress').textContent='Проверяю заголовки для итогов года. Получено '+formatter.format(received)+'.'
      }else if(c.scanning_headers){
        $('#progress').textContent='Проверяю заголовки за все годы. Получено '+formatter.format(received)+(received<total?' из '+formatter.format(total):'')+'.'
      }else if(c.year_assembling){
        $('#progress').textContent='Готовлю истории за этот год.'
      }else if(c.stage_planned){
        const label=c.reading_history?'Разбираю почту прошлых лет.':'Собираю итоги этого года.'
        $('#progress').textContent=label+' Проверено писем — '+formatter.format(c.stage_processed)+' из '+formatter.format(c.stage_planned)+'.'
      }else if(c.assembling){
        $('#progress').textContent='Подвожу итоги и собираю обзор.'
      }else if(c.selecting){
        $('#progress').textContent=done<total?`Выбираю письма для разбора. Проверено ${formatter.format(done)} из ${formatter.format(total)}.`:'Определяю порядок разбора писем.'
      }else if(c.body_requests!=null){
        $('#progress').textContent=`Ищем покупки, поездки и подписки. Разобрано ${count(c.bodies||0,'письмо','письма','писем')}.`
      }else if(c.total){
        $('#progress').textContent='Собираем заголовки писем. Получено '+formatter.format(received)+(received<c.total?' из '+formatter.format(c.total):'')+'.'
      }else if(c.examined!=null){
        $('#progress').textContent=`Проверено записей — ${formatter.format(c.examined)}. Отобрано — ${c.messages||0}.`
      }
    }
  }catch(err){
    if(stamp!==generation) return
    if(job&&recovering)api('cancel',{job}).catch(()=>{})
    job=''
    recovering=false
    navigate('access')
    failure(err)
  }finally{payload.token=''}
}
async function importFiles(){
  const stamp=generation
  const input=$('#files')
  const files=[...input.files]
  const selectedMode=mode
  const button=$('#local button')
  if(files.length>100||files.reduce((s,f)=>s+f.size,0)>16000000) throw new UserError('Лимит на одну загрузку — 16 МБ и 100 файлов.')
  button.disabled=true
  try{
    const encoded=[]
    for(const f of files){
      const kind=f.name.split('.').pop().toLowerCase()
      if(!['json','eml','mbox'].includes(kind)) throw new UserError('Откройте JSON, EML или MBOX.')
      const bytes=new Uint8Array(await f.arrayBuffer())
      if(stamp!==generation||!input.isConnected) return
      let raw=''
      for(let i=0;i<bytes.length;i+=8192) raw+=String.fromCharCode(...bytes.subarray(i,i+8192))
      encoded.push({kind,data:btoa(raw)})
    }
    const result=await api('import',{files:encoded,mode:selectedMode})
    if(stamp===generation&&input.isConnected) replace(result)
  }finally{
    input.value=''
    button.disabled=false
  }
}
async function checkMail(){
  const token=$('#token')
  if(!token.reportValidity()) return
  const status=$('#connection')
  status.hidden=false
  status.textContent='Проверяем подключение…'
  const value=token.value
  try{
    const data=await api('check',{token:value,folders:true})
    if(!status.isConnected||value!==token.value)return
    $('#folder').replaceChildren(new Option('Искать по темам',''))
    for(const f of data.folders) $('#folder').add(new Option(f.name,f.id))
    $('#folderLabel').hidden=!data.folders.length
    $('#themes').hidden=false
    status.textContent=`Соединение установлено. Доступно папок — ${data.folders.length}. Выберите папку или оставьте поиск по темам.`
  }catch(err){
    status.textContent='Проверьте токен и доступ к MCP Яндекс Почты.'
    throw err
  }
}
function closeLibrary(){
  medicalFilter={}
  clearTimeout(privateTimer)
  medicalView=null
}
function seeLetter(key){
  const item=(medicalView||report).sources[key]
  if(!item)return
  const mid=(medicalView?medicalView.mailLinks||{}:links)[key]
  if(typeof mid==='string'&&/^\d{5,23}$/.test(mid)){
    window.open('https://mail.yandex.ru/#message/'+mid,'_blank','noopener,noreferrer')
    return
  }
}
function storyAction(act,val){
  if(act==='wr-close')return navigate('year')
  if(act==='wr-details'){
    ask('Откуда это?',information(deck,story),'Закрыть',closeModal)
    showSources(modal)
    modal.querySelector('[data-act=back]').hidden=true
    return
  }
  if(act==='wr-link')return shareProject(main)
  if(act==='wr-png')return saveSlide(main,story.id,notice)
  if(act==='wr-save')return savePicture(main)
  if(act==='wr-video')return saveMovie(main,deck,story)
  if(act==='wr-play')return playCard(main,deck,story,true)
  if(act==='wr-zoom'){
    const img=main.querySelector('.wr-preview img')
    ask('Открытка года','<div class="wr-large"></div>','Закрыть',closeModal)
    const preview=img.cloneNode()
    preview.alt='Открытка «'+img.closest('button').getAttribute('aria-label')+'»'
    modal.querySelector('.wr-large').append(preview)
    modal.querySelector('[data-act=back]').hidden=true
    return
  }
  if(act==='wr-share')return sharePicture(main,system=>{
    ask(system?'Не удалось открыть меню':'Не удалось скопировать PNG',
      '<p>Сохраните открытку и прикрепите её к сообщению.</p>',
      'Сохранить PNG',()=>{closeModal();savePicture(main)})
  })

  if(act==='wr-all'||act==='wr-none'){
    for(const input of modal.querySelectorAll('[data-print]'))input.checked=act==='wr-all'
    return
  }
  if(act==='wr-custom'){
    ask('Что показать на открытке',stampOptions(deck,story),'Готово',()=>{
      const selected=[...modal.querySelectorAll('[data-print]:checked')].map(e=>e.dataset.print)
      story.themes={...story.themes,[story.design]:selected}
      closeModal()
      render(true)
      main.querySelector('[data-act=wr-custom]')?.focus({preventScroll:true})
    })
    return
  }
  if(act==='wr-expense'||act==='wr-expense-detail'){
    const links=expenseLinks(deck.combined)
    const item=act==='wr-expense'?links[Number(val)]:links.find(link=>link.more)?.more[Number(val)]
    if(!item)return
    if(item.more){
      const options=item.more.map((group,i)=>`<button data-act="wr-expense-detail" data-val="${i}">
        <span>${esc(group.name)}</span><b>${money(group.value,'RUB')}</b></button>`).join('')
      ask('Расходы по категориям · '+reviewYear,`<div class="wr-more-expenses">${options}</div>`,'Закрыть',closeModal)
      modal.querySelector('[data-act=back]').hidden=true
      return
    }
    if(modal.open)closeModal()
    year=reviewYear;billMonth='';basis='payment';currency='all'
    selection.expense=item.name
    return navigate('money')
  }
  if(act==='wr-genre'){
    show={year:reviewYear,kind:val}
    return navigate('film')
  }
  if(act==='wr-shopping'){
    selection.orders={year:reviewYear}
    return navigate('orders')
  }
  if(act==='wr-jump'){
    if(val==='taxi'){
      const rental=story.id==='city'
      selection.activity={year:reviewYear}
      navigate(val)
      if(rental&&report.taxiRides?.some(t=>t.date.startsWith(reviewYear+'-')&&t.date<=report.asof))
        $('#city-rentals')?.scrollIntoView({block:'start'})
      return
    }
    if(val==='life')journey={year:reviewYear}
    if(val==='film')show={year:reviewYear}
    if(val==='money'){year=reviewYear;billMonth='';basis='payment';currency='all';delete selection.expense}
    if(val==='services')selection.directory=deck.yearDirectory?{field:'annual',year:reviewYear}:{field:'count'}
    if(val==='lists')streams={scope:'open'}
    if(val==='subscriptions')selection.plans={}
    return navigate(val)
  }
  const field=act.slice(3)
  if(field==='page'){
    story.id=val
    render()
    main.focus({preventScroll:true})
    window.scrollTo(0,0)
    return
  }
  if(['trip','format','design','flow'].includes(field)){
    if(field==='design'&&story.design===Number(val))return storyAction('wr-zoom')
    story[field]=Number(val)
    render(true)
    main.querySelector(`[data-act="${act}"][data-val="${Number(val)}"]`)?.focus({preventScroll:true})
  }
}
function doctor(){
  const docs=report.documents.filter(d=>edits[d.id]?.mark==='doctor')
  if(!docs.length) return notice('Отметьте хотя бы одну запись для врача.')
  const rows=docs.map(d=>[d.title,d.date?date(d.date):'Дата неизвестна',d.status==='cancelled'?'Отмена':'',d.attachment?'Есть вложение':''].filter(Boolean).join(' · '))
  exportText('Личный список для врача',['Выбранные документы',...rows].join('\n'),'selected.txt')
}
async function handle(button){
  const {act,val,go:target}=button.dataset
  if(job&&act!=='stop'&&act!=='theme')return notice('Сначала остановите разбор.')
  if(target){
    if(target==='money')delete selection.expense
    if(target==='wrapped'&&['stamp','project'].includes(story.id))story=newStory()
    if(target==='life'&&current!=='life')journey={year:report.asof.slice(0,4)}
    // Карточки обзора открывают показанный год. Меню сохраняет выбор в каждом разделе.
    if(current==='year'&&main.contains(button)){
      if(target==='taxi')delete selection.activity
      if(target==='orders')delete selection.orders
      if(target==='lists')streams={}
      if(target==='subscriptions')selection.plans={}
      if(target==='money'){
        year=counted(report,edits).filter(o=>o.currency&&o.amount).map(o=>o.date.slice(0,4)).sort().at(-1)||''
        basis='payment';currency='all';billMonth=''
      }
    }
    if(target==='film'&&current!=='film')show={year:report.asof.slice(0,4)}
    return navigate(target)
  }
  if(current==='wrapped'&&act?.startsWith('wr-'))return storyAction(act,val)
  switch(act){
    case 'fix-date':return fixDate(val)
    case 'exclude-trip':return excludeTrip(val)
    case 'fixes':return showCorrections()
    case 'save-fixes':return transferCorrections(true)
    case 'open-fixes':return transferCorrections(false)
    case 'undo-fix':{
      if(!corrections.has(val))return
      const next=new Map(corrections)
      next.delete(val)
      applyCorrections(next,'Поправка отменена.')
      return showCorrections()
    }
    case 'theme':{
      const dark=document.documentElement.dataset.theme!=='dark'
      document.documentElement.setAttribute('data-switching','')
      document.documentElement.dataset.theme=dark?'dark':'light'
      button.setAttribute('aria-pressed',String(dark))
      button.title=dark?'Светлая тема':'Тёмная тема'
      requestAnimationFrame(()=>requestAnimationFrame(()=>document.documentElement.removeAttribute('data-switching')))
      return
    }
    case 'menu':{
      const open=!nav.classList.contains('open')
      menu(open)
      if(open)(nav.querySelector('[aria-current]')||nav.querySelector('button:not([hidden])'))?.focus()
      return
    }
    case 'sender-period':selection.recent=val==='recent';return render(true)
    case 'service-mode':selection.directory={year:selection.directory?.year,field:val};return render(true)
    case 'service-type':{
      const state=selection.directory||{}
      selection.directory={year:state.year,field:state.field,type:state.type===val?'':val}
      return render(true)
    }
    case 'more-services':{
      const state=selection.directory||{}
      selection.directory={...state,limit:(state.limit||15)+30}
      return render(true)
    }
    case 'annual-sender':
    case 'sender':{
      const p=report.profile
      const activity=selection.directory?.year&&selection.directory.year===p.previousActivity?.year?p.previousActivity:p.yearActivity
      const yearly=act==='annual-sender'
      const row=(yearly?activity?.services:p.services.length?p.services:p.senders)?.[Number(val)]
      if(!row)return
      const intro=note('Письма с '+date(row.first)+' по '+date(row.last))
      const stat=(label,n)=>'<div class="row"><span>'+label+'</span><b>'+formatter.format(n)+'</b></div>'
      const use=row.last_use?note('Последнее подтверждение от сервиса — '+date(row.last_use))+stat('Всего подтверждений',row.confirmations):''
      ask(row.title,yearly?intro+stat('За '+activity.year+' год',row.count):intro+use+stat('За всё время',row.count)+stat('За последние 90 дней',row.recent)+
        stat('За предыдущие 90 дней',row.previous),'Закрыть',closeModal)
      modal.querySelector('[data-act=back]').hidden=true
      return
    }
    case 'ok':{
      const fn=modalAction
      button.disabled=true
      try{await fn?.()}finally{button.disabled=false}
      return
    }
    case 'share-tool':{
      closeModal()
      if($('#menu').getClientRects().length)$('#menu').focus({preventScroll:true})
      const label=typeof navigator.share==='function'?'Поделиться ссылкой':'Скопировать ссылку'
      modal.innerHTML=`<h2 id="modal-heading">Поделиться инструментом</h2>
        <p>Друг получит ссылку на «Разбор почты» на GitHub. Ваш отчёт останется у вас.</p>
        <div class="pair">
          <a class="project-link" href="${projectURL}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">${projectURL.slice(8)}</a>
          <p class="note">А ещё можно поставить звезду на GitHub. Автору будет приятно.</p>
        </div>
        ${actions(btn('share-link',label,'','primary')+btn('back','Закрыть'))}
        <output class="project-result" hidden></output>`
      modal.showModal()
      return
    }
    case 'share-link':return shareProject(modal)
    case 'scope':{
      const p=report.profile,c=report.coverage
      const warning=coverageWarning(c)
      const summary=[['Входящие',p?.received],['Отправленные',p?.sent],['Папки',p?.totals?.folders],...detailCounts(c)]
        .filter(([,n])=>Number.isSafeInteger(n))
        .map(([label,n])=>`<div class="row"><span>${label}</span><b>${formatter.format(n)}</b></div>`).join('')
      closeModal()
      modal.innerHTML=`<h2 id="modal-heading">Что попало в обзор</h2>
        <p>Данные Яндекс Почты на ${date(report.asof)}. ${p?.totals?'Спам, корзину и черновики пропустили.':''}</p>
        ${summary}
        ${unknownReadStatus(c)}
        ${verification(report,links,(label,ref)=>btn('letter',label,ref))}
        ${c.detail_unlinked?'<p>Среди писем без карточки могут быть реклама и напоминания. По их числу нельзя судить о количестве пропущенных покупок.</p>':''}
        ${c.missing_sources?'<p>Для части записей не удалось восстановить ссылки на письма. Открыть их из обзора не получится.</p>':''}
        <p>Курсы доллара и евро по данным Банка России доступны по ${date(rateEnd)} включительно. Покупки без курса показаны отдельно в разделе «Деньги».</p>
        <p>Письма считаем по заголовкам. Поездки, покупки и подписки ищем в подтверждениях и чеках${c.since_year?' с '+Number(c.since_year)+' года':''}. ${warning?esc(warning.title+'. '+warning.reason):'Часть писем могла остаться без подробностей.'}</p>
        <p>В файле есть личные данные${Object.keys(optOut).length?' и ссылки для отписки от рассылок':''}. Любой, кому вы его отправите, увидит весь обзор.</p>
        ${actions(btn('back','Закрыть','','primary'))}`
      modal.showModal()
      return
    }
    case 'back':return closeModal()
    case 'save':return vault(true)
    case 'restore':return vault(false)
    case 'medical':mode='health';idleReset();return navigate('access')
    case 'mode':{
      if(mode===val)return
      const change=()=>{closeModal();mode=val;idleReset();render(true)}
      if($('#token').value||$('#files').files.length){
        return ask('Изменить режим?', '<p>Для нового режима понадобится заново выбрать письма и ввести токен, если вы подключаете Почту.</p>', 'Сменить режим',change)
      }
      return change()
    }
    case 'check':{
      button.disabled=true
      try{await checkMail()}finally{button.disabled=false}
      return
    }
    case 'stop':{
      generation++
      button.disabled=true
      const cancel=recovering?{job}:{}
      recovering=false
      try{await api('cancel',cancel)}finally{job='';navigate('access')}
      return notice('Разбор остановлен. Уже отправленный запрос может завершиться.')
    }
    case 'basis':basis=val;return render(true)
    case 'shift':{
      const plot=$('.db-plot')
      fitChart(plot,Number(val))
      if(button.disabled)plot.parentElement.querySelector('.db-pager button:not(:disabled)')?.focus()
      return
    }
    case 'flow':selection.flow=val;selection.month='';return render(true)
    case 'period':selection.year=val;selection.month='';return render(true)
    case 'piece':selection.month=val;return render(true)
    case 'letter':return seeLetter(val)
    case 'show-restore':{
      if(current!=='film'||!['gift','missed'].includes(edits[val]?.mark))return
      const change={...edits[val]}
      delete change.mark
      return applyEdit(val,change)
    }
    case 'keep-stream':{
      const change={...edits[val]}
      if(change.mark==='keep')delete change.mark
      else change.mark='keep'
      streams.justKept=streams.scope==='open'&&change.mark?val:''
      return applyEdit(val,change)
    }
    case 'unsubscribe':{
      const link=optOut[val]
      if(!link)return
      const open=()=>window.open(link.target,'_blank','noopener,noreferrer')
      
      const stream=index.get(val).row
      const latest=stream.sources.slice().sort((a,b)=>report.sources[b].date.localeCompare(report.sources[a].date))[0]
      const original=btn('letter','Открыть последнее письмо',latest)
      ask('Перейти на сайт рассылки?',`<p>Для отписки от «${esc(stream.title)}» откроется сайт ${link.review?'платформы рассылок':'отправителя'} <strong>${esc(link.host)}</strong>.</p>
        <p>Переход может сразу отключить рассылку. Если сайт незнаком, проверьте выпуск в Почте.</p>${original}`,
        'Перейти к отписке',()=>{closeModal();open()})
      showSources(modal)
      modal.querySelector('[data-act=back]').focus()
      return
    }
    case 'stream-scope':streams={scope:val};return render(true)
    case 'more-streams':streams.limit=(streams.limit||20)+20;return render(true)
    case 'cab-month':selection.activity={year:selection.activity?.year,month:val};return render(true)
    case 'cab-class':selection.activity={...selection.activity,tariff:val,limit:10};return render(true)
    case 'cab-more':{
      const s=selection.activity||{}
      selection.activity={...s,limit:(s.limit||10)+20}
      return render(true)
    }
    case 'cab-year':selection.activity={year:val};return render(true)
    case 'avito-compare':
      selection.orders={year:selection.orders?.year,shop:'Авито'}
      render()
      main.querySelector('.ev-avito')?.scrollIntoView({block:'nearest'})
      return
    case 'avito-year':selection.orders={year:val,shop:'Авито'};return render(true)
    case 'shop-year':selection.orders={year:val,shop:selection.orders?.shop};return render(true)
    case 'shop-filter':selection.orders={year:selection.orders?.year,shop:val};return render(true)
    case 'shop-more':{
      const state=selection.orders||{}
      const field=val==='shipment'?'shipmentLimit':'limit'
      selection.orders={...state,[field]:(state[field]||12)+20}
      return render(true)
    }
    case 'journey-country':journey={year:journey.year,country:journey.country===val?'':val};return render(true)
    case 'journey-city':journey.city=val;return render(true)
    case 'journey-year':journey={year:val};return render(true)
    case 'show-year':show={year:val};return render(true)
    case 'show-kind':show={year:show.year,kind:val};return render(true)
    case 'show-city':show={year:show.year,kind:show.kind,city:val};return render(true)
    case 'show-day':show={...show,day:val===''?null:Number(val),limits:{}};return render(true)
    case 'show-more':
    case 'plan-more':{
      const state=act==='show-more'?show:(selection.plans??={})
      state.limits={...state.limits,[val]:(state.limits?.[val]||20)+20}
      return render(true)
    }
    case 'plan-scope':selection.plans={...selection.plans,scope:val,limits:{}};return render(true)
    case 'clear-category':delete selection.expense;return navigate('money')
    case 'bill-month':if(val)year=val.slice(0,4);billMonth=val;return render(true)
    case 'bill-year':billMonth='';year=val;return render(true)
    case 'bill-currency':billMonth='';currency=val;return render(true)
    case 'bill-basis':billMonth='';basis=val;return render(true)
    case 'med-filter':{
      const k=button.dataset.field
      if(k!=='month')medicalFilter.month=''
      medicalFilter[k]=medicalFilter[k]===val?'':val
      return render(true)
    }
    case 'med-reset':medicalFilter={};return render(true)
    case 'lock-library':closeLibrary();return render()
    case 'library':{
      const stamp=generation
      button.disabled=true
      try{
        const data=await api('library',{open:true})
        if(stamp!==generation||current!=='health')return
        validate(data)
        if(data.mode!=='health')return
        medicalView=data
        privateTimer=setTimeout(()=>{closeLibrary();closeModal();if(current==='health')render()},300000)
        render()
      }finally{button.disabled=false}
      return
    }
    case 'localJump':$('#files').focus();return
    case 'doctor':return doctor()
    case 'calendar':{
      const x=index.get(val).row
      const when=reminderOn(x,report.asof)
      if(!when)return
      return exportText('Событие на весь день',calendar(when,crypto.randomUUID().replaceAll('-','')),'reminder.ics','text/calendar')
    }
    case 'csv':{
      const active=counted(report,edits)
      const chosen=spendingRows(report,edits,{year,month:billMonth,basis,currency,category:selection.expense})
      const period=billingPeriod(selection.expense?active:[...active,...paymentChecks(report)],{year,basis,month:billMonth})
      return exportText(period.month?'Операции за '+new Intl.DateTimeFormat('ru-RU',{year:'numeric',month:'long',timeZone:'UTC'}).format(new Date(period.month+'-01')):period.year?'Операции за '+period.year+' год':'Операции за все годы',csv(chosen,edits,basis),'payments.csv','text/csv')
    }
    case 'more':pageSize+=40;return updateList()
    case 'edit':return edit(val)
    case 'undo':{
      const [id,old]=historyStack.pop()
      if(old) edits[id]=old
      else delete edits[id]
      modified=true
      render(true)
      return notice('Последняя правка отменена.')
    }
    case 'clear':
    case 'quit':
      return ask(act==='clear'?'Очистить окно?':'Завершить работу?',`<p>Сводка и пометки исчезнут из окна. ${modified?'Остались несохранённые изменения. ':''}Скачанные файлы останутся на диске. Чтобы отозвать доступ к Почте, откройте настройки Яндекс ID.</p>`,
        act==='clear'?'Очистить':'Завершить',async()=>{
          if(act==='clear')return wipe('Окно очищено.')
          resetContents()
          clearTimeout(idle)
          try{await api('close')}finally{endScreen()}
        })
  }
}
function endScreen(message){
  key=''
  main.dataset.view='closed'
  main.innerHTML='<h1>Сеанс закрыт</h1><p>'+esc(message||'Чтобы снова открыть сводку, запустите приложение из папки проекта. Сохранённую копию можно будет открыть с паролем.')+'</p>'
  nav.hidden=true
  $('header .actions').hidden=true
  $('#badge').hidden=true
}
document.addEventListener('click',e=>{
  if(!key&&!embedded&&!yearPreview)return
  const button=e.target.closest('button')
  if(!e.target.closest('nav,#menu'))menu(false)
  if(button?.closest('nav'))menu(false)
  if(button?.dataset.act||button?.dataset.go)handle(button).catch(failure)
})
document.addEventListener('submit',e=>{
  e.preventDefault()
  if(e.target.id==='local')importFiles().catch(failure)
  else if(e.target.id==='connect'){
    try{query()}catch(err){failure(err)}
  }
})
document.addEventListener('change',e=>{
  const {id,value}=e.target
  if(id==='wr-period'&&deck?.years.includes(value)){
    reviewYear=value
    story=newStory()
    render()
    $('#wr-period')?.focus({preventScroll:true})
    return
  }
  if(id==='shop-period'||id==='cab-period'){
    if(id==='shop-period')selection.orders={year:value,shop:selection.orders?.shop}
    else selection.activity={year:value}
    render(true)
    $('#'+id)?.focus({preventScroll:true})
    return
  }
  if(id==='scope'){
    $('#focused').hidden=value==='all'
    $('#allInfo').hidden=value!=='all'
    for(const input of $('#focused').querySelectorAll('input'))input.disabled=value==='all'
    $('#allTexts').checked=false
    $('#bodies').value='0'
  }
  if(id==='scope'||id==='allTexts'){
    const allTexts=$('#scope').value==='all'&&$('#allTexts').checked
    $('#textLimit').hidden=$('#bodies').disabled=allTexts
    $('#textHint').textContent=allTexts?
      'Проверим письма от сервисов и прочитанные выпуски рассылок. Для билетов и броней можем загрузить PDF. Непрочитанные письма от сервисов проверим только при сохранении статуса.':
      'Укажите 0, чтобы разобрать только заголовки. Вложения не откроем.'
  }
  if(id==='period-select'){
    selection.year=value
    selection.month=''
    render(true)
    $('#period-select').focus({preventScroll:true})
  }
  if(id==='year'||id==='currency'){
    billMonth=''
    if(id==='year')year=value
    else currency=value
    render(true)
    $('#'+id)?.focus({preventScroll:true})
  }
  if(id==='folder')$('#themes').hidden=Boolean(value)
  if(id==='topic'){
    const box=$('#queries')
    box.value=value==='custom'?box.customQueries||'':topics[value].join('\n')
    if(value==='custom')box.focus()
  }
  if(id==='filter'){filters[current]=value;pageSize=40;updateList()}
})
let searchTimer
function searchResults(input){
  const subscriptions=input.id==='plan-search'
  if(subscriptions)selection.plans={...selection.plans,query:input.value,limits:{}}
  else streams={...streams,query:input.value,limit:20}
  const refresh=()=>{
    if(!input.isConnected)return
    const target=$(subscriptions?'#plan-results':'#streams')
    target.innerHTML=subscriptions?plans(report,edits,selection.plans,true):
      listsPage(report,edits,streams,optOut,links,true)
    showSources(target)
  }
  clearTimeout(searchTimer)
  const rows=subscriptions?report.subscriptions:report.lists
  if(input.value&&rows.length>100)searchTimer=setTimeout(refresh,120)
  else refresh()
}
document.addEventListener('input',e=>{
  if(e.target.id==='queries'&&$('#topic')){
    e.target.customQueries=e.target.value
    $('#topic').value='custom'
  }
  if(e.target.id==='plan-search'||e.target.id==='stream-search')searchResults(e.target)
  if(e.target.id==='search'){search=e.target.value;pageSize=40;updateList()}
  if(e.target.id==='token'){
    $('#folder').replaceChildren(new Option('Искать по темам',''))
    $('#folderLabel').hidden=true
    $('#themes').hidden=false
    $('#connection').hidden=true
  }
})
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!modal.open&&nav.classList.contains('open')){menu(false);$('#menu').focus()}
})
document.addEventListener('visibilitychange',()=>{
  if(!job && !document.hidden && (key||yearPreview) && lastActivity && Date.now()-lastActivity>=(report?.mode==='health'||mode==='health'?300000:1200000)){
    wipe('Время ожидания истекло. Данные убраны из окна.')
  }
})
for(const event of ['pointerdown','keydown','input','wheel']) document.addEventListener(event,()=>{if(key||yearPreview)idleReset()},{passive:true})
function pauseForReload(){
  if(!key)return
  if(job?!recovering:(!restorable||report?.mode!=='general'||Date.now()-lastActivity>=1200000))return
  const code=randomCode()
  const state=job?{}:{current,story,year,billMonth,currency,basis,selection,journey,show,streams,edits,modified,
    dark:document.documentElement.dataset.theme==='dark',scroll:scrollY,
    expanded:[...main.querySelectorAll('details[open][data-id]')].map(e=>e.dataset.id)}
  const ticket=job||viewTicket
  let body=JSON.stringify({code,state,job:ticket})
  if(new Blob([body]).size>60000)body=JSON.stringify({code,job:ticket,state:{current,story,discarded:true}})
  try{sessionStorage.setItem(handoffSlot,code)}catch{return}
  fetch('/api/pause',{method:'POST',headers:{'X-Lens':key,'Content-Type':'application/json'},
    body,keepalive:true,credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'same-origin'}).catch(()=>{})
  return true
}
window.addEventListener('pagehide',()=>{
  if(embedded)return
  const paused=pauseForReload()
  if(job&&!paused)fetch('/api/cancel',{method:'POST',headers:{'X-Lens':key,'Content-Type':'application/json'},body:'{}',keepalive:true,referrerPolicy:'same-origin'}).catch(()=>{})
  clearTimeout(idle)
  resetContents()
  endScreen()
})
async function reopen(){
  const next=randomCode()
  key=reloadCode
  try{
    let data
    for(let n=0;;n++){
      try{data=await api('resume',{next});break}
      catch(err){
        if(!(err instanceof UserError)){
          key=next
          try{return await retryRequest('recover',{})}
          catch{key=reloadCode}
        }
        if(n>=3)throw err
        await wait(100*2**n)
      }
    }
    key=next
    return data
  }catch(e){key='';throw e}
}
function restoreView(s){
  if(!s)return
  if(s.dark)$('[data-act=theme]').click()
  story=s.story||story
  year=s.year??year
  billMonth=s.billMonth||''
  currency=s.currency||currency
  basis=s.basis||basis
  selection=s.selection||{}
  journey=s.journey||{}
  show=s.show||{}
  streams=s.streams||{}
  modified=Boolean(s.modified)
  // Медицинская библиотека остаётся закрытой до отдельного действия.
  navigate(s.current==='wrapped'||Object.hasOwn(names,s.current)?s.current:'year')
  const opened=new Set(s.expanded)
  for(const el of main.querySelectorAll('details[data-id]'))if(opened.has(el.dataset.id))el.open=true
  window.scrollTo(0,s.scroll||0)
  if(s.discarded)notice('Открыта исходная сводка. Не удалось перенести все изменения.')
}
async function startWindow(){
  if(embedded){
    const saved=history.state
    const data=JSON.parse(embedded.textContent)
    embedded.remove()
    if(data.coverage?.year_preview===true){
      if(saved?.view==='wrapped'&&typeof saved.slide==='string')story.id=saved.slide
      return showYear(data)
    }
    // Прямая ссылка открывает галерею. При обновлении важнее последний экран вкладки.
    if(!saved?.view&&location.hash==='#stories')data.showWrapped='stamp'
    install(data,{},true,validateCollected)
    if(!saved?.view&&location.hash==='#avito'){
      const records=(data.shopRecords||[]).filter(o=>o.title==='Авито')
      if(records.length){
        const years=records.flatMap(o=>o.updates?.length?o.updates:[o]).map(o=>o.date.slice(0,4))
        selection.orders={shop:'Авито',year:years.sort().at(-1)}
        navigate('orders')
      }
    }
    if([...nav.querySelectorAll('[data-go]')].some(b=>!b.hidden&&b.dataset.go===saved?.view)){
      if(eligible(data,{},saved.reviewYear))reviewYear=saved.reviewYear
      if(saved.view==='wrapped'&&typeof saved.slide==='string')story.id=saved.slide
      navigate(saved.view)
    }
    return
  }
  if(yearWindow){
    if(!key)return endScreen('Повторно открыть первые итоги нельзя. После сбора полный обзор откроется отдельно.')
    return showYear((await api('open')).report)
  }
  if(!key&&!reloadCode)return endScreen()
  if(!key)main.innerHTML='<p role="status">Открываю сводку с этого компьютера…</p>'
  const data=key?await retryRequest('open',{ticket:randomCode()}):await reopen()
  if(data.report){
    const verify=data.view?validateCollected:data.restore?validateCopy:validate
    install(data.report,data.state?.edits||{},true,verify)
    viewTicket=data.view||''
    restorable=data.restore===true
    lastPing=Date.now()
    hasLibrary=data.hasLibrary===true
    restoreView(data.state)
  }else if(data.job)collect({},data.job)
  else navigate('access')
}
startWindow().catch(err=>{
  if(yearWindow){
    resetContents()
    return endScreen('Не удалось показать итоги года. После сбора полный обзор откроется отдельно.')
  }
  if(embedded){
    main.innerHTML='<h1>Не удалось открыть обзор</h1><p>Проверьте, что файл сохранился целиком. Если это не помогло, попросите агента собрать обзор заново.</p>'
    return
  }
  if(!key)return endScreen()
  navigate('access')
  failure(err)
})

window.addEventListener('resize',()=>{fitChart($('.db-plot'));menu(false)})
function focusCell(target){
  if(!target?.classList.contains('hx-cell'))return
  const wrap=target.closest('.hx-grid')
  wrap.querySelector('.on')?.classList.remove('on')
  target.classList.add('on')
  $('#hx-day').textContent=target.dataset.hint
}
document.addEventListener('pointermove',e=>focusCell(e.target))
document.addEventListener('click',e=>focusCell(e.target))
document.addEventListener('keydown',e=>{
  if(!e.target.matches('.hx-grid'))return
  const delta={ArrowDown:1,ArrowUp:-1,ArrowRight:7,ArrowLeft:-7}[e.key]
  if(!delta)return
  e.preventDefault()
  const cells=[...e.target.querySelectorAll('.hx-cell')]
  const i=cells.findIndex(x=>x.classList.contains('on'))
  focusCell(cells[i<0?cells.length-1:Math.min(cells.length-1,Math.max(0,i+delta))])
})
