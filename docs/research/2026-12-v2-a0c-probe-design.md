# V2-A0c probe design: desktop shell (tray, hotkey, microphone, CSP, size)

State: 2026-12-06. Research design only. No probe is run, no Qt is imported, nothing is installed or
downloaded, and no hotkey, tray icon or microphone is opened on this machine. The skeleton
`tools/v2_research/a0c_probe.py` records facts and the plan as data; the real probes are a later card
that needs owner approval (section 5). Card fyq811; licence and Q3 rule updated by card fyq814.

Sources: V2 = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`; survey = `docs/research/2026-12-v2-a0c-survey.md`;
register = `docs/research/2026-12-v2-licence-register.md`; A0b design = `docs/research/2026-12-v2-a0b-harness-design.md`.
Anything without a source is marked UNVERIFIED.

## 0. Decisions this note makes

1. **Probe binding: PySide6** (not PyQt6). Register row 38: PySide6 is "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only".
   Register row 35 (owner text, PRIM §9 #50): PyQt is "not available under the LGPL", only GPL v3 or the
   Riverbank commercial licence. A scratch probe must not start a GPL-only path that a later shipping
   decision would have to unwind. Caveat (fyq814, 2026-12-06): the PyPI registry expression is
   "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only" with a null `license` field and no License classifier,
   while the Qt docs say "LGPLv3/GPLv3 and the Qt commercial license" and name no GPL-2.0 option. Row 38
   is CONFLICT on the GPL-2.0-only option (register §1 row 38; PRIM §9.6). No licence text for PySide6
   itself was located, so the probe still checks the installed package's LICENSE before any result is used.
   The legacy shell uses PyQt6 (`claude_sessions/gui_qt.py:76-79`, `:166-169`). A PyQt6 arm is a
   comparison only, if the owner asks for it, and is never shipped from a probe build.
2. **The probe never changes the product CSP.** `archeus/api/auth.py:41` stays as it is. Q2 runs under a
   test CSP in a scratch page only (section 3, Q2).
3. **No probe needs a product change.** Research adds no dependency and no product code
   (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:98-100`).
4. **Thresholds are written before any run.** Where a threshold is a proposal, it is marked PROPOSED and
   the owner confirms it (section 5). A run may not change a rule after it starts.

## 1. What the shell does today (evidence, not a commitment)

- `archeus/api/auth.py:41-42`: `CSP = "default-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'"`. No `'wasm-unsafe-eval'` (V2 row 10, `V2:75`).
- `claude_sessions/gui_qt.py:76-79` and `:166-169`: PyQt6 QtWidgets, QtWebEngineWidgets, QtWebEngineCore imports.
- `claude_sessions/gui_qt.py:177`: a named persistent `QWebEngineProfile('archeus', app)`.
- `claude_sessions/gui_qt.py:197` and `:294`: `QSystemTrayIcon`; the tray activation handler runs `show()` on Trigger.
- No `permission`, `MediaAudio` or `featurePermission` string in `gui_qt.py` (grep, checked here): the shell installs no
  media permission handler today. How a microphone request is shown to a user is therefore UNKNOWN.
- `pyproject.toml:81`: `gui = ["PyQt6", "PyQt6-WebEngine"]`, an optional extra.

## 2. Environment on this machine (read, not changed)

- Python 3.10.6, 64-bit (`py -c`). Windows 11 Home. The probe needs no other tool.
- Not present, checked by the skeleton and not installed: PySide6, PyQt6, QtWebEngine (see `facts()`).
- Not present: a scratch shell build, a vendored VAD bundle, a microphone capture test.
- CPU before this card: median 38 % across five samples; free RAM 10.5 GB (checked before the run).

## 3. The five probes

Each probe lists the question (V2:314-322), the probe, what it measures, and the rule. The rule is
written now, before any run. "Needs" lists what this machine does not have.

### Q1. Does QtWebEngine grant `getUserMedia` microphone access through a permission handler, and how is it shown?

- **Probe.** A scratch page in a scratch PySide6 window calls `navigator.mediaDevices.getUserMedia({audio: true})`
  on a button press only. A handler on the page's permission signal (`permissionRequested`, Qt 6.8+,
  register/survey S7) records the request and calls `grant()` or `deny()` on a second run. The
  microphone is open for at most 10 s per run, and only after the button press.
