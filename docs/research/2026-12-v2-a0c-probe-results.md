# V2-A0c probe results: Q3 tray idle, Q4 hotkey collision, Q5 footprint and start-up

Date: 2026-12-06. Card fyq826, phase A0 (owner answer A-A0C-1206: scratch build on this PC only, not during calls).
Design and rules: `docs/research/2026-12-v2-a0c-probe-design.md` (rules not changed after any run).
Probe scripts: `tools/v2_research/a0c_run/` (`q5_child.py`, `q5_measure.py`, `q3_tray.py`, `q4_hotkey.py`), run only with the scratch venv Python.
Scratch venv (outside the repo, not committed): `D:\archeus-worktrees\_scratch\a0c-venv`, Python 3.10.6, PySide6 6.12.1 (shiboken6 6.12.1).
Raw outputs (session scratch folder, file names): `q5.json` (run 2, the reported one), `q5_run2.log`, `q4.json`, `q4.log`,
`q3_tray1.json`, `q3_notray.json`, `pytest.log`. The attempt-1 Q5 output is in console output only (see deviations).

## Current answer table (card fyq870, 2026-12-06)

Copied from the verdicts and numbers of the cards named in each row. Nothing here is re-decided. Line numbers are in the file named in the row.

| Probe | Verdict | Rule line (quoted, source) | Key numbers | Source (file, section, lines) | Still open |
|---|---|---|---|---|---|
| Q2 Silero VAD under the test CSP | **PASS** (card fyq857; earlier INCONCLUSIVE lines superseded) | "PASS: arm (a) loads the model with no CSP violation, emits speech start and end on the fixed WAV, time to first frame under 1 s (PROPOSED), and mean process CPU under 10 % of total while listening (PROPOSED); arm (b) is blocked with a named `script-src` violation (the control confirms the blocker)." (`2026-12-v2-a0c-q2-results.md` 215; design note `2026-12-v2-a0c-probe-design.md` 83-85) | model load 591 ms; first frame 57 ms after feed start (666 ms after page start); speech 2.112-8.064 s in all 7 passes; mean CPU 2.03 % of one core, 0.07 % of 28 cores; arm (b) CompileError, 3 violations, directive `script-src` | `2026-12-v2-a0c-q2-results.md`, "Q2 by the rule, card fyq857": verdict 211-215, caveats 224, arm (a) 226-236, arm (b) 238-244, extra directives 246-248 | Owner point 1 (reading of "10 % of total"). Owner point 2 (clip 5.08 s padded to 9.08 s, design note says 10 s WAV). One run per arm. Covers option B only (see Shell option scope). ORT version of this PASS: 1.22.0 (`2026-12-v2-a0c-q2-results.md` 213; `ort_version` in both arm JSON files, scratch fyq857). Earlier passes: fyq830 1.31.1 (this file, 163-165); fyq841 diagnosis 1.31.1 and 1.22.0, both hung (`2026-12-v2-a0c-q2-results.md` 27-29). Open point: the PASS stands on 1.22.0, while the fyq830 pass used 1.31.1 (owner to say whether a pin or a 1.31.1 re-run is wanted). |
| Q3 tray idle | **PASS** (card fyq853, rerun, tray arm) | "PASS: zero animation frames, zero running animations and zero repeating timers over 120 s idle with the tray shown; the icon is present after re-show." (this file, 191-192; design note 108-109) | page rAF, `setInterval` and re-armed `setTimeout` all 0 over 120 s, running animations 0 at all 121 samples; icon visible after re-show; recorded only: Qt timer events 302, paint 0, main-process CPU 0.281 s | "Q3 and Q5 rerun, card fyq853", Q3 rerun 181-197 (verdict 191-193). First pass (fyq826) 18-38 | Owner point 4 (Qt-level timer count). No-tray arm not rerun (194). Real Explorer restart not run (owner approval, 194). No positive control for the counter (197-198). |
| Q4 hotkey collision | **INCONCLUSIVE** (card fyq826) | Verdict line: "Verdict: INCONCLUSIVE." (line 54). The PASS line was not fully met: "PASS: first registration succeeds; WM_HOTKEY arrives within 1 s of the probe's SendInput; the second registration returns zero and the code is recorded; ..." (line 50-51; design note 129-131) | first `RegisterHotKey` OK; second returns 1409 on the same thread and from a second thread; `WM_HOTKEY` none in 2 s (no key pressed); both released on exit | "## Q4" in this file, lines 40-62 (verdict 50-54) | Owner point 5 (WM_HOTKEY delivery leg): focus run approved (A-A0C-1206b, owner-answers-r52.md line 441, one supervised run of about 1 minute, scratch window), focus run not yet run. Cross-thread window case and fallback UI not run (59-60). Code 1409 not checked against a Microsoft source (62). |
| Q5 footprint and start-up | **PASS** under the owner footprint limit of 700 MB (owner answer A-A0C-1206b, `D:\Archeus\.collab\runs\owner-answers-r52.md` line 441; card fyq901). The 300 MB PROPOSED limit is superseded for this row. | "Q5 installed-size limit for the desktop shell is raised from 300 MB to 700 MB, so PySide6 with WebEngine (649.4 MB) passes Q5 under the new limit." (owner-answers-r52.md line 441). Measured under the earlier rule (card fyq853 rerun, same numbers): "PASS (PROPOSED): installed Qt footprint under 300 MB and warm start-up to a visible window under 3 s on this machine." (rerun line 263) | PySide6 folder 646.4 MB (limit 300 MB); total 649.4 MB; warm median spawn to load finished 1.147 s (limit 3 s, passes); cold median 1.163 s; peak working set 190.8 MB; loaded modules 255.9 MB | "Q3 and Q5 rerun, card fyq853", Q5 rerun 200-236 (table 214-221, verdict 263-266). Footprint first pass 70-74, verdict 82-85 | Owner point 3 (Q-F) answered: limit 700 MB (A-A0C-1206b). "Visible window" not measured; load finished used (208-212). Cold runs are not reboot-cold (234-236). Licence: no LGPL or GPL text in the wheel; GPL option conflict open (87-91, 119). |

