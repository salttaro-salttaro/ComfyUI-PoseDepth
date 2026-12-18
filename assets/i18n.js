// Pair each English label with its Simplified Chinese equivalent.
const labels = {
  title: ['PoseDepth · Pose editor', 'PoseDepth · 姿势编辑器'],
  language: ['Language', '语言'],
  model: ['Mannequin', '白模'],
  depth: ['Depth', '深度图'],
  pose: ['Skeleton', '骨架图'],
  share: ['Copy link', '复制链接'],
  orbit: ['Orbit camera', '旋转相机'],
  panTool: ['Pan', '平移'],
  panToolTip: ['Pan by dragging, right-dragging or holding Shift while dragging', '平移画面，也可右键或按住 Shift 拖动'],
  panTip: ['Move right (+) or left (−) as a percentage of the frame width.', '正值向右，负值向左。按画幅宽度的百分比平移。'],
  panYTip: ['Move down (+) or up (−) as a percentage of the frame height.', '正值向下，负值向上。按画幅高度的百分比平移。'],
  bones: ['Show joints', '标出关节'],
  jointEdit: ['Drag joints', '拖动关节'],
  jointHelp: ['Drag a point to pose. Alt-drag up to bring it closer, down to move it away. Esc cancels the drag.', '拖动圆点摆姿势。按住 Alt 上拖拉近，下拖推远。Esc 取消本次拖动。'],
  jointHint: ['Drag a joint  ·  Alt-drag for depth  ·  Esc to cancel', '拖动关节　·　Alt 调整远近　·　Esc 取消'],
  jointLeft: ['Left {value}', '左{value}'],
  jointRight: ['Right {value}', '右{value}'],
  nose: ['Head', '头部'],
  neck: ['Neck', '颈部'],
  shoulder: ['shoulder', '肩'],
  elbow: ['elbow', '肘'],
  wrist: ['wrist', '手腕'],
  hip: ['hip', '髋'],
  knee: ['knee', '膝'],
  ankle: ['ankle', '脚踝'],
  toe: ['toe', '脚尖'],
  grid: ['Rule of thirds', '三分线'],
  fit: ['Fit to frame', '适应画框'],
  fitButton: ['Fit', '适应画框'],
  hint: ['Drag to orbit  ·  Scroll to zoom  ·  Right-drag to pan', '拖动旋转　·　滚轮缩放　·　右键拖动平移'],
  panHint: ['Drag to pan  ·  Scroll to zoom', '拖动平移　·　滚轮缩放'],
  drop: ['Drop the photo to estimate the pose', '松开图片，提取人物姿势'],
  empty: ['Choose a photo or open the demo', '选择一张图片，或打开示例'],
  loadingDemo: ['Opening demo…', '正在打开示例'],
  demo: ['Demo', '示例'],
  history: ['History', '编辑历史'],
  original: ['Original pose', '原始姿势'],
  undo: ['Undo', '撤销'],
  redo: ['Redo', '重做'],
  restore: ['Restore pose', '恢复原姿势'],
  source: ['Source image', '姿势来源'],
  example: ['Open demo', '打开示例'],
  showPhoto: ['View original', '查看原图'],
  upload: ['Upload, drop or paste', '上传、拖入或粘贴图片'],
  uploadSize: ['Long edge ≤ 2048 px', '横竖图自动识别 · 长边最多 2048 px'],
  uploadTip: ['Use a full-body photo of one person in JPG, PNG or WebP format. Large images are scaled down in your browser before upload. Your original file stays intact.', '建议使用单人全身图，横竖图均可。支持 JPG、PNG 和 WebP，大图会在浏览器中等比缩小后上传，原文件不变。'],
  notice: ['This server stores images and results. Anyone with the link and server access can view them.', '图片和结果保存在本服务器。能访问服务器且持有链接的人可以查看。'],
  editPose: ['Pose instructions', '用文字调整姿势'],
  sides: ['Subject’s left and right', '以人物自身为左右'],
  placeholder: ['Try “Raise right hand, left hand on hip”', '例如，举起右手，左手叉腰'],
  exampleAction: ['Use a sample instruction', '填入示例动作'],
  raiseHand: ['Raise right hand', '举起右手'],
  handHip: ['Left hand on hip', '左手叉腰'],
  armsOut: ['Extend arms to sides', '双臂平举'],
  handsKnees: ['Hands on knees', '双手搭在膝盖上'],
  lean: ['Lean forward 15°', '身体前倾15度'],
  apply: ['Apply pose', '应用动作'],
  camera: ['Camera & framing', '相机与构图'],
  reset: ['Reset', '重置'],
  lens: ['Projection', '镜头透视'],
  ortho: ['Orthographic', '正交'],
  orthoTip: ['Keep object size independent of distance.', '正交投影，远近物体比例相同。'],
  normal: ['Natural', '自然透视'],
  normalTip: ['40° vertical field of view for portraits.', '40° 垂直视场角，适合自然人像。'],
  wide: ['Wide', '广角'],
  wideTip: ['65° vertical field of view accentuates nearby hands and feet.', '65° 垂直视场角，突出靠近镜头的手脚。'],
  front: ['Front', '正面'],
  angled: ['45°', '斜侧'],
  side: ['Side', '侧面'],
  back: ['Back', '背面'],
  ccw: ['90° CCW', '逆时针 90°'],
  cw: ['90° CW', '顺时针 90°'],
  ccwTip: ['Rotate 90° counterclockwise', '画面逆时针旋转 90°'],
  cwTip: ['Rotate 90° clockwise', '画面顺时针旋转 90°'],
  zero: ['0°', '归零'],
  zeroTip: ['Reset roll only', '仅重置画面旋转'],
  roll: ['Roll', '画面旋转'],
  rollShort: ['Roll', '旋转'],
  rollTip: ['Positive values rotate clockwise. Frame orientation stays fixed.', '正值顺时针，负值逆时针。旋转不改变横竖画幅。'],
  fov: ['Field of view', '透视视角'],
  fovTip: ['Increase the vertical field of view to emphasize nearer objects. Set to 0° for orthographic projection.', '垂直视场角越大，近处的手脚越突出。0° 为正交投影。'],
  perspective: ['Perspective', '透视'],
  yaw: ['Yaw', '方位角'],
  pitch: ['Pitch', '俯仰角'],
  span: ['Frame height', '画幅高度'],
  aim: ['Aim height', '对准高度'],
  pan: ['Pan X', '横向平移'],
  panY: ['Pan Y', '纵向平移'],
  precise: ['{value} value', '{value}精确值'],
  softness: ['Softness', '轮廓柔化'],
  raw: ['Raw', '原始'],
  rawTip: ['Show unsoftened depth', '清晰的白模深度图'],
  default: ['Default', '推荐'],
  defaultTip: ['Reset softness to 15', '恢复推荐柔化值 15'],
  depthHint: ['Near white · Far dark', '近白远黑'],
  poseHint: ['Wrists included · No eyes or fingers', '保留手腕 · 不含眼睛和手指'],
  workflow: ['Workflow ↓', '示例工作流 ↓'],
  workflowTip: ['Download the ComfyUI demo workflow', '下载 ComfyUI 示例工作流'],
  format: ['Output orientation', '输出画幅'],
  portrait: ['Portrait', '竖向'],
  landscape: ['Landscape', '横向'],
  downloadDepth: ['Download depth PNG', '下载深度图 PNG'],
  downloadPose: ['Download skeleton PNG', '下载骨架图 PNG'],
  close: ['Close', '关闭'],
  restoring: ['Restoring pose…', '正在恢复姿势'],
  applying: ['Reading pose instructions…', '正在解析动作'],
  applyTip: ['Reading pose instructions. Loading a local model for a longer request can take a moment.', '正在解析动作。首次处理长句时，加载本地模型可能需要几十秒。'],
  preparing: ['Preparing photo…', '正在处理图片'],
  opening: ['Opening project…', '正在打开项目'],
  uploading: ['Uploading photo…', '正在上传图片'],
  estimating: ['Estimating 3D pose…', '正在估计三维姿势'],
  estimatingWide: ['Estimating 3D pose from landscape photo…', '正在从横图估计三维姿势'],
  queued: ['Waiting in queue…', '正在排队'],
  copied: ['Pose, camera and preview link copied.', '已复制当前姿势、机位和预览设置'],
  copyPrompt: ['Copy this project link', '请复制当前项目链接'],
  copyBrowser: ['Copy the project link from the address bar.', '请复制地址栏里的项目链接'],
  badMesh: ['Incomplete mesh data. Reload the project.', '白模数据不完整，请重新打开项目。'],
  unreachable: ['Could not reach the server. Check your connection.', '无法连接服务器，请检查网络。'],
  notFound: ['Project or revision unavailable. Check the link.', '没有找到这个项目或版本，请检查链接。'],
  notFit: ['The pose exceeds the largest frame. Try another view.', '姿势超出最大画幅，可转动视角再试。'],
  badPNG: ['Invalid preview image. Check the framing.', '没有收到有效的控制图，请检查构图。'],
  wrongSize: ['The image size does not match the frame. Reload the project.', '控制图尺寸和所选画幅不一致，请重新载入。'],
  mismatch: ['Pose revision mismatch. Refresh and try again.', '姿势版本不匹配，请刷新后重试。'],
  badPhoto: ['Cannot read this photo. Check the file or try a smaller image.', '浏览器无法读取这张图片，请检查文件是否损坏，或缩小原图后重试。'],
  tooNarrow: ['Photo too narrow. Try a full-body photo.', '图片过窄，请换一张人物全身图。'],
  memory: ['Insufficient memory to resize the image. Close other tabs and try again.', '浏览器内存不足，无法缩小图片，请关闭多余标签页后重试。'],
  compress: ['Could not compress this image. Save it as JPG and try again.', '无法压缩这张图片，请尝试另存为 JPG 后再上传。'],
  brokenLink: ['Incomplete project link. Check the link or open the demo.', '项目链接不完整，请重新打开链接或选择示例。'],
  noProject: ['Project unavailable.', '没有找到项目。'],
  unknownPose: ['Could not detect the pose. Try a full-body photo of one person.', '无法识别人物姿势，请换一张单人全身照。'],
  invalidRevision: ['Invalid pose revision. Check the link.', '姿势版本无效，请重新打开链接。'],
  missingHistory: ['Incomplete pose history. Check the link.', '姿势历史不完整，请检查链接。'],
  wrongType: ['Choose a JPG, PNG or WebP photo.', '请选择 JPG、PNG 或 WebP 图片。'],
  invalidFile: ['Choose a valid image file.', '请选择有效的图片文件。'],
  noWebGL: ['WebGL 2 is unavailable. You can still edit the depth or skeleton view.', '当前浏览器不支持 WebGL 2，可直接编辑深度图或骨架图。']
}

