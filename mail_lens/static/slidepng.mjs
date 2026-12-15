// Снимок только текущей истории. В SVG остаются выбранный день, маршрут и графики.
// Кнопки категорий содержат сами диаграммы, поэтому сохраняем их без действий.
function printable(stage,portrait){
  const copy=stage.cloneNode(true)
  copy.classList.add('wr-print')
  copy.classList.toggle('wr-portrait',portrait)
  for(const node of copy.querySelectorAll(
    '.wr-project-actions,.wr-group,.wr-hint,.wr-expense>svg,.wr-prompt,input,button:not(.wr-stat,.wr-expense,.wr-genre-key),[hidden]'
  ))node.remove()
  for(const node of copy.querySelectorAll('[data-val],[data-act],[title]')){
    node.removeAttribute('data-val')
    node.removeAttribute('data-act')
    node.removeAttribute('title')
  }
  const year=document.createElement('div')
  year.className='wr-year-label'
  year.textContent='Мой '+stage.dataset.year
  copy.querySelector('.wr-copy').prepend(year)
  return copy
}

// Учитываем высоту всего содержимого, в том числе длинных заголовков.
// Размер контейнера фиксирован, чтобы графики не росли вместе с высотой снимка.
function measure(copy){
  const box=document.createElement('div')
  box.className='wr-measure'
  box.inert=true
  box.append(copy)
  document.body.append(box)
  try{
    return {width:copy.scrollWidth,height:copy.scrollHeight,paper:getComputedStyle(copy).backgroundColor}
  }finally{box.remove()}
}

function slideImage(stage,portrait){
  const copy=printable(stage,portrait)
  const {width,height,paper}=measure(copy)
  const body=document.createElement('body')
  const style=document.createElement('style')
  // Одинаково для встроенных стилей HTML и локального приложения. Без fetch.
  for(const sheet of document.styleSheets){
    if(sheet.ownerNode?.parentNode!==document.head||sheet.disabled)continue
    if(sheet.href&&new URL(sheet.href).origin!==location.origin)continue
    const rules=Array.from(sheet.cssRules)
    if(rules.some(r=>[':root','.wr-stage','.ev-shop'].includes(r.selectorText)))
      style.append(rules.map(r=>r.cssText).join('\n'))
  }
  body.append(style,copy)
  const markup=new XMLSerializer().serializeToString(body)
  const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="${portrait?1080:1920}" height="${portrait?1920:1080}" viewBox="0 0 ${width} ${height}">
    <foreignObject width="${width}" height="${height}">${markup}</foreignObject></svg>`
  const img=new Image()
  img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg)
  return {img,paper}
}

export async function saveSlide(main,id,notice){
  const control=main.querySelector('[data-act=wr-png]')
  const stage=main.querySelector('.wr-stage')
  if(!control||control.disabled||!stage)return
  control.disabled=true
  control.setAttribute('aria-busy','true')
  try{
    const {img,paper}=slideImage(stage,stage.clientWidth<=735)
    await img.decode()
    if(!control.isConnected)return
    const canvas=document.createElement('canvas')
    canvas.width=img.naturalWidth
    canvas.height=img.naturalHeight
    const ctx=canvas.getContext('2d')
    ctx.fillStyle=paper
    ctx.fillRect(0,0,canvas.width,canvas.height)
    ctx.drawImage(img,0,0)
    const link=document.createElement('a')
    link.href=canvas.toDataURL('image/png')
    if(!link.href.startsWith('data:image/png;base64,'))throw new Error()
    link.download='my-mail-'+stage.dataset.year+'-'+id+'.png'
    document.body.append(link)
    try{link.click()}finally{link.remove()}
  }catch{
    if(control.isConnected)notice('Не удалось сохранить слайд в PNG. Попробуйте ещё раз.')
  }finally{
    control.disabled=false
    control.removeAttribute('aria-busy')
  }
}
