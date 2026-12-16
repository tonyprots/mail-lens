import {mailSign,stampShape} from './art.mjs'
import {orbit,parcels,bridge,stageLights} from './scenes.mjs'
import {logo} from './brands.mjs'
import {taxiTotals} from './everyday.mjs'
import {detailOptions,refinement,phrase,playbill,stores,dailyLabels} from './highlights.mjs'

const valid=value=>Number.isSafeInteger(value)&&value>0
const lengthOf=items=>Array.isArray(items)?items.length:0
const genres=d=>new Set((d.culture?.categories||[]).map(c=>typeof c?.name==='string'?c.name.trim().toLowerCase():'')
  .filter(name=>name&&!['жанр не указан','другие события','без категории'].includes(name))).size

// Здесь перечислены все данные, которые разрешено переносить на открытку.
// Для магазинов считаются номера заказов, а не количество писем с чеком.
const options=[
  ['received','Получено писем',d=>d.mail?.received],
  ['sent','Отправлено писем',d=>d.mail?.sent],
  ['activeDays','Дней с входящими',d=>d.mail?.daily?.filter(valid).length],
  ['cities','Городов в маршрутах',d=>lengthOf(d.travel?.cities)],
  ['routes','Маршрутов',d=>lengthOf(d.travel?.trips)],
  ['nights','Ночей в отелях',d=>d.travel?.nights],
  ['rides','Поездок на такси',d=>lengthOf(d.everyday?.all)],
  ['hours','Часов в такси по отчётам',(_,t)=>valid(t.minutes)&&t.minutes>=60&&Math.round(t.minutes/60)],
  ['distance','Километров на такси по отчётам',(_,t)=>Number.isFinite(t.distance)&&Math.round(t.distance)],
  ['tickets','Событий по билетам',d=>lengthOf(d.culture?.items)],
  ['genres','Жанров',genres],
  ['orders','Заказов с номером',d=>d.everyday?.orderCount],
  ['cityRides','Поездок на арендованном транспорте',d=>lengthOf(d.city?.rides)],
]

export function choices(data){
  const taxi=taxiTotals(data.everyday)
  return options.map(([key,label,read])=>({key,label,value:read(data,taxi)})).filter(x=>valid(x.value))
}

function monthly(series){
  return Array.isArray(series)?series.slice(0,12).map(v=>valid(v)?v:0):[]
}

export function publicFacts(data,selected){
  const stats={}
  for(const {key,value} of choices(data))if(selected.includes(key))stats[key]=value
  const series=selected.includes('rhythm')?monthly(data.mail?.series?.map(m=>m.received)):[]
  return {stats,series}
}

// Публичная ссылка одинакова для всех отчётов. В рисунке она остаётся текстом.
export const projectURL='https://github.com/tonyprots/mail-lens'
const projectLabel=projectURL.slice(8)
const cardYear=facts=>typeof facts.year==='string'&&/^\d{4}$/.test(facts.year)?facts.year:''
// Все координаты рассчитаны в пикселях экспорта. Имя поля и подпись берём только
// из списка выше. Длинное число уменьшаем по месту, оставляя все разряды.
const repeat=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const r=Math.round
const text=(x,y,size,weight,fill,value,spacing=0,anchor='middle')=>
  `<text x="${r(x)}" y="${r(y)}" font-size="${r(size)}" text-anchor="${anchor}" font-weight="${weight}" fill="${fill}" letter-spacing="${spacing}">${value}</text>`
const rect=(x,y,w,h,fill,rx=0)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="${fill}"/>`
const dot=(x,y,radius,fill)=>`<circle cx="${x}" cy="${y}" r="${radius}" fill="${fill}"/>`
const path=(fill,d)=>`<path fill="${fill}" d="${d}"/>`
const stroke=(color,width,d,attr='')=>
  `<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" ${attr}/>`
const spark=(x,y,size,fill)=>`<g transform="translate(${x} ${y}) scale(${size})">${path(fill,'M0-1Q.09-.12 1 0Q.09.12 0 1Q-.09.12-1 0Q-.09-.12 0-1Z')}</g>`
const gradient=(id,a,b)=>`<linearGradient id="${id}" x2="0" y2="1"><stop stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient>`
const pose=(x,y,scale,rotate,body)=>`<g transform="translate(${x} ${y}) rotate(${rotate}) scale(${scale})">${body}</g>`
const title='Мой год в письмах'
const labels={
  received:['входящее','входящих','входящих'],
  sent:['исходящее','исходящих','исходящих'],
  activeDays:['день с письмами','дня с письмами','дней с письмами'],
  cities:['город','города','городов'],
  routes:['маршрут','маршрута','маршрутов'],
  nights:['ночь в отеле','ночи в отелях','ночей в отелях'],
  rides:['поездка на такси','поездки на такси','поездок на такси'],
  hours:['час в такси','часа в такси','часов в такси'],
  distance:['км на такси','км на такси','км на такси'],
  tickets:['событие','события','событий'],
  genres:['жанр','жанра','жанров'],
  orders:['заказ','заказа','заказов'],
  cityRides:['аренда','аренды','аренд'],
}
const plural=new Intl.PluralRules('ru')
const extended={
  rideDays:['день с поездками','дня с поездками','дней с поездками'],
  ridePeak:['рекорд за день','рекорд за день','рекорд за день'],
  mailPeak:['максимум за день','максимум за день','максимум за день'],
  journeys:['поездка','поездки','поездок'],
  bike:['велопоездка','велопоездки','велопоездок'],
  car:['поездка на каршеринге','поездки на каршеринге','поездок на каршеринге'],
  scooter:['поездка на самокате','поездки на самокате','поездок на самокате'],
  shops:['магазин','магазина','магазинов'],
}
const caption=(key,value)=>(labels[key]||extended[key])[{one:0,few:1,many:2}[plural.select(value)]]
const ticketHeaders={
  received:'Входящие',sent:'Исходящие',activeDays:'Дни с письмами',
  cities:'Города',routes:'Маршруты',nights:'Ночи в отелях',
  rides:'Поездки на такси',hours:'Часы в такси',distance:'Км на такси',
  tickets:'События',genres:'Жанры',orders:'Заказы',cityRides:'Аренда транспорта',
}
const fit=(s,width,max)=>Math.floor(Math.min(max,width/Array.from(s).reduce((a,c)=>
  a+(/\s/.test(c) ? .31 : /[мМшщыюЖШЩ]/.test(c) ? .82 : /[гтсГлзе]/.test(c) ? .515 : .59),0)))