History, kept as record: Q5 was FAIL under the 300 MB PROPOSED limit (card fyq853 rerun, 646.4 MB PySide6 folder, verdict 263-266). The owner raised the limit to 700 MB (A-A0C-1206b), so the row above is PASS.

**Shell option scope (R66-04).** The brief for this card says Q1 and Q2 were run on option A. That does not match the probe. The Q2 probe measures the CSP widening (`'wasm-unsafe-eval'`) that XR-4 option B needs (design note 72-78; `ARCHEUS_V2_ASSISTANT_LAYER.md` 373-374). So the Q2 PASS covers option B only. Under option A (native sidecar) there is no browser VAD path, and the PASS neither supports nor gates option A. Q3, Q4 and Q5 test the tray, the hotkey and the Qt footprint (V2-A3a, `ARCHEUS_V2_ASSISTANT_LAYER.md` 177-190). Their numbers do not depend on XR-4, but Q5 only applies if a Qt shell is chosen at all (`ARCHEUS_V2_ASSISTANT_LAYER.md` 127-128: the probe does not commit Archeus to Qt). Q1 (microphone grant in QtWebEngine) is not in this table: it is not run. Its only use is the option B path (PV2R-Q1; `2026-12-v2-notes-consistency-r66.md` R66-04). The R66 note's own edit (PV-16 note marking Q1 and Q2 "only if XR-4 keeps option B") is not made here: that file is not on this card's list.

**Open points (owner, one recommendation each; none decided here)**

