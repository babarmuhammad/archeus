"""Q4: RegisterHotKey on Ctrl+Alt+Shift+F24 only, collision provoked by this probe, then released.

Run ONLY with the scratch venv python. Usage: q4_hotkey.py <out.json>
No SendInput: a keystroke goes to the focused window, which is not this probe's (the probe never takes focus),
so the WM_HOTKEY delivery leg of the design note's PASS is not run; recorded as not run.
"""
import ctypes
import json
import sys
import threading
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QTimer

MOD_ALT, MOD_CONTROL, MOD_SHIFT = 0x0001, 0x0002, 0x0004
VK_F24 = 0x87
WM_HOTKEY = 0x0312
ID1, ID2 = 1, 2
MODS = MOD_CONTROL | MOD_ALT | MOD_SHIFT

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("message", wintypes.UINT), ("wParam", wintypes.WPARAM),
                ("lParam", wintypes.LPARAM), ("time", wintypes.DWORD), ("pt", wintypes.POINT)]


class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self):
        super().__init__()
        self.hits = []

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            msg = ctypes.cast(int(message), ctypes.POINTER(MSG)).contents
            if msg.message == WM_HOTKEY:
                self.hits.append(int(msg.wParam))
        return False, 0


def register(hotkey_id):
    ok = bool(user32.RegisterHotKey(None, hotkey_id, MODS, VK_F24))
    return {"ok": ok, "last_error": ctypes.get_last_error() if not ok else 0}


def cross_thread_register(out):
    out["second_thread"] = register(ID2)
    out["second_thread"]["thread"] = "other"
    if out["second_thread"]["ok"]:
        user32.UnregisterHotKey(None, ID2)


def main(out_path):
    result = {"combo": "Ctrl+Alt+Shift+F24", "mods": MODS, "vk": VK_F24}
    app = QCoreApplication(sys.argv)
    hotkey_filter = HotkeyFilter()
    app.installNativeEventFilter(hotkey_filter)
    first = None
    try:
        first = register(ID1)
        result["first_registration"] = first
        if first["ok"]:
            result["same_thread_second"] = register(ID2)
            if result["same_thread_second"]["ok"]:
                user32.UnregisterHotKey(None, ID2)
            side = {}
            t = threading.Thread(target=cross_thread_register, args=(side,))
            t.start()
            t.join(5)
            result.update(side)
            if (result.get("second_thread") or {}).get("ok"):
                result["second_thread_note"] = "second thread registration succeeded (not expected)"
            # Nothing is posted: wait 2 s for any WM_HOTKEY on the registering (main) thread.
            QTimer.singleShot(2000, app.quit)
            app.exec()
            result["wm_hotkey_hits_without_press"] = hotkey_filter.hits
        else:
            result["note"] = "combo not free on this machine; no collision test was possible"
    finally:
        if first and first["ok"]:
            result["unregister_id1"] = bool(user32.UnregisterHotKey(None, ID1))
            result["unregister_id1_last_error"] = ctypes.get_last_error()
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2)
        print("RESULT " + json.dumps(result), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
