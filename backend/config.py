"""Resolve application resources and validate local settings once at startup."""
import os
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
HAND_MODEL = ROOT / "backend" / "models" / "hand_landmarker.task"


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)
    port: int = Field(default=8000, ge=1, le=65535)
    model: str = Field(default="llama3.2:latest", min_length=1, max_length=128, pattern=r"^\S+$")
    vision_model: str = Field(default="gemma3:4b", pattern=r"^[\w./:-]+$")
    ollama_port: int = Field(default=11434, ge=1, le=65535)
    model_timeout: int = Field(default=75, ge=1, le=85)
    confirm_timeout: int = Field(default=30, ge=1, le=85)
    log_level: Literal["debug", "info", "warning", "error", "critical"] = "info"

    @classmethod
    def load(cls, path: Path = ROOT / ".env") -> "Settings":
        file_values = dotenv_values(path, interpolate=False, encoding="utf-8-sig")
        values = {}
        for field in cls.model_fields:
            key = "MEO_" + field.upper()
            if key in os.environ or key in file_values:
                values[field] = os.environ.get(key, file_values.get(key))
        return cls.model_validate(values)


settings = Settings.load()
