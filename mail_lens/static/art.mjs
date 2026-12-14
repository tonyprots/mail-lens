// Рисунок марки зависит только от соотношения месячных объёмов.
// Все координаты берём из шаблона и ограниченных чисел.
const times=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join('')
const flare=(x,y,r,fill)=>`<path transform="translate(${x} ${y}) scale(${r/20})" fill="${fill}" d="M0-22Q3-3 21 0Q3 3 0 22Q-3 3-21 0Q-3-3 0-22Z"/>`
const gradient=(id,a,b)=>`<linearGradient id="${id}" x2=".28" y2="1"><stop stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient>`

export function stampShape(series){
  const values=Array.from({length:12},(_,i)=>Number.isSafeInteger(series?.[i])&&series[i]>0?series[i]:0)
  const max=Math.max(1,...values)
  return values.map(v=>Math.round(v/max*68))
}

// Знак Почты без фоновой плашки. В PNG он попадает теми же контурами, что в превью.
export const mailSign='<rect x="0" y="6" width="48" height="36" rx="8" fill="#ffcc4d"/><path d="M1 10Q3 6 8 6h32q5 0 7 4 2 4-2 7L27 32q-3 2-6 0L3 17q-4-3-2-7Z" fill="#ff6210"/>'

// Цифры на марке сохраняют форму и наклон в PNG независимо от шрифтов устройства.
const two='M2 14C2 -3 29 -5 29 12Q29 19 18 27L2 41H30'
const postmark=`<g fill="none" stroke="#fff" stroke-width="9.5" transform="translate(52 32)">
  <path d="${two}"/><rect x="43" y="0" width="28" height="42" rx="14"/>
  <path transform="translate(81)" d="${two}"/>
  <path d="M151 10C144 -9 121 0 123 26C126 45 150 47 151 29C152 12 129 12 123 25"/>
</g>`

