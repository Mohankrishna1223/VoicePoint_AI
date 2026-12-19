import os
import unittest
from unittest.mock import Mock, patch

from backend.skills.search_pointer import _click, _kind


class PointerTests(unittest.TestCase):
    def test_excludes_unrelated_controls(self):
        node = Mock(ControlTypeName="ButtonControl", Name="Search with your voice",
                    IsOffscreen=False, IsEnabled=True)
        self.assertIsNone(_kind(node))
        node.Name = "Open search"
        self.assertEqual(_kind(node), "button")
        node.IsOffscreen = True
        self.assertIsNone(_kind(node))

    def test_target_changed(self):
        auto, node = Mock(), Mock()
        node.GetClickablePoint.return_value = (20, 40, True)
        node.GetRuntimeId.return_value = [1]
        auto.ControlFromPoint.return_value = None
        with patch("backend.skills.search_pointer._animate"), self.assertRaises(ValueError):
            _click(auto, node, Mock())
        auto.Click.assert_not_called()

    @unittest.skipUnless(os.getenv("MEO_POINTER_TEST") == "1", "Interactive Chrome")
    def test_real_search_field(self):
        from playwright.sync_api import sync_playwright, expect
        import uiautomation as auto
        from backend.skills.chrome import perform
        from backend.skills.tabs import chrome_windows
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=False,
                                         args=["--force-renderer-accessibility"])
            page = browser.new_page()
            for html in [
                '<button>Search</button><input type="search" aria-label="Search">',
                '<button onclick="box.hidden=false">Open search</button><input hidden id="box" aria-label="Search">',
                '<button>Search with your voice</button>',
            ]:
                page.set_content('<title>VoicePointPointerFixture</title>'+html)
                page.bring_to_front()
                page.wait_for_timeout(350)
                win, = [w for w in chrome_windows(auto) if "VoicePointPointerFixture" in w.Name]
                if "input" in html:
                    perform("search bar", only_window=win.NativeWindowHandle)
                    expect(page.locator("input")).to_be_focused()
                else:
                    with self.assertRaisesRegex(ValueError, "couldn't find"):
                        perform("search bar", only_window=win.NativeWindowHandle)
            page.set_content('<title>VoicePointPointerFixture</title><a href="#home">Home</a>')
            page.wait_for_timeout(350)
            perform("site home", only_window=win.NativeWindowHandle)
            page.wait_for_url("**#home", timeout=4000)
            self.assertEqual(len(page.context.pages), 1)
            browser.close()

    @unittest.skipUnless(os.getenv("MEO_POINTER_TEST") == "1", "Interactive Chrome")
    def test_history(self):
        from playwright.sync_api import sync_playwright
        import uiautomation as auto
        from backend.skills.chrome import perform
        from backend.skills.tabs import chrome_windows
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=False,
                                         args=["--force-renderer-accessibility"])
            page = browser.new_page()
            page.route("**/*", lambda route: route.fulfill(
                content_type="text/html", body="<title>VoicePointHistoryFixture</title>"))
            page.goto("http://localhost/first")
            page.goto("http://localhost/second")
            page.bring_to_front()
            page.wait_for_timeout(350)
            win, = [w for w in chrome_windows(auto) if "VoicePointHistoryFixture" in w.Name]
            perform("back", only_window=win.NativeWindowHandle)
            page.wait_for_url("**/first", timeout=4000)
            perform("forward", only_window=win.NativeWindowHandle)
            page.wait_for_url("**/second", timeout=4000)
            self.assertEqual(len(page.context.pages), 1)
            browser.close()