- **Measures.** Whether the signal fires for `MediaAudioCapture` (survey S8: non-persistent); the grant and deny
  outcome; audio frames seen by an AnalyserNode during a known tone played by the probe; whether a second
  request after restart asks again (the Qt page says it is not persistent); a screenshot of what the user sees.
  The binding's name for the signal and the class is recorded, not assumed (survey §7).
- **PASS:** the signal fires with `MediaAudioCapture`; `grant()` gives a live audio track with non-zero frames;
  `deny()` gives a `NotAllowedError` and no frames; the prompt or indicator is visible in the scratch window.
- **FAIL:** no signal fires for the request; or `grant()` yields no frames; or `deny()` still yields frames; or the
  request is re-asked with no user action after restart when it is documented as non-persistent.
- **INCONCLUSIVE:** no input device on the test machine; the binding does not expose the class; the scratch window cannot
  show a prompt. The result then does not answer "how shown to the user".
- **Needs:** PySide6 installed in a scratch venv (owner approval, Q-A below); a microphone on the test machine; owner
  approval for opening the microphone in a probe (Q-C).

### Q2. Does Silero WASM run under a test CSP with `'wasm-unsafe-eval'`, and at what cost?

- **Probe.** A scratch page served from a local scratch folder, with a `<meta http-equiv="Content-Security-Policy">`
  TEST CSP. Two arms: (a) `script-src 'self' 'wasm-unsafe-eval'`, (b) `script-src 'self'` (control, the product's
  shape). The VAD bundle (`@ricky0123/vad-web`) and the ONNX Runtime web files are vendored into the scratch folder
  (download needs owner approval, Q-B). The test CSP is never sent by the product server and `archeus/api/auth.py:41`
  is not edited.
- **Measures.** Console CSP violations (the directive named); whether WebAssembly instantiation is refused in (b) and
  allowed in (a) (MDN, survey S9: without the keyword WebAssembly is blocked); whether the model loads and emits speech
  start and end on a fixed 10 s WAV played by the probe; time to first VAD frame; process CPU and RAM while listening for
  60 s; the directive list needed beyond `script-src` (`connect-src`, `worker-src`, `img-src` as the console names them).
- **PASS:** arm (a) loads the model with no CSP violation, emits speech start and end on the fixed WAV, time to first frame
  under 1 s (PROPOSED), and mean process CPU under 10 % of total while listening (PROPOSED); arm (b) is blocked with a
  named `script-src` violation (the control confirms the blocker).
- **FAIL:** arm (a) still blocked, or a directive other than `script-src` must widen (the list is recorded and the
  verdict is FAIL for the product CSP as it is); or CPU or first-frame time above the PROPOSED limits.
- **INCONCLUSIVE:** arm (b) is not blocked (the MDN claim does not hold on this runtime; the control fails, so the whole
  question is re-read before any verdict); or the vendored bundle cannot be obtained without a network call the owner did
  not approve.
- **Needs:** approved download of the VAD bundle and ONNX Runtime web files into a scratch folder (Q-B); a browser that
  runs the page (QtWebEngine in the scratch window, same engine as Q1); a fixed test WAV made by the probe.

### Q3. Does the tray icon keep the ADR-0024 idle rule?

The rule is ADR-0024 item 2 (`docs/architecture/decisions/ADR-0024.md:13-14`, read 2026-12-06): "With no live execution,
no arriving change and no user input, the client schedules **zero** animation frames and runs **zero** animations.
Gated." The gate is those counts. CPU is a recorded measure only: no CPU number is a pass or fail condition.

- **Probe.** The scratch PySide6 window adds a `QSystemTrayIcon` with a plain icon and hides the main window. A
  wrapper installed before any page script counts, for 120 s of idle with the tray shown: `requestAnimationFrame`
  calls, running animations (`document.getAnimations()`), and repeating timers (`setInterval` calls and `setTimeout`
  chains that re-arm). The same counts are taken in a no-tray arm. Then hide and re-show the tray; the real Explorer
  restart is left to owner approval (`taskkill` of `explorer.exe` is NOT used).
- **Measures.** Animation frames scheduled while idle (count); running animations while idle (count); repeating timers
  while idle (count); process CPU delta against the no-tray arm (recorded, not gated); icon present after re-show; the
  tray's behaviour when `isSystemTrayAvailable()` is false.
- **PASS:** zero animation frames, zero running animations and zero repeating timers over 120 s idle with the tray shown;
  the icon is present after re-show.
