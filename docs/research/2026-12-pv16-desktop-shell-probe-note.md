# PV-16 design note: desktop shell probe (V2-A0c) plan

Status: **DRAFT, not accepted.** Design note only. No code, no tests, no build, no install. Nothing here authorises a V2 production phase, a push, or a change to the backlog row. Owner questions PV16R-Q1 to PV16R-Q5 are open; each has one recommendation, and a recommendation is not a decision.

Base: branch `pv20-int36` at `174a73e3`, read in the card worktree `pv20-fyq650` (created from that SHA). Every file:line below was opened on this base unless the row says it is taken from the A0c survey. Short paths are under `claude_sessions/` or `archeus/` where a full path is not given.

**Row chosen: PV-16 (V2-A0c, desktop shell probe).** Why: PV-16 is class R (research), it is marked ready-to-research in the V2 backlog (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:495`), and the r64 audit verdict is STALE-STATUS with blocker BLOCKED-DECISION on LIC-G2 (`docs/research/2026-12-v2-row-status-audit-r64.md` section 2). The audit maps PV-1, PV-13, PV-18, PV-23 and PV-28 to a note or survey on file, and every class R row has one under the audit's own mapping. PV-16 is the one whose only file is the A0c survey, an input that records what can be known without a probe and states "No candidate is recommended" (`docs/research/2026-12-v2-a0c-survey.md:119`). The probe's dated report, which the row asks for, does not exist yet. Among the R rows that lack a probe report, PV-16 has the fewest open owner ids: one (LIC-G2, index:183), against two for PV-18 (LIC-G1 and LIC-G4).

## 1. What PV-16 asks

**Row text (line 495):** "Desktop shell probe (§3.3)", phase V2-A0c, prerequisites "—", class R, acceptance "dated report answering §3.3", status "ready-to-research".

**Design (`ARCHEUS_V2_ASSISTANT_LAYER.md:314-327`, section 3.3)** asks five questions, answered "in a scratch build, never the product CSP or the product shell":

1. Does QtWebEngine grant `getUserMedia` microphone access through a permission handler, and how is that shown to the user?
2. Does Silero WASM run under a test CSP that has `'wasm-unsafe-eval'`, and at what cost?
3. Does `QSystemTrayIcon` meet the idle invariant? [I]
4. Can a Win32 global hotkey (`RegisterHotKey`) be bound from the shell, and what happens on a collision? [I]
5. Packaging size and start-up cost.

**Output (`:326`):** whether Qt is suitable for A1 option B, A3a and the tray. Alternatives are noted, not chosen. The legacy Qt shell is "evidence, not a commitment" (`:326-327`).

**Ordering the row sets:** research "may run at any time, including before P26, adds no dependency and no product code" (`:98-100`). The A0c entry (`:125-128`) has no prerequisite line. The backlog row lists "—" (`:495`). The only prerequisite line with P26 is the A1 entry: "Prerequisites: P26; A0a reported; A0c reported if XR-4 picks option B" (`:134`). Nothing states that P26 binds the A0c probe, but the A0c entry should say so. Recorded as PV16R-Q1.

## 2. What the repo already has (base 174a73e3)

### 2a. Shell and binding

| Fact | Where | Note |
|---|---|---|
| `gui` extra lists PyQt6 and PyQt6-WebEngine | `pyproject.toml:81` | optional extra; the binding is not in the base install |
| PyQt6 imports in the shell | `claude_sessions/gui_qt.py:76-79`, `:166-169` | QtWidgets, QtWebEngineWidgets, QtWebEngineCore, QtGui, QtCore |
| Tray icon created | `claude_sessions/gui_qt.py:197` (`QSystemTrayIcon(plain, app)`) | the tray exists today |
| Tray activation handler | `claude_sessions/gui_qt.py:294` | click on the tray icon shows the window |
| Import check for the binding | `archeus/cli/gui.py:230-233` | prints an install hint when PyQt6 or WebEngine is missing |
| Optional-import comments | `claude_sessions/config.py:106-109`, `claude_sessions/gui.py:756` | PyQt6 "is optional"; plain installs never import it |

### 2b. Microphone permission (probe Q1)

- Not found: any permission handler, `featurePermission`, `permissionRequested` or `MediaAudio` in `claude_sessions/gui_qt.py` (grep on base, no hit). The shell installs no permission handler today.
- The Qt documentation facts (signal `permissionRequested` since 6.8; `MediaAudioCapture` is not persistent; grant and deny) are VENDOR-CLAIM in `docs/research/2026-12-v2-a0c-survey.md:52-54` (sources S7, S8, read 2026-12-03). They are not re-read here.

### 2c. Browser VAD and the CSP (probe Q2)

- `archeus/api/auth.py:41-42`: `default-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'`. No `'wasm-unsafe-eval'`.
- V2 names the same CSP as the XR-4 option B cost (`ARCHEUS_V2_ASSISTANT_LAYER.md:373-374`). XR-4 is OPEN (`:369`), STALE-LABEL: ANSWERED, placement A (owner-answers-r59.md:43 item 6).
- Not found: any scratch CSP test, any Silero WASM load in the repo. [STALE at bfff19d9, 2026-12-11 (fyq1435): the repo now has a Silero VAD run in QtWebEngine under a test CSP (`tools/v2_research/a0c_run/q2_run.py:1`) and tests pinning the Q2 arm CSPs (`tests/v2_research/test_fyq1393_a0c_rows.py:37-38`).]

### 2d. Tray and idle invariant (probe Q3)

- ADR-0024 item 2: "With no live execution, no arriving change and no user input, the client schedules **zero** animation frames and runs **zero** animations. Gated." (`docs/architecture/decisions/ADR-0024.md:13-14`). This text is about the client's animation, not about a tray icon. The survey says the tray test has no written pass line (`2026-12-v2-a0c-survey.md:126`).
- Not found: a tray-specific idle pass line in any ADR or test on base.

### 2e. Global hotkey (probe Q4)

- Not found: `RegisterHotKey`, a global hotkey or a hotkey handler in `claude_sessions/gui_qt.py` or `archeus/cli/gui.py` (grep on base, no hit).
- The Win32 facts (NULL hWnd thread rule, cross-thread failure, collision "typically" fails, F12 and Windows-key reserved) are VENDOR-CLAIM in the survey, `2026-12-v2-a0c-survey.md:90-95` (source S13).

### 2f. Packaging (probe Q5)

- Wheel sizes only, from the registry: PyQt6-Qt6 77,883,468 bytes; PyQt6-WebEngine 265,731 bytes (`2026-12-v2-a0c-survey.md:102-103`, S3, S4). Installed size is not stated in any source (UNKNOWN in the survey).

### 2g. Licence gate (not a probe question, but it sits on the row)

- Licence register row 35: PyQt6 bindings, status CONFLICT, cites PV-16 (V2:495), A1 option B (V2:134), A3a prerequisite (V2:179) and owner item 97 (`docs/research/2026-12-v2-licence-register.md:87`). [STALE-LABEL fyq1037: row 35 is CLEAR now, settled 2026-12-06 by the owner text (2026-12-v2-licence-register.md:90).]
- Repo note calls the installed toolkit "the easy LGPL case (F23)" (`docs/research/T-1082-voice-shell-licences.md:105`); the same file calls PyQt6 "GPLv3 or commercial [?]" (`:149`). The survey shows the two claims are about different packages (PyQt6 bindings GPL-3.0-only by registry; PyQt6-Qt6 libraries LGPL v3), `2026-12-v2-a0c-survey.md:46`.
- Owner item 97 is at `docs/research/T-1082-voice-shell-licences.md:313`: keep `gui = PyQt6` or swap to PySide6.
- LIC-G2 in the owner index: `docs/research/2026-12-v2-owner-decisions-index.md:183`, one recommendation (adopt PySide6 with an LGPL notice and a relink path), labelled as the researcher verdict and not verified.

### 2h. Not found on base

- A dated probe report for PV-16 under `docs/research/` (the A0c survey is a pre-probe input).
- Any measurement of Q1 to Q5. The survey marks every measured answer UNKNOWN (`2026-12-v2-a0c-survey.md:124`, `:145`).
- A tray or hotkey threat-model entry (see the r64 audit, section 3.1 item 4).

## 3. Options and trade-offs

**Option A: probe now, on the binding already in the `gui` extra (PyQt6), in a scratch build; licence stays a separate gate.**
- For: needs no owner answer to run; adds no dependency to `pyproject.toml` (the extra already lists it); Q1, Q3, Q4 and Q5 test QtWebEngine, Win32 and Qt tray behaviour that is largely the same across bindings.
- Against: the binding may not ship (LIC-G2). If PySide6 is chosen, Q1 (signal name and grant API) and Q4 (shell thread) must be repeated, because the binding exposure is UNKNOWN (`2026-12-v2-a0c-survey.md:55`).

**Option B: wait for LIC-G2, then probe only the chosen binding.**
- For: one probe run, no repeat.
- Against: ties a measurement to a licence ruling that the probe does not need. The r64 audit reads PV-16 as blocked on that item; this option keeps that reading.

**Option C: probe both bindings in two scratch builds.**
- For: no repeat later.
- Against: twice the scratch work for an answer that Option A gets from one build plus a rerun if needed.

**Option D: skip Qt and test tray and hotkey with direct Win32 calls.**
- Against: the row asks whether Qt is suitable. Answering a different question does not meet the acceptance line.

## 4. Recommendation

**Option A.** Write the dated probe report from one scratch build on the PyQt6 binding already named in `pyproject.toml:81`, answering the five questions of section 3.3 in order, with the pass lines fixed before the run (PV16R-Q3). Keep the product CSP (`archeus/api/auth.py:41-42`) and the product shell unchanged. Before the scratch build, check the load per the user CLAUDE.md: CPU load (about 60 % or less), free RAM (about 4 GB or more) and running heavy processes of ours. If short, stop and report; do not launch at low priority to get around it. If LIC-G2 later picks PySide6, repeat Q1 and Q4 in that binding and record the signal and class names used. This reading says research is not blocked by LIC-G2; the licence gate applies before any production phase. That differs from the r64 audit verdict BLOCKED-DECISION for the row. The owner decides which reading holds (PV16R-Q2).

## 5. Owner questions

Ids are new (no PV16 or PV16R id exists in `docs/research/`; checked on base). Each has one recommendation.

- **PV16R-Q1.** Does P26 bind the A0c probe? The A0c entry has no prerequisite line (`ARCHEUS_V2_ASSISTANT_LAYER.md:125-128`), the backlog row says "—" (`:495`), and research "may run at any time, including before P26" (`:98-100`); only the A1 entry names P26 (`:134`). Recommendation: no; the probe may run before P26, and the A0c entry should say so in one line.
- **PV16R-Q2.** Does the licence gate (LIC-G2, index:183) block the probe, or only a production phase? Recommendation: it blocks only a production phase; run the probe on the PyQt6 binding already in the `gui` extra now (Option A), and repeat Q1 and Q4 if PySide6 is chosen later.
- **PV16R-Q3.** What is the pass line for the tray idle test (probe Q3)? ADR-0024 item 2 (`ADR-0024.md:13-14`) speaks of animation frames, not a tray icon. Recommendation: fix a tray-specific line before the run (zero wake-ups and zero CPU-time growth over a fixed idle window with no execution, measured on the owner's Windows build), cite ADR-0024 item 2 for the principle, and have the owner confirm the wording.
- **PV16R-Q4.** What does the Q2 scratch CSP change? Recommendation: add `'wasm-unsafe-eval'` to `script-src` only, in the scratch build, record every other directive the runtime asks for, and leave `archeus/api/auth.py:41-42` unchanged until XR-4 is decided (`ARCHEUS_V2_ASSISTANT_LAYER.md:369`).
- **PV16R-Q5.** Does the A0c survey (`docs/research/2026-12-v2-a0c-survey.md`) count as the PV-16 dated report? Recommendation: no; it stays the input, and the probe writes a new dated report that answers section 3.3 (the row's acceptance line asks for "dated report answering §3.3").

## 6. Corrections to other documents (recorded, not made)

- Backlog row PV-16 (`ARCHEUS_V2_ASSISTANT_LAYER.md:495`) lists prerequisites "—" and the A0c entry (`:125-128`) has no prerequisite line, while the A1 entry (`:134`) names P26 and A0a. Covered by PV16R-Q1.
- Survey section 5 and the r64 audit (section 3.2 item 3) read PV-16 as blocked by owner item 97. This note reads the probe as unblocked and the licence as a production gate (PV16R-Q2). Both readings are recorded.
- The survey's statement that the tray needs only A0c (`2026-12-v2-a0c-survey.md:17`) matches `ARCHEUS_V2_ASSISTANT_LAYER.md:180`. No correction.

## 7. Limits

- No probe was run, no scratch build made, no package installed, no network access. External facts are taken from the A0c survey (read 2026-12-03 there) and are not re-fetched here.
- Line numbers were opened on base `174a73e3`. The repo files cited in the A0c survey were not re-checked beyond the lines listed in section 2.
- Measured answers to Q1 to Q5 are UNKNOWN until a scratch build is run and reported.

## 8. Sources

Repo, read on base `174a73e3`: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`, `docs/architecture/decisions/ADR-0024.md`, `docs/research/2026-12-v2-a0c-survey.md`, `docs/research/2026-12-v2-licence-register.md`, `docs/research/2026-12-v2-owner-decisions-index.md`, `docs/research/T-1082-voice-shell-licences.md`, `docs/research/2026-12-v2-row-status-audit-r64.md`, `pyproject.toml`, `claude_sessions/gui_qt.py`, `claude_sessions/gui.py`, `claude_sessions/config.py`, `archeus/cli/gui.py`, `archeus/api/auth.py`.

External (as cited in the A0c survey, not re-fetched): Qt for Python and Qt 6 WebEngine and QSystemTrayIcon documentation; Microsoft RegisterHotKey documentation; PyPI metadata for PyQt6, PyQt6-Qt6, PyQt6-WebEngine and PySide6; MDN script-src; ricky0123/vad README and LICENSE.
