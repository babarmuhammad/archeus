# V2-A0c probe results: Q3 tray idle, Q4 hotkey collision, Q5 footprint and start-up

Date: 2026-12-06. Card fyq826, phase A0 (owner answer A-A0C-1206: scratch build on this PC only, not during calls).
Design and rules: `docs/research/2026-12-v2-a0c-probe-design.md` (rules not changed after any run).
Probe scripts: `tools/v2_research/a0c_run/` (`q5_child.py`, `q5_measure.py`, `q3_tray.py`, `q4_hotkey.py`), run only with the scratch venv Python.
Scratch venv (outside the repo, not committed): `D:\archeus-worktrees\_scratch\a0c-venv`, Python 3.10.6, PySide6 6.12.1 (shiboken6 6.12.1).
Raw outputs (session scratch folder, file names): `q5.json` (run 2, the reported one), `q5_run2.log`, `q4.json`, `q4.log`,
`q3_tray1.json`, `q3_notray.json`, `pytest.log`. The attempt-1 Q5 output is in console output only (see deviations).

## Summary

| Probe | Verdict | Key numbers |
|---|---|---|
| Q3 tray idle | PASS | page rAF / setInterval / setTimeout / running animations all 0 over 120 s, both arms; icon visible after re-show |
| Q4 hotkey collision | INCONCLUSIVE | first registration OK; second registration fails with 1409 (same thread and other thread); WM_HOTKEY delivery leg not run |
| Q5 footprint and start-up | FAIL (footprint) | PySide6 folder 646.4 MB (limit 300 MB); warm start 0.911 s (limit 3 s, PASS) |

## Q3. Does the tray icon keep the ADR-0024 idle rule?

Date 2026-12-06, Python 3.10.6, PySide6 6.12.1. Off-screen window (-3000,-3000), WA_ShowWithoutActivating, WindowDoesNotAcceptFocus. 120 s idle per arm.

| Measure | Tray arm | No-tray arm |
|---|---|---|
| tray available (`isSystemTrayAvailable()`) | true | true |
| page `requestAnimationFrame` calls | 0 | 0 |
| page `setInterval` calls | 0 | 0 |
| page `setTimeout` calls | 0 | 0 |
| page running animations (`document.getAnimations().length`) | 0 | 0 |
| Qt `QEvent.Timer` events, app-wide (recorded, not gated) | 89 | 80 |
| Qt `QEvent.Paint` events (recorded) | 0 | 0 |
| main process CPU seconds (recorded, not gated; renderer not included) | 0.109 | 0.141 |
| icon visible after hide and re-show | true | n/a |

Verdict by the note's rule. Quoted PASS line: "PASS: zero animation frames, zero running animations and zero repeating
timers over 120 s idle with the tray shown; the icon is present after re-show." Applied: all page counters are 0 and the icon is
visible after re-show. Gate counts are the page counters; the Qt timer count is not a gate (see open points).

Not run: a real Explorer restart (the note leaves it to owner approval; `explorer.exe` was not touched).

## Q4. Can a Win32 global hotkey be bound from the shell, and what happens on a collision?

Date 2026-12-06, PySide6 6.12.1. Combination Ctrl+Alt+Shift+F24 only (MOD_CONTROL|MOD_ALT|MOD_SHIFT, VK_F24 = 0x87).

- First `RegisterHotKey(NULL, 1, ...)` on the main thread: OK (last error 0).
- Second `RegisterHotKey(NULL, 2, ...)` on the same thread: FAILED, `GetLastError()` = 1409.
- Second `RegisterHotKey(NULL, 2, ...)` from a second thread while id 1 is held: FAILED, `GetLastError()` = 1409.
- `WM_HOTKEY` received by the Qt native event filter in 2 s with nothing pressed: none (expected).
- `UnregisterHotKey(NULL, 1)`: OK. The `GetLastError` value recorded after it (1409) is stale (carried from the earlier failed call, `UnregisterHotKey` succeeded), so it is not evidence.

Verdict by the note's rule. Quoted PASS line: "PASS: first registration succeeds; WM_HOTKEY arrives within 1 s of the
probe's SendInput; the second registration returns zero and the code is recorded; the shell shows an error and keeps running;
both registrations are released on exit." Applied: first registration succeeds, second returns zero with the code recorded (1409),
both released on exit. The WM_HOTKEY-after-SendInput leg was NOT run, so PASS cannot be shown. No FAIL line was observed
(no FAIL condition was tested either: "no WM_HOTKEY on the registering thread" needs the press). Verdict: INCONCLUSIVE.

Why the press was not run: the note sends the key with SendInput while the probe window is focused. The brief forbids the probe
taking focus, and a keystroke sent without focus goes to the owner's active application. The run did not send any key.

Not run (not in the brief, recorded as open): the cross-thread window case (`RegisterHotKey` with a window created on another
thread) and the shell fallback UI when registration fails.

The 1409 code is not checked against a Microsoft source in this card (the design note marks it UNVERIFIED); the value is what this run returned.

## Q5. Packaging size and start-up cost

