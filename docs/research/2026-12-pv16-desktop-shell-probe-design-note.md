# PV-16: desktop shell probe, how to run it (design note, 2026-12-02)

Status: design only. Owner answers of 2026-12-02 are marked DECIDED where they apply. Nothing is measured. No code, no tests, no installs. The probe itself has not run. The owner questions in §10 are open. This note does not close PV-16 and does not choose Qt, Tauri, Electron, pywebview or a PWA.

Scope: V2-A0c (PV-16, §3.3 of `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`). The survey (`docs/research/2026-12-v2-a0c-desktop-shell-survey.md`) lists the candidates and the five questions; it gives no verdict and measured nothing. This note says how the probe is run, in what vehicle, against which pass criteria, and what it must not touch. Its results feed V2-A3a (PV-5, tray and hotkey), V2-A1 option B (PV-2, in-page VAD) and the shell choice for A2 and A3b.

Tags used:
- **PINNED**: read in this run. File and line given. Line numbers refer to `origin/archeus-v1-rearchitecture` at `c01d6093`.
- **SURVEY**: taken from the A0c survey, not re-read in this run. Its own tags (VENDOR-CLAIM, INDEPENDENT, UNVERIFIED, UNKNOWN) are kept.
- **INFERRED**: a reading of the pinned facts, or an API name recalled rather than read (marked where so).
- **PROPOSED**: a recommendation or a threshold this note sets. The owner confirms it (§10).

---

## 1. Summary

- The probe answers five questions (§3.3 Q1 to Q5). Four of them need one of two different processes: the idle questions need a process with no web engine, and the microphone and CSP questions need a web engine. Running all five in the existing shell mixes the two and makes the idle number meaningless for the tray.
- **Recommended vehicle (PROPOSED): two scratch processes, not one.** (B1) a tray-only process with no window and no web engine, for idle cost, the tray icon and the hotkey; (B2) a window process with a web engine, a test CSP and a permission handler, for the microphone, Silero under `'wasm-unsafe-eval'` and the loopback path. Both live outside `archeus/` and `claude_sessions/`.
- The binding is PyQt6, not PySide6. The shipped shell imports PyQt6 (PINNED `claude_sessions/gui_qt.py:76-77`, `:170`). The survey assumed PySide6. Licence consequences in §9 and §10 Q3.
- The existing shell already has a tray and a notification poll inside the window process (PINNED `gui_qt.py:169`, `:198`, `:295`, `:160-165`). That is the layout PV-5 §3 wants split. A probe result from that process cannot pass the idle invariant for the tray alone.
- Scratch builds run on the owner's consumer Windows machine, only after the CPU and RAM check in the global rules, and only with a device token that holds `observe` (never `run/local-token`, §6).
- Pass criteria reuse PV-5 §11 budgets (PROPOSED there, PROPOSED here). A failed budget is a result, not a reason to change the product CSP or the token model.

---

## 2. Facts the design rests on

### 2.1 The shell in the repo (what exists)

- `claude_sessions/gui_qt.py:76-77` imports `PyQt6.QtWidgets`, `PyQt6.QtWebEngineWidgets`, `PyQt6.QtGui`, `PyQt6.QtCore`. PINNED.
- `gui_qt.py:169` imports `QSystemTrayIcon` from `PyQt6.QtWidgets`; `:198` creates `tray = QSystemTrayIcon(plain, app)`; `:295` connects the activation signal, and `:296` calls `tray.show()`. PINNED.
- `gui_qt.py:178-179`: the page lives in a named `QWebEngineProfile('archeus', app)` with `setPersistentStoragePath(store)`. A permission granted in one run therefore persists into the next, unless the scratch build uses a fresh store. PINNED.
- `gui_qt.py:290` (was :242) creates `view = QWebEngineView()`; the tray and the view share one function and one process. PINNED.
- `gui_qt.py:160-165` (docstring): while the window is hidden, the tray reads Core's events every `shell.NOTICE_EVERY_S` seconds; showing the window stops the timer. PINNED.
- A search of `gui_qt.py` for `permission`, `Permission`, `feature` and `microphone` finds nothing: no permission handler is set in the shipped shell (grep, PINNED for absence within that file). `RegisterHotKey` and `QShortcut` do not appear in the Python tree (grep of `archeus/` and `claude_sessions/`). PINNED.
- `tests/v1/e2e/test_gui_qt.py:206` is a test that keeps the profile across a restart and checks the tray acts. PINNED (name only, body not read).

