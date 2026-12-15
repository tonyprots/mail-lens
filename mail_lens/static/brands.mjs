// Локальные значки. Для остальных сервисов строим монограмму из одной-двух букв или цифр.
const tile=(color,shape)=>
  `<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" focusable="false" viewBox="0 0 48 48" fill="#fff"><rect width="48" height="48" rx="12" fill="${color}"/>${shape}</svg>`

const word=(bg,text,size=18,ink='#fff')=>tile(bg,
  `<text x="24" y="${24+size*.35}" fill="${ink}" color="${ink}" text-anchor="middle" font-family="Arial,sans-serif" font-size="${size}" font-weight="800" letter-spacing="-.6">${text}</text>`)
const ozon=tile('#004edb','<g transform="rotate(-10 24 24)" stroke="#fff" stroke-width="2.1" fill="none" stroke-linejoin="round"><circle cx="9.5" cy="24" r="4.3"/><path d="M16 20h6l-6 8h6"/><ellipse cx="29" cy="24" rx="4.8" ry="3.9"/><path d="M36.5 28v-8l6 8v-8"/></g>')
const icons=new Map([
  ['aviasales',word('#006de2','av',25)],
  ['booking.com',word('#003b95','B.',27)],
  ['s7 airlines',word('#c4ec43','S7',23,'#213414')],
  ['lime',word('#70ed38','Li',24,'#132b14')],
  ['bolt',word('#006849','Bolt',17)],
  ['билайн',tile('#ffcf00','<path fill="#171717" d="M12 12a17 17 0 0 1 24 0zm-4 6h32a17 17 0 0 1 0 12H8a17 17 0 0 1 0-12zm4 18h24a17 17 0 0 1-24 0Z"/>')],
  ['альфа-банк',tile('#e92418','<path d="M12 38v-4h24v4zm2-8 7-20h6l7 20h-5l-1-4h-8l-1 4zm7-8h6l-3-9Z" fill-rule="evenodd"/>')],
  ['сбер',tile('#098747','<path fill="none" stroke="#fff" stroke-width="4" d="M38 20a14 14 0 1 1-7-8M16 20l8 6 16-14"/>')],
  ['первый офд',word('#104794','1',28)],
  ['офд.ру',word('#17375f','ОФД',15)],
  ['яндекс афиша',word('#fc5028','А',27)],
  ['яндекс почта',tile('#ffcf00','<path d="M6 13h36v22H6Z"/><path fill="none" stroke="#ffc000" stroke-width="3" d="m6 13 18 13 18-13"/>')],
  ['chatgpt',tile('#181818',
    '<g fill="none" stroke="#fff" stroke-width="2.55" stroke-linejoin="round" stroke-linecap="round">'+
    [0,60,120,180,240,300].map(angle=>
      `<path transform="rotate(${angle} 24 24)" d="M19.2 26.77V15.69l9.6-5.55a7.47 7.47 0 0 1 9.6 11.09"/>`).join('')+'</g>')],
  ['claude',tile('#cc6343',
    '<path d="m22 19-2-12 3.6-.7 1.6 12 4.7-10.9 3.2 1.5-5.4 11.4 10.1-7.5 2.2 3.1-10.5 7.2 12.1-1.6.4 3.7-12 1.1 10.2 5.3-1.8 3.4-10.3-6 6 10-3.1 1.9-6-10.8.4 11.9-3.6.1-.1-11.9-5.6 10.3-3.2-1.9 6.2-10.4-10.4 6.4-2-3.3 10.9-6.1L6 25.8l-.1-3.7 12.3.2-10.5-6 1.9-3.1 10.1 6.2-6.3-10.1 3.1-1.9z"/>')],
  ['elevenlabs',tile('#141414','<path d="M13 10h8v28h-8zm14 0h8v28h-8z"/>')],
  ['youtube',tile('#f60024','<path d="M17 11.5 38 24 17 36.5z"/>')],
  ['tilda',tile('#141414',
    '<circle cx="24" cy="24" r="17" stroke="#fff" stroke-width="2" fill="none"/>'+
    '<path d="M14 20c6-11 13 6 20-5M24 23v12" fill="none" stroke="#fff" stroke-width="3"/>')],
  ['облако mail',tile('#076bff',
    '<path d="M15 35a8.8 8.8 0 0 1-1.4-17.5A11 11 0 0 1 35 20a7.6 7.6 0 0 1-1 15Z"/>'+
    '<path d="M13.6 17.5A11 11 0 0 1 35 20q-6.8-.6-9.6 6.2-2-9.3-11.8-8.7" fill="#ffb400"/>')],
  ['telegram',tile('#128ac8','<path d="M7 23.8 38 11q2.1-.8 1.8 1.8l-5.2 24q-.6 2.6-3 1l-11.3-8.4q-1.4-1.2.1-2.5L32 16.8 16.4 26.9a3 3 0 0 1-2.9.4L7 25.4q-1.8-.6 0-1.6"/>')],
  ['spotify',tile('#1ed760',
    '<path d="M9 17q15-5.6 30 2M11 24q13-4 25 1.9M13 31q10-2.9 20 1.5" stroke="#121212" stroke-width="4" stroke-linecap="round" fill="none"/>')],
  ['netflix',tile('#111','<path fill="#b20710" d="M14 9h6.5v29.5L14 39zm13.5 0H34v30l-6.5-.5z"/><path fill="#ed0712" d="M14 9h6.5L34 39l-6.5-.5z"/>')],
  ['яндекс 360',word('#ffce00','360',18,'#181818')],
  ['okko',tile('#5a30cc','<circle cx="24" cy="24" r="13" stroke="#fff" stroke-width="6.5" fill="none"/>')],
  ['kion',word('#16151a','KION',15)],
  ['start',word('#bf141e','START',12)],
  ['wink',tile('#fc5800','<path d="M9 13h7l3 13 3-10h5l3 10 3-13h7l-6 22h-6l-3.5-10L21 35h-6z"/>')],
  ['звук',tile('#131415','<path d="M10 19v10m7-16v22m7-26v30m7-23v16m7-12v8" stroke="#95ff25" stroke-width="4.3" stroke-linecap="round"/>')],
  ['амедиатека',word('#141414','A',29)],
  ['литрес',word('#ff5f14','Л',26,'#141414')],
  ['пакет от x5',word('#214b35','X5',23,'#b3ff4b')],
  ['битрикс24',word('#007ccc','24',24)],
  ['cursor',tile('#161616','<path d="m24 6 16 9v18l-16 9-16-9V15z"/><path fill="#161616" d="m11 16 25 3-12 6v14zm16 11 10-5v10l-10 5z"/>')],
  ['perplexity',tile('#096b72',
    '<path d="M24 5v38M8 16h32v15H8zM14 16V8l10 8 10-8v8M14 27l10-11 10 11v12L24 29 14 39z" fill="none" stroke="#fff" stroke-width="2.1" stroke-linejoin="round"/>')],
  ['openrouter',tile('#151619',
    '<path d="M7 24h7c10 0 8-11 18-11h4m-22 11c10 0 8 11 18 11h4" fill="none" stroke="#fff" stroke-width="4"/><path d="m32 7 10 6-10 6zm0 22 10 6-10 6z"/>')],
  ['figma',tile('#161616',
    '<path fill="#f24e1e" d="M24 6h-6a6 6 0 0 0 0 12h6z"/><path fill="#ff7262" d="M24 6h6a6 6 0 0 1 0 12h-6z"/>'+
    '<path fill="#a259ff" d="M24 18h-6a6 6 0 0 0 0 12h6z"/><circle fill="#1abcfe" cx="30" cy="24" r="6"/><path fill="#0acf83" d="M24 30h-6a6 6 0 1 0 6 6z"/>')],
  ['notion',word('#191919','N',29)],
  ['vercel',tile('#141414','<path d="m24 9 17 28H7z"/>')],
  ['telemetr',tile('#1e75da','<path d="M8 11h32v6H28v20h-8V17H8z"/>')],
  ['газпром бонус',word('#006bb3','ГБ',20)],
  ['apple music',tile('#f42b52',
    '<path d="M18 14q0-2 2-2.5L35 8q2-.3 2 2v20c0 6-10 8-11 3-1-3 2-5 5-5.7l3-.7V15l-13 3v15c0 6-10 8-11 3-1-3 2-5 5-5.7l3-.7z"/>')],
  ['apple one',tile('#141414',
    '<path d="M30 7q.5 7-7 8 0-7 7-8zm6.8 12.2c-7.5 4.3-5.9 12 1.2 14.3-2.2 4.7-5 7.6-8 7.3-1.6-.3-3.1-1.4-5.9-1.4-2.9 0-4.1 1.5-6.2 1.4-3.9-.3-9-9.2-8.1-16.5.6-5.4 4.5-9 9.2-8.6 2.4.2 4 1.6 5.2 1.6 1.8 0 4.4-2.1 7.5-1.7 2 .3 3.8 1.4 5.1 3.6"/>')],
  ['icloud+',tile('#eff7ff','<path fill="#1584ec" d="M13 35a8.6 8.6 0 0 1-1-17 11.6 11.6 0 0 1 22.7 1.9A7.6 7.6 0 0 1 35 35Z"/>')],
  ['microsoft 365',tile('#fafafa',
    '<path fill="#f25022" d="M8 8h15v15H8z"/><path fill="#7fba00" d="M25 8h15v15H25z"/>'+
    '<path fill="#00a4ef" d="M8 25h15v15H8z"/><path fill="#ffb900" d="M25 25h15v15H25z"/>')],
  ['adobe',tile('#eb0011','<path d="M20 9h8l13 30h-7L24 16l-7 17h8l2.5 6H7z"/>')],
  ['canva',word('#007d94','C',29)],
  ['dropbox',tile('#0656ff','<path d="m7 14 8.5-5.5L24 14l-8.5 5.5L24 25l-8.5 5.5L7 25l8.5-5.5zm17 0 8.5-5.5L41 14l-8.5 5.5L41 25l-8.5 5.5L24 25l8.5-5.5zm-8.5 19L24 27.5l8.5 5.5-8.5 5.5z"/>')],
  ['replit',tile('#171717','<path fill="#ff752f" d="M11 8h13v10.7H11zm13 10.7h13v10.6H24zM11 29.3h13V40H11z"/>')],
  ['midjourney',tile('#181818',
    '<path d="M11 30q12-11 12-23v23zm15 0V10q9 7 11 20zM7 32h34l-7 6H13z"/>')],
  ['linear',tile('#474fc4','<path d="M11 15a16 16 0 0 1 22 22zM9 18l21 21-4 .9L8 22zm-1 8 14 14A16 16 0 0 1 8 26"/>')],
  ['slack',tile('#fff',
    ['#36c5f0','#2eb67d','#ecb22e','#e01e5a'].map((color,i)=>
      `<path fill="${color}" transform="rotate(${90*i} 24 24)" d="M11 16h8a3.5 3.5 0 0 1 0 7h-8a3.5 3.5 0 0 1 0-7m8-9a3.5 3.5 0 0 1 3.5 3.5V14H19a3.5 3.5 0 0 1 0-7"/>`).join(''))],
  ['zoom',tile('#176aff','<path d="M8 15h17q5 0 5 5v13H13q-5 0-5-5zm24 5 8-5v18l-8-5z"/>')],
  ['twitterapi.io',word('#171717','API',17)],
  ['самокат',word('#ed1757','C',29)],
  ['перекрёсток',tile('#008942','<circle cx="17" cy="17" r="8"/><circle cx="31" cy="17" r="8"/><circle cx="17" cy="31" r="8"/><circle cx="31" cy="31" r="8"/>')],
  ['яндекс лавка',word('#2ed4fc','Л',28,'#111')],
  ['пятёрочка',word('#d51b16','5',31)],
  ['магнит',word('#e71322','М',26)],
  ['simplewine',word('#212124','S',28)],
  ['красное&белое',word('#cd0022','КБ',19)],
  ['винлаб',word('#872459','ВЛ')],
  ['вкусвилл',word('#278847','ВВ')],
  ['reg.ru',word('#0075d5','REG',14)],
  ['яндекс еда',word('#ffdb00','Е',27,'#181818')],
  ['горячие напитки',tile('#287143','<path d="M9 21h23v8q0 8-11 8T9 29zm23 2h3q7 0 4 6-1 3-8 3" stroke="#fff" stroke-width="2.5"/><path d="M12 9q12-1 12 10-11 0-12-10M24 17q1-10 11-11-1 10-11 11" fill="#c6f4a8"/>')],
  ['яндекс go',word('#ffcc00','Go',24,'#171717')],
  ['яндекс маркет',tile('#ffdf00','<path fill="#141414" d="M4 35 13 13h7l4 14 6-14h7l7 22h-8l-3.5-12-5.3 12h-7L16 23 12 35z"/>')],
  ['яндекс путешествия',tile('#0d76ff','<path d="m8 23 14-4V9c0-6 4-6 4 0v10l14 4v5l-14-2v9l5 4v3l-7-2-7 2v-3l5-4v-9L8 28z"/>')],
  ['яндекс книги',tile('#f54a25','<path d="M8 11q9-2 14 4v23Q16 32 8 34zm32 0q-9-2-14 4v23q6-6 14-4z"/>')],
  ['яндекс',word('#ff351d','Я',31)],
  ['linkedin',word('#0a66c2','in',32)],
  ['coursera',word('#0056d2','c',34)],
  ['facebook',word('#1877f2','f',39)],
  ['вконтакте',tile('#07f','<path d="M6 14h6c.4 8 4 14 9 15V14h6v9q6-1 9-9h6q-2 7-9 12 7 3 10 10h-7q-4-7-9-8v8C13 37 7 28 6 14Z"/>')],
  ['авито',tile('#f1f5fb','<circle cx="30" cy="15" r="10" fill="#04e061"/><circle cx="15" cy="18" r="5" fill="#ff4053"/><circle cx="16" cy="31" r="8" fill="#965eeb"/><circle cx="31" cy="32" r="5" fill="#00aaff"/>')],
  ['google',tile('#f4f6fa','<path d="M40 21H24v7h9a9 9 0 0 1-4 5l6 5q8-6 5-17" fill="#4285f4"/><path d="M35 38a18 18 0 0 1-27-6l6-5a10 10 0 0 0 15 6z" fill="#34a853"/><path d="M14 27a10 10 0 0 1 0-6l-6-5q-4 8 0 16z" fill="#fbbc04"/><path d="M8 16a18 18 0 0 1 28-5l-5 5a10 10 0 0 0-17 5z" fill="#ea4335"/>')],
  ['ozon',ozon],
  ['ozon premium',ozon],
  ['mail space',word('#0758e6','@',33,'#ffb800')],
  ['ozon travel',ozon],
  ['т-банк',tile('#ffdd2d','<path fill="#222" d="M9 10h30v10q0 11-7 14l-8 5-8-5q-7-3-7-14z"/><path fill="#ffdd2d" d="M15 16h18v6l-4-2h-3v11h-4V20h-3l-4 2z"/>')],
  ['юmoney',tile('#8b3ffd','<circle cx="28" cy="24" r="12" stroke="white" fill="none" stroke-width="6"/><path d="M6 14h6v20H6z"/>')],
  ['ржд',word('#df1524','ржд',17)],
  ['мтс',word('#ff0032','МТС',16)],
  ['медуза',word('#171717','M',28)],
  ['timepad',word('#0863f5','tp',23)],
  ['афиша',word('#e63620','а',32)],
  ['x',tile('#141414','<path d="M10 10h9l19 28h-9zM10 38l28-28" fill="none" stroke="#fff" stroke-width="2.6"/>')],
  ['instagram',tile('#db2479','<g stroke="#fff" fill="none" stroke-width="3"><rect x="9" y="9" width="30" height="30" rx="9"/><circle cx="24" cy="24" r="7"/></g><circle cx="33" cy="15" r="2"/>')],
  ['сберпрайм',tile('#13a95a','<path d="M38 21a14 14 0 1 1-8-10M12 16l11 8 16-12" fill="none" stroke="#fff" stroke-width="4"/>')],
  ['эрарта',word('#141414','Э',27)],
  ['бюро горбунова',word('#e93b24','Б',27)],
  ['epic growth',word('#191919','EG',20)],
  ['turkish airlines',tile('#ce1029','<path d="M8 13q17 3 21 14l12-5-23 13q7-6-10-22Z"/>')],
  ['кинопоиск',word('#f85400','К',26,'#171717')],
  ['wildberries',word('#ad009c','WB',22)],
  ['pitergsm',word('#111928','GSM',15)],
  ['м.видео',word('#de0026','М',27)],
  ['dns',word('#ff7700','DNS',16,'#111')],
  ['золотое яблоко',word('#dcff00','ЗЯ',21,'#141414')],
  ['лента',word('#0045a1','Л',27,'#ffde00')],
  ['ламода',word('#202020','lm',23)],
  ['sela',word('#262626','sela',17)],
  ['idol',word('#171717','IDOL',15)],
  ['zarina',word('#29211f','Z',26)],
  ['мэлон фэшн груп',word('#282828','MFG',16)],
  ['подружка',word('#ed4793','П',26)],
  ['lamoda',word('#202020','lm',23)],
  ['wb клуб',word('#ad009c','WB',22)],
  ['туту',word('#0943bf','туту',16)],
  ['github',tile('#191c21','<path d="M10 19q-1-3 0-9 5 0 8 3 6-2 12 0 4-3 8-3 1 5 0 9 2 3 1 7-1 7-10 8l1 7H18l1-5q-5 2-8-2l-4-4q3-1 5 1 2 3 7 2-10-1-10-10z"/>')],
  ['купер',word('#137738','К',28)],
  ['нетология',word('#2056d9','Н',26)],
  ['ticketscloud',word('#2234d1','tc',25)],
  ['onetwotrip',word('#ffcf08','1 2',22,'#171717')],
  ['лабиринт',word('#ef0038','Л',26)],
  ['аэрофлот',word('#164599','SU',20)],
  ['сберпрайм плюс',word('#008444','С+',22)],
  ['яндекс плюс мульти',word('#433bb0','+',32)],
  ['the information',tile('#e4262a',
    '<path d="M13 8h22v2.3l-3.4.4c-2.3.3-3.1 1-3.1 3.1v20.4c0 2.1.8 2.8 3.1 3.1l3.4.4V40H13v-2.3l3.4-.4c2.3-.3 3.1-1 3.1-3.1V13.8c0-2.1-.8-2.8-3.1-3.1l-3.4-.4z"/>')],
  ['every',tile('#191919',
    '<path d="M10 10h28v6.2H10zm0 10.9h22v6.2H10zM10 31.8h28V38H10z"/>')],
  ['почта россии',tile('#0055a6',
      '<path d="M24 7l1.5 2-1.5 2-1.5-2zm-4 4 4 2 4-2-1.4 4h-5.2zM15 13l2.2-2 2.3 2-2.3 1.4zm18 0-2.2-2-2.3 2 2.3 1.4z"/>'+
      '<path d="M23 17l-2.5-2.2H15l-2 2.4 4.5-.2L20 21 5 13.5v4l10 5L5 20v3.5l10 2L5 26v3.4l11-1.5-9 4.3 2.4 2.6L19 29l-6.4 7.7 3.7 1.5 5.2-8.5.8 3.3-2.8 5.9 4.5 2.5 4.5-2.5-2.8-5.9.8-3.3 5.2 8.5 3.7-1.5L29 29l9.6 5.8 2.4-2.6-9-4.3 11 1.5V26l-10-.5 10-2V20l-10 2.5 10-5v-4L28 21l2.5-4 4.5.2-2-2.4h-5.5L25 17l-1 5z"/>'+
      '<path fill="#0055a6" d="M19.5 23.5h9v5.3L24 32.2l-4.5-3.4z"/><path d="M21.5 25.3h5v2.6L24 30l-2.5-2.1z"/>')],
  ['trip.com',tile('#287dfa',
    '<g transform="translate(2 1.4) scale(.89)"><path d="M5 14h15v4.4h-5.1V34h-4.8V18.4H5zm12.1 6h4.4v2.3c1.1-2 2.4-2.6 4.7-2.6v4.6c-3.1-.3-4.6 1.4-4.6 4.3V34h-4.5zm10.6 0h4.5v14h-4.5z" transform="translate(-2)"/>'+
    '<circle cx="27.9" cy="15.6" r="2.5" fill="#ffcb2b"/><path fill-rule="evenodd" d="M32.1 20h4.1v1.4c3.4-3.9 10.1-1.2 10.1 5.5 0 6.9-6.3 9.5-9.9 6v6.2h-4.3zm4.2 7c0 4.8 5.7 4.8 5.7 0s-5.7-4.8-5.7 0z"/></g>')],
  ['boosty',tile('#f15f2c',
    '<path d="M21.3 6H30L19 21.3c-3.3 4.5-2.1 10.7 3.6 12.1l-4.8 6.2C8.6 36.2 6 25.9 11.6 18.5z"/>'+
    '<path d="M28.7 14.2C40 14.4 44 26 36.9 34.8 33.2 39.4 27.1 42 21.6 41l11.2-14.6h-12z"/>')],
  ['иви',tile('#ea004c',
    '<path fill-rule="evenodd" d="M4.3 17.4h3.8v8.3l4.7-8.3h3.6v13.2h-3.8v-8.1l-4.7 8.1H4.3zm27.3 0h3.8v8.3l4.7-8.3h3.6v13.2h-3.8v-8.1l-4.7 8.1h-3.6zm-13.2 0h6.9c4.9 0 6.2 4.5 2.8 6.3 4.3 1.6 2.5 6.9-2.4 6.9h-7.3zm3.8 2.9v2.3h2.4c1.9 0 1.9-2.3 0-2.3zm0 5v2.4h2.9c1.9 0 1.9-2.4 0-2.4z"/>')],
  ['quora',tile('#b92b27',
    '<path fill-rule="evenodd" d="M23.2 7C14 7 7.5 13.6 7.5 23S14 38.6 23.2 38.6c9.1 0 15.6-6.2 15.6-15.6S32.3 7 23.2 7zm0 3.4c5.4 0 8.2 4.6 8.2 12.6 0 8.2-2.8 12.3-8.2 12.3S15 31.2 15 23c0-8 2.8-12.6 8.2-12.6z"/>'+
    '<path d="M18 29c3.5-5.3 9.3-4.7 12.6 1l4.1 6c2.6 3.6 4.7 3.7 6.7.7l1.2 1c-1.3 6.7-10.4 7.4-14.5.7l-4-6.9c-1.7-2.8-3.1-3.1-5.2-1.2z"/>')],
  ['яндекс плюс',tile('#181921',
    '<path fill="#7858ff" d="M18 12a6 6 0 0 1 12 0v6h6a6 6 0 0 1 0 12h-6v6a6 6 0 0 1-12 0v-6h-6a6 6 0 0 1 0-12h6z"/>'+
    '<path fill="#27aeff" d="M18 18v-6c0 11 12 14 12 24a6 6 0 0 1-12 0v-6h-6a6 6 0 0 1 0-12z"/>'+
    '<path fill="#ff8257" d="M6 24a6 6 0 0 0 6 6h6v6a6 6 0 0 0 12 0v-6h6a6 6 0 0 0 6-6c-8 12-26-6-36 0z"/>'+
    '<path fill="#f647a0" d="M30 12v6h6a6 6 0 0 1 0 12h-6v6a6 6 0 0 1-6 6c9-11-7-25 6-30z"/>')],
  ['синхронизация',tile('#ffe353',
    '<g fill="none" stroke="#18181a" stroke-width="2.6"><ellipse cx="24" cy="24" rx="8" ry="17"/><ellipse cx="24" cy="24" rx="8" ry="17" transform="rotate(60 24 24)"/><ellipse cx="24" cy="24" rx="8" ry="17" transform="rotate(-60 24 24)"/></g>')],
  ['product hunt',tile('#da552f',
    '<path fill-rule="evenodd" d="M13 9h13.5a10.5 10.5 0 0 1 0 21H19v9h-6zm6 6v9h7.5a4.5 4.5 0 0 0 0-9z"/>')],
  ['substack',tile('#ff6719',
    '<path d="M10 8h28v3.7H10zm0 7h28v3.7H10zm0 7h28v18L24 32.2 10 40z"/>')],
  ['the verge',tile('#080808',
    '<path fill="#eaff00" d="M5 10h10L25 28l7-12h-9l-3.4-6H43L24.8 41z"/>')],
  ['the bell',tile('#121212',
    '<path fill-rule="evenodd" d="M10 9h16c6.3 0 10.3 2.8 10.3 7.5 0 3.3-2.4 6-6.8 6.8 5.7.6 8.7 3.3 8.7 7.5 0 5.4-4.8 8.2-11.4 8.2H10v-2l3.7-.5v-25L10 11zm11 2.4v10.9h2.5c3.3 0 5.2-1.7 5.2-5.4 0-3.5-1.8-5.5-5.1-5.5zm0 13.2v12h3.3c4.1 0 6.2-2.1 6.2-6 0-4-2.1-6-6.3-6z"/>')],
  ['betalist',tile('#1479fc',
    '<path fill-rule="evenodd" d="M11 39V9h15c10.2 0 13 9.5 6.5 14C41 26 39 39 27 39zm7-24v6h7.3c4.8 0 4.8-6 0-6zm0 12v6h8c5.7 0 5.7-6 0-6z"/>')],
])

