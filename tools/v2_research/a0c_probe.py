"""V2-A0c desktop shell probe skeleton: stdlib only. Records facts and the probe plan; never imports Qt
and never touches the desktop. Design: docs/research/2026-12-v2-a0c-probe-design.md
"""
import importlib.util
import json
import pathlib
import shutil
import struct
import sys

QT_PACKAGES = ("PySide6", "PyQt6")
# owner answer A-A0C-1206b (D:\Archeus\.collab\runs\owner-answers-r52.md line 441) raised this from 300 MB; the 300 MB gate stays in the design note for the earlier runs
Q5_FOOTPRINT_LIMIT_MB = 700
WEBVIEW2_KEYS = (
    ("HKEY_LOCAL_MACHINE", r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
    ("HKEY_CURRENT_USER", r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
)


def _find(name):
    return importlib.util.find_spec(name)


def _has_webengine(spec):
    # Top-level spec only: find_spec("PyQt6.QtWebEngineCore") would import PyQt6 to resolve the parent.
    if spec is None:
        return False
    return any(any(pathlib.Path(loc).glob("QtWebEngineCore*")) for loc in spec.submodule_search_locations or [])


def _webview2_version():
    try:
        import winreg
    except ImportError:
        return None
    for hive_name, path in WEBVIEW2_KEYS:
        try:
            with winreg.OpenKey(getattr(winreg, hive_name), path) as key:
                return winreg.QueryValueEx(key, "pv")[0]
        except OSError:
            continue
    return None


def _free_disk_gb(path):
    p = pathlib.Path(path).resolve()
    while not p.exists():
        p = p.parent
    return round(shutil.disk_usage(p).free / 2 ** 30, 2)


def facts(venv=None):
    specs = {name: _find(name) for name in QT_PACKAGES}
    return {
        "python": {"version": ".".join(map(str, sys.version_info[:3])),
                   "bits": struct.calcsize("P") * 8},
        "qt_modules": {"PySide6": specs["PySide6"] is not None,
                       "PyQt6": specs["PyQt6"] is not None,
                       "QtWebEngine": any(_has_webengine(s) for s in specs.values())},
        "webview2_runtime": _webview2_version(),
        "free_disk_gb": _free_disk_gb(venv or pathlib.Path(__file__).resolve().parent),
    }


def plan():
    return [
        {"id": "Q1",
         "question": "Does QtWebEngine grant getUserMedia microphone access through a permission handler, and how is it shown?",
         "probe": "scratch page, getUserMedia on a button press, permissionRequested handler grant/deny on two runs",
         "measures": ["signal fires for MediaAudioCapture", "grant and deny outcome", "audio frames", "re-ask after restart", "screenshot"],
         "pass": "signal fires; grant gives live audio frames; deny gives NotAllowedError with no frames; prompt or indicator visible",
         "fail": "no signal; grant gives no frames; deny still gives frames; re-ask without user action after restart",
         "inconclusive": "no input device; binding lacks the class; scratch window cannot show a prompt",
         "needs": ["PySide6 in a scratch venv", "a microphone", "owner approval to open the microphone"]},
        {"id": "Q2",
         "question": "Does Silero WASM run under a test CSP with 'wasm-unsafe-eval', and at what cost?",
         "probe": "scratch page with a test CSP meta tag: arm a with 'wasm-unsafe-eval', arm b without (control)",
         "measures": ["CSP violations and directive names", "WASM refused or allowed", "speech start and end on a fixed WAV",
                      "time to first frame", "process CPU and RAM over 60 s", "directives needed beyond script-src"],
         "pass": "arm a loads with no violation and detects speech; first frame under 1 s and mean CPU under 10 % (PROPOSED); arm b blocked by script-src",
         "fail": "arm a still blocked; a directive beyond script-src must widen; CPU or first frame above PROPOSED limits",
         "inconclusive": "arm b not blocked (control fails, re-read MDN claim); vendored bundle not obtainable without approved download",
         "needs": ["approved download of ricky0123/vad-web and onnxruntime-web into a scratch folder", "QtWebEngine page runner", "fixed test WAV"]},
        {"id": "Q3",
         "question": "Does QSystemTrayIcon keep the idle rule of ADR-0024 (zero animation frames, zero animations while idle)?",
         "probe": "tray icon shown for 120 s idle; a wrapper installed before any page script counts animation frames, running animations and repeating timers",
         "measures": ["animation frames scheduled while idle (count)", "running animations while idle (count)",
                      "repeating timers while idle (count)", "process CPU delta vs no-tray arm (recorded, not gated)",
                      "icon present after hide and re-show"],
         "pass": "zero animation frames, zero animations and zero repeating timers over 120 s idle with the tray shown; icon present after re-show",
         "fail": "any animation frame, running animation or repeating timer while idle; icon lost after re-show",
         "inconclusive": "counter cannot be installed in the scratch page; isSystemTrayAvailable() false; Explorer restart not run",
         "needs": ["PySide6 in a scratch venv", "120 s foreground run", "ADR-0024.md:13-14 (the rule; read 2026-12-06)"]},
        {"id": "Q4",
         "question": "Can a Win32 global hotkey be bound from the shell, and what happens on a collision?",
         "probe": "RegisterHotKey Ctrl+Alt+Shift+F24 with NULL hWnd; second registration from another thread provokes the collision",
         "measures": ["return values", "GetLastError on the failed registration", "WM_HOTKEY delivery after SendInput", "cross-thread window case", "shell fallback on failure"],
         "pass": "first registration succeeds; WM_HOTKEY delivered within 1 s; second returns zero with code recorded; shell shows error and keeps running; both released on exit",
         "fail": "first registration fails on a free combination; no WM_HOTKEY on the registering thread; second registration succeeds silently; shell crash",
         "inconclusive": "another process holds the combination (probe stops, kills nothing); collision code undocumented",
         "needs": ["PySide6 in a scratch venv", "approved foreground run on this machine"]},
        {"id": "Q5",
         "question": "What are the packaging size and the start-up cost?",
         "probe": "scratch venv install of PySide6; installed size of Qt packages; cold and warm start to first visible window, three runs each",
         "measures": ["installed size in MB", "cold start seconds", "warm start seconds", "wheel set installs on Python 3.10 without a build"],
         "pass": f"installed Qt footprint under {Q5_FOOTPRINT_LIMIT_MB} MB and warm start under 3 s (footprint limit set by owner answer A-A0C-1206b)",
         "fail": f"footprint above {Q5_FOOTPRINT_LIMIT_MB} MB or warm start above 3 s",
         "inconclusive": "install not approved or unfinished; one start only; wheel needs a build tool",
         "needs": ["approved install into a scratch venv", "owner confirmation of the two limits"]},
    ]


def main():
    print(json.dumps({"facts": facts(sys.argv[1] if len(sys.argv) > 1 else None), "plan": plan()}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