### 2.2 The local API guard (what a shell must pass)

- `archeus/api/server.py:613`: the HTTP server binds `('127.0.0.1', port)` only. PINNED.
- `archeus/api/server.py:332-334 [STALE: re-check, the Host allowlist is no longer at these lines]`: step 1 of the pipeline refuses a request whose `Host` is not the loopback origin (`host_not_allowed`, 403). PINNED.
- `archeus/api/auth.py:124-137` (`fetch_ok`): fetch metadata must be same-origin or `none`, and `Origin` must match the request's own `Host`. A shell page served from any other origin is refused. PINNED.
- `archeus/api/server.py:258` and `:289`, and `archeus/api/auth.py:44-46`: every response carries the CSP string (`auth.py:41`) and `nosniff`. PINNED.
- Credential on `archeus/api`: `Authorization: Bearer` with a device token (`dev_` plus 256 random bits, `auth.py:8-9`, `server.py:521`). PINNED.
- Credential on the shipped shell's server `claude_sessions/gui.py` (the one `gui_qt.py` starts through `make_server`, `gui_qt.py:81-86`, and loads with `?k=` at `gui_qt.py:116`): a per-process token `TOKEN = secrets.token_urlsafe(24)` (`gui.py:543`), checked from the `X-Archeus` header (`gui.py:662`, `_token_ok` at `:591`). PINNED. So the survey's `X-Archeus` token is real for the shipped shell's server, and absent from `archeus/api`. Which server the probe targets decides which guard applies (see §9 item 2).
- The local token (`run/local-token`, plaintext, `auth.py:8-10`) holds every scope (`auth.py:25-27`: `LOCAL_SCOPES = SCOPES`). PINNED.

### 2.3 The CSP and WASM question

- `archeus/api/auth.py:41`: `script-src 'self'`, `connect-src 'self'`, no `'wasm-unsafe-eval'`. PINNED.
- The Silero browser build (`ricky0123/vad`) needs `'wasm-unsafe-eval'` and loads its runtime from a CDN in its README. SURVEY (do-not-forget row 10; README not re-read in this run).
- The XR-4 decision is open, so the product CSP does not change for the probe (§13 row "CSP", §6).

### 2.4 Survey claims the probe must carry (SURVEY, not re-read)

- Idle cost numbers are blog figures with conflicting methods: 109 MB vs 128 MB for Tauri vs Electron, and others. UNVERIFIED. The probe measures its own.
- WebView2 `CoreWebView2.PermissionRequested` fires on privileged requests and a secure origin is needed for `getUserMedia`. INDEPENDENT (Microsoft docs via search). The PyQt6 equivalent is the page's permission-request signal (INFERRED: recalled Qt API `featurePermissionRequested`, not read in this run; check the PyQt6 docs at probe time).
- `RegisterHotKey` is a Win32 call; a collision is reported by its return value, not by a message (INFERRED: recalled Win32 behaviour, not read; the probe checks it).

---

## 3. What the probe must answer

These are the survey's five questions, restated so each has a method and a pass line. Numbers are PROPOSED.

| Q | Question (§3.3) | Method (§5) | Pass line (PROPOSED) | Needs |
|---|---|---|---|---|
| Q1 | Does the web engine grant `getUserMedia` through a permission handler, and how is it shown? | B2: permission handler set; prompt observed; deny path; fresh profile each run | prompt shown once per origin; denial leaves no capture; the grant does not survive a fresh profile | B2 |
| Q2 | Does Silero WASM run under a test CSP with `'wasm-unsafe-eval'`, and at what cost? | B2: test CSP only; model vendored and hashed; load time and CPU measured | runs; load under 5 s and CPU spike recorded; product CSP unchanged (`auth.py:41` diff empty) | B2 |
| Q3 | Does the tray icon meet the idle invariant (PV-5 §11)? | B1: tray only, window never shown, 30 min | CPU under 2 s over 30 min; wake-ups at most 2 per minute; working set under 60 MB | B1 |
| Q4 | Can a Win32 global hotkey be bound, and what happens on collision? | B1: `RegisterHotKey` via ctypes; a second process registers the same key | registration result read; collision returns a failure that the probe surfaces (no silent success); microphone not opened on registration | B1 (and B2 for the mic check) |
| Q5 | Packaging size and start-up cost | both: frozen build size; cold start to tray icon | size and cold start recorded; no pass line (informational) | B1, B2 |

