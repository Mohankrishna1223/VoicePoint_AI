import {VoiceAgent} from './voice-agent.js'
import {GestureAgent} from './gesture-agent.js'

const $ = s => document.querySelector(s)
const icons = {
  browser:'M3 4h18v16H3z M3 9h18 M6 6.5h.1 M9 6.5h.1',
  mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0z M5 10v2a7 7 0 0 0 14 0v-2 M12 19v3',
  hand:'M7 13V5a1.6 1.6 0 0 1 3.2 0v6-8a1.6 1.6 0 0 1 3.2 0v8-6a1.6 1.6 0 0 1 3.2 0v7-4a1.6 1.6 0 0 1 3.2 0v7a7 7 0 0 1-13 4l-4-6q-1-3 2-2l2.2 2',
  arrow:'M4 12h16m-7-7 7 7-7 7', terminal:'M4 5l6 6-6 6m8 1h8',
  shield:'M12 2l8 3v7q0 6-8 10-8-4-8-10V5z M8 12l3 3 5-6',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6',
  click:'M4 3l16 8-7 2-2 7z M14 14l6 6', scroll:'M12 3v18m-5-5 5 5 5-5M7 8l5-5 5 5',
  back:'M20 12H4m7-7-7 7 7 7', tab:'M3 4h18v16H3z M8 12h8m-4-4v8'
}
const icon = name => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+icons[name]+'"/></svg>'
document.querySelectorAll('i').forEach(el=>el.innerHTML=icon(el.dataset.icon))
const commands = [
  ['search','Search for jazz','Search Google'],
  ['browser','Open YouTube','Visit a website'],
  ['scroll','Scroll down','Move down the page'],
  ['back','Go back','Return to the previous page'],
  ['click','Open this','Click where you point'],
  ['tab','New tab','Open a fresh tab']
]
const gestures = [
  ['click','Point','Raise only your index finger'],
  ['hand','Pinch to click','Touch thumb to index and release'],
  ['scroll','Two-finger scroll','Raise two fingers and move vertically']
]
function library(index) {
  const list = $('#commands')
  list.replaceChildren()
  document.querySelectorAll('.tabs button').forEach((el,i)=>el.setAttribute('aria-pressed',i===index))
  for (const [name,title,desc] of index ? gestures : commands) {
    const tile = document.createElement(index ? 'article':'button')
    tile.className = 'tile'
    tile.innerHTML = '<i>'+icon(name)+'</i><div>'+(index?title:'“'+title+'”')+'<p>'+desc+'</p></div>'
    if (!index) tile.onclick = ()=>run(title)
    list.append(tile)
  }
}
document.querySelectorAll('.tabs button').forEach((el,i)=>el.onclick=()=>library(i))
library(0)
$('#guide').onclick = ()=>$('dialog').showModal()
$('#close').onclick = ()=>$('dialog').close()
for (const [i,h] of [8,18,29,16,36,48,24,16,31,43,25,18,35,22,13,7].entries()){
  const bar = document.createElement('span')
  bar.style.setProperty('--h',h+'px')
  bar.style.setProperty('--d',-i*.17+'s')
  $('#bars').append(bar)
}

