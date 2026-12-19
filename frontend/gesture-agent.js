const paths=[[0,1,2,3,4],[0,5,6,7,8],[5,9,10,11,12],[9,13,14,15,16],[13,17,18,19,20],[17,0]]
const clamp=x=>Math.min(1,Math.max(0,x))

export class Fingers {
  constructor(){this.lastTap=-Infinity;this.reset()}
  reset(){this.up=null;this.point=null;this.anchor=null;this.last=-Infinity;this.armed=false}
  update(p,now=performance.now()) {
    if(now-this.last>800 || p.length!==21) this.reset()
    if(p.length!==21) return {}
    this.last=now
    const distance=(a,b)=>Math.hypot(p[a][0]-p[b][0],p[a][1]-p[b][1])
    const size=distance(0,9)
    if(size<.07){this.reset();return {}}
    // Measure extension relative to the palm even when the wrist is tilted.
    const up=[8,12,16,20].map(i=>distance(0,i)>distance(0,i-2)+.10*size)
    const gap=distance(4,8)/size
    const old=this.up
    this.up=up
    const target=p[8].map(n=>clamp((n-.15)/.7))
    const move=()=>{this.point=this.point?target.map((n,i)=>this.point[i]+.38*(n-this.point[i])):target}
    if(up[2]||up[3]){
      this.armed=false
      this.anchor=null
      this.up=null
      if(!up[0])return {}
      move()
      return {point:this.point}
    }
    const click=action=>{
      this.armed=false
      this.lastTap=now
      this.anchor=null
      return {point:this.point,action}
    }
    if(this.armed && now-this.lastTap>550 && old){
      if(gap<.30 && old[0] && !old[1]) return click('click')
      if(old[0] && !up[0] && old[1]===up[1]) return click('click')
      if(old[1] && !up[1] && up[0] && old[0]) return click('right click')
    }
    if(!up[0]) {this.armed=false;this.anchor=null;return {}}
    if(up[1]){
      this.anchor??=p[9][1]
      const dy=p[9][1]-this.anchor
      if(Math.abs(dy)>.065){
        this.armed=false
        return {point:this.point,action:dy>0?'scroll down':'scroll up',value:'1'}
      }
    } else this.anchor=null
    if(gap>.46){
      move()
      if(old?.[0] && old[1]===up[1] && now-this.lastTap>550)this.armed=true
    }
    return {point:this.point}
  }
}

