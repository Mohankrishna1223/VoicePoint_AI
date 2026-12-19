"""Opt in with MEO_CHROME_TEST=1 for a temporary interactive Chrome profile."""
import asyncio
import base64
from pathlib import Path
import os
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import uvicorn

from backend.api import routes
from backend.app import app
from backend.skills.chrome import perform
from backend.skills.tabs import chrome_windows


@unittest.skipUnless(os.getenv("MEO_CHROME_TEST") == "1", "Requires Chrome, Playwright and desktop focus")
class Integration(unittest.IsolatedAsyncioTestCase):
    async def test_launcher(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}"
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
            task = asyncio.create_task(server.serve(sockets=[sock]))
            try:
                while not server.started:
                    if task.done():
                        await task
                    await asyncio.sleep(.05)
                with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
                    await self.exercise_chrome(url, profile)
            finally:
                server.should_exit = True
                await task

    async def exercise_chrome(self, url, profile):
        from playwright.async_api import async_playwright, expect
        import uiautomation as auto
        async with async_playwright() as pw:
            browser = await pw.chromium.launch_persistent_context(profile, channel="chrome", headless=False, args=[
                "--force-renderer-accessibility", "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream"])
            try:
                ui = browser.pages[0]
                await ui.add_init_script("""window.SpeechRecognition=class {
                    start(){window.rec=this;window.starts=(window.starts||0)+1;this.onstart()} abort(){}
                };window.WebSocket=class extends WebSocket {
                    constructor(url){super(url);window.stream=this}
                }""")
                await ui.goto(url)
                await expect(ui.locator("#voiceState")).to_have_text("Listening")
                self.assertEqual(await ui.evaluate("window.starts"), 1)
                # A transient error may arrive without an end event.
                await ui.evaluate("rec.onerror({error:'network'})")
                await expect(ui.locator("#status")).to_contain_text("Hello Meo", timeout=5000)
                self.assertEqual(await ui.evaluate("window.starts"), 2)
                await ui.evaluate("document.title='MeoTestWindow'+Date.now()")
                title = await ui.title()
                await asyncio.sleep(.5)
                win, = [w for w in chrome_windows(auto) if title in w.Name]
                hwnd = win.NativeWindowHandle
                pointer_moved = asyncio.Event()
                loop = asyncio.get_running_loop()
                def isolated(action, value):
                    if action in ("chrome", "search"):
                        raise ValueError("External navigation disabled during tests.")
                    if action == "open":
                        # Verify domain parsing, then open a local endpoint in this test profile.
                        def launch_fixture(destination_url):
                            self.assertEqual(destination_url, "https://example.org/")
                            proc = subprocess.Popen([r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                                                     "--user-data-dir="+profile, url+"/health"])
                            proc.wait(timeout=8)
                        with patch("backend.skills.chrome.launch", launch_fixture):
                            return perform(action, value)
                    result = perform(action, value, only_window=hwnd)
                    if action == "point":
                        loop.call_soon_threadsafe(pointer_moved.set)
                    return result

                async def say(words):
                    await ui.evaluate("""words=>rec.onresult({resultIndex:0,results:[
                      {0:{transcript:words},isFinal:true}]})""", words)

                with patch.object(routes, "perform", side_effect=isolated) as handler:
                    await say("new tab")
                    await asyncio.sleep(.15)
                    handler.assert_not_called()
                    await expect(ui.locator("#heard")).to_have_text("")
                    async with browser.expect_page(timeout=10000) as opened:
                        await ui.evaluate("""rec.onresult({resultIndex:0,results:[{
                          length:2, 0:{transcript:'Hey male open example dot org'},
                          1:{transcript:'Hey Meo, open example dot org'},isFinal:true}]})""")
                    site=await opened.value
                    await expect(site).to_have_url(url+"/health")
                    await expect(ui.locator("#status")).to_contain_text("Sent to Chrome · open")
                    await ui.evaluate("rec.onend()")
                    await expect(ui.locator("#voiceState")).to_have_text("Listening")
                    await say("close this tab")
                    await expect(ui.locator("#status")).to_have_text("Sent to Chrome · close tab")
                    if not site.is_closed():
                        await site.wait_for_event("close",timeout=5000)
                    await say("Hello Meo")
                    await expect(ui.locator("#status")).to_have_text("Listening…")
                    await ui.bring_to_front()
                    win.SetActive()
                    for _ in range(30):
                        if auto.GetForegroundWindow()==hwnd:
                            break
                        await asyncio.sleep(.1)
                    self.assertEqual(auto.GetForegroundWindow(), hwnd)
                    async with ui.context.expect_page(timeout=6000) as new:
                        await say("new tab")
                        await asyncio.sleep(.8)
                        await expect(ui.locator("#status")).to_have_text("Sent to Chrome · new tab")
                    page = await new.value
                    await page.goto("about:blank")
                    await page.set_content("<title>MeoFixture</title><p>The train arrives at platform 12.</p><input aria-label='Message'>")
                    await page.bring_to_front()
                    await asyncio.sleep(.4)
                    await asyncio.to_thread(isolated, "switch", "one")
                    await asyncio.to_thread(isolated, "switch", "MeoFixture")
                    self.assertIn("MeoFixture", win.Name)
                    if sample := os.getenv("MEO_HAND_SAMPLE"):
                        # Playwright normally emulates focus on every page.
                        encoded = base64.b64encode(Path(sample).read_bytes()).decode()
                        # Substitute the image at the canvas input. Keep the socket,
                        # detector, finger interpretation and Windows pointer live.
                        await ui.evaluate("""async data=>{
                          const img=await createImageBitmap(new Blob([
                            Uint8Array.from(atob(data),c=>c.charCodeAt(0))
                          ],{type:'image/jpeg'}))
                          const proto=CanvasRenderingContext2D.prototype
                          const original=proto.drawImage
                          proto.drawImage=function(source,...args){original.call(this,img,...args)}
                          for(const [key,value] of Object.entries({
                            hidden:true,visibilityState:'hidden',hasFocus:()=>false
                          }))Object.defineProperty(document,key,{configurable:true,value})
                          window.restoreCanvas=()=>{
                            proto.drawImage=original
                            img.close()
                            for(const key of ['hidden','visibilityState','hasFocus'])delete document[key]
                          }
                        }""", encoded)
                        await say("Hey Meo start hand tracking")
                        await expect(ui.locator("#cameraState")).to_have_text("Tracking",timeout=18000)
                        await expect(ui.locator("#cursor")).to_be_visible()
                        await asyncio.wait_for(pointer_moved.wait(), 5)
                        await say("OK Meo disable gestures")
                        await expect(ui.locator("#cameraState")).to_have_text("Off")
                        await ui.evaluate("restoreCanvas()")
                    if os.getenv("MEO_LLM_TEST") == "1":
                        await say("Hey Meo, what does this page say about the train platform?")
                        await expect(ui.locator("#results")).to_contain_text("12", timeout=85000)
                    await say("Hey Meo show controls")
                    await expect(ui.locator("#results")).to_contain_text("Message")
                    await say("Hey Meo choose one")
                    await expect(ui.locator("#status")).to_have_text("Sent to Chrome · choose")
                    await asyncio.to_thread(isolated, "type", "hello")
                    await expect(page.locator("input")).to_have_value("hello")
                    await say("Hey Mayo, close tab two.")
                    if not page.is_closed():
                        await page.wait_for_event("close", timeout=3000)
                    self.assertEqual(len(ui.context.pages), 1)
                    await expect(ui.locator("#status")).to_have_text("Sent to Chrome · close")
                    await say("Hey Meo scroll down")
                    await expect(ui.locator("#status")).to_have_text("Sent to Chrome · scroll down")
                await say("Hey Meo enable gestures")
                await expect(ui.locator("#status")).to_have_text("Point with your index finger")
                await ui.evaluate("window.stream.close()")
                await expect(ui.locator("#status")).to_contain_text("reconnecting")
                await expect(ui.locator("#status")).to_have_text("Point with your index finger",timeout=10000)
                await say("Hey Meo disable gestures")
                self.assertEqual(await ui.locator("button,input").count(), 0)
                for _ in range(3):
                    await expect(ui.locator("#voiceState")).to_have_text("Listening")
                    await say("Hey Meo enable gestures")
                    await expect(ui.locator("#cameraState")).to_have_text("Ready",timeout=10000)
                    await say("Hey Meo disable gestures")
                    await expect(ui.locator("#cameraState")).to_have_text("Off")
                await say("Hey Meo stop listening")
                await expect(ui.locator("#voiceState")).to_have_text("Off")
            finally:
                await browser.close()


if __name__ == "__main__":
    unittest.main()
