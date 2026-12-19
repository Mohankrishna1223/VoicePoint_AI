"""Windows adapter for the Chrome window in front. Never execute user-supplied key sequences."""
import ctypes
import ctypes.wintypes
import os
import re
import subprocess
import time
import json
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

from .keyboard import KEYS
from .sites import SEARCH_URLS, destination
from .tabs import NUMBERS, chrome_windows, match_tab, tab_items


def launch(url):
    for folder in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        path = Path(os.environ.get(folder, "")) / "Google/Chrome/Application/chrome.exe"
        if path.is_absolute() and path.is_file():
            subprocess.Popen([str(path), url])
            return
    raise ValueError("Chrome installation not found.")


# A new Chrome process can return before the new tab exposes its document.
_youtube_launch_until = 0.0


def _window_address(win):
    # Read the loaded page, never a link in the page or a background tab title.
    doc = win.DocumentControl(Compare=lambda node, depth: not node.IsOffscreen
                              and node.BoundingRectangle.width() > 0)
    if doc.Exists(.25):
        pattern = doc.GetValuePattern()
        if pattern and pattern.Value:
            return pattern.Value
    bar = win.EditControl(AutomationId="view_1012")
    if bar.Exists(.25) and not bar.HasKeyboardFocus:
        return bar.GetValuePattern().Value
    return ""


def _active_address(auto, only_window=None):
    windows = chrome_windows(auto)
    foreground = auto.GetForegroundWindow()
    windows.sort(key=lambda w: w.NativeWindowHandle != foreground)
    for win in windows:
        if only_window is not None and win.NativeWindowHandle != only_window:
            continue
        # A separate launcher window is not the user's search destination.
        if "Meo • VoicePoint" in win.Name:
            continue
        return _window_address(win)
    return ""


def _search_provider(only_window=None):
    import uiautomation as auto
    from comtypes import COMError

    try:
        with auto.UIAutomationInitializerInThread():
            address = _active_address(auto, only_window).strip()
        url = urlsplit(address if "://" in address else "//" + address)
        host = (url.hostname or "").rstrip(".")
    except (COMError, OSError, LookupError, ValueError, AttributeError):
        host = ""
    if host == "youtube.com" or host.endswith(".youtube.com") or host == "youtu.be":
        return "youtube"
    if host in {"", "localhost", "127.0.0.1"} and time.monotonic() < _youtube_launch_until:
        return "youtube"
    return "google"


