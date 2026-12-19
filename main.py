from fastapi import FastAPI, Response
from pathlib import Path
from fastapi.responses import FileResponse

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "the system is working fine the route /hh works!"}

@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "frontend" / "index.html")

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)