Q1 to Q2 need a web engine. Q3 to Q4 must not have one. That is why §4 splits the vehicle.

---

## 4. Options, with a recommendation

### Option A: probe the shipped shell (`gui_qt.py`) as it is

- Pros: no new code to write except a permission handler and a test CSP; the tray behaviour is the real one.
- Cons: the tray runs in the window process (`gui_qt.py:198` and `:242` share one function). Any idle number includes WebEngine. That is the exact confound PV-5 §3 names. Also the persistent profile (`gui_qt.py:178-179`) carries permissions between runs.
- Verdict: fails Q3 by construction. Not recommended for Q3 and Q4.

### Option B: two scratch processes (recommended, PROPOSED)

- **B1 tray-only:** PyQt6 `QSystemTrayIcon` with no `QWebEngineView`, no window, a timer at the poll interval (30 s, PV-5 §4). Plus `RegisterHotKey` via `ctypes` (stdlib). Measures Q3, Q4 and Q5 (tray side).
- **B2 window:** PyQt6 `QWebEngineView` with a permission handler, a fresh temporary store per run, and a test CSP (`'wasm-unsafe-eval'` added to `script-src` in this build only). Loads a page from the Archeus loopback origin (§2.2) and a vendored Silero model. Measures Q1, Q2, the loopback path and Q5 (window side).
- Pros: each process is measured alone, so idle numbers mean what they say. The mic and WASM tests never load into the tray process.
- Cons: two builds to maintain for the probe. Acceptable: both are throwaway.
- Verdict: recommended.

### Option C: Tauri 2 scratch shell

- Survey candidate 1. Idle cost blog figures are UNVERIFIED; plugin conflict behaviour is undocumented (SURVEY). Adds a Rust toolchain and an unknown licence (UNKNOWN in the survey).
- Verdict: not probed now. Run only if B1 fails the idle budget and the owner accepts a second stack.

### Option D: PWA page plus a small native helper (pystray or ctypes tray)

- Survey candidate 5. Keeps the product CSP, because the page is the product page and the helper only posts to loopback (SURVEY). No global hotkey in the browser (SURVEY, WICG proposal not shipped). `pystray` is LGPLv3 with last release 2023-09-17 (SURVEY).
- Verdict: the fallback if the owner rejects a Qt-based shell. Its Q1 (per-origin prompt) is a browser behaviour the probe would only observe, not change.

### Option E: pywebview

- Survey candidate 3. The survey did not establish its Windows backend, tray or hotkey support (SURVEY, UNKNOWN). No probe is designed for it until someone reads its Windows page.
- Verdict: not probed.

**DECIDED 2026-12-02: Option B (§10 item 1, matches the recommendation).** Earlier text (PROPOSED): Option B. Start with B1 because Q3 and Q4 decide whether a Qt tray is worth probing further at all. Run B2 only if B1 passes, since Q1 and Q2 are the expensive ones. If B1 fails the idle budget, stop and reopen the candidate list (C or D) before B2.

---

## 5. Probe method (for B1 and B2)

Common:
- Scratch folder outside the repo tree's product packages (proposed: a folder under the probe's own worktree, excluded from packaging). Nothing imports from `archeus/` except the HTTP contract.
- Test Core on an empty home directory, started by the owner or by the probe with a throwaway data dir. The probe never reads the owner's real home.
- Device token: a paired device token holding `observe` only (§6). Created by the test Core, not the local token.
- Heavy-load rule first. Before each run, check CPU load, free RAM and GPU, as the global rules require: launch only if CPU is under about 60 %, free RAM over about 4 GB, and no other heavy job is running. Report the numbers before launching. Do not start at low priority to get around the check.
- Runs are one at a time, with a time limit, in the background. Each run records its PIDs.

B1 (tray only):
- Q3: sample CPU time and working set at start and every minute for 30 min with the window never shown; count timer callbacks in the build (PV-5 §11 method).
- Q4: call `RegisterHotKey` for one key combination; start a second process that tries the same key; record both return values. Check that no microphone device is opened (audio session enumeration at intervals).
- Q5: frozen size and cold start to tray icon.

