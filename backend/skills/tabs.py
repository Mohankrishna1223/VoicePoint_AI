"""Identify Chrome windows and resolve unambiguous tab selections."""
import re


NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()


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