- **FAIL:** any animation frame, running animation or repeating timer while idle; or the icon is lost after re-show.
- **INCONCLUSIVE:** the counter cannot be installed in the scratch page (the count is then unknown, not zero);
  `isSystemTrayAvailable()` is false on the test machine; the Explorer restart case was not run (named in the answer,
  not guessed).
- **Needs:** a PySide6 install (Q-A); the 120 s run in the foreground on this machine while the owner is not using it heavily.
  The ADR text is read; no owner confirmation of a number is needed.

### Q4. Can a Win32 global hotkey (`RegisterHotKey`) be bound from the shell, and what happens on a collision?

- **Probe.** The scratch window's thread registers `Ctrl+Alt+Shift+F24` (virtual key `VK_F24` = 0x87) with a NULL `hWnd`.
  F24 is chosen because no common application or Windows default uses it (survey §3.5: reserved keys are F12 and Windows-key
  combinations only). The collision is provoked by the probe itself: a second `RegisterHotKey` call with the same modifiers
  and key, from a second thread, while the first registration is held. The owner's own hotkeys are not touched; the probe
  unregisters both on exit. The probe presses the combination with `SendInput` only while its own window is focused, so the
  keystroke never reaches another application.
- **Measures.** Return value of the first and second registration; `GetLastError()` code of the failed one; whether `WM_HOTKEY`
  is delivered to the message loop of the thread that registered (NULL `hWnd`, survey S13); the cross-thread case
  (`RegisterHotKey` with a window created on another thread fails, survey S13); the shell's fallback when registration
  fails (it must not crash and must show the error).
- **PASS:** first registration succeeds; `WM_HOTKEY` arrives within 1 s of the probe's `SendInput`; the second registration
  returns zero and the code is recorded; the shell shows an error and keeps running; both registrations are released on exit.
- **FAIL:** the first registration fails on a free combination; `WM_HOTKEY` never arrives on the registering thread; or the second
  registration succeeds silently (two owners of one combination); or the shell crashes on collision.
- **INCONCLUSIVE:** another process already holds `Ctrl+Alt+Shift+F24` on the test machine (the probe then stops and records
  the holder's absence or presence, it does not kill anything); the exact collision code is not documented (survey: "typically"
  fails, UNKNOWN code). The code `1409` (ERROR_HOTKEY_ALREADY_REGISTERED in winerror.h) is UNVERIFIED here and is recorded only
  if the run returns it.
- **Needs:** a PySide6 install (Q-A) and an approved foreground run on this machine (Q-E). No install of a hotkey library.

### Q5. Packaging size and start-up cost.

- **Probe.** In a scratch venv (outside the repo, Python 3.10 as the product uses), install PySide6 and measure the installed
  size of the venv's Qt packages (not wheel size: survey §3.6). Start-up is measured as the time from process start to the
  scratch window first shown, cold (first start after reboot, or after clearing the Qt cache folder in the scratch profile) and
  warm (second start), three runs each, median reported.
- **Measures.** Installed size in MB of the PySide6 package folder and of the Qt libraries it loads; cold and warm start-up in
  seconds; whether the wheel set installs on Python 3.10 without a build step.
- **PASS (PROPOSED):** installed Qt footprint under 300 MB and warm start-up to a visible window under 3 s on this machine. *Footprint part superseded 2026-12-06 by owner answer A-A0C-1206b (`D:\Archeus\.collab\runs\owner-answers-r52.md` line 441); see the gate below. Kept as the record of the original gate for the earlier runs.*
- **Superseding gate (2026-12-06, owner answer A-A0C-1206b):** installed Qt footprint under 700 MB (raised from 300 MB, so PySide6 with WebEngine at 649.4 MB passes) and warm start-up under 3 s, unchanged. The 3 s limit has no owner answer of its own.
- **FAIL:** either limit above the PROPOSED value.
- **INCONCLUSIVE:** the install was not approved or did not finish; only one start was measured; the wheel set needs a build tool.
- **Needs:** approved install into a scratch venv (Q-A); owner confirmation of the two PROPOSED limits (Q-F).

## 4. What the probes need that this machine does not have