B2 (window):
- Q1: set a permission handler on the page. Load a test page from the loopback origin. Trigger `getUserMedia` once: record the prompt, the grant, the persisted state on a second run with the same store (must be none if the store is fresh), and the denial path. Run once with the handler unset, to record the default.
- Q2: serve the vendored Silero runtime and model with a file hash check (no CDN fetch at runtime, §8 F3). Use a test CSP that adds `'wasm-unsafe-eval'` to `script-src` only in this build. Record load time and CPU over one inference run. Diff the product CSP (`archeus/api/auth.py:41`) before and after: no change.
- Loopback: confirm the page passes the Host and fetch-metadata checks (§2.2) and that a `connect-src` to the loopback origin works. Record which origin the page is served from. This is the shell-origin decision in §10 Q6.
- Network: capture requests during the run. Only loopback plus the one vendored file read are allowed (ties to PV-14).

Results go to a dated report under `docs/research/`, with the numbers, the PIDs, the machine class (no hostname, no user name), and one verdict per question.

---

## 6. V1 seams that these probes touch

§13 rows apply where they exist. Rows marked NEW are not in §13 and would need one if the probe result leads to a build.

| seam | V1 file:line | gated V2 phase | decision or work needed | source | owner decision needed |
|---|---|---|---|---|---|
| CSP `script-src 'self'` blocks WASM VAD | `archeus/api/auth.py:41` (`CSP`) | V2-A0c (Q2); V2-A1 option B | No change to the product CSP until XR-4 is decided. The probe changes the CSP in B2 only | §13 row "CSP"; plan §1 item 10 | yes (XR-4) |
| The local token holds every scope and is plaintext | `archeus/api/auth.py:8-10`, `:25-26` (`LOCAL_SCOPES = SCOPES`) | V2-A3a and any shell (T5) | The probe uses an `observe`-only device token, never `run/local-token`. Recorded as a probe rule | §13 row "local token"; threat model T5, D3 | yes (D3) |
| Tray lives in the window process | `claude_sessions/gui_qt.py:169`, `:198`, `:242`, `:295` | V2-A3a (PV-5) | The probe is not run on this process for Q3. A product shell must split the tray (PV-5 §3). Not a §13 row | PV-5 §3 (PINNED there at `gui_qt.py:198`, `:242`); this note | yes (Q6, shell choice) |
| Persistent named profile keeps grants | `claude_sessions/gui_qt.py:178-179` | V2-A0c (Q1) | Scratch build uses a fresh temporary store per run. Not a product change | this note §2.1 | no |
| Host and fetch-metadata checks refuse a non-loopback shell origin | `archeus/api/server.py:332-334 [STALE: re-check, the Host allowlist is no longer at these lines]`; `archeus/api/auth.py:124-137` (`fetch_ok`) | V2-A3a, V2-A4 | The shell page must come from the loopback origin. Its origin choice is an owner decision. NEW row | this note §5; survey §3.3 item 6 | yes (Q6) |
| Attention has no id or version; notification poll in the window process | `claude_sessions/gui_qt.py:160-165` (poll while hidden) | V2-A3b | Out of scope for the probe. The tray poll design is PV-5 §4 | PV-5 §4 | no (probe) |

---

## 7. Failure modes

| id | failure | effect on the result | mitigation (in the probe) |
|---|---|---|---|
| F1 | Idle measured in the window process | false fail on Q3 or false pass on the tray | B1 is tray-only; B2 never measures idle |
| F2 | Persistent profile keeps a microphone grant | false pass on Q1 | fresh temporary store per run; second-run check (§5) |
| F3 | Silero runtime or model fetched from a CDN at runtime | a third-party network call during the probe; contaminates the network test | vendored files with a hash check; the build refuses to load a file whose hash differs; no CDN in the scratch page |
| F4 | Hotkey collision is silent in the probe | "registered" read as success; T6 (D8) unanswered | read the `RegisterHotKey` return value; a second process must fail to register the same key; the probe records both |
| F5 | Probe on the development machine | numbers not representative (PV-5 §11 wants a consumer machine) | the owner's consumer Windows machine; the dev machine only for smoke tests, not for budgets |
| F6 | Probe overloads the owner's PC (WASM load plus WebEngine) | the user's PC lags; a repeat of the failure the global rules forbid | heavy-load check before each run (§5); one run at a time; time limit; PIDs recorded; stop on request |
| F7 | Scratch code leaks into the product packages | a probe permission or CSP change ships | scratch folder outside `archeus/` and `claude_sessions/`; a test that the product CSP string is unchanged after the probe |
| F8 | The probe uses the local token | a scratch build holds every scope (T5) | `observe`-only device token; check the token scope in the probe output |
| F9 | Telemetry in the web engine or the framework | a network destination outside loopback | network capture in B2; any other destination is a result (PV-14), not ignored |
| F10 | The probe is read as a verdict on Qt | a shell choice made by a measurement it does not support | the report states "suitable or not for B1/B2 questions", never "Qt chosen"; §4 recommendation is the only ranking |

