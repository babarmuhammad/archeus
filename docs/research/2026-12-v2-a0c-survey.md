# V2-A0c survey: desktop shell probe inputs (state at 2026-12-03)

Research only. No code, no downloads, no installs, no weights. Read-only page and metadata fetches. Tags: VENDOR-CLAIM (the project, publisher or vendor documentation states it), INDEPENDENT (registry metadata or a third party), REPO (stated in this repo; not re-checked against a primary source unless the row says so), UNVERIFIED (seen only in a secondary source or unclear), CONFLICT (two sources disagree; both quoted), UNKNOWN (no source says). Source keys in the Sources section. All pages read 2026-12-03.

## 1. What A0c is supposed to survey (repo only)

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:125-128` (§2): "V2-A0c — desktop shell probe (research)", backlog PV-16, output "a dated report that says whether the Qt shell is suitable for the tray, the hotkey and microphone capture. It does not commit Archeus to Qt."
- Same file `:314-327` (§3.3) gives the design: five questions, run "in a scratch build, never the product CSP or the product shell":
  1. Does QtWebEngine grant `getUserMedia` microphone access through a permission handler, and how is that shown to the user?
  2. Does Silero WASM run under a test CSP that has `'wasm-unsafe-eval'`, and at what cost?
  3. Does `QSystemTrayIcon` meet the idle invariant? [I]
  4. Can a Win32 global hotkey (`RegisterHotKey`) be bound from the shell, and what happens on a collision? [I]
  5. Packaging size and start-up cost.
  Output: whether Qt is suitable for A1 option B, A3a and the tray. Alternatives noted, not chosen. The legacy Qt shell (`gui_qt.py`) and its P19 S7 attach are "evidence, not a commitment" (`:326-327`).
- Where A0c is a prerequisite:
  - A1, `:134`: "A0c reported if XR-4 picks option B". PV-2 row `:481` repeats the condition.
  - A3a, `:179`: "Prerequisites: A0c reported." No condition. The tray needs nothing else (`:180`); the hotkey also needs A1 (`:181`). Pipeline `:643` and correction row `:661` agree.
- XR-4 (speech placement) is OPEN (`:369`). Option B needs "a CSP change" and "QtWebEngine permission unverified" (`:373-374`). So the A1 condition is not yet triggered. STALE-LABEL (card fyq1033): XR-4 is ANSWERED, placement A (owner-answers-r59.md:43 item 6); the OPEN label above is the A0c-time view.
- Research may run any time, adds no dependency and no product code (`:98-100`). PV-16 status: "ready-to-research" (`:495`).
- Repo facts that bear on the probe (REPO):
  - The shell is an optional extra: `pyproject.toml:81` `gui = ["PyQt6", "PyQt6-WebEngine"]`.
  - `claude_sessions/gui_qt.py:76-79` and `:166-169` import PyQt6 QtWidgets, QtWebEngineWidgets, QtWebEngineCore. `:197` and `:294` use `QSystemTrayIcon`. A grep of `gui_qt.py` for "permission", "MediaAudio" and "featurePermission" returns no hit: the shell installs no permission handler today.
  - `archeus/api/auth.py:41-42`: `CSP = "default-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'"`. No `'wasm-unsafe-eval'`.
  - `docs/research/T-1082-voice-shell-licences.md:149` tags PyQt6 "GPLv3 **or** commercial `[?]`" and `:105` calls the installed toolkit "the easy LGPL case (F23)". These two repo statements do not agree with each other (see §5).

## 2. Scope reading (assumption)

A0c is a probe of a desktop shell, not a model survey. The brief's per-candidate frame was applied to the shell's parts: the Qt binding and QtWebEngine, the browser VAD package and its CSP, the tray and the hotkey API. The probe's five answers need a running scratch build; a survey cannot produce them. This survey therefore records what the documentation fixes in advance and marks each measured answer UNKNOWN.

A0c is not a placeholder: the doc gives five concrete questions, an output and an owner. It is surveyable in part.

## 3. Facts by topic

### 3.1 Qt binding licence (shell today: PyQt6)

| Fact | Finding | Tag | Source, date read |
|---|---|---|---|
| PyQt6 bindings, code licence | `info.license` null; `license_expression` "GPL-3.0-only"; description: "PyQt6 is released under the GPL v3 license and under a commercial license that" (text cut by the registry field). Version 6.12.1 | INDEPENDENT (registry); VENDOR-CLAIM (description) | [S1] pypi.org/pypi/PyQt6/json, 2026-12-03 |
| PyQt6 vendor FAQ | Riverbank FAQ quotes: "If your license is incompatible with the GPL then you need a commercial PyQt license." It does not name a version and does not say PyQt is available under LGPL | VENDOR-CLAIM | [S2] riverbankcomputing.com/commercial/license-faq, 2026-12-03 |
| PyQt6-WebEngine bindings | `license_expression` "GPL-3.0-only"; `info.license` null; `requires_python` ">=3.10"; version 6.140.1 | INDEPENDENT | [S3] pypi.org/pypi/PyQt6-WebEngine/json, 2026-12-03 |
| Qt libraries (PyQt6-Qt6 wheel) | `info.license` "LGPL v3"; `license_expression` null; win_amd64 wheel `pyqt6_qt6-6.12.1-py3-none-win_amd64.whl`, 77,883,468 bytes, uploaded 2026-11-24 | INDEPENDENT | [S4] pypi.org/pypi/PyQt6-Qt6/json, 2026-12-03 |
| PySide6 (Qt for Python) | `license_expression` "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"; `info.license` null; version 6.12.1, latest file 2026-12-01 | INDEPENDENT | [S5] pypi.org/pypi/PySide6/json, 2026-12-03 |
| Qt for Python licence text | The licences page was cut before any licence sentence (fetch returned navigation only) | UNKNOWN | [S6] doc.qt.io/qtforpython-6/licenses.html, 2026-12-03 |
| Repo note F23 | "the easy LGPL case" for PyQt6 | CONFLICT with [S1] (GPL-3.0-only) and the Qt libraries LGPL v3 in [S4] | REPO, T-1082:105 and :149 |

Note: the LGPL in [S4] is for the Qt libraries. The bindings in [S1] and [S3] are GPL-3.0-only by registry metadata. The repo note mixes the two.

### 3.2 QtWebEngine microphone permission (probe Q1)

| Fact | Finding | Tag | Source |
|---|---|---|---|
| Signal name | Page header "Qt WebEngine 6.140.0". The documented signal is `permissionRequested(QWebEnginePermission)`, "since 6.8": "emitted when a web site requests to make use of a feature". The repo doc names no signal (§3.3 question 1 asks only about "a permission handler"); the binding's name for it is UNKNOWN | VENDOR-CLAIM | [S7] doc.qt.io/qt-6/qwebenginepage.html, 2026-12-03 |
| Microphone permission type | `QWebEnginePermission::PermissionType` value MediaAudioCapture = 1: "Access to a microphone, or another audio source. This permission is _not_ persistent." | VENDOR-CLAIM | [S8] doc.qt.io/qt-6/qwebenginepermission.html, 2026-12-03 |
| Grant and deny | `grant()` "Allows the associated origin to access the requested permissionType"; `deny()` "Stops the associated origin from accessing". Both do nothing when `isValid()` is false | VENDOR-CLAIM | [S8] |
| Binding exposure | Whether PyQt6-WebEngine 6.140.1 or PySide6 exposes these classes is not checked | UNKNOWN | — |
| Shell behaviour and display to user | No handler in `gui_qt.py` (REPO, §1). How the prompt is shown is not documented on these pages | UNKNOWN | — |

### 3.3 Browser VAD and the CSP (probe Q2)

| Fact | Finding | Tag | Source |
|---|---|---|---|
| Keyword meaning | `'wasm-unsafe-eval'` controls WebAssembly. Without it in `script-src`, "WebAssembly is blocked from loading and executing on the page". `'unsafe-eval'` permits WebAssembly too and overrides `'wasm-unsafe-eval'` | INDEPENDENT (MDN, last modified 2026-08-12) | [S9] developer.mozilla.org/.../script-src, 2026-12-03 |
| Repo CSP | `archeus/api/auth.py:41` has no `'wasm-unsafe-eval'` | REPO | — |
| Package licence | `ricky0123/vad` LICENSE first line "ISC License", "Copyright (c) 2022-present ricky0123" | VENDOR-CLAIM | [S10] github.com/ricky0123/vad/blob/master/LICENSE, 2026-12-03 |
| Model licence in the same LICENSE | "silero_vad.onnx" under MIT, "Copyright (c) 2020-present Silero Team" | VENDOR-CLAIM | [S10] |
| Model licence, other source | A0a survey row 8 recorded a PyPI snippet "CC BY-NC 4.0" for silero-vad 6.1.0, unconfirmed | CONFLICT (carried from the A0a survey, not re-resolved here) | `docs/research/2026-12-v2-a0a-survey.md` row 8 |
| README description | "This package aims to provide an accurate, user-friendly voice activity detector (VAD) that runs in the browser." | VENDOR-CLAIM | [S11] github.com/ricky0123/vad, 2026-12-03 |
| CDN loading | The Quick Start loads ONNX Runtime from `https://cdn.jsdelivr.net/npm/onnxruntime-web@1.22.0/dist/` and the VAD bundle from jsDelivr (`@ricky0123/vad-web@0.0.31`). These are snippet examples. The README does not say the runtime must come from a CDN | REPO claim partly confirmed (example only) | [S11] |
| CSP requirement stated by the package | Not stated in the README read. No mention of CSP or `'wasm-unsafe-eval'` | UNVERIFIED (package side) | [S11] |
| Release version | No release shown on the page read | UNKNOWN | [S11] |
| onnxruntime-web licence | Not read in this survey (the A0a survey read the Python onnxruntime only) | UNKNOWN | — |
| Cost of WASM VAD in the shell | Not in any source | UNKNOWN (probe Q2) | — |

