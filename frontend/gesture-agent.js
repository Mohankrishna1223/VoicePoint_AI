const HAND_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4],       // Thumb
  [0, 5], [5, 6], [6, 7], [7, 8],       // Index
  [0, 9], [9, 10], [10, 11], [11, 12],  // Middle
  [0, 13], [13, 14], [14, 15], [15, 16],// Ring
  [0, 17], [17, 18], [18, 19], [19, 20],// Pinky
  [5, 9], [9, 13], [13, 17],            // Palm
];

/**
 * GestureAnimationAgent tracks hand landmarks via MediaPipe Hands,
 * renders animated skeleton & fingertip trails, and dispatches pointer/pinch actions.
 */
export class GestureAnimationAgent {
  constructor({ videoEl, canvasEl, cursorEl, onStateChange, onHoverButton, onPinchClick, onError }) {
    this.videoEl = videoEl;
    this.canvasEl = canvasEl;
    this.ctx = canvasEl.getContext("2d");
    this.cursorEl = cursorEl;

    this.onStateChange = onStateChange || (() => {});
    this.onHoverButton = onHoverButton || (() => {});
    this.onPinchClick = onPinchClick || (() => {});
    this.onError = onError || (() => {});

    this.mediaStream = null;
    this.hands = null;
    this.rafId = null;
    this.lastHoveredBtn = null;
    this.prevIndexY = null;
    this.prevMiddleY = null;
    this.lastTapTime = 0;
    this.trail = [];
  }

  get isRunning() {
    return Boolean(this.mediaStream);
  }

  _clearHover() {
    if (this.lastHoveredBtn) {
      this.lastHoveredBtn.classList.remove("pointed");
      this.lastHoveredBtn = null;
    }
  }

  _spawnPinchRipple(x, y) {
    const ripple = document.createElement("div");
    ripple.className = "pinch-ripple";
    ripple.style.left = `${x}px`;
    ripple.style.top = `${y}px`;
    document.body.appendChild(ripple);
    ripple.addEventListener("animationend", () => ripple.remove());
  }

  _drawHandAnimation(landmarks) {
    const w = (this.canvasEl.width = this.videoEl.videoWidth || 320);
    const h = (this.canvasEl.height = this.videoEl.videoHeight || 240);
    this.ctx.clearRect(0, 0, w, h);

    // Draw glowing skeleton connections
    this.ctx.strokeStyle = "rgba(56, 189, 248, 0.75)";
    this.ctx.lineWidth = 2;
    for (const [a, b] of HAND_CONNECTIONS) {
      const p1 = landmarks[a];
      const p2 = landmarks[b];
      this.ctx.beginPath();
      this.ctx.moveTo(p1.x * w, p1.y * h);
      this.ctx.lineTo(p2.x * w, p2.y * h);
      this.ctx.stroke();
    }

    // Draw fading fingertip trail
    const tip = landmarks[8];
    this.trail.push({ x: tip.x * w, y: tip.y * h });
    if (this.trail.length > 14) this.trail.shift();

    for (let i = 1; i < this.trail.length; i++) {
      const alpha = i / this.trail.length;
      this.ctx.strokeStyle = `rgba(34, 211, 238, ${alpha * 0.85})`;
      this.ctx.lineWidth = 2 + alpha * 2;
      this.ctx.beginPath();
      this.ctx.moveTo(this.trail[i - 1].x, this.trail[i - 1].y);
      this.ctx.lineTo(this.trail[i].x, this.trail[i].y);
      this.ctx.stroke();
    }

    // Draw joint nodes, highlighting index (8) and middle (12) fingertips
    landmarks.forEach((lm, idx) => {
      const isTip = idx === 8 || idx === 12;
      this.ctx.fillStyle = isTip ? "#f43f5e" : "#38bdf8";
      this.ctx.beginPath();
      this.ctx.arc(lm.x * w, lm.y * h, isTip ? 5 : 2.5, 0, Math.PI * 2);
      this.ctx.fill();
    });
  }

