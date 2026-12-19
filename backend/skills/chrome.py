"""Windows adapter for the Chrome window in front. Never execute user-supplied key sequences."""
import ctypes
import ctypes.wintypes
import os
import re
import subprocess
import time
import json
from pathlib import Path
from urllib.parse import quote_plus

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


def perform(command, value="", *, only_window=None):
    if command == "open":
        return launch(destination(value))
    if command == "search" or command.startswith("search:"):
        provider = command.partition(":")[2] or "google"
        if provider not in SEARCH_URLS:
            raise ValueError("Unknown search provider.")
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
        win = windows[0]

        def guard():
            if auto.GetForegroundWindow() != win.NativeWindowHandle:
                raise ValueError("Focus Chrome and try again.")

        if command == "new tab" and foreground != win.NativeWindowHandle and only_window is None:
            return launch("about:blank")
        if command == "list tabs":
            return [t.Name for t in tab_items(win)]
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
            for char in value:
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
        if command in {"label", "show controls", "choose", "read page"}:
            title = win.Name.casefold()
            doc = win.DocumentControl(Compare=lambda node, depth: not node.IsOffscreen and
                                      node.BoundingRectangle.width() > 0 and bool(node.Name) and node.Name.casefold() in title)
            if not doc.Exists(1):
                raise ValueError("Open a webpage first.")
            results = []
            items = []
            started = time.monotonic()
            for node, _ in auto.WalkControl(doc):
                if time.monotonic()-started > 6:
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
                    if node.Name.casefold() == value.casefold():
                        results.append(node)
                    continue
                token = json.dumps([win.NativeWindowHandle, doc.GetRuntimeId(), node.GetRuntimeId(), node.Name[:120]])
                if command == "choose" and token == value:
                    results.append(node)
                    break
                items.append({"name": node.Name[:120], "role": kind.removesuffix("Control"), "token": token})
                if len(items) >= 60:
                    break
            if command in {"read page", "show controls"}:
                if not items:
                    raise ValueError("No accessible items found in view.")
                return items
            if command == "choose" and not results:
                raise ValueError("The page changed. Say show controls again.")
            if len(results) != 1:
                raise ValueError("Choose a unique visible button, link or field.")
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