1. Q2 gate reading: is "10 % of total" the whole machine or one core? Recommendation (card fyq857, `2026-12-v2-a0c-q2-results.md` 255-257): the whole machine, with the one-core figure recorded beside it. Both readings pass today (2.03 %, 0.07 %), so the choice only matters under heavier load.
2. Q2 clip: the run used 5.08 s of speech padded to 9.08 s, while the design note asks for a fixed 10 s WAV (`2026-12-v2-a0c-q2-results.md` 224; `2026-12-v2-a0c-probe-design.md` 81). Recommendation (parked for the owner, 6 Dec): accept the padded clip for A0c, because the VAD cost is per frame, not per clip, and use a true 10 s clip in A0a.
3. Q5 limits (Q-F): footprint limit now 700 MB by owner answer A-A0C-1206b (`D:\Archeus\.collab\runs\owner-answers-r52.md` line 441); the 300 MB recommendation of the design note (`2026-12-v2-a0c-probe-design.md` 178-179) is superseded. The 3 s warm limit has no owner answer yet.
4. Q3 Qt-level timers: 89 and 80 `QEvent.Timer` events (fyq826, line 115-116), 302 in the fyq853 rerun (line 189). Whether this needs a gate is the owner's call; the ADR-0024 gate counts page frames, animations and timers only.
5. Q4 WM_HOTKEY delivery leg: needs a safe trigger (a focused scratch window with an owner-approved key press, or a posted message that uses the same path; line 117-118). Not chosen in any card so far.
6. Q5 cold start: the cold runs clear only the Qt cache folder; the machine was not rebooted and the Windows file cache was not cleared (no admin rights, rerun lines 234-236). No reboot-cold number exists.
7. Licence and Qt binding: the GPL option conflict stays open (87-91). The Qt binding decision is A0C-QG, still OPEN (`2026-12-v2-owner-decisions-index.md` line 511). The A0C-Q rows are in the owner decisions index, section 2.31 (lines 505-511), not in `ARCHEUS_V2_ASSISTANT_LAYER.md`, which has no A0C-Q id.

Source key for this table: `2026-12-v2-a0c-q2-results.md` is `docs/research/2026-12-v2-a0c-q2-results.md`; `2026-12-v2-a0c-probe-design.md` is `docs/research/2026-12-v2-a0c-probe-design.md`; `ARCHEUS_V2_ASSISTANT_LAYER.md` is `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`. Scope of this card: docs only, no run, no verdict changed.

## Summary (first pass, card fyq826: SUPERSEDED by the answer table above)

Kept for the record. Q3 and Q5 were re-run (card fyq853) and Q2 was run to a verdict (card fyq857); use the table above.

| Probe | Verdict | Key numbers |
|---|---|---|
| Q3 tray idle | PASS | page rAF / setInterval / setTimeout / running animations all 0 over 120 s, both arms; icon visible after re-show. Rerun on the whole interval (card fyq853): PASS, see "Q3 and Q5 rerun, card fyq853" |
| Q4 hotkey collision | INCONCLUSIVE | first registration OK; second registration fails with 1409 (same thread and other thread); WM_HOTKEY delivery leg not run |
| Q5 footprint and start-up | FAIL (footprint), SUPERSEDED: PASS at the 700 MB limit | PySide6 folder 646.4 MB (limit 300 MB); warm start 0.911 s (limit 3 s, PASS). Rerun by the rule (card fyq853, 3 cold + 3 warm, timed to load finished, first paint not observable): FAIL (footprint), warm median 1.147 s; see "Q3 and Q5 rerun, card fyq853". SUPERSEDED (card fyq1033): PASS at the 700 MB limit (owner answer A-A0C-1206b, owner-answers-r52.md line 441), see the table above. |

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
300 MB (FAIL); warm start 0.911 s is under 3 s (PASS). Verdict: FAIL, on the footprint limit (300 MB). SUPERSEDED (card fyq1033): PASS at the 700 MB limit (A-A0C-1206b, owner-answers-r52.md line 441). The footprint is the whole PySide6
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

