import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

from backend.coordinator import Coordinator
from backend.schemas import Task, Step
from backend.services.ollama import Brain


class VisionTests(unittest.IsolatedAsyncioTestCase):
    @patch("backend.agents.context.capture_page", return_value="jpeg-data")
    @patch("backend.services.ollama.urllib.request.urlopen")
    async def test_image_and_query_in_one_message(self, send, capture):
        response = {"steps": [{"action": "answer", "value": "The button is blue."}]}
        send.return_value.__enter__.return_value.read.return_value = json.dumps(
            {"message": {"content": json.dumps(response)}}).encode()
        control = AsyncMock()
        task = Task(text="What color is this button?", vision=True,
                    steps=[Step(action="new tab")])
        events = [e async for e in Coordinator(task, control, AsyncMock(), AsyncMock()).run()]
        body = json.loads(send.call_args.args[0].data)
        user = body["messages"][1]
        self.assertEqual(user["images"], ["jpeg-data"])
        self.assertEqual(json.loads(user["content"])["user_query"], task.text)
        self.assertEqual(events[0]["items"], ["The button is blue."])
        control.assert_not_called()

    @patch("backend.agents.context.capture_page", side_effect=ValueError("No page"))
    async def test_missing_page_stops_before_planning(self, capture):
        control, brain = AsyncMock(), AsyncMock()
        agent = Coordinator(Task(text="What is on screen?"), control, AsyncMock(), AsyncMock(), brain)
        with self.assertRaisesRegex(ValueError, "No page"):
            async for _ in agent.run():
                pass
        brain.see.assert_not_called()
        control.assert_not_called()

    @unittest.skipUnless(os.getenv("MEO_VISION_TEST") == "1", "Requires Chrome and Ollama")
    async def test_local_chrome_image(self):
        from playwright.async_api import async_playwright
        from backend.skills.tabs import chrome_windows
        from backend.skills.viewport import capture_page
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(channel="chrome", headless=False,
                                               args=["--force-renderer-accessibility"])
            page = await browser.new_page()
            await page.set_content('<title>VoicePointVisionFixture</title>'
                                   '<button style="background:blue;color:white;font-size:86px;'
                                   'padding:50px;margin:100px">ORCHID</button>')
            await page.wait_for_timeout(600)
            def fixture(auto):
                return [w for w in chrome_windows(auto) if "VoicePointVisionFixture" in w.Name]
            with patch("backend.skills.viewport.chrome_windows", fixture):
                image = await asyncio.to_thread(capture_page)
            await browser.close()
        with patch("backend.agents.context.capture_page", return_value=image):
            agent = Coordinator(Task(text="What word is on the blue button?", vision=True),
                                AsyncMock(), AsyncMock(), AsyncMock(), Brain())
            events = [e async for e in agent.run()]
            self.assertIn("orchid", events[0]["items"][0].lower())
