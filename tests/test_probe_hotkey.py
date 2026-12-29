import importlib.util
import os

import pytest

_path = os.path.join(os.path.dirname(__file__), "..", "tools", "probe_hotkey.py")
spec = importlib.util.spec_from_file_location("probe_hotkey", os.path.abspath(_path))
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

F9 = 0x78


class FakeUser32:
    def __init__(self, frames, register=True):
        self.frames = list(frames)
        self.pressed = set()
        self.register_ok = register
        self.registered = []
        self.unregistered = []

    def RegisterHotKey(self, hwnd, ident, mods, vk):
        self.registered.append((mods, vk))
        return self.register_ok

    def UnregisterHotKey(self, hwnd, ident):
        self.unregistered.append(ident)
        return True

    def GetAsyncKeyState(self, vk):
        return 0x8000 if vk in self.pressed else 0

    def advance(self, _seconds):
        self.pressed = self.frames.pop(0) if self.frames else set()


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def drive(frames, mode="toggle", key="F9", seconds=0.6, register=True, last_error=lambda: 0):
    u32 = FakeUser32(frames, register)
    clock = FakeClock()
    lines = []

    def sleep(s):
        clock.now += s
        u32.advance(s)

    code = probe.run(u32, probe.parse_key(key), mode, seconds, last_error=last_error,
                     elevation=lambda: "foreground window is not elevated",
                     clock=clock, sleep=sleep, out=lines.append)
    return code, lines, u32


def test_toggle_press_starts_next_press_stops_and_hold_is_ignored():
    frames = [{F9}, {F9}, set(), {F9}, set()]
    code, lines, u32 = drive(frames, mode="toggle")
    actions = [line.split()[0] for line in lines if line.split()[0] in ("start", "stop")]
    assert code == 0 and actions == ["start", "stop"]
    assert u32.unregistered == [probe.HOTKEY_ID]


def test_hold_starts_on_press_and_stops_on_release():
    code, lines, _ = drive([{F9}, {F9}, set()], mode="hold")
    actions = [line.split()[0] for line in lines if line.split()[0] in ("start", "stop")]
    assert code == 0 and actions == ["start", "stop"]


def test_still_held_at_exit_closes_active_session():
    assert probe.Machine("hold").close(1.0) == []
    hold = probe.Machine("hold")
    hold.feed(True, 0.0)
    assert hold.close(2.0) == [("stop", 2.0)]
    machine = probe.Machine("toggle")
    machine.feed(True, 0.0)
    assert machine.close(2.0) == [("stop", 2.0)]


def test_registration_failure_reports_error_and_exits_nonzero():
    code, lines, u32 = drive([], register=False, last_error=lambda: 1409)
    assert code == 1
    assert "1409" in lines[0] and "already taken" in lines[0]
    assert u32.unregistered == []


def test_win_combo_refused_before_registering():
    code, lines, u32 = drive([], key="win+F9")
    assert code == 1 and u32.registered == []
    assert "reserved" in lines[0]


def test_parse_key():
    k = probe.parse_key("ctrl+alt+space")
    assert (k.mods, k.vk) == (probe.MOD_CONTROL | probe.MOD_ALT, 0x20)
    assert probe.parse_key("F9").vk == F9
    assert probe.parse_key("shift+a").vk == ord("A")
    with pytest.raises(ValueError):
        probe.parse_key("hyper+F9")
    with pytest.raises(ValueError):
        probe.parse_key("F25")
