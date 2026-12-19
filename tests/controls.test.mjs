import test from 'node:test'
import assert from 'node:assert/strict'
import {VoiceAgent, cameraOn, cameraOff, shortcuts} from '../frontend/voice-agent.js'
import {Fingers, GestureAgent} from '../frontend/gesture-agent.js'
import {createSpeaker} from '../frontend/replies.js'

test('Jarvis navigates history separately from site Home',()=>{
  const actions=[]
  const voice=new VoiceAgent(text=>actions.push(shortcuts(text)[0].action),()=>{})
  try {
    voice.hear('Jarvis, back to home page.',100)
    voice.hear('Forward page.',1200)
    voice.hear('Jarvis, go back to the homepage.',2000)
    voice.hear('Jarvis, move forward one page.',3000)
    voice.hear('Jarvis, click on home page.',4000)
    assert.deepEqual(actions,['back','forward','back','forward','site home'])
  } finally {voice.disarm()}
})

test('Home stays within the page unless a domain was explicitly requested',()=>{
  for(const phrase of ['click on home page','Click on the Home button.', 'open homepage']){
    assert.deepEqual(shortcuts(phrase),[{action:'site home'}])
  }
  assert.deepEqual(shortcuts('open homepage.com'),[{action:'open',value:'homepage.com'}])
})

test('short Jarvis bulk close waits for a reply, including during spoken prompts',t=>{
  const events=[]
  const voice=new VoiceAgent(text=>events.push(text),()=>{})
  voice.requestBulkClose=()=>events.push('prompt')
  voice.hear('Jarvis, close all the tabs.')
  assert.deepEqual(events,['prompt'])
  voice.confirming=true
  globalThis.speechSynthesis={speaking:true}
  t.after(()=>{delete globalThis.speechSynthesis;voice.disarm()})
  voice.hear('Should I go ahead?')
  voice.hear('Jarvis, confirm.')
  voice.hear('No, cancel.')
  assert.deepEqual(events,['prompt','confirm','cancel'])
})

test('Jarvis resolves search controls without relying on exact labels',()=>{
  const commands=[]
  const voice=new VoiceAgent(text=>commands.push(shortcuts(text)),()=>{})
  try {
    voice.hear('Jarvis, click search bar.',100)
    voice.hear('Click on the search icon',200)
    assert.deepEqual(commands,[[{action:'search bar'}],[{action:'search bar'}]])
  } finally {voice.disarm()}
})

test('spoken search keeps the language and removes only the trailing site',()=>{
  const commands=[]
  const voice=new VoiceAgent(text=>commands.push(shortcuts(text)),()=>{})
  try{
    voice.hear('Jarvis, search for Prasad Tech in Telugu. in youtube')
    assert.deepEqual(commands,[[{action:'open',value:'youtube'},{action:'search',value:'Prasad Tech in Telugu'}]])
    assert.deepEqual(shortcuts('search for songs in Telugu'),[{action:'search',value:'songs in Telugu'}])
  }finally{voice.disarm()}
})

test('separate Jarvis searches preserve the query and explicit Google override',()=>{
  const commands=[]
  const voice=new VoiceAgent(text=>commands.push(shortcuts(text)),()=>{})
  try {
    voice.hear('Jarvis, open YouTube.',100)
    voice.hear('Jarvis, search for Tom and Jerry.',20000)
    voice.hear('Jarvis, search Google for jazz.',40000)
    assert.deepEqual(commands,[
      [{action:'open',value:'YouTube'}],
      [{action:'search',value:'Tom and Jerry'}],
      [{action:'open',value:'Google'},{action:'search',value:'jazz'}]
    ])
  } finally {voice.disarm()}
})

test('a spoken reply cannot trigger itself as a command',t=>{
  const original=globalThis.window
  const spoken=[]
  globalThis.window={speechSynthesis:{getVoices:()=>[],cancel(){},speak:s=>spoken.push(s)}}
  globalThis.document={hidden:true,body:{dataset:{}}}
  globalThis.SpeechSynthesisUtterance=class {constructor(text){this.text=text}}
  t.after(()=>{
    if(original)globalThis.window=original
    else delete globalThis.window
    delete globalThis.document
    delete globalThis.SpeechSynthesisUtterance
  })
  const speaker=createSpeaker({},{dataset:{}},()=>{})
  speaker.speak('Hey Jarvis, open YouTube.')
  spoken[0].onstart()
  spoken[0].onend({})
  assert.ok(speaker.isEcho('Hey Jarvis open YouTube'))
  assert.ok(!speaker.isEcho('Hey Jarvis, new tab'))
})

