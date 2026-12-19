"""FastAPI application and local-only HTTP policy."""
from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api.routes import router
from .config import FRONTEND

app = FastAPI(title="VoicePoint")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.include_router(router)
app.mount("/frontend", StaticFiles(directory=FRONTEND))


@app.get("/")
def home():
    return FileResponse(FRONTEND / "index.html", headers={
        "Cache-Control": "no-store", "X-Frame-Options": "DENY",
        "Content-Security-Policy": "default-src 'self'; style-src 'self'; "
        "connect-src 'self' ws://localhost:* ws://127.0.0.1:*; frame-ancestors 'none'",
    })


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)
