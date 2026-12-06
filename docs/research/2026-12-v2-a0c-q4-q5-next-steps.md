# V2-A0c Q4 and Q5: what would settle them (card fyq893)

Status (card fyq901, 2026-12-06): owner answer A-A0C-1206b (`D:\Archeus\.collab\runs\owner-answers-r52.md` line 441) raises the desktop shell footprint limit to 700 MB, so Q5 is PASS under that limit (649.4 MB); Q4 may take window focus for one supervised run of about 1 minute, not yet run, Q4 stays INCONCLUSIVE. The options below are kept as written.

Date: 2026-12-06. Phase A0, docs only. No run, no download, no code. No verdict and no measured number is changed here.
Every proposal below is for the owner to decide. Nothing is applied.

Sources read (this worktree, base 1f28cf3a):
- `docs/research/2026-12-v2-a0c-probe-results.md` (answer table and per-probe sections; line numbers below are this file's current numbering).
- `docs/research/2026-12-v2-a0c-q2-results.md` (Q2 sections; cited only where Q5 options touch the browser path).
- `docs/research/2026-12-v2-a0c-probe-design.md` (the rules for Q4 and Q5, sections 3 and 5).
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` lines 127-128 (A0c "does not commit Archeus to Qt") and line 373 (option B CSP and runtime).

Note on line numbers: the record quotes older line numbers for some lines (for example "Q4 ... lines 40-62"). Where they differ, the citations below use the current file numbering.

---

## Q4. Hotkey collision: INCONCLUSIVE

### (1) What was inconclusive (quoted from the record)

- Verdict, probe-results.md line 77-81 (current numbering): "Verdict: INCONCLUSIVE." The reason given: "The WM_HOTKEY-after-SendInput leg was NOT run, so PASS cannot be shown. No FAIL line was observed (no FAIL condition was tested either: "no WM_HOTKEY on the registering thread" needs the press). Verdict: INCONCLUSIVE."
- The reason the key was not pressed, same section: "The brief forbids the probe taking focus, and a keystroke sent without focus goes to the owner's active application. The run did not send any key."
- Measured in the run (probe-results.md lines 71-75):
  - first `RegisterHotKey(NULL, 1, ...)`: OK, last error 0;
  - second `RegisterHotKey(NULL, 2, ...)` on the same thread: FAILED, `GetLastError()` = 1409;
  - second call from a second thread while id 1 is held: FAILED, 1409;
  - `WM_HOTKEY` in 2 s with nothing pressed: none (expected, not evidence);
  - `UnregisterHotKey(NULL, 1)`: OK.
- The PASS line (design note, probe-design.md lines 129-130): "PASS: first registration succeeds; WM_HOTKEY arrives within 1 s of the probe's SendInput; the second registration returns zero and the code is recorded; the shell shows an error and keeps running; both registrations are released on exit."

Which clauses are met and which are not:

| PASS clause | Status in the record |
|---|---|
| first registration succeeds | met (probe-results.md line 71) |
| WM_HOTKEY arrives within 1 s of SendInput | NOT run (no key sent) |
| second registration returns zero, code recorded | met (1409, line 72-73) |
| shell shows an error and keeps running | NOT run. The fallback UI is listed as "Not run" (line 86-87) |
| both released on exit | met (`UnregisterHotKey` OK, line 75) |

So one press alone does not make a PASS under the rule as written. The fallback UI clause is also open. This matters for the proposal in (3).

### (2) The single measurement that would settle it

One foreground run of the scratch window on this PC, one minute long:

1. The probe registers `Ctrl+Alt+Shift+F24` (MOD_CONTROL | MOD_ALT | MOD_SHIFT, VK_F24 = 0x87) on the main thread with a NULL `hWnd`, as in the run already done.
2. The probe window takes focus (granted by the owner, see "needs").
3. The probe sends the combination once with `SendInput`.
4. The probe records the time from `SendInput` to the first `WM_HOTKEY` seen by the Qt native event filter. Rule: within 1 s = leg met.
5. The probe shows its fallback error for the second registration (the shell UI clause) and records a screenshot of that window.
6. Both registrations are released on exit (already known to work).

F24 is used because the design note says no common application uses it (probe-design.md line 120-121). The rule "does not kill anything" for other holders stays as written.

Why this is the single measurement: it closes the only open WM_HOTKEY leg and the shell-fallback clause in one run. The cross-thread window case (probe-results.md line 86-87) is a separate question and is not needed for the PASS line as written.

### (3) What it needs

- **Owner OK to take focus for the probe window** for about one minute. This is the conflict. The design note (probe-design.md line 123-124) says the press happens "only while its own window is focused". The A0c card brief for this run said the probe must not take focus. The record applies the brief (probe-results.md line 83-84). The owner must say which rule holds for this one run. Design Q-E (probe-design.md line 175-177) already recommends a foreground run "when the owner is not in a call".
- **A device**: this PC, a keyboard. No second machine is needed. The .24 server has no desktop session (probe-design.md line 176-177), so it cannot run this.
- **A run**: one foreground run, about one minute plus start-up, under the load gate (median CPU under 60 %, free RAM over 4 GB, as in the record's deviation 5).
- **Owner's active windows**: F24 is not used by normal apps, but the owner should be away from the keyboard during the run, or the focus must be the scratch window alone.

### (4) Pass and fail rule (PROPOSAL for the owner, not applied)

Keep the design note's PASS and FAIL lines (probe-design.md lines 129-132) word for word. Add one clarification so a single run can reach a verdict:

- **PROPOSED clarification:** the shell-fallback clause ("the shell shows an error and keeps running") is judged by the same run's screenshot and log. If the owner accepts that one run is enough, the verdict after the run is PASS when all five clauses hold, and FAIL when any FAIL line holds (`WM_HOTKEY` never arrives on the registering thread; or the second registration succeeds; or the shell crashes on collision).
- If the owner does not grant focus, the verdict stays INCONCLUSIVE. Nothing else changes.

### Recommendation Q4 (proposal for the owner)

Approve one foreground run as in (2), with the scratch window focused for about one minute, the owner away from the keyboard, and the PASS line applied as written plus the clarification above. Until then the verdict stays INCONCLUSIVE.

Partial check that needs no focus and no key (optional, for the owner to approve as a separate step): post `WM_HOTKEY` to the registering thread with `PostThreadMessageW` (id 1). This shows the message loop and the Qt native event filter deliver the message. It does NOT prove the OS path from a key press, so it cannot satisfy the PASS line and does not change the verdict.

### Open item: code 1409

- The design note marks 1409 (ERROR_HOTKEY_ALREADY_REGISTERED) UNVERIFIED (probe-design.md line 135-136; probe-results.md line 89-90).
- This card did not check it: no download was allowed. The cheap check is a local read of `winerror.h` from a Windows SDK on this PC, if one is installed. UNVERIFIED in this card.

---

## Q5. Footprint 649.4 MB against the 300 MB limit: FAIL

### (1) Where 649.4 MB comes from (as the record states it)

- Install: `pip install PySide6==6.12.1` into the scratch venv (probe-results.md line 93).
- PySide6 folder: 646.4 MB. Subfolders: resources 101.4 MB, translations 59.5 MB, qml 18.9 MB, plugins 18.5 MB, metatypes 14.4 MB; the rest in top-level DLLs (probe-results.md line 98).
- Largest DLLs: Qt6WebEngineCore.dll 194.8 MB; opengl32sw.dll 19.7 MB; avcodec-63.dll 13.5 MB (line 99).
- shiboken6 folder: 3.0 MB. Total: 649.4 MB (line 100-101).
- Loaded modules, measured in the child and its QtWebEngineProcess: 255.9 MB, 37 distinct venv files (rerun table, fyq853; in the current file the Q5 rerun section). The record says this is about 40 % of the 646.4 MB folder.
- Verdict (line 110-111): "FAIL: either limit above the PROPOSED value." Footprint 646.4 MB is above 300 MB. Warm start 0.911 s (first pass) and 1.147 s (rerun median, load finished) pass the 3 s limit.

What the 649.4 MB is NOT: the record contains no model file size. The Silero model and the VAD bundle are not in this number. The model is loaded by the page at run time, and the record gives only its load time ("Model load 591 ms", `2026-12-v2-a0c-q2-results.md` line 234), never its size. So no model change can move the 649.4 MB figure.

### (2) Options to get under 300 MB, each with its cost

Arithmetic uses only the numbers above. "UNVERIFIED" means the record does not say what the folder is used for.

| Option | Effect on the 646.4 MB folder | Source | Cost and risk |
|---|---|---|---|
| Smaller or quantised model | none. The model is not in the 649.4 MB total | record has no model size; UNVERIFIED for the model size | Does not change Q5. Only helps the browser VAD path (option B, V2 line 373) download or bundle size, which is a different question |
| Lazy loading | none on the installed size (the limit is on the installed folder, probe-design.md line 147 "installed Qt footprint") | probe-design.md line 147 | Loaded modules are 255.9 MB, already under 300 MB. Lazy loading would only pass if the limit is changed to a loaded-footprint measure. That is a rule change and needs owner approval (design Q-F, line 178-179) |
| Separate process | none on the installed size. The renderer is already a separate process (Q2 results, fyq857 section: `QtWebEngineProcess` renderer) | q2-results.md fyq857 section | No footprint gain. Helps memory only (peak working set 190.8 MB, probe-results.md Q5 rerun) |
| Drop the WebView (QtWebEngine) | removes Qt6WebEngineCore.dll 194.8 MB. Remaining: 646.4 - 194.8 = 451.6 MB, still above 300 MB | probe-results.md line 99 | Alone, not enough. Also removes the browser route for option B, so the Q2 PASS (run in QtWebEngine) and Q1 would no longer apply. Probe-results line 140-141: "A slimmer Qt set (dropping the WebEngine path) is not a probe in this card" |
| Drop WebView and the WebEngine resource files | UNVERIFIED which of the 101.4 MB resources folder belongs to WebEngine. If all of it did: 451.6 - 101.4 = 350.2 MB, still above 300 | probe-results.md line 98 | Still above 300 MB. Needs a file-by-file check, not done here |
| Drop translations (59.5 MB) as well | 350.2 - 59.5 = 290.7 MB, under 300 MB, but only if all earlier removals hold | probe-results.md line 98 | UNVERIFIED that the shell needs no Qt translations; that is a shipped-UI question for the owner |
| Install a split Qt package (PySide6-Essentials without the WebEngine addon) | UNVERIFIED here: PySide6 publishes split wheels, and WebEngine is believed to be in the addons wheel. Not checked against the package in this card | not in the record | One scratch install of the Essentials package: needs a new owner approval, because Q-A (probe-design.md line 165-166) approves PySide6 only |

Summary of what the record supports: the single largest item is Qt6WebEngineCore.dll (194.8 MB). Removing it alone leaves 451.6 MB. Getting under 300 MB needs both the WebEngine removal and a large share of the other folders, or a split install. The record does not show that this is possible without losing features, so every option except "keep the limit and accept FAIL" carries a product choice.

### (3) Recommendation Q5 (proposal for the owner, not applied)

Keep the 300 MB limit as the first gate (design Q-F, probe-design.md line 178-179, owner to confirm). Then choose one:

- **A. Accept FAIL for a Qt shell** and decide the shell path first. The probe does not commit Archeus to Qt (V2 line 127-128). Option A (native sidecar, V2 line 372, "(A) native sidecar") is not on the Qt path in the record, so the FAIL does not block it.
- **B. Measure a slimmer Qt set** only if the owner chooses a Qt shell with a browser route dropped or reduced. First step: one scratch install of the split Essentials package (new approval) and one footprint measure, with the same rule. No change to the 300 MB limit.

The record does not support a quantised or smaller model as a Q5 fix. Lazy loading and a separate process do not change the installed size; a loaded-footprint limit would pass (255.9 MB) but that is a rule change for the owner, not a probe result.

---

## Estimate (card fyq893)

Docs only. Low 0.5 h / likely 1 h / high 1.5 h. Active time about 0.7 h.

## Not done in this card

- No probe run, no install, no download, no code change, no verdict change.
- The 1409 code was not checked against a Microsoft source (no download allowed).
- The WebEngine file list inside the 101.4 MB resources folder was not checked.
- No owner answer exists for any proposal above. Each one waits for the owner.