test('short speech ends after 320 ms of silence, while dictation keeps its pause',async t=>{
  const clips=[]
  let Capture
  globalThis.AudioWorkletProcessor=class {
    port={postMessage:message=>{if(message instanceof Int16Array)clips.push(message)}}
  }
  globalThis.registerProcessor=(_,processor)=>{Capture=processor}
  t.after(()=>{delete globalThis.AudioWorkletProcessor;delete globalThis.registerProcessor})
  await import('../frontend/speech-capture.js')
  const capture=new Capture()
  function feed(blocks,level,target=capture){
    const block=new Float32Array(128)
    for(let i=0;i<blocks;i++){
      block.fill(level*(i%10<4 ? .35 : 1))
      target.process([[block]])
    }
  }
  feed(100,.03)
  feed(39,0)
  assert.equal(clips.length,0)
  feed(1,0)
  assert.equal(clips.length,1)
  feed(700,.03)
  feed(40,0)
  assert.equal(clips.length,1)
  feed(53,0)
  assert.equal(clips.length,1)
  feed(1,0)
  assert.equal(clips.length,2)
  const noisy=new Capture()
  const block=new Float32Array(128).fill(.007)
  for(let i=0;i<400;i++)noisy.process([[block]])
  assert.equal(clips.length,2)
  assert.equal(noisy.voiced,0)
  feed(100,.08,noisy)
  for(let i=0;i<60;i++)noisy.process([[block]])
  assert.equal(clips.length,3)
  const quiet=new Capture()
  feed(100,.004,quiet)
  feed(40,0,quiet)
  assert.equal(clips.length,3)
  quiet.port.onmessage({data:{filter:'normal'}})
  feed(100,.004,quiet)
  feed(40,0,quiet)
  assert.equal(clips.length,4)
  feed(5,.25,quiet)
  feed(60,0,quiet)
  assert.equal(clips.length,4)
  quiet.port.onmessage({data:{filter:'max'}})
  feed(100,.025,quiet)
  feed(40,0,quiet)
  assert.equal(clips.length,4)
  feed(100,.1,quiet)
  feed(40,0,quiet)
  assert.equal(clips.length,5)
})

test('Jarvis recognizes a split name or clipped greeting without acting on ambient commands',()=>{
  const commands=[]
  const voice=new VoiceAgent(text=>commands.push(...shortcuts(text)),()=>{})
  for(const phrase of ['Hey, Jar Vis — open YouTube.', 'Hey Jarves, open YouTube.', 'Jarvis, open YouTube.']){
    voice.hear(phrase,100)
    voice.disarm()
  }
  voice.hear('open YouTube',200)
  voice.hear('Jarvis close all tabs',300)
  assert.deepEqual(commands,Array(3).fill({action:'open',value:'YouTube'}))
})

test('ordinary speech appears without executing and raw words survive timeout',()=>{
  const words=[], commands=[]
  const voice=new VoiceAgent(s=>commands.push(s),()=>{},s=>words.push(s))
  voice.hear('Good morning.',100)
  voice.hear('open YouTube',200)
  assert.deepEqual(commands,[])
  voice.hear('Hey Jarves, open YouTube.',300)
  voice.disarm(true)
  voice.hear('',400)
  assert.deepEqual(words,['Good morning.','open YouTube','Hey Jarves, open YouTube.'])
  assert.deepEqual(commands,['open YouTube.'])
})

test('mic test displays a recognized command without executing it',()=>{
  const text=[]
  const voice=new VoiceAgent(()=>assert.fail('executed mic test'),()=>{},s=>text.push(s))
  voice.context={state:'running'}
  voice.capture={port:{postMessage(){}}}
  try {
    voice.listenOnce(true)
    voice.hear('Hey Jarvis, open YouTube')
    assert.equal(text.at(-1),'Hey Jarvis, open YouTube')
    assert.equal(voice.until,0)
  } finally {voice.disarm()}
})

test('Speak command clears previous audio and accepts a fresh request without a greeting',()=>{
  const commands=[]
  const voice=new VoiceAgent(text=>commands.push(text),()=>{})
  voice.context={state:'running'}
  let reset=false
  voice.capture={port:{postMessage:data=>{reset=data.reset}}}
  const old={id:voice.windowId}
  try {
    voice.listenOnce()
    voice.hear('new tab',Date.now(),old)
    voice.hear('open YouTube')
    assert.ok(reset)
    assert.deepEqual(commands,['open YouTube'])
  } finally {voice.disarm()}
})

test('YouTube opens once even when Whisper splits the wake and command during playback',t=>{
  const actions=[]
  const voice=new VoiceAgent(text=>actions.push(...shortcuts(text)),()=>{})
  t.after(()=>{voice.disarm();delete globalThis.speechSynthesis})
  voice.hear('Hey Jarvis.',100)
  globalThis.speechSynthesis={speaking:true}
  voice.hear("I'm listening.",500)
  voice.hear('Open YouTube.',900)
  assert.deepEqual(actions,[{action:'open',value:'YouTube'}])
})