// Варианты названий из memberships.py. Совпадает всё название, а не произвольное начало строки.
const brandVariants=[
  ['яндекс',/^(?:яндекс (?:id|диск|директ|драйв|пэй)|чеки яндекса|yandex)$/],
  ['яндекс go',/^(?:яндекс такси|yandex (?:go|taxi))$/],
  ['яндекс маркет',/^yandex[. ]market$/],
  ['авито',/^avito$/],
  ['aviasales',/^авиасейлс$/],
  ['wildberries',/^(?:wb|вайлдберриз)$/],
  ['ozon',/^озон$/],
  ['звук',/^сберзвук$/],
  ['перекрёсток',/^перекресток$/],
  ['пятёрочка',/^пятерочка$/],
  ['chatgpt',/^(?:chat ?gpt|чат ?(?:гпт|gpt|джипити)|open ?ai)(?: (?:plus|pro|go|business|team|enterprise|api|плюс|про))?$/],
  ['claude',/^(?:claude|клод|anthropic)(?: (?:ultra|ультра|pro|про|team|enterprise|api|(?:max|макс)(?: (?:5|20) ?[xх×])?))?$/],
  ['elevenlabs',/^eleven ?labs(?: (?:starter|creator|pro|scale|business|enterprise))?$/],
  ['youtube',/^youtube(?: music)?(?: premium)?$/],
  ['tilda',/^tilda(?: publishing)?(?: personal| business)?$/],
  ['облако mail',/^облако mail(?:\.ru)?$/],
  ['яндекс плюс',/^(?:яндекс плюс|yandex plus)(?: больше близких)?$/],
  ['telegram',/^(?:telegram|телеграм) (?:premium|премиум)$/],
  ['spotify',/^spotify premium$/],
  ['сберпрайм',/^(?:сбер прайм|sber ?prime)$/],
  ['т-банк',/^(?:т ?банк|t ?bank|тинькофф|tinkoff)(?: (?:pro|про))?$/],
  ['мтс',/^(?:мтс|mts) (?:premium|премиум|линк|link)$/],
  ['магнит',/^магнит плюс$/],
  ['вконтакте',/^(?:vk|вк)(?: музыка| music| combo| комбо)?$/],
  ['иви',/^ivi$/],
  ['google',/^google one$/],
  ['github',/^github (?:copilot(?: pro)?|pro|team)$/],
  ['x',/^(?:x|twitter) (?:api|blue|premium)$/],
  ['cursor',/^cursor (?:pro|ultra|teams)$/],
  ['perplexity',/^perplexity (?:pro|max)$/],
]

