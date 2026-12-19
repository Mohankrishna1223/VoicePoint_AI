"""Optional legacy dashboard for the camera controller."""

import asyncio
import logging
import sys
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from playwright.async_api import Error
from starlette.middleware.trustedhost import TrustedHostMiddleware

from browser_agent import BrowserAgent, parse
from gesture_tracker import OpenCVGestureTracker

app = FastAPI()
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
frontend = Path(__file__).parent / "frontend"
app.mount("/frontend", StaticFiles(directory=frontend))


@app.get("/")
def home():
    return FileResponse(frontend / "index.html", headers={
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": "default-src 'self'; connect-src 'self' ws://localhost:* ws://127.0.0.1:*; frame-ancestors 'none'",
    })


@app.get("/health")
def health():
    return {"status": "ok"}


@app.websocket("/ws/session")
async def session(ws: WebSocket):
    if ws.headers.get("origin") != "http://" + ws.headers["host"]:
        await ws.close()
        return
    loop = asyncio.get_running_loop()
    if sys.platform == "win32" and isinstance(loop, asyncio.SelectorEventLoop):
        # Uvicorn's reload worker uses a selector loop without subprocess support.
        # Keep WebSocket I/O on its owner loop and run Playwright on a Proactor.
        async def receive():
            return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(ws.receive(), loop))

        async def send(message):
            await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(ws.send(message), loop))

        def worker():
            with asyncio.Runner(loop_factory=asyncio.ProactorEventLoop) as runner:
                runner.run(control(WebSocket(ws.scope, receive, send)))

        await asyncio.to_thread(worker)
    else:
        await control(ws)


async def control(ws: WebSocket):
    await ws.accept()
    agent = BrowserAgent()
    tracker = None
    try:
        await agent.start()
        await ws.send_json({"ready": True})
        while True:
            try:
                msg = await asyncio.wait_for(ws.receive(), timeout=2)
            except TimeoutError:
                if not agent.browser.is_connected() or not agent.context.pages:
                    break
                continue
            if msg["type"] == "websocket.disconnect":
                break
            if not agent.browser.is_connected() or not agent.context.pages:
                break
            frame = msg.get("bytes")
            reply = {}
            try:
                if frame is not None:
                    if len(frame) > 250000:
                        break
                    if tracker is None:
                        tracker = await asyncio.to_thread(OpenCVGestureTracker)
                    gesture = await asyncio.to_thread(tracker.process, frame)
                    reply["gesture"] = gesture
                    if gesture.get("xy"):
                        previous = agent.page
                        await agent.sync_tab()
                        if previous != agent.page:
                            tracker.state.reset()
                        else:
                            await agent.point(gesture["xy"], gesture["mode"] == "click")
                    else:
                        agent.xy = None
                        if gesture.get("dy"):
                            await agent.sync_tab()
                            await agent.page.mouse.wheel(0, gesture["dy"])
                elif msg["text"] == "/camera-off":
                    agent.xy = None
                    if tracker:
                        tracker.state.reset()
                    continue
                else:
                    command = msg["text"].strip()
                    if len(command) > 500:
                        raise ValueError("Command too long.")
                    action, value = parse(command)
                    if action == "pause controls":
                        reply["pause"] = True
                    else:
                        await agent.sync_tab()
                        await agent.execute(action, value)
                        if tracker:
                            tracker.state.reset()
                        reply["done"] = command
            except ValueError as exc:
                reply["error"] = str(exc)
            except Error:
                if not agent.browser.is_connected():
                    break
                if frame is None:
                    reply["error"] = "Couldn’t complete that action. Check the page or use a unique label."
            await ws.send_json(reply)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logging.exception("Session stopped")
        try:
            await ws.send_json({"fatal": str(exc) if isinstance(exc, ValueError) else "Session interrupted. Try reconnecting."})
        except (RuntimeError, WebSocketDisconnect):
            pass
    finally:
        if tracker:
            await asyncio.to_thread(tracker.model.close)
        await agent.close()
        if ws.client_state.name == "CONNECTED":
            await ws.close()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8010, ws_max_size=262144)
