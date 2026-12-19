# VoicePoint • Hey Meo

Meo runs on Windows with Python, FastAPI, local Silero speech detection and ElevenLabs transcription, vanilla JavaScript and MediaPipe. Ollama supplies the local language model. The launcher shows the current agent and its results. Say “Hey Jarvis”, “Hey Jarvix” or “Hey Meo”, or type a command in the launcher. The camera stays off until enabled.

## Start

Use Python 3.13 and Chrome. Ollama is optional for direct commands and required for free-form planning and summaries. The default model is llama3.2:latest. If it isn't installed, run `ollama pull llama3.2`. Start Ollama and check `ollama list`. Set MEO_MODEL to another installed model with structured output support if needed.

From the project folder in PowerShell, create the environment once, install dependencies and run the server.

```powershell
python -m venv .venv-adk
.\.venv-adk\Scripts\python -m ensurepip --upgrade
if (!(Test-Path .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
.\.venv-adk\Scripts\python -m pip install -r requirements.txt
.\.venv-adk\Scripts\python -B main.py
```

Open http://127.0.0.1:8000 in **one Google Chrome tab**. Allow microphone access if Chrome asks. Keep the tab and server open. The intended Chrome window should be in front for keyboard and pointer actions. Keep both servers on loopback.

## Project layout

```text
frontend/
  index.html, style.css       Launcher and animation
  app.js                      Startup, feedback and server connections
  voice-agent.js              Wake phrases and spoken shortcuts
  gesture-agent.js            Camera and pointer events
backend/
  app.py, api/                FastAPI, HTTP and WebSocket routes
  config.py, schemas.py       Settings and message validation
  coordinator.py              Planning, confirmation and validation
  workflow.py                 Google ADK orchestration
  agents/                     Navigation, search, interaction and reading
  skills/                     Chrome, tabs, sites, keyboard and gestures
  services/                   Local Ollama integration
  models/                     MediaPipe hand model
tests/                        Unit and interactive Chrome tests
main.py                       Server entry point
.env.example                  Shareable defaults
.env                          Local overrides ignored by Git
```

Edit `.env` to change the server port, model, Ollama port, timeouts or log level. Process environment variables override the file. Restart Meo after changes. If you change `MEO_PORT`, use that port in the launcher URL. Only files under `frontend/` are served as static assets.

To add a browser operation, implement the reusable function in `backend/skills/` and give one agent in `backend/agents/` ownership of its action. Register new agents in `backend/agents/__init__.py`. Update command validation, the planner and confirmation rules as needed. Add a routing test in `tests/test_agents.py` and a spoken shortcut in `frontend/voice-agent.js` for offline use.

## Try parallel agents

Say “Hey Jarvis, workspace overview” to list tabs, extract visible text and identify clickable controls concurrently. Say “Hey Jarvix, list tabs and show controls” for just two branches. “Hey Meo, summarize this page and list tabs” adds local language reasoning. Results are grouped by action as they arrive. If a read fails, successful results stay visible and later actions stop.

Keep the target Chrome page in front when speaking. The launcher button scans the current window including the launcher itself when active. The typed command box accepts the same commands without a wake phrase. To use a different port for this session, run `$env:MEO_PORT=8010` before starting the server and open http://127.0.0.1:8010.

## Speak

Say **Hey Jarvis**, **Hey Jarvix**, **Hey Meo**, **Hello Meo** or **OK Meo**. Include the command or say it within eight seconds. If you see “Waiting for Hey Jarvis”, click **Speak command** and say “open YouTube” without the greeting. Jarvis also accepts “Jarvis, open YouTube” if Chrome misses the first word. For 12 seconds after a command, you can say a short follow-up like “new tab”, “close this tab”, “scroll down” or “enable gestures”. Each accepted command renews the window. Say “go to sleep” to end it. Use the wake phrase again for dictation, clicks, confirmations and free-form requests. Nearby speech can trigger shortcuts during follow-up.

