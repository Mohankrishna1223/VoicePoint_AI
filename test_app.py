"""Run with python -B test_app.py. Set MEO_CHROME_TEST=1 for the interactive Chrome test."""
import asyncio
import os
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import uvicorn

import main
from browser_agent import destination, match_tab, perform


class Controls(unittest.TestCase):
    def test_sites(self):
        self.assertEqual(destination("example dot co dot in"), "https://example.co.in/")
        self.assertEqual(destination("You Tube"), "https://youtube.com/")
        with self.assertRaises(ValueError):
            destination("javascript:alert(1)")

    def test_tabs(self):
        self.assertEqual(match_tab(["Docs", "GitHub"], "git hub"), 1)
        self.assertEqual(match_tab(["Docs", "GitHub"], "one"), 0)
        with self.assertRaises(ValueError):
            match_tab(["Mail A", "Mail B"], "mail")
        with self.assertRaises(ValueError):
            match_tab(["Docs"], "two")

    def test_origin(self):
        self.assertFalse(main.local({"host": "localhost:8000", "origin": "https://example.org"}))


@unittest.skipUnless(os.getenv("MEO_CHROME_TEST") == "1", "Requires Chrome, Playwright and desktop focus")
class Integration(unittest.IsolatedAsyncioTestCase):
    async def test_launcher(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}"
            server = uvicorn.Server(uvicorn.Config(main.app, log_level="warning"))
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
        from browser_agent import chrome_windows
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
                await ui.click("#voice")
                await ui.evaluate("rec.onerror({error:'network'});rec.onend()")
                await expect(ui.locator("#status")).to_have_text("Say “Hey Meo”", timeout=5000)
                self.assertEqual(await ui.evaluate("window.starts"), 2)
                await ui.evaluate("document.title='MeoTestWindow'+Date.now()")
                title = await ui.title()
                await asyncio.sleep(.5)
                win, = [w for w in chrome_windows(auto) if title in w.Name]
                hwnd = win.NativeWindowHandle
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
                        with patch("browser_agent.launch", launch_fixture):
                            return perform(action, value)
                    perform(action, value, only_window=hwnd)

                async def say(words):
                    await ui.evaluate("""words=>rec.onresult({resultIndex:0,results:[
                      {0:{transcript:words},isFinal:true}]})""", words)

                with patch.object(main, "perform", side_effect=isolated) as handler:
                    await say("new tab")
                    await asyncio.sleep(.15)
                    handler.assert_not_called()
                    await expect(ui.locator("#status")).to_contain_text("Wake phrase missed")
                    await expect(ui.locator("#heard")).to_contain_text("new tab")
                    async with browser.expect_page(timeout=10000) as opened:
                        await ui.evaluate("""rec.onresult({resultIndex:0,results:[{
                          length:2, 0:{transcript:'Hey male open example dot org'},
                          1:{transcript:'Hey Meo, open example dot org'},isFinal:true}]})""")
                    site=await opened.value
                    await expect(site).to_have_url(url+"/health")
                    await expect(ui.locator("#status")).to_contain_text("Sent to Chrome · open")
                    await say("Hey Meo close this tab")
                    await expect(ui.locator("#status")).to_have_text("Sent to Chrome · close tab")
                    if not site.is_closed():
                        await site.wait_for_event("close",timeout=5000)
                    await say("Hey Meo")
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
                    await page.set_content("<title>MeoFixture</title><input aria-label='Message'>")
                    await page.bring_to_front()
                    await asyncio.sleep(.4)
                    await asyncio.to_thread(isolated, "switch", "one")
                    await asyncio.to_thread(isolated, "switch", "MeoFixture")
                    self.assertIn("MeoFixture", win.Name)
                    await asyncio.to_thread(isolated, "label", "Message")
                    await asyncio.to_thread(isolated, "type", "hello")
                    await expect(page.locator("input")).to_have_value("hello")
                    await say("Hey Mayo, close tab two.")
                    if not page.is_closed():
                        await page.wait_for_event("close", timeout=3000)
                    self.assertEqual(len(ui.context.pages), 1)
                    await ui.click("#once")
                    await say("scroll down")
                    await expect(ui.locator("#status")).to_have_text("Sent to Chrome · scroll down")
                await ui.click("#camera")
                await expect(ui.locator("#status")).to_have_text("Point with your index finger")
                await ui.evaluate("window.stream.close()")
                await expect(ui.locator("#status")).to_contain_text("reconnecting")
                await expect(ui.locator("#status")).to_have_text("Point with your index finger",timeout=10000)
                await ui.click("#camera")
            finally:
                await browser.close()


if __name__ == "__main__":
    unittest.main()
