import {createSpeaker,typeText} from './replies.js'
import {GestureAgent} from './gesture-agent.js'

import {smallTalk, VoiceAgent, shortcuts, cameraOn, cameraOff, standby, wake} from './voice-agent.js'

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
const hand=new GestureAgent((action,...args)=>{
  if(!active)return send(action,...args)
  if(action!=='point')status('Gesture paused while a task is running. Say “Hey Jarvis, stop” to interrupt.')
},status)

const speaker=createSpeaker($('reply'),$('answer'),status)
let latestReply=''
let talkBack=true
function speak(text){
  latestReply=text
  speaker.speak(text,talkBack)
}
function setTalkBack(enabled,announce=true){
  talkBack=enabled
  $('talkBack').textContent='Talk back · '+(enabled?'On':'Off')
  $('talkBack').setAttribute('aria-pressed',String(enabled))
  if(!announce)return
  try{localStorage.setItem('voicepoint.talkBack',String(enabled))}catch{}
  speak(enabled?"I'm here. I'll speak my replies out loud.":'Voice replies are off.')
}
try{setTalkBack(localStorage.getItem('voicepoint.talkBack')!=='false',false)}catch{}
$('talkBack').onclick=()=>setTalkBack(!talkBack)
$('replay').onclick=()=>speaker.speak(latestReply)
const humanReplies={
  'site home':'I clicked Home on this page.',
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
  'type':'I typed that for you.',
}
window.speechSynthesis?.getVoices()
function display({items,action,agent,parallel,warning}){
  if(!parallel){choices=[];$('results').replaceChildren()}
  if(action==='search bar' && items.length){
    $('results').hidden=true
    speak(items[0])
    return
  }
  if(agent==='Jarvis' && action==='answer' && items.length){
    $('results').hidden=true
    speak(items.join(' '))
    return
  }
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
function endConfirmation(){
  if(!confirming)return
  confirming=voice.confirming=false
  $('confirmation').hidden=true
  voice.disarm()
}
function finish(socket,message){
  if(active!==socket)return
  clearTimeout(socket?.deadline)
  clearTimeout(idleReset)
  active=null
  endConfirmation()
  delete document.body.dataset.busy
  $('agent').textContent='Standby'
  if(message){status(message);speak(message)}
  const next=pending
  pending=null
  if(!message && next && Date.now()<next.expires)return run(next.text,next.requireConfirmation)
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
  speaker.stop()
  if(active){
    const socket=active
    if(socket.readyState===WebSocket.OPEN)socket.send('stop')
    finish(socket)
    status('Stopped. No more steps will run.')
    socket.close()
  }else status(standby)
}
function pause(){
  cancel()
  hand.stop()
  voice.stop('Microphone off. Click Start voice to listen again.')
}
function run(text,requireConfirmation=false){
  const key=text.toLowerCase().replace(/[.,!?]+$/,'').trim()
  if(/^(?:talk ?back(?: to me)?|(?:turn on|enable|unmute) (?:talk ?back|voice replies)|speak to me)$/.test(key))return setTalkBack(true)
  if(/^(?:turn off|disable|mute) (?:talk ?back|voice replies)$/.test(key))return setTalkBack(false)
  if(/^(stop|cancel|stop task|go to sleep)$/.test(key))return cancel()
  if(/^(pause controls|pause all|stop listening)$/.test(key))return pause()
  if(cameraOn.test(key))return hand.start().then(()=>{
    if(hand.running)speak('The camera is on. Point with your index finger.')
    else if(voice.enabled && $('cameraState').textContent==='Off' && $('status').textContent.includes('camera'))speak($('status').textContent)
  })
  if(cameraOff.test(key)){
    hand.stop()
    return speak('Gestures are off. You can still talk to me.')
  }
  if(/^(?:confirm|confirmed|yes|yeah|yep|proceed|go ahead|do it|ok|okay)$/.test(key)){
    if(!confirming || active?.readyState!==WebSocket.OPEN)return status('Nothing is waiting for confirmation.')
    endConfirmation()
    speaker.stop()
    active.send('confirm')
    status('Confirmed. Continuing…')
    return
  }
  if(confirming && /^(?:no|nope)$/.test(key))return cancel()
  if(active){
    if(confirming)return status('Say “Jarvis, confirm” or click Confirm or Cancel.')
    if(!pending && active.quick){
      pending={text,requireConfirmation,expires:Date.now()+5000}
      return status('Next · '+text)
    }
    return status('Working. Say “Hey Meo, stop” to interrupt.')
  }
  speaker.stop()
  const vision=!requireConfirmation && $('vision').checked
  const greeting=!vision && smallTalk(key)
  if(greeting){
    status('Ready for your next command.')
    return speak(greeting)
  }
  let steps
  try {steps=requireConfirmation||vision?[]:shortcuts(text,choices)}catch(error){status(error.message);return speak(error.message)}
  if(vision)$('vision').checked=false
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
  ws.onopen=()=>{if(ws===active)ws.send(JSON.stringify({text,steps,vision}))}
  ws.onmessage=event=>{
    if(ws!==active)return
    watch()
    const msg=JSON.parse(event.data)
    if(msg.agent)$('agent').textContent=msg.agent
    if(msg.error)return finish(ws,msg.error)
    if(msg.done){
      ws.completed=true
      if(ws.parallel && !ws.answered)speak(ws.warnings?'I could only read part of your workspace.':'Your workspace overview is ready.')
      if(ws.parallel)status('Google ADK · '+ws.parallel+' parallel results'+(ws.warnings?' · Some unavailable':''))
      return
    }
    if(msg.confirm){
      pending=null
      confirming=voice.confirming=true
      voice.disarm()
      voice.arm(Date.now(),true,(msg.timeout||30)*1000)
      $('confirmation').hidden=false
      status(msg.confirm+' Say “Jarvis, confirm” or click Confirm within '+(msg.timeout||30)+' seconds.')
      speak(msg.confirm+' Should I go ahead?')
      return
    }
    if(msg.progress)return status(msg.progress)
    if(msg.action){
      display(msg)
      if(msg.action==='answer')ws.answered=true
      if(msg.parallel){
        ws.parallel=(ws.parallel||0)+1
        if(msg.warning)ws.warnings=true
        return
      }
      ws.parallel=0
      status(msg.agent==='Jarvis'?'Ready for your next question.':msg.items.length?msg.agent+' · '+msg.action:'Sent to Chrome · '+msg.action)
      if(msg.warning)speak(msg.warning)
      else if(!msg.items.length){
        const target=steps.find(step=>step.action==='open')?.value
        if(msg.action==='open' && target && /^[a-z0-9.-]{1,45}$/i.test(target))speak('Opening '+target+'.')
        else speak(humanReplies[msg.action] || 'Done.')
      }
    }
  }
  ws.onclose=()=>finish(ws,ws.completed?'':'Connection interrupted. Check the local server before repeating.')
}
function showTranscript(text){
  typeText($('heard'),text?'“'+text+'”':'')
  $('heard').scrollTop=0
  $('clearTranscript').hidden=!text
  $('voiceHint').textContent=''
}
const voice=new VoiceAgent(run,status,showTranscript,speak)
voice.isEcho=speaker.isEcho
voice.requestBulkClose=()=>run('close all tabs',true)
$('confirmTask').onclick=()=>run('confirm')
$('cancelTask').onclick=cancel
$('clearTranscript').onclick=()=>showTranscript('')
voice.hint=message=>{
  if(active || !voice.enabled || window.speechSynthesis?.speaking)return
  $('voiceHint').textContent=message
  clearTimeout(voice.hintTimer)
  voice.hintTimer=setTimeout(()=>{
    $('voiceHint').textContent=''
  },6500)
}
$('restartVoice').onclick=()=>{
  if(voice.context?.state==='suspended')return voice.resume()
  voice.stop()
  voice.start()
}
$('testVoice').onclick=()=>{
  latestReply="I'm listening."
  speaker.speak(latestReply)
}
const noiseFilter=$('noiseFilter')
try {
  const savedFilter=localStorage.getItem('voicepoint.noiseFilter')
  if(['normal','strong','max'].includes(savedFilter))noiseFilter.value=savedFilter
}catch{}
noiseFilter.onchange=()=>{
  voice.capture?.port.postMessage({filter:noiseFilter.value})
  try {localStorage.setItem('voicepoint.noiseFilter',noiseFilter.value)}catch{}
}
$('microphone').onchange=()=>{
  voice.stop()
  voice.start()
}
$('testMic').onclick=()=>{
  speaker.stop()
  voice.listenOnce(true)
}
$('speakCommand').onclick=()=>{
  speaker.stop()
  voice.listenOnce()
}
$('command').onsubmit=e=>{
  e.preventDefault()
  const typed=$('prompt').value.trim()
  if(!typed)return
  const command=typed.replace(wake,'')
  $('prompt').value=''
  $('prompt').blur()
  if(!command)return voice.hear(typed)
  showTranscript(typed)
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
window.addEventListener('pointerdown',event=>{
  if(event.target!==$('restartVoice'))voice.resume()
})
;(()=>{
  let statusWs=null
  const sendState=()=>{
    if(!statusWs || statusWs.readyState!==WebSocket.OPEN)return
    const body=document.body.dataset
    const label=$('agent')?.textContent
    statusWs.send(JSON.stringify({
      awake:Boolean(body.awake),
      busy:Boolean(body.busy),
      speaking:Boolean(body.speaking),
      label:label && label!=='Standby'?label:'Jarvis'
    }))
  }
  const connect=()=>{
    const ws=statusWs=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws/status')
    ws.onopen=sendState
    ws.onclose=()=>{if(statusWs===ws)statusWs=null;setTimeout(connect,2000)}
  }
  new MutationObserver(sendState).observe(document.body,{attributes:true,attributeFilter:['data-awake','data-busy','data-speaking']})
  new MutationObserver(sendState).observe($('agent'),{childList:true,characterData:true,subtree:true})
  connect()
})()
