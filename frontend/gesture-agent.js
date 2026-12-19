const HAND_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [0, 9], [9, 10], [10, 11], [11, 12],
  [0, 13], [13, 14], [14, 15], [15, 16],
  [0, 17], [17, 18], [18, 19], [19, 20],
  [5, 9], [9, 13], [13, 17],
];

/**
 * GestureAnimationAgent connects to the Python OpenCV + MediaPipe WebSocket
 * (/ws/gestures), renders animated hand skeleton & trails, and dispatches
 * smooth cursor movement + left/right clicks.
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

    this.ws = null;
    this.lastHoveredBtn = null;
    this.trail = [];
    this.bgImage = new Image();
  }

  get isRunning() {
    return Boolean(this.ws && this.ws.readyState === WebSocket.OPEN);
  }

  _clearHover() {
    if (this.lastHoveredBtn) {
      this.lastHoveredBtn.classList.remove("pointed");
      this.lastHoveredBtn = null;
    }
  }

  _spawnRipple(x, y) {
    const ripple = document.createElement("div");
    ripple.className = "pinch-ripple";
    ripple.style.left = `${x}px`;
    ripple.style.top = `${y}px`;
    document.body.appendChild(ripple);
    ripple.addEventListener("animationend", () => ripple.remove());
  }

  _drawHandAnimation(landmarks) {
    const w = (this.canvasEl.width = 320);
    const h = (this.canvasEl.height = 240);

    this.ctx.strokeStyle = "rgba(56, 189, 248, 0.75)";
    this.ctx.lineWidth = 2;
    for (const [a, b] of HAND_CONNECTIONS) {
      const [x1, y1] = landmarks[a];
      const [x2, y2] = landmarks[b];
      this.ctx.beginPath();
      this.ctx.moveTo(x1 * w, y1 * h);
      this.ctx.lineTo(x2 * w, y2 * h);
      this.ctx.stroke();
    }

    const [tx, ty] = landmarks[8];
    this.trail.push({ x: tx * w, y: ty * h });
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

    landmarks.forEach(([x, y], idx) => {
      const isTip = idx === 8 || idx === 12;
      this.ctx.fillStyle = isTip ? "#f43f5e" : "#38bdf8";
      this.ctx.beginPath();
      this.ctx.arc(x * w, y * h, isTip ? 5 : 2.5, 0, Math.PI * 2);
      this.ctx.fill();
    });
  }

  _handleMessage(data) {
    if (data.error) {
      this.onError(data.error);
      this.stop();
      return;
    }

    if (data.frame) {
      this.bgImage.onload = () => {
        const w = (this.canvasEl.width = 320);
        const h = (this.canvasEl.height = 240);
        this.ctx.drawImage(this.bgImage, 0, 0, w, h);
        if (data.landmarks) {
          this._drawHandAnimation(data.landmarks);
        }
      };
      this.bgImage.src = `data:image/jpeg;base64,${data.frame}`;
    }

    if (!data.detected) {
      if (!data.frame) {
        this.ctx.clearRect(0, 0, this.canvasEl.width, this.canvasEl.height);
      }
      this.cursorEl.hidden = true;
      this._clearHover();
      this.trail = [];
      return;
    }

    if (!data.frame && data.landmarks) {
      this.ctx.clearRect(0, 0, this.canvasEl.width, this.canvasEl.height);
      this._drawHandAnimation(data.landmarks);
    }

    const screenX = data.x * window.innerWidth;
    const screenY = data.y * window.innerHeight;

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

    this.cursorEl.classList.toggle("pinching", data.left_click || data.right_click);

    if (data.right_click) {
      this._spawnRipple(screenX, screenY);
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
    } else if (data.left_click) {
      this._spawnRipple(screenX, screenY);
      if (targetBtn) {
        this.onPinchClick(targetBtn);
      } else if (target) {
        target.click();
      }
    }
  }

  start() {
    if (this.ws) return;
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    this.ws = new WebSocket(`${proto}//${location.host}/ws/gestures`);

    this.ws.onopen = () => {
      this.onStateChange("running");
    };

    this.ws.onmessage = (event) => {
      this._handleMessage(JSON.parse(event.data));
    };

    this.ws.onerror = () => {
      this.onError("WebSocket connection to /ws/gestures failed.");
      this.stop();
    };

    this.ws.onclose = () => {
      this.ws = null;
      this.cursorEl.hidden = true;
      this._clearHover();
      this.onStateChange("idle");
    };
  }

  stop() {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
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
