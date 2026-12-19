export class VoiceAgent {
  constructor(state, transcript, command) {
    this.state = state
    this.transcript = transcript
    this.command = command
  }
  start() {
    const Speech = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!Speech) return this.state(false, 'Use Chrome for speech')
    const engine = this.engine = new Speech()
    engine.lang = 'en-US'
    engine.continuous = true
    engine.interimResults = true
    this.state(true, 'Starting…')
    engine.onstart = () => {
      if (this.engine === engine) this.state(true, 'Listening…')
    }
    engine.onresult = event => {
      for (let i = event.resultIndex; i < event.results.length && this.engine === engine; i++) {
        const result = event.results[i]
        const text = result[0].transcript.trim()
        if (text) this.transcript(text)
        if (result.isFinal && text) this.command(text)
      }
    }
    engine.onerror = event => {
      if (this.engine === engine && event.error !== 'no-speech') this.stop('Speech error • ' + event.error)
    }
    const begin = () => {
      if (this.engine !== engine) return
      try { engine.start() } catch { this.stop('Could not start speech') }
    }
    engine.onend = () => {
      if (this.engine === engine) this.timer = setTimeout(begin, 500)
    }
    begin()
  }
  stop(label = 'Microphone off') {
    clearTimeout(this.timer)
    const engine = this.engine
    this.engine = null
    engine?.abort()
    this.state(false, label)
  }
}