---

## 8. Test plan (for the probe, and for any build it leads to)

Probe acceptance (each line is a check in the dated report):
1. Q3: idle budgets in PV-5 §11 measured on a consumer machine, 30 min, window never shown.
2. Q4: the registration return value read for an unused key and a key held by a second process; the probe fails if a collision reports success.
3. Q4: the microphone is not opened during registration or idle (audio session enumeration).
4. Q1: the prompt, the grant and the denial path observed; the grant does not survive a fresh store.
5. Q2: model load and inference over the vendored file; hash checked; product CSP string unchanged (diff of `auth.py:41`).
6. Loopback: the page passes Host and fetch-metadata checks from its own origin; no request to any other host (F9).
7. Token: the device token used has `observe` only; no `run/local-token` read (F8).
8. Q5: size and cold start recorded.
9. Heavy-load check result recorded before each run (F6).

Carry-over tests for a product build (not run by the probe, PROPOSED for PV-5):
- PV-5 §11 tests (toast content, dedup, replay, opt-out, quiet hours) against the chosen shell.
- A test that the product CSP string is unchanged (regression guard for XR-4).

---

## 9. Conflicts with existing notes and records

1. **Binding.** The survey's candidate 4 and its §3.3 framing say "PySide6 / QtWebEngine". The shipped shell imports PyQt6 (`gui_qt.py:76-77`, `:170`). Licences differ: the survey's LGPL/GPL note is for PySide6. PyQt6 licensing was not read in this run (UNVERIFIED here). Owner must choose the binding before any licence claim is made (§10 Q3).
2. **Local API auth.** The survey (line 8, line 113) says the local guard uses a per-run `X-Archeus` token. That is true for the server the shipped shell runs, `claude_sessions/gui.py` (`TOKEN` at `:533`, header check at `:607`), and false for `archeus/api`, which uses `Authorization: Bearer` device tokens (`archeus/api/auth.py:8-9`, `archeus/api/server.py:521`). `X-Archeus-Seq` and `X-Archeus-Queued` (`server.py:391-392`) are response and request headers, not auth. Neither server is wrong on its own terms; the probe's target must be named. Open owner question: §10 Q6 (shell origin) and a new target choice, which this note does not decide.
3. **Tray layout.** PV-5 §3 proposes a tray process separate from the window. The shipped shell puts the tray in the window process (`gui_qt.py:198`, `:242`). This is a conflict between the shipped shell and PV-5, not between two notes. This note keeps PV-5's layout and recommends the probe not use the shipped shell for Q3 (§4).
4. **Status of PV-16.** The backlog (`ARCHEUS_V2_ASSISTANT_LAYER.md` §5, PV-16 row) says "researched 2026-12-02". The survey says it gives no verdict and that the five questions are open. PV-5 §1 says PV-16 is not closed. The backlog status overstates the research; the probe has not run. Suggested wording: "surveyed 2026-12-02; probe not run".
5. **Survey row "Qt tray (QSystemTrayIcon)".** The survey lists the tray as UNKNOWN. The shipped code already creates `QSystemTrayIcon` (`gui_qt.py:198`). Not a contradiction of the probe's question, but the survey's gap list should cite the code.
6. **Plan row V2-A0c output.** "Suitable for tray, hotkey and microphone" (plan §2). This note keeps that as the output and adds that the probe answers it per process (B1 and B2), so a "suitable" verdict may be split.

---

## 10. Owner questions

Each has a recommendation. The owner answers; nothing starts before then.

