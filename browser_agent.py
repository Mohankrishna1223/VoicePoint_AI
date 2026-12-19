import re
from pathlib import Path
from urllib.parse import quote_plus

from playwright.async_api import async_playwright, Error

SITES = {name: f"https://www.{domain}" for name, domain in {
    "google": "google.com", "youtube": "youtube.com", "wikipedia": "wikipedia.org",
    "github": "github.com", "reddit": "reddit.com",
    "maps": "google.com/maps", "bing": "bing.com"
}.items()}
SITES["gmail"] = "https://mail.google.com"

CURSOR = """([x,y,click]) => {
  let dot = document.getElementById('voicepoint-pointer')
  if (!dot) {
    dot = document.createElement('div')
    dot.id = 'voicepoint-pointer'
    dot.style.cssText = 'position:fixed;top:0;left:0;z-index:2147483647;pointer-events:none;border-radius:50%;width:17px;height:17px;border:3px solid white;box-shadow:0 0 0 5px #15bbaa66,0 2px 9px #0005;transition:transform 65ms linear'
    document.documentElement.append(dot)
  }
  dot.style.background = click ? '#ff9158' : '#009e93'
  dot.style.transform = 'translate('+x+'px,'+y+'px) translate(-50%,-50%)'
  clearTimeout(window.__vpTimer)
  window.__vpTimer = setTimeout(()=>dot.remove(),800)
}"""


def parse(raw):
    phrase = raw.strip().rstrip(".,!?").strip()
    key = phrase.lower()
    if key in {"click", "open this", "select", "click here"}:
        return "click", None
    if key in {"go back", "back", "forward", "go forward", "reload", "refresh",
               "scroll up", "scroll down", "scroll to top", "scroll to bottom",
               "new tab", "next tab", "previous tab", "press enter", "pause controls"}:
        return key.removeprefix("go "), None
    match = re.fullmatch(r"(search for|search|find|look up|open|type|click)\s+(.+)", phrase, re.I)
    if match:
        action, value = match[1].lower(), match[2].strip()
        if action == "open":
            site = SITES.get(value.lower().replace(" ", ""))
            if site:
                return "goto", site
        elif action == "type":
            return "type", raw.strip()[5:].strip()
        elif action == "click":
            return "label", value
        else:
            return "goto", "https://www.google.com/search?q=" + quote_plus(value)
    raise ValueError("Try “Open YouTube”, “Search for …” or “Scroll down”.")


class BrowserAgent:
    def __init__(self, headless=False):
        self.headless = headless
        self.driver = self.browser = self.page = self.xy = None

    async def start(self):
        self.driver = await async_playwright().start()
        for channel in ("chrome", "msedge"):
            try:
                self.browser = await self.driver.chromium.launch(
                    channel=channel, headless=self.headless, chromium_sandbox=True)
                break
            except Error:
                if channel == "msedge":
                    raise ValueError("Chrome or Edge could not start. Check your browser installation.")
        self.context = await self.browser.new_context(no_viewport=True)
        self.context.set_default_timeout(3500)
        self.context.on("page", self.select)
        await self.new_tab()

    def select(self, page):
        self.page = page
        self.xy = None

    async def sync_tab(self):
        pages = self.context.pages
        if self.page.is_closed():
            self.select(pages[-1])
        if len(pages) > 1 and await self.page.evaluate("document.hidden"):
            for page in pages:
                if page != self.page and await page.evaluate("!document.hidden"):
                    self.select(page)
                    break

    async def new_tab(self):
        page = await self.context.new_page()
        await page.route("https://voicepoint.invalid/", lambda route: route.fulfill(path=Path(__file__).with_name("start.html"), content_type="text/html"))
        await page.goto("https://voicepoint.invalid/")
        await page.bring_to_front()

    async def close(self):
        try:
            if self.browser:
                await self.browser.close()
        finally:
            if self.driver:
                await self.driver.stop()

    async def point(self, xy, click=False):
        page = self.page
        width, height = await page.evaluate("[innerWidth,innerHeight]")
        x, y = xy[0]*(width-1), xy[1]*(height-1)
        await page.mouse.move(x, y)
        await page.evaluate(CURSOR, [x, y, click])
        self.xy = xy
        if click:
            await page.mouse.click(x, y)
            self.xy = None

    async def execute(self, action, value=None):
        p = self.page
        if action == "goto":
            await p.goto(value, wait_until="commit", timeout=12000)
        elif action == "back":
            await p.go_back(wait_until="commit")
        elif action == "forward":
            await p.go_forward(wait_until="commit")
        elif action in ("refresh", "reload"):
            await p.reload(wait_until="commit")
        elif action in ("scroll up", "scroll down"):
            await p.mouse.wheel(0, 540 if action.endswith("down") else -540)
        elif action in ("scroll to top", "scroll to bottom"):
            await p.keyboard.press("Home" if action.endswith("top") else "End")
        elif action == "type":
            if not await p.evaluate("document.activeElement.matches('input,textarea,[contenteditable=true]')"):
                raise ValueError("Select a text field first.")
            await p.keyboard.insert_text(value)
        elif action == "press enter":
            await p.keyboard.press("Enter")
        elif action == "label":
            await p.get_by_text(value, exact=True).click()
        elif action == "click":
            if not self.xy:
                raise ValueError("Point at a target first.")
            await self.point(self.xy, True)
        elif action == "new tab":
            await self.new_tab()
        elif action in ("next tab", "previous tab"):
            pages = self.context.pages
            step = 1 if action == "next tab" else -1
            self.select(pages[(pages.index(p)+step) % len(pages)])
            await self.page.bring_to_front()
        else:
            raise ValueError("Unsupported action")
        self.xy = None
