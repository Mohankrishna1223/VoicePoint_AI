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

// Speech recognition can split the name into syllables or add punctuation.
export const wake = /^(?:(?:um|uh|ah|and|so|well|now)[,.\s-]+)*(?:(?:hey|hello|hi|okay|o[. ]*k\.?)[,.\s!-]+(?:jarvi[sx]|meow|mayo|milo|neo|leo|m[ie]o|m[ie]a|m(?:ee?|i|ay)[ .-]*oh?|m[ .-]+e[ .-]+o)|jar[ .-]*(?:vis{1,2}|ves|viz|vice|vix|vish))\b[.,!?:\s-]*/i
export const standby = 'Say “Jarvis”, “Hey Jarvis, workspace overview” or “Hey Jarvis, open YouTube”'
export function normalizeWake(text){
  return text.trim().replace(/^[“"‘'…\s-]+/,'')
    .replace(/^(?:(?:hey|hi|hello|okay|ok)[,.:!?\s–—-]*)?jar[ .-]*(?:vis{1,2}|ves|viz|vice|vix|vish)\b[.,!?:\s–—-]*/i,'Hey Jarvis ')
    .trim()
}
export function parseCommand(text) {
  const raw = text.trim().replace(/^please[,\s]+/i,'').replace(/[.,?!]+$/,'').trim().replace(/\s+/g,' ')
  const key = raw.toLowerCase().replace(/^press /,'').replace(/^ctrl /,'control ')
  const action = Object.hasOwn(aliases,key) ? aliases[key] : key
  if(/^(?:(?:go|move) )?(?:back(?:wards?)?(?: (?:one )?page| to (?:the )?(?:home ?page|previous page))?|(?:to )?(?:the )?previous page)$/.test(key))return {action:'back'}
  if(/^(?:(?:go|move) )?(?:forwards?(?: (?:one )?page| to (?:the )?next page)?|(?:to )?(?:the )?next page)$/.test(key))return {action:'forward'}
  if(/^(?:click(?: on)?|select|open|go to) (?:the )?(?:youtube )?home(?: ?page)?(?: button| link| icon)?$/.test(key))return {action:'site home'}
  if(/^(?:click(?: on)?|focus|select) (?:the )?search ?(?:bar|box|field|button|icon)$/.test(key))return {action:'search bar'}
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
export function smallTalk(key){
  if(/^(?:can you hear me|are you there|are you listening)$/.test(key))return "Yes, I can hear you. What would you like me to do?"
  if(/^(hi|hello|hey|good morning|good evening|good afternoon)$/.test(key))return 'Hello! What can I help you with?'
  if(/^(how are you( doing)?|how is it going|how's it going)$/.test(key))return "I'm doing well, thanks for asking. How can I help?"
  if(/^(who are you|what is your name|what's your name)$/.test(key))return "I'm Jarvis, your voice assistant. I can answer questions and help you control Chrome."
  if(/^(thank you|thanks|thanks a lot)$/.test(key))return "You're welcome!"
  if(/^(what can you do|help)$/.test(key))return 'I can open websites, manage tabs, read a page, or answer a question. What would you like to try?'
}

export class VoiceAgent {
  constructor(run, report, transcript=()=>{}, speak=()=>{}) {
    this.windowId=0
    this.speak=speak
    this.run=run; this.report=report; this.transcript=transcript; this.until=0
  }
  arm(now=Date.now(),follow=false,duration=null) {
    clearTimeout(this.sleep)
    this.follow=follow
    const ms=duration??(follow?12000:8000)
    this.until=now+ms
    if(typeof document!=='undefined')document.body.dataset.awake='yes'
    if(!follow)this.report('Listening…')
    this.sleep=setTimeout(()=>{
      const waiting=this.testing
      this.disarm(true)
      if(waiting)this.report('Mic test timed out. Click Test mic to try again.')
    },ms)
  }
  disarm(expired=false){
    clearTimeout(this.sleep)
    this.testing=false
    if(!expired){
      this.pendingWake=0
      this.windowId++
    }
    this.until=0
    this.follow=false
    if(typeof document!=='undefined')delete document.body.dataset.awake
  }
  listenOnce(testing=false){
    if(!this.capture || this.context?.state!=='running'){
      this.report('Start voice first, then click Speak command.')
      return
    }
    this.disarm()
    this.capture.port.postMessage({reset:true})
    this.testing=testing
    this.arm(Date.now(),false,testing?20000:8000)
    this.report(testing?'Say a phrase now. Mic test only, no action will run.':'Say one command now, for example “open YouTube”.')
  }
  hear(text, now=Date.now(), captured=null) {
    if(captured && captured.id!==this.windowId)return
    let phrase=text.trim()
    if(this.isEcho?.(phrase))return
    // Show the recognizer's original words before wake matching or command correction.
    if(phrase)this.transcript(phrase)
    if(this.testing || captured?.testing){
      this.disarm()
      this.report(phrase?'Mic test complete. No action sent.':'No clear speech. Check the microphone selection.')
      return
    }
    if(!phrase){
      if(now<this.until)this.hint?.('No clear speech detected. Try speaking closer to the microphone.')
      return
    }
    if(/^hey[,.!?]*$/i.test(phrase)){
      this.pendingWake=now+2500
      return
    }
    if(now<this.pendingWake && /^jarvis\b/i.test(phrase))phrase='Hey '+phrase
    this.pendingWake=0
    if(this.confirming){
      const reply=normalizeWake(phrase).replace(wake,'').trim().replace(/[.,!?]+$/,'')
      if(/^(?:yes|yeah|yep|confirm|confirmed|yes[,]? (?:please|confirm|go ahead|do it)|proceed|go ahead|do it|ok|okay)$/i.test(reply))return this.run('confirm')
      if(/^(?:no|nope|cancel|stop|no[,]? cancel)$/i.test(reply))return this.run('cancel')
      return
    }
    // Short-name bulk requests must go through confirmation, never direct execution.
    if(/^jar[ .-]*(?:vis{1,2}|ves|viz|vice|vix|vish)\b/i.test(phrase)
      && /\bclose (?:all|other)\b/i.test(phrase)){
      const request=normalizeWake(phrase).replace(wake,'').trim()
      if(this.requestBulkClose && /^(?:please )?close (?:all (?:the |other )?|other )tabs[.!?]*$/i.test(request))
        return this.requestBulkClose()
      this.hint?.('Say “Hey Jarvis” before closing multiple tabs.')
      return
    }
    phrase=normalizeWake(phrase)
    const hasWake=wake.test(phrase)
    const saved=captured && captured.armed && captured.turn===this.turn
    const follow=saved?captured.follow:this.follow
    if(!hasWake && now>=this.until && !saved){
      this.hint?.('Say “Hey Jarvis” before a command.')
      return
    }
    if(!hasWake && follow && globalThis.speechSynthesis?.speaking)return
    if(!hasWake && !follow)phrase=phrase.replace(/^i(?:['’]?m| am) listening[.,!? ]+/i,'').trim()
    if(!phrase)return
    const command=phrase.replace(wake,'').trim()
    if(!command){
      if(!this.follow && now<this.until)return
      this.arm(now)
      this.speak("I'm listening.")
      return
    }
    if(!hasWake && !follow && /^i(?:['’]?m| am) listening$/i.test(command))return
    // Only accept known controls during follow-up. Keep ambient speech out of the planner.
    if(!hasWake && follow && !isFollowUp(command))return this.hint?.('Repeat the command with “Hey Jarvis”.')
    this.turn=(this.turn||0)+1
    this.arm(now,true)
    this.run(command)
  }
  async start(){
    if(this.enabled)return
    this.enabled=true
    const session=this.session=new AbortController()
    const current=()=>!session.signal.aborted
    const fail=error=>{
      if(current())this.stop(error.name==='NotAllowedError'
        ? 'Allow microphone access and click Start voice.'
        : 'Voice off · '+error.message)
    }
    const decode=async clip=>{
      const response=await fetch('/api/transcribe',{
        method:'POST',headers:{'Content-Type':'application/octet-stream'},
        body:clip,signal:AbortSignal.any([session.signal,AbortSignal.timeout(45000)])
      })
      if(!response.ok)throw Error((await response.json()).detail || 'Speech recognition unavailable')
      return (await response.json()).text
    }
    this.state('Starting voice')
    this.report('Starting speech detection…')
    try{
      await decode(new Int16Array())
      if(!current())return
      this.state('Waiting for microphone')
      this.report('Allow microphone access if Chrome asks.')
      const selector=$('microphone')
      const deviceId=selector.value
      const stream=await navigator.mediaDevices.getUserMedia({
        audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:false,
          ...(deviceId?{deviceId:{exact:deviceId}}:{})}
      })
      if(!current())return stream.getTracks().forEach(track=>track.stop())
      this.stream=stream
      const mic=stream.getAudioTracks()[0]
      navigator.mediaDevices.enumerateDevices().then(devices=>{
        if(!current())return
        const inputs=devices.filter(d=>d.kind==='audioinput' && d.deviceId && d.deviceId!=='default')
        selector.replaceChildren(new Option(deviceId?'Default microphone':mic.label||'Default microphone',''),
          ...inputs.map(d=>new Option(d.label,d.deviceId)))
        selector.value=deviceId
      }).catch(()=>{ /* The default stream still works without a device list. */ })
      mic.onended=()=>fail(Error('Microphone disconnected. Click Start voice to reconnect.'))
      mic.onmute=()=>{if(current())this.state('Microphone muted')}
      mic.onunmute=()=>{if(current())this.state('Listening')}
      const context=this.context=new AudioContext({sampleRate:16000})
      await context.audioWorklet.addModule('/frontend/speech-capture.js')
      if(!current())return
      const capture=this.capture=new AudioWorkletNode(context,'speech-capture',{channelCount:1,channelCountMode:'explicit'})
      capture.port.postMessage({filter:$('noiseFilter').value})
      capture.onprocessorerror=()=>fail(Error('Microphone processing stopped. Reload to reconnect.'))
      let queue=Promise.resolve()
      capture.port.onmessage=({data})=>{
        if(!current())return
        if(typeof data.level==='number'){
          $('micLevel').value=data.level
          return
        }
        const received=Date.now()
        const captured={id:this.windowId,turn:this.turn,armed:received<this.until,follow:this.follow,testing:this.testing}
        queue=queue.then(async()=>{
          if(!current())return
          if(Date.now()-received>8000)return this.hint?.('Audio expired. Please repeat your command.')
          this.state('Transcribing')
          const phrase=await decode(data)
          if(!current())return
          this.state('Listening')
          if(Date.now()-received>8000){
            if(phrase && captured.id===this.windowId)this.transcript(phrase)
            return this.hint?.('Transcription took too long. Please repeat your command.')
          }
          this.hear(phrase,Date.now(),captured)
        }).catch(fail)
      }
      const highpass=context.createBiquadFilter()
      highpass.type='highpass'
      highpass.frequency.value=100
      context.createMediaStreamSource(stream).connect(highpass).connect(capture).connect(context.destination)
      context.onstatechange=()=>{
        if(!current())return
        if(context.state==='running'){
          this.state(mic.muted?'Microphone muted':'Listening')
        }else this.state('Paused')
      }
      if(context.state!=='running')this.state('Paused')
      this.report(context.state==='running'?standby:'Click Start voice to start listening.')
      await context.resume()
      if(current()){
        this.state(mic.muted?'Microphone muted':'Listening')
        this.report(standby)
      }
    }catch(error){fail(error)}
  }
  state(label){
    document.body.dataset.voice=label.toLowerCase()
    $('voiceState').textContent=label
    $('restartVoice').textContent=['Off','Paused'].includes(label)?'Start voice':'Restart voice'
  }
  resume(){
    if(this.context?.state==='suspended')this.context.resume()
  }
  stop(message='Microphone off'){
    this.enabled=false
    this.session?.abort()
    this.stream?.getTracks().forEach(track=>track.stop())
    this.stream=null
    this.context?.close()
    this.context=null
    this.capture=null
    $('micLevel').value=0
    this.transcript('')
    this.disarm()
    this.state('Off')
    this.report(message)
  }
}
export const cameraOn=/^(?:please )?(?:enable|activate|start|turn on|switch on|use|open) (?:the )?(?:hand |finger )?(?:gestures?|tracking|gesture (?:agent|control|tracking|recognition|detection)|camera|webcam)$/i
export const cameraOff=/^(?:please )?(?:disable|deactivate|stop|turn off|switch off|close) (?:the )?(?:hand |finger )?(?:gestures?|tracking|gesture (?:agent|control|tracking|recognition|detection)|camera|webcam)$/i
function isFollowUp(text){
  const key=text.toLowerCase().replace(/[.,!?]+$/,'').trim()
  if(smallTalk(key))return true
  if(cameraOn.test(key)||cameraOff.test(key)||key==='go to sleep')return true
  if(/^(?:confirm|confirmed|yes|yeah|yep|proceed|go ahead|do it|ok|okay|cancel|no|nope|stop)$/.test(key))return true
  try {
    const steps=shortcuts(text)
    return steps.length===1 && ['new tab','close tab','close all tabs','close','switch','open','list tabs',
      'next tab','previous tab','reopen tab','back','forward','reload','label','click','read page',
      'scroll up','scroll down','scroll to top','scroll to bottom','zoom in','zoom out','reset zoom',
      'show controls','search bar','site home','cancel','stop listening','pause controls'].includes(steps[0].action)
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
  const request=text.trim().replace(/[.!?,]+$/,'').replace(/\s+/g,' ')
  const siteSearch=request.match(/^(?:please )?(?:search (you ?tube|github|wikipedia|google) for (.+)|(?:search(?: for)?|look up|find) (.+?)[.,!?]* (?:on|in) (you ?tube|github|wikipedia|google))$/i)
  if(siteSearch)return [{action:'open',value:(siteSearch[1]||siteSearch[4]).replace(' ','')},
                       {action:'search',value:siteSearch[2]||siteSearch[3]}]
  if(/^(?:please )?search (?:for )?.+/i.test(request) && !/\b(?:then|after that)\b/i.test(request))
    return [parseCommand(request)]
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
