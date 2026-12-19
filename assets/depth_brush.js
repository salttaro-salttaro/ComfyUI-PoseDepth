import { t } from './i18n.js'
import { icons } from './icons.js'

const $=id=>document.getElementById(id)
const alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
const gray=value=>'rgb('+[value,value,value].join(',')+')'

// Two 12-bit values fit in four URL-safe characters. See engine/pose/depth_mask.py.
function pair(x,y){
  return alphabet[x>>6]+alphabet[x&63]+alphabet[y>>6]+alphabet[y&63]
}
// Drop redundant pointer samples on straight paths so the portable snapshot
// stays within the project link limit, even with a high-frequency stylus.
function simplify(points,tolerance){
  const last=points.length-1,keep=new Set([0,last]),work=[[0,last]]
  while(work.length){
    const [start,end]=work.pop()
    const [x,y]=points[start],dx=points[end][0]-x,dy=points[end][1]-y
    let farthest=-1,max=tolerance*tolerance
    for(let i=start+1;i<end;i++){
      const a=points[i][0]-x,b=points[i][1]-y
      const f=Math.max(0,Math.min(1,(a*dx+b*dy)/(dx*dx+dy*dy||1)))
      const d=(a-f*dx)**2+(b-f*dy)**2
      if(d>max){max=d;farthest=i}
    }
    if(farthest!==-1){
      keep.add(farthest)
      work.push([start,farthest],[farthest,end])
    }
  }
  return points.filter((_,i)=>keep.has(i))
}
function strokeData({size,feather,level,points}){
  const line=simplify(points,Math.max(.6,Math.min(3,size/80)))
  const mode=level===null?1:level>0?2:0
  const header=pair(size,feather+128*mode)+(mode===2?pair(level,0):'')
  return header+line.map(([x,y])=>pair(x,y)).join('')
}
function brushHistory(mask=''){
  const steps=['']
  if(mask){
    for(const block of mask.slice(2).split('.'))steps.push((steps.at(-1)||'1')+'.'+block)
  }
  return {steps,index:steps.length-1}
}