const numeric=(s,width,max)=>Math.floor(Math.min(max,width/Array.from(s).reduce((a,c)=>a+(/\s/.test(c) ? .34 : .64),0)))
const frameFor=(count,portrait,variant)=>{
  // Первое отмеченное число становится главным. Оставшиеся собраны по два
  // или три. При полном наборе рядом оказываются родственные показатели.
  const shapes=[[],[1],[2],[3],[2,2],[2,3],[3,3],[2,2,3],[2,3,3],[3,3,3],[2,2,3,3],[2,3,3,3],[3,3,3,3]]
  const columns=shapes[Math.max(0,count-1)]
  const height=portrait?1920:1080
  const bottom=height-(portrait?174:118)
  const pitch=(portrait?[0,255,236,218,206]:[0,166,151,134,124])[columns.length]
  const top=bottom-pitch*columns.length
  const edge=top-(portrait?35:18)
  return {height,bottom,pitch,edge,top,columns,portrait,variant}
}

function mainNumber(row,x,y,width,max,color,labelColor,labelSize,align='middle'){
  if(!row)return ''
  const size=numeric(row.value,width,max)
  const sub=fit(row.label,width,labelSize)
  const baseline=y+size*.17+sub+13
  return `<g data-stat="${row.key}" data-lead="true">${text(x,y,size,700,color,row.value,-size*.032,align)}
    ${text(x,baseline,sub,500,labelColor,row.label,-.45,align)}</g>`
}

function paperPlane(x,y,width,angle){
  return pose(x,y,width/200,angle,
    path('#fff','M-104-18 96-76 9 78-22 12Z')+
    path('#1762e6','M-22 12 96-76-18 69Z')+
    path('#173d99','M-18 69 17 42-8 22Z')+
    path('#a6d7ff','M-8 22 96-76 47 67Z')+
    path('#e7f5ff','M-104-18 96-76-5-27Z'))
}

function cloud(x,y,size,fill){
  return pose(x,y,size,0,path(fill,'M0 0q1-20 27-19c8-41 64-43 74-8q21-12 30 7 28-3 32 20Z'))
}

// В этом макете крупный знак Почты напечатан на марке. Под ним видны
// ровно те столбики входящих, которые пользователь разрешил показать.
function mailStamp(series,x,y,width,year){
  const values=stampShape(series)
  const edge=`M0 0h8${repeat(15,()=> 'a7 7 0 0 0 14 0h10')}h8v8${repeat(18,()=> 'a7 7 0 0 0 0 14v10')}v8h-8${repeat(15,()=> 'h-10a7 7 0 0 0-14 0')}h-8v-8${repeat(18,()=> 'v-10a7 7 0 0 0 0-14')}Z`
  const bars=values.map((v,i)=>v?rect(45+i*24,398-v,18,v,v===68?'#171717':'#ff4a17',5):'').join('')
  const ink='#1d1513'
  return pose(x,y,width/376,10,`<g transform="translate(-188 -224)">
    ${path('#fff',edge)}
    ${text(188,119,124,700,ink,year,-4)}
    ${pose(73,119,230/48,0,mailSign)}
    ${bars||repeat(3,i=>stroke('#ff461c',6,`M57 ${355+i*21}q33-15 66 0t66 0t66 0t66 0`))}
    </g>`)
}

function postmark(x,y,size){
  const ink='#e53613'
  return pose(x,y,size,-12,`
    ${repeat(3,i=>stroke(ink,4,`M-209 ${i*17-19}q24-13 48 0t48 0t48 0`))}
    <circle r="61" fill="none" stroke="${ink}" stroke-width="5"/>
    <circle r="49" fill="none" stroke="${ink}" stroke-width="4" stroke-dasharray="3 7"/>
    ${path(ink,'M0 26C-61-12-19-40 0-17 20-40 61-12 0 26Z')}`)
}

function stamp(series,frame,first){
  const {height,edge,portrait}=frame
  const ink='#181716'
  const stacked=portrait&&edge>1100||!first
  const size=stacked?Math.min(650,edge*(first ? .36:.49)):Math.min(380,edge*.58)
  const x=stacked?540:808
  const y=stacked?edge*(first ? .42:.53):edge*.461
  const titleSize=portrait?98:78
  const titleTop=portrait?162:105
  const heading=stacked?text(540,titleTop,portrait?96:81,700,ink,title,-3):
    text(63,titleTop,titleSize,700,ink,'Мой год',-3,'start')+
    text(63,titleTop+titleSize*1.23,titleSize,700,ink,'в письмах',-3,'start')
  const baseline=stacked?edge-161:edge*.733
  const lead=stacked?mainNumber(first,540,baseline,930,186,ink,ink,56):
    mainNumber(first,63,baseline,524,Math.min(edge*.24,170),ink,ink,portrait?52:39,'start')
  const left=x-size*.59,top=y-size*.69
  const backing=path('#ffda37',`M0 0H1080V${edge-67}Q1080 ${edge} 1013 ${edge}H67Q0 ${edge} 0 ${edge-67}Z`)
  return `${rect(0,0,1080,height,'#fff')}${backing}
    ${heading}${lead}<g transform="rotate(${frame.wave*4} ${x} ${y})">${mailStamp(series,x,y,size,frame.year)}</g>
    ${postmark(x+size*.28,y+size*.695,Math.min(1.37,size/415))}
    ${spark(left+.06*size,top+size*.18,size*.055,'#ff401e')}
    ${spark(left+size*.11,top+size*.04,size*.033,'#fff')}
    ${spark(x+size*.48,top+size*.04,size*.045,'#ff401e')}`
}