- Q5 footprint: FAIL at the 300 MB PROPOSED limit; PASS at the 700 MB limit set by A-A0C-1206b (owner-answers-r52.md line 441). A slimmer Qt set (dropping the WebEngine path)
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

## Card fyq830 (phase A0, second pass): status

Date 2026-12-06. Status: PARTIAL. Q2 is not decided; Q5 completed-by-rule measures are not run.

### Q2 Silero VAD under the test CSP: INCONCLUSIVE (run blocked, no verdict line applied)

- Packages (stdlib download, sha512 checked against registry `dist.integrity`, lock in the download folder, not in git):
  `@ricky0123/vad-web@0.0.31` (ISC, no LICENSE file in the tarball; `dist/bundle.min.js.LICENSE.txt` carries the notice),
  `onnxruntime-web@1.31.1` (MIT). vad-web declares `^1.17.0`; the latest in range (1.31.1) was used, per the brief.
- The vad-web bundle is a UMD that takes `ort` as an external global, so the page loads ort.min.js before the bundle.
  The bundle's own comment names ONNX Runtime Web v1.22.0; the runtime used is 1.31.1 (the external global).
  ORT version by pass (card fyq883): this pass loaded 1.31.1 (lines 163-165). The later diagnosis (fyq841) ran 1.31.1
  and 1.22.0, both hung (`2026-12-v2-a0c-q2-results.md` 27-29). The PASS (fyq857) loaded 1.22.0 (`2026-12-v2-a0c-q2-results.md`
  213, `ort_version` in `qt-arm-a-paced.json` and `qt-arm-b-paced.json`, scratch fyq857). No approval names a version.
  Open point: this fyq830 pass and the Q2 PASS ran different ORT versions; the Q2 verdict stands on 1.22.0.