export function depthBrush({load,changed,toolChanged,toast}){
  const box=$('imagebox'),layer=$('depthPaint'),cursor=$('brushCursor')
  const ctx=layer.getContext('2d'),saved=document.createElement('canvas')
  const size=$('brushSize'),feather=$('brushFeather'),level=$('brushLevel')
  const actions={erase:'eraseDepth',white:'addDepth',restore:'paintDepth'}
  const shortcuts={erase:'eraser',white:'whiteBrush'}
  const frames=new Map()
  let edits=brushHistory(),key,initial='',width,height,visible=false,locked=true,tool=''
  let drag,raf,controller,timer
  const mask=()=>edits.steps[edits.index]
  const count=()=>mask()?mask().split('.').length-1:0

  function sync(disabled=locked){
    locked=disabled
    $('brushPanel').hidden=!visible
    $('clearDepth').disabled=locked||!mask()
    $('brushHistory').hidden=$('brushSettings').hidden=!tool
    $('brushTone').hidden=tool!=='white'
    $('edits').classList.toggle('painting',!!tool)
    box.classList.toggle('painting',!!tool)
    for(const [name,id] of Object.entries(actions)){
      $(id).disabled=locked||(name==='restore'&&!mask())
      $(id).setAttribute('aria-pressed',String(tool===name))
    }
    for(const [name,id] of Object.entries(shortcuts)){
      $(id).hidden=!visible
      $(id).disabled=locked
      $(id).classList.toggle('active',tool===name)
      $(id).setAttribute('aria-pressed',String(tool===name))
    }
    if(tool){
      $('brushAction').textContent=t(actions[tool])
      const label=$('brushLabel'),icon=$(actions[tool]).dataset.icon
      if(label.dataset.icon!==icon){
        label.dataset.icon=icon
        icons(label)
      }
    }
    $('strokeCount').textContent=t('strokes',count())
    $('brushUndo').disabled=locked||!edits.index
    $('brushRedo').disabled=locked||edits.index===edits.steps.length-1
    layer.hidden=!visible||(!mask()&&!drag)
  }
  function setTool(next){
    if(next===tool)return
    finish(false)
    cursor.hidden=true
    tool=next
    cursor.classList.toggle('restore',tool==='restore')
    cursor.classList.toggle('white',tool==='white')
    sync()
    toolChanged(!!tool)
  }
  function settings(){
    for(const input of [size,feather,level]){
      const percent=100*(input.valueAsNumber-input.min)/(input.max-input.min)
      input.style.setProperty('--pct',percent+'%')
      input.nextElementSibling.value=input.value+(input===size?' px':input===feather?'%':'')
    }
    const ink=gray(level.value)
    cursor.style.setProperty('--ink',ink)
    $('brushTone').style.setProperty('--ink',ink)
    cursor.style.width=100*size.valueAsNumber/width+'%'
    cursor.style.setProperty('--inset',feather.valueAsNumber*3/7+'%')
  }
  function cancelLoad(){
    clearTimeout(timer)
    controller?.abort()
  }
  function refresh(){
    cancelLoad()
    sync()
    if(!visible||!mask()){
      ctx.clearRect(0,0,layer.width,layer.height)
      return
    }
    // Preview the same depth and coverage as the final PNG and node output.
    controller=new AbortController()
    const {signal}=controller
    timer=setTimeout(async()=>{
      try{
        const blob=await load(mask(),signal)
        const bitmap=await createImageBitmap(blob)
        if(!signal.aborted){
          ctx.clearRect(0,0,width,height)
          ctx.drawImage(bitmap,0,0)
        }
        bitmap.close()
      }catch(error){
        if(!signal.aborted)toast(error.message||t('badMask'))
      }
    },45)
  }
  function frame(next,dimensions,depth){
    if(next===key&&depth===visible)return
    finish(false)
    if(!depth)setTool('')
    const wasEmpty=edits.steps.length===1,wasVisible=visible
    visible=depth
    if(next!==key){
      if(key&&mask()&&!frames.has(next))toast(t('frameChanged'))
      key=next
      edits=frames.get(key)||brushHistory(initial)
      if(initial)frames.set(key,edits)
      initial=''
      // Camera drags normally have no strokes and need no canvas work.
      if(wasVisible===visible&&wasEmpty&&edits.steps.length===1&&width===dimensions.width&&height===dimensions.height)return
      width=dimensions.width
      height=dimensions.height
      cursor.hidden=true
      settings()
      ctx.clearRect(0,0,layer.width,layer.height)
    }
    if(visible&&(layer.width!==width||layer.height!==height)){
      layer.width=width
      layer.height=height
    }
    refresh()
  }
  function open(value){
    if(value&&(value.length>5600||!/^1(?:\.(?:[\w-]{4}){2,}){1,128}$/.test(value)))throw Error(t('badMask'))
    setTool('')
    frames.clear()
    key=null
    initial=value||''
  }
  function record(value){
    edits.steps.length=edits.index+1
    edits.steps.push(value)
    edits.index++
    frames.set(key,edits)
    if(!value&&tool==='restore')setTool('erase')
    refresh()
    changed()
  }
  function undo(delta){
    if(drag){finish(false);return}
    if(locked||!Object.hasOwn(edits.steps,edits.index+delta))return
    edits.index+=delta
    if(!mask()&&tool==='restore')setTool('erase')
    refresh()
    changed()
  }

  // While drawing, composite one rounded path over the previous mask. Repeated
  // pointer events at the same pixel should never harden a soft edge.
  function draw(){
    raf=0
    const {size,feather,level,points}=drag
    const sigma=size*feather/1400
    ctx.clearRect(0,0,width,height)
    ctx.drawImage(saved,0,0)
    ctx.save()
    ctx.globalCompositeOperation=level===null?'destination-out':'source-over'
    if(level!==null)ctx.strokeStyle=gray(level)
    ctx.lineCap=ctx.lineJoin='round'
    ctx.lineWidth=2*Math.round(size/2-3*sigma)+1
    if(sigma)ctx.filter='blur('+sigma+'px)'
    ctx.beginPath()
    ctx.moveTo(...points[0])
    for(const p of points)ctx.lineTo(...p)
    ctx.stroke()
    ctx.restore()
  }
  function position(e){
    const rect=box.getBoundingClientRect()
    const u=(e.clientX-rect.left)/rect.width,v=(e.clientY-rect.top)/rect.height
    const outside=u<0||u>1||v<0||v>1
    cursor.hidden=e.pointerType==='touch'||outside
    cursor.style.left=100*u+'%'
    cursor.style.top=100*v+'%'
    return {outside,point:[
      Math.round(Math.max(0,Math.min(width-1,u*width))),
      Math.round(Math.max(0,Math.min(height-1,v*height)))
    ]}
  }
  function sample(e,last=false){
    const {point:p,outside}=position(e)
    const prev=drag.points.at(-1)
    const distance=prev?Math.hypot(p[0]-prev[0],p[1]-prev[1]):Infinity
    if(distance>=1&&(last||outside||distance>=drag.size/15)){
      drag.points.push(p)
      if(!raf)raf=requestAnimationFrame(draw)
    }
    // Stop at the first exit instead of smearing the stroke along the frame.
    if(outside&&!last)finish(true)
  }
  function finish(save){
    if(!drag)return
    const stroke=drag
    cancelAnimationFrame(raf)
    if(save)draw()
    raf=0
    drag=null
    if(box.hasPointerCapture(stroke.id))box.releasePointerCapture(stroke.id)
    if(save){
      const value=(mask()||'1')+'.'+strokeData(stroke)
      if(value.length<=5600&&count()<128){
        record(value)
        return
      }
      toast(t('brushLimit'))
    }
    ctx.clearRect(0,0,width,height)
    ctx.drawImage(saved,0,0)
    refresh()
  }
  box.addEventListener('pointerdown',e=>{
    if(!tool||locked||e.button!==0||!e.isPrimary||drag)return
    e.preventDefault()
    if(!$('still').naturalWidth||$('still').style.opacity!=='1')return
    cancelLoad()
    saved.width=width
    saved.height=height
    saved.getContext('2d').drawImage(layer,0,0)
    box.setPointerCapture(e.pointerId)
    drag={id:e.pointerId,size:size.valueAsNumber,feather:feather.valueAsNumber,
      level:tool==='restore'?null:tool==='white'?level.valueAsNumber:0,points:[]}
    layer.hidden=false
    sample(e)
  })
  box.addEventListener('pointermove',e=>{
    if(!tool||!e.isPrimary)return
    if(e.pointerId===drag?.id)sample(e)
    else position(e)
  })
  box.addEventListener('pointerup',e=>{
    if(e.pointerId===drag?.id){sample(e,true);finish(true)}
  })
  box.addEventListener('pointerleave',()=>{cursor.hidden=true})
  for(const type of ['pointercancel','lostpointercapture']){
    box.addEventListener(type,e=>{if(e.pointerId===drag?.id)finish(false)})
  }
  window.addEventListener('blur',()=>{cursor.hidden=true;finish(false)})
  window.addEventListener('keydown',e=>{
    if(!tool||e.isComposing||$('reference').open)return
    const key=e.key.toLowerCase()
    if(key==='escape'){
      e.preventDefault();e.stopPropagation()
      if(drag)finish(false)
      else setTool('')
    }else if((e.ctrlKey||e.metaKey)&&(key==='z'||key==='y')&&!e.target.matches('textarea,input:not([type=range])')){
      e.preventDefault();e.stopPropagation()
      undo(key==='y'||e.shiftKey?1:-1)
    }
  },true)
  for(const [name,id] of Object.entries(shortcuts))$(id).onclick=()=>setTool(tool===name?'':name)
  for(const [name,id] of Object.entries(actions))$(id).onclick=()=>setTool(name)
  $('clearDepth').onclick=()=>record('')
  $('brushUndo').onclick=()=>undo(-1)
  $('brushRedo').onclick=()=>undo(1)
  $('brushDone').onclick=()=>setTool('')
  size.oninput=feather.oninput=level.oninput=settings
  return {
    open,frame,sync,mask,
    get active(){return !!tool},
    get drawing(){return !!drag},
    exit:()=>setTool(''),
    resize(delta){
      if(drag)return
      size.valueAsNumber=size.valueAsNumber-Math.sign(delta)*Math.max(2,Math.round(size.valueAsNumber/20)*2)
      settings()
    }
  }
}
