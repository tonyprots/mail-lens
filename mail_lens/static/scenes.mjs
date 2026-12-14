// Сцены строятся только по фазе движения. Письма и суммы сюда не попадают.
const tau=2*Math.PI
const {cos,sin,round,abs}=Math
const n=x=>Math.round(x*10)/10
const join=(count,f)=>Array.from({length:count},(_,i)=>f(i)).join('')
const path=(d,fill)=>`<path d="${d}" fill="${fill}"/>`
const line=(d,color,size,more='')=>`<path d="${d}" fill="none" stroke="${color}" stroke-width="${size}" stroke-linecap="round" ${more}/>`
const pose=(x,y,k,a,body)=>`<g transform="translate(${n(x)} ${n(y)}) rotate(${n(a)}) scale(${k})">${body}</g>`
const circle=(x,y,r,fill)=>`<circle cx="${n(x)}" cy="${n(y)}" r="${n(r)}" fill="${fill}"/>`
const oval=(x,y,rx,ry,fill)=>`<ellipse cx="${n(x)}" cy="${n(y)}" rx="${rx}" ry="${ry}" fill="${fill}"/>`
const flare=(x,y,r,color)=>pose(x,y,r,0,path('M-1 0Q0-.055 0-1Q.052-.04 1 0Q.06.06 0 1Q-.06.05-1 0',color))
const polygon=(points,color)=>path('M'+points.map(pt=>pt.map(n).join(' ')).join('L')+'Z',color)
const stops=colors=>colors.map((c,i)=>`<stop offset="${i/(colors.length-1)}" stop-color="${c}"/>`).join('')
const wash=(id,...colors)=>`<linearGradient id="${id}" x2=".3" y2="1">${stops(colors)}</linearGradient>`
const light=(id,x,y,...colors)=>`<radialGradient id="${id}" cx="${x}" cy="${y}" r=".82">${stops(colors)}</radialGradient>`

// Поворот и проекция граней, скотча и этикетки в одной системе координат.
// Видимые поверхности примыкают к общему ребру. Блик зависит от положения грани.
function parcel(x,y,w,h,depth,a,b,tones,tape,mark){
  const px=(i,j,k)=>{
    const u=(i-.5)*w,v=(j-.5)*h,z=(k-.5)*depth
    const front=z*cos(a)-u*sin(a)
    return [u*cos(a)+z*sin(a),v*cos(b)+front*sin(b)]
  }
  const face=(f,u,v,W,H,c)=>polygon([f(u,v),f(u+W,v),f(u+W,v+H),f(u,v+H)],c)
  const lid=(u,v)=>px(u,0,v),side=(u,v)=>px(0,v,u),front=(u,v)=>px(u,v,1)
  const [cap,left,main,edge]=tones
  let body=face(side,0,0,1,1,left)+face(front,0,0,1,1,main)+face(lid,0,0,1,1,cap)
  body+=face(lid,0,.49,1,.012,edge)+face(lid,.37,0,.22,1,tape[0])+face(front,.37,0,.22,.21,tape[1])
  body+=face(lid,.38,0,.018,1,'#ffffff77')+face(lid,.572,0,.011,1,'#ffffff77')
  body+=face(side,.17,.22,.43,.45,'#fff6dd')+face(side,.21,.27,.25,.034,edge)+face(side,.21,.34,.19,.021,edge)
  body+=join(14,i=>face(side,.209+i*.025,.47,i%3===0?.023:.012,.14,edge))
  body+=face(front,.08,.37,.45,.41,'#fffdf5')
  if(mark){
    body+=face(front,.129,.45,.33,.24,'#ffb517')
    body+=polygon([front(.129,.45),front(.46,.45),front(.293,.602)],'#ff4d00')
  }else{
    body+=join(10,i=>face(front,.127+i*.035,.45,i%4?.012:.029,.19,'#162653'))
    body+=face(front,.127,.68,.21,.026,'#162653')
  }
  body+=join(2,i=>{
    const u=.705+.131*i
    return face(front,u,.632,.039,.159,edge)+polygon([front(u-.039,.655),front(u+.08,.655),front(u+.02,.546)],edge)
  })+face(front,.64,.817,.285,.027,edge)
  const p=px(.48,1,1)
  return oval(x,y+p[1]+24,w*.54,19,'#0b22654a')+pose(x,y,1,0,body)
}

export function parcels(t){
  const a=sin(t*tau),b=cos(t*tau)
  const red=['#ffad72','#d13215','#ff5725','#992217'],gold=['#fff1a0','#ec8600','#ffbe09','#a43707']
  const ice=['#fff','#89b7ff','#d0ebff','#183891']
  const ribbon=['#fffbea','#ffe6ab'],blue=['#769fff','#1951e4']
  return `<defs>${wash('packSky','#0984ff','#153ec9','#192fb3')}</defs>`+
    circle(0,0,382,'url(#packSky)')+oval(0,317,416,46,'#102e98')+
    pose(0,16,1,-17,line('M-484-52Q-502-213 0-213T484-52','#94cbff',4))+
    parcel(170,-164+16*b,332,236,230,.65-.23*a,.35+.1*b,red,ribbon,true)+
    parcel(-194,-54+21*a,286,225,222,.46+.24*b,.46-.09*a,ice,blue,false)+
    parcel(55,139-9*b,410,242,276,.48+.21*a,.44+.06*b,gold,['#ff7840','#ff4611'],true)+
    flare(-372,-300,46+8*a,'#fff')+flare(-319,-350,18,'#ffbe11')+flare(410,111,41-7*a,'#ffe378')+
    flare(-350,231,28,'#fff')+flare(406,-208,15,'#fff')
}

