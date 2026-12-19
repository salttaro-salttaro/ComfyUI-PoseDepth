import { lang, t, chooseLanguage, localize } from './i18n.js'
import { icons } from './icons.js'
import { depthBrush } from './depth_brush.js'
import { viewport, setFrame, cameraDragStart, dragCamera } from './viewport.js'

const $ = id => document.getElementById(id)
const all = selector => [...document.querySelectorAll(selector)]
const limits = {
  roll:  ['roll', 0, -180, 180, '°'],
  fov:   ['fov', 40, 0, 80, '°'],
  yaw:   ['yaw', 0, -180, 180, '°'],
  pitch: ['pitch', 0, -90, 90, '°'],
  pan:   ['pan', 0, -100, 100, '%'],
  panY:  ['panY', 0, -100, 100, '%'],
  span:  ['span', 2.1, .7, 4.5, ' m'],
  aim:   ['aim', .9, .42, 1.65, ' m']
}
const initial=Object.fromEntries(Object.entries(limits).map(([k,v])=>[k,v[1]]))
const scene={...initial}
const formats={
  portrait:{width:1536,height:2048},
  landscape:{width:2048,height:1562}
}
let format='portrait',sourceFormat='portrait'
const base={rev:'base'}
const valid=id=>/^(demo|[0-9a-f]{32})$/.test(id)
const revision=rev=>/^(base|[0-9a-f]{20})$/.test(rev)
const embedded=window.parent!==window
const root=id=>'./api/photo/'+id
const asset=(id,name)=>'./photo-data/'+id+'/'+name
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
let project,view,vertices,jointDrag,mode='model',steps=[base],index=0
let rollBase
let serial=0,pending=false,toastTimer,previewTimer,previewURL,guideCache,addressTimer
const ready=()=>Boolean(project&&vertices)
const current=()=>steps[index]
const softness=()=>$('softness').valueAsNumber
const brush=depthBrush({
  toast,changed:updateAddress,
  async load(mask,signal){
    const params=new URLSearchParams({format,mask,rev:current().rev})
    return (await request(asset(project,'mask.png?'+params),{signal})).blob()
  },
  toolChanged(on){
    select($('pan'),false)
    select($('orbit'),!on)
    gestureHint()
  }
})
function guideURL(exporting=false){
  const params=new URLSearchParams({...scene,rev:current().rev})
  if(format!=='portrait')params.set('format',format)
  if(mode==='pose')return asset(project,'guide.png?'+params)
  params.set('softness',softness())
  if(exporting&&brush.mask())params.set('mask',brush.mask())
  return asset(project,'depth.png?'+params)
}

function toast(text){
  clearTimeout(toastTimer)
  $('toast').textContent=text
  $('toast').hidden=false
  toastTimer=setTimeout(()=>{ $('toast').hidden=true },3700)
}
function message(id,text=''){
  $(id).textContent=text
  $(id).hidden=!text
}
function busy(key){
  $('busy').hidden=!key
  const label=$('busy').querySelector('span')
  if(key){
    label.dataset.i18n=key
    label.textContent=t(key)
  }
}
function select(el,active){
  el.classList.toggle('active',active)
  el.setAttribute('aria-pressed',String(active))
}
async function request(url,options){
  let response
  try{
    response=await fetch(url,{...options,headers:{...options?.headers,'X-Pose-Language':lang}})
  }catch{throw Error(t('unreachable'))}
  if(!response.ok){
    const data=await response.json().catch(()=>null)
    throw Error(data?.error||t('notFound'))
  }
  return response
}
async function json(url,options){ return (await request(url,options)).json() }
function clampValues(data){
  const values={}
  for(const [k,[,,min,max,unit]] of Object.entries(limits)){
    const value=data[k]
    if(!Number.isFinite(value))continue
    const factor=unit==='°'?1:100
    values[k]=Math.round(Math.min(max,Math.max(min,value))*factor)/factor
  }
  return values
}

