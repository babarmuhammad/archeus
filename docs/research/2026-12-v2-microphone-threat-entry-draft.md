# V2-A1 microphone threat entry: coverage check against ADR-0051 §3 (draft, card fyq1072)

Re-anchored 2026-12-07 (fyq1157), on base `508373ea`. Old text kept below.
- `archeus/core/application/authorization.py:116` (GONE row, note line 54, M11 precedent): CHANGED in use. Line 116 is the docstring of `policy_version` (`:115`): a policy-version stamp recorded on decisions and approvals, not a pin of a file, and nothing refuses on mismatch (same finding as the paste note). The M11 precedent this entry relies on does not hold; owner question Q72 in `D:\Archeus\.collab\runs\owner-questions-r55.md`.
- `scrub_text` (N2): an identifier, not a file cite. It is defined at `archeus/core/homes.py:235` and imported at `archeus/core/brain/intent.py:18`.

Citation check 2026-12-07 (fyq1126): GONE: `archeus/core/application/authorization.py:116` (`artifact` not in the file; no removing commit).

Card fyq1072, phase A0, kind docs. Base `452c2015`. Docs only: no product code, no test, no network, no edit to
ADR-0051, `docs/architecture/pv20-threat-model.md` or `ARCHEUS_V2_ASSISTANT_LAYER.md`.

This note builds on the fyq1024 draft `docs/research/2026-12-v2-a1-microphone-threat-entry.md` (commit `8494e325`),
which already holds the Boundary 9 table M1 to M8 and owner points O1 to O9. It does not repeat that table. It checks
the surfaces the ADR-0051 §3 list names (asset, who can reach it, entry points, failures) against that table, adds
rows M9 to M12 where the draft has no row, and records a control label for each item with a cite.

## Labels

- **PLANNED**: a decision (owner answer or accepted ADR sentence) or a DRAFT design note sets the control. Nothing is built.
  The draft's DECIDED and PROPOSED both map here.
- **BUILT**: code on the voice path enforces the control. None exists: no audio, capture, STT or voice code is on the base
  (`docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md:28`, grep of `archeus/`, `claude_sessions/`, `clients/`).
  Controls built for other surfaces are precedent only, never BUILT here.
- **MISSING**: no control, or the decision leaves the detail open. A MISSING row is unevidenced, never safe.

## 1. Coverage table