// Матовый глобус, условный рисунок суши без политических границ.
// Координаты не являются местами поездок владельца.
const coast=[
  [[-17,16],[-6,34],[12,37],[17,30],[31,31],[36,19],[45,10],[52,11],[48,4],[42,-4],[40,-17],[34,-25],[28,-34],[18,-34],[12,-18],[13,-7],[7,4],[-6,4]],
  [[-10,36],[-11,43],[2,44],[-5,48],[9,54],[18,57],[5,60],[15,69],[29,71],[41,66],[60,70],[89,76],[106,73],[120,66],[148,69],[165,65],[164,52],[142,58],[139,47],[120,38],[122,25],[108,17],[106,8],[100,8],[98,20],[88,23],[79,7],[66,24],[57,27],[45,34],[34,41],[30,46],[23,40],[19,43],[16,38],[11,44],[7,43],[1,38]],
  [[35,29],[48,28],[56,20],[45,13]],
  [[46,-13],[50,-15],[47,-25],[44,-22]],
  [[-6,50],[-6,58],[-3,59],[1,52]],
  [[-54,60],[-62,74],[-44,82],[-21,79],[-22,69]],
  [[-81,9],[-64,12],[-51,4],[-35,-6],[-46,-24],[-58,-38],[-66,-54],[-76,-34]],
  [[-115,65],[-75,70],[-54,52],[-68,44],[-80,34],[-82,26],[-99,20]],
]
export function orbit(t){
  const a=tau*t,lambda=.5+.61*sin(a),tilt=.28+.058*cos(a),R=348
  const sphere=(lon,lat)=>{
    const u=lon*tau/360-lambda,v=lat*tau/360,z=cos(v)*cos(u)
    return [n(R*cos(v)*sin(u)),n(R*(z*sin(tilt)-sin(v)*cos(tilt))),z*cos(tilt)+sin(v)*sin(tilt)]
  }
  const route=points=>{
    let d='',down=false
    for(const [x,y,z] of points){
      if(z>=0)d+=(down?'L':'M')+x+' '+y
      down=z>=0
    }
    return d
  }
  const grid=join(8,i=>line(route(Array.from({length:61},(_,k)=>sphere(k*6,20*i-70))),'#c4faff59',1.8))+
    join(12,i=>line(route(Array.from({length:41},(_,k)=>sphere(30*i,k*4.5-90))),'#e3ffff60',1.8))
  const land=coast.map(ring=>{
    // Полигоны пересекают горизонт. Отводим скрытые вершины точно на край сферы.
    const vertices=ring.flatMap(([x,y],j)=>{
      const [x2,y2]=ring[(j+1)%ring.length]
      return Array.from({length:5},(_,k)=>sphere(x+(x2-x)*k/5,y+(y2-y)*k/5))
    })
    if(vertices.every(p=>p[2]<0))return ''
    return polygon(vertices.map(([x,y,z])=>z<0?[R*x/Math.hypot(x,y),R*y/Math.hypot(x,y)]:[x,y]),'url(#land)')
  }).join('')
  const u=1.07-.38*sin(a)
  const plane=pose(463*cos(u),173*sin(u),1.03,-48+18*sin(a),
    path('M-122-28 116-89 21 112-20 19Z','#fff')+path('M-20 19 116-89-6 87Z','#aacfff')+
    path('M-6 87 30 55-2 32Z','#143766')+path('M-2 32 116-89 21 112Z','#fff1a7'))
  const stars=join(44,i=>{
    const x=(i*127+13)%970-485,y=(i*313+3)%838-419
    if(Math.hypot(x,y)<391)return ''
    return i%7===0?flare(x,y,16+3*sin(a+i),'#fff9d8'):circle(x,y,2+i%4,'#bde3fc')
  })
  return `<defs>${light('sea',.31+.075*sin(a),.19,'#64e0ff','#3197ff','#154ae8','#081457')}${light('land',.29,.21,'#e1fff6','#72e9d8','#13babe','#0878a1')}</defs>`+
    stars+flare(326,-292,34,'#fff09c')+flare(-390,209,38,'#fff')+
    pose(0,0,1,-29,line('M-463 0A463 173 0 0 1 463 0','#9ac1ff',6))+
    pose(0,0,1,-13,circle(0,0,R+5,'#76daff')+circle(0,0,R,'url(#sea)')+land+grid)+
    pose(0,0,1,-29,line('M-463 0A463 173 0 0 0 463 0','#fff7cc',7,'stroke-dasharray="14 23"')+plane)
}