// At each vertex, the visible half-height is span/2 minus the distance
// toward the lens times tan(fov/2). Solve all four frame limits together.
function bounds(centered=false){
  const a=scene.yaw*Math.PI/180,p=scene.pitch*Math.PI/180
  const ca=Math.cos(a),sa=Math.sin(a),cp=Math.cos(p),sp=Math.sin(p)
  const roll=(scene.roll||0)*Math.PI/180,cr=Math.cos(roll),sr=Math.sin(roll)
  const slope=Math.tan(scene.fov*Math.PI/360)
  const {width,height}=formats[format]
  const pad=1.12,ratio=height/width
  // A horizontal shift of +10% leaves 60% to the left and 40% to the right
  // of the optical axis. Once the axis is outside the frame, allow cropping.
  const px=centered?0:scene.pan/50,py=centered?0:scene.panY/50
  const canFit=Math.abs(px)<1&&Math.abs(py)<1
  const l=canFit?ratio/(1+px):ratio,r=canFit?ratio/(1-px):ratio
  const b=canFit?1/(1-py):1,t=canFit?1/(1+py):1
  const centerX=scene.aim*cp*sr,centerY=scene.aim*cp*cr
  let top=-Infinity,bottom=-Infinity,nearest=-Infinity,required=-Infinity
  let left=-Infinity,right=-Infinity,upper=-Infinity,lower=-Infinity
  for(let i=0;i<vertices.length;i+=3){
    const x=vertices[i],y=vertices[i+1],z=vertices[i+2]
    const across=x*ca+y*sa,front=x*sa-y*ca
    const up=z*cp-front*sp,toward=front*cp+z*sp
    const offset=toward*slope
    nearest=Math.max(nearest,toward)
    // Aim follows world height. Roll changes both projected limits of that target.
    top=Math.max(top,pad*up+offset)
    bottom=Math.max(bottom,-pad*up+offset)
    const u=cr*across+sr*up,v=cr*up-sr*across
    left=Math.max(left,-pad*l*u+offset)
    right=Math.max(right,pad*r*u+offset)
    lower=Math.max(lower,-pad*b*v+offset)
    upper=Math.max(upper,pad*t*v+offset)
    const dx=u-centerX,dy=v-centerY
    required=Math.max(required,Math.max(-l*dx,r*dx,-b*dy,t*dy)+offset)
  }
  // Looking straight up or down, changing target height cannot recenter the frame.
  const aim=Math.abs(scene.pitch)===90?scene.aim:clampValues({aim:(top-bottom)/(2*pad*cp)}).aim
  const safe=(nearest+.081)*slope
  function spanAt(target){
    const dx=pad*target*cp*sr,dy=pad*target*cp*cr
    const half=Math.max(left+l*dx,right-r*dx,lower+b*dy,upper-t*dy,safe)-target*sp*slope
    return Math.ceil(200*half)/100
  }
  const tightSpan=2*(Math.max(required,safe)-scene.aim*sp*slope)
  return {
    tightSpan,inside:canFit&&tightSpan<=scene.span,
    minSpan:Math.ceil(200*(safe-scene.aim*sp*slope))/100,
    rollSpan:spanAt(scene.aim),aim,span:spanAt(aim)
  }
}
function setFormat(next,restore=false){
  rollBase=null
  const wasFull=!restore&&ready()&&bounds().inside
  format=next==='landscape'?'landscape':'portrait'
  const {width,height}=formats[format]
  setFrame(width,height,view)
  for(const button of all('#formats button'))select(button,button.dataset.format===format)
  $('still').removeAttribute('src')
  if(restore)return
  if(wasFull&&!bounds().inside)fit(false,false)
  else change({})
}
function fit(reset=false,recenter=true){
  if(!ready())return
  if(reset)Object.assign(scene,initial)
  if(recenter)Object.assign(scene,{pan:0,panY:0})
  const {aim,span}=bounds()
  change({aim,span})
  if(!bounds().inside)toast(t('notFit'))
}
function change(delta){
  const changingLens=delta.fov!==undefined&&delta.fov!==scene.fov
  const refit=changingLens&&ready()&&bounds().inside
  // Restore the starting zoom when turning back. Leave deliberate crops alone.
  if(delta.roll!==undefined&&ready()){
    rollBase??={span:scene.span,full:bounds().inside}
    scene.span=rollBase.span
  }else if(Object.keys(delta).length)rollBase=null
  Object.assign(scene,clampValues(delta))
  const justPan=(delta.pan!==undefined||delta.panY!==undefined)&&Object.keys(delta).every(k=>k==='pan'||k==='panY')
  if(ready()&&!justPan&&(refit||scene.fov||delta.roll!==undefined)){
    const frame=bounds()
    if(refit)Object.assign(scene,clampValues(frame))
    else if(delta.roll!==undefined&&rollBase.full&&!frame.inside){
      // Ease in the usual fit margin instead of jumping at the first clipped pixel.
      const overflow=frame.tightSpan-rollBase.span
      scene.span=Math.min(limits.span[3],frame.rollSpan,Math.ceil(100*(frame.tightSpan+overflow))/100)
    }
    else if(scene.span<frame.minSpan)scene.span=Math.min(limits.span[3],frame.minSpan)
  }
  updateControls()
  lensLabel()
  for(const button of all('[data-fov]'))select(button,+button.dataset.fov===scene.fov)
  $('yawLbl').textContent=scene.yaw+'°'
  $('pitchLbl').textContent=scene.pitch+'°'
  $('rollInfo').hidden=!scene.roll
  $('rollLbl').textContent=scene.roll+'°'
  for(const button of all('[data-angle]'))select(button,!scene.pitch&&+button.dataset.angle===(scene.yaw===-180?180:scene.yaw))
  if(ready())brush.frame(JSON.stringify([current().rev,format,scene]),formats[format],mode==='depth')
  if(mode==='model')view?.update()
  else if(ready())preview()
  updateAddress()
}
function updateAddress(){
  if(!embedded&&ready()&&!pending){
    // The address bar should restore the same camera even after a manual drag.
    clearTimeout(addressTimer)
    addressTimer=setTimeout(()=>history.replaceState(null,'',link()),180)
  }
}