// На отрывной части билета при выбранном ритме вместо штрихкода — 12 месяцев.
function ticketStrip(series,x,y,width,height){
  const values=stampShape(series)
  if(values.some(Boolean)){
    const gap=width/12
    return values.map((v,i)=>{
      const h=Math.round(v*(height-4)/68)
      return h?rect(r(x+i*gap),y+height-h,r(gap*.79),h,v===68?'#842114':'#e64121',3):''
    }).join('')
  }
  const lines=[3,1,1,4,2,1,3,2,4,1,1,3,1,2,1,4,2,1,2,3,1,2,3,1]
  const step=width/lines.reduce((total,n)=>total+n+1,0)
  let dx=0
  return lines.map(n=>{
    const bar=rect(x+dx*step,y,n*step,height,'#842114')
    dx+=n+1
    return bar
  }).join('')
}

// Поезд вписан в диагональ афиши. Колёсные пары и окна движутся вдоль одной оси.
function express(){
  const ink='#222455'
  const car=`${rect(0,0,295,126,'#ffefe1',10)}
    ${rect(0,62,295,35,'#f4492b')}${rect(0,73,295,7,'#ffc252')}
    ${repeat(6,i=>rect(15+i*39,17,29,33,ink,6))}${rect(254,16,24,90,ink,5)}`
  return `${stroke('#ffbb78',8,'M16 45H861 M110 70H772 M486 20H872')}
    ${path('#161a42','M-1390 166H1080v18H-1390Z')}${rect(-1390,184,2470,19,'#ffb457')}
    ${repeat(28,i=>path(ink,`M${i*92-1380} 192h49l23 22h-53Z`))}
    ${repeat(27,i=>dot(28+(i-16)*86,149,18,ink)+dot(28+(i-16)*86,149,9,'#516dd5'))}
    ${rect(-1390,112,2278,37,ink)}
    ${repeat(6,i=>pose(255-i*307,15,1,0,car))}
    ${path('#fff3db','M562 15H762Q822 15 854 50L952 121Q980 143 946 143H562Z')}
    ${path(ink,'M767 26Q807 26 837 47L884 81H821Q797 81 784 62Z')}
    ${repeat(4,i=>rect(579+i*44,33,32,31,ink,6))}
    ${path('#f84626','M562 78H777Q808 78 833 98L958 125Q978 143 944 143H849L784 114H562Z')}
    ${path('#ffb32f','M562 88H771L826 103 770 96H562Z')}
    ${rect(906,111,33,9,'#fff6b8',5)}${dot(879,120,5,'#fff')}`
}