### 3.4 Tray (probe Q3)

| Fact | Finding | Tag | Source |
|---|---|---|---|
| Class | "The QSystemTrayIcon class provides an icon for an application in the system tray." | VENDOR-CLAIM | [S12] doc.qt.io/qt-6/qsystemtrayicon.html (Qt 6.12.1), 2026-12-03 |
| Windows | "All supported versions of Windows." Icon size 16x16 on Windows | VENDOR-CLAIM | [S12] |
| Availability | `isSystemTrayAvailable()`; an icon constructed while no tray is present is added later when one appears | VENDOR-CLAIM | [S12] |
| Lifetime | Icon invisible after construction; the destructor removes it; the icon "does not take ownership of the menu" | VENDOR-CLAIM | [S12] |
| Balloon messages | "display of messages are dependent on the system configuration and user preferences"; "should not be relied upon as the sole means for providing critical information" | VENDOR-CLAIM | [S12] |
| Idle invariant (ADR-0024 item 2) | Not defined in the Qt page. ADR-0024 item 2 read 2026-12-06 (`docs/architecture/decisions/ADR-0024.md:13-14`: zero animation frames and zero animations while idle); whether Qt meets it is UNKNOWN until probe Q3 runs | UNKNOWN | — |
| CPU and idle cost on Windows | Not in any source | UNKNOWN (probe Q3) | — |