export class GestureAgent {
  clickPortal(x,y){
    const target=document.elementFromPoint(x,y)?.closest('button,input,a[href],textarea,select')
    if(!target || target.matches(':disabled')){
      this.status('Point at a button or field, then pinch.')
      return
    }
    target.focus({preventScroll:true})
    target.click()
  }
  constructor(send,status) {
    this.send=send
    this.status=status
    this.video=document.querySelector('video')
    this.overlay=document.querySelector('#skeleton').getContext('2d')
    this.cursor=document.querySelector('#cursor')
    const canvas=document.createElement('canvas')
    canvas.width=480
    canvas.height=360
    this.ctx=canvas.getContext('2d')
    this.ctx.setTransform(-1,0,0,1,480,0)
  }
  draw(points){
    const c=this.overlay
    c.clearRect(0,0,480,360)
    if(!points.length) return
    c.strokeStyle='#5fffe0'
    c.lineWidth=4
    for(const path of paths){
      c.beginPath()
      for(const i of path)c.lineTo(points[i][0]*480,points[i][1]*360)
      c.stroke()
    }
    c.fillStyle='white'
    for(const [x,y] of points){
      c.beginPath()
      c.arc(x*480,y*360,6,0,Math.PI*2)
      c.fill()
    }
  }
  state(text){
    const guide=document.querySelector('#guide')
    this.voiceGuide ??= guide.textContent
    if(guide.dataset.gestures!==String(!!this.running)){
      guide.dataset.gestures=String(!!this.running)
      guide.textContent=this.running
        ? 'Point to move · Pinch to click · Two fingers to scroll · Say “Hey Jarvis, stop the gesture agent”'
        : this.voiceGuide
    }
    document.querySelector('#gestures').textContent=this.running?'Disable gestures':'Enable gestures'
    const label=document.querySelector('#cameraState')
    if(label.textContent===text)return
    label.textContent=text
  }
  async start(){
    if(this.running){this.resume();return}
    const id=this.running=Symbol()
    this.state('Starting')
    this.status('Starting camera…')
    this.openTimer=setTimeout(()=>{
      if(this.running===id)this.stop('Camera timed out. Check permission and try again.')
    },20000)
    try {
      const stream=await navigator.mediaDevices.getUserMedia({video:{width:640,height:480}})
      if(this.running!==id)return stream.getTracks().forEach(t=>t.stop())
      this.video.srcObject=stream
      const track=stream.getVideoTracks()[0]
      track.onended=()=>{if(this.running===id)this.stop('Camera disconnected. Say “Hey Meo, enable gestures” to retry.')}
      document.querySelector('#preview').hidden=false
      this.capture=window.ImageCapture?new ImageCapture(track):null
      const playing=this.video.play()
      if(this.capture)playing.catch(()=>{})
      else await playing
      if(this.running!==id)return
      clearTimeout(this.openTimer)
      this.connect(id,0)
    }catch(error){
      if(this.running===id)this.stop(error.name==='NotAllowedError'?'Allow camera access in Chrome.':'Camera unavailable. Check the device and try again.')
    }
  }
  resume(){
    if(!this.running || !this.video.srcObject)return
    if(this.video.paused)this.video.play().catch(()=>{})
    if(this.deadline && Date.now()>this.deadline)this.reconnect?.()
  }
  connect(id,attempt){
    if(this.running!==id)return
    const fingers=new Fingers()
    this.state('Connecting')
    const ws=this.ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws/gestures')
    const current=()=>this.running===id && this.ws===ws
    const reconnect=this.reconnect=()=>{
      if(!current())return
      this.detach()
      this.cursor.hidden=true
      this.state('Retrying')
      this.status('Hand tracking interrupted · reconnecting…')
      this.retry=setTimeout(()=>this.connect(id,attempt+1),Math.min(8000,500*2**Math.min(attempt,4)))
    }
    const watch=()=>{
      clearTimeout(this.watchdog)
      this.deadline=Date.now()+15000
      this.watchdog=setTimeout(reconnect,15000)
    }
    const frame=async()=>{
      if(!current())return
      watch()
      try {
        // Hidden tabs may stop painting <video>. Read the camera track directly.
        let bitmap
        if(this.capture && (document.hidden || this.video.readyState<2)){
          try {bitmap=await this.capture.grabFrame()}catch{this.capture=null}
        }
        try {
          if(!current())return
          if(!bitmap && this.video.readyState<2)return reconnect()
          this.ctx.drawImage(bitmap||this.video,0,0,480,360)
        }finally{bitmap?.close()}
        this.ctx.canvas.toBlob(blob=>{
          if(!current())return
          if(!blob || ws.readyState!==1)return reconnect()
          ws.send(blob)
        },'image/jpeg',.78)
      }catch{reconnect()}
    }
    watch()
    ws.onopen=()=>{
      if(!current())return
      this.status('Point with your index finger')
      frame()
    }
    ws.onerror=ws.onclose=reconnect
    ws.onmessage=async event=>{
      if(!current())return
      attempt=0
      try {
        const points=JSON.parse(event.data)
        this.draw(points)
        const {point,action,value}=fingers.update(points)
        this.state(point?'Tracking':points.length?'Hand detected · extend index finger':'Ready')
        this.cursor.hidden=!point
        if(!point)return
        const x=point[0]*(innerWidth-1),y=point[1]*(innerHeight-1)
        this.cursor.style.transform='translate('+x+'px,'+y+'px)'
        if(document.hasFocus() && document.visibilityState==='visible'){
          if(action==='click')return this.clickPortal(x,y)
          if(action==='right click')return this.status('Right-click is available on other Chrome tabs.')
          if(action?.startsWith('scroll'))document.querySelector('#results').scrollBy(0,action==='scroll up'?-30:30)
        } else {
          await this.send('point',point.join(','))
          if(action && current())await this.send(action,value)
        }
      }catch(error){if(current())this.status(error.message)}
      finally {frame()}
    }
  }
  detach(){
    clearTimeout(this.watchdog)
    clearTimeout(this.retry)
    this.deadline=0
    const ws=this.ws
    this.ws=null
    if(ws){
      ws.onopen=ws.onclose=ws.onerror=ws.onmessage=null
      ws.close()
    }
  }
  stop(message='Camera off'){
    clearTimeout(this.openTimer)
    this.running=null
    this.detach()
    this.video.srcObject?.getTracks().forEach(t=>t.stop())
    this.video.srcObject=null
    this.capture=null
    this.cursor.hidden=document.querySelector('#preview').hidden=true
    this.state('Off')
    this.status(message)
  }
}
