import unittest
import numpy as np
from unittest.mock import patch

from fastapi import HTTPException, Request

from backend.api.routes import speech
from backend.services.speech import transcribe


def clip(data, origin=b"http://localhost"):
    async def receive():
        return {"type": "http.request", "body": data}
    return Request({"type": "http", "headers": [
        (b"host", b"localhost"), (b"origin", origin),
        (b"content-type", b"application/octet-stream"),
    ]}, receive)


class SpeechTests(unittest.IsolatedAsyncioTestCase):
    def test_loud_noise_never_reaches_transcription_provider(self):
        t = np.arange(32000) / 16000
        noise = np.random.default_rng(24).normal(0, 2200, len(t))
        fan = 6000 * np.sin(2 * np.pi * 100 * t)
        taps = np.zeros_like(t)
        taps[::3200] = 30000
        with patch("backend.services.speech.httpx.post") as post:
            for samples in (noise, fan, noise + fan, taps):
                self.assertEqual(transcribe(samples.astype("<i2").tobytes()), "")
            post.assert_not_called()

    async def test_local_pcm(self):
        with patch("backend.api.routes.transcribe", return_value="Hey Jarvis") as decode:
            self.assertEqual(await speech(clip(bytes(32000))), {"text": "Hey Jarvis"})
            decode.assert_called_once_with(bytes(32000))

    async def test_rejected_before_inference(self):
        for request, code in [(clip(b"", b"https://example.org"), 403),
                              (clip(bytes(1)), 400), (clip(bytes(512002)), 413)]:
            with self.assertRaises(HTTPException) as error:
                await speech(request)
            self.assertEqual(error.exception.status_code, code)
