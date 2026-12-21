const LAUNCHER_URL = "http://127.0.0.1:8000/";
const STATUS_WS = "ws://127.0.0.1:8000/ws/status";

let state = { awake: false, busy: false, speaking: false, label: "Jarvis" };
let socket = null;
let reconnectTimer = null;

function broadcast(nextState) {
  state = nextState;
  chrome.tabs.query({}, (tabs) => {
    for (const tab of tabs) {
      if (!tab.id) continue;
      chrome.tabs.sendMessage(tab.id, { type: "voicepoint-state", state }, () => {
        // Ignore tabs without the content script (chrome://, Web Store, launcher).
        void chrome.runtime.lastError;
      });
    }
  });
}

function connect() {
  if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) {
    return;
  }
  clearTimeout(reconnectTimer);
  try {
    const ws = new WebSocket(STATUS_WS);
    socket = ws;
    ws.onmessage = (event) => {
      try {
        const parsed = JSON.parse(event.data);
        broadcast({
          awake: Boolean(parsed.awake),
          busy: Boolean(parsed.busy),
          speaking: Boolean(parsed.speaking),
          label: typeof parsed.label === "string" && parsed.label ? parsed.label : "Jarvis",
        });
      } catch {
        // Ignore malformed payloads.
      }
    };
    ws.onclose = () => {
      if (socket !== ws) return;
      socket = null;
      broadcast({ awake: false, busy: false, speaking: false, label: "Jarvis" });
      reconnectTimer = setTimeout(connect, 2500);
    };
    ws.onerror = () => {
      ws.close();
    };
  } catch {
    reconnectTimer = setTimeout(connect, 2500);
  }
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === "voicepoint-get-state") {
    connect();
    sendResponse({ state });
    return;
  }
  if (message?.type === "voicepoint-open-launcher") {
    chrome.tabs.query({ url: ["http://127.0.0.1:8000/*", "http://localhost:8000/*"] }, (tabs) => {
      const existing = tabs[0];
      if (existing?.id) {
        chrome.tabs.update(existing.id, { active: true });
        if (existing.windowId) chrome.windows.update(existing.windowId, { focused: true });
      } else {
        chrome.tabs.create({ url: LAUNCHER_URL });
      }
    });
  }
});

chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(connect);
connect();