function ticket(series,frame,first){
  const {height,portrait,edge,columns}=frame
  const gap=portrait?50:34,base=height-gap
  const tear=r(edge-(first?(portrait?253:169):129))
  const y=gap+(portrait?113:86)
  const space=tear-y
  const large=space>680
  const huge=space>990
  const ground=tear-1
  const trainHeight=Math.min(217,r(space*.48+16))
  const scale=trainHeight/207
  const trackTop=ground-trainHeight
  const sunX=huge?772:840
  const sunY=trackTop-(huge?space*.15:space*.08)
  const radius=Math.min(326,r(space*(large ? .24 : .21)))
  const yearSize=Math.min(large?312:211,r(space*.36))
  const yearX=large?463:394
  const yearY=y+yearSize*.98+39
  const hill=trackTop+trainHeight*.31
  const peak=hill-space*.24
  const peakX=huge?402:673
  const letter=space>374?text(yearX,yearY,yearSize,800,'#fff6d7',frame.year,-yearSize*.033):''
  const scenery=`${dot(sunX,sunY,radius,'#ffc946')}
    ${dot(sunX,sunY,radius*.84,'#ffde77')}
    ${cloud(sunX-53,sunY-radius*.46,large?1.54:.95,'#fff6d7')}
    ${large?cloud(47,sunY-r(space*.023),1.29,'#ffc79d'):''}
    ${path('#ffa363',`M30 ${hill}l214 ${-space*.073} 103 ${space*.05} 127 ${-space*.07}L765 ${hill-space*.155} 954 ${hill-space*.08} 1052 ${hill}V${tear}H30Z`)}
    ${path('#f7763b',`M0 ${hill+6}L${peakX-182} ${hill-space*.105} ${peakX} ${peak} ${peakX+405} ${hill+6}V${tear}H0Z`)}
    ${path('#fff0cb',`M${peakX-105} ${peak+space*.078}L${peakX} ${peak}l151 ${space*.092}-124 ${-space*.047}-32 ${space*.018}-30 ${-space*.016}Z`)}
    ${path('#ca301c',`M0 ${hill+15}q180 ${-space*.21} 454 0t655 ${-space*.117}V${tear}H0Z`)}
    ${path('#a92927',`M0 ${hill+8}q252 ${-space*.1} 515 0t565 ${-space*.048}V${tear}H0Z`)}
    ${letter}`
  const rail=`<g clip-path="url(#journey)">${scenery}
    <g transform="translate(${r(1080-1080*scale+frame.wave*63)} ${trackTop}) scale(${scale})">${express()}</g>
  </g>`
  const tearline=stroke('#c85937',4,`M${gap+44} ${tear}H${1036-gap}`,'stroke-dasharray="9 16"')
  const leadY=first?tear+(portrait?129:85):0
  const area=first?(portrait?153:98):62
  const featured=first?mainNumber(first,gap+64,leadY,535,portrait?134:91,'#b82b1d','#702916',portrait?40:32,'start'):''
  const strip=first?ticketStrip(series,689,tear+(portrait?45:33),276,area):ticketStrip(series,325,tear+6,430,54)
  const extra=first?
    stroke('#cb6941',3,`M636 ${tear+24}v${area+24}`,'stroke-dasharray="7 11"'):''
  const bottom=columns.length?stroke('#e39a6f',3,`M${gap+32} ${edge+7}H${1048-gap}`,'stroke-dasharray="10 14"'):''
  return `<defs>
    ${gradient('ticket','#f74e25','#e92d1c')}
    <clipPath id="journey">${rect(gap,y+14,1080-2*gap,space-14,'#fff')}</clipPath>
  </defs>
    ${rect(0,0,1080,height,'#ffa55d')}
    ${repeat(35,i=>path('#ffbf76',`M${i*95-1900} 0h46l1920 1920h-46Z`))}
    ${rect(gap,gap+11,1080-gap*2,base-gap,'#c85733',36)}
    ${rect(gap,gap,1080-gap*2,base-gap,'#fff5d8',36)}
    ${path('url(#ticket)',`M${gap} ${tear}V${gap+36}q0-36 36-36H${1080-gap-36}q36 0 36 36V${tear}Z`)}
    ${text(540,y,portrait?85:71,700,'#fff8dd',letter||!frame.year?title:'Мой '+frame.year,-3)}
    ${spark(gap+45,y-24,24,'#ffd44c')}${spark(1035-gap,y-24,24,'#ffd44c')}
    ${rail}${tearline}${dot(gap,tear,30,'#ffa55d')}${dot(1080-gap,tear,30,'#ffa55d')}
    ${featured}${extra}${strip}${bottom}`
}

// Силуэт города строится по 12 месяцам. Декоративные окна и звёзды
// определяются индексом, поэтому превью и сохранённый PNG совпадают.
function skyline(values,base,h){
  const graph=values.some(Boolean)
  const heights=graph?values:[52,23,17,70,25,11,8,22,47,19,32,55]
  const depth=Math.min(371,r(h*(h<620 ? .225 : .29)))
  const haze=repeat(21,i=>{
    const v=r(depth*(.15+((i*37)%11)/30))
    return rect(i*55-35,base-v,55,v,'#796add')
  })
  const blocks=heights.map((v,i)=>{
    const x=9+i*89
    const size=r(16+(depth-16)*v/68)
    const y=base-size
    const color=['#163697','#273c9e','#242775','#233fb9'][i%4]
    const lit=v===68?'#ffee95':'#aecaff'
    const windows=repeat(Math.max(0,Math.floor((size-8)/19)),j=>repeat(3,k=>{
      if((j*7+k*19+i)%6===0)return ''
      const fill=(i+k+j*2)%7===0?'#ffe6a4':lit
      return rect(x+11+k*20,y+11+j*19,12,8,fill,1)
    }))
    const roof=h<620||v<26?'':i%3===0?path(color,`M${x+7} ${y}v-14h14v-13h26v13h14v14Z`)+
      stroke(color,4,`M${x+34} ${y-24}v-25`)+dot(x+34,y-50,4,'#ffc177'):
      i%3===1?path(color,`M${x} ${y}q32-46 66 0Z`):''
    return rect(x,y,68,size,color)+path('#101d69',`M${x+68} ${y}l17 6V${base}h-17Z`)+roof+windows
  }).join('')
  const water=rect(0,base,1080,h-base,'url(#water)')+repeat(12,i=>{
    const x=16+i*89
    return repeat(5,j=>{
      const dx=(i*17+j*31)%20
      return stroke(i%4===0?'#ffd47d':'#65a4fe',4-j*.42,`M${x+dx} ${base+6+r(j*h*.017)}h${56-j*10}`)
    })
  })
  return haze+blocks+water
}

