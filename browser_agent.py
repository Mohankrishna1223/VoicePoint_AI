"""Windows adapter for the Chrome window in front. Never execute user-supplied key sequences."""
import ctypes
import ctypes.wintypes
import os
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import quote_plus

KEYS = {
    "new tab": "{Ctrl}t", "close tab": "{Ctrl}w", "reopen tab": "{Ctrl}{Shift}t",
    "next tab": "{Ctrl}{Tab}", "previous tab": "{Ctrl}{Shift}{Tab}",
    "back": "{Alt}{Left}", "forward": "{Alt}{Right}", "reload": "{Ctrl}r",
    "zoom in": "{Ctrl}=", "zoom out": "{Ctrl}-", "reset zoom": "{Ctrl}0",
    "address bar": "{Ctrl}l", "full screen": "{F11}", "select word": "{Ctrl}{Shift}{Right}",
    "select line": "{Home}{Shift}{End}", "delete word": "{Ctrl}{Backspace}",
    "scroll to top": "{Ctrl}{Home}", "scroll to bottom": "{Ctrl}{End}",
    "page up": "{PageUp}", "page down": "{PageDown}", "shift tab": "{Shift}{Tab}",
    "copy": "{Ctrl}c", "paste": "{Ctrl}v", "cut": "{Ctrl}x", "select all": "{Ctrl}a",
    "undo": "{Ctrl}z", "redo": "{Ctrl}y", "find": "{Ctrl}f",
    **{key: "{" + key.title() + "}" for key in
       "enter esc tab backspace space delete home end left right up down".split()},
}
SITES = {
    "gmail": "mail.google.com", "maps": "maps.google.com", "googlemaps": "maps.google.com",
    "googlemeet": "meet.google.com", "googledrive": "drive.google.com", "wikipedia": "wikipedia.org",
    "whatsapp": "web.whatsapp.com", "spotify": "open.spotify.com", "amazon": "amazon.in",
}
NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()


def destination(name):
    compact = re.sub(r"\s+", "", re.sub(r"\b(?:dot|period)\b", ".", name.lower()))
    compact = compact.replace("'", "")
    domain = SITES.get(compact, compact if "." in compact else compact + ".com")
    if len(domain) > 253 or not re.fullmatch(r"([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", domain):
        raise ValueError("Say a website name or a domain.")
    return "https://" + domain + "/"


def match_tab(names, target):
    target = target.lower()
    if target in NUMBERS:
        target = str(NUMBERS.index(target))
    if target in ("first", "last"):
        target = "1" if target == "first" else str(len(names))
    if target.isdecimal():
        if 1 <= int(target) <= len(names):
            return int(target) - 1
        raise ValueError("Tab number out of range.")
    key = re.sub(r"\W", "", target)
    matches = [i for i, name in enumerate(names) if key and key in re.sub(r"\W", "", name.lower())]
    if len(matches) != 1:
        raise ValueError("Several tabs match. Say a number." if matches else "No matching tab.")
    return matches[0]


def chrome_windows(auto):
    from comtypes import COMError
    pids = {p.pid for p in auto.GetProcesses(False) if p.exeName.lower() == "chrome.exe"}
    windows = []
    for w in auto.GetRootControl().GetChildren():
        try:
            if w.ProcessId in pids and w.ClassName == "Chrome_WidgetWin_1":
                windows.append(w)
        except (COMError, OSError):
            # Transient windows may disappear between enumeration and access.
            continue
    return windows


def tab_items(root):
    for node in root.GetChildren():
        role = node.ControlTypeName
        if role == "TabItemControl":
            yield node
        elif role not in {"DocumentControl", "ToolBarControl", "MenuControl"}:
            yield from tab_items(node)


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
    if command == "search":
        return launch("https://www.google.com/search?q=" + quote_plus(value))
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
        target_name = None
        if command in {"switch", "close"}:
            numbered = value.isdecimal() or value in NUMBERS + ["first", "last"]
            tabs = [(w, t) for w in (windows[:1] if numbered else windows) for t in tab_items(w)]
            win, tab = tabs[match_tab([t.Name for w, t in tabs], value)]
            if command == "close" and "Meo • VoicePoint" in tab.Name:
                raise ValueError("Keep the launcher open. Say the name of another tab.")
            win.SetActive()
            guard()
            target_name = tab.Name
            tab.GetSelectionItemPattern().Select()
            # Chrome updates its document accessibility tree after the tab strip.
            time.sleep(.25)
            selected_tabs = [t.Name for t in tab_items(win) if t.GetSelectionItemPattern().IsSelected]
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
                       and c.Name.casefold() in ("close", "close tab")]
            if len(buttons) == 1:
                if not active.GetSelectionItemPattern().IsSelected:
                    raise ValueError("The active tab changed. Try again.")
                buttons[0].GetInvokePattern().Invoke()
                return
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
        if command == "label":
            title = win.Name.casefold()
            doc = win.DocumentControl(Compare=lambda node, depth: not node.IsOffscreen and
                                      node.BoundingRectangle.width() > 0 and bool(node.Name) and node.Name.casefold() in title)
            if not doc.Exists(1):
                raise ValueError("Open a webpage first.")
            results = [node for node, _ in auto.WalkControl(doc)
                       if node.ControlTypeName in {"ButtonControl", "HyperlinkControl", "EditControl",
                                                  "CheckBoxControl", "RadioButtonControl"}
                       and node.Name.casefold() == value.casefold() and not node.IsOffscreen]
            if len(results) != 1:
                raise ValueError("Choose a unique visible button, link or field.")
            x, y, ok = results[0].GetClickablePoint()
            if not ok:
                raise ValueError("That target is not clickable.")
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
            inside(x, y)
            return auto.SetCursorPos(x, y)
        if command == "center mouse" or command in {"scroll up", "scroll down"}:
            if command == "center mouse" or not bounds.contains(x, y):
                x, y = bounds.xcenter(), bounds.ycenter()
                inside(x, y)
                auto.SetCursorPos(x, y)
            inside(x, y)
            if command != "center mouse":
                (auto.WheelUp if command == "scroll up" else auto.WheelDown)(int(value or 4), .01, 0)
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
