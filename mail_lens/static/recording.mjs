import {postcard} from './stamp.mjs'

// Один цикл во весь размер. В поток попадает только холст с самой открыткой.
export const cycleMs=4400
const codecs=[
  ['MP4','video/mp4;codecs=avc1.42E028'],
  ['MP4','video/mp4;codecs=avc1.42002a'],
  ['MP4','video/mp4'],
  ['WebM','video/webm;codecs=vp8'],
  ['WebM','video/webm'],
]

export function movieFormats(){
  if(!globalThis.HTMLCanvasElement?.prototype.captureStream||!globalThis.MediaRecorder?.isTypeSupported)return []
  return codecs.filter(([,type])=>MediaRecorder.isTypeSupported(type))
}

async function record(type,facts,portrait,index,signal){
  const surface=document.createElement('canvas')
  surface.width=1080
  surface.height=portrait?1920:1080
  const ctx=surface.getContext('2d',{alpha:false})
  const image=new Image()
  async function draw(phase){
    image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(postcard(facts,portrait,index,phase))
    await image.decode()
    signal.throwIfAborted()
    ctx.drawImage(image,0,0)
  }
  await draw(0)
  const stream=surface.captureStream(30)
  let recorder,frame,timer,cancel
  try{
    recorder=new MediaRecorder(stream,{mimeType:type,videoBitsPerSecond:6500000})
    const parts=[]
    await new Promise((resolve,reject)=>{
      cancel=()=>reject(signal.reason)
      signal.addEventListener('abort',cancel,{once:true})
      timer=setTimeout(()=>reject(new Error('Запись прервалась')),cycleMs+5000)
      recorder.ondataavailable=event=>{if(event.data.size)parts.push(event.data)}
      recorder.onerror=()=>reject(new Error('Ошибка записи'))
      recorder.onstop=()=>parts.length&&finished?resolve():reject(new Error('Нет записи'))
      let start,finished=false
      async function tick(now){
        try{
          start??=now
          const phase=Math.min(1,(now-start)/cycleMs)
          await draw(phase)
          if(recorder.state!=='recording')return
          if(phase<1)frame=requestAnimationFrame(tick)
          else frame=requestAnimationFrame(()=>{
            if(recorder.state!=='recording')return
            finished=true
            recorder.stop()
          })
        }catch(error){reject(error)}
      }
      recorder.start()
      frame=requestAnimationFrame(tick)
    })
    const mime=type.split(';')[0]
    const file=new Blob(parts,{type:mime})
    const header=new Uint8Array(await file.slice(0,12).arrayBuffer())
    const correct=mime==='video/mp4'?String.fromCharCode(...header.slice(4,8))==='ftyp':
      header[0]===0x1a&&header[1]===0x45&&header[2]===0xdf&&header[3]===0xa3
    if(!correct)throw new Error('Неизвестный формат записи')
    return file
  }finally{
    clearTimeout(timer)
    cancelAnimationFrame(frame)
    if(cancel)signal.removeEventListener('abort',cancel)
    if(recorder?.state==='recording')recorder.stop()
    for(const track of stream.getTracks())track.stop()
  }
}

export async function movie(facts,portrait,index,signal,onFormat){
  for(const [format,type] of movieFormats()){
    signal.throwIfAborted()
    onFormat(format)
    try{
      const file=await record(type,facts,portrait,index,signal)
      signal.throwIfAborted()
      return {file,format}
    }catch(error){
      if(signal.aborted||error.name==='SecurityError')throw error
    }
  }
  throw new Error('Браузер не смог записать видео')
}
