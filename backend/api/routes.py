"""Only requests from the local launcher may access Chrome or the camera."""
import asyncio
import logging
from threading import Event
from pydantic import BaseModel, Field
from contextlib import suppress

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect

from backend.config import settings
from backend.coordinator import Coordinator
from backend.schemas import Command, Task
from backend.skills.chrome import perform
from backend.services.speech import transcribe
from backend.workflow import reset_session

router = APIRouter()
actions = asyncio.Lock()
session = asyncio.Lock()
_island_state = {"awake": False, "busy": False, "speaking": False, "label": "Jarvis"}
_status_clients: set[WebSocket] = set()


def local(headers):
    return headers.get("origin") == "http://" + headers["host"]


def _is_extension_origin(headers):
    origin = headers.get("origin", "")
    host = headers.get("host", "").split(":")[0]
    return host in {"127.0.0.1", "localhost"} and origin.startswith("chrome-extension://")


async def _broadcast_island_state():
    stale = []
    for client in list(_status_clients):
        try:
            await client.send_json(_island_state)
        except Exception:
            stale.append(client)
    for client in stale:
        _status_clients.discard(client)


@router.websocket("/ws/status")
async def status_socket(ws: WebSocket):
    is_launcher = local(ws.headers)
    if not is_launcher and not _is_extension_origin(ws.headers):
        await ws.close()
        return
    await ws.accept()
    _status_clients.add(ws)
    try:
        await ws.send_json(_island_state)
        while True:
            data = await ws.receive_json()
            if not is_launcher or not isinstance(data, dict):
                continue
            label = str(data.get("label", "Jarvis"))[:32].strip() or "Jarvis"
            _island_state.update({
                "awake": bool(data.get("awake")),
                "busy": bool(data.get("busy")),
                "speaking": bool(data.get("speaking")),
                "label": label,
            })
            await _broadcast_island_state()
    except (WebSocketDisconnect, ValueError, RuntimeError):
        pass
    finally:
        _status_clients.discard(ws)
        if is_launcher:
            _island_state.update({"awake": False, "busy": False, "speaking": False, "label": "Jarvis"})
            await _broadcast_island_state()


class SpokenReply(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def _windows_voice(text, cancelled):
    import comtypes
    from comtypes.client import CreateObject
    comtypes.CoInitialize()
    try:
        voice = CreateObject("SAPI.SpVoice", dynamic=True)
        try:
            voice.Speak(text, 17)  # asynchronous, plain text only
            while not voice.WaitUntilDone(80):
                if cancelled.is_set():
                    voice.Speak("", 19)  # purge queued speech
                    break
        finally:
            del voice
    finally:
        comtypes.CoUninitialize()


@router.post("/api/speak")
async def speak(request: Request, reply: SpokenReply):
    if not local(request.headers):
        raise HTTPException(403, "Use the local VoicePoint launcher.")
    cancelled = Event()
    job = asyncio.create_task(asyncio.to_thread(_windows_voice, reply.text, cancelled))
    try:
        while not job.done():
            await asyncio.wait([job], timeout=.15)
            if await request.is_disconnected():
                cancelled.set()
        await job
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(503, "Windows voice unavailable.") from exc
    finally:
        cancelled.set()


@router.post("/api/transcribe")
async def speech(request: Request):
    if not local(request.headers):
        raise HTTPException(403, "Use the local VoicePoint launcher.")
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Expected 16 kHz PCM.")
    audio = bytearray()
    async for chunk in request.stream():
        if len(audio) + len(chunk) > 16000 * 2 * 16:
            raise HTTPException(413, "Speech clip too long.")
        audio.extend(chunk)
    if len(audio) % 2:
        raise HTTPException(400, "Incomplete PCM sample.")
    try:
        return {"text": await asyncio.to_thread(transcribe, audio)}
    except Exception as exc:
        logging.exception("ElevenLabs transcription failed")
        raise HTTPException(503, "ElevenLabs STT unavailable. Check eleven_labs_api_key in .env.") from exc


@router.post("/api/command")
async def execute(request: Request, command: Command):
    if not local(request.headers):
        raise HTTPException(403, "Use the local VoicePoint launcher.")
    if command.action in {"scroll up", "scroll down"} and command.value not in ("", "1", "2", "3", "4"):
        raise HTTPException(400, "Invalid scroll amount.")
    if actions.locked() or session.locked():
        raise HTTPException(409, "Chrome is busy. Wait for the current action to finish.")
    async with actions:
        try:
            result = await asyncio.to_thread(perform, command.action, command.value)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except Exception as exc:
            logging.exception("Chrome command failed")
            raise HTTPException(409, "Focus a Chrome tab and try again.") from exc
    return {"ok": True, "items": result if isinstance(result, list) else []}


@router.websocket("/ws/task")
async def task_socket(ws: WebSocket):
    if not local(ws.headers):
        await ws.close()
        return
    await ws.accept()
    if session.locked():
        await ws.send_json({"error": "Another Meo task is still running."})
        await ws.close()
        return

    confirmation = asyncio.Event()
    waiting = False

    async def report(agent, message):
        await ws.send_json({"agent": agent, "progress": message})

    async def confirm(message):
        nonlocal waiting
        confirmation.clear()
        waiting = True
        try:
            await ws.send_json({"confirm": message, "timeout": settings.confirm_timeout})
            await asyncio.wait_for(confirmation.wait(), settings.confirm_timeout)
        except TimeoutError as exc:
            raise ValueError("Confirmation timed out. Task stopped.") from exc
        finally:
            waiting = False

    async def control(action, value):
        # The session owns the input lock. ADK only overlaps independent reads.
        work = asyncio.create_task(asyncio.to_thread(perform, action, value))
        try:
            return await asyncio.shield(work)
        except asyncio.CancelledError:
            with suppress(Exception):
                await work
            raise

    async def execute_plan(request):
        coordinator = Coordinator(request, control, report, confirm)
        async for event in coordinator.run():
            await ws.send_json(event)
        await ws.send_json({"done": True})

    async def receive():
        while True:
            message = await ws.receive_text()
            if message == "stop":
                reset_session()
                return
            if waiting and message == "confirm":
                confirmation.set()

    pending = []
    try:
        request = Task.model_validate(await asyncio.wait_for(ws.receive_json(), 10))
        if session.locked():
            raise ValueError("Another Meo task is still running.")
        async with session, actions:
            pending = [asyncio.create_task(execute_plan(request)), asyncio.create_task(receive())]
            try:
                done, _ = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
            finally:
                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)
    except WebSocketDisconnect:
        return
    except Exception as exc:
        if not isinstance(exc, ValueError):
            logging.exception("Meo task failed")
        message = str(exc) if type(exc) is ValueError else "Task stopped. Check the active Chrome page."
        with suppress(WebSocketDisconnect, RuntimeError):
            await ws.send_json({"error": message})
    finally:
        with suppress(WebSocketDisconnect, RuntimeError):
            await ws.close()


@router.websocket("/ws/gestures")
async def gestures(ws: WebSocket):
    if not local(ws.headers):
        await ws.close()
        return
    await ws.accept()
    tracker = None
    try:
        from backend.skills.gestures import OpenCVGestureTracker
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