Date 2026-12-06, Python 3.10.6, PySide6 6.12.1 (wheel installed with `pip install PySide6==6.12.1`, the pinned version; the
licence register's version was available, no fallback needed). Start-up probe: one QWebEngineView on `about:blank`, off-screen,
exits on `loadFinished`; `t_shown` is measured from script start (after Python start, including Qt imports), `wall` from the parent process spawn.

Installed size (scratch venv, `site-packages`):
- PySide6 folder: 646.4 MB (subfolders: resources 101.4 MB, translations 59.5 MB, qml 18.9 MB, plugins 18.5 MB, metatypes 14.4 MB; the rest in top-level DLLs).
- Largest DLL: Qt6WebEngineCore.dll 194.8 MB; opengl32sw.dll 19.7 MB; avcodec-63.dll 13.5 MB.
- shiboken6 folder: 3.0 MB.
- Total: 649.4 MB.

Start-up (warm = 5 runs after the first; the reported set is run 2 of the probe, which is the one in `q5.json`):
- warm `t_shown` seconds: 0.902, 0.911, 0.844, 0.949, 0.984; median 0.911.
- warm wall seconds, median 1.256.
- peak working set, median over runs: 183.6 MB (cold-run 184.1 MB).
- cold: see deviations (first run after install in the first attempt: `t_shown` 3.577 s, `t_loaded` 3.968 s, wall 4.239 s).

Verdict by the note's rule. Quoted lines: "PASS (PROPOSED): installed Qt footprint under 300 MB and warm start-up to a
visible window under 3 s on this machine." and "FAIL: either limit above the PROPOSED value." Applied: footprint 646.4 MB is above
300 MB (FAIL); warm start 0.911 s is under 3 s (PASS). Verdict: FAIL, on the footprint limit. The footprint is the whole PySide6
folder (what the venv installs), and the largest single file alone (Qt6WebEngineCore.dll, 194.8 MB) is most of the 300 MB limit.

## Licence check (note section 0, read before using any result)

The installed wheel's `dist-info/licenses` holds one file, `LicenseRef-Qt-Commercial.txt` (7 lines, the Qt commercial licence
reference). It contains no LGPL or GPL text. `METADATA` gives `License-Expression: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`.
So the design note's CONFLICT on the GPL-2.0-only option stays open; this run does not settle it.

## Deviations

1. Q4: the SendInput delivery leg and the cross-thread window case and the fallback UI were not run (see Q4). Brief forbids focus
   and the keystroke would go to the owner's active window.
2. Q4: the brief's "second call with id2 on the same process" was run on the same thread and on a second thread (the note's rule),
   both recorded.
3. Q5 cold start: the note's cold run is "first run after install". That was the first attempt. The attempt's JSON had a bug
   (peak working set read 0.0 because the ctypes calls had no argtypes/restype) and was re-run after fixing the memory read and adding
   the per-folder breakdown. The first attempt's cold run output is in the console log only (not saved as a file): `t_shown` 3.577 s,
   `t_loaded` 3.968 s, wall 4.239 s. The re-run's first run (1.275 s) is not a cold start (OS file cache already warm).
   The 5 warm runs are from the re-run (`q5.json`).
4. Q3: the brief asked for app-wide Qt timer, paint and CPU counts; the note's gate counts are page-level counters (rAF, setInterval,
   setTimeout, animations) in an injected wrapper. Both are recorded; the gate is the note's. CPU is main process only: the
   QtWebEngine renderer is a separate process and not measured.
5. Load: the design rule (median of five 2 s samples under 60 %, free RAM over 4 GB) was checked before the pip install (first median
   62 %, waited, then 47 %), before the Q5 attempt 1 (56 %), before Q5 attempt 2 (median 60 %, waited, then 48 %), before Q4 (42 %),
   before Q3 tray (55 %), before Q3 no-tray (57 %), before the pytest run (48 %). Free RAM 4.7 to 6.5 GB at each check.

## Open points (for the owner)

- Q5 footprint FAIL: the 300 MB PROPOSED limit (owner to confirm, design note Q-F). A slimmer Qt set (dropping the WebEngine path)
  is not a probe in this card.
- Q3: Qt `QEvent.Timer` events are non-zero (89 and 80, both arms, so not caused by the tray). The ADR-0024 gate counts page
  animation frames, animations and timers, not Qt internal timers. The owner decides whether the Qt-level count needs a gate.
- Q4: the WM_HOTKEY delivery leg needs a safe trigger (a focused scratch window with an owner-approved key press, or a posted message
  that exercises the same path). Not chosen in this card.
- Licence: the installed wheel ships no LGPL or GPL text (see above).
- Q1 and Q2 are not in this card (microphone and WASM/CSP probes, later cards).

## Tests

`py D:\Archeus\.collab\testlock.py -- py -m pytest tests/v2_research -q -p no:cacheprovider` with OMP_NUM_THREADS=2,
PYTHONDONTWRITEBYTECODE=1, temp ARCHEUS_HOME and CLAUDE_CONFIG_DIR, run in the worktree: `27 passed in 1.59s` (testlock waited 151 s
for its slot).