// На иллюстрации только тот вид проката, который действительно встречается в письмах.
export function cityArt(mode){
  const wheel=(cx,cy,r)=>`<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="#1b2453" stroke-width="12"/>
    <circle cx="${cx}" cy="${cy}" r="6" fill="#1b2453"/>`
  const vehicle=mode==='rental'?`<g transform="rotate(-27 250 120)" fill="#2558d7">
    <path d="M206 95H386V147H364V170H331V147H299V169H269V147H206Z"/>
    <circle cx="185" cy="120" r="73"/><circle cx="165" cy="120" r="28" fill="#fff8d6"/>
    <rect x="260" y="106" width="104" height="10" rx="5" fill="#fff8d6"/></g>`:
    mode==='bike'?`${[139,370].map(x=>`<g transform="translate(${x} 153)">
      <circle r="60" fill="#ffefbe" fill-opacity=".72"/>
      ${times(20,i=>`<path d="M0 0 0 60" transform="rotate(${i*18})" stroke="#876967" stroke-width="1.45"/>`)}
      <circle r="60" fill="none" stroke="#1b1736" stroke-width="11"/><circle r="54" fill="none" stroke="white" stroke-width="2.5"/>
      <path d="M-65 -3a65 65 0 0 1 124-25" stroke="#343467" stroke-width="6" fill="none" stroke-linecap="round"/>
    </g>`).join('')}
    <g fill="none" stroke-linecap="round" stroke-linejoin="round">
      <path d="M139 153 212 66H341L242 153ZM370 153 324 25M242 153 201 36" stroke="#122669" stroke-width="13"/>
      <path d="M139 150 212 63H341L242 150ZM370 151 324 23M242 150 201 33" stroke="#2262f7" stroke-width="10"/>
      <path d="M213 61H333M241 144l-34-96" stroke="#8fd0ff" stroke-width="3"/>
      <path d="M241 149 337 64" stroke="#2158e7" stroke-width="22"/>
      <path d="M256 132 318 78" stroke="#87cafa" stroke-width="4"/>
      <path d="M324 22h40q26 0 9 23h-9M181 32h45" stroke="#221c44" stroke-width="13"/>
      <path d="M327 19h36M187 29h32" stroke="#554e7c" stroke-width="4"/>
      <path d="M139 161 242 168a15 15 0 0 0 0-30l-103 7a8 8 0 0 0 0 16Z" fill="#242353" stroke="#141432" stroke-width="3"/>
      <path d="M362 62h50l-5 20h-36Z" fill="#ff6332" stroke="#a42f26" stroke-width="3"/>
      <path d="M343 59h72" stroke="#232146" stroke-width="6"/>
      <circle cx="242" cy="153" r="13" fill="#ff6019"/>
      <path d="M242 153l12 24h10" stroke="#120f30" stroke-width="6"/>
    </g>
    <g fill="#ffbd17"><circle cx="139" cy="153" r="6"/><circle cx="370" cy="153" r="6"/></g>`:
    mode==='scooter'?`${wheel(171,190,20)}${wheel(347,190,20)}
    <path d="m171 190 44 6h93l31-44m8 38-34-159" stroke="#2455ce" stroke-width="13" fill="none"/>
    <path d="M310 34h36M139 171q21-24 47-8" stroke="#1b2453" stroke-width="12" stroke-linecap="round" fill="none"/>
    <path d="M321 67l12 52" stroke="#ff5c15" stroke-width="14"/>`:
    `<path d="M66 180l18-60 48-10 53-57h120l69 64 66 8 15 55Z" fill="#2656ce"/>
    <path d="M196 65h44v42h-84zm58 0h46l47 42h-93Z" fill="#fffdf3"/>
    <path d="M383 125h57l19 55h-76Z" fill="#ff5c15"/>
    <path d="M72 172h382" stroke="#1b2453" stroke-width="13" stroke-linecap="round"/>
    ${wheel(152,177,30)}${wheel(357,177,30)}<g fill="#eaf3ff"><circle cx="152" cy="177" r="18"/><circle cx="357" cy="177" r="18"/></g>`
  const roofs=times(13,i=>{
    const x=i*39+3,y=66+i*29%74
    return `<g transform="translate(${x} ${y})">
      <path d="M0 0L18 -16 37 0V130H0Z" fill="${['#f28344','#ffac53','#fff1bb','#f98852'][i%4]}"/>
      ${times(6,j=>`<path d="M${7+j%2*14} ${8+Math.floor(j/2)*17}h7v10h-7Z" fill="${i%4===2?'#fda147':'#ffe6a3'}"/>`)}</g>`
  })
  return `<svg class="wr-urban" viewBox="0 -50 510 316" aria-hidden="true">
    <defs>${gradient('wrSun','#ff4b1f','#ffac28')}
      <clipPath id="wrHills"><path d="M3 52Q244 -81 507 48V212H3Z"/></clipPath></defs>
    <circle cx="311" cy="84" r="126" fill="url(#wrSun)"/>
    <path d="M52 39h166q-11-16-30-10C157-5 122 1 114 21Q78 16 73 32Z" fill="#fffcdb"/>
    <path d="M321 5h142q-9-13-32-11-21-26-52-6-21 0-29 12Z" fill="#fffee6"/>
    <g clip-path="url(#wrHills)">${roofs}</g>
    <path d="M3 170Q67 115 148 179T324 186T507 157V216H3Z" fill="#ffd47a"/>
    <path d="M1 222H509" stroke="#feaa31" stroke-width="14" stroke-linecap="round"/>
    <ellipse cx="255" cy="224" rx="194" ry="7" fill="#da6722"/>
    <path d="M28 247h89m27 0h32m174 3h95" stroke="#fff9dc" stroke-width="7" stroke-linecap="round"/>
    ${vehicle}${flare(118,-13,15,'#fc5c25')}${flare(466,56,19,'#fff')}${flare(58,9,10,'#fff')}</svg>`
}

function printStamp(series,year){
  const heights=stampShape(series)
  const edge=`M0 0h4${times(16,()=> 'a4 4 0 0 0 8 0h8')}v4${times(13,()=> 'a4 4 0 0 0 0 8v8')}h-4${times(16,()=> 'a4 4 0 0 0-8 0h-8')}v-4${times(13,()=> 'a4 4 0 0 0 0-8v-8')}Z`
  return `<path d="${edge}" fill="#fff"/><rect x="14" y="14" width="232" height="184" rx="3" fill="#eb4826"/>
    <path d="M14 133Q96 100 149 131T246 125V198H14Z" fill="#ff9867"/>
    <circle cx="194" cy="112" r="31" fill="#fff2db"/>
    <path fill="#fff" d="M31 106h75q-2-9-13-8c-5-21-33-19-38-3q-21-2-24 11Z" opacity=".8"/>
    ${heights.some(Boolean)?times(12,i=>`<rect x="${25+i*17.65}" y="${183-heights[i]}" width="13.8" height="${heights[i]+3}" rx="4" fill="${i===heights.indexOf(68)?'#182850':'#2256dc'}"/>`):
      '<path d="M14 170L74 123L125 152L177 122L246 176V198H14Z" fill="#285de0"/><path d="M14 192L117 137L246 181V198H14Z" fill="#173ba6"/>'}
    ${year==='2026'?postmark:/^\d{4}$/.test(year)?`<text x="130" y="74" text-anchor="middle" font-family="Arial,sans-serif" font-weight="800" font-size="64" letter-spacing="2" fill="#fff">${year}</text>`:''}`
}

