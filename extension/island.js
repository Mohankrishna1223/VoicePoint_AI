(() => {
  if (window.__voicepointIslandLoaded) return;
  window.__voicepointIslandLoaded = true;

  const host = document.createElement("div");
  host.id = "voicepoint-dynamic-island-host";
  host.style.cssText = "all:initial;position:fixed;top:0;left:0;width:0;height:0;z-index:2147483647;pointer-events:none;";

  const shadow = host.attachShadow({ mode: "closed" });
  shadow.innerHTML = `
    <style>
      #island {
        position: fixed;
        top: 12px;
        left: 50%;
        transform: translateX(-50%);
        z-index: 2147483647;
        height: 40px;
        width: 40px;
        padding: 0;
        border-radius: 999px;
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 0;
        overflow: hidden;
        background: radial-gradient(circle at 30% 25%, #1b2638 0%, #06090f 68%, #000 100%);
        border: 1px solid rgba(132, 237, 215, 0.35);
        box-shadow:
          0 8px 22px rgba(0, 0, 0, 0.52),
          0 0 16px rgba(87, 213, 196, 0.38),
          0 0 32px rgba(99, 102, 241, 0.2),
          inset 0 1px 1px rgba(255, 255, 255, 0.18);
        transition:
          width 0.45s cubic-bezier(0.22, 1.25, 0.36, 1),
          height 0.35s cubic-bezier(0.22, 1.25, 0.36, 1),
          padding 0.35s ease,
          gap 0.3s ease,
          border-color 0.3s ease,
          box-shadow 0.4s ease;
        pointer-events: auto;
        cursor: pointer;
        user-select: none;
        animation: island-breathe 3.2s ease-in-out infinite;
        font-family: system-ui, -apple-system, sans-serif;
      }
      #island::before {
        content: "";
        position: absolute;
        inset: 1px;
        border-radius: inherit;
        background: linear-gradient(120deg, transparent 20%, rgba(126, 243, 217, 0.14) 50%, transparent 80%);
        opacity: 0.75;
        pointer-events: none;
      }
      .orb {
        flex: 0 0 22px;
        width: 22px;
        height: 22px;
        border-radius: 50%;
        background: radial-gradient(circle at 32% 30%, #e6fff9 0%, #67efd0 34%, #38bdf8 68%, #6366f1 100%);
        box-shadow: 0 0 12px rgba(103, 239, 208, 0.8), 0 0 24px rgba(56, 189, 248, 0.45);
        transition: transform 0.35s cubic-bezier(0.22, 1.25, 0.36, 1);
      }
      .wave {
        display: flex;
        align-items: center;
        gap: 3px;
        width: 0;
        opacity: 0;
        overflow: hidden;
        transform: scaleX(0.6);
        transition: width 0.35s ease, opacity 0.25s ease, transform 0.35s ease;
      }
      .wave i {
        display: block;
        width: 3px;
        height: 6px;
        border-radius: 999px;
        background: linear-gradient(180deg, #a7fff0 0%, #38bdf8 55%, #818cf8 100%);
        box-shadow: 0 0 6px rgba(103, 239, 208, 0.7);
      }
      .label {
        width: 0;
        opacity: 0;
        overflow: hidden;
        white-space: nowrap;
        font-size: 13px;
        font-weight: 600;
        letter-spacing: -0.2px;
        color: #f1fafb;
        transition: width 0.35s ease, opacity 0.25s ease;
      }
      #island.active {
        width: 220px;
        height: 44px;
        padding: 0 16px 0 11px;
        gap: 10px;
        justify-content: flex-start;
        border-color: rgba(126, 243, 217, 0.65);
        box-shadow:
          0 12px 32px rgba(0, 0, 0, 0.65),
          0 0 24px rgba(103, 239, 208, 0.45),
          0 0 46px rgba(56, 189, 248, 0.26),
          inset 0 1px 2px rgba(255, 255, 255, 0.24);
        animation: none;
      }
      #island.active .wave {
        width: 30px;
        opacity: 1;
        transform: scaleX(1);
      }
      #island.active .label {
        width: auto;
        opacity: 1;
      }
      #island.awake .orb,
      #island.speaking .orb {
        animation: orb-glow 1.25s ease-in-out infinite;
      }
      #island.busy .orb {
        background: conic-gradient(from 0deg, #a7fff0, #38bdf8, #818cf8, #a7fff0);
        animation: spin 1.1s linear infinite;
      }
      #island.active .wave i {
        animation: wave-bar 0.95s ease-in-out infinite;
      }
      .wave i:nth-child(2) { animation-delay: 0.12s; }
      .wave i:nth-child(3) { animation-delay: 0.24s; }
      .wave i:nth-child(4) { animation-delay: 0.36s; }
      .wave i:nth-child(5) { animation-delay: 0.48s; }
      #island.speaking .wave i { animation-duration: 0.52s; }
      #island.busy .wave i {
        background: linear-gradient(180deg, #7ef3d9 0%, #34d399 60%, #38bdf8 100%);
        animation-duration: 0.7s;
      }
      @keyframes island-breathe {
        0%, 100% { box-shadow: 0 8px 22px rgba(0,0,0,0.52), 0 0 16px rgba(87,213,196,0.34), 0 0 32px rgba(99,102,241,0.18), inset 0 1px 1px rgba(255,255,255,0.18); }
        50% { box-shadow: 0 10px 26px rgba(0,0,0,0.58), 0 0 24px rgba(103,239,208,0.6), 0 0 42px rgba(56,189,248,0.3), inset 0 1px 1px rgba(255,255,255,0.24); }
      }
      @keyframes orb-glow {
        0%, 100% { transform: scale(1.02); }
        50% { transform: scale(1.14); }
      }
      @keyframes wave-bar {
        0%, 100% { height: 6px; }
        50% { height: 20px; }
      }
      @keyframes spin { to { transform: rotate(1turn); } }
      @media (prefers-reduced-motion: reduce) {
        #island, .orb, .wave i { animation: none !important; transition: none !important; }
      }
    </style>
    <div id="island" role="button" tabindex="0" aria-label="Open VoicePoint launcher" title="Open VoicePoint">
      <span class="orb"></span>
      <span class="wave"><i></i><i></i><i></i><i></i><i></i></span>
      <span class="label">Jarvis</span>
    </div>
  `;

  const island = shadow.getElementById("island");
  const label = shadow.querySelector(".label");

  function applyState(state = {}) {
    const awake = Boolean(state.awake);
    const busy = Boolean(state.busy);
    const speaking = Boolean(state.speaking);
    island.classList.toggle("active", awake || busy || speaking);
    island.classList.toggle("awake", awake);
    island.classList.toggle("busy", busy);
    island.classList.toggle("speaking", speaking);
    label.textContent = typeof state.label === "string" && state.label ? state.label : "Jarvis";
  }

  function openLauncher() {
    chrome.runtime.sendMessage({ type: "voicepoint-open-launcher" });
  }

  island.addEventListener("click", openLauncher);
  island.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openLauncher();
    }
  });

  chrome.runtime.onMessage.addListener((message) => {
    if (message?.type === "voicepoint-state") {
      applyState(message.state);
    }
  });

  document.documentElement.appendChild(host);
  chrome.runtime.sendMessage({ type: "voicepoint-get-state" }, (response) => {
    if (chrome.runtime.lastError) return;
    if (response?.state) applyState(response.state);
  });
})();