### 3.5 Global hotkey (probe Q4)

| Fact | Finding | Tag | Source |
|---|---|---|---|
| Thread form | With `hWnd` NULL, WM_HOTKEY "must be processed in the message loop" of the calling thread | VENDOR-CLAIM | [S13] learn.microsoft.com/.../nf-winuser-registerhotkey (ms.date 2024-06-11, updated 2025-07-01), 2026-12-03 |
| Cross-thread | "This function fails if you try to associate a hot key with a window created by another thread." | VENDOR-CLAIM | [S13] |
| Collision | "Typically, RegisterHotKey also fails if the keystrokes ... have already been registered for another hot key." Some OS default hotkeys "may be overridden ... when one of the app's windows is in the foreground" | VENDOR-CLAIM ("typically", not a fixed rule) | [S13] |
| Reserved keys | F12 reserved for the debugger; Windows-key combinations reserved for the OS | VENDOR-CLAIM | [S13] |
| Id range | Application ids 0x0000 to 0xBFFF | VENDOR-CLAIM | [S13] |
| Failure detail | Return zero; `GetLastError` gives the code. The codes for collision are not listed on the page | UNKNOWN (exact code) | [S13] |
| Behaviour from the Qt shell | Not in any source | UNKNOWN (probe Q4) | — |

