"""VoicePoint local FastAPI server. Run with python -B main.py."""
import asyncio
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from browser_agent import perform

app = FastAPI()
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
frontend = Path(__file__).with_name("frontend")
app.mount("/frontend", StaticFiles(directory=frontend))
actions = asyncio.Lock()


@app.get("/")
def home():
    return FileResponse(frontend / "index.html", headers={
        "Cache-Control": "no-store", "X-Frame-Options": "DENY",
        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
        "connect-src 'self' ws://localhost:* ws://127.0.0.1:*; frame-ancestors 'none'",
    })


@app.get("/health")
def health():
    return {"status": "ok"}


def local(headers):
    return headers.get("origin") == "http://" + headers["host"]


class Command(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    value: str = Field(default="", max_length=500)


@app.post("/api/command")
async def execute(request: Request, command: Command):
    if not local(request.headers):
        raise HTTPException(403, "Use the local VoicePoint launcher.")
    if command.action in {"scroll up", "scroll down"} and command.value not in ("", "1", "2", "3", "4"):
        raise HTTPException(400, "Invalid scroll amount.")
    async with actions:
        try:
            await asyncio.to_thread(perform, command.action, command.value)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except Exception as exc:
            logging.exception("Chrome command failed")
            raise HTTPException(409, "Focus a Chrome tab and try again.") from exc
    return {"ok": True}


@app.websocket("/ws/gestures")
async def gestures(ws: WebSocket):
    if not local(ws.headers):
        await ws.close()
        return
    await ws.accept()
    tracker = None
    try:
        from gesture_tracker import OpenCVGestureTracker
        tracker = await asyncio.to_thread(OpenCVGestureTracker)
        while True:
            data = await ws.receive_bytes()
            if len(data) > 250000:
                await ws.close(code=1009)
                return
            await ws.send_json(await asyncio.to_thread(tracker.process, data))
    except WebSocketDisconnect:
        pass
    except Exception:
        logging.exception("Hand tracking failed")
        await ws.close(code=1011)
    finally:
        if tracker:
            await asyncio.to_thread(tracker.model.close)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000, ws_max_size=262144)
