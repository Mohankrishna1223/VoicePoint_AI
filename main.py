from fastapi import FastAPI, Response, WebSocket, WebSocketDisconnect
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import re

from fastapi import HTTPException
from pydantic import BaseModel
from gesture_tracker import OpenCVGestureTracker

app = FastAPI()
app.mount("/frontend", StaticFiles(directory=Path(__file__).parent / "frontend"), name="frontend")

@app.get("/health")
def health():
    return {"status": "the system is working fine the route /hh works!"}

@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "frontend" / "index.html")

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)

@app.websocket("/ws/gestures")
async def gestures_ws(websocket: WebSocket):
    await websocket.accept()
    tracker = OpenCVGestureTracker()
    try:
        await tracker.stream(websocket)
    except WebSocketDisconnect:
        pass
class CommandRequest(BaseModel):
    command: str
    result_id: str | None = None


@app.post("/api/command")
def handle_command(request: CommandRequest):
    command = request.command.strip()

    search_match = re.fullmatch(r"search\s+for\s+(.+)", command, re.IGNORECASE)
    if search_match:
        return {"action": "search", "query": search_match.group(1)}

    if command.casefold() == "open this":
        result_id = (request.result_id or "").strip()
        if not result_id:
            raise HTTPException(
                status_code=400,
                detail="Point at a search result first.",
            )

        return {"action": "open", "result_id": result_id}

    raise HTTPException(
        status_code=400,
        detail='Try "Search for electric vehicles" or "Open this".',
    )