const paths=[[0,1,2,3,4],[0,5,6,7,8],[5,9,10,11,12],[9,13,14,15,16],[13,17,18,19,20],[17,0]]
const clamp=x=>Math.min(1,Math.max(0,x))

export class Fingers {
  constructor(){this.lastTap=-Infinity;this.reset()}
  reset(){this.up=null;this.point=null;this.anchor=null;this.last=-Infinity;this.armed=false}
  update(p,now=performance.now()) {
    if(now-this.last>400 || p.length!==21) this.reset()
    if(p.length!==21) return {}
    this.last=now
    const distance=(a,b)=>Math.hypot(p[a][0]-p[b][0],p[a][1]-p[b][1])
    const size=distance(0,9)
    if(size<.07){this.reset();return {}}
    const up=[8,12,16,20].map(i=>p[i-2][1]-p[i][1]>.1*size)
    const gap=distance(4,8)/size
    const old=this.up
    this.up=up
    if(up[2]||up[3]){this.reset();return {}}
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
      const target=p[8].map(n=>clamp((n-.15)/.7))
      this.point=this.point?target.map((n,i)=>this.point[i]+.38*(n-this.point[i])):target
      if(old?.[0] && old[1]===up[1] && now-this.lastTap>550)this.armed=true
    }
    return {point:this.point}
  }
}

export class GestureAgent {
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
  async start(){
    const id=this.running=Symbol()
    document.querySelector('#camera').setAttribute('aria-pressed','true')
    this.status('Starting camera…')
    try {
      const stream=await navigator.mediaDevices.getUserMedia({video:{width:640,height:480}})
      if(this.running!==id) return stream.getTracks().forEach(t=>t.stop())
      this.video.srcObject=stream
      stream.getVideoTracks()[0].onended=()=>{if(this.running===id)this.stop('Camera disconnected')}
      await this.video.play()
      if(this.running!==id)return
      document.querySelector('#preview').hidden=false
      this.connect(id,0)
    }catch{if(this.running===id)this.stop('Allow camera access in Chrome.')}
  }
  connect(id,attempt){
      if(this.running!==id)return
      const fingers=new Fingers()
      const ws=this.ws=new WebSocket('ws://'+location.host+'/ws/gestures')
      const current=()=>this.running===id && this.ws===ws
      const frame=()=>{
        if(!current())return
        clearTimeout(this.watchdog)
        this.watchdog=setTimeout(()=>{if(current())ws.close()},15000)
        this.ctx.drawImage(this.video,0,0,480,360)
        this.ctx.canvas.toBlob(blob=>{
          if(current() && blob && ws.readyState===1)ws.send(blob)
        },'image/jpeg',.78)
      }
      ws.onopen=()=>{if(this.running===id){this.status('Point with your index finger');frame()}}
      ws.onclose=()=>{
        if(!current())return
        clearTimeout(this.watchdog)
        this.cursor.hidden=true
        this.ws=null
        if(attempt>=6)return this.stop('Tracking unavailable. Check FastAPI and turn gestures on again.')
        this.status('Hand tracking interrupted · reconnecting…')
        this.retry=setTimeout(()=>this.connect(id,attempt+1),Math.min(8000,500*2**attempt))
      }
      ws.onmessage=async event=>{
        if(!current())return
        attempt=0
        const points=JSON.parse(event.data)
        this.draw(points)
        const {point,action,value}=fingers.update(points)
        this.cursor.hidden=!point
        try {
          if(point){
            const x=point[0]*(innerWidth-1),y=point[1]*(innerHeight-1)
            this.cursor.style.transform='translate('+x+'px,'+y+'px)'
            if(document.hasFocus() && document.visibilityState==='visible'){
              if(action==='click')document.elementFromPoint(x,y)?.closest('button')?.click()
              else if(action==='right click')document.querySelector('#meo').click()
            } else {
              await this.send('point',point.join(','))
              if(action && current())await this.send(action,value)
            }
          }
        } catch(error){this.status(error.message)}
        frame()
      }
  }
  stop(message='Camera off'){
    clearTimeout(this.watchdog)
    clearTimeout(this.retry)
    this.running=null
    this.ws?.close()
    this.video.srcObject?.getTracks().forEach(t=>t.stop())
    this.video.srcObject=null
    this.cursor.hidden=document.querySelector('#preview').hidden=true
    document.querySelector('#camera').setAttribute('aria-pressed','false')
    this.status(message)
  }
}
