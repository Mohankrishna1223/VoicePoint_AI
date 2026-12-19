import test from 'node:test'
import assert from 'node:assert/strict'
import {VoiceAgent, cameraOn, cameraOff} from '../frontend/voice-agent.js'
import {Fingers} from '../frontend/gesture-agent.js'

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
