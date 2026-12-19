import asyncio
import json
import urllib.request

from backend.config import settings

OLLAMA = f"http://127.0.0.1:{settings.ollama_port}/api/chat"


class Brain:
    """Local-only Ollama client with constrained JSON for planning and grounding."""

    def _chat(self, instructions, content, schema, image=None):
        model = settings.vision_model if image else settings.model
        data = {
            "model": model, "stream": False, "keep_alive": "15m",
            "messages": [{"role": "system", "content": instructions},
                         {"role": "user", "content": content}],
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 400},
        }
        if image:
            data["messages"][1]["images"] = [image]
        if schema:
            data["format"] = schema
        request = urllib.request.Request(OLLAMA, json.dumps(data).encode(),
                                         {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=settings.model_timeout) as response:
                text = json.load(response)["message"]["content"].strip()
            if not text:
                raise ValueError
            return json.loads(text) if schema else text
        except (OSError, KeyError, ValueError, TypeError) as exc:
            raise ValueError("Local model unavailable. Check Ollama and " + model +
                             ". Simple commands still work.") from exc

    async def ask(self, instructions, content, schema=None):
        return await asyncio.to_thread(self._chat, instructions, content, schema)

    async def see(self, instructions, content, image, schema=None):
        if not image or "cloud" in settings.vision_model.lower():
            raise ValueError("A screenshot and a locally installed vision model are required.")
        return await asyncio.to_thread(self._chat, instructions, content, schema, image)