const key = 'pose-depth-lang'
function initialLanguage(){
  let saved
  try{ saved=localStorage.getItem(key) }catch{ /* Storage may be disabled. */ }
  for(const choice of [saved,new URLSearchParams(location.search).get('lang')]){
    if(choice==='en'||choice==='zh')return choice
  }
  return navigator.language.toLowerCase().startsWith('zh')?'zh':'en'
}
export let lang=initialLanguage()
export function t(key,value){
  const label=labels[key][lang==='zh'?1:0]
  return value===undefined?label:label.replace('{value}',value)
}
export function chooseLanguage(next){
  if(next!=='en'&&next!=='zh')return
  lang=next
  try{ localStorage.setItem(key,lang) }catch{ /* The current session still works. */ }
  if(window.parent!==window)window.parent.postMessage({type:'pose-depth-language',lang},location.origin)
}

export function localize(){
  document.documentElement.lang=lang==='zh'?'zh-CN':'en'
  document.getElementById('language').value=lang
  for(const el of document.querySelectorAll('[data-i18n]'))el.textContent=t(el.dataset.i18n)
  for(const [name,attr] of Object.entries({tip:'title',aria:'aria-label',alt:'alt',placeholder:'placeholder'})){
    for(const el of document.querySelectorAll('[data-'+name+']'))el.setAttribute(attr,t(el.dataset[name]))
  }
}