test('delayed transcription preserves a valid wake but respects explicit cancellation',()=>{
  const actions=[]
  const voice=new VoiceAgent(text=>actions.push(...shortcuts(text)),()=>{})
  try {
    voice.hear('Hey Jarvis',100)
    const captured={id:voice.windowId,armed:true,follow:false}
    voice.disarm(true)
    voice.hear('Open YouTube.',8200,captured)
    voice.disarm()
    voice.hear('Open YouTube.',8300,captured)
    assert.deepEqual(actions,[{action:'open',value:'YouTube'}])
  } finally {voice.disarm()}
})

test('Jarvis acknowledges once per wake and skips greetings for inline commands',()=>{
  const commands=[], replies=[]
  const voice=new VoiceAgent(text=>commands.push(text),()=>{},undefined,text=>replies.push(text))
  try {
    voice.hear('Hey Jarvis!',100)
    voice.hear('Hey Jarvis',250)
    voice.hear("I'm listening.",1300)
    voice.hear('open YouTube',2000)
    voice.hear('Hey Jarvis, new tab',3000)
    assert.deepEqual(commands,['open YouTube','new tab'])
    assert.deepEqual(replies,["I'm listening."])
    voice.hear('Hey Jarvis',4000)
    voice.hear('Hey Jarvis',13000)
    assert.equal(replies.length,3)
  } finally {voice.disarm()}
})

test('portal pinch activates the pointed control once and ignores empty space',t=>{
  const calls=[]
  const agent=Object.create(GestureAgent.prototype)
  agent.status=message=>calls.push(message)
  const button={matches:()=>false,focus:()=>calls.push('focus'),click:()=>calls.push('click')}
  const input={...button,focus:()=>calls.push('input focus')}
  t.after(()=>{delete globalThis.document})
  globalThis.document={elementFromPoint:(x,y)=>({
    closest:()=>y===30 ? (x===10 ? button : input) : null
  })}
  agent.clickPortal(10,30)
  agent.clickPortal(20,30)
  agent.clickPortal(10,50)
  assert.deepEqual(calls,['focus','click','input focus','click','Point at a button or field, then pinch.'])
})

test('gesture agent requires an explicit command and leaves voice available',()=>{
  const events=[]
  const voice=new VoiceAgent(text=>{
    const key=text.replace(/[.,!?]+$/,'')
    events.push(cameraOn.test(key)?'on':cameraOff.test(key)?'off':key)
  },()=>{})
  try {
    voice.hear('start the gesture agent',100)
    voice.hear('Hey Jarvis, open YouTube',200)
    voice.hear('start the gesture agent.',300)
    voice.hear('stop gesture agent',400)
    voice.hear('new tab',500)
    voice.hear('Hey Jarvis, activate the gesture agent',15000)
    voice.hear('Hey Jarvis, deactivate the gesture agent',30000)
    assert.deepEqual(events,['open YouTube','on','off','new tab','on','off'])
    assert.equal(cameraOn.test('search for gesture agent'),false)
  } finally {voice.disarm()}
})

test('shortcuts renew follow-up, ambient speech and expired commands are ignored',()=>{
  const commands=[]
  const voice=new VoiceAgent(text=>commands.push(text),()=>{})
  try {
    voice.hear('new tab',100)
    voice.hear('Hello Meo open YouTube',200)
    voice.hear('type private notes',400)
    voice.hear('close this tab',11000)
    voice.hear('start hand tracking',21000)
    voice.hear('new tab',34000)
    voice.hear('OK Meo new tab',35000)
    assert.deepEqual(commands,['open YouTube','close this tab','start hand tracking','new tab'])
  } finally {voice.disarm()}
})

test('a relaxed hand points, a deliberate pinch clicks once and hand loss resets',()=>{
  const p=Array.from({length:21},()=>[.5,.6])
  p[0]=[.5,.9]
  p[4]=[.2,.6]
  p[8]=[.5,.25]
  p[20]=[.7,.3]
  const hand=new Fingers()
  assert.ok(hand.update(p,0).point)
  p[20]=[.5,.7]
  hand.update(p,50)
  hand.update(p,100)
  p[4]=p[8]
  assert.equal(hand.update(p,150).action,'click')
  assert.equal(hand.update(p,200).action,undefined)
  assert.deepEqual(hand.update([],250),{})
  assert.equal(hand.update(p,300).action,undefined)
})

test('Jarvis and Jarvix request parallel observations without a planner',async()=>{
  const {shortcuts}=await import('../frontend/voice-agent.js')
  const commands=[]
  const voice=new VoiceAgent(text=>commands.push(shortcuts(text).map(s=>s.action)),()=>{})
  try {
    voice.hear('Hey Jarvis, workspace overview.')
    voice.hear('Hey Jarvix, list tabs and show controls')
    assert.deepEqual(commands,[['list tabs','read page','show controls'],['list tabs','show controls']])
  } finally {voice.disarm()}
})
