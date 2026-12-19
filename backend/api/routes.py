"""Only requests from the local launcher may access Chrome or the camera."""
import asyncio
import logging
from contextlib import suppress

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect

from backend.config import settings
from backend.coordinator import Coordinator
from backend.schemas import Command, Task
from backend.skills.chrome import perform

router = APIRouter()
actions = asyncio.Lock()
session = asyncio.Lock()


def local(headers):
    return headers.get("origin") == "http://" + headers["host"]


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
            await ws.send_json({"confirm": message})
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