| Need | Probes | Status on this machine |
|---|---|---|
| PySide6 installed in a scratch venv outside the repo | Q1, Q2, Q3, Q4, Q5 | not installed (`facts()` reports it) |
| A scratch shell build (a `gui`-like window with the probe's own handlers) | Q1, Q3, Q4 | not built; the product shell is not touched |
| Vendored `@ricky0123/vad-web` and ONNX Runtime web files | Q2 | not downloaded |
| A microphone and an approved 10 s capture | Q1, Q2 | not opened |
| The ADR-0024 item 2 text | Q3 | read 2026-12-06 (`ADR-0024.md:13-14`); no longer needed |
| A foreground run window, owner aware | Q1, Q3, Q4 | not scheduled |

## 5. Owner questions, each with one recommendation

- **Q-A. Approve a PySide6 install into a scratch venv outside the repo (no product dependency; PySide6 wheel size UNVERIFIED, the PyQt6-Qt6 wheel is 77.9 MB, register row 37).**
  Recommendation: yes, PySide6 only. The legacy PyQt6 comparison only if you ask for it.
- **Q-B. Approve one download of the VAD bundle and ONNX Runtime web files into a scratch folder for Q2 (a network call, not a
  product change).** Recommendation: yes, pinned to the versions named in the survey (`@ricky0123/vad-web@0.0.31`,
  `onnxruntime-web@1.22.0`), no product CSP change.
- **Q-C. Approve opening the microphone for at most 10 s per run in Q1 and Q2, only after a button press, with the
  indicator visible.** Recommendation: yes; it is the only way to answer Q1 and Q2.
- **Q-D. Idle-invariant wording for Q3. ANSWERED by the ADR text (2026-12-06, fyq814).** ADR-0024 item 2 states zero
  animation frames and zero animations while idle, with no CPU number. Q3 now gates on those counts; the PROPOSED
  0.5 % CPU limit is removed and CPU is recorded only. No owner decision is needed unless the owner wants a CPU gate added.
- **Q-E. Approve a foreground run on this machine for Q1, Q3 and Q4 (run time estimated, not measured; the owner's
  own applications are not touched).** Recommendation: yes, run when the owner is not in a call, and only on this machine (no .24 server: it has no
  desktop session for the tray or the hotkey).
- **Q-F. Confirm the two PROPOSED Q5 limits: installed Qt footprint under 300 MB, warm start to visible window under 3 s.**
  Recommendation: keep them; they are a first gate, not a product budget.
  2026-12-07: the 300 MB footprint above is SUPERSEDED by the 700 MB gate at lines 147-148 (owner answer A-A0C-1206b); the old text is kept above.
- **Q-G. Decide the Qt binding for the product (owner item 97, `docs/research/T-1082-voice-shell-licences.md:313`).** The
  probe does not decide it. Recommendation: none until the probe reports; the register row 35 already says PyQt is GPL-only
  for an owner decision.

## 6. Conflicts and unknowns (for the record)

- PySide6 licence: CONFLICT on the GPL-2.0-only option (register row 38; PRIM §9.6). PyPI registry expression lists
  LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; the Qt docs list LGPLv3/GPLv3 and the commercial licence only. No PySide6
  licence file was read. The probe reads the installed LICENSE before use.
- PyQt6 licence: settled GPL v3 or commercial by owner text (register row 35, PRIM §9 #50); T1082:105 "the easy LGPL case" is
  a repo note that conflicts with it and is not used here.
- Binding names for `permissionRequested` and `QWebEnginePermission` in PySide6: UNVERIFIED; the probe records the name it finds.
- ADR-0024 item 2: read 2026-12-06 (`ADR-0024.md:13-14`). Zero animation frames and zero animations while idle is the gate for Q3.
- Error code of a hotkey collision: UNVERIFIED (survey §3.5, `1409` from winerror.h not checked against a source here).
- Tray behaviour when the Explorer shell restarts: UNKNOWN (no source); answered only if the owner approves a real restart.

## 7. Estimate (for the record)

Hours, to build the real probes after this card: low 6 / likely 10 / high 16 (install and vendoring, five scratch runs,
the owner's run window). This card: low 1.5 / likely 2.5 / high 4.

## Run (2026-12-06, card fyq826)

Phase A0 probes run on this PC against the rules above, without editing them. Results and verdicts (by the rule lines
quoted there): `docs/research/2026-12-v2-a0c-probe-results.md`. Summary: Q3 PASS (page counters zero over 120 s, tray and no-tray);
Q4 INCONCLUSIVE (second registration returns 1409; the WM_HOTKEY delivery leg was not run); Q5 FAIL on footprint (PySide6 6.12.1
folder 646.4 MB against the 300 MB PROPOSED limit; warm start 0.911 s, PASS). Q1 and Q2 not run (later cards).