export function envelopeArt(series,prefix='post',year){
  const ink='#143780'
  const color=id=>`url(#${prefix}${id})`
  return `<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" class="wr-envelope" viewBox="0 0 620 510">
  <defs>
    ${gradient(prefix+'left','#ffb632','#f8760e')}
    ${gradient(prefix+'right','#ff921a','#ef5009')}
    ${gradient(prefix+'front','#ffdf62','#ffbc28')}
    ${gradient(prefix+'red','#ff6933','#f33314')}
    <filter id="${prefix}sd" x="-35%" y="-45%" width="180%" height="210%" color-interpolation-filters="sRGB">
      <feDropShadow dx="3" dy="13" stdDeviation="9" flood-color="#062262" flood-opacity=".21"/>
    </filter>
  </defs>
  <g fill="none" stroke="#4876ee" stroke-width="3.5" stroke-linecap="round" stroke-dasharray="6 10">
    <path d="M42 292C-8 191 103 181 94 225S3 185 144 99"/>
    <path d="M467 395C596 426 608 292 541 331Q487 367 576 233"/>
  </g>
  <g transform="rotate(-9 307 292)">
    <path fill="#ff700b" d="M116 221 291 96q17-13 34 0l175 125v216H116Z"/>
    <path fill="#ba4314" d="M116 223 288 125q18-10 38 0l174 98-192 142Z"/>
    <g class="wr-letter"><g transform="translate(141 90) rotate(-12 101 89)">
      <rect x="2" y="8" width="182" height="217" rx="17" fill="#7197eb"/>
      <rect width="182" height="217" rx="17" fill="#fcfdff"/>
      <path d="M22 30h87M22 48h122M22 66h82" stroke="#c1d9ff" stroke-width="9" stroke-linecap="round"/>
      <path d="M0 103h182v80H0z" fill="#b9ddff"/>
      <path d="M0 148q33-56 77-5t105 3v60H0" fill="#497df3"/>
    </g>
    <g transform="translate(251 47) rotate(19 130 106)" filter="${color('sd')}">${printStamp(series,year)}</g></g>
    <path d="M116 221 309 345 500 221v203q0 24-24 24H140q-24 0-24-24Z" fill="#f66b17"/>
    <path d="M116 221 313 345 127 442q-11-6-11-24Z" fill="${color('left')}"/>
    <path d="m500 221-197 124 186 97q11-6 11-24Z" fill="${color('right')}"/>
    <path d="M120 226 299 342M496 226 323 336" stroke="#ffeabe" fill="none" stroke-width="3" opacity=".7"/>
    <path d="M122 435 283 308q25-20 50 0l161 127q-6 13-27 13H146q-17 0-24-13Z" fill="${color('front')}"/>
    <path d="M124 435 288 307q20-15 40 0l164 128" fill="none" stroke="#fff1b7" stroke-width="3" stroke-linecap="round"/>
    <g transform="translate(298 347)" filter="${color('sd')}">
      <path fill="${color('red')}" d="M9 49Q4 54-2 49C-88-8-16-65 6-24 27-65 99-7 9 49Z"/>
      <path d="M-31-7q1-12 15-15" stroke="#ffd6bc" stroke-width="6" fill="none" stroke-linecap="round"/>
    </g>
  </g>
  <g transform="translate(51 66) rotate(9)" stroke-linejoin="round"><path fill="#4a80ff" d="M0 29 94 0 48 78 35 40Z"/><path fill="#1746cf" d="m35 40 2 38 18-21 39-57Z"/><path fill="#fff" d="m0 29 35 11L94 0Zm37 49 17-28 21 3Z"/><path fill="#90beff" d="M45 47 94 0 78 67Z"/></g>
  <g transform="translate(520 258) rotate(18)" stroke="${ink}" stroke-width="3" fill="none" opacity=".88">
    <circle r="50"/><circle r="41" stroke-dasharray="2 4"/><path d="M-66-12q-19-10-35 0t-35 0M-66 0q-19-10-35 0t-35 0M-66 12q-19-10-35 0t-35 0" stroke-linecap="round"/>
    <path d="M-21-13h42v27h-42zM-21-12 0 3l21-15" stroke-linejoin="round"/>
  </g>
  <g class="wr-sparks">
    ${flare(96,354,29,'#ff633b')}${flare(540,89,29,'#397bff')}${flare(581,148,15,'#ff6345')}${flare(205,46,16,'#fff')}${flare(483,458,22,'#fff')}
    <circle cx="61" cy="400" r="8" fill="#fff"/><circle cx="475" cy="54" r="6" fill="#ff6145"/>
    <path d="M98 450q15-24 40-12M539 188q-14-14-4-35M154 40l-9-20" fill="none" stroke="#ff704b" stroke-width="10" stroke-linecap="round"/>
  </g></svg>`
}