function updateControls(){
  for(const [key,[,,min,max,unit]] of Object.entries(limits)){
    const slider=$('slide_'+key)
    slider.value=scene[key]
    slider.style.setProperty('--pct',(scene[key]-min)*100/(max-min)+'%')
    $('num_'+key).value=unit==='°'?scene[key]:scene[key].toFixed(2)
  }
}
function cameraControls(){
  for(const [key,[label,,min,max,unit]] of Object.entries(limits)){
    const row=document.createElement('div')
    row.className='axis'
    const attr=' min="'+min+'" max="'+max+'" step="'+(unit==='°'?1:.01)+'"'
    row.innerHTML='<label for="slide_'+key+'" data-i18n="'+label+'"></label><input id="slide_'+key+'" type="range"'+attr+'><span class="val"><input type="number" id="num_'+key+'"'+attr+'>'+unit+'</span>'
    if(['fov','roll','pan','panY'].includes(key))row.dataset.tip=key+'Tip'
    $('angles').append(row)
    if(key==='roll')row.after($('rollSteps'))
    const slider=$('slide_'+key), number=$('num_'+key)
    slider.oninput=()=>change({[key]:slider.valueAsNumber})
    number.onchange=()=>change({[key]:number.valueAsNumber})
    number.onkeydown=e=>{ if(e.key==='Enter')number.blur() }
  }
}
function png(url){
  if(guideCache?.url===url)return guideCache.promise
  const {width,height}=formats[format]
  const promise=request(url).then(async response=>{
    const blob=await response.blob()
    const head=await blob.slice(0,24).arrayBuffer()
    if(head.byteLength<24||new Uint8Array(head,0,8).join(',')!=='137,80,78,71,13,10,26,10')throw Error(t('badPNG'))
    const size=new DataView(head)
    if(size.getUint32(16)!==width||size.getUint32(20)!==height)throw Error(t('wrongSize'))
    return blob
  })
  guideCache={url,promise}
  promise.catch(()=>{if(guideCache?.url===url)guideCache=null})
  return promise
}
function preview(){
  clearTimeout(previewTimer)
  const url=guideURL()
  $('still').style.opacity='.45'
  previewTimer=setTimeout(async()=>{
    try{
      const blob=await png(url)
      if(mode==='model'||!ready()||url!==guideURL())return
      if(previewURL)URL.revokeObjectURL(previewURL)
      previewURL=URL.createObjectURL(blob)
      $('still').src=previewURL
      $('still').style.opacity='1'
    }catch(error){
      if(mode!=='model'&&ready()&&url===guideURL()){
        $('still').removeAttribute('src')
        toast(error.message)
      }
    }
  },140)
}
async function download(){
  if(!ready()||pending)return
  $('download').disabled=true
  try{
    const filename=mode==='pose'?'Pose':'Depth'+(softness()?'_soft'+softness():'_raw')
    const {width,height}=formats[format]
    const rotation=scene.roll?'_roll'+scene.roll:''
    const blob=await png(guideURL(true))
    const link=document.createElement('a')
    link.href=URL.createObjectURL(blob)
    link.download=filename+rotation+'_'+width+'x'+height+'.png'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),5000)
  }catch(error){toast(error.message)}
  finally{sync()}
}
function lensLabel(){
  $('lensLbl').textContent=scene.fov?t('perspective')+' '+scene.fov+'°':t('ortho')
}
function viewLabels(){
  const output=mode==='pose'?'pose':'depth'
  $('still').alt=t(output)
  $('outputHint').textContent=t(mode==='pose'?'poseHint':'depthHint')
  $('downloadLabel').textContent=t(mode==='pose'?'downloadPose':'downloadDepth')
  $('projectName').textContent=(project==='demo'?t('demo')+' · ':'')+t(mode==='model'?'model':output)
}
function show(next){
  if(next!=='model'&&$('rig').classList.contains('editable'))jointMode(false)
  if(mode!==next)$('still').removeAttribute('src')
  mode=!view&&next==='model'?'depth':next
  viewLabels()
  $('stage').classList.toggle('result',mode!=='model')
  $('imagebox').hidden=mode==='model'
  $('depthPanel').hidden=$('workflow').hidden=mode==='pose'
  $('softLevel').value=softness()
  $('softness').style.setProperty('--pct',softness()+'%')
  select($('rawDepth'),softness()===0)
  select($('softDepth'),softness()===Number($('softness').defaultValue))
  for(const button of all('[data-view]'))select(button,button.dataset.view===mode)
  change({})
}
function sync(){
  const locked=pending||!ready()
  brush.sync(locked)
  $('stage').classList.toggle('unloaded',!ready())
  $('apply').disabled=locked||!$('instruction').value.trim()
  $('instruction').disabled=locked
  $('jointEdit').disabled=locked||!view
  $('undo').disabled=$('restore').disabled=locked||!index
  $('redo').disabled=locked||index>=steps.length-1
  $('download').disabled=$('share').disabled=$('fitCam').disabled=locked
  for(const button of all('#formats button'))button.disabled=locked
  $('softness').disabled=$('rawDepth').disabled=$('softDepth').disabled=locked
  $('upload').disabled=$('example').disabled=pending
  for(const el of all('#history button,#examples button'))el.disabled=locked
  for(const el of all('#examples button'))select(el,el.textContent===$('instruction').value.trim())
}
function stepSummary(step){
  if(step.rev==='base')return t('original')
  return (lang==='en'?step.summary_en:step.summary)||step.text
}
function poseStatus(){
  const step=current()
  const warnings=lang==='en'?step.warnings_en:step.warnings
  message('status',[index?stepSummary(step):null,...(warnings||[])].filter(Boolean).join(' · '))
}
function historyBar(){
  $('history').replaceChildren()
  steps.forEach((step,i)=>{
    const b=document.createElement('button'),n=document.createElement('small'),s=document.createElement('span')
    n.textContent=String(i).padStart(2,'0')
    s.textContent=stepSummary(step)
    b.append(n,s)
    b.title=step.source==='manual'?s.textContent:step.text||s.textContent
    b.classList.toggle('future',i>index)
    select(b,i===index)
    b.onclick=()=>jump(i)
    $('history').append(b)
  })
  const btn=$('history').children[index]
  if(btn)$('history').scrollLeft=btn.offsetLeft-($('history').clientWidth-btn.clientWidth)/2
}
function projectState(includeView=false){
  const params=new URLSearchParams({lang})
  if(format!=='portrait'||sourceFormat==='landscape')params.set('format',format)
  if(current().rev!=='base')params.set('rev',current().rev)
  if(includeView&&mode!=='model')params.set('view',mode)
  if(mode==='depth'||softness()!==Number($('softness').defaultValue))params.set('softness',softness())
  if(brush.mask())params.set('mask',brush.mask())
  for(const key of Object.keys(initial))params.set(key,scene[key])
  return '?'+params+'#'+project
}
function link(){ return new URL(projectState(true),location.href).href }
async function copyLink(){
  const url=link()
  try{
    if(navigator.clipboard)await navigator.clipboard.writeText(url)
    else{
      const box=document.createElement('textarea')
      box.value=url;document.body.append(box);box.select()
      try{if(!document.execCommand('copy'))throw Error()}finally{box.remove()}
    }
    toast(t('copied'))
  }catch{
    if(embedded)return window.prompt(t('copyPrompt'),url)
    history.replaceState(null,'',url)
    toast(t('copyBrowser'))
  }
}
function begin(key){
  finishJoint()
  brush.exit()
  clearTimeout(addressTimer)
  pending=true
  message('issue');message('status')
  busy(key)
  sync()
  return ++serial
}
function finish(ticket,error){
  if(serial!==ticket)return
  pending=false
  busy()
  $('status').classList.remove('wait')
  $('apply').classList.remove('run')
  if(error){
    message('status')
    message('issue',error.message)
    toast(error.message)
  }
  sync()
}
async function loadMesh(id,rev){
  const read=async(name,kind)=>(await request(asset(id,name+'?rev='+rev)))[kind]()
  const [buffer,points]=await Promise.all([read('mesh.bin','arrayBuffer'),read('joints.json','json')])
  const [count,indices]=new Uint32Array(buffer,0,2)
  if(!count||buffer.byteLength!==8+count*12+indices*4)throw Error(t('badMesh'))
  // Three.js rotates the original position buffer in place when attaching it.
  return {buffer,points,xyz:new Float32Array(buffer,8,3*count).slice()}
}
function commit(id,mesh,entries,cursor,options={}){
  rollBase=null
  const wasFull=ready()&&bounds().inside
  const previous=project
  project=id;steps=entries;index=cursor
  vertices=mesh.xyz
  view?.setMesh(mesh.buffer,mesh.points)
  if(options.open||previous!==project){
    if(options.open)$('source').hidden=options.hasSource===false
    $('largeSource').removeAttribute('src')
    if($('source').hidden)$('referenceImage').removeAttribute('src')
    else $('referenceImage').src=asset(id,'source.png')
  }
  if(options.open){
    Object.assign(scene,initial)
    Object.assign(scene,clampValues(options.camera||{}))
    if(options.camera?.span===undefined&&options.camera?.aim===undefined)
      Object.assign(scene,clampValues(bounds(true)))
    $('instruction').value=''
  }else if(!options.keepCamera&&wasFull&&!bounds().inside){
    const {aim,span}=bounds()
    Object.assign(scene,clampValues({aim,span:Math.max(scene.span,span)}))
  }
  poseStatus()
  historyBar()
  sync()
  show(mode)
  if(!embedded){
    const push=previous&&previous!==id&&location.hash!=='#'+id
    history[push?'pushState':'replaceState'](null,'',link())
  }
}
async function jump(target){
  if(pending||!ready()||target===index||!steps[target])return
  const ticket=begin('restoring')
  try{
    const mesh=await loadMesh(project,steps[target].rev)
    const keepCamera=[current(),steps[target]].some(step=>step.source==='manual')
    if(ticket===serial)commit(project,mesh,steps,target,{keepCamera})
    finish(ticket)
  }catch(error){finish(ticket,error)}
}
function jointRequest(move,commit,signal){
  return request(root(project)+'/joint',{
    method:'POST',headers:{'Content-Type':'application/json'},signal,
    body:JSON.stringify({rev:current().rev,...scene,...move,commit})
  })
}

