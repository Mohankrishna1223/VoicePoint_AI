import asyncio
import socket
import unittest
from unittest.mock import patch

import uvicorn
from playwright.async_api import async_playwright, expect

import dashboard as main
from browser_agent import BrowserAgent, parse
from gesture_tracker import GestureState


class Controls(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(parse("Search for a & b."), ("goto", "https://www.google.com/search?q=a+%26+b"))
        self.assertEqual(parse("open this"), ("click", None))
        with self.assertRaises(ValueError):
            parse("open javascript:alert(1)")

    def test_pinch(self):
        points = [[.5,.8] for _ in range(21)]
        points[9] = [.5,.5]
        points[8] = [.5,.3]
        state = GestureState()
        self.assertEqual(state.update(points, 1)["mode"], "point")
        points[4] = points[8]
        self.assertEqual(state.update(points, 1.05)["mode"], "hold")
        self.assertEqual(state.update(points, 1.15)["mode"], "click")
        self.assertNotEqual(state.update(points, 1.25)["mode"], "click")
        state.update([],1.3)
        self.assertEqual(state.update(points, 1.4)["mode"], "rest")
        points[4] = [.1,.4]
        points[12] = [.6,.25]
        self.assertEqual(state.update(points, 1.5)["dy"], 0)
        points[9] = [.5,.6]
        self.assertGreater(state.update(points, 1.6)["dy"], 0)


class Integration(unittest.IsolatedAsyncioTestCase):
    async def test_dashboard(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}"
            server = uvicorn.Server(uvicorn.Config(main.app, log_level="warning"))
            task = asyncio.create_task(server.serve(sockets=[sock]))
            agent = BrowserAgent(headless=True)
            try:
                while not server.started:
                    if task.done():
                        await task
                    await asyncio.sleep(.05)
                with patch.object(main, "BrowserAgent", return_value=agent):
                    async with async_playwright() as pw:
                        browser = await pw.chromium.launch(channel="chrome", args=[
                            "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
                        ui = await browser.new_page(viewport={"width":1280,"height":940})
                        errors = []
                        ui.on("pageerror", lambda error: errors.append(str(error)))
                        await ui.add_init_script("""window.SpeechRecognition = class {
                          start(){window.rec=this;this.onstart()} abort(){}
                        }""")
                        await ui.goto(url)
                        await expect(ui.locator("#status b")).to_have_text("Server ready")
                        await ui.click("#connect")
                        await expect(ui.locator("#status b")).to_have_text("Connected",timeout=15000)
                        await ui.click("#hand")
                        await expect(ui.locator("#handState")).to_have_text("Show your hand",timeout=15000)
                        await ui.click("#hand")
                        await ui.click("#voice")
                        await ui.evaluate("""rec.onresult({resultIndex:0,results:[
                          {0:{transcript:'New tab'},isFinal:true}]})""")
                        await expect(ui.locator("#feedback")).to_have_text("Executed · New tab")
                        self.assertEqual(len(agent.context.pages), 2)
                        page = agent.page
                        await page.evaluate("document.body.style.height='3000px'")
                        await ui.get_by_text("Scroll down",exact=False).first.click()
                        await page.wait_for_function("scrollY > 0", timeout=4000)
                        await page.evaluate("scrollTo(0,0)")
                        box = await page.locator("input").bounding_box()
                        w,h = await page.evaluate("[innerWidth,innerHeight]")
                        await agent.point([(box["x"]+20)/w,(box["y"]+15)/h])
                        for command in ["Open this","Type hello"]:
                            await ui.fill("input", command)
                            await ui.press("input","Enter")
                            await expect(ui.locator("#feedback")).to_have_text("Executed · "+command)
                        await expect(page.locator("input")).to_have_value("hello")
                        await ui.set_viewport_size({"width":375,"height":800})
                        self.assertTrue(await ui.evaluate("document.body.scrollWidth<=innerWidth"))
                        self.assertEqual(errors, [])
                        await ui.fill("input", "Previous tab")
                        await ui.press("input", "Enter")
                        await expect(ui.locator("#feedback")).to_have_text("Executed · Previous tab")
                        self.assertIsNot(agent.page, page)
                        await agent.browser.close()
                        await expect(ui.locator("#status b")).to_have_text("Server ready", timeout=10000)
                        await ui.click("#connect")
                        await expect(ui.locator("#status b")).to_have_text("Connected", timeout=15000)
                        await browser.close()
            finally:
                server.should_exit = True
                await task


if __name__ == "__main__":
    unittest.main()