Each row: the surface, the existing draft row (M#) or NEW, the control, its label, and the cite.

### 1a. Assets and actors

| Surface | Draft row | Control | Label | Cite | Gap |
|---|---|---|---|---|---|
| Raw audio of one act | M2 | Held in memory for one utterance, discarded after transcription | PLANNED | `r59:43` item 6 (PV2R-Q4); PV-2 note `:85`, test `:71` | "discarded" undefined for paged memory (O1) |
| Transcript | M8, M6 | Stored as typed text in the `Message` body | PLANNED | `r59:48` Q-A1-10; `archeus/core/application/conversation.py:126` (`post_message`) | no voice-specific deletion test (O9) |
| Microphone device | M4 | Capture in a native sidecar, not Core, not the page | PLANNED | ADR-0050 `:65-66`; `r59:43` item 6 | device exclusivity under Windows is not evidenced; MISSING for the other-process case |
| Engine and model identity | M5 | `stt_model` and `stt_version` recorded on each voice message | PLANNED | `r59:55` O4; PV-3 note `:58-59` | record only; no integrity check (O5) |
| Sidecar log | M2 | Times, durations, engine id, error codes only | PLANNED | `r59:48` Q-A1-11 | no rule against audio or transcript text in crash output (N1) |

### 1b. Who can reach it

| Actor | Draft row | Control | Label | Cite | Gap |
|---|---|---|---|---|---|
| Owner at the machine | M1 | Push-to-talk, visible while open, 30 s cap | PLANNED | ADR-0050 `:33-36`; `r59:48` Q-A1-3, Q-A1-4 | indicator and cap not built |
| Automation or model | M1 | Never opens the microphone | PLANNED | ADR-0050 `:35` | none in code |
| Another local process as the user | M4 | Sidecar holds no provider credential | PLANNED | ADR-0050 `:60` | no channel auth for sidecar (O2); a same-user process can open the device (M4) |
| Client that sends a forged `modality` | M3 | `voice_origin_refused` 403 on `decision` or `confirm` | PLANNED | PV-3 note `:97`, `:140`; `r59:55` O5 | server cannot prove speech origin (M3 Open) |

### 1c. Entry points

| Entry point | Draft row | Control | Label | Cite | Gap |
|---|---|---|---|---|---|
| Capture start (hotkey or button) | M1, NEW N3 | Start only from an explicit activation event | PLANNED | ADR-0050 `:33-34`; PV-2 note `:69` (test 1); `ARCHEUS_V2_ASSISTANT_LAYER.md:191` | who may send "start" to the sidecar is not decided (N3). Q-A1-7 "(b) local owner action on the machine" has no question text (`r59:45` item 3) |
| Audio buffer | NEW M9 | In memory, one utterance | PLANNED | PV2R-Q4 (`r59:43` item 6) | no zeroing rule, no page-file or hibernation rule, no buffer cap in bytes |
| STT engine process | M4, M5 | Separate process in the sidecar; telemetry-off gate | PLANNED | ADR-0050 `:55-61`; `r59:43` item 5 (XR-9 uniform gate); placement A (`r59:43` item 6) | no process confinement; the sidecar has no identity (O2) |
| Temp files | NEW M10 | None stated | MISSING | none in V2 or the draft; no audio code exists to write one | the STT engine or the wrapper may write temp WAV files. Needs a rule (N1) |
| Logs | M2 | Sidecar log limited to times and codes | PLANNED | `r59:48` Q-A1-11 | Core error path redacts its own detail (`archeus/api/server.py:145`, `redact`), but that path is not the sidecar's; no test |
| Model file on disk | NEW M11 | Hash pin of the model in its manifest, refuse on mismatch | MISSING | draft O5 (recommendation only, no answer); precedent: `archeus/node/staging.py:314` (`mxc_pins.artifact`, reviewed SHA-256 pins for the launcher) and `archeus/core/application/authorization.py:116` (sha256 over rules) | no decision on model pins; a swapped file is seen only through provenance |

### 1d. Failures

| Failure | Draft row | Control | Label | Cite | Gap |
|---|---|---|---|---|---|
| Capture without consent | M1, M7 | Push-to-talk, indicator, 30 s cap; no VAD, no wake word (see PV-2 note, Open design gaps r69-1) | PLANNED | ADR-0050 `:33-38`; `r59:48` Q-A1-3, Q-A1-4, Q-A1-14 | indicator not built; bystander consent OPEN (O7) |
| Audio or transcript left on disk | M2, M9, M10 | No raw-audio retention; no temp file rule | PLANNED for M2, MISSING for temp files | PV2R-Q4 (`r59:43` item 6); test `:71` | temp files and crash dumps (N1) |
| Transcript reaches a prompt unscrubbed | NEW M12 | None for voice. Typed user text is kept byte for byte on purpose | MISSING | `archeus/core/brain/intent.py:167` (user `m.text` passed without `scrub_text` or `redact`; other authors scrubbed); `archeus/core/application/public.py:43-45` ("typed, kept byte for byte") | voice text is a user `Message`, so it takes the typed path. STT output is not typed by the user (N2) |
| Planted or swapped model | NEW M11 | None for STT models | MISSING | see §1c Model file | no pin, no refusal (O5) |
| Audio leaves the machine | M5 | Engine is a device component; telemetry-off gate; socket guard test; CSP stays `default-src 'self'` | PLANNED (policy); the CSP is precedent, not BUILT | ADR-0050 `:55-61`; PV-2 note `:76` (test 8); `archeus/api/auth.py:41-42` (CSP) | the socket-guard test does not exist; PV-14 per-component proof open (readiness E12) |

## 2. New rows, in the draft's terms

- **M9 Audio buffer.** Threat: the raw audio stays in a buffer that outlives the act (paged out, kept after a failed
  transcription, reused by the next act). Control: PLANNED (PV2R-Q4). Gap: no byte cap, no zeroing, no rule for a
  failed transcription. Test to add: after a failed STT run the buffer is released.
- **M10 Temp files.** Threat: the capture wrapper or the STT engine writes audio or partial text to a temp file that
  survives the act. Control: MISSING. Gap: nothing in V2 forbids it. Test to add: a scan of the temp directories and
  the engine cache after one utterance (the draft's M2 native check covers this, but it is not a rule).
- **M11 Planted model.** Threat: a different model or a patched engine file is loaded. Control: MISSING. Precedent only:
  the launcher pins (`staging.py:314`). Test to add: a model whose hash differs from its pin is refused.
- **M12 Transcript into a prompt.** Threat: STT output carries a home path, a secret or an instruction, and reaches the
  model unscrubbed. Control: MISSING for voice; typed text is unscrubbed by design (`public.py:43-45`). Test to add: a
  voice transcript passes through whatever scrub the owner picks (N2) before storage.

## 3. Owner questions raised here (new; O1 to O9 are in the fyq1024 draft)

- **N1 Temp files and crash dumps (M10, M2).** Recommend: the sidecar writes no file in the act; crash dumps for the
  sidecar are off or excluded; a native scan after one utterance is the evidence.
- **N2 Scrub of a voice transcript before storage (M12).** Recommend: run the transcript through `scrub_text` with the
  user's homes before it is stored as a `Message`, because STT output is not typed by the user. Typed text stays as it is.
- **N3 Who may start capture in the sidecar (E1, M1).** Recommend: only the client's activation event, carried over the
  sidecar channel with the same credential rule as O2; no timer, no Core-side start. The owner's Q-A1-7 answer has no
  question text, so the owner should restate it.
- **N4 Paste candidate.** Recommend: paste the fyq1024 entry (Boundary 9) and merge §1 rows M9 to M12 into its table
  before pasting; M1 to M8 stay as written.

## 4. Limits

- Docs only. No capture, no engine load, no test, no network call. Nothing was run.
- Every cite is re-read on base `452c2015`. Line numbers in the fyq1024 draft come from `5b41530f` and are not reused
  here without a re-read.
- Owner answers are in the untracked coordination folder (`D:\Archeus\.collab\runs\owner-answers-r59.md`, `r59:N`).