async function apply(move=null){
  const text=$('instruction').value.trim()
  if((!move&&!text)||pending||!ready())return
  const ticket=begin(move?null:'applying')
  if(!move){
    $('apply').classList.add('run')
    $('status').classList.add('wait')
    message('status',t('applyTip'))
  }
  try{
    const result=move?await (await jointRequest(move,true)).json():await json(root(project)+'/edit',{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({rev:current().rev,text,...scene})
    })
    if(ticket!==serial)return
    if(!valid(result.id)||!revision(result.rev)||result.parent!==current().rev)throw Error(t('mismatch'))
    const mesh=await loadMesh(result.id,result.rev)
    if(ticket!==serial)return
    const entries=[...steps.slice(0,index+1),result]
    commit(result.id,mesh,entries,index+1,{keepCamera:!!move})
    if(!move)$('instruction').value=''
    finish(ticket)
  }catch(error){
    if(move&&ticket===serial){
      view.restoreMesh()
      finish(ticket)
      poseStatus()
      toast(error.message)
    }else finish(ticket,error)
  }
}

const maxUploadBytes=12*1024*1024
const maxUploadEdge=2048

// Natural size and drawImage both honour EXIF orientation. Keep the original
// bytes for small photos, which the server already orients and composites.
async function prepareUpload(file){
  const image=new Image()
  const url=URL.createObjectURL(file)
  const canvas=document.createElement('canvas')
  try{
    image.src=url
    try{await image.decode()}
    catch{throw Error(t('badPhoto'))}
    const width=image.naturalWidth,height=image.naturalHeight
    const scale=Math.min(1,maxUploadEdge/Math.max(width,height))
    if(scale===1&&file.size<=maxUploadBytes)return file

    canvas.width=Math.round(width*scale)
    canvas.height=Math.round(height*scale)
    if(!canvas.width||!canvas.height)throw Error(t('tooNarrow'))
    const context=canvas.getContext('2d',{alpha:false})
    if(!context)throw Error(t('memory'))
    context.fillStyle='#fff'
    context.fillRect(0,0,canvas.width,canvas.height)
    context.imageSmoothingQuality='high'
    context.drawImage(image,0,0,canvas.width,canvas.height)
    const encode=(type,quality)=>new Promise(resolve=>canvas.toBlob(resolve,type,quality))
    let blob=await encode('image/png')
    if(!blob||blob.size>maxUploadBytes)blob=await encode('image/jpeg',.94)
    if(!blob?.size||blob.size>maxUploadBytes)throw Error(t('compress'))
    return blob
  }finally{
    image.removeAttribute('src')
    URL.revokeObjectURL(url)
    canvas.width=canvas.height=0
  }
}