def perform(command, value="", *, only_window=None):
    global _youtube_launch_until
    if command in {"new tab", "switch", "next tab", "previous tab", "close tab",
                   "close", "close all tabs", "new window", "back", "forward", "reopen tab"}:
        _youtube_launch_until = 0
    if command == "open":
        url = destination(value)
        launch(url)
        _youtube_launch_until = time.monotonic() + 8 if urlsplit(url).hostname in {
            "youtube.com", "www.youtube.com", "m.youtube.com"
        } else 0
        return
    if command == "search" or command.startswith("search:"):
        provider = command.partition(":")[2] or _search_provider(only_window)
        if provider not in SEARCH_URLS:
            raise ValueError("Unknown search provider.")
        _youtube_launch_until = 0
        return launch(SEARCH_URLS[provider] + quote_plus(value))
    if command == "chrome":
        return launch("chrome://newtab/")
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        windows = chrome_windows(auto)
        if only_window is not None:
            windows = [w for w in windows if w.NativeWindowHandle == only_window]
        if not windows:
            if command == "new tab" and only_window is None:
                return launch("chrome://newtab/")
            raise ValueError("Open Google Chrome first.")
        foreground = auto.GetForegroundWindow()
        windows.sort(key=lambda w: w.NativeWindowHandle != foreground)
        if command in {"search bar", "site home", "back", "forward"}:
            windows = [w for w in windows if "Meo • VoicePoint" not in w.Name]
            if not windows:
                raise ValueError("Switch to the webpage you want to control first.")
            if windows[0].NativeWindowHandle != foreground:
                if not windows[0].SetActive():
                    windows[0].SetFocus()
                for _ in range(10):
                    if auto.GetForegroundWindow() == windows[0].NativeWindowHandle:
                        break
                    time.sleep(.05)
        win = windows[0]

        def guard():
            if auto.GetForegroundWindow() != win.NativeWindowHandle:
                raise ValueError("Focus Chrome and try again.")

        if command == "new tab" and foreground != win.NativeWindowHandle and only_window is None:
            return launch("about:blank")
        if command == "list tabs":
            return [t.Name for t in tab_items(win)]
        if command == "page context":
            url = ""
            try:
                bar = win.EditControl(Name="Address and search bar")
                if bar.Exists(0.3):
                    url = bar.GetValuePattern().Value or ""
            except Exception:
                pass
            tabs = [t.Name for t in tab_items(win)]
            return [{
                "title": win.Name or "",
                "url": url,
                "tabs": tabs,
                "is_launcher": "Meo • VoicePoint" in (win.Name or ""),
            }]
        if command == "page html":
            from html import escape
            url = ""
            try:
                bar = win.EditControl(Name="Address and search bar")
                if bar.Exists(0.3):
                    url = bar.GetValuePattern().Value or ""
            except Exception:
                pass
            title = win.Name.casefold()
            doc = win.DocumentControl(Compare=lambda node, depth: not node.IsOffscreen and
                                      node.BoundingRectangle.width() > 0 and bool(node.Name) and node.Name.casefold() in title)
            if not doc.Exists(1.5):
                return [f'<page title="{escape(win.Name or "")}" url="{escape(url)}"></page>']
            tag_map = {
                "ButtonControl": "button",
                "HyperlinkControl": "a",
                "EditControl": "input",
                "CheckBoxControl": "input type=\"checkbox\"",
                "RadioButtonControl": "input type=\"radio\"",
                "ComboBoxControl": "select",
                "TextControl": "p",
            }
            lines = [f'<page title="{escape(win.Name or "")}" url="{escape(url)}">']
            started = time.monotonic()
            total_len = len(lines[0])
            for node, _ in auto.WalkControl(doc):
                if time.monotonic() - started > 3 or total_len >= 3800:
                    break
                kind = node.ControlTypeName
                if kind not in tag_map or node.IsOffscreen or not node.Name:
                    continue
                text = escape(node.Name[:120].strip())
                if not text:
                    continue
                tag = tag_map[kind]
                close_tag = tag.split()[0]
                line = f"  <{tag}>{text}</{close_tag}>"
                lines.append(line)
                total_len += len(line) + 1
            lines.append("</page>")
            return ["\n".join(lines)]
        if command == "close all tabs":
            closed = 0
            for _ in range(50):
                targets = [t for t in tab_items(win) if "Meo • VoicePoint" not in t.Name]
                if not targets:
                    break
                tab = targets[-1]
                buttons = [c for c in tab.GetChildren() if c.ControlTypeName == "ButtonControl"
                           and (c.Name.casefold() in ("close", "close tab") or c.Name.casefold().startswith("close "))]
                if len(buttons) == 1:
                    buttons[0].GetInvokePattern().Invoke()
                else:
                    tab.GetSelectionItemPattern().Select()
                    time.sleep(.05)
                    win.SetActive()
                    guard()
                    auto.SendKeys(KEYS["close tab"], waitTime=0.05)
                closed += 1
                time.sleep(.08)
            return [f"Closed {closed} tab{'s' if closed != 1 else ''} (kept Meo • VoicePoint open)."]
        target_name = None
        if command in {"switch", "close"}:
            numbered = value.isdecimal() or value in NUMBERS + ["first", "last"]
            tabs = [(w, t) for w in (windows[:1] if numbered else windows) for t in tab_items(w)]
            win, tab = tabs[match_tab([t.Name for w, t in tabs], value)]
            if command == "close" and "Meo • VoicePoint" in tab.Name:
                raise ValueError("Keep the launcher open. Say the name of another tab.")
            win.SetActive()
            for _ in range(10):
                if auto.GetForegroundWindow() == win.NativeWindowHandle:
                    break
                time.sleep(.05)
            guard()
            target_name = tab.Name
            tab.GetSelectionItemPattern().Select()
            # Chrome updates its document accessibility tree after the tab strip.
            selected_tabs = []
            for _ in range(12):
                time.sleep(.05)
                selected_tabs = [t.Name for t in tab_items(win) if t.GetSelectionItemPattern().IsSelected]
                if selected_tabs == [target_name]:
                    break
            if selected_tabs != [target_name]:
                raise ValueError("Could not select the tab.")
            if command == "switch":
                return
            command = "close tab"

        if command == "close tab":
            if len(windows) > 1 and auto.GetForegroundWindow() != win.NativeWindowHandle:
                raise ValueError("Several Chrome windows are open. Focus the one to close a tab in.")
            if "Meo • VoicePoint" in win.Name:
                raise ValueError("This is the launcher. Say “close” followed by another tab’s title.")
            # Address the selected tab's own close button, even if focus moved
            # to another application. Never send Ctrl+W outside Chrome.
            selected = [t for t in tab_items(win) if t.GetSelectionItemPattern().IsSelected]
            if len(selected) != 1:
                raise ValueError("Could not identify the active tab.")
            active = selected[0]
            if target_name is not None and active.Name != target_name:
                raise ValueError("The selected tab changed. Try again.")
            if "Meo • VoicePoint" in active.Name:
                raise ValueError("Keep the launcher open. Choose another tab.")
            buttons = [c for c in active.GetChildren() if c.ControlTypeName == "ButtonControl"
                       and (c.Name.casefold() in ("close", "close tab") or c.Name.casefold().startswith("close "))]
            if len(buttons) == 1:
                if not active.GetSelectionItemPattern().IsSelected:
                    raise ValueError("The active tab changed. Try again.")
                buttons[0].GetInvokePattern().Invoke()
                return
        if command in {"scroll up", "scroll down", "back", "forward", "reload"} and auto.GetForegroundWindow() != win.NativeWindowHandle:
            win.SetActive()
            for _ in range(10):
                if auto.GetForegroundWindow() == win.NativeWindowHandle:
                    break
                time.sleep(.05)
        guard()
        if command == "close tab" and "Meo • VoicePoint" in win.Name:
            raise ValueError("Keep the voice launcher open. Choose another tab.")
        if command in KEYS:
            return auto.SendKeys(KEYS[command], waitTime=0.05)
        if command in {"type", "find text"}:
            if command == "find text":
                auto.SendKeys(KEYS["find"])
            if any(ord(c) < 32 for c in value):
                raise ValueError("Use one line of text.")
            # Pace short dictation without adding a per-character delay to long text.
            interval = min(.032, 1.6 / max(1, len(value))) if command == "type" else 0
            started = time.monotonic()
            for index, char in enumerate(value):
                remaining = started + index * interval - time.monotonic()
                if remaining > 0:
                    time.sleep(remaining)
                guard()
                auto.SendUnicodeChar(char)
            return

        def inside(x, y):
            guard()
            hwnd = ctypes.windll.user32.WindowFromPoint(ctypes.wintypes.POINT(x, y))
            if ctypes.windll.user32.GetAncestor(hwnd, 2) != win.NativeWindowHandle:
                raise ValueError("Keep the pointer over Chrome.")

        x, y = auto.GetCursorPos()
        bounds = win.BoundingRectangle
        if command == "site home":
            from .search_pointer import click_home
            return click_home(auto, win, inside)
        if command == "search bar":
            from .search_pointer import click_search
            return [click_search(auto, win, inside)]
        if command in {"label", "show controls", "choose", "read page"}:
            title = win.Name.casefold()
            doc = win.DocumentControl(Compare=lambda node, depth: not node.IsOffscreen and
                                      node.BoundingRectangle.width() > 0 and bool(node.Name) and node.Name.casefold() in title)
            if not doc.Exists(2):
                raise ValueError("Open a webpage first.")
            results = []
            partial_results = []
            target = re.sub(r"^(?:my|the)\s+", "", value.casefold().strip()) if command == "label" else ""
            items = []
            started = time.monotonic()
            for node, _ in auto.WalkControl(doc):
                if time.monotonic()-started > 6:
                    if command == "label" and (results or partial_results):
                        break
                    if command == "label":
                        raise ValueError("Page too large to match safely. Try show controls.")
                    break
                kind = node.ControlTypeName
                if command == "read page":
                    if kind == "TextControl" and not node.IsOffscreen and node.Name:
                        items.append(node.Name[:400])
                    if len(items) >= 20:
                        break
                    continue
                if kind not in {"ButtonControl", "HyperlinkControl", "EditControl",
                                "CheckBoxControl", "RadioButtonControl", "ComboBoxControl"}:
                    continue
                if node.IsOffscreen or not node.IsEnabled or not node.Name:
                    continue
                if command == "label":
                    node_name = node.Name.casefold().strip()
                    if node_name == target:
                        results.append(node)
                        if kind in {"HyperlinkControl", "ButtonControl"}:
                            break
                    elif target and target in node_name:
                        partial_results.append(node)
                    continue
                token = json.dumps([win.NativeWindowHandle, doc.GetRuntimeId(), node.GetRuntimeId(), node.Name[:120]])
                if command == "choose" and token == value:
                    results.append(node)
                    break
                items.append({"name": node.Name[:120], "role": kind.removesuffix("Control"), "token": token})
                if len(items) >= 80:
                    break
            if command in {"read page", "show controls"}:
                if not items:
                    raise ValueError("No accessible items found in view.")
                return items
            if command == "choose" and not results:
                raise ValueError("The page changed. Say show controls again.")
            if command == "label":
                results = results or partial_results
            if not results:
                raise ValueError(f"Could not find a visible button, link or field matching “{value}”.")
            x, y, ok = results[0].GetClickablePoint()
            if not ok:
                try:
                    results[0].GetInvokePattern().Invoke()
                    return
                except Exception as exc:
                    raise ValueError("That target is not clickable.") from exc
            command = "click"
        if command in {"click", "right click", "double click"}:
            for _ in range(2 if command == "double click" else 1):
                inside(x, y)
                (auto.RightClick if command == "right click" else auto.Click)(x, y, waitTime=.05)
            return
        if command == "point":
            a, b = map(float, value.split(","))
            if not (0 <= a <= 1 and 0 <= b <= 1):
                raise ValueError("Invalid coordinates.")
            x = round(bounds.left + 10 + (bounds.width() - 20) * a)
            y = round(bounds.top + 10 + (bounds.height() - 20) * b)
            try:
                inside(x, y)
            except ValueError:
                return
            return auto.SetCursorPos(x, y)
        if command == "center mouse" or command in {"scroll up", "scroll down"}:
            in_content = bounds.left + 20 <= x <= bounds.right - 20 and bounds.top + 140 <= y <= bounds.bottom - 20
            if command == "center mouse" or not in_content:
                x, y = bounds.xcenter(), bounds.ycenter()
                inside(x, y)
                auto.SetCursorPos(x, y)
                time.sleep(.05)
            inside(x, y)
            if command != "center mouse":
                notches = int(value) if value else 8
                (auto.WheelUp if command == "scroll up" else auto.WheelDown)(notches, .03, .05)
            return
        move = re.fullmatch(r"(move|drag) (up|down|left|right)", command)
        if move:
            step = int(value or 100)
            if not 1 <= step <= 2000:
                raise ValueError("Choose a distance between 1 and 2000 pixels.")
            dx, dy = {"up": (0,-1), "down": (0,1), "left": (-1,0), "right": (1,0)}[move[2]]
            inside(x, y)
            end = (x + step*dx, y + step*dy)
            inside(*end)
            if move[1] == "drag":
                return auto.DragDrop(x, y, *end)
            return auto.MoveTo(*end)
        raise ValueError("Unknown command.")
