const aliases = {
  'show tabs':'list tabs','what tabs are open':'list tabs','show buttons':'show controls',
  'show links':'show controls','what can i click':'show controls','read this page':'read page',
  'show history':'history','open history':'history','open downloads':'downloads',
  'bookmark this page':'bookmark','open a new window':'new window','stop':'cancel',
  'open a new tab':'new tab', 'create a new tab':'new tab', 'create new tab':'new tab',
  'open new tab':'new tab', 'open tab':'new tab', 'close this tab':'close tab',
  'open a tab':'new tab','create a tab':'new tab','open another tab':'new tab',
  'open the new tab':'new tab','close active tab':'close tab','close the active tab':'close tab',
  'close all the tabs':'close all tabs','close other tabs':'close all tabs','close all other tabs':'close all tabs',
  'close current tab':'close tab', 'close the current tab':'close tab', 'close the tab':'close tab',
  'restore tab':'reopen tab', 'reopen closed tab':'reopen tab', 'go back':'back',
  'go backward':'back','move back':'back','move backward':'back','previous page':'back',
  'go forward':'forward','move forward':'forward','next page':'forward', refresh:'reload', 'focus address bar':'address bar',
  'open chrome':'chrome', 'open google chrome':'chrome', 'open this':'click',
  'left click':'click', 'move to center':'center mouse', 'space bar':'space', escape:'esc',
  'control a':'select all', 'control c':'copy', 'control v':'paste','control x':'cut',
  'control f':'find','control t':'new tab','control w':'close tab','control z':'undo',
  'control l':'address bar','control r':'reload','control shift t':'reopen tab',
  'control tab':'next tab','control shift tab':'previous tab','first tab':'switch','last tab':'switch'
}
const direct = new Set(('show controls|read page|list tabs|new window|downloads|history|bookmark|next match|previous match|new tab|close tab|close all tabs|next tab|previous tab|reopen tab|back|forward|reload|zoom in|zoom out|reset zoom|address bar|full screen|select word|select line|delete word|scroll to top|scroll to bottom|page up|page down|shift tab|copy|paste|cut|select all|undo|redo|find|enter|esc|tab|backspace|space|delete|home|end|left|right|up|down|click|right click|double click|center mouse|scroll up|scroll down|chrome|stop listening|pause controls|cancel').split('|'))