async function open(id,file,params=new URLSearchParams()){
  const ticket=begin(file?'preparing':'opening')
  $('reference').close()
  try{
    if(!file&&!valid(id))throw Error(t('brokenLink'))
    if(file){
      file=await prepareUpload(file)
      if(ticket!==serial)return
      busy('uploading')
    }
    let data=file
      ?await json('./api/photo',{method:'POST',headers:{'Content-Type':file.type},body:file})
      :await json(root(id))
    if(!valid(data.id))throw Error(t('noProject'))
    while(ticket===serial&&!['done','error'].includes(data.phase)){
      busy(data.phase==='estimate'?(data.source_width>data.source_height?'estimatingWide':'estimating'):'queued')
      await wait(950)
      if(ticket!==serial)return
      data=await json(root(data.id))
    }
    if(ticket!==serial)return
    if(data.phase==='error')throw Error(data.error||t('unknownPose'))
    const rev=params.get('rev')||'base'
    if(!revision(rev))throw Error(t('invalidRevision'))
    const [mesh,historyData]=await Promise.all([
      loadMesh(data.id,rev),
      rev==='base'?{entries:[]}:json(root(data.id)+'/history?rev='+rev)
    ])
    if(ticket!==serial)return
    const entries=[base,...historyData.entries]
    if(entries.at(-1).rev!==rev)throw Error(t('missingHistory'))
    const shot=data.shots?.find(s=>s.id===params.get('shot')&&s.phase==='done')
    const overrides=Object.fromEntries(Object.keys(initial).filter(k=>params.has(k)).map(k=>[k,Number(params.get(k))]))
    const camera=shot||Object.keys(overrides).length?{...shot?.scene,...overrides}:null
    // Existing saved camera links predate the perspective control.
    if(camera&&camera.fov===undefined&&(shot||params.has('span')||params.has('aim')))camera.fov=0
    sourceFormat=data.source_width>data.source_height?'landscape':'portrait'
    const requested=params.get('format')
    setFormat(Object.hasOwn(formats,requested)?requested:sourceFormat,true)
    $('source').dataset.size=data.source_width+' × '+data.source_height
    sourceTitle()
    brush.open(params.get('mask'))
    commit(data.id,mesh,entries,entries.length-1,{open:true,camera,hasSource:data.has_source})
    finish(ticket)
  }catch(error){finish(ticket,error)}
}
function upload(file){
  if(!file||pending)return
  if(!['image/jpeg','image/png','image/webp'].includes(file.type))return toast(t('wrongType'))
  if(!file.size)return toast(t('invalidFile'))
  open(null,file)
}
function sourceTitle(){
  $('source').title=t('showPhoto')+($('source').dataset.size?' · '+$('source').dataset.size:'')
}
function gestureHint(){
  const key=$('pan').classList.contains('active')?'panHint':'hint'
  $('hint').textContent=t(brush.active?'brushHint':$('rig').classList.contains('editable')?'jointHint':key)
}
function jointMode(on){
  finishJoint()
  $('jointEdit').setAttribute('aria-checked',String(on))
  $('jointHelp').hidden=!on
  $('rig').classList.toggle('editable',on)
  $('bones').disabled=on
  $('jointLabel').hidden=true
  if(on&&mode!=='model')show('model')
  gestureHint()
  view?.update()
}
function jointLabel(name){
  if(!name){$('jointLabel').hidden=true;return}
  const [side,part]=name.split('_')
  const label=part?t(side==='left'?'jointLeft':'jointRight',t(part)):t(name)
  $('jointLabel').textContent=label
  $('jointLabel').hidden=false
}
function movement(drag,e){
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y
  if(Math.hypot(drag.depth?0:dx,dy)<3)return null
  return {joint:drag.joint,depth:drag.depth,dx:dx/drag.height,dy:dy/drag.height}
}
function queuePreview(drag){
  // One request at a time, at most 30 previews/s, always taking the latest move.
  if(drag.sending||drag.timer)return
  drag.timer=setTimeout(()=>previewJoint(drag),Math.max(0,drag.next-performance.now()))
}
async function previewJoint(drag){
  drag.timer=null
  const move=drag.move
  if(!move||drag!==jointDrag)return
  drag.sending=true
  drag.next=performance.now()+1000/30
  try{
    const response=await jointRequest(move,false,drag.controller.signal)
    const buf=await response.arrayBuffer()
    if(drag===jointDrag&&drag.move)view.setMesh(buf)
  }catch(error){
    if(drag===jointDrag){finishJoint();toast(error.message)}
  }finally{
    drag.sending=false
    if(drag===jointDrag&&drag.move&&drag.move!==move)queuePreview(drag)
  }
}
function finishJoint(save=false){
  if(!jointDrag)return
  const drag=jointDrag
  jointDrag=null
  clearTimeout(drag.timer)
  drag.controller.abort()
  if($('rig').hasPointerCapture(drag.pointer))$('rig').releasePointerCapture(drag.pointer)
  delete $('rig').dataset.selected
  $('stage').classList.remove('dragJoint')
  jointLabel()
  if(save&&drag.move)apply(drag.move)
  else view.restoreMesh()
  view.update()
}
function wireJoints(){
  const rig=$('rig')
  $('jointEdit').onclick=()=>jointMode(!rig.classList.contains('editable'))
  rig.onpointerover=e=>{if(!jointDrag)jointLabel(e.target.dataset.joint)}
  rig.onpointerout=()=>{if(!jointDrag)jointLabel()}
  rig.onpointerdown=e=>{
    const joint=e.target.dataset.joint
    if(!joint||!rig.classList.contains('editable')||e.button!==0||e.shiftKey||
       !e.isPrimary||jointDrag||pending||!ready()||mode!=='model')return
    e.preventDefault()
    rig.setPointerCapture(e.pointerId)
    jointDrag={joint,pointer:e.pointerId,x:e.clientX,y:e.clientY,depth:e.altKey,next:0,
      height:$('gate').getBoundingClientRect().height,controller:new AbortController()}
    rig.dataset.selected=joint
    $('stage').classList.add('dragJoint')
    jointLabel(joint)
    view.update()
  }
  rig.onpointermove=e=>{
    if(e.pointerId!==jointDrag?.pointer)return
    jointDrag.move=movement(jointDrag,e)
    if(!jointDrag.move)view.restoreMesh()
    else queuePreview(jointDrag)
  }
  rig.onpointerup=e=>{
    if(e.pointerId!==jointDrag?.pointer)return
    jointDrag.move=movement(jointDrag,e)
    finishJoint(true)
  }
  rig.onlostpointercapture=rig.onpointercancel=e=>{
    if(e.pointerId===jointDrag?.pointer)finishJoint()
  }
  window.addEventListener('blur',()=>finishJoint())
  window.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&jointDrag){
      e.preventDefault();e.stopPropagation();finishJoint()
    }
  },true)
}
function refreshLanguage(){
  // Update labels in place. Keep unsaved edits, camera and pending uploads intact.
  localize()
  $('stage').dataset.drop=t('drop')
  $('stage').dataset.empty=t('empty')
  $('undo').title=t('undo')+' Ctrl+Z'
  $('redo').title=t('redo')+' Ctrl+Shift+Z'
  for(const key of Object.keys(limits)){
    $('num_'+key).setAttribute('aria-label',t('precise',t(key)))
  }
  sourceTitle()
  gestureHint()
  jointLabel(jointDrag?.joint||$('rig').querySelector('circle:hover')?.dataset.joint)
  lensLabel()
  viewLabels()
  historyBar()
  if($('status').classList.contains('wait'))message('status',t('applyTip'))
  else if(!$('status').hidden)poseStatus()
  sync()
  updateAddress()
}
function wire(){
  wireJoints()
  $('language').onchange=()=>{
    chooseLanguage($('language').value)
    refreshLanguage()
  }
  for(const button of all('#formats button'))button.onclick=()=>{
    if(button.dataset.format!==format)setFormat(button.dataset.format)
  }
  for(const button of all('[data-view]'))button.onclick=()=>show(button.dataset.view)
  for(const button of all('[data-fov]'))button.onclick=()=>change({fov:+button.dataset.fov})
  for(const button of all('[data-angle]'))button.onclick=()=>change({yaw:+button.dataset.angle,pitch:0})
  for(const button of all('[data-roll]'))button.onclick=()=>{
    const step=Number(button.dataset.roll)
    const next=step?scene.roll+step:0
    change({roll:next>180?next-360:next< -180?next+360:next})
  }
  for(const id of ['pan','orbit'])$(id).onclick=()=>{
    brush.exit()
    select($('pan'),id==='pan')
    select($('orbit'),id==='orbit')
    gestureHint()
  }
  $('grid').onclick=()=>{
    $('thirds').hidden=!$('thirds').hidden
    select($('grid'),!$('thirds').hidden)
  }
  $('bones').onclick=()=>{
    const active=!$('bones').classList.contains('active')
    select($('bones'),active)
    view?.update()
  }
  $('fit').onclick=$('fitCam').onclick=()=>fit()
  $('resetCam').onclick=()=>fit(true)
  $('share').onclick=copyLink
  $('download').onclick=download
  $('softness').oninput=()=>show('depth')
  $('rawDepth').onclick=()=>{ $('softness').value=0;show('depth') }
  $('softDepth').onclick=()=>{ $('softness').value=$('softness').defaultValue;show('depth') }
  $('example').onclick=()=>open('demo')
  $('source').onclick=()=>{ $('largeSource').src=asset(project,'source.png');$('reference').showModal() }
  $('reference').onclick=()=>$('reference').close()
  $('upload').onclick=()=>$('file').click()
  $('file').onchange=e=>{upload(e.target.files[0]);e.target.value=''}
  document.ondragover=e=>{
    if(!e.dataTransfer.types.includes('Files'))return
    e.preventDefault();document.body.classList.toggle('drag',!pending)
  }
  document.ondragleave=e=>{if(!e.relatedTarget)document.body.classList.remove('drag')}
  document.ondrop=e=>{e.preventDefault();document.body.classList.remove('drag');upload(e.dataTransfer.files[0])}
  document.onpaste=e=>{
    const file=[...e.clipboardData.files].find(f=>f.type.startsWith('image/'))
    if(file){e.preventDefault();upload(file)}
  }
  for(const key of ['raiseHand','handHip','armsOut','handsKnees','lean']){
    const button=document.createElement('button')
    button.type='button';button.dataset.i18n=key;button.dataset.tip='exampleAction'
    button.onclick=()=>{
      $('instruction').value=t(key)
      $('instruction').focus({preventScroll:true})
      sync()
    }
    $('examples').append(button)
  }
  $('instruction').oninput=sync
  $('editForm').onsubmit=e=>{e.preventDefault();apply()}
  $('undo').onclick=()=>jump(index-1)
  $('redo').onclick=()=>jump(index+1)
  $('restore').onclick=()=>jump(0)
  $('history').onwheel=e=>{
    if(Math.abs(e.deltaY)>Math.abs(e.deltaX)&&$('history').scrollWidth>$('history').clientWidth){
      e.preventDefault();$('history').scrollLeft+=e.deltaY
    }
  }
  document.onkeydown=e=>{
    if(jointDrag||e.isComposing||$('reference').open||!(e.ctrlKey||e.metaKey))return
    if(e.key==='Enter'&&e.target===$('instruction')){e.preventDefault();apply();return}
    if(e.target.matches('input,textarea'))return
    const key=e.key.toLowerCase()
    if(key==='z'||key==='y'){e.preventDefault();jump(index+(key==='y'||e.shiftKey?1:-1))}
  }
  const box=$('imagebox')
  let drag
  box.oncontextmenu=e=>e.preventDefault()
  box.onpointerdown=e=>{
    if(brush.active)return
    box.setPointerCapture(e.pointerId)
    drag=cameraDragStart(scene,e,box)
  }
  box.onpointermove=e=>{
    if(!drag)return
    change(dragCamera(drag,e))
  }
  box.onlostpointercapture=()=>{drag=null}
  box.onwheel=e=>{
    e.preventDefault()
    if(brush.active)brush.resize(e.deltaY)
    else change({span:scene.span*Math.exp(Math.sign(e.deltaY)*.055)})
  }
  if(embedded){
    // The parent samples the live camera at Apply time, including the last drag.
    window.poseDepth={getState:()=>ready()&&!pending&&!jointDrag&&!brush.drawing&&$('issue').hidden?projectState():null}
  }else window.onpopstate=restoreURL
}
function restoreURL(){
  const params=new URLSearchParams(location.search)
  setFormat(params.get('format'),true)
  const slider=$('softness')
  slider.value=/^([0-9]{1,2}|100)$/.test(params.get('softness'))?params.get('softness'):slider.defaultValue
  const next=params.get('view')
  const opening=open(location.hash.slice(1)||'demo',null,params)
  show(!embedded&&['pose','depth'].includes(next)?next:'model')
  return opening
}
icons()
cameraControls()
wire()
setFormat(new URLSearchParams(location.search).get('format'),true)
try{view=viewport(scene,change)}
catch{
  $('stage').classList.add('no-webgl')
  const button=document.querySelector('[data-view="model"]')
  button.disabled=true
  button.dataset.tip='noWebGL'
  $('jointEdit').dataset.tip='noWebGL'
  $('graphicsWarning').hidden=false
}
refreshLanguage()
restoreURL()
