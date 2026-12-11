# PV-2 design note: voice capture, VAD and the STT path

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `Message` at `archeus/core/domain/entities.py:746` (class line; was :698; the checker's :748 is inside the class body).

Re-anchored 2026-12-08 (fyq1174), on base `51da536e`. Old text kept below. Each GONE cite was opened on that base and its identifier grepped (`git log -S` / `-G` for removals). Lines marked MOVED, CHANGED or REMOVED give the new anchor; a cite whose identifier was not in the file is a tool match error and is not listed here:
- MOVED: `archeus/api/auth.py:41-42` (the CSP string): the CSP now starts at `:42` and runs to `:43`.

Re-anchored 2026-12-07 (fyq1157), on base `508373ea`. Old text kept below.
- `archeus/api/auth.py:41-42` (GONE row, note line 72): MOVED to `archeus/api/auth.py:42` (`CSP`, `script-src 'self'`, no `'wasm-unsafe-eval'`; no wasm token in `archeus/api`). Claim holds. The test `test_csp_unchanged_under_option_a` is proposed in this note and was never written (`git log -S` finds only note commits), so no test was removed.

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/core/domain/entities.py:698` -> line 743 (`Message` defined there, moved from line 698). GONE: `archeus/api/auth.py:41-42` (`test_csp_unchanged_under_option_a` not in the file; no removing commit).

Status: **DRAFT, not accepted.** Design note only. No code, no tests, no build, no model download, no audio run. Nothing here authorises a V2-A1 slice, a V2 production phase, a push, or a change to the backlog row. Owner questions PV2R-Q1 to PV2R-Q5 are open; each has one recommendation, and the owner decides. Blockers R63-01, R63-02 and R63-05 were not read for content and not touched.
Owner answers (owner-answers-r59.md:43, :48, 2026-12-02): XR-4 placement A, read as option A of this note, and no raw-audio retention; no VAD in A1. PV2R-Q1 and PV2R-Q4 are decided by these answers. Recorded by fyq974. [2026-12-07, fyq1080] Q-A1 answers folded in section 6 and the block before section 7; still open in section 10.

This note covers PV-2 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line 481), the one row picked for card pv20-fyq664. The card named PV-2 and PV-21 as candidates, and neither had a note in `docs/research/`. PV-2 has the fewer unmet prerequisites. Its row lists PV-1 (no report written, survey in progress at V2:480), XR-4 (open, V2:369), XR-9 (open, V2:414) and A0c if XR-4 = B. PV-21 (V2:500) needs all of the same work, because its row requires V2-A1, which itself requires PV-2's inputs and P26 (V2:134). PV-21 also needs an ADR-0050 section 2 amendment that has no index row (`docs/research/2026-12-v2-row-status-audit-r64.md` line 44). So this note starts from the prerequisites, not from the status cell "blocked-decision".

Base: branch `pv20-int36` at `f2c0ab08` (read only; integration worktree not edited). Card branch `pv20-fyq664`. Every file:line below was opened on that SHA. Repo-relative paths only.

Abbreviations: `V2:n` = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line n. `index:n` = `docs/research/2026-12-v2-owner-decisions-index.md` line n. `r64:n` = `docs/research/2026-12-v2-row-status-audit-r64.md` line n. `ext:n` = `docs/research/2026-10-external-research.md` line n.

Isolation note: capture and STT do not run inside the execution sandbox, so this note does not depend on the PV-20 backend. The 2026-12-02 answer, quoted in the tracked file `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md` line 11, is native AppContainer with a named-pipe broker. ADR-0053 is unchanged and still names Microsoft MXC (`docs/architecture/decisions/ADR-0053.md` line 3); ADR53-Q1 (`index:115`) is open on whether that replaces MXC. This note does not assume MXC as the working backend.

## 1. What PV-2 asks

**Row text (V2:481):** "Voice capture + VAD + STT path". Sources F-25, F-31, F-35. Owner: clients plus a voice device component. Phase: V2-A1. Prerequisites: PV-1, XR-4, XR-9, A0c if XR-4 = B. ADR first: no (ADR-0050 governs). Class: V2. Acceptance: "section 2 A1 acceptance" (the V2 document's section 2). Status: "blocked-decision".

The row is a set of decisions followed by one build. The five parts are:

1. **Activation (settled).** XR-10 is decided: push-to-talk only (V2:424-425). ADR-0050 section 2 says the microphone opens only on an explicit user act (`docs/architecture/decisions/ADR-0050.md` lines 33-37). Speech in is a user `Message` with its input modality recorded (ADR-0050.md line 30).
2. **Where capture and speech-to-text run (XR-4, ANSWERED: placement A, owner-answers-r59.md:43 item 6).** Options A, B and C are listed at V2:369 onward. The owner index says "Leave open. Decide after the A0a and A0c reports. No CSP change before then." (index:37).
3. **Which VAD and STT engines (PV-1, survey in progress).** The candidates are Silero VAD (ext:323), whisper.cpp, and Parakeet TDT v3 (V2:78). The Parakeet licence conflict is unresolved (PAR-1, index:129; `docs/research/2026-12-parakeet-licence-check.md` lines 41-66). The Silero licence question is a separate open item (`docs/research/2026-12-v2-a0a-survey.md`, Gaps item 5). [STALE-LABEL fyq1037: register row 13 CLEAR, MIT (tag v6.0 read 2026-12-07, 2026-12-v2-licence-register.md:58); the PyPI 6.3 build tag is still unread.] [2026-12-07, fyq1080] Correction: r59:48 "no VAD in A1" (Q-A1-14) takes VAD out of A1 scope, so the VAD choice is not an A1 input. The five parts above stay the row's full scope for later slices.
4. **Telemetry gate (XR-9, ANSWERED: uniform gate (a), owner-answers-r59.md:43 item 5).** Every component must be telemetry-off and verified before adoption (V2:414). The index records the recommendation "option (a), a uniform gate" (index:42), which the owner has not yet taken.
5. **The build itself (V2-A1).** Acceptance is "section 2 A1 acceptance" (V2:481). V2-A1 also needs P26 (V2:134).

## 2. What the repo already has (base f2c0ab08)

### 2a. Not found: voice capture, VAD, STT or audio code

- A search of `*.py`, `*.ts`, `*.tsx`, `*.js`, `*.html` and `*.json` for `whisper`, `getUserMedia`, `silero`, `vad`, `stt`, `microphone` and `speech` returns no voice code. The only hits are the word "whisper" in prose in `claude_sessions/web/stage.js:1756` and `:2636`, and in `tests/test_stage.py:1188`. None is a speech path.
- No audio or voice code under `archeus/` or `claude_sessions/`. The word "voice" appears only in prose, for example `claude_sessions/plan_execute.py:337` ("council voice"), `claude_sessions/versions.py:619` ("worker's only voice") and `claude_sessions/web/app.js:5509` (vendor JS excluded). [STALE at bfff19d9, 2026-12-11 (fyq1435): `claude_sessions/versions.py:619` is a comment about the update button; `git grep -i voice` finds no hit in `claude_sessions/versions.py`.]
- No `modality` field exists in `archeus/` or `claude_sessions/` (grep returned nothing). `Message` is at `archeus/core/domain/entities.py:698`, and its docstring names no modality. V2:77 says the same; the grep is the re-check on base.

### 2b. The CSP that a browser VAD would need to change

- `archeus/api/auth.py:41-42` sets `script-src 'self'` with no `'wasm-unsafe-eval'`, plus `default-src`, `connect-src`, `img-src` and `frame-ancestors`. Option B (SPA VAD in WASM) would need a CSP change, as V2:369 and ext:332 note.

### 2c. Evidence that exists as documents, not code

- `docs/research/2026-12-v2-a0a-survey.md` (the PV-1 survey, in progress) and `docs/research/2026-12-v2-a0c-survey.md` (the shell probe that covers option B's QtWebEngine question) are tracked.
- `docs/research/2026-12-xr9-telemetry-gate-design-note.md` is tracked and is the XR-9 note the index cites (index:42).
- `docs/research/2026-12-pv1-benchmark-gate-plan.md` is tracked. Its report is not written (r64:25).

### 2d. Not found

- No PV-2 note, test, fixture or ADR draft by any name. No `PV2R` or `PV-2` owner id exists in `docs/` before this note.
- No record of a microphone permission path in QtWebEngine: the audit and V2:369 both list it as unverified.

## 3. Design options

These options are the three XR-4 options from V2:369 onward, plus the defer option.

**A. Native sidecar capture, VAD and STT.** Capture, VAD and STT run in a native process. Text crosses to Core through the existing client path. Pro: no CSP change; audio never enters the page; matches "shell and tray friendly" (V2:372). Con: packaging gaps are named in V2:372, and no PWA. The native process must be checked against the Windows wheel gap for Python 3.10 (ext:334, NV). That gap is not verified: `docs/research/2026-12-v2-a0a-survey.md` line 151 says the onnxruntime 1.30 claim was not re-verified, and line 125 gives onnxruntime 1.32.0 as requiring Python >=3.11 (see also `docs/research/2026-12-pv1-benchmark-gate-plan.md` line 209).

**B. SPA capture and VAD, local STT.** One capture path in the page; VAD in WASM; STT local. Pro: one code path for all clients. Con: CSP change (`'wasm-unsafe-eval'`, `archeus/api/auth.py:41-42`); QtWebEngine permission unverified (V2:374); needs A0c before the decision (V2:481).

**C. External provider.** Audio leaves the device. Pro: simplest engine setup. Con: needs an ADR-0035 provider rule and a terms check (V2:376), and raises the privacy sub-choices that XR-4 leaves open (V2:377).

**D. Defer PV-2.** Keep the row blocked and build nothing until PV-1 reports and XR-4 is decided. Pro: no decision taken early. Con: no path for V2-A1 to start; the PV-1 survey stays open with no build target.

## 4. Recommendation: option A, pending the A0a report

Take option A as the working option, and confirm it or drop it when the A0a report is in. Reasons: it keeps the CSP unchanged (`archeus/api/auth.py:41-42`), keeps audio out of the page, and does not need the QtWebEngine permission answer that option B depends on. Its main risk, packaging, is checked in the A0a report and not assumed here. No CSP change is made before XR-4 is decided (index:37). Parakeet stays out of any shipping path until PAR-1 is settled (PV2R-Q3).

## 5. First tests (names and what each asserts; no code)

Proposed location: new test modules beside the existing voice-free tests. Names only; none is written here. These are for V2-A1, not for this note.

1. `test_capture_opens_only_on_push_to_talk`: the capture start is reachable only from an explicit user activation event; no start on launch, timer or incoming message (ADR-0050.md lines 33-37).
2. `test_csp_unchanged_under_option_a`: the CSP string at `archeus/api/auth.py:42-43` equals its current value, with no `'wasm-unsafe-eval'`.
3. `test_audio_not_retained_after_transcription`: after one utterance is transcribed, no audio buffer or file remains in the store or on disk (the default for PV2R-Q4).
4. `test_transcript_persisted_only_as_user_message`: the transcript becomes one user `Message` carrying the activation id, and nothing is written before activation.
5. `test_engine_provenance_recorded_on_message`: each voice message records the engine name and version, so a later engine change is visible (ADR-0050 section 9 per V2:77).
6. `test_parakeet_refused_without_par1`: the engine registry refuses Parakeet TDT v3 on any shipping path while PAR-1 is open.
7. `test_engine_with_telemetry_on_refused`: an engine whose manifest does not record telemetry off is not adopted (XR-9, option a).
8. `test_local_path_makes_no_outbound_connection`: with option A, capture and STT make no network call (a socket guard in the test).

## 6. Owner questions

Each has one recommendation. The owner decides. The ids are in index section 2.23 (`index:375-379`).

- **PV2R-Q1:** Is option A the working XR-4 option, decided after the A0a report, with A0c needed only if option B stays in play? **Recommendation: yes; decide XR-4 after A0a and call A0c only if option B is kept.** **Owner answer: placement A (owner-answers-r59.md:43).** This follows V2:134 and V2:481, which make A0c conditional on option B. It differs from the index row V2-XR4 (index:37), which says "Decide after the A0a and A0c reports" with no condition. [2026-12-07, fyq1080] Answer: r59:43 item 6 "XR-4 placement A". Under V2:481 A0c is required only if option B is chosen, so A0c is not needed (reading of the condition; the owner did not write it). Settled.
- **PV2R-Q2:** Does the XR-9 uniform gate (index:42, option a) apply to every voice engine, including Silero, whisper.cpp and sherpa-onnx? **Recommendation: yes, every voice engine passes the same telemetry-off check before adoption.** [2026-12-07, fyq1080] Answer: r59:43 item 5 "XR-9 harness counts, uniform gate (a)". "Uniform" covers every engine, so yes. Settled (reading: the owner did not name Silero, whisper.cpp or sherpa-onnx).
- **PV2R-Q3:** Is Parakeet TDT v3 excluded from any PV-2 engine candidate on a shipping path until PAR-1 is settled? **Recommendation: yes; a local benchmark that ships nothing may still run, as V2:78 allows.** [2026-12-07, fyq1080] Still open after r59: r59 has no Parakeet answer.
- **PV2R-Q4:** Is raw audio kept after transcription? **Recommendation: no; the audio stays in memory for the one utterance and is discarded after transcription.** **Owner answer: no raw-audio retention (owner-answers-r59.md:43).** [2026-12-07, fyq1080] Same answer, cite r59:43 item 6: "no raw-audio retention". Settled. The V2 row leaves this as a sub-choice (V2:377).
- **PV2R-Q5:** Must the Silero licence question be settled before any VAD engine is chosen? **Recommendation: yes; Silero is the VAD candidate in the row (ext:323), and its licence is a separate open item (`docs/research/2026-12-v2-a0a-survey.md`, Gaps item 5).** [2026-12-07, fyq1080] Partly: r59:48 "no VAD in A1" keeps VAD out of A1, so no VAD licence is needed for A1. The question itself (settle the licence before any VAD choice) is not answered; still open for a later VAD slice.

## Q-A1 answers from r59 with no PV2R id (2026-12-07, fyq1080)

Recorded so the A1 scope is not lost. Quoted from r59 as written; "(sugg)" is the sheet's own tag.

- r59:48 (PV-2 line): Q-A1-2 "review required"; Q-A1-3 "act cap 30 s"; Q-A1-4 "minimal indicator window in A1"; Q-A1-10 "transcript retention as typed text"; Q-A1-11 "sidecar log = times, durations, engine id, error codes only"; Q-A1-12 "Italian required"; Q-A1-9 "sidecar own Python environment (sugg)"; Q-A1-13 "Windows built-in speech included as baseline (sugg)".
- r59:45 (second ten): Q-A1-7 "(b) local owner action on the machine (sugg)"; Q-A1-8 "OS-protected store (DPAPI / Credential Manager) (sugg); read-only code check of the repo's existing store needed first"; Q-A1-1 "key-state probe in the sidecar (rec)"; Q-A0c-1 "B1 alone counts for the tray (sugg)".

## 7. Risks and failure modes

- **Packaging.** Option A's main named risk (V2:372) is unverified. The A0a report must test it on the Python 3.10 wheel gap (ext:334). The gap itself is not verified (`docs/research/2026-12-v2-a0a-survey.md` line 151; `docs/research/2026-12-pv1-benchmark-gate-plan.md` line 209).
- **Engine licences.** Parakeet is blocked for shipping (PAR-1). Silero's licence is open. [STALE-LABEL fyq1037: register row 13 CLEAR, MIT (2026-12-v2-licence-register.md:58).] Until both are settled, whisper.cpp is blocked by the Whisper weights row (`docs/research/2026-12-v2-licence-register.md` line 44, UNKNOWN; `docs/research/2026-12-pv1-benchmark-gate-plan.md` line 44; LIC-PS-Q13, index:194). sherpa-onnx is CLEAR as a runtime (register row 7); each model needs its own row (pv1 plan line 45). Correction 2026-12-07 (fyq1066): Silero is register row 13 at register:59, status CLEAR (MIT, tag v6.0; the fyq1037 note above cites :58). The Whisper weights row is register:48, status CONFLICT, not line 44 and not UNKNOWN (register row 2).
- **Permission path.** Option B depends on a QtWebEngine microphone permission that has not been verified (V2:374). Option A avoids it, but the choice is still open.
- **Privacy.** The row's privacy rule (XR-4) is not decided. Raw-audio retention is a sub-choice (PV2R-Q4). No privacy claim is made here beyond the default in PV2R-Q4.

## 8. Limits of this note

- Docs only. Nothing was run: no audio capture, no model load, no test, no build, no network call.
- No latency, accuracy, size or CPU number is given; none was measured. The A0a survey holds the measurements when it reports.
- The repo search in 2a covers the file types named there; a missed file type would not be seen.
- Owner ruling text is taken from the tracked proposal file, not from any untracked owner-answers file.

## 9. Sources

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`: lines 75, 77, 78, 134, 369-377, 414, 426, 480, 481, 500.
- `docs/architecture/decisions/ADR-0050.md`: lines 30, 33-37.
- `docs/research/2026-12-v2-owner-decisions-index.md`: lines 37 (V2-XR4), 42 (V2-XR9), 129 (PAR-1).
- `docs/research/2026-12-v2-row-status-audit-r64.md`: lines 25 (PV-2), 44 (PV-21), 24 (PV-1).
- `docs/research/2026-10-external-research.md`: lines 323, 331-335.
- `docs/research/2026-12-parakeet-licence-check.md`: lines 41-66.
- `docs/research/2026-12-v2-a0a-survey.md`, `docs/research/2026-12-v2-a0c-survey.md`, `docs/research/2026-12-xr9-telemetry-gate-design-note.md`.
- `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md`: line 11.
- `docs/architecture/decisions/ADR-0053.md`: line 3.
- `archeus/api/auth.py`: lines 41-42. `archeus/core/domain/entities.py`: line 698.
- `claude_sessions/web/stage.js`: lines 1756, 2636. `tests/test_stage.py`: line 1188.

## 10. Still open after r59 (2026-12-07, fyq1080)

- PV2R-Q3 (Parakeet excluded from shipping until PAR-1): no r59 answer.
- PV2R-Q5 (Silero licence settled before any VAD choice): VAD is out of A1 (r59:48), the question itself is not answered.
- Q-A1-5 and Q-A1-6 thresholds: "stay open until the A0a report" (r59:48).
- Status (line 3): DRAFT stays. r59 has no acceptance of this note (readiness O-7).

## Open design gaps (Codex r69, 2026-12-10)

Source: `D:\Archeus\.collab\reviews\CODEX-REVIEW-design-v2-r69-voice.md` (VERDICT: CHANGES, three rows) and `D:\Archeus\.collab\runs\triage-codex-design-v2-r69.md` (all three rows confirmed). Cite check at base `a61cc1f9` (card fyq1357): ADR-0050:34, `archeus/core/application/conversation.py:186-195` and the layer file section 3.1 at `:276` held. The review's cite `:105` is the "## 7. Risks" heading; the 30 s act cap is at `:102` (cited below). Each entry is a proposal for the owner (owner question Q131 in `D:\Archeus\.collab\runs\owner-questions-r55.md`). Nothing here is decided, and no requirement or test in this note is changed. The threat entry draft (`:64`) and the wake word note (`:86`) carry "(see PV-2 note, Open design gaps r69-N)" tags.

1. **r69-1. No defined end of capture when the client, the key or the indicator is lost (P1; ADR-0050:34, this note `:102`).** ADR-0050 says the microphone "closes when the act ends". The only end rule in this note is the act cap of 30 s (Q-A1-3, `:102`), and the threat entry (`docs/research/2026-12-v2-microphone-threat-entry-draft.md:64`) covers activation, indicator and cap only. A client crash, a lost key-up, an indicator exit or a device removal leaves the capture open until the cap.
   PROPOSED: a sidecar-owned deadline plus an activation lease that the client renews. Losing the lease, the indicator, the key or the device closes the microphone at once and releases the device. Fault-injection checks are listed as an A1 entry criterion.

2. **r69-2. A late or truncated transcript can land in the next turn (P2; layer `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:276`, this note `:82`).** The layer file requires a generation guard and device-change recovery (section 3.1, row "Interruption"). This note records the activation id (`:82`) but has no acceptance or invalidation rule. The existing command stores supplied text directly as a user `Message` (`archeus/core/application/conversation.py:186-187`).
   PROPOSED: every capture, decode and review step carries the activation generation. A cancel or a device loss invalidates it, a late result of an old generation is dropped, and incomplete audio needs an explicit review before it becomes a `Message`.

3. **r69-3. A false wake accept can store background speech as user input (P2; wake word note `docs/research/2026-12-pv21-wake-word-design-note.md:86`, this note `:102`).** The contract "activation creates one user message" has no handling for a single false accept, and the review-required rule (Q-A1-2, `:102`) is not applied to it. The existing message command can create a mission at once (`archeus/core/application/conversation.py:192-195`).
   PROPOSED: a detector activation creates only volatile capture and review state. A separate Send creates the `Message`. Test: a false activation followed by a cancel stores nothing.
