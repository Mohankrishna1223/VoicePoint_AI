import {GestureAgent} from './gesture-agent.js'

const aliases = {
  'open a new tab':'new tab', 'create a new tab':'new tab', 'create new tab':'new tab',
  'open new tab':'new tab', 'open tab':'new tab', 'close this tab':'close tab',
  'close current tab':'close tab', 'close the current tab':'close tab', 'close the tab':'close tab',
  'restore tab':'reopen tab', 'reopen closed tab':'reopen tab', 'go back':'back',
  'go forward':'forward', refresh:'reload', 'focus address bar':'address bar',
  'open chrome':'chrome', 'open google chrome':'chrome', 'open this':'click',
  'left click':'click', 'move to center':'center mouse', 'space bar':'space', escape:'esc',
  'control a':'select all', 'control c':'copy', 'control v':'paste','control x':'cut',
  'control f':'find','control t':'new tab','control w':'close tab','control z':'undo',
  'control l':'address bar','control r':'reload','control shift t':'reopen tab',
  'control tab':'next tab','control shift tab':'previous tab','first tab':'switch','last tab':'switch'
}
const direct = new Set(('new tab|close tab|next tab|previous tab|reopen tab|back|forward|reload|zoom in|zoom out|reset zoom|address bar|full screen|select word|select line|delete word|scroll to top|scroll to bottom|page up|page down|shift tab|copy|paste|cut|select all|undo|redo|find|enter|esc|tab|backspace|space|delete|home|end|left|right|up|down|click|right click|double click|center mouse|scroll up|scroll down|chrome|stop listening|pause controls|cancel').split('|'))

export function parseCommand(text) {
  const raw = text.trim().replace(/[.,?!]+$/,'').trim()
  const key = raw.toLowerCase().replace(/^press /,'').replace(/^ctrl /,'control ')
  const action = Object.hasOwn(aliases,key) ? aliases[key] : key
  if (direct.has(action)) return {action}
  if (action === 'switch') return {action, value:key.split(' ')[0]}
  let m = key.match(/^(switch to|go to tab|open tab|close)(?: the)? (?:tab )?(.+?)(?: tab)?$/)
  if (m) return {action:m[1] === 'close' ? 'close':'switch',value:m[2].replace(/^number /,'')}
  m = key.match(/^open (?:the )?(.+) tab$/)
  if (m) return {action:'switch',value:m[1]}
  m = raw.match(/^(open|visit|go to|type|find|search for|search|click on|click)\s+(.+)$/i)
  if (m) {
    const verb = m[1].toLowerCase()
    return {action:verb.startsWith('search')?'search':verb.startsWith('click')?'label':
      verb==='type'?'type':verb==='find'?'find text':'open',value:m[2]}
  }
  m = key.match(/^(move|drag)(?: mouse)? (left|right|up|down)(?: (\d+)(?: pixels?)?)?$/)
  if (m) return {action:m[1]+' '+m[2],value:m[3]||'100'}
  throw Error('Try “Hey Meo, new tab” or “Hey Meo, open YouTube”.')
}

const $ = id => document.getElementById(id)
const status = text => { $('status').textContent = text }
async function send(action,value='') {
  const response = await fetch('/api/command',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({action,value})})
  if (!response.ok) throw Error((await response.json()).detail || 'Chrome is unavailable.')
}

export class VoiceAgent {
  constructor(run, report) { this.run=run; this.report=report; this.until=0 }
  hear(text, now=Date.now()) {
    const match = text.trim().match(/^hey[,\s]+(?:meo|mio|me\s*oh?|meow)\b[.,!?\s]*(.*)$/i)
    if (!match && now>=this.until) return
    clearTimeout(this.sleep)
    this.until=0
    if (match && !match[1]) {
      this.until=now+8000
      this.report('Listening…')
      this.sleep=setTimeout(()=>{this.until=0;this.report('Say “Hey Meo”')},8000)
      return
    }
    this.run(match?match[1]:text)
  }
  start() {
    const Speech=window.SpeechRecognition || window.webkitSpeechRecognition
    if (!Speech) return this.report('Open this launcher in Google Chrome for voice.')
    const engine=this.engine=new Speech()
    engine.lang='en-US'
    engine.continuous=true
    engine.interimResults=false
    $('voice').setAttribute('aria-pressed','true')
    this.report('Starting microphone…')
    engine.onstart=()=>{ if(this.engine===engine && !this.until) this.report('Say “Hey Meo”') }
    engine.onresult=e=>{
      for(let i=e.resultIndex;i<e.results.length && this.engine===engine;i++){
        if(e.results[i].isFinal) this.hear(e.results[i][0].transcript)
      }
    }
    engine.onerror=e=>{
      if(this.engine===engine && e.error!=='no-speech') this.stop('Speech error · '+e.error)
    }
    const begin=()=>{
      if(this.engine!==engine) return
      try {engine.start()} catch {this.stop('Could not start the microphone.')}
    }
    engine.onend=()=>{if(this.engine===engine) this.retry=setTimeout(begin,500)}
    begin()
  }
  stop(message='Microphone off') {
    clearTimeout(this.retry)
    clearTimeout(this.sleep)
    this.until=0
    const old=this.engine
    this.engine=null
    old?.abort()
    $('voice').setAttribute('aria-pressed','false')
    this.report(message)
  }
}

if (typeof document!=='undefined') {
  const hand = new GestureAgent(send,status)
  const voice = new VoiceAgent(async text=>{
    try {
      const {action,value}=parseCommand(text)
      if(action==='stop listening') return voice.stop()
      if(action==='pause controls') return pause()
      if(action!=='cancel') await send(action,value)
      status('Say “Hey Meo”')
    } catch(error) {status(error.message)}
  },status)
  function pause(){hand.stop();voice.stop('Controls paused')}
  $('voice').onclick=()=>voice.engine?voice.stop():voice.start()
  $('camera').onclick=()=>hand.running?hand.stop():hand.start()
  $('meo').onclick=()=>{
    $('controls').hidden=!$('controls').hidden
    $('meo').setAttribute('aria-expanded',String(!$('controls').hidden))
  }
  window.addEventListener('keydown',e=>{if(e.key==='Escape') pause()})
  window.addEventListener('pagehide',pause)
}