1. **Vehicle.** DECIDED 2026-12-02: option B (matches the recommendation). Earlier text: Option B (two scratch processes) or Option A (the shipped shell with a permission handler)? Recommendation: B. Reason: A cannot answer Q3 (§4).
2. **Machine and time.** DECIDED 2026-12-02: yes for B1; B2 only with the owner at the machine (matches the recommendation). Earlier text: May the probe run on the owner's consumer Windows machine, under the heavy-load check, one run at a time? Recommendation: yes for B1 (low load), and for B2 only after the owner is at the machine. Reason: F5, F6.
3. **Binding and licence.** DECIDED by the owner 2026-12-02: PyQt6 for the probe; the owner or counsel reads the PyQt6 and QtWebEngine licences before any product choice (matches rec). Follow-up: the licences are still unread (PV-16 §9 item 1; critical path step 17). Earlier text: PyQt6 (the shipped binding) or PySide6 (the survey's assumption)? Recommendation: PyQt6 for the probe, since the code uses it. Before any product choice, the owner or counsel reads the PyQt6 and QtWebEngine licences; this note does not state them. Reason: §9 item 1.
4. **Hotkey collision behaviour.** DECIDED 2026-12-02: fail closed with a visible error (matches the recommendation). Earlier text: Fail closed (no capture, visible error) or silent (threat model D8)? Recommendation: fail closed with a visible error, because a silent failure looks like a working hotkey. Reason: F4, T6.
5. **Pass thresholds.** DECIDED by the owner 2026-12-02: keep the PV-5 §11 budgets as pass lines; the probe may tighten them, not loosen them (matches rec). Earlier text: Keep the PV-5 §11 budgets as the pass lines, or change them? Recommendation: keep them; the probe may tighten them, not loosen them, without a new owner decision.
6. **Shell origin.** DECIDED by the owner 2026-12-02: loopback origin only, with the existing Host allowlist; no custom scheme (matches rec). Earlier text: Which origin does a shell page load from: the loopback origin with the existing `Host` allowlist (`server.py:332-334 [STALE: re-check, the Host allowlist is no longer at these lines]`), or a custom scheme? Recommendation: loopback origin only, the one the server already allows; a custom scheme is a new host check and a new ADR question. Reason: §6 NEW row.
7. **Vendored Silero model.** DECIDED by the owner 2026-12-02: yes, vendored once with hash, probe-only, licence recorded, no redistribution (matches rec). Earlier text: May the probe vendor the runtime and model once (with hash) from their upstream, and is the model's licence accepted for a probe-only build? Recommendation: yes for the probe, with the licence recorded and no redistribution. Reason: F3; the threat model's licence check (plan §2).
8. **Telemetry capture.** DECIDED by the owner 2026-12-02: yes, network capture on the scratch builds, non-loopback destinations reported (matches rec). Earlier text: May the probe run network capture on the scratch builds (PV-14 method) and report any destination outside loopback? Recommendation: yes, it is cheap and the probe is the first place a shell's network shows. Reason: F9.

---

9. **Probe target server.** DECIDED 2026-12-02: `archeus/api` with an observe-only device token (matches the recommendation). Follow-up: who mints that token for a probe run, and when, is not written in this note (see PV-5 Q11). Earlier text: Which server does the probe target: the shipped `claude_sessions/gui.py` (per-run `X-Archeus` token, `gui.py:543`, `:591`, `:607`) or `archeus/api` (`Authorization: Bearer` device tokens, `archeus/api/auth.py:8-9`, `archeus/api/server.py:521`)? Recommendation: `archeus/api`, with an `observe`-only device token. Reason: the tray and the voice client will hold device credentials (PV-5 §12 item 1), and a per-run token dies with its process, so a probe on `gui.py` cannot test the credential the product needs. The `gui.py` target stays usable only for the Q1 and Q2 page checks that need no credential. On `archeus/api` the Host and fetch-metadata checks (`server.py:332-334 [STALE: re-check, the Host allowlist is no longer at these lines]`, `auth.py:124-137`) are the ones Q6 must pass. Verified in this run: the three `gui.py` lines and both `auth.py` and `server.py` lines match the citations.

## 11. Sources (no web access in this run)

- Code, read in this run, at `origin/archeus-v1-rearchitecture` `c01d6093`: `claude_sessions/gui_qt.py` (lines cited in §2.1, §6), `archeus/api/auth.py` (lines cited in §2.2, §2.3), `archeus/api/server.py` (lines cited in §2.2), `docs/architecture/decisions/ADR-0050.md:30-34` (push-to-talk, §2).
- Docs read in this run: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (§3.3, §5 PV-16, §13), `docs/research/2026-12-pv5-tray-attention-design-note.md` (§1, §3, §4, §11), `docs/research/2026-12-v2-a0c-desktop-shell-survey.md` (all), `docs/research/2026-12-v2-speech-threat-model-draft.md` (D3, D8, T5, T6 lines).
- Not read in this run: the PyQt6 and QtWebEngine docs, the Win32 `RegisterHotKey` reference, the Silero and `ricky0123/vad` READMEs, PyQt6 licence text. Every claim that depends on them is INFERRED or SURVEY.