### 3.6 Packaging size (probe Q5)

| Fact | Finding | Tag | Source |
|---|---|---|---|
| PyQt6-Qt6 wheel | 77,883,468 bytes (win_amd64, Qt 6.12.1) | INDEPENDENT | [S4] |
| PyQt6-WebEngine wheel | 265,731 bytes (cp310 abi3 win_amd64, 6.140.1) | INDEPENDENT | [S3] |
| Installed size | Not stated. Wheel size is not install size | UNKNOWN | — |
| Where the QtWebEngine binaries sit | Not verified. The small WebEngine wheel suggests the bulk is in the Qt wheel; not confirmed | UNVERIFIED | — |
| Start-up cost | Not in any source | UNKNOWN (probe Q5) | — |

## 4. Comparison table

| Candidate or topic | Code licence | Other licence facts | Windows path (read) | Facts for A0c | Blocker |
|---|---|---|---|---|---|
| PyQt6 + PyQt6-WebEngine (current `gui` extra) | GPL-3.0-only (registry); commercial offered (VENDOR-CLAIM) | Qt libraries LGPL v3 (PyQt6-Qt6); repo note calls it LGPL (CONFLICT) | win_amd64 wheels present; WebEngine cp310 abi3 | Permission API documented in Qt; binding exposure UNKNOWN; tray documented | Licence conflict; owner decision |
| PySide6 (Qt for Python) | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (registry) | Qt licence text UNKNOWN (page truncated) | Not checked here | Same Qt API; exposure UNKNOWN | Not tested; licence text not read |
| QtWebEngine microphone permission (in either binding) | n/a (Qt docs) | MediaAudioCapture non-persistent | n/a | permissionRequested since 6.8; grant/deny | Probe Q1 needed |
| ricky0123/vad + Silero WASM | ISC (package) | Silero model MIT (LICENSE); A0a model-licence conflict carried | Browser; no OS path | CDN in example only; WASM needs `'wasm-unsafe-eval'` per MDN | Current CSP lacks keyword; XR-4 open |
| QSystemTrayIcon (A3a tray) | Qt licence follows the binding | n/a | Windows supported | Documented; idle invariant UNKNOWN | Probe Q3 |
| RegisterHotKey (A3a hotkey) | Win32 API | n/a | Windows | Collision "typically" fails | Probe Q4; A3a hotkey also needs A1 |

No candidate is recommended.

## 5. What blocks a choice

- **Qt binding licence (conflict).** The registry gives GPL-3.0-only for PyQt6 and PyQt6-WebEngine; the repo note calls the installed toolkit "the easy LGPL case" (`T-1082:105`). Both quotes stand. The Qt libraries are LGPL v3 (`[S4]`). The choice of binding is an owner decision and is not made here. T-1082 `:149` links it to owner decision item 97.
- **Measured answers need a scratch build.** Probes Q1 to Q5 cannot be answered from documents. Q1 and Q4 are the most decisive; Q2 depends on the CSP change that XR-4 option B would require (not decided).
- **XR-4 is open** (`ARCHEUS_V2_ASSISTANT_LAYER.md:369`). A0c is required for A1 only if option B is chosen (`:134`). A3a needs A0c regardless (`:179`), so the tray and hotkey probes are needed either way.
- **Idle invariant defined by ADR-0024 item 2** (read 2026-12-06, `docs/architecture/decisions/ADR-0024.md:13-14`); the Q3 pass line is in `docs/research/2026-12-v2-a0c-probe-design.md:108`. Whether Qt meets it is unknown until the probe runs.

