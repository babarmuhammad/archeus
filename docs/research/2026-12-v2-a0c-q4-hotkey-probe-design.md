# V2-A0c Q4 hotkey probe design: settle the collision question

Date: 2026-12-07. Card fyq1153, phase A0, kind docs.
**DESIGN ONLY. NOT RUN.** No probe was run, no Qt or PySide6 imported, no key sent, no hotkey registered, no hook installed,
no microphone opened, no network. Written from the repository notes only (no web fetch). Running it needs owner approval (question Q68
in `D:\Archeus\.collab\runs\owner-questions-r55.md`).

Inputs: `docs/research/2026-12-v2-a0c-probe-results.md` (Q4, lines 69-91), `docs/research/2026-12-v2-a0c-probe-design.md` (Q4, lines 117-137),
`docs/research/2026-12-v2-a0c-q4-q5-next-steps.md` (the single measurement, lines 42-80), `docs/research/2026-12-v2-a0c-survey.md` (section 3.5, S13),
`docs/research/2026-12-pv5-tray-hotkey-design-note.md` (risks a-c, PV5-Q3), `docs/research/2026-12-pv16-desktop-shell-probe-note.md` (section 2e).
Rows: PV-5 (tray and push-to-talk hotkey, parked, needs PV-16 Q4) and PV-16 (desktop shell probe, V2-A0c, dated report).

## 1. Why Q4 is INCONCLUSIVE (from the results file only)

- Verdict line, `probe-results.md` line 83: "The WM_HOTKEY-after-SendInput leg was NOT run, so PASS cannot be shown. No FAIL line was
  observed (no FAIL condition was tested either: "no WM_HOTKEY on the registering thread" needs the press). Verdict: INCONCLUSIVE."
- Reason the press was not sent, line 85-86: "The brief forbids the probe taking focus, and a keystroke sent without focus goes to the
  owner's active application. The run did not send any key."
- Measured, lines 73-81: first `RegisterHotKey(NULL, 1, ...)` OK; second returns zero with code 1409 on the same thread and from a second
  thread; `WM_HOTKEY` none in 2 s with nothing pressed (which is expected, so not evidence).
- Not run, line 88-89: the cross-thread window case and the shell fallback UI.
- Open, line 91: the 1409 code is not checked against a Microsoft source.

So two things are missing: the delivery leg (a real key press reaches the registering thread within 1 s), and the shell fallback.
Both need one key press while the probe window has focus. That is the conflict the owner has to settle.

## 2. What the Win32 notes give (cited, not re-fetched)

Source for all RegisterHotKey facts: survey section 3.5, S13 (learn.microsoft.com nf-winuser-registerhotkey, read 2026-12-03).
These are VENDOR-CLAIM in the repository notes.

| Fact | Status | Source |
|---|---|---|
| With `hWnd` NULL, WM_HOTKEY is processed in the message loop of the calling thread | VENDOR-CLAIM | survey 90 (S13) |
| Registering a hot key against a window created on another thread fails | VENDOR-CLAIM | survey 91 (S13) |
| Collision: "typically" fails when the keystrokes are already registered; some OS hotkeys may be overridden when an app window is foreground | VENDOR-CLAIM ("typically") | survey 92 (S13) |
| F12 (debugger) and Windows-key combinations are reserved | VENDOR-CLAIM | survey 93 (S13) |
| Application ids 0x0000 to 0xBFFF | VENDOR-CLAIM | survey 94 (S13) |
| Failure: return zero, `GetLastError` gives the code; collision codes not listed on the page | UNKNOWN code | survey 95 (S13) |
| Code 1409 (believed ERROR_HOTKEY_ALREADY_REGISTERED in winerror.h) | UNVERIFIED (not checked against a source here; this run returned it) | probe-results 91 |

The survey does not cite any Microsoft page for `SetWindowsHookEx` or `WH_KEYBOARD_LL`. The low-level hook facts below are therefore
UNVERIFIED here and must be checked on the Microsoft page before any build depends on them.

## 3. Option A (chosen): RegisterHotKey

- Calls: `RegisterHotKey(NULL, id, MOD_CONTROL|MOD_ALT|MOD_SHIFT, VK_F24)`, `UnregisterHotKey(NULL, id)`, a Win32 message loop on the
  registering thread (`GetMessage`/`PeekMessage` on the thread queue, WM_HOTKEY = 0x0312 with `wParam` = id).
- Combination: Ctrl+Alt+Shift+F24 only (as in the earlier run). F24 is in no common app and no Windows default (survey 3.5: reserved
  keys are F12 and Windows-key combinations only). No other combination is tried, so the probe cannot take a combination the owner uses.
- Trade-off: no keystroke sees anything but the registered combination; no hook; the OS does the matching; it is the design the PV-5 note
  already chose (PV5-Q3). Cost: it only reports the combination it registered, and its collision behaviour is "typically" (not fixed).

## 4. Option B (not chosen): low-level keyboard hook

- Calls: `SetWindowsHookEx(WH_KEYBOARD_LL, ...)` on a thread with a message loop, `CallNextHookEx` in the callback,
  `UnhookWindowsHookEx` on exit. UNVERIFIED facts: the hook sees every key, system-wide, and Windows removes a hook whose callback is slow.
- Trade-off: it detects a combination without registering it, so a collision cannot "fail" in the RegisterHotKey sense. But it sees every
  keystroke on the PC. PV-5 risk (b) calls this "a keylogger shape and must not be used", and PV5-Q3 rejects any global key listener.