// Несколько планов в движении. Горизонт и транспорт встречаются на полотне моста.
export function bridge(t,taxi){
  const a=t*tau
  const block=(i,near)=>{
    const height=58+((i*137+(near?0:64))%218)
    const x=-650+i*83-(near?106:43)*sin(a)
    const y=near?187:108
    return `<g transform="translate(${n(x)} ${y-height})">${path(`M0 0h86v${height}H0Z`,near?'#632553':'#ed7660')}
      ${join(3,j=>join(Math.floor(height/31),k=>(i*3+j+k)%5<2?'':path(`M${12+j*23} ${13+30*k}h12v10h-12Z`,near?'#ffa444':'#ffb569')))}</g>`
  }
  const arch=x=>pose(x,38,1,0,line('M-244 109Q-111 109 0-154Q115 109 244 109','#321932',13)+
    join(11,i=>{
      const x=(i-5)*34
      return line(`M${x} ${-140+abs(x)*1.17}V190`,'#341632',4)
    })+path('M-18 190V-194H18V190Z','#321932')+path('M-8 190V-173H8V190Z','#f98951'))
  const rail=join(8,i=>path(`M${-694+i*170+107*cos(a)} 286h94v9h-94Z`,'#ffb853'))
  const cab=path('M-188 16L-177-33-115-47-51-110H58Q75-110 87-98L139-45L208-25L219 18Z','#ffcb13')+
    path('M-91-48L-44-97H-3V-48ZM12-97H58L119-48H12Z','#180f35')+path('M-206 6H230V23H-206ZM-23-111V-126H20V-111Z','#1b183c')+
    join(6,i=>path(`M${-51+i*18} ${-31+i%2*17}h18v17h-18Z`,'#28132d'))+
    path('M177-27L209-22L214-8H177Z','#fff')+
    [-112,133].map(x=>circle(x,16,43,'#130f27')+circle(x,16,23,'#fff6d2')+circle(x,16,13,'#6d507b')).join('')
  // Общий счётчик проката может объединять разные виды транспорта.
  const trails=join(6,i=>line('M'+n(-960+(220*i+1060*t)%1320)+' '+(207+17*(i%3))+'h'+(148+i*35),
    ['#ffcc42','#fffdd1','#ff7047'][i%3],9))
  return circle(-103,-60,316,'#ffd853')+circle(-103,-60,240,'#fff5b4')+
    join(6,i=>line(`M${n(-360+190*sin(i+a))} ${i*39-270}h${44+(i%3)*51}`,'#fff7d7',9))+
    join(16,i=>block(i,false))+join(16,i=>block(i,true))+
    pose(33*sin(a),0,1,0,arch(-299)+arch(193))+
    path('M-900 184H900V337H-900Z','#211333')+path('M-900 192H900V260H-900Z','#aa464f')+
    rail+(taxi?pose(25+93*cos(a),190,1.35,0,cab):trails)
}

export function stageLights(t){
  const a=t*tau
  const beams=[-1,1].map(side=>pose(369*side,-375,1,side*(36+7*sin(a)),
    path('M0 0L-240 740Q0 820 240 740Z','#ffb47c42')+
    path('M0 0L-141 754Q0 784 141 754Z','#ffdfab38')+
    flare(0,0,38,'#ffe9a7'))).join('')
  const rings=join(35,i=>`<circle r="${139+5*i}" stroke="${i%4?'#ffe9fa29':'#cd90a0aa'}" stroke-width="2" fill="none"/>`)
  const shine=[0,180].map(v=>pose(0,0,1,v+18*sin(a),path('M0 0L-109-303A322 322 0 0 1 94-308Z','#ffedff24')+
    path('M0 0L-81-312A322 322 0 0 1-28-320Z','#fff0e431'))).join('')
  const label=pose(0,0,1,t*360,circle(0,0,130,'#ff5565')+circle(0,0,95,'#ffd19d')+
    path('M-95 0A95 95 0 0 1 95 0Z','#f6463c')+circle(0,0,25,'#1d0e25')+
    join(9,i=>pose(0,0,1,i*40,circle(0,-111,6,'#fff1c8'))))
  return `<defs>${light('vinyl',.24,.24,'#773151','#32142f','#170c23','#080511')}</defs>`+beams+
    pose(0,34,1,0,circle(0,0,330,'#ffab98')+circle(0,0,325,'url(#vinyl)')+rings+shine+label)+
    pose(343,-239,1,7*sin(a),line('M0 0L-47 247-141 333','#2c0c27',34)+line('M0 0L-47 247-141 333','#fff5d5',18)+
      circle(0,0,59,'#29132b')+circle(0,0,38,'#ffd6b3')+pose(-125,318,1,47,path('M-23-55H23V43H-23Z','#ee3144')))+
    flare(-350,196,48,'#fff9e0')+flare(293,228,29,'#ffe091')+flare(-390,127,19,'#ffc397')
}
