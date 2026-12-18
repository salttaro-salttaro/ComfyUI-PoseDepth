import { t } from './i18n.js'
import * as T from './vendor/three.module.js'
const $=id=>document.getElementById(id)
const rad=Math.PI/180
export function setFrame(width,height,view){
 const stage=$('stage'),size=width+' × '+height
 if(stage.dataset.size===size)return
 stage.dataset.size=size
 stage.style.setProperty('--aspect',width/height)
 $('size').textContent=$('metaSize').textContent=size
 view?.resize()
}
function world([x,y,z]){return new T.Vector3(x,z,-y)}
export function cameraDragStart(state,e,frame){
 const {width,height}=frame.getBoundingClientRect()
 const panning=e.button===2||e.shiftKey||$('pan').classList.contains('active')
 return {...state,x:e.clientX,y:e.clientY,width,height,panning}
}
export function dragCamera(drag,e){
 const r=(drag.roll||0)*rad,dx=e.clientX-drag.x,dy=e.clientY-drag.y
 if(drag.panning)return {pan:drag.pan+100*dx/drag.width,panY:drag.panY+100*dy/drag.height}
 // Express the pointer displacement in the unrolled orbit axes.
 const across=dx*Math.cos(r)+dy*Math.sin(r),down=dy*Math.cos(r)-dx*Math.sin(r)
 return {yaw:((drag.yaw-across*.45+180)%360+360)%360-180,pitch:drag.pitch+down*.27}
}
export function viewport(state,change){
 const stage=$('stage'),canvas=$('clay'),gate=$('gate'),rig=$('rig')
 const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true,powerPreference:'high-performance'})
 const ortho=new T.OrthographicCamera(-1,1,1,-1,.05,30)
 const lens=new T.PerspectiveCamera(40,1,.05,300)
 let camera=ortho
 const scene=new T.Scene()
 const mat=new T.MeshStandardMaterial({color:0xeee9df,roughness:.77,metalness:.035,side:T.DoubleSide})
 const hemi=new T.HemisphereLight(0xdfe6fc,0xbcb0a8,.63)
 scene.add(hemi)
 const key=new T.DirectionalLight(0xfff4eb,3.05)
 scene.add(key)
 renderer.shadowMap.enabled=true
 renderer.shadowMap.type=T.PCFShadowMap
 renderer.shadowMap.autoUpdate=false
 key.castShadow=true
 key.target.position.set(0,.94,0)
 scene.add(key.target)
 Object.assign(key.shadow.camera,{near:.3,far:13,left:-1,right:1,top:1.2,bottom:-1.2})
 key.shadow.camera.updateProjectionMatrix()
 key.shadow.mapSize.set(2048,2048);key.shadow.bias=-.00025;key.shadow.normalBias=.0016;key.shadow.radius=3
 // A fixed, camera-relative direction keeps the clay surface readable at any yaw.
 const direction=new T.Vector3(-.8,.56,.52).normalize().multiplyScalar(5)
 const next=new T.Vector3()
 function aimKey(){
  next.copy(direction).applyQuaternion(camera.quaternion).add(key.target.position)
  if(next.distanceToSquared(key.position)>1e-12){
   key.position.copy(next)
   renderer.shadowMap.needsUpdate=true
  }
 }
 let mesh,saved,marks,W=0,H=0,w=0,h=0,ticking=false
 const gizmo=$('orient').getContext('2d')
 function axes(roll){
  const ctx=gizmo
  ctx.setTransform(2,0,0,2,87,87);ctx.clearRect(-44,-44,88,88)
  const data=[['X',[1,0,0],'#f0a299'],['Y',[0,1,0],'#a4d2b0'],['Z',[0,0,1],'#9dbcf4']]
  let ends=[]
  for(let [key,v,c] of data){
   const vec=world(v).applyQuaternion(camera.quaternion.clone().invert())
   // Slight oblique tilt on the navigation aid keeps X and Y distinct at eye level.
   vec.applyAxisAngle(new T.Vector3(1,0,0),-.34)
   vec.applyAxisAngle(new T.Vector3(0,0,1),-roll)
   for(let s of [-1,1])ends.push([s*vec.x*29,-s*vec.y*29,s*vec.z,c,s>0?key:''])
  }
  ends.sort((a,b)=>a[2]-b[2])
  for(let [x,y,z,c,label] of ends){
   ctx.strokeStyle=c;ctx.globalAlpha=label?.9:.36;ctx.lineWidth=1.45
   ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(x,y);ctx.stroke();ctx.beginPath();ctx.arc(x,y,label?7.3:3,0,Math.PI*2);ctx.fillStyle=c;ctx.fill()
   if(label){ctx.font='bold 10px Arial';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillStyle='#18232a';ctx.fillText(label,x,y+.5)}
  }
  ctx.globalAlpha=1
 }
 function screen(pos){
  const p=world(pos).project(camera)
  return [(1+p.x)*W/2,(1-p.y)*H/2]
 }
 function skeleton(){
  const editing=rig.classList.contains('editable')
  if(!marks||!(editing||$('bones').classList.contains('active'))){rig.replaceChildren();return}
  const xy={},paths=[]
  const chain=(...names)=>{
   const points=[]
   for(const name of names){
    if(!marks[name])continue
    xy[name]??=screen(marks[name])
    points.push(xy[name].join(' '))
   }
   if(points.length>1)paths.push('M'+points.join('L'))
  }
  if(editing)chain('nose','neck')
  for(const side of ['left_','right_']){
   chain('neck',side+'shoulder',side+'elbow',side+'wrist')
   chain(side+'hip',side+'knee',side+'ankle',...(editing?[side+'toe']:[]))
  }
  chain('left_hip','right_hip')
  if(marks.left_hip&&marks.right_hip&&xy.neck){
   const spine=marks.left_hip.map((v,i)=>(v+marks.right_hip[i])/2)
   paths.push('M'+xy.neck.join(' ')+'L'+screen(spine).join(' '))
  }
  let drawing='<path d="'+paths.join(' ')+'"/>'
  for(const [key,[x,y]] of Object.entries(xy)){
   const selected=key===rig.dataset.selected
   drawing+='<circle data-joint="'+key+'" class="'+(selected?'selected':'')+'" cx="'+x+'" cy="'+y+'" r="'+(selected?9:editing?7.5:6.5)+'"/>'
  }
  rig.innerHTML=drawing
 }
 function draw(){
  ticking=false
  if(!W||!H)return
  const a=state.yaw*rad,p=state.pitch*rad,roll=(state.roll||0)*rad
  // The field of view belongs to the export gate. The surrounding viewport
  // shows additional space on each side of that same projection.
  const slope=Math.tan((state.fov||0)*rad/2)
  const distance=slope?state.span/(2*slope):5.9
  if(slope){
   camera=lens
   lens.fov=2*Math.atan(slope*H/h)/rad
  }else{
   camera=ortho
   const vertical=state.span*H/h,side=vertical*W/H
   Object.assign(ortho,{left:-side/2,right:side/2,bottom:-vertical/2,top:vertical/2})
  }
  camera.position.set(Math.sin(a)*Math.cos(p)*distance,state.aim+Math.sin(p)*distance,Math.cos(a)*Math.cos(p)*distance)
  // Keep the yaw-defined horizontal axis even when looking along world up.
  camera.rotation.set(-p,a,0,'YXZ')
  aimKey()
  axes(roll)
  camera.rotateZ(roll)
  camera.updateMatrixWorld()
  // Move the projection window opposite to the drag. The percentages refer
  // to the export frame, not the larger view that includes the gutters.
  camera.setViewOffset(W,H,-state.pan*w/100,-state.panY*h/100,W,H)
  const ground=new T.Vector3(0,.021,0).project(camera)
  $('shadow').hidden=Math.abs(ground.z)>1
  $('shadow').style.left=((1+ground.x)*W*.5)+'px'
  $('shadow').style.top=((1-ground.y)*H*.5)+'px'
  $('shadow').style.rotate=roll+'rad'
  $('shadow').style.width=(h*.93/state.span)+'px'
  $('shadow').style.opacity=state.pitch< -5?.25:1
  renderer.render(scene,camera);skeleton()
 }
 function update(){if(!ticking){ticking=true;requestAnimationFrame(draw)}}
 function resize(){
  W=stage.clientWidth;H=stage.clientHeight
  const aspect=Number(stage.style.getPropertyValue('--aspect'))||768/1376
  // Reserve both side gutters around the centered frame, including on tablets.
  const margin=matchMedia('(max-width:760px)').matches?104:matchMedia('(max-width:1030px)').matches?114:165
  h=Math.min(H*.895,(W-margin)/aspect)
  h=Math.max(50,h)
  w=h*aspect
  stage.style.setProperty('--gateH',h+'px')
  renderer.setPixelRatio(Math.min(1.8,Math.max(1.25,devicePixelRatio)))
  renderer.setSize(W,H,false);update()
 }
 new ResizeObserver(resize).observe(stage);resize()
 let drag=null
 canvas.oncontextmenu=e=>e.preventDefault()
 canvas.onpointerdown=e=>{
  canvas.setPointerCapture(e.pointerId)
  drag=cameraDragStart(state,e,gate)
 }
 canvas.onpointermove=e=>{
  if(!drag)return
  change(dragCamera(drag,e))
 }
 canvas.onlostpointercapture=()=>{drag=null}
 canvas.onwheel=e=>{
  e.preventDefault()
  if(!stage.classList.contains('dragJoint'))change({span:state.span*Math.exp(Math.sign(e.deltaY)*.055)})
 }
 rig.oncontextmenu=canvas.oncontextmenu
 rig.onwheel=canvas.onwheel
 rig.addEventListener('pointerdown',e=>{
  if(e.button===2||e.shiftKey)canvas.onpointerdown(e)
 })
 function display(geometry,points){
  if(!mesh){
   mesh=new T.Mesh(geometry,mat);mesh.castShadow=mesh.receiveShadow=true
   scene.add(mesh)
  }else{
   if(mesh.geometry!==saved.geometry)mesh.geometry.dispose()
   mesh.geometry=geometry
  }
  marks=points;renderer.shadowMap.needsUpdate=true
  update()
 }
 function setMesh(buf,points){
  // Temporary meshes have the same binary layout followed by the moved joints.
  const [nv,ni]=new Uint32Array(buf,0,2)
  const end=8+12*nv+4*ni
  if(!points&&buf.byteLength>end){
   points=JSON.parse(new TextDecoder().decode(new Uint8Array(buf,end)))
  }else if(!points||buf.byteLength!==end)throw Error(t('badMesh'))
  const geo=new T.BufferGeometry()
  geo.setAttribute('position',new T.BufferAttribute(new Float32Array(buf,8,nv*3),3))
  geo.setIndex(new T.BufferAttribute(new Uint32Array(buf,8+nv*12,ni),1))
  geo.rotateX(-Math.PI/2);geo.computeVertexNormals()
  display(geo,points)
  if(buf.byteLength===end){
   saved?.geometry.dispose()
   saved={geometry:geo,points}
  }
 }
 function restoreMesh(){
  if(saved&&mesh.geometry!==saved.geometry)display(saved.geometry,saved.points)
 }
 return {update,resize,setMesh,restoreMesh}
}