- Decision in this design: option B is not used and not probed. If the owner ever asks for a collision answer that A cannot give, the
  hook needs its own design note first.

## 5. The probe (smallest run that can give PASS or FAIL)

Steps, in order, one foreground run of about 1 minute plus start-up:

1. Load gate (repo rule): CPU 5 samples 2 s apart, median under 60 %; free RAM over 4 GB. Otherwise stop, record, send nothing.
2. Owner check: the owner confirms away from the keyboard and not in a call, and that the run is approved. The probe reads no input
   device at any step.
3. Register id 1 on the main thread (NULL hWnd). Record return value and `GetLastError` after a failure only.
   - If it FAILS: another process holds F24 (or the combination is reserved). Stop. Verdict INCONCLUSIVE with the holder's absence or
     presence recorded. Nothing is killed, nothing else is tried.
4. Collision, no key pressed: call `RegisterHotKey(NULL, 2, same)` from the main thread, then again from a second thread while id 1 is held.
   Record both return values and codes. Expected: zero and 1409 (UNVERIFIED code, recorded as returned).
5. Focus and delivery (the only key press). Only if steps 3-4 gave the expected result:
   a. Show the scratch window, call `SetForegroundWindow` on it. Read `GetForegroundWindow()`. If it is not the scratch window: send
      nothing, verdict INCONCLUSIVE ("focus not granted"). No retry loop.
   b. Record QPC time T0, call `SendInput` once with Ctrl, Alt, Shift down, F24 down, F24 up, Shift/Alt/Ctrl up.
   c. Wait up to 2 s for WM_HOTKEY with wParam = 1 on the registering thread (Qt native event filter or the message loop). Record T1 - T0.
      Rule: within 1 s = delivery leg met.
6. Fallback clause: the scratch window shows the registration error for id 2 and keeps running (no crash). Take one screenshot of that
   window only (not the desktop), and log it.
7. Cleanup in a `finally`: `UnregisterHotKey(NULL, 1)` (check return value, do not read `GetLastError` after success); id 2 is
   unregistered only if it was registered (it was not, so no call). Process exit releases any remaining registration. Verify by a
   second `RegisterHotKey` on id 1 from a new process that succeeds (then unregister it). No hook is installed, so nothing to remove.
8. Write evidence (section 6), then exit with code 0 and a verdict line.

Time limits: step 5c waits 2 s; whole run hard-stops at 60 s (the probe exits itself; a hung run is killed by its own PID only).

## 6. Evidence written (scratch folder, not the repo)

- `q4_hotkey.json`: combination, both registration return values and codes, the `GetForegroundWindow` handle before SendInput (process
  name and window title of the probe only), T1 - T0, the id of WM_HOTKEY received, the fallback result, cleanup return values, CPU and
  RAM before the run, and the verdict string.
- `q4_hotkey.log`: one line per step, with timestamps.
- `q4_fallback.png`: screenshot of the probe window only.
- No keystroke log, no other window titles, no screenshot of the desktop, no user names or paths in the files.

## 7. PASS and FAIL rule

The rule is the design note's rule, unchanged (`2026-12-v2-a0c-probe-design.md` lines 129-132):

- **PASS:** first registration succeeds; `WM_HOTKEY` arrives within 1 s of the probe's `SendInput`; the second registration returns
  zero and the code is recorded; the shell shows an error and keeps running; both registrations are released on exit.
- **FAIL:** the first registration fails on a free combination; `WM_HOTKEY` never arrives on the registering thread; the second
  registration succeeds silently; or the shell crashes on collision.
- **INCONCLUSIVE:** another process holds F24 (step 3); focus not granted (step 5a); the owner stops the run; the load gate fails.

The next-steps note proposes one clarification (judge the fallback by the same run's screenshot and log). That is a proposal for the
owner, not part of this rule. Owner question Q68 covers both the run and whether the clarification is accepted.

## 8. What the probe must never do

- Steal a combination the owner uses: only F24, and no other combination is tried. If F24 is held, stop; do not kill the holder.
- Leave a hook installed: option B is not used. Any future hook must be removed in a `finally`.
- Open the microphone: the probe does not import an audio library, does not open an input device, and its window requests no audio.
- Keep a key listener: the only key input is the one `SendInput` (sent to the system, not read back), and no `pynput`, `keyboard`
  or similar package is installed.
- Send a key without foreground: step 5a is a hard gate.
- Run while the owner is in a call or at the keyboard, or above the load gate.
- Touch other registrations, other windows, the owner's active application, or any file outside the scratch folder.

## 9. Ceiling and what stays open

- Without a key press (step 5 skipped) the highest verdict is INCONCLUSIVE. `PostThreadMessageW` WM_HOTKEY to the registering thread can
  show the message loop works but does not prove the OS path (next-steps note line 77), so it cannot give PASS.
- The cross-thread window case and the shell fallback UI are not required for the PASS line as written; the fallback clause is covered
  by step 6 only.
- Code 1409 stays UNVERIFIED until a Microsoft source is read in a later card (no web fetch in this one).
- Runs on this PC only. The .24 server has no desktop session, so it cannot run this probe (probe-design line 176-177).

## 10. Estimate (design only)

Probe code: low 1 h, likely 2 h, high 3 h (not run). Owner time: about 5 minutes plus a 1-minute supervised run.
