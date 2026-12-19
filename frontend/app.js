import {GestureAgent} from './gesture-agent.js'

import {VoiceAgent, shortcuts, cameraOn, cameraOff, standby, wake} from './voice-agent.js'

const $ = id => document.getElementById(id)
const status = text => { $('status').textContent = text }
async function send(action,value='') {
  const response = await fetch('/api/command',{method:'POST',headers:{'Content-Type':'application/json'},
    signal:AbortSignal.timeout(10000),body:JSON.stringify({action,value})})
    .catch(()=>{throw Error('No reply from FastAPI. Check Chrome before repeating the command.')})
  const payload=await response.json()
  if (!response.ok) throw Error(payload.detail || 'Chrome is unavailable.')
  return payload.items || []
}

let active=null,choices=[],confirming=false,pending=null
const hand=new GestureAgent((...args)=>active?Promise.resolve():send(...args),status)

function speak(text){
  const synth=window.speechSynthesis
  const voices=synth?.getVoices()||[]
  const voice=voices.find(v=>v.localService && /^en/i.test(v.lang)) || voices.find(v=>/^en/i.test(v.lang))
  if(!synth)return
  // Do not let synthesized page content retrigger wake recognition.
  const speech=new SpeechSynthesisUtterance(text.replace(/\b(hey|hello|hi|okay|ok)\b/gi,'').slice(0,680))
  if(voice)speech.voice=voice
  speech.rate=1.03
  speech.pitch=1.05
  synth.cancel()
  synth.speak(speech)
}
const humanReplies={
  'open':'Got it, opening that for you.',
  'search':'Looking that up now.',
  'new tab':'Opening a fresh tab.',
  'close tab':'Done, closed that tab.',
  'switch':'Switching over now.',
  'back':'Going back.',
  'forward':'Moving forward.',
  'reload':'Refreshing the page.',
  'scroll down':'Scrolling down.',
  'scroll up':'Scrolling up.',
  'scroll to top':'Taking you to the top.',
  'scroll to bottom':'Taking you to the bottom.',
  'click':'Clicking that.',
  'label':'Clicking that button for you.',
  'choose':'Selecting that.',
  'reopen tab':'Bringing that tab back.',
  'bookmark':'Bookmarked this page.',
  'history':'Opening your history.',
  'downloads':'Opening downloads.',
  'new window':'Opening a new window.',
}
window.speechSynthesis?.getVoices()
function display({items,action,agent,parallel,warning}){
  if(!parallel){choices=[];$('results').replaceChildren()}
  if(action==='show controls')choices=items
  if(!items.length && !warning){$('results').hidden=true;return}
  const title=document.createElement('h2')
  title.textContent=agent+' · '+action+(parallel?' · Parallel':'')
  const list=document.createElement('ol')
  for(const item of warning?[warning]:items){
    const row=document.createElement('li')
    row.textContent=typeof item==='string'?item:item.role+' · '+item.name
    list.append(row)
  }
  $('results').append(title,list)
  $('results').hidden=false
  if(items.length && (!parallel || action==='answer')){
    const text=items.slice(0,6).map((item,i)=>action==='answer'?item:(i+1)+'. '+(item.name||item)).join('. ')
    speak(text)
  }
}
let idleReset=null
function finish(socket,message){
  if(active!==socket)return
  clearTimeout(socket?.deadline)
  clearTimeout(idleReset)
  active=null
  confirming=false
  delete document.body.dataset.busy
  $('agent').textContent='Standby'
  if(message)status(message)
  const next=pending
  pending=null
  if(!message && next && Date.now()<next.expires)return run(next.text)
  if(!message && $('status').textContent.startsWith('Sent to Chrome · ')){
    const shown=$('status').textContent
    idleReset=setTimeout(()=>{
      if(!active && $('status').textContent===shown)status(standby)
    },3500)
  }
}
function cancel(){
  pending=null
  voice.disarm()
  window.speechSynthesis?.cancel()
  if(active){
    const socket=active
    if(socket.readyState===WebSocket.OPEN)socket.send('stop')
    finish(socket,'Stopped. No more steps will run.')
    socket.close()
  }else status(standby)
}
function pause(){
  cancel()
  hand.stop()
  voice.stop('Microphone off. Reload this tab to enable voice.')
}
function run(text){
  const key=text.toLowerCase().replace(/[.,!?]+$/,'').trim()
  if(/^(stop|cancel|stop task|go to sleep)$/.test(key))return cancel()
  if(/^(pause controls|pause all|stop listening)$/.test(key))return pause()
  if(cameraOn.test(key))return hand.start()
  if(cameraOff.test(key))return hand.stop()
  if(/^(?:confirm|confirmed|yes|yeah|yep|proceed|go ahead|do it|ok|okay)$/.test(key)){
    if(!confirming || active?.readyState!==WebSocket.OPEN)return status('Nothing is waiting for confirmation.')
    confirming=false
    window.speechSynthesis?.cancel()
    active.send('confirm')
    status('Confirmed. Continuing…')
    return
  }
  if(confirming && /^(?:no|nope)$/.test(key))return cancel()
  if(active){
    if(confirming)return status('Say “Hey Meo, confirm” or “Hey Meo, cancel”.')
    if(!pending && active.quick){
      pending={text,expires:Date.now()+5000}
      return status('Next · '+text)
    }
    return status('Working. Say “Hey Meo, stop” to interrupt.')
  }
  window.speechSynthesis?.cancel()
  let steps
  try {steps=shortcuts(text,choices)}catch(error){return status(error.message)}
  choices=[]
  $('results').replaceChildren()
  $('results').hidden=true
  const ws=active=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws/task')
  ws.quick=steps.length===1
  document.body.dataset.busy='yes'
  $('agent').textContent='Coordinator'
  status('Understanding your request…')
  const watch=()=>{
    clearTimeout(ws.deadline)
    ws.deadline=setTimeout(()=>{
      if(active!==ws)return
      finish(ws,'Task timed out. Check Chrome before repeating.')
      ws.close()
    },90000)
  }
  watch()
  ws.onopen=()=>{if(ws===active)ws.send(JSON.stringify({text,steps}))}
  ws.onmessage=event=>{
    if(ws!==active)return
    watch()
    const msg=JSON.parse(event.data)
    if(msg.agent)$('agent').textContent=msg.agent
    if(msg.error)return finish(ws,msg.error)
    if(msg.done){
      ws.completed=true
      if(ws.parallel)status('Google ADK · '+ws.parallel+' parallel results'+(ws.warnings?' · Some unavailable':''))
      return
    }
    if(msg.confirm){
      pending=null
      confirming=true
      voice.arm(Date.now(),true,30000)
      status('Just checking — '+msg.confirm+' Say “yes”, “confirm”, or “no”.')
      speak('Just checking. '+msg.confirm+' Should I go ahead?')
      return
    }
    if(msg.progress)return status(msg.progress)
    if(msg.action){
      display(msg)
      if(msg.parallel){
        ws.parallel=(ws.parallel||0)+1
        if(msg.warning)ws.warnings=true
        return
      }
      ws.parallel=0
      status(msg.items.length?msg.agent+' · '+msg.action:'Sent to Chrome · '+msg.action)
      if(!msg.items.length && !msg.warning && humanReplies[msg.action])speak(humanReplies[msg.action])
    }
  }
  ws.onclose=()=>finish(ws,ws.completed?'':'Connection interrupted. Check the local server before repeating.')
}
const voice=new VoiceAgent(run,status,text=>{
  $('heard').textContent=text?'“'+text+'”':''
})
$('command').onsubmit=e=>{
  e.preventDefault()
  const command=$('prompt').value.trim().replace(wake,'')
  if(!command)return
  $('prompt').value=''
  $('prompt').blur()
  run(command)
}
$('overview').onclick=()=>run('workspace overview')
$('gestures').onclick=()=>run(hand.running?'disable gestures':'enable gestures')
$('stop').onclick=cancel
window.addEventListener('keydown',e=>{if(e.key==='Escape')pause()})
function resume(){
  if(document.visibilityState==='visible'){voice.resume();hand.resume()}
}
document.addEventListener('visibilitychange',resume)
window.addEventListener('focus',resume)
let restoreVoice=false
window.addEventListener('pagehide',()=>{
  restoreVoice=voice.enabled
  pause()
})
window.addEventListener('pageshow',event=>{
  if(event.persisted && restoreVoice)voice.start()
  resume()
})
voice.start()
