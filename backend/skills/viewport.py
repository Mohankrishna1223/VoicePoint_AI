"""In-memory capture of the visible document in one Chrome window."""
import base64
import ctypes
import io
from ctypes import wintypes

from PIL import Image
from .tabs import chrome_windows


def _render(hwnd, width, height):
    import win32gui
    import win32ui

    if width <= 0 or height <= 0 or width * height > 40000000:
        raise ValueError("Invalid Chrome window size.")
    dc = win32ui.CreateDCFromHandle(win32gui.CreateDC("DISPLAY", None, None))
    memory = dc.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    try:
        bitmap.CreateCompatibleBitmap(dc, width, height)
        memory.SelectObject(bitmap)
        # PW_RENDERFULLCONTENT includes Chrome's composited web surface.
        if not ctypes.windll.user32.PrintWindow(wintypes.HWND(hwnd), wintypes.HDC(memory.GetSafeHdc()), 2):
            raise ValueError("Chrome couldn't render this page.")
        return Image.frombytes("RGB", (width, height), bitmap.GetBitmapBits(True), "raw", "BGRX")
    finally:
        memory.DeleteDC()
        dc.DeleteDC()
        if bitmap.GetHandle():
            win32gui.DeleteObject(bitmap.GetHandle())


def capture_page():
    import uiautomation as auto

    with auto.UIAutomationInitializerInThread():
        foreground = auto.GetForegroundWindow()
        windows = sorted(chrome_windows(auto), key=lambda w: w.NativeWindowHandle != foreground)
        win = next((w for w in windows if "Meo • VoicePoint" not in w.Name
                    and not ctypes.windll.user32.IsIconic(w.NativeWindowHandle)), None)
        if win is None:
            raise ValueError("Bring the Chrome page you want me to see into view.")
        title = win.Name
        doc = win.DocumentControl(Compare=lambda n, depth: not n.IsOffscreen and
                                  bool(n.Name) and n.Name.casefold() in title.casefold())
        if not doc.Exists(1):
            raise ValueError("I couldn't identify the active Chrome page.")
        hwnd = win.NativeWindowHandle
        rect = wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise ValueError("Chrome window unavailable.")
        bounds = doc.BoundingRectangle
        with _render(hwnd, rect.right-rect.left, rect.bottom-rect.top) as frame:
            if win.Name != title or doc.IsOffscreen:
                raise ValueError("The page changed during capture. Please try again.")
            box = (max(0, bounds.left-rect.left), max(0, bounds.top-rect.top),
                   min(frame.width, bounds.right-rect.left), min(frame.height, bounds.bottom-rect.top))
            if box[2]-box[0] < 80 or box[3]-box[1] < 80:
                raise ValueError("Chrome page is too small to read.")
            page = frame.crop(box)
        page.thumbnail((1280, 960))
        if all(high-low < 3 for low, high in page.getextrema()):
            raise ValueError("Chrome returned a blank screenshot. Bring the page into view.")
        buffer = io.BytesIO()
        page.save(buffer, format="JPEG", quality=88)
        return base64.b64encode(buffer.getvalue()).decode("ascii")
