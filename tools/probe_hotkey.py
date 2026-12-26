"""V2-A0c probe: global hotkey and foreground elevation check. Stdlib only, no audio, no network.

Run on Windows: py tools/probe_hotkey.py --key ctrl+alt+space --mode hold --seconds 30
"""
import argparse
import ctypes
import re
import sys
import time
from typing import NamedTuple

HOTKEY_ID = 0xA0C
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x1, 0x2, 0x4, 0x8
MOD_NOREPEAT = 0x4000
POLL = 0.03
MODIFIERS = {
    "ctrl": (MOD_CONTROL, 0x11),
    "alt": (MOD_ALT, 0x12),
    "shift": (MOD_SHIFT, 0x10),
    "win": (MOD_WIN, 0x5B),
}


class Key(NamedTuple):
    text: str
    mods: int
    vk: int
    vks: tuple

    def is_down(self, u32):
        return all(u32.GetAsyncKeyState(vk) & 0x8000 for vk in self.vks)


def parse_key(text):
    *mods, name = [part.strip().lower() for part in text.split("+")]
    mask, vks = 0, []
    for mod in mods:
        if mod not in MODIFIERS:
            raise ValueError(f"unknown modifier {mod!r}")
        bit, vk = MODIFIERS[mod]
        mask |= bit
        vks.append(vk)
    name = name.upper()
    if re.fullmatch(r"F([1-9]|1[0-9]|2[0-4])", name):
        vk = 0x70 + int(name[1:]) - 1
    elif name == "SPACE":
        vk = 0x20
    elif len(name) == 1 and name.isalnum():
        vk = ord(name)
    else:
        raise ValueError(f"unsupported key {name!r}")
    return Key(text, mask, vk, tuple(vks) + (vk,))


class Machine:
    def __init__(self, mode):
        self.mode = mode
        self.held = False
        self.active = False

    def feed(self, down, t):
        if down == self.held:
            return []
        self.held = down
        if self.mode == "hold":
            self.active = down
            return [("start" if down else "stop", t)]
        if not down:
            return []
        self.active = not self.active
        return [("start" if self.active else "stop", t)]

    def close(self, t):
        return [("stop", t)] if self.active else []


def foreground_elevation():
    try:
        from ctypes import wintypes as w

        u = ctypes.WinDLL("user32", use_last_error=True)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        a = ctypes.WinDLL("advapi32", use_last_error=True)
        # default int restype truncates 64-bit handles
        u.GetForegroundWindow.restype = w.HWND
        u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        k.OpenProcess.restype = w.HANDLE
        k.CloseHandle.argtypes = [w.HANDLE]
        a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
        a.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
        pid = w.DWORD()
        u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
        proc = k.OpenProcess(0x1000, False, pid.value)
        if not proc:
            return "unknown (cannot open the foreground process)"
        try:
            tok = w.HANDLE()
            if not a.OpenProcessToken(proc, 0x8, ctypes.byref(tok)):
                return "unknown (token access denied, usual when the window is elevated and this probe is not)"
            try:
                elevated, size = w.DWORD(), w.DWORD()
                if not a.GetTokenInformation(tok, 20, ctypes.byref(elevated), ctypes.sizeof(elevated), ctypes.byref(size)):
                    return "unknown (token information could not be read)"
                return "foreground window is elevated" if elevated.value else "foreground window is not elevated"
            finally:
                k.CloseHandle(tok)
        finally:
            k.CloseHandle(proc)
    except Exception as err:
        return f"unknown (probe error: {type(err).__name__})"


def run(u32, key, mode, seconds, *, last_error=lambda: 0, elevation=foreground_elevation,
        clock=time.monotonic, sleep=time.sleep, out=print):
    head = f"key={key.text} mode={mode} seconds={seconds:g}"
    if key.mods & MOD_WIN:
        out(f"registered: no, Win combos are reserved by Windows ({head})")
        return 1
    if not u32.RegisterHotKey(None, HOTKEY_ID, key.mods | MOD_NOREPEAT, key.vk):
        out(f"registered: no, Windows error {last_error()} (1409 = key already taken by another app) ({head})")
        return 1
    out(f"registered: yes ({head})")
    machine, events, start = Machine(mode), [], clock()
    try:
        while not seconds or clock() - start < seconds:
            events += machine.feed(key.is_down(u32), clock() - start)
            sleep(POLL)
    except KeyboardInterrupt:
        pass
    finally:
        u32.UnregisterHotKey(None, HOTKEY_ID)
    events += machine.close(clock() - start)
    for action, t in events:
        out(f"{action} {t:.2f}s")
    out(f"elevation: {elevation()}")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--key", default="F9", help="e.g. F9, ctrl+alt+space, shift+a")
    p.add_argument("--mode", choices=["toggle", "hold"], default="toggle")
    p.add_argument("--seconds", type=float, default=30, help="auto-exit after N seconds, 0 = until Ctrl+C")
    args = p.parse_args(argv)
    try:
        key = parse_key(args.key)
    except ValueError as e:
        print(f"bad --key: {e}")
        return 2
    if sys.platform != "win32":
        print("this probe needs Windows; the state machine tests run anywhere")
        return 2
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    return run(u32, key, args.mode, args.seconds, last_error=ctypes.get_last_error)


if __name__ == "__main__":
    sys.exit(main())