export function logo(title){
  if(typeof title!=='string')return ''
  const key=title.split('·',1)[0].trim().toLowerCase().replace(/\s+/g,' ')
  if(icons.has(key))return icons.get(key)
  if(/^(?:(?:базовая|оптимальная|подарочная) )?подписка на (чай|кофе)$/.test(key))return icons.get('горячие напитки')
  const normalized=key.replace(/ *[-–—] */g,' ')
  for(const [brand,pattern] of brandVariants)if(pattern.test(normalized))return icons.get(brand)
  return ''
}

// Домен бывает надёжнее меняющейся подписи выпуска. Сравнение только по целым
// меткам домена, чтобы, например, notgithub.com не получал логотип GitHub.
const domainIcons=new Map([
  ['github.com','github'],['aviasales.ru','aviasales'],['aviasales.com','aviasales'],
  ['rzd.ru','ржд'],['aeroflot.ru','аэрофлот'],['s7.ru','s7 airlines'],
  ['timepad.ru','timepad'],['afisha.ru','афиша'],['kinopoisk.ru','кинопоиск'],
  ['afisha.yandex.ru','яндекс афиша'],['market.yandex.ru','яндекс маркет'],
  ['travel.yandex.ru','яндекс путешествия'],['plus.yandex.ru','яндекс плюс'],
  ['ozon.ru','ozon'],['avito.ru','авито'],['wildberries.ru','wildberries'],
  ['wb.ru','wildberries'],['goldapple.ru','золотое яблоко'],['lamoda.ru','lamoda'],
  ['tbank.ru','т-банк'],['tinkoff.ru','т-банк'],['sberbank.ru','сбер'],
  ['alfabank.ru','альфа-банк'],['beeline.ru','билайн'],['1-ofd.ru','первый офд'],
  ['openai.com','chatgpt'],['anthropic.com','claude'],['youtube.com','youtube'],
  ['vk.com','вконтакте'],['substack.com','substack'],['thebell.io','the bell'],
])
function domainLogo(value){
  if(typeof value!=='string'||value.length>254||!/^[a-z0-9-]+(?:\.[a-z0-9-]+)+\.?$/i.test(value))return ''
  let host=value.toLowerCase().replace(/\.$/,'')
  while(host.includes('.')){
    const icon=icons.get(domainIcons.get(host)||host)
    if(icon)return icon
    host=host.slice(host.indexOf('.')+1)
  }
  return ''
}

const colors=[
  ['#dce7ff','#2047ab'],['#ffe0db','#8c3427'],['#d0f0eb','#245c54'],
  ['#ffecb3','#704525'],['#d8e9f9','#36567f'],['#ffe2f2','#81315a'],
]
export function brandMark(title,domain){
  const mark=logo(title)||domainLogo(domain)||domainLogo(title)
  if(mark)return mark
  const name=typeof title==='string'?title.split('·',1)[0].trim().toUpperCase():''
  const letters=(name.match(/[\p{L}\p{Nd}]+/gu)||[]).slice(0,2).map(s=>String.fromCodePoint(s.codePointAt(0)))
  let hash=0
  for(const ch of name)hash=(Math.imul(hash,31)+ch.codePointAt(0))>>>0
  const [background,ink]=colors[hash%colors.length]
  return word(background,letters.join('')||'@',letters.length===2?18:24,ink)
}
