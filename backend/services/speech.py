"""ElevenLabs Speech-to-Text (Scribe) transcription on mono 16 kHz signed PCM."""
import io
import os
import re
import wave

from dotenv import dotenv_values
import httpx
import numpy as np

from backend.config import ROOT

ELEVENLABS_STT_URL = "https://api.elevenlabs.io/v1/speech-to-text"
NOISE_TAG_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*")


def _elevenlabs_api_key() -> str:
    env_values = dotenv_values(ROOT / ".env", interpolate=False, encoding="utf-8-sig")
    for name in ("ELEVENLABS_API_KEY", "eleven_labs_api_key", "ELEVEN_LABS_API_KEY"):
        value = os.environ.get(name) or env_values.get(name)
        if value and value.strip():
            return value.strip()
    raise RuntimeError("Missing eleven_labs_api_key in .env.")


def _speech_only(audio: bytes | bytearray) -> bytes:
    """Reject non-speech locally and trim noise outside speech regions."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    pcm = np.frombuffer(audio, dtype="<i2")
    if pcm.size < 3200:
        return b""
    samples = pcm.astype(np.float32) / 32768
    regions = get_speech_timestamps(samples, VadOptions(
        threshold=0.82, neg_threshold=0.55, min_speech_duration_ms=192,
        min_silence_duration_ms=350, speech_pad_ms=160,
    ))
    return b"".join(pcm[r["start"]:r["end"]].tobytes() for r in regions)


def _clean_transcript(text: str) -> str:
    cleaned = NOISE_TAG_RE.sub(" ", text)
    return re.sub(r"\s+", " ", cleaned).strip()


def _pcm_to_wav(audio: bytes | bytearray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(bytes(audio))
    return buf.getvalue()


def transcribe(audio) -> str:
    if not audio:  # Warm up before the microphone starts.
        return ""
    audio = _speech_only(audio)
    if not audio:
        return ""
    api_key = _elevenlabs_api_key()
    wav_bytes = _pcm_to_wav(audio)
    response = httpx.post(
        ELEVENLABS_STT_URL,
        headers={"xi-api-key": api_key},
        data={"model_id": "scribe_v1", "language_code": "en", "tag_audio_events": "false"},
        files={"file": ("speech.wav", wav_bytes, "audio/wav")},
        timeout=30.0,
    )
    response.raise_for_status()
    return _clean_transcript(response.json().get("text", ""))