function night(series,frame,first){
  const {height,portrait,edge}=frame
  const headY=portrait?142:76
  const base=r(edge*.897)
  const sparse=edge>1060
  const radius=Math.min(first?202:234,r(edge*(first ? .165:.23)))
  const moonX=first?844:706,moonY=r(edge*(first ? .388:.418))
  const amount=first?mainNumber(first,portrait?322:317,edge*(sparse ? .382:.4),portrait?540:535,
    Math.min(168,edge*.164),'#fff7c0','#f5fbff',portrait?47:35):''
  const dust=repeat(90,i=>{
    const x=(i*947+93)%1056+12
    const y=r(headY+(edge-headY)*((i*307)%740)/1000)+26
    if(Math.hypot(x-moonX,y-moonY)<radius+20||first&&x<650&&y<edge*.6)return ''
    return i%7===0?spark(x,y,7+i%15,i%2?'#ffcc7b':'#98d4ff'):
      dot(x,y,i%3+1,i%3===0?'#ffc270':'#e5f3ff')
  })
  const airplaneX=(first?795:485)+frame.wave*36
  const airplaneY=moonY+radius*(first?.53:.15)-frame.wave*22
  const orbit=stroke('#c3e3ff',4,`M-10 ${edge*.65}C191 ${edge*.47} 487 ${edge*.89} ${airplaneX} ${airplaneY}`,'stroke-dasharray="11 19"')
  const swoosh=`<g opacity=".40">${repeat(5,i=>stroke(i%2?'#5effd1':'#4cf2ff',20+i*9,
    `M-82 ${r(edge*(.82-i*.036))}Q288 ${r(edge*(.27+i*.05))} 634 ${r(edge*(.62-i*.015))}T1114 ${r(edge*(.264+i*.03))}`,'opacity=".24"'))}</g>`
  return `<defs>
    ${gradient('sky','#070f42','#1c236d')}${gradient('water','#1b2990','#131953')}
    <radialGradient id="twilight" cx=".62" cy="1" r=".89">
      <stop stop-color="#ff854d"/><stop offset=".23" stop-color="#fc7497"/>
      <stop offset=".48" stop-color="#8f55ec"/><stop offset=".79" stop-color="#3437b6"/><stop offset="1" stop-color="#1636a4" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="moonlight"><stop stop-color="#fff5c3" stop-opacity=".54"/><stop offset="1" stop-color="#ffdc84" stop-opacity="0"/></radialGradient>
    ${gradient('moon','#fffade','#ffcd57')}
  </defs>
    ${rect(0,0,1080,height,'url(#sky)')}${rect(0,0,1080,base,'url(#twilight)')}
    ${swoosh}${dust}
    ${dot(moonX,moonY,radius*1.6,'url(#moonlight)')}${dot(moonX,moonY,radius,'url(#moon)')}
    ${cloud(moonX+radius*.24,moonY-radius*.13,radius/171,'#fff6dc')}
    ${orbit}${paperPlane(airplaneX,airplaneY,radius*1.68,-7)}
    ${skyline(stampShape(series),base,edge)}
    ${text(540,headY,portrait?94:67,700,'#fff',title,-3)}
    ${spark(68,headY-29,23,'#ffd678')}${spark(1012,headY-29,23,'#aacfff')}
    ${amount}`
}

// Маленькие иллюстрации для предметных подписей на почтовой карточке.
function pictogram(key,x,y,size){
  const orange='#ff510d',ink='#222021',red='#fa350f',yellow='#ffbe11',white='#fff'
  const art={
    received:rect(-25,-17,50,35,orange,7)+stroke(white,4,'M-21-12 0 4 21-12'),
    sent:path(orange,'M-27-5 25-20 8 22-4 4Z')+path(ink,'M-4 4 25-20-4 18Z'),
    activeDays:rect(-22,-19,44,40,orange,7)+rect(-22,-19,44,13,red,5)+dot(8,7,6,white),
    mailPeak:path(red,'M0-26 8-8 28-6 13 7 17 26 0 16-17 26-13 7-28-6-8-8Z'),
    cities:path(red,'M0 25Q-22 4-22-6a22 22 0 0 1 44 0Q22 4 0 25Z')+dot(0,-6,9,white),
    routes:path(orange,'M-25 9-9-1-11-24-4-27 4-6 21-14Q31-12 25-6L7 6 6 24 0 28-5 10-17 16-21 22-28 21Z'),
    nights:path(ink,'M10-25A26 26 0 1 0 26 8A23 23 0 0 1 10-25Z')+spark(13,-9,10,yellow),
    rides:rect(-27,-5,54,22,yellow,7)+path(yellow,'M-24-4-14-20H12L23-4Z')+path(ink,'M-15-6-10-15H8L15-6Z')+dot(-16,15,7,ink)+dot(16,15,7,ink),
    hours:dot(0,0,23,orange)+stroke(white,5,'M0-13V1L11 7'),
    distance:path(ink,'M-28 20-9-21H9L28 20Z')+stroke(white,4,'M0-13V-5M0 5V15'),
    tickets:path(red,'M-26-16H26V-4a5 5 0 0 0 0 10V18H-26V6a5 5 0 0 0 0-10Z')+stroke(white,3,'M9-12v5m0 7v2m0 7v5'),
    genres:path(orange,'M-5-17 23-22V7h-5V-9L0-6V14h-5Z')+dot(-10,14,9,orange)+dot(14,7,9,orange),
    orders:path(yellow,'M-21-12H21L25 22H-25Z')+stroke(red,5,'M-10-7V-14Q-10-24 0-24Q10-24 10-14V-7'),
    cityRides:dot(-15,-12,14,orange)+dot(-15,-12,5,white)+stroke(ink,7,'M-6-3 19 22M16 19l7-7M6 9l5-5'),
  }
  return pose(x,y,size/54,key==='tickets'?-13:0,art[key])
}

