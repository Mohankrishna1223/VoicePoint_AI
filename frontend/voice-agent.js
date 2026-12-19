/**
 * VoiceCommandAgent wraps the browser Web Speech API and emits
 * structured command events for the UI.
 */
export class VoiceCommandAgent {
  constructor({ onStateChange, onTranscript, onCommand, onError } = {}) {
    this.onStateChange = onStateChange || (() => {});
    this.onTranscript = onTranscript || (() => {});
    this.onCommand = onCommand || (() => {});
    this.onError = onError || (() => {});

    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;

    this.supported = Boolean(SpeechRecognition);
    this.isListening = false;
    this.recognition = null;

    if (this.supported) {
      this.recognition = new SpeechRecognition();
      this.recognition.lang = "en-US";
      this.recognition.continuous = true;
      this.recognition.interimResults = true;
      this._bindEvents();
    }
  }

  _bindEvents() {
    this.recognition.onresult = (event) => {
      const latest = event.results[event.results.length - 1];
      const transcript = latest[0].transcript.trim();
      this.onTranscript(transcript, latest.isFinal);

      if (latest.isFinal) {
        this.onCommand(this.parseCommand(transcript), transcript);
      }
    };

    this.recognition.onerror = (event) => {
      this.isListening = false;
      this.onStateChange("error");
      this.onError(event.error);
    };

    this.recognition.onend = () => {
      if (this.isListening) {
        this.recognition.start();
      } else {
        this.onStateChange("idle");
      }
    };
  }

  parseCommand(raw) {
    const text = raw.trim().replace(/[.,!?]+$/, "");
    const lower = text.toLowerCase();
    const searchMatch = text.match(/^(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$/i);

    if (searchMatch) {
      return { type: "search", query: searchMatch[1].trim() };
    }
    if (/^(?:open(?:\s+this)?|click|select)$/i.test(lower)) {
      return { type: "open" };
    }
    if (lower === "clear" || lower === "reset") {
      return { type: "clear" };
    }
    if (lower === "scroll down" || lower === "down") {
      return { type: "scroll", direction: "down" };
    }
    if (lower === "scroll up" || lower === "up") {
      return { type: "scroll", direction: "up" };
    }
    return { type: "unknown", raw: text };
  }

  start() {
    if (!this.supported || this.isListening) return false;
    this.isListening = true;
    this.recognition.start();
    this.onStateChange("listening");
    return true;
  }

  stop() {
    if (!this.supported || !this.isListening) return;
    this.isListening = false;
    this.recognition.stop();
    this.onStateChange("idle");
  }

  toggle() {
    if (this.isListening) {
      this.stop();
    } else {
      this.start();
    }
    return this.isListening;
  }
}