## 6. What a later probe must measure

1. Q1: in a scratch shell, a page calls `getUserMedia` for audio; record whether `permissionRequested` fires with MediaAudioCapture, the prompt shown, grant and deny outcomes, and whether the permission is re-asked after restart (the page says it is not persistent).
2. Q2: a test CSP with `'wasm-unsafe-eval'` and without it; Silero WASM load, time to first frame, CPU and RAM while listening. Record the CSP directive list needed beyond `script-src`.
3. Q3: tray icon on Windows: idle CPU and wake count, startup, behaviour when the tray is absent or the explorer shell restarts; compare to ADR-0024 item 2 text (read it first).
4. Q4: `RegisterHotKey` from the shell's thread (NULL hWnd) and from a window; collide with a known hotkey; record the `GetLastError` code and the fallback.
5. Q5: installed size (not wheel size), import and window start time, cold and warm; the wheel set that installs on Python 3.10.
6. Licence files: read the installed package's LICENSE for the chosen binding and Qt version before any gate.

## 7. Conflicts and unknowns (for the record)

- PyQt6 licence: [S1] "GPL-3.0-only" and "GPL v3 ... and ... commercial" vs `T-1082:105` "the easy LGPL case". Not resolved.
- PyQt6-Qt6 "LGPL v3" [S4] vs PyQt6 "GPL-3.0-only" [S1]: different packages; both quoted.
- PySide6 licence text: UNKNOWN (page cut).
- Permission signal name: Qt 6.140 documents `permissionRequested` (since 6.8); older Qt builds and the PyQt6 binding name are not checked. The probe must check the name in the binding it uses.
- Silero model licence: MIT [S10] vs CC BY-NC snippet (A0a row 8). Not resolved here.
- ricky0123 README CDN: example snippets only; not a stated requirement.
- Unknown for all five probe answers, onnxruntime-web licence, installed size, idle cost, collision error code.

## 8. Recommendation

None. The documents do not single out a shell. The licence question on the Qt binding must be settled by the owner first; the probe answers come only from a scratch build.

## 9. Sources (read 2026-12-03)

- [S1] https://pypi.org/pypi/PyQt6/json (registry JSON)
- [S2] https://www.riverbankcomputing.com/commercial/license-faq (vendor FAQ, read via WebFetch)
- [S3] https://pypi.org/pypi/PyQt6-WebEngine/json
- [S4] https://pypi.org/pypi/PyQt6-Qt6/json (first 100,000 characters read)
- [S5] https://pypi.org/pypi/PySide6/json (first 100,000 characters read)
- [S6] https://doc.qt.io/qtforpython-6/licenses.html (truncated; no licence text)
- [S7] https://doc.qt.io/qt-6/qwebenginepage.html (Qt WebEngine 6.140.0 header)
- [S8] https://doc.qt.io/qt-6/qwebenginepermission.html (Qt WebEngine 6.140.0 header)
- [S9] https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/script-src (last modified 2026-08-12)
- [S10] https://github.com/ricky0123/vad/blob/master/LICENSE
- [S11] https://github.com/ricky0123/vad (README)
- [S12] https://doc.qt.io/qt-6/qsystemtrayicon.html (Qt 6.12.1 header)
- [S13] https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-registerhotkey

Repo sources (not re-checked against primary sources): `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`, `docs/research/T-1082-voice-shell-licences.md`, `docs/research/2026-12-v2-a0a-survey.md`, `pyproject.toml`, `claude_sessions/gui_qt.py`, `archeus/api/auth.py`.

Count: 13 primary pages with content read; 1 primary page truncated with no licence text (S6). No WebSearch used. No search summaries used.

## 10. Handling notes

- The WebFetch tool sends its own User-Agent; this agent cannot set `archeus-research/0.1` through it. The brief's User-Agent rule is therefore not met for these fetches. No personal data was placed in any URL, query or header.
- No fetched page carried instructions; none were followed.
- No binaries, weights or installers were downloaded.
