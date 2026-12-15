import {routeKilometers} from './journeys.mjs'

// Дополнительные факты для открыток. Из отчёта берём только числа
// и индексы словарей. Даже имя знакомого магазина не копируем из письма.
export const stores=['Яндекс Маркет','Ozon','Wildberries','Самокат','ВкусВилл','Перекрёсток',
  'Яндекс Еда','Яндекс Лавка','Авито','Лента','Магнит','Пятёрочка','М.Видео','DNS','Lamoda',
  'Лабиринт','PiterGSM','Золотое Яблоко']
export const playbill=['Кино','Театр','Концерты','Выставки','Фестивали','Экскурсии','Спорт',
  'Ярмарки искусства','Парки развлечений','Рэп-баттлы','Перформансы','Классическая музыка',
  'Стендап','Лекции','Развлечения','Опера','Балет','Мюзиклы','Цирк','Музеи','Форумы']
const total=values=>values.reduce((sum,n)=>sum+n,0)
const positive=n=>Number.isSafeInteger(n)&&n>0
const whole=n=>Number.isSafeInteger(n)&&n>=0
const validCounts=values=>Array.isArray(values)&&values.every(whole)
const months='январе феврале марте апреле мае июне июле августе сентябре октябре ноябре декабре'.split(' ')
const bands=['Ночью','Утром','Днём','Вечером']
const plural=new Intl.PluralRules('ru')
const words=(n,one,few,many)=>n.toLocaleString('ru-RU')+' '+({one,few,many}[plural.select(n)]||many)

function ranking(list,field,dictionary,limit){
  const counts=new Map()
  for(const entry of list){
    if(!positive(entry.count)||typeof entry[field]!=='string')continue
    const id=dictionary.findIndex(name=>name.toLowerCase()===entry[field].trim().toLowerCase())
    if(id>=0)counts.set(id,(counts.get(id)||0)+entry.count)
  }
  if(total([...counts.values()])>limit)return []
  return [...counts].sort((a,b)=>b[1]-a[1]||a[0]-b[0]).slice(0,3).map(([id,count])=>({id,count}))
}

// При равенстве не объявляем случайный месяц или время суток победителем.
function winner(values){
  const count=Math.max(...values),id=values.indexOf(count)
  if(count>1&&id===values.lastIndexOf(count))return {id,count}
}

function shoppingPeak(shops,through){
  const series=Array(12).fill(0)
  for(const {months, count} of shops){
    if(!validCounts(months)||months.length!==12||total(months)!==count)return
    months.forEach((value,i)=>{series[i]+=value})
  }
  if(through&&series.slice(Number(through.slice(5,7))).some(Boolean))return
  if(series.filter(Boolean).length>1)return winner(series)
}

function median(rides){
  const durations=rides.map(t=>t.minutes).filter(positive).sort((a,b)=>a-b)
  const n=durations.length
  if(n>=5&&n>=rides.length*.8)return Math.round((durations[(n-1)>>1]+durations[n>>1])/2)
}

// Настройки и рисунок используют одну и ту же подпись. Пользователь видит
// перед сохранением, какие подробности попадут на открытку.
export function phrase(key,value){
  switch(key){
    case 'mailPeak':return positive(value)?'Рекорд за день — '+words(value,'письмо','письма','писем'):''
    case 'orderPeak':return whole(value?.id)&&months[value.id]&&positive(value.count)?
      'Больше всего в '+months[value.id]+' — '+words(value.count,'заказ','заказа','заказов'):''
    case 'band':return whole(value?.id)&&bands[value.id]&&positive(value.count)?
      bands[value.id]+' — '+words(value.count,'поездка','поездки','поездок')+' на такси':''
    case 'typical':return positive(value)?'Обычно в такси — '+words(value,'минута','минуты','минут'):''
    case 'flights':return positive(value)?words(value,'перелёт','перелёта','перелётов'):''
    case 'trains':return positive(value)?words(value,'поездка','поездки','поездок')+' на поезде':''
    case 'routeKm':return positive(value)?value.toLocaleString('ru-RU')+' км по прямой между городами':''
    default:return ''
  }
}

export function detailOptions(data,index){
  const list=[]
  const add=(key,detail,label=phrase(key,detail))=>{
    if(label)list.push({key,detail,label})
  }
  const rank=(key,rows,dict)=>{
    if(rows.length)add(key,rows,rows.map(({id,count})=>dict[id]+' · '+count.toLocaleString('ru-RU')).join(', '))
  }
  const {mail={},everyday,travel,culture}=data
  if(index===0&&validCounts(mail.daily)&&mail.daily.length>1&&mail.daily.length<=366&&total(mail.daily)===mail.received){
    if(mail.daily.filter(positive).length>1)add('mailPeak',Math.max(...mail.daily))
  }
  if(index===3){
    // routes уже объединяет билеты на один и тот же рейс в одну поездку.
    const count=kind=>total((travel?.routes||[]).filter(r=>r.kind===kind&&positive(r.count)).map(r=>r.count))
    add('flights',count('flight'))
    add('trains',count('train'))
    add('routeKm',routeKilometers(travel?.routes||[]))
  }
  if(index===4&&positive(everyday?.orderCount)&&everyday.shops?.length){
    const shops=everyday.shops
    if(shops.every(s=>positive(s.count))&&total(shops.map(s=>s.count))===everyday.orderCount){
      rank('brands',ranking(shops,'title',stores,everyday.orderCount),stores)
      add('orderPeak',shoppingPeak(shops,mail.through))
    }
  }
  if(index===5){
    const rides=everyday?.all||[]
    const hours=everyday?.hours
    if(rides.length>=5&&validCounts(hours)&&hours.length===4&&total(hours)>=rides.length*.8&&total(hours)<=rides.length)
      add('band',winner(hours))
    add('typical',median(rides))
  }
  if(index===6&&culture?.items?.length)
    rank('programme',ranking(culture.categories||[],'name',playbill,culture.items.length),playbill)
  return list
}

// Длина массива сама по себе не доказывает покрытие с 1 января.
export const dailyLabels={year:'Письма каждый день весь год',everyDay:'Письма каждый день с начала года'}
export function dailyHeadline({daily,received,complete,through}){
  if(!complete||!validCounts(daily)||daily.length<2||!daily.every(positive)||total(daily)!==received)return ''
  if(!/^\d{4}-\d\d-\d\d$/.test(through))return ''
  const end=Date.parse(through)
  if(!Number.isFinite(end)||new Date(end).toISOString().slice(0,10)!==through||
      daily.length!==(end-Date.parse(through.slice(0,4)+'-01-01'))/86400000+1)return ''
  return through.endsWith('-12-31')?dailyLabels.year:dailyLabels.everyDay
}

// Уточнение подписи возможно только при полном совпадении с исходным счётчиком.
export function refinement(data,key,count){
  if(key==='activeDays'){
    if(dailyHeadline(data.mail))return data.mail.through.endsWith('-12-31')?'year':'everyDay'
  }
  if(key==='cityRides'&&data.city?.modes?.length===1){
    const [{mode,count:n}]=data.city.modes
    if(count===n&&['bike','car','scooter'].includes(mode))return mode
  }
}