function statistics(rows,frame){
  const {variant,top,pitch,columns,portrait}=frame
  const night=variant===2,ticket=variant===1
  const primary=night?'#fff':ticket?'#a82b16':'#181716'
  const secondary=night?'#d8e6ff':ticket?'#672614':'#424041'
  const width=ticket?918:1004
  let cursor=1
  return columns.map((count,i)=>{
    const y=top+pitch*(i+.5)
    const w=width/count
    const base=portrait?88:56
    const noteHeight=portrait?43:32
    const hasTaxi=count===3&&rows[cursor].key==='rides'&&rows[cursor+2].key==='distance'
    const rule=ticket&&i?stroke('#d49c70',2,`M94 ${top+pitch*i}h892`,'stroke-dasharray="4 12"'):''
    return rule+repeat(count,j=>{
      const row=rows[cursor++]
      const x=r(540+w*(j-(count-1)/2))
      let label=ticket?ticketHeaders[row.key]:row.label
      if(hasTaxi&&j)label=ticket?(j===1?'Часы':'Километры'):(j===1?row.label.replace('в такси','в пути'):'км')
      const caption=fit(label,w-22,noteHeight)
      const iconWidth=night||ticket?0:portrait?69:45
      const size=numeric(row.value,w-iconWidth-24,r(Math.min(base*(count===1?1.35:1),pitch*.45)))
      const gap=portrait?(count===1?42:31):(count===1?30:21)
      const visualTop=y-(size*.72+gap+caption*.8)*.5
      const baseline=r(visualTop+size*.72+(ticket?caption*.8+gap:0))
      const labelY=ticket?r(visualTop+caption*.74):r(baseline+gap+caption*.75)
      const numberWidth=Array.from(row.value).reduce((a,c)=>a+(/\s/.test(c) ? .31 : .58),0)*size
      const px=x-(numberWidth+iconWidth)/2+iconWidth*.38
      const icon=variant===0?pictogram(row.key,r(px),r(baseline-size*.36),iconWidth*.77):''
      return `<g data-stat="${row.key}">${icon}
        ${text(x+iconWidth*.5,baseline,size,700,primary,row.value,-.026*size)}
        ${text(x,labelY,caption,500,secondary,label,-.24)}</g>`
    })
  }).join('')
}

function footer(frame){
  const {height,portrait,variant}=frame
  const color=['#474445','#7f301d','#dae9ff','#cff4ff','#fff','#fff5dc','#ffdfbf'][variant]
  const y=height-(portrait?88:62)-(variant===1?(portrait?24:13):0)
  const pad=variant===1?87:58
  const size=portrait?68:52
  const icon=pose(pad,y-size/2,size/48,0,mailSign)
  const x=pad+size+18
  return icon+text(x,y+(portrait?12:10),portrait?34:27,700,color,'Разбор почты'+(frame.year?' · '+frame.year:''),-.35,'start')+
    text(1080-pad,y+10,portrait?29:25,400,color,projectLabel,0,'end')
}

const stories=[
  {label:'Письма',keys:['received','sent','activeDays','rhythm']},{label:'Билет'},{label:'Ночь'},
  {label:'Путешествия',title:'Год в пути',keys:['cities','routes','nights'],paper:'#071d50',ink:'#f7feff'},
  {label:'Покупки',title:'Покупки года',keys:['orders','shops'],paper:'#2045dc',ink:'#fff'},
  {label:'По городу',title:'По городу',keys:['hours','rides','distance','rideDays','ridePeak','cityRides'],paper:'#ff9864',ink:'#281331'},
  {label:'Афиша',title:'Год в билетах',keys:['tickets','genres'],paper:'#670c28',ink:'#fff0cc'},
]
export function designsFor(data){
  const keys=choices(data).map(o=>o.key)
  return [0,3,4,5,6,1,2].flatMap(i=>{
    const {label,keys:scope}=stories[i]
    return !scope||scope.some(k=>keys.includes(k))?[{i,label}]:[]
  })
}

export function selectionFor(data,design){
  const scope=stories[design]?.keys
  const all=choices(data)
  if(design===4&&data.everyday?.shops?.length)
    all.push({key:'shops',value:data.everyday.shops.length,label:'Магазинов с заказами'})
  if(data.mail?.series?.some(m=>valid(m.received)))all.push({key:'rhythm',label:'График входящих по месяцам'})
  if(!scope)return all
  const options=all.filter(o=>scope.includes(o.key))
  if(design===5&&data.everyday?.all?.length){
    const {all:rides,days,ridePeak}=data.everyday
    // Заменяем пропуски фактами по датам писем. Выбор пользователя
    // применяется позже, чтобы снятые галочки не открывали другие данные.
    let slots=3-options.filter(o=>o.key!=='cityRides').length
    for(const [key,label,value] of [['rideDays','Дней с поездками на такси',days],['ridePeak','Максимум поездок на такси за день',ridePeak]]){
      if(slots&&valid(value)&&value>1&&value<rides.length){
        options.push({key,label,value})
        slots--
      }
    }
  }
  for(const item of options){
    if(design===3&&item.key==='routes')item.label='Поездок по билетам и броням'
    const kind=refinement(data,item.key,item.value)
    if(!kind)continue
    item.kind=kind
    item.label={...dailyLabels,
      bike:'Велопоездок',car:'Поездок на каршеринге',scooter:'Поездок на самокате'}[kind]
  }
  return options.concat(detailOptions(data,design))
}

// Два сборных сюжета оставляют место для своего набора любых показателей.
function defaults(source,index){
  if(index!==1&&index!==2||source.length<=5)return null
  const keys=source.map(o=>o.key)
  const order=index===1?['cities','routes','tickets','orders','nights']:['received','rides','cityRides','tickets','sent']
  const main=[...new Set([...order,...keys])].filter(k=>k!=='rhythm'&&keys.includes(k)).slice(0,4)
  return keys.includes('rhythm')?[...main,'rhythm']:main
}

export function selectedFacts(data,state,index){
  const source=selectionFor(data,index)
  const selected=state.themes?.[index]??(index<3?state.selected:null)??defaults(source,index)
  const allowed=source.filter(o=>!selected||selected.includes(o.key))
  const facts=publicFacts(data,allowed.map(o=>o.key))
  if(cardYear(data))facts.year=data.year
  for(const item of allowed){
    if(['shops','rideDays','ridePeak'].includes(item.key))facts.stats[item.key]=item.value
    if(item.detail||item.kind)(facts.extra??={})[item.key]=item.detail||item.kind
  }
  return {source,allowed,facts}
}

// В макеты попадают только готовые подписи из словарей и проверенные числа.
const line=(x,y,s,width,max,color,weight=600,anchor='middle')=>
  text(x,y,fit(s,width,max),weight,color,s,-.7,anchor)
