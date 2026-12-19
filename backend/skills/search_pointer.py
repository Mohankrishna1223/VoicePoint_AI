"""Find a visible search control and guide a temporary pointer to it."""
import ctypes
from ctypes import wintypes
import re
import time


def _animate(start, end):
    # Native shaped windows stay above Chrome without activating or taking input.
    user, gdi = ctypes.windll.user32, ctypes.windll.gdi32
    create = user.CreateWindowExW
    create.restype = wintypes.HWND
    create.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                       *([ctypes.c_int] * 4), *([wintypes.HANDLE] * 4)]
    gdi.CreatePolygonRgn.restype = wintypes.HANDLE
    points = [(0, 0), (1, 36), (10, 28), (17, 43), (25, 39), (18, 25), (31, 25)]
    windows = []
    try:
        for scale, style in [(1.22, 6), (1, 4)]:  # SS_WHITERECT, SS_BLACKRECT
            hwnd = create(0x080000A8, "STATIC", "", 0x80000000 | style,
                          0, 0, 50, 60, None, None, None, None)
            if not hwnd:
                raise ctypes.WinError()
            window = wintypes.HWND(hwnd)
            windows.append(window)
            polygon = (wintypes.POINT * len(points))(*[
                wintypes.POINT(round(15+(x-15)*scale)+4, round(21+(y-21)*scale)+6)
                for x, y in points])
            region = wintypes.HANDLE(gdi.CreatePolygonRgn(polygon, len(points), 1))
            if not region or not user.SetWindowRgn(window, region, True):
                if region:
                    gdi.DeleteObject(region)
                raise ctypes.WinError()
        for frame in range(30):
            t = min(1, frame / 22)
            t = t*t*(3-2*t)
            x, y = [round(a+(b-a)*t) for a, b in zip(start, end)]
            for window in windows:
                user.SetWindowPos(window, wintypes.HWND(-1), x-4, y-6, 0, 0, 0x51)
                user.UpdateWindow(window)
            time.sleep(.016)
    finally:
        for window in reversed(windows):
            user.DestroyWindow(window)


def _kind(node):
    role = node.ControlTypeName
    if role not in {"EditControl", "ComboBoxControl", "ButtonControl"}:
        return None
    if node.IsOffscreen or not node.IsEnabled:
        return None
    name = (node.Name or "").strip().lower()
    if role == "ButtonControl":
        if re.fullmatch(r"(?:(?:open|show|toggle|expand|submit) )?search(?: (?:button|icon|box|bar|menu|youtube))?", name):
            return "button"
    elif not node.IsPassword:
        label = name or node.HelpText or ""
        if re.search(r"\bsearch(?:box|bar)?\b", label, re.I) or node.AriaRole == "searchbox":
            return "field"
    return None


def _find(auto, doc, timeout, fields_only=False):
    deadline = time.monotonic() + timeout
    button = None
    for node, _ in auto.WalkControl(doc):
        if time.monotonic() > deadline:
            break
        kind = _kind(node)
        if kind == "field":
            return node, kind
        if kind == "button" and not fields_only and button is None:
            button = node
    return button, "button"


def _click(auto, node, inside):
    x, y, ok = node.GetClickablePoint()
    if not ok:
        raise ValueError("The search control is covered or not clickable.")
    inside(x, y)
    target = node.GetRuntimeId()
    _animate(auto.GetCursorPos(), (x, y))
    # A popup, tab switch or layout change during the movement must not redirect the click.
    inside(x, y)
    hit = auto.ControlFromPoint(x, y)
    for _ in range(8):
        if not hit:
            break
        if hit.GetRuntimeId() == target:
            inside(x, y)
            auto.Click(x, y, waitTime=.08)
            return
        hit = hit.GetParentControl()
    raise ValueError("The page changed. Please repeat the click command.")


def _document(win):
    title = win.Name.casefold()
    doc = win.DocumentControl(Compare=lambda node, depth: not node.IsOffscreen
                              and node.BoundingRectangle.width() > 0
                              and bool(node.Name) and node.Name.casefold() in title)
    if not doc.Exists(2):
        raise ValueError("Open a webpage in Chrome first.")
    return doc


def click_home(auto, win, inside):
    doc = _document(win)
    deadline = time.monotonic() + 3
    for node, _ in auto.WalkControl(doc):
        if time.monotonic() > deadline:
            break
        if node.ControlTypeName not in {"HyperlinkControl", "ButtonControl", "TabItemControl"}:
            continue
        name = " ".join((node.Name or "").casefold().split())
        if name in {"home", "home page", "homepage", "youtube home", "youtube homepage",
                    "go to homepage", "go to home page"} and node.IsEnabled and not node.IsOffscreen:
            _click(auto, node, inside)
            return
    raise ValueError("I couldn't find Home on this page. Try opening the navigation menu.")


def click_search(auto, win, inside):
    doc = _document(win)
    node, kind = _find(auto, doc, 2)
    if node is None:
        raise ValueError("I couldn't find a visible search field or search button on this page.")
    _click(auto, node, inside)
    if kind == "button":
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            time.sleep(.12)
            field, _ = _find(auto, doc, .45, fields_only=True)
            if field is not None:
                if not field.HasKeyboardFocus:
                    _click(auto, field, inside)
                node = field
                break
        else:
            return "I clicked the search button, but I couldn't see a search field."
    return "The search field is ready." if node.HasKeyboardFocus else "I clicked the search field."
