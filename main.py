"""Start VoicePoint or expose main:app to Uvicorn."""
from backend.app import app
from backend.config import settings


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=settings.port,
        log_level=settings.log_level,
        ws_max_size=262144,
    )
