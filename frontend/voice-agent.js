import {GestureAgent} from './gesture-agent.js'

const aliases = {
  'open a new tab':'new tab', 'create a new tab':'new tab', 'create new tab':'new tab',
  'open new tab':'new tab', 'open tab':'new tab', 'close this tab':'close tab',
  'open a tab':'new tab','create a tab':'new tab','open another tab':'new tab',
  'open the new tab':'new tab','close active tab':'close tab','close the active tab':'close tab',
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

// Web Speech can split the name into syllables or add punctuation.
const wake = /^(?:hey|hi)[,\s!-]+(?:meow|mayo|m[ie]a|m(?:ee?|i|ay)[ .-]*oh?|m[ .-]+e[ .-]+o)\b[.,!?:\s-]*/i
export function parseCommand(text) {
  const raw = text.trim().replace(/^please[,\s]+/i,'').replace(/[.,?!]+$/,'').trim().replace(/\s+/g,' ')
  const key = raw.toLowerCase().replace(/^press /,'').replace(/^ctrl /,'control ')
  const action = Object.hasOwn(aliases,key) ? aliases[key] : key
  if (direct.has(action)) return {action}
  if (action === 'switch') return {action, value:key.split(' ')[0]}
  let m = key.match(/^(switch to|go to tab|open tab|close)(?: the)? (?:tab )?(.+?)(?: tab)?$/)
  if (m) {
    const target=m[2].replace(/^number /,'').replace(/^(first|second|third|fourth|fifth)$/,n=>String(['','first','second','third','fourth','fifth'].indexOf(n)))
    return {action:m[1] === 'close' ? 'close':'switch',value:target}
  }
  m = key.match(/^open (?:the )?(.+) tab$/)
  if (m) return {action:'switch',value:m[1]}
  m = raw.match(/^(open|visit|go to|type|find|search for|search|click on|click)\s+(.+)$/i)
  if (m) {
    const verb = m[1].toLowerCase()
    return {action:verb.startsWith('search')?'search':verb.startsWith('click')?'label':
      verb==='type'?'type':verb==='find'?'find text':'open',
      value:/^(open|visit|go to)$/.test(verb)?m[2].replace(/^(?:the )?website /i,'').replace(/ in (?:a )?new tab$/i,''):m[2]}
  }
  m = key.match(/^(move|drag)(?: mouse)? (left|right|up|down)(?: (\d+)(?: pixels?)?)?$/)
  if (m) return {action:m[1]+' '+m[2],value:m[3]||'100'}
  throw Error('Try “Hey Meo, new tab” or “Hey Meo, open YouTube”.')
}

const $ = id => document.getElementById(id)
const status = text => { $('status').textContent = text }
async function send(action,value='') {
  const response = await fetch('/api/command',{method:'POST',headers:{'Content-Type':'application/json'},
    signal:AbortSignal.timeout(10000),body:JSON.stringify({action,value})})
    .catch(()=>{throw Error('No reply from FastAPI. Check Chrome before repeating the command.')})
  if (!response.ok) throw Error((await response.json()).detail || 'Chrome is unavailable.')
}

export class VoiceAgent {
  constructor(run, report, transcript=()=>{}) {
    this.run=run; this.report=report; this.transcript=transcript; this.until=0
  }
  arm(now=Date.now()) {
    clearTimeout(this.sleep)
    this.until=now+8000
    this.report('Listening…')
    this.sleep=setTimeout(()=>{this.until=0;this.report('Still listening. Say “Hey Meo” again.')},8000)
  }
  hear(text, now=Date.now()) {
    const phrase=text.trim()
    if(!phrase)return
    const hasWake=wake.test(phrase)
    if (!hasWake && now>=this.until) {
      this.report('Wake phrase missed. Say “Hey Meo” or choose Speak once.')
      return
    }
    const command=phrase.replace(wake,'').trim()
    if(!command)return this.arm(now)
    clearTimeout(this.sleep)
    this.until=0
    this.run(command)
  }
  start() {
    const Speech=window.SpeechRecognition || window.webkitSpeechRecognition
    if (!Speech) return this.report('Open this launcher in Google Chrome for voice.')
    const engine=this.engine=new Speech()
    engine.lang='en-US'
    engine.continuous=true
    engine.interimResults=true
    engine.maxAlternatives=5
    $('voice').setAttribute('aria-pressed','true')
    $('once').hidden=false
    this.report('Starting microphone…')
    let failures=0,first=true
    const watchAudio=()=>{
      clearTimeout(this.quiet)
      this.quiet=setTimeout(()=>{
        if(this.engine===engine && !this.until)this.report('No speech detected. Check Chrome’s microphone input.')
      },12000)
    }
    engine.onstart=()=>{
      if(this.engine!==engine)return
      if((first || failures) && !this.until)this.report('Say “Hey Meo”')
      first=false
      clearTimeout(this.stable)
      this.stable=setTimeout(()=>{failures=0},10000)
    }
    engine.onspeechstart=()=>{if(this.engine===engine) this.transcript('Hearing speech…')}
    engine.onresult=e=>{
      for(let i=e.resultIndex;i<e.results.length && this.engine===engine;i++){
        const result=e.results[i]
        const top=result[0].transcript.trim()
        if(!top) continue
        clearTimeout(this.quiet)
        // An alternative may correct the wake name. Never execute an interim result.
        const options=Array.from({length:result.length||1},(_,n)=>result[n].transcript.trim())
        const phrase=options.find(t=>wake.test(t)) || top
        this.transcript(phrase)
        if(result.isFinal) this.hear(phrase)
      }
    }
    engine.onerror=e=>{
      if(this.engine!==engine || e.error==='no-speech')return
      if(['network','aborted'].includes(e.error)){
        failures++
        this.report('Speech interrupted · reconnecting…')
      } else this.stop('Speech error · '+e.error)
    }
    const begin=()=>{
      if(this.engine!==engine) return
      try {engine.start()} catch {this.stop('Could not start the microphone.')}
    }
    engine.onend=()=>{
      clearTimeout(this.stable)
      if(this.engine!==engine)return
      clearTimeout(this.retry)
      this.retry=setTimeout(begin,Math.min(15000,500*2**Math.min(5,failures)))
    }
    watchAudio()
    begin()
  }
  stop(message='Microphone off') {
    clearTimeout(this.retry)
    clearTimeout(this.stable)
    clearTimeout(this.sleep)
    clearTimeout(this.quiet)
    this.until=0
    const old=this.engine
    this.engine=null
    old?.abort()
    $('voice').setAttribute('aria-pressed','false')
    $('once').hidden=true
    this.transcript('')
    this.report(message)
  }
}

if (typeof document!=='undefined') {
  const hand = new GestureAgent(send,status)
  async function run(text){
    try {
      const {action,value}=parseCommand(text)
      if(action==='stop listening') return voice.stop()
      if(action==='pause controls') return pause()
      if(action==='cancel')return status('Cancelled')
      status('Sending to Chrome…')
      await send(action,value)
      status('Sent to Chrome · '+action+(value && action!=='type'?' '+value:''))
    } catch(error) {status(error.message)}
  }
  const voice = new VoiceAgent(run,status,text=>{
    $('heard').textContent=text?'Heard “'+text+'”':''
  })
  $('once').onclick=()=>voice.arm()
  $('manual').onsubmit=event=>{
    event.preventDefault()
    const field=event.target.querySelector('input')
    const text=field.value.trim().replace(wake,'')
    if(text){field.value='';field.blur();run(text)}
  }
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
