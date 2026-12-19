const paths = [[0,1,2,3,4],[0,5,6,7,8],[5,9,10,11,12],[9,13,14,15,16],[13,17,18,19,20],[17,0]]
const idle = [[.42,.91],[.31,.78],[.22,.63],[.14,.52],[.08,.41],[.34,.45],[.32,.32],[.31,.19],[.3,.09],[.48,.42],[.48,.27],[.48,.14],[.48,.04],[.61,.46],[.63,.32],[.65,.21],[.67,.13],[.73,.53],[.76,.42],[.8,.33],[.83,.26]]
const labels = {absent:'Show your hand', rest:'Hand detected', point:'Pointing', hold:'Pinching', click:'Clicked', scroll:'Scrolling'}

export class GestureAgent {
  constructor(state, send) {
    this.state = state
    this.send = send
    this.video = document.querySelector('video')
    this.overlay = document.querySelector('#skeleton').getContext('2d')
    const canvas = document.createElement('canvas')
    canvas.width = 480
    canvas.height = 360
    this.ctx = canvas.getContext('2d')
    this.ctx.setTransform(-1,0,0,1,480,0)
    this.draw(idle)
  }
  draw(points) {
    const c = this.overlay
    c.clearRect(0,0,480,360)
    if (!points) return
    c.strokeStyle = points === idle ? '#bacad4' : '#64ffdf'
    c.lineWidth = 6
    for (const path of paths) {
      c.beginPath()
      for (const index of path) c.lineTo(points[index][0]*480,points[index][1]*360)
      c.stroke()
    }
    c.fillStyle = points === idle ? '#94acbb' : 'white'
    for (const [x,y] of points) {
      c.beginPath()
      c.arc(x*480,y*360,10,0,Math.PI*2)
      c.fill()
    }
  }
  async start() {
    const token = this.token = Symbol()
    this.state(true,'Starting…')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({video:{width:640,height:480}})
      if (token !== this.token) return stream.getTracks().forEach(t=>t.stop())
      this.video.srcObject = stream
      stream.getVideoTracks()[0].onended = () => {
        if (token === this.token) this.stop('Camera disconnected')
      }
      await this.video.play()
      if (token !== this.token) return
      this.video.hidden = false
      this.frame()
    } catch {
      if (token === this.token) this.stop('Check camera access')
    }
  }
  // One frame in flight keeps stale gestures out of the command queue.
  frame() {
    const token = this.token
    if (!token || !this.video.srcObject) return
    this.ctx.drawImage(this.video,0,0,480,360)
    this.ctx.canvas.toBlob(blob=>{
      if (token !== this.token) return
      if (blob) this.send(blob)
      else this.stop('Frame unavailable')
    },'image/jpeg',.78)
  }
  receive(result) {
    if (!this.token) return
    this.draw(result.landmarks)
    this.state(true,labels[result.mode])
    this.frame()
  }
  stop(label = 'Camera off') {
    this.token = null
    this.video.srcObject?.getTracks().forEach(t=>t.stop())
    this.video.srcObject = null
    this.video.hidden = true
    this.draw(idle)
    this.state(false,label)
  }
}