- “Hey Meo, open YouTube.” Say a domain such as “example dot org” for a particular site.
- “Hello Meo, search YouTube for jazz lessons.” Site searches support YouTube, GitHub, Google and Wikipedia.
- “Jarvis, back to home page” goes back one step in the current tab. “Jarvis, forward page” moves forward one step. To click the website’s Home control, say “Jarvis, click Home”.
- With YouTube active, say “Jarvis, search for jazz lessons” to open YouTube results. Say “Jarvis, search Google for jazz lessons” to override it. Other pages default to Google.
- “OK Meo, switch to GitHub then show controls.” Say “Hey Meo, choose two” to select the second item. Use “list tabs” to see tab titles. Tab numbers include Meo.
- “Hey Meo, summarize this article.” The reader uses up to 20 visible text snippets from the active page. Results appear in the Meo tab. Spoken feedback uses available local English synthesis voices.
- “Hey Meo, new tab”, “close tab two”, “reopen tab”, “go back”, “scroll down”, “zoom in”, “press Enter”, “type hello world”, “click Search”, “move left 50 pixels”.
- Voice starts first. The camera stays off until you request gestures. Say “Hey Jarvis, start the gesture agent.” Point with the index finger, pinch or bend it to click. Raise two fingers and bend the middle one for right click. Move both vertically to scroll. Say “Hey Jarvis, stop the gesture agent” to release the camera.

Allow camera access in the launcher when prompted. **Ready** means the tracker is waiting for a hand. Hold the entire hand in frame with your index finger extended. **Tracking** means the pointer is active. Practice with the teal dot on the launcher, then switch to a regular Chrome tab to control the Windows pointer. Fold the ring and little fingers for clicks and scrolling.

**Hey Meo, stop** cancels remaining steps. An action already sent to Windows may finish. **Hey Meo, stop listening** or Escape in the launcher mutes the sensors. Reload the tab to resume after muting. Closing the launcher leaves Chrome's other tabs open.

## Orchestration

The voice module filters wake phrases and parses exact shortcuts. A task WebSocket sends a request to the FastAPI coordinator. For free-form requests, the local planner proposes up to five steps. The coordinator validates the whole plan and assigns steps to specialists. Google ADK runs a SequentialAgent with ParallelAgent groups for adjacent read-only steps, including consecutive reads separated by “then”. Tab changes, typing, clicks and other actions always run in order. Each task has its own in-memory session. No Gemini API key is needed. The navigation agent selects tabs and sites, search resolves provider queries, interaction matches controls against Chrome's accessibility tree, and the reader answers using visible excerpts. The language model cannot execute arbitrary code. Page text is isolated from the planner. Direct commands remain available if the LLM is offline.

Exact commands can execute immediately. Inferred typing, tab closure, Enter, inferred destinations or searches absent from the request, and model-selected controls require “Hey Meo, confirm” within 30 seconds. Say “Hey Meo, cancel” to decline. Review the target before confirming. Recognition and model errors are possible. Avoid sensitive dictation and transactions.

Set ELEVENLABS_API_KEY in .env for transcription. Chrome sends clips of up to 15 seconds to the local server. Silero filters non-speech locally. The server sends detected speech to ElevenLabs, including speech before the wake phrase. Nearby voices may also pass the filter. Press Esc to mute. The noise filter defaults to Strong. Choose Very strong in noisy rooms or Normal if quiet speech is missed. The portal uses browser speech synthesis for spoken replies. Camera frames go to local MediaPipe. Only requests needing language reasoning send text to the local Ollama endpoint. The agent doesn't capture screenshots. Content hidden behind custom canvas controls or missing accessibility labels may be unavailable.

## Verify

Run `.\.venv-adk\Scripts\python -B -m unittest discover -s tests -v` for unit tests.

Run `node tests/controls.test.mjs` with Node 22.20 or later to check the follow-up timer and finger gestures. Node is only used for testing.

To test the hand model and Windows pointer in the interactive suite, set `$env:MEO_HAND_SAMPLE` to the path of a JPEG of a pointing hand, such as [MediaPipe’s test image](https://storage.googleapis.com/mediapipe-assets/pointing_up.jpg). This test simulates the launcher’s hidden state and substitutes the photo for the camera frame.

For interactive tests, leave the keyboard and mouse idle. The tests use a temporary Chrome profile with simulated speech and camera events. Omit the model flag to skip local model reading.

```powershell
.\.venv-adk\Scripts\python -m pip install -r requirements-dev.txt
$env:MEO_CHROME_TEST='1'
$env:MEO_LLM_TEST='1'
.\.venv-adk\Scripts\python -B -m unittest discover -s tests -v
```

