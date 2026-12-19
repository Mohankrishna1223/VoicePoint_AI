# VoicePoint • Hey Meo

The four layers in tech_stack.xlsx are implemented in main.py, frontend/index.html, frontend/voice-agent.js and frontend/gesture-agent.js. The Python helpers handle Chrome input on Windows and MediaPipe hand landmarks. No desktop executable or separate dashboard is needed.

## Run on Windows

Use Python 3.13 and Google Chrome. In PowerShell, from this folder, create the virtual environment once if needed.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -B main.py
```

Keep the server running. Open http://127.0.0.1:8000 in Google Chrome. Keep that tab open, enable Voice and allow microphone access. The character toggles the controls. Escape on the launcher pauses both agents. Stopping the server leaves your Chrome tabs open.

## Voice

Say “Hey Meo, new tab” as a single phrase. Or say “Hey Meo” and follow it with one command within eight seconds. Say the wake phrase again for each command. To disable listening say “Hey Meo, stop listening”.

- **Open YouTube**, **open example dot org**, **search for train schedules**. A bare name defaults to .com unless it has a shortcut.
- **Switch to GitHub**, **switch to tab three**, **close tab two**, **new tab**, **next tab**, **reopen tab**. Tab numbers include the launcher. Use a unique title across Chrome windows.
- **Go back**, **reload**, **scroll down**, **zoom in**, **press Tab**, **press Enter**, **select all**, **copy**, **paste**, **type hello world**.
- **Click Search** targets a unique visible control with the accessible name Search. **Click**, **right click**, **double click**, **center mouse**, **move left 50 pixels** and **drag right** operate on the pointer.

Keep the intended Chrome window in front. Input runs immediately. Verify the destination before typing or submitting anything. Web Speech may send audio to the browser's recognition service. Avoid sensitive dictation.

## Gestures

Enable Gestures to grant camera access. Point with your index finger. Bend it briefly or pinch to click. Raise index and middle fingers together, then bend just the middle finger for a right click. Move both vertically to scroll. On the launcher, the virtual cursor selects controls and a middle tap toggles the controls. In another focused Chrome tab, gestures move the system pointer. Frames go to the local MediaPipe model and are not saved.

## Connection and tests

A wake timeout leaves Voice enabled. Speech restarts after silence or temporary network errors. Gestures retry interrupted streams up to six times. If the tab is discarded, permissions are revoked or the camera stops, return to the launcher and enable the affected control again. Do not run with --reload for regular use because editing Python files restarts that server. Keep FastAPI bound to loopback.

Run `.\.venv\Scripts\python -B test_app.py` for unit tests. The optional Chrome test needs Playwright installed in the environment and exclusive desktop focus. Set `$env:MEO_CHROME_TEST='1'` before running the test to include it. It uses a temporary Chrome profile and simulated speech and camera input.