// Web Speech can split the name into syllables or add punctuation.
export const wake = /^(?:(?:um|uh|ah|and|so|well|now)[,.\s-]+)*(?:hey|hello|hi|okay|o[. ]*k\.?)[,.\s!-]+(?:jarvi[sx]|meow|mayo|milo|neo|leo|m[ie]o|m[ie]a|m(?:ee?|i|ay)[ .-]*oh?|m[ .-]+e[ .-]+o)\b[.,!?:\s-]*/i
export const standby = 'Say “Hey Jarvis, workspace overview” or “Hey Jarvis, open YouTube”'
export function parseCommand(text) {
  const raw = text.trim().replace(/^please[,\s]+/i,'').replace(/[.,?!]+$/,'').trim().replace(/\s+/g,' ')
  const key = raw.toLowerCase().replace(/^press /,'').replace(/^ctrl /,'control ')
  const action = Object.hasOwn(aliases,key) ? aliases[key] : key
  if (direct.has(action)) return {action}
  if (action === 'switch') return {action, value:key.split(' ')[0]}
  const choice=key.match(/^(?:choose|click number|select number) (\w+)$/)
  if(choice)return {action:'choose',value:choice[1]}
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
export class VoiceAgent {
  constructor(run, report, transcript=()=>{}) {
    this.run=run; this.report=report; this.transcript=transcript; this.until=0
  }
  arm(now=Date.now(),follow=false,duration=null) {
    clearTimeout(this.sleep)
    this.follow=follow
    const ms=duration??(follow?12000:8000)
    this.until=now+ms
    if(typeof document!=='undefined')document.body.dataset.awake='yes'
    if(!follow)this.report('Listening…')
    this.sleep=setTimeout(()=>this.disarm(),ms)
  }
  disarm(){
    clearTimeout(this.sleep)
    this.until=0
    this.follow=false
    if(typeof document!=='undefined')delete document.body.dataset.awake
    this.transcript('')
  }
  hear(text, now=Date.now()) {
    const phrase=text.trim()
    if(!phrase)return
    const hasWake=wake.test(phrase)
    if (!hasWake && (now>=this.until || globalThis.speechSynthesis?.speaking)) return
    const command=phrase.replace(wake,'').trim()
    if(!command)return this.arm(now)
    // Only accept known controls during follow-up. Keep ambient speech out of the planner.
    if(!hasWake && this.follow && !isFollowUp(command))return
    this.arm(now,true)
    this.run(command)
  }
  start() {
    if(this.enabled)return
    this.Speech=window.SpeechRecognition || window.webkitSpeechRecognition
    if(!this.Speech)return this.report('Open Meo in Chrome to enable voice.')
    this.enabled=true
    this.failures=0
    this.report('Starting microphone…')
    this.listen()
  }
  state(label){
    document.body.dataset.voice=label.toLowerCase()
    $('voiceState').textContent=label

  }
  retire(){
    const engine=this.engine
    this.engine=null
    clearTimeout(this.watchdog)
    clearTimeout(this.retry)
    if(engine){
      engine.onstart=engine.onend=engine.onerror=engine.onresult=engine.onspeechstart=null
      try { engine.abort() } catch {}
    }
  }
  recover(interrupted){
    if(!this.enabled)return
    this.retire()
    if(interrupted){
      this.failures++
      this.report('Speech interrupted · reconnecting…')
    }
    this.state('Restarting')
    const delay=interrupted?Math.min(10000,500*2**Math.min(this.failures,5)):300
    this.deadline=Date.now()+delay+2000
    this.retry=setTimeout(()=>this.listen(),delay)
  }
  resume(){
    if(this.enabled && Date.now()>this.deadline)this.listen()
  }
  listen(){
    if(!this.enabled)return
    this.retire()
    this.state('Starting')
    let engine
    try { engine=this.engine=new this.Speech() }
    catch {return this.stop('Speech recognition unavailable. Try Chrome.')}
    const current=()=>this.enabled && this.engine===engine
    const watch=ms=>{
      this.deadline=Date.now()+ms
      clearTimeout(this.watchdog)
      this.watchdog=setTimeout(()=>{if(current())this.recover(false)},ms)
    }
    engine.lang='en-US'
    engine.continuous=true
    engine.interimResults=true
    engine.maxAlternatives=5
    engine.onstart=()=>{
      if(!current())return
      this.state('Listening')
      if(Date.now()>=this.until && !document.body.dataset.busy)this.report(standby)
      watch(60000)
    }
    engine.onspeechstart=()=>{
      if(!current())return
      watch(20000)
    }
    engine.onresult=e=>{
      if(!current())return
      watch(60000)
      this.failures=0
      for(let i=e.resultIndex;i<e.results.length && current();i++){
        const result=e.results[i]
        const options=Array.from({length:result.length||1},(_,n)=>result[n].transcript.trim())
        const phrase=options.find(t=>wake.test(t)) || options[0]
        if(!phrase)continue
        if(wake.test(phrase) || Date.now()<this.until)this.transcript(phrase)
        if(result.isFinal){
          this.hear(phrase)
          if(current())watch(60000)
        }
      }
    }
    engine.onerror=e=>{
      if(!current())return
      if(['network','aborted','no-speech','audio-capture'].includes(e.error))return this.recover(e.error!=='no-speech')
      if(['not-allowed','service-not-allowed'].includes(e.error)){
        this.stop('Chrome blocked listening. Allow microphone access for this page, then reload.')
      }else this.stop('Speech error · '+e.error+'. Check microphone access.')
    }
    engine.onend=()=>{if(current())this.recover(false)}
    watch(15000)
    try {engine.start()} catch(error){
      if(error.name==='NotAllowedError')this.stop('Allow microphone access in Chrome, then reload.')
      else this.recover(true)
    }
  }
  stop(message='Microphone off'){
    this.enabled=false
    this.retire()
    this.disarm()
    this.state('Off')
    this.report(message)
  }
}



export const cameraOn=/^(?:please )?(?:enable|activate|start|turn on|switch on|use|open) (?:the )?(?:hand |finger )?(?:gestures?|tracking|gesture (?:agent|control|tracking|recognition|detection)|camera|webcam)$/i
export const cameraOff=/^(?:please )?(?:disable|deactivate|stop|turn off|switch off|close) (?:the )?(?:hand |finger )?(?:gestures?|tracking|gesture (?:agent|control|tracking|recognition|detection)|camera|webcam)$/i
function isFollowUp(text){
  const key=text.toLowerCase().replace(/[.,!?]+$/,'').trim()
  if(cameraOn.test(key)||cameraOff.test(key)||key==='go to sleep')return true
  if(/^(?:confirm|confirmed|yes|yeah|yep|proceed|go ahead|do it|ok|okay|cancel|no|nope|stop)$/.test(key))return true
  try {
    const steps=shortcuts(text)
    return steps.length===1 && ['new tab','close tab','close all tabs','close','switch','open','list tabs',
      'next tab','previous tab','reopen tab','back','forward','reload','label','click','read page',
      'scroll up','scroll down','scroll to top','scroll to bottom','zoom in','zoom out','reset zoom',
      'show controls','cancel','stop listening','pause controls'].includes(steps[0].action)
  }catch{return false}
}

// Exact shortcuts stay available offline. Free-form requests are planned locally.
export function shortcuts(text, choices=[]) {
  const key=text.trim().toLowerCase().replace(/[.!?]+$/,'')
  if(/^(?:workspace overview|scan (?:this |my )?workspace)$/.test(key))
    return ['list tabs','read page','show controls'].map(action=>({action}))
  const reads=key.split(/\s+(?:and|in parallel with)\s+/)
  if(reads.length>1 && reads.every(part=>['list tabs','show tabs','show controls','read page','read this page','summarize this page'].includes(part))){
    if(reads.length>5)throw Error('Try up to five steps at a time.')
    return reads.map(part=>part==='summarize this page'?{action:'answer',value:part}:parseCommand(part))
  }
  const siteSearch=text.trim().match(/^(?:please )?(?:search (youtube|github|wikipedia|google) for (.+)|(?:search for|look up|find) (.+) on (youtube|github|wikipedia|google))[.!?]*$/i)
  if(siteSearch)return [{action:'open',value:siteSearch[1]||siteSearch[4]},
                       {action:'search',value:siteSearch[2]||siteSearch[3]}]
  const parts=text.split(/\s+(?:and\s+)?then\s+/i)
  if(parts.length>5)throw Error('Try up to five steps at a time.')
  const steps=[]
  for(const part of parts){
    if(/\b(?:and|after that|before that|summari[sz]e|explain)\b/i.test(part) && !/^type /i.test(part))return []
    let step
    try {step=parseCommand(part)} catch {return []}
    if(step.action==='open' && step.value.split(/\s+/).length>2 && !/\bdot\b/i.test(step.value))return []
    if(step.action==='label' && (/\b(button|link|video|result|item|that|which|looks like|first|second|third|fourth|fifth|last|top)\b/i.test(step.value) || /^the\s+/i.test(step.value)))return []
    if(step.action==='choose'){
      const index=Number(step.value)||'zero one two three four five six seven eight nine ten'.split(' ').indexOf(step.value)
      step.value=choices[index-1]?.token
      if(!step.value)throw Error('Say “Show controls” first, then choose a listed number.')
    }
    steps.push(step)
  }
  return steps
}