  _handleResults(res) {
    const landmarks = res.multiHandLandmarks && res.multiHandLandmarks[0];
    if (!landmarks) {
      this.ctx.clearRect(0, 0, this.canvasEl.width, this.canvasEl.height);
      this.cursorEl.hidden = true;
      this._clearHover();
      this.trail = [];
      this.prevIndexY = null;
      this.prevMiddleY = null;
      return;
    }

    this._drawHandAnimation(landmarks);

    const indexTip = landmarks[8];
    const middleTip = landmarks[12];
    const screenX = (1 - indexTip.x) * window.innerWidth;
    const screenY = indexTip.y * window.innerHeight;

    this.cursorEl.hidden = false;
    this.cursorEl.style.left = `${screenX}px`;
    this.cursorEl.style.top = `${screenY}px`;

    const target = document.elementFromPoint(screenX, screenY);
    const targetBtn = target ? target.closest("button") : null;

    if (targetBtn !== this.lastHoveredBtn) {
      this._clearHover();
      if (targetBtn) {
        targetBtn.classList.add("pointed");
        this.lastHoveredBtn = targetBtn;
        this.onHoverButton(targetBtn);
      }
    }

    const dyIndex = this.prevIndexY !== null ? indexTip.y - this.prevIndexY : 0;
    const dyMiddle = this.prevMiddleY !== null ? middleTip.y - this.prevMiddleY : 0;
    this.prevIndexY = indexTip.y;
    this.prevMiddleY = middleTip.y;

    const tapThreshold = 0.035;
    const indexTapped = dyIndex > tapThreshold;
    const middleTapped = dyMiddle > tapThreshold;
    const now = Date.now();

    this.cursorEl.classList.toggle("pinching", indexTapped || middleTapped);

    if (now - this.lastTapTime > 450) {
      if (indexTapped && middleTapped) {
        this.lastTapTime = now;
        this._spawnPinchRipple(screenX, screenY);
        if (target) {
          target.dispatchEvent(
            new MouseEvent("contextmenu", {
              bubbles: true,
              cancelable: true,
              clientX: screenX,
              clientY: screenY,
            }),
          );
        }
      } else if (indexTapped) {
        this.lastTapTime = now;
        this._spawnPinchRipple(screenX, screenY);
        if (targetBtn) {
          this.onPinchClick(targetBtn);
        } else if (target) {
          target.click();
        }
      }
    }
  }

  async _loop() {
    if (!this.mediaStream) return;
    if (this.videoEl.readyState >= 2 && this.hands) {
      await this.hands.send({ image: this.videoEl });
    }
    this.rafId = requestAnimationFrame(() => this._loop());
  }

  async start() {
    if (this.mediaStream) return;
    if (!window.Hands) {
      this.onError("MediaPipe Hands failed to load. Check your internet connection.");
      return;
    }

    try {
      this.mediaStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: 320, height: 240 },
      });
      this.videoEl.srcObject = this.mediaStream;
      this.onStateChange("running");

      if (!this.hands) {
        this.hands = new window.Hands({
          locateFile: (file) =>
            `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}`,
        });
        this.hands.setOptions({
          maxNumHands: 1,
          modelComplexity: 1,
          minDetectionConfidence: 0.6,
          minTrackingConfidence: 0.6,
        });
        this.hands.onResults((res) => this._handleResults(res));
      }

      this._loop();
    } catch (err) {
      this.onStateChange("error");
      this.onError(err.message);
    }
  }

  stop() {
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    if (this.mediaStream) {
      for (const track of this.mediaStream.getTracks()) {
        track.stop();
      }
      this.mediaStream = null;
    }
    this.videoEl.srcObject = null;
    this.cursorEl.hidden = true;
    this._clearHover();
    this.trail = [];
    this.onStateChange("idle");
  }

  toggle() {
    if (this.isRunning) {
      this.stop();
    } else {
      this.start();
    }
  }
}