const numberText=n=>n.toLocaleString('ru-RU')
function rankedRows(rows,dict){
  if(!Array.isArray(rows))return []
  return rows.filter(v=>Number.isSafeInteger(v?.id)&&dict[v.id]&&valid(v.count))
    .slice(0,3).map(v=>({label:dict[v.id],count:v.count}))
}

// Лента с отрывным краем — только статистика, без реквизитов и номеров заказов.
function receipt(rows,center,portrait){
  const pitch=portrait?117:85
  const height=rows.length*pitch+(portrait?67:44)
  const y=r(center-height/2)
  const paper=path('#fff',`M83 ${y}h914q18 0 18 18v${height-18}${repeat(25,()=> 'l-19 -13 -19 13')}V${y+18}Q65 ${y} 83 ${y}Z`)
  return paper+rows.map(({label,count},i)=>{
    const cy=y+(i+.5)*pitch+(portrait?28:17),side=portrait?85:63
    const mark=logo(label).replace('<svg ',`<svg x="112" y="${cy-side/2}" width="${side}" height="${side}" `)
    const value=numberText(count)
    const gap=portrait?27:20
    const yText=cy+(portrait?19:15)
    return mark+line(112+side+gap,yText,label,505,portrait?54:43,'#12235b',600,'start')+
      text(962,yText,numeric(value,217,portrait?59:48),700,'#142d93',value,-.6,'end')+
      (i?stroke('#dfe6fe',3,`M112 ${cy-pitch/2}H962`,'stroke-dasharray="6 12"'):'')
  }).join('')
}

function shopping(frame,rows,extra,scene){
  const {portrait}=frame
  const brands=rankedRows(extra.brands,stores)
  const peak=phrase('orderPeak',extra.orderPeak)
  const dense=brands.length>0
  const art=portrait?pose(540,dense?504:604,dense?.78:.97,0,scene):
    pose(rows.length?287:540,392,.51,0,scene)
  const a=rows[0],b=rows[1]
  const x=portrait?540:776
  const y=portrait?(dense?988:1290):370
  let summary=''
  if(a){
    const value=a.value+' '+a.label
    const lead=portrait?line(x,y,value,945,dense?133:156,'#fff',700):
      mainNumber(a,x,y,480,172,'#fff','#fff',47)
    summary=portrait?'<g data-stat="'+a.key+'">'+lead+'</g>':lead
  }
  if(b){
    const shops=b.value+' '+b.label
    summary+='<g data-stat="shops">'+line(x,portrait?y+111:550,shops,portrait?880:464,portrait?62:42,'#e1efff')+'</g>'
  }
  const center=portrait?(peak?1363:1430):(peak?745:793)
  const list=dense?'<g data-detail="brands">'+receipt(brands,center,portrait)+'</g>':''
  const note=peak?'<g data-detail="orderPeak">'+
    line(540,portrait?(dense?1690:1580):(dense?950:806),peak,950,portrait?54:43,'#fff6b8',700)+'</g>':''
  return art+summary+list+note
}

function programme(rows,portrait){
  const pitch=portrait?100:75
  const base=(portrait?1494:796)-(rows.length-1)*pitch/2
  const peak=Math.max(...rows.map(o=>o.count))
  const width=196
  return rows.map(({label,count},i)=>{
    const cy=base+i*pitch,value=numberText(count)
    const y=cy+(portrait?18:14)
    const color=i===0?'#ffcd79':'#ff8687'
    const size=portrait?48:41
    return line(96,y,label,520,size,'#ffeadd',600,'start')+
      rect(652,cy-12,width,24,'#9b3346',12)+rect(652,cy-12,Math.max(4,r(width*count/peak)),24,color,12)+
      text(981,y,numeric(value,109,size+9),700,'#fff0cc',value,-.8,'end')
  }).join('')
}

function transport(extra,portrait){
  const parts=['flights','trains'].map(k=>[k,phrase(k,extra[k])]).filter(([,s])=>s)
  return parts.map(([key,s],i)=>{
    const x=parts.length===1?540:i?745:257
    const width=parts.length===1?880:i?541:346
    const y=portrait?1673:940
    const size=portrait?49:41
    return '<g data-detail="'+key+'">'+line(x,y,s,width,size,'#78efdc')+'</g>'
  }).join('')+(parts.length===2?dot(463,portrait?1658:927,7,'#78efdc'):'')
}

