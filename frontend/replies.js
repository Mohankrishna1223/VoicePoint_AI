// Each output owns its animation. Replacing a message cancels its old frames.
const frames=new WeakMap()
export function typeText(element,text){
  if(frames.has(element))cancelAnimationFrame(frames.get(element))
  frames.delete(element)
  delete element.dataset.typing
  if(!text || document.hidden || matchMedia('(prefers-reduced-motion: reduce)').matches){
    element.textContent=text
    return
  }
  const chars=Array.from(text)
  const start=performance.now()
  const interval=Math.min(32,2800/chars.length)
  element.dataset.typing='yes'
  const draw=now=>{
    const count=document.hidden?chars.length:Math.max(1,1+Math.floor((now-start)/interval))
    element.textContent=chars.slice(0,count).join('')
    if(count<chars.length)frames.set(element,requestAnimationFrame(draw))
    else{
      frames.delete(element)
      delete element.dataset.typing
    }
  }
  draw(start)
}

export function createSpeaker(panel,caption,status){
  const synth=window.speechSynthesis
  let current=null, last='', expires=0, timer, playback
  const normalize=s=>s.toLowerCase().replace(/[^a-z0-9]+/g,' ').trim()
  function stop(){
    clearTimeout(timer)
    playback?.abort()
    playback=null
    if(current)expires=Date.now()+3500
    current=null
    delete document.body.dataset.speaking
    synth?.cancel()
  }
  async function fallback(message){
    clearTimeout(timer)
    const controller=playback=new AbortController()
    current=controller
    synth?.cancel()
    last=normalize(message)
    document.body.dataset.speaking='yes'
    try{
      const response=await fetch('/api/speak',{method:'POST',signal:controller.signal,
        headers:{'Content-Type':'application/json'},body:JSON.stringify({text:message.slice(0,2000)})})
      if(!response.ok)throw Error()
    }catch{
      if(!controller.signal.aborted)status('Playback failed. Check your Windows audio output and click Replay.')
    }finally{
      if(current===controller){
        current=playback=null
        expires=Date.now()+3500
        delete document.body.dataset.speaking
      }
    }
  }
  function speak(message,enabled=true){
    stop()
    panel.hidden=false
    caption.scrollTop=0
    typeText(caption,message)
    if(!enabled)return
    if(!synth || typeof SpeechSynthesisUtterance==='undefined')return fallback(message)
    const speech=current=new SpeechSynthesisUtterance(message)
    const voices=synth.getVoices()
    const english=voices.find(v=>v.localService && /^en/i.test(v.lang)) || voices.find(v=>/^en/i.test(v.lang))
    if(english)speech.voice=english
    speech.lang=english?.lang||'en-US'
    speech.onstart=()=>{
      if(current!==speech)return
      clearTimeout(timer)
      document.body.dataset.speaking='yes'
      last=normalize(message)
    }
    speech.onerror=speech.onend=event=>{
      if(current!==speech)return
      clearTimeout(timer)
      if(event.error && !['interrupted','canceled'].includes(event.error))return fallback(message)
      current=null
      expires=Date.now()+3500
      delete document.body.dataset.speaking
    }
    if(synth.paused)synth.resume()
    timer=setTimeout(()=>{if(current===speech)fallback(message)},2200)
    try{synth.speak(speech)}catch{fallback(message)}
  }
  function isEcho(text){
    const phrase=normalize(text)
    return Boolean(phrase && (playback || synth?.speaking || Date.now()<expires) &&
      (phrase===last || (phrase.length>=10 && last.includes(phrase))))
  }
  return {speak,stop,isEcho}
}
