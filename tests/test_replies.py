"""Opt-in Chrome test against a local portal with no real mic or cloud calls."""
import os
import unittest


@unittest.skipUnless(os.getenv("MEO_REPLY_TEST") == "1", "Requires Chrome and a running portal")
class Replies(unittest.TestCase):
    def test_typed_and_spoken_reply(self):
        from playwright.sync_api import sync_playwright, expect

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=[
                "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
            page = browser.new_page()
            page.route("**/api/transcribe", lambda route: route.fulfill(json={"text": ""}))
            page.add_init_script("""
                window.eventsSeen=[]
                const play=speechSynthesis.speak.bind(speechSynthesis)
                speechSynthesis.speak=u=>{
                  for(const name of ['start','end','error'])
                    u.addEventListener(name,()=>eventsSeen.push(name))
                  play(u)
                }
            """)
            page.goto("http://127.0.0.1:8000/")
            expect(page.locator("#voiceState")).to_have_text("Listening", timeout=15000)
            page.locator("#prompt").fill("Hey Jarvis, how are you?")
            page.locator("#command button").click()
            expect(page.locator("#answer[data-typing]")).to_be_visible()
            expect(page.locator("body[data-speaking] #mouth")).to_be_visible()
            expect(page.locator("#heard")).to_have_text("“Hey Jarvis, how are you?”")
            expect(page.locator("#answer")).to_have_text(
                "I'm doing well, thanks for asking. How can I help?")
            expect(page.locator("#mouth")).to_be_hidden(timeout=15000)
            page.locator("#replay").click()
            expect(page.locator("#mouth")).to_be_visible()
            expect(page.locator("#mouth")).to_be_hidden(timeout=15000)
            self.assertEqual(page.evaluate("window.eventsSeen"), ["start", "end"] * 2)
            replies = []
            def windows_voice(route):
                replies.append(route.request.post_data_json["text"])
                route.fulfill(json={"ok": True})
            page.route("**/api/speak", windows_voice)
            page.evaluate("() => { speechSynthesis.speak = u => u.onerror({error:'not-allowed'}) }")
            page.locator("#talkBack").click()
            expect(page.locator("#talkBack")).to_have_attribute("aria-pressed","false")
            self.assertEqual(replies, [])
            page.locator("#prompt").fill("Jarvis, talk back to me")
            page.locator("#command button").click()
            expect(page.locator("#answer")).to_have_text("I'm here. I'll speak my replies out loud.")
            self.assertEqual(replies, ["I'm here. I'll speak my replies out loud."])
            browser.close()