function poster(facts,portrait,variant,t){
  const {title,keys,paper,ink}=stories[variant]
  const extra=facts.extra||{}
  const rows=keys.filter(k=>valid(facts.stats?.[k])).map(key=>{
    const mode=key==='cityRides'&&['bike','car','scooter'].includes(extra.cityRides)?extra.cityRides:key
    const label=caption(variant===3&&key==='routes'?'journeys':mode,facts.stats[key])
    return {key,label,value:numberText(facts.stats[key])}
  })
  if(variant===3&&valid(extra.routeKm))
    rows.unshift({key:'routeKm',label:'по прямой между городами',value:numberText(extra.routeKm)+' км'})
  const [first,...rest]=rows
  const height=portrait?1920:1080
  const city=variant===5,concert=variant===6
  const frame={height,portrait,variant,year:cardYear(facts)}
  const head=text(540,portrait?151:123,portrait?102:91,700,ink,title,-3)
  const night=rankedRows(extra.programme,playbill)
  const leg=variant===3?transport(extra,portrait):''
  const scene=[orbit,parcels,bridge,stageLights][variant-3](t,rows.some(v=>v.key!=='cityRides')||!!extra.band||!!extra.typical)
  const lead=(x,y,w,fs)=>mainNumber(first,x,y,w,fs,ink,ink,portrait?58:42)
  let body
  if(variant===4){
    body=head+shopping(frame,rows,extra,scene)
  }else if(concert&&night.length){
    const duo=rest.length>0
    const rowY=portrait?413:356
    const stats=rows.map((row,i)=>mainNumber(row,portrait?(duo?311+i*460:540):277,
      portrait?rowY:rowY+225*i,duo?423:476,portrait?197:142,ink,ink,portrait?52:42)).join('')
    const art=portrait?pose(540,915,.91,0,scene):pose(rows.length?779:540,394,.535,0,scene)
    body=head+art+stats+'<g data-detail="programme">'+programme(night,portrait)+'</g>'
  }else{
    const notes=city?['band','typical'].map(k=>[k,phrase(k,extra[k])]).filter(([,s])=>s):[]
    let y=portrait?(leg?1451:1550):(leg?739:815)
    if(city){
      const cy=portrait?(notes.length?910:1012):(notes.length?439:501)
      const scale=portrait?(notes.length?1.06:1.18):(notes.length ? .72 : .82)
      const ground=cy+241*scale
      body=rect(0,ground,1080,height-ground,'#211333')+pose(540,cy,scale,0,scene)+
        text(65,portrait?152:106,portrait?100:75,700,ink,title,-4,'start')+
        (portrait?lead(540,373,934,206):lead(778,138,466,123))
      y=portrait?(notes.length?1380:1567):(notes.length?763:853)
      body+=notes.map(([key,s],i)=>{
        const ny=(portrait?1629:926)+(i-(notes.length-1)/2)*(portrait?72:55)
        return '<g data-detail="'+key+'">'+line(540,ny,s,943,portrait?55:42,i?'#ffebd4':'#ffd75e')+'</g>'
      }).join('')
    }else if(portrait){
      body=head+pose(540,leg?898:rest.length?953:1070,leg ? .94 : rest.length?1.02:1.13,0,scene)+lead(540,404,919,223)
    }else{
      body=head+lead(270,457,459,181)+pose(first?797:540,449,first ? .555 : .65,0,scene)
    }
    const w=(concert?899:966)/Math.max(1,rest.length)
    body+=rest.map((row,j)=>mainNumber(row,540+(j-(rest.length-1)/2)*w,y,w-18,portrait?112:81,
      concert?'#ffd18c':'#fff',concert?'#ffebd4':'#fff',portrait?48:38)).join('')+leg
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="${height}" viewBox="0 0 1080 ${height}">
    ${rect(0,0,1080,height,paper)}
    <g font-family="Helvetica Neue,Arial,DejaVu Sans,sans-serif">${body}${concert?joinLights(portrait?38:29,height):''}
    ${footer(frame)}</g></svg>`
}

function joinLights(step,height){
  return repeat(Math.floor((height-164)/step),i=>[28,1052].map(x=>
    dot(x,48+i*step,8,'#9b2d42')+dot(x,48+i*step,4.6,'#ffe6aa')).join(''))
}

export function postcard(facts,portrait=false,design=0,phase=0){
  const t=Number.isFinite(phase)?phase%1:0
  if(Number.isInteger(design)&&design>=3&&stories[design]?.keys)return poster(facts,portrait,design,t)
  const variant=[1,2].includes(design)?design:0
  const rows=options.filter(([key])=>valid(facts.stats?.[key])).map(([key])=>({
    key,label:caption(key,facts.stats[key]),value:facts.stats[key].toLocaleString('ru-RU'),
  }))
  let headline=''
  const extra=facts.extra||{}
  if(!variant){
    const active=rows.findIndex(o=>o.key==='activeDays')
    if(active>=0&&['everyDay','year'].includes(extra.activeDays)){
      headline=dailyLabels[extra.activeDays]
      rows.splice(active,1)
    }
    if(valid(extra.mailPeak)&&rows.length<options.length)
      rows.push({key:'mailPeak',label:caption('mailPeak',extra.mailPeak),value:extra.mailPeak.toLocaleString('ru-RU')})
  }
  const frame=frameFor(rows.length,portrait,variant)
  frame.year=cardYear(facts)
  if(headline)frame.edge-=portrait?132:94
  const daily=headline?'<g data-stat="activeDays">'+text(540,frame.edge+(portrait?111:80),
    fit(headline,990,portrait?58:45),700,'#181716',headline,-1.2)+'</g>':''
  frame.wave=Math.sin(t*Math.PI*2)
  const graphic=[stamp,ticket,night][variant](monthly(facts.series),frame,rows[0])
  return `<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="${frame.height}" viewBox="0 0 1080 ${frame.height}">
    <g font-family="Helvetica Neue,Arial,DejaVu Sans,sans-serif">
      ${graphic}${daily}${statistics(rows,frame)}${footer(frame)}
    </g></svg>`
}

// WebKit при повторном растрировании градиента иногда округляет цвета по-разному.
// Храним один PNG на элемент превью. При смене данных или формата создаётся новый img.
const printFrames=new WeakMap()
export function pictureURL(img){
  if(!img.complete||!img.naturalWidth||!img.isConnected)throw new Error()
  const saved=printFrames.get(img)
  if(saved&&saved.src===img.src)return saved.png
  const canvas=document.createElement('canvas')
  canvas.width=img.naturalWidth
  canvas.height=img.naturalHeight
  const ctx=canvas.getContext('2d')
  ctx.drawImage(img,0,0)
  const png=canvas.toDataURL('image/png')
  if(!png.startsWith('data:image/png;base64,'))throw new Error()
  printFrames.set(img,{src:img.src,png})
  return png
}
