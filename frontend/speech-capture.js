class SpeechCapture extends AudioWorkletProcessor {
  constructor(){
    super()
    this.samples=new Int16Array(16000*15)
    this.length=this.voiced=this.quiet=0
    this.floor=.0006
    this.minimum=.012
    this.ratio=3.6
    this.required=3200
    this.low=Infinity
    this.high=0
    this.dynamic=false
    this.elapsed=0
    this.port.onmessage=({data})=>{
      if(data.filter){
        const normal=data.filter==='normal', max=data.filter==='max'
        this.minimum=normal ? .0025 : max ? .032 : .012
        this.ratio=normal ? 2.8 : max ? 4.5 : 3.6
        this.required=normal ? 1920 : max ? 3840 : 3200
      }
      if(data.reset || data.filter){
        this.length=this.voiced=this.quiet=0
        this.dynamic=false
      }
    }
  }
  process(inputs){
    const data=inputs[0]?.[0]
    if(!data)return true
    let energy=0
    for(const sample of data)energy+=sample*sample
    const rms=Math.sqrt(energy/data.length)
    this.low=Math.min(this.low,rms)
    this.high=Math.max(this.high,rms)
    this.elapsed+=data.length
    const threshold=Math.max(this.minimum,this.ratio*this.floor)
    if(this.elapsed>=1600){
      // Learn sustained room noise, including a fan already running at startup.
      // Speech varies within a syllable. Avoid raising the floor on those peaks.
      if(this.high<1.7*this.low){
        this.floor+=.45*(this.low-this.floor)
      }else if(this.voiced && this.high>1.9*this.low && this.high>threshold){
        this.dynamic=true
      }
      this.port.postMessage({level:Math.min(1,Math.sqrt(this.high*10))})
      this.low=Infinity
      this.high=0
      this.elapsed=0
    }
    if(rms<this.floor)this.floor+=.05*(rms-this.floor)
    if(rms>threshold){
      this.voiced+=data.length
      this.quiet=0
    }else this.quiet+=data.length
    // Keep the quiet onset of "Hey" even when "Jarvis" is much louder.
    if(!this.voiced && this.length>=6400){
      this.samples.copyWithin(0,data.length,this.length)
      this.length-=data.length
    }
    for(const sample of data)this.samples[this.length++]=Math.max(-32768,Math.min(32767,sample*32768))
    // Allow a pause before a trailing destination such as "in YouTube".
    const endSilence=this.length-this.quiet<2*16000?5120:12000
    if(this.length+data.length>this.samples.length || (this.voiced && this.quiet>=endSilence)){
      if(this.voiced>=this.required && this.dynamic){
        const clip=this.samples.slice(0,this.length)
        let peak=0
        for(const sample of clip)peak=Math.max(peak,Math.abs(sample))
        const gain=Math.min(this.minimum<.01?6:1,16000/peak)
        if(gain>1)for(let i=0;i<clip.length;i++)clip[i]*=gain
        this.port.postMessage(clip,[clip.buffer])
      }
      this.length=this.voiced=this.quiet=0
      this.dynamic=false
    }
    return true
  }
}
registerProcessor('speech-capture',SpeechCapture)