- Scheme handler `a0c://page/` (QWebEngineUrlScheme, not file://), so 'self' is the scheme origin. Arm a
  `script-src 'self' 'wasm-unsafe-eval'`, arm b `script-src 'self'`.
- Measured so far (arm a, silence, smoke): WebAssembly.compile allowed; no CSP violation in the console; model load
  (NonRealTimeVAD.new, legacy Silero model, the library default) about 1.5 s.
- Blocked: the first `NonRealTimeVAD.run()` never returns in the renderer (no speech start/end, no first frame, no CPU
  window). Neither the in-page 40 s / 60 s guards nor the Python hard limit produced a result until the hard limit, and
  with `--disable-renderer-backgrounding` (added late) it still hangs after "vad is initialized". Not resolved in this card.
- Arm b (control) not run. No speech clip: `D:\archeus-worktrees\_scratch\a0a-clips\librispeech` was empty, so the speech
  start/end measure is INCONCLUSIVE ("no speech clip available") whatever the cause above.
- Not measured: time to first VAD frame, CPU and RAM over 60 s, extra directives (none named yet).

### Q5 footprint and start-up

- Footprint: verdict unchanged, FAIL on the 300 MB PROPOSED limit (646.4 MB PySide6 folder, from card fyq826). SUPERSEDED (card fyq1033): PASS at 700 MB (A-A0C-1206b).
- Loaded-module set (child process plus QtWebEngineProcess): not measured in this card.
- Cold start (clear Qt cache folder, 3 runs): not run. The child has no application name, so its Qt cache folder is the
  shared default for every Python app of this user; clearing it was not done. Needs a named scratch profile first.
- Start-up measure from spawn to first paint: added to `q5_child.py` (QEvent.Paint on the view via an event filter,
  time from the parent spawn passed as A0C_SPAWN; `paint_source` records whether a paint was seen or loadFinished was
  used). Not yet measured: no new warm number exists, so the 0.911 s figure from card fyq826 is NOT yet superseded
  (it is still the only warm number; it measured to t_shown, which precedes the event loop).

### Tests

`tests/v2_research`: 27 passed in 1.38 s (testlock slot after 42 s). Log: `<scratchpad>/fyq830/pytest.log`.

### Fixes in this pass

- `q3_tray.py`: the CPU baseline is set before the page loads, and `finish()` tolerates a missing baseline, so the
  hard-limit path writes the failure record and quits. Red test: none; the path needs QtWebEngine and a window, so no
  test reaches it without Qt.
- `q5_measure.py`: the medians use `median_or_none` (null on empty input), and child errors are kept in `child_errors`.
  Red test: none reachable without spawning the child.

## Q3 and Q5 rerun, card fyq853 (2026-12-06)

Rules of the design note unchanged (Q3 and Q5 sections). Same scratch venv (Python 3.10.6, PySide6 6.12.1), outside the
repo. Every window off-screen at (-3000,-3000), `WA_ShowWithoutActivating` and `WindowDoesNotAcceptFocus`; no window
took focus, no key or mouse event was sent. Raw files in the session scratch folder `fyq853/`:
`q3/q3_tray1_rerun.json`, `q3/q3_rerun.log`, `q5/q5_rerun.json`, `q5/q5_rerun.log`, `pytest.log`.
Scripts changed in this card: `tools/v2_research/a0c_run/q3_tray.py`, `q5_child.py`, `q5_measure.py`.

### Q3 rerun: counts over the whole 120 s idle, tray arm

- Probe change: the wrapper (installed at document creation, before any page script) counts from page start every
  `requestAnimationFrame` call, every `setInterval` call, and every `setTimeout` call made from inside a timer callback
  (a re-armed chain). Top-level one-shot `setTimeout` calls are recorded separately and not gated. Python samples
  `document.getAnimations().length` and the counters once per second (121 samples, all with the counter present).
- Measured, tray shown, 120 s idle: page-start totals and idle-window deltas are both 0 for rAF, `setInterval` and
  re-armed `setTimeout`; running animations 0 at every sample (max 0); one-shot `setTimeout` 0.
- Recorded only: Qt timer events app-wide 302, Qt paint events 0, process CPU 0.281 s (main process only).
  Icon visible after hide and re-show: true.
- Verdict, rule line quoted: "PASS: zero animation frames, zero running animations and zero repeating timers over 120 s
  idle with the tray shown; the icon is present after re-show." Applied: PASS. This run replaces the end-only sample of
  card fyq826 as the Q3 evidence.
- Not run: the no-tray arm (the brief asks for one run); the real Explorer restart (owner approval).
- Load gate before the run: 5 CPU samples 2 s apart, 5 / 8 / 6 / 8 / 16 % (median 8 %), free RAM 5.27 GB. The RAM
  comparison in the shell was not reliable (comma decimal), checked by hand.
- Not done: a positive control (a page that schedules a frame or timer and must count it). The counter was confirmed
  present in the page, not that it counts a real call.

### Q5 rerun: start-up by the rule, footprint and loaded modules

- Probe changes (rules unchanged): named scratch application `archeus-a0c-q5-scratch` (organisation
  `archeus-a0c-scratch`); the cache folder is `QStandardPaths` CacheLocation for that name
  (`archeus-a0c-scratch\archeus-a0c-q5-scratch\cache` relative to LOCALAPPDATA), and only that folder is removed before
  each cold start. Sequence: clear, cold start, warm start (the second start), three times. Load gate before every start.
  The loaded-module sum is taken in the child, before exit, over its own process and its QtWebEngineProcess children,
  distinct files under the venv.
- Timing measure: spawn (time just before `Popen`) to the window's first paint was NOT observable. The window is
  visible but never exposed when placed off-screen: `window_exposed` false in all six runs, and no Paint or Expose
  event reached the window in any run (diagnosed with `QWindow.isExposed()`). The timing is therefore spawn to
  `loadFinished` (plus a 2 s grace, no paint seen). This is a proxy for the first paint the brief names, not that
  measure. First paint stays not measured until a window can be exposed without breaking the off-screen rule.
  Qualified 2026-12-11 (r81-3): the recorded runs did not observe paint (no Paint or Expose event); the window timing is INCONCLUSIVE, and the footprint verdict is judged apart from it at 700 MB.

| Run | Load median (%) | Load samples (%) | Free RAM (GB) | Spawn to load finished (s) | Spawn to exit (s) | Peak WS (MB) | Venv modules (MB) |
|---|---|---|---|---|---|---|---|
| cold 1 | 11 | 9, 13, 10, 14, 11 | 5.26 | 1.335 | 3.498 | 190.9 | 255.9 |
| warm 1 | 14 | 9, 14, 5, 20, 18 | 6.40 | 1.147 | 3.300 | 190.5 | 255.9 |
| cold 2 | 10 | 7, 20, 9, 14, 10 | 6.52 | 1.163 | 3.339 | 190.6 | 255.9 |
| warm 2 | 11 | 11, 12, 5, 7, 17 | 6.43 | 1.177 | 3.339 | 190.7 | 255.9 |
| cold 3 | 12 | 12, 20, 10, 14, 2 | 6.45 | 1.159 | 3.299 | 191.0 | 255.9 |
| warm 3 | 8 | 8, 9, 5, 7, 11 | 6.44 | 1.145 | 3.305 | 191.5 | 255.9 |

- Medians (3 cold, 3 warm): spawn to load finished cold 1.163 s, warm 1.147 s; spawn to exit cold 3.339 s, warm 3.305 s;
  peak working set 190.8 MB; load median across runs 11 % (cold and warm). No run waited on the load gate (each
  gate sample was the first one). No child error.
- Cache folder: absent at the start of all three cold runs, present at the start of all three warm runs.
- Loaded-module sum (measure, not a verdict): 255.9 MB, 37 distinct venv files, from the child (159 modules) and one
  QtWebEngineProcess (98 modules). That is about 40 % of the 646.4 MB PySide6 folder.
- Footprint: PySide6 folder 646.4 MB, shiboken6 3.0 MB, total 649.4 MB (unchanged from card fyq826).
- Verdict, rule lines quoted: "PASS (PROPOSED): installed Qt footprint under 300 MB and warm start-up to a visible window
  under 3 s on this machine." and "FAIL: either limit above the PROPOSED value." Applied: footprint 646.4 MB is above
  300 MB; warm median 1.147 s is under 3 s (reported against 3 s as asked; the measure is load finished, not a visible
  window). Verdict: FAIL (footprint) under the 300 MB limit. SUPERSEDED (card fyq1033): Q5 is PASS at 700 MB (A-A0C-1206b, owner-answers-r52.md line 441).
- Caveat on "cold": only the Qt cache folder is cleared. The Windows file cache is not cleared (no admin rights), and the
  machine was not rebooted, so the cold and warm medians are close (1.163 s and 1.147 s). These are not reboot-cold
  numbers.

### Deviations (card fyq853)

- Two failed child attempts before the measure ran; no result from them is used. First: a ctypes call in the child's
  memory read raised, and the child hung to the parent's 90 s limit (the parent killed the child only; no venv Qt
  process was left behind, checked by process list). Fixed by typing the call. Second: the child waited 30 s for a paint
  that never came off-screen. Fixed by stopping 2 s after load (the first-paint measure is now reported as not observable).
- Timing measure changed from the brief's first paint to load finished (above); this is the only measure change.
- Q3 ran once, tray arm only (no-tray arm not rerun).

### Tests

`py -m pytest tests/v2_research -q -p no:cacheprovider` with `OMP_NUM_THREADS=2`, `PYTHONDONTWRITEBYTECODE=1`, empty
temp `ARCHEUS_HOME` and `CLAUDE_CONFIG_DIR`: `27 passed in 1.61s`. Log: `fyq853/pytest.log` (session scratch folder).