let socket, ready=false, started, timer
const feedback = text=>$('#feedback').textContent=text
function sensor(id) {
  return (active,label)=>{
    $(id).setAttribute('aria-checked',active)
    $(id).closest('article').classList.toggle('active',active)
    $(id+'State').textContent=label
  }
}
const voice = new VoiceAgent(sensor('#voice'),feedback,run)
const hand = new GestureAgent(sensor('#hand'),blob=>{if(ready) socket.send(blob)})
function pause() {
  voice.stop()
  hand.stop()
  if (ready) socket.send('/camera-off')
}
function updateClock() {
  const seconds = Math.floor((Date.now()-started)/1000)
  $('time').textContent=[Math.floor(seconds/60),seconds%60].map(n=>String(n).padStart(2,'0')).join(':')
}
async function checkServer() {
  if (socket) return
  let online = false
  try {
    const response = await fetch('/health', {cache:'no-store',signal:AbortSignal.timeout(3500)})
    online = response.ok && (await response.json()).status === 'ok'
  } catch {}
  if (socket) return
  $('#status b').textContent = online ? 'Server ready' : 'Server offline'
  $('.stage').classList.toggle('online',online)
  $('#headline').textContent = online ? 'Ready when you are' : 'Waiting for server'
  $('#connect b').textContent = online ? 'Launch browser' : 'Retry connection'
  if (!online) feedback('Start VoicePoint on this computer. Checking again automatically…')
  else if ($('#feedback').textContent.startsWith('Start VoicePoint')) feedback('Server restored. Launch a browser to begin.')
}
checkServer()
setInterval(checkServer,5000)
function connect(after) {
  if (ready) return after()
  if (socket) return feedback('Browser is starting. Please wait.')
  $('#connect').disabled=true
  $('#status b').textContent='Connecting'
  feedback('Opening a separate browser window…')
  const url = new URL('/ws/session',location.href)
  url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  socket=new WebSocket(url)
  let error
  const timeout=setTimeout(()=>{
    error='Browser launch timed out. Try launching again.'
    socket.close()
  },30000)
  socket.onmessage=({data})=>{
    const msg=JSON.parse(data)
    if(msg.ready){
      clearTimeout(timeout)
      ready=true
      started=Date.now()
      timer=setInterval(updateClock,1000)
      $('#connect').disabled=false
      $('#connect b').textContent='End session'
      $('#status b').textContent='Connected'
      $('.stage').classList.add('online')
      $('#headline').textContent='Browser connected'
      feedback('Turn on an agent or type a command below.')
      after()
    }
    if(msg.gesture) hand.receive(msg.gesture)
    if(msg.done) feedback('Executed · '+msg.done)
    if(msg.error) feedback(msg.error)
    if(msg.fatal) error=msg.fatal
    if(msg.pause) {pause();feedback('Sensors paused')}
  }
  socket.onclose=event=>{
    clearTimeout(timeout)
    feedback(error || (ready && event.wasClean ? 'Session ended. Launch a browser to start again.' : 'Connection lost. Select Launch browser to reconnect.'))
    ready=false
    socket=null
    pause()
    clearInterval(timer)
    $('time').textContent='00:00'
    $('#connect').disabled=false
    $('#connect b').textContent='Launch browser'
    $('#status b').textContent='Checking…'
    $('.stage').classList.remove('online')
    $('#headline').textContent='Ready when you are'
    checkServer()
  }
}
function run(text) {
  if (/^pause controls[.!]?$/i.test(text)) {pause();feedback('Sensors paused');return}
  connect(()=>socket.send(text))
}
$('#connect').onclick=()=>{
  if(!ready) return connect(()=>{})
  if(confirm('End this session and close all controlled tabs?')){
    pause()
    socket.close()
  }
}
$('#voice').onclick=()=>voice.engine?voice.stop():connect(()=>voice.start())
$('#hand').onclick=()=>{
  if (!hand.token) return connect(()=>hand.start())
  hand.stop()
  socket.send('/camera-off')
}
$('form').onsubmit=e=>{
  e.preventDefault()
  const field=$('input')
  if(field.value.trim()) run(field.value.trim())
  field.value=''
}
window.addEventListener('keydown',e=>{
  if(e.key==='Escape'){pause();feedback('Sensors paused')}
})
window.addEventListener('pagehide',()=>{pause();socket?.close()})

const canvas=$('#wave'), ctx=canvas.getContext('2d')
const motion=matchMedia('(prefers-reduced-motion: reduce)')
function render(time){
  const w=canvas.clientWidth,h=canvas.clientHeight,d=Math.min(devicePixelRatio,2)
  if(canvas.width!==Math.round(w*d)||canvas.height!==Math.round(h*d)){
    canvas.width=Math.round(w*d)
    canvas.height=Math.round(h*d)
    ctx.setTransform(d,0,0,d,0,0)
  }
  ctx.clearRect(0,0,w,h)
  const t=time*.00065
  const color=ctx.createLinearGradient(0,0,w,0)
  for(const [x,c] of [[0,'#457cff33'],[.23,'#67baff'],[.5,'#7cffe3'],[.76,'#3ceacb'],[1,'#32ddd533']])color.addColorStop(x,c)
  ctx.strokeStyle=color
  ctx.globalCompositeOperation='lighter'
  for(let row=0;row<48;row++){
    const f=row/47
    ctx.beginPath()
    ctx.lineWidth=row%12===0?1.25:.65
    ctx.globalAlpha=row%12===0?.52:.19
    for(let x=0;x<=w;x+=3){
      const u=x/w
      const envelope=Math.sin(Math.PI*u)
      const a=Math.sin(12*u+f*3+t)*(.17+.11*Math.sin(t+u*5))
      const b=Math.cos(7*u-4*f-t*.8)*.12
      ctx.lineTo(x,h*(.51+(a+b)*(.27+envelope*.7)*(ready?1.1:.92)+.095*(f-.5)))
    }
    ctx.stroke()
  }
  if(!motion.matches) requestAnimationFrame(render)
}
requestAnimationFrame(render)
motion.onchange=()=>requestAnimationFrame(render)
new ResizeObserver(()=>{if(motion.matches)render(0)}).observe(canvas)
