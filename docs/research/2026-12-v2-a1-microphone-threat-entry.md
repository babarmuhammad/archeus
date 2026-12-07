# V2-A1 microphone threat-model entry (draft for the owner to paste)

Re-anchored 2026-12-07 (fyq1128), on base `1fd5e2b5`. Old text kept below. Code citations opened on that base:
- `archeus/api/routes.py:876` (M-row "The message route", post_message): MOVED to `:879`. `:876` is the slash catalogue (`return 200, {'commands': slash.catalogue()}`); `def post_message(req):` is at `:879`. Paste `:879`; the paste note (§3) already corrects this.
- `archeus/api/auth.py:42` (CSP, §0 precedent of the paste note): OK, `CSP = (...)` at `:42`.
- `archeus/infra/db/rows.py:105-114` (M8, body of the Message): OK, `encode()` at `:105` writes the non-promoted fields as body JSON.
- `archeus/api/origin.py` (O2, sidecar channel): CHANGED. `ORIGIN_ENFORCEMENT_ENABLED = False` at `:17`, pinned False by `tests/v1/unit/test_api_origin.py:94`. The origin gate does not enforce for any client on this base, so O2 as written does not hold; open question Q56 in `D:\Archeus\.collab\runs\owner-questions-r55.md`. Do not paste O2 as a settled control.

Card fyq1024, work item W3 of the A1 readiness note (`docs/research/2026-12-v2-a1-readiness.md:75`, gap E11 at `:33`).
Base: `5b41530f`. Phase A0, kind docs. No product code, no test, no edit to `docs/architecture/pv20-threat-model.md`,
the ADRs or `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`. The owner pastes the entry in section 1.

Why it is needed: V2 readiness rule 3 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:104`) and the A1 security
boundary (`:143`) require a microphone threat-model entry (ADR-0051 §3, `docs/architecture/decisions/ADR-0051.md:58-65`,
microphone named at `:61`). The threat model names the surface only (`docs/architecture/pv20-threat-model.md:234`).

Labels used here, in the threat model's own terms:
- **DECIDED**: an owner answer or an accepted ADR sentence fixes the control. Nothing is built.
- **PROPOSED**: a design note sets the control or test. The notes are DRAFT, not accepted (`docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md:3`, `docs/research/2026-12-pv3-message-modality-design-note.md:3`; readiness E18, E19).
- **OPEN**: no answer exists, or the answer leaves the detail to the build.
- Evidence follows `docs/architecture/pv20-threat-model.md:22-36`. There is no code, so every row reads **native NOT_RUN** (no run against the real device, the real engine or the real boundary) and is unevidenced, never safe.

Sources outside the base: the owner answers are in the coordination folder (`D:\Archeus\.collab\runs\owner-answers-r59.md`, cited here as `r59:N`). That file is not tracked, so a reader of the base cannot open it; the readiness note and both design notes quote the same lines.

---

## 1. Entry for the owner to paste

Suggested place: a new section "Boundary 9: microphone (V2-A1)" after the Boundary 6 to 8 table
(`docs/architecture/pv20-threat-model.md:123-128`), and the "Future surfaces" bullet at `:234` pointing to it.

### Boundary 9: microphone (V2-A1)

Nothing in this boundary is built. The "Mitigation as built" column reads as the decided or proposed control, with its label first.

**Assets.** The microphone device. The raw audio of one push-to-talk act, held in memory, capped at 30 s (`r59:48` Q-A1-3). The transcript, stored as typed text in the conversation (`r59:48` Q-A1-10). The engine and model identity and version that produced the text (PV-3 note `:57-59`). The sidecar log, which holds times, durations, engine id and error codes only (`r59:48` Q-A1-11).

**Entry points.** The push-to-talk act, a hotkey or a button (ADR-0050 §2, `docs/architecture/decisions/ADR-0050.md:33-34`). The capture sidecar process (placement A, `r59:43` item 6; PV-2 note `:61-63`). The message route, `archeus/api/routes.py:876` `post_message`, which will take `modality` (PV-3 note `:93`, `:97`). The engine files and the sidecar's own Python environment (`r59:48` Q-A1-9). The operating system audio device, which any local process can name.

**Actors.** The owner, acting on the machine. A local process running as the user. A hostile or buggy client. A model or an automation, which must never open the microphone (ADR-0050.md:35). An engine or model vendor. Bystanders in the room.

| # | Threat | Mitigation as built (decided or proposed, none built) | Evidence | Open |
|---|---|---|---|---|
| M1 | Capture without the owner's act: an automation, a model, a timer, boot or idle opens the microphone, or capture runs between acts | [DECIDED] push-to-talk only: the microphone opens only on an explicit act, is visibly active while open, closes when the act ends; an automation or model never opens it; nothing is captured between activations (ADR-0050.md:33-36; XR-10 at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:428`). [DECIDED] act cap 30 s (`r59:48` Q-A1-3). [DECIDED] minimal indicator window in A1 (`r59:48` Q-A1-4). [PROPOSED] `test_capture_opens_only_on_push_to_talk` (PV-2 note `:69`) | native NOT_RUN | [OPEN] indicator form and what it shows (its window is A1 build work, readiness E20); the 30 s cap has no enforcement point named (owner point O4) |
| M2 | Audio kept after transcription: on disk, in a temp file, in a log, in the page file or in a crash dump | [DECIDED] no raw-audio retention (`r59:43` item 6); the audio stays in memory for one utterance and is discarded after transcription (PV-2 note `:85`, PV2R-Q4, answered by `r59:43` item 6). [DECIDED] sidecar log limited to times, durations, engine id and error codes (`r59:48` Q-A1-11). [PROPOSED] `test_audio_not_retained_after_transcription` (PV-2 note `:71`) | native NOT_RUN | [OPEN] "discarded" is not defined for memory that can be paged out, for temp files the engine may write, or for crash dumps (owner point O1) |
| M3 | A transcript approves, confirms, re-arms or decides by voice alone | [DECIDED] an approval or destructive confirmation is never accepted by voice alone (ADR-0050.md:32); `r59:45` item 2: "never by voice alone; confirm card needs a tap". [DECIDED] the confirm card is a tap (`r59:45` item 2) and is built from A1 (`r59:43` item 9). [PROPOSED] refusal `voice_origin_refused`, HTTP 403, when `modality` is `voice` and the body carries `decision` or `confirm`, before `decide_by_message` (PV-3 note `:97`; answer `r59:55` O5). [PROPOSED] `test_voice_origin_decision_refused_403` (PV-3 note `:140`) | native NOT_RUN; unit only once built | [OPEN] the refusal trusts a `modality` the client declares: a client that sends `text` for a spoken transcript passes the check (PV-3 note `:99`, the server cannot prove speech origin). The tap is client-side and the server cannot see it (owner point O3) |
| M4 | Another local process reads the audio stream, opens the device, or posts text into Core as if it were the sidecar | [DECIDED] capture in a native sidecar, not in Core (ADR-0050.md:65-66) and not in the page (PV-2 note `:61-63`, placement A, `r59:43` item 6). [DECIDED] the sidecar holds no provider credential (ADR-0050.md:60). This separates the process; it does not stop another process from opening the same device | native NOT_RUN | [OPEN] device exclusivity under Windows; how the sidecar authenticates to Core (PV-2 note `:61` says only "the existing client path"; no auth is decided); whether the sidecar gets an identity of its own, as the PV-20 AppContainer proposal does for executions (owner point O2) |
| M5 | The STT or VAD engine, or its model file, phones home, or a different model is swapped in | [DECIDED] an engine makes no LLM call and is a device component, not a routed model (ADR-0050.md:55-57). [DECIDED] a third-party component runs with telemetry off and verified: uniform gate (a) (ADR-0050.md:61; `r59:43` item 5). [DECIDED] each voice message records `stt_model` and `stt_version` (`r59:55` O4; PV-3 note `:58-59`, `:63`). [PROPOSED] socket guard `test_local_path_makes_no_outbound_connection` (PV-2 note `:76`); refusal of an engine without a telemetry-off manifest (`:75`); refusal of Parakeet TDT v3 while PAR-1 is open (`:74`) | native NOT_RUN | [OPEN] the per-component telemetry proof: PV-14 Q1 to Q7 unanswered (readiness E12); no integrity check on the model file, so a swap shows only after the fact through provenance (owner point O5); Silero licence open (PV-2 note `:86`) |
| M6 | Prompt injection through speech: spoken words steer a model or a tool | [DECIDED] speech is a user `Message` in the same grammar, intent and command path as typed text (ADR-0050.md:30-31). [DECIDED] model text is never parsed into a tool call (ADR-0050.md:50-51). [DECIDED] no assistant-side tools (ADR-0050.md:46-47). [DECIDED] transcript review before it is sent (`r59:48`, PV-2 Q-A1-2 "review required") | native NOT_RUN | [OPEN] what the review screen shows and whether Send is a separate tap (owner point O6). Speech content that reaches a model is the same surface as typed input and is not controlled by this boundary |
| M7 | Accidental capture of other people or background speech | [DECIDED] push-to-talk and the 30 s cap (M1). [DECIDED] no VAD in A1 (`r59:48` Q-A1-14). [DECIDED] no wake word: it is PV-21 and needs an amendment of ADR-0050 §2 first (ADR-0050.md:37-38) | native NOT_RUN | [OPEN] bystander notice and recording consent: no answer and no legal review (owner point O7). [OPEN] Q-A1-14 "no VAD" conflicts with the A1 architecture bullet "VAD and endpointing" (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:138`; readiness `:27` and C2) (owner point O8) |
| M8 | Speech content persists in the Core store longer than the owner expects | [DECIDED] transcript retention as typed text (`r59:48` Q-A1-10). The body is the `Message` body (PV-3 note `:44`; `archeus/infra/db/rows.py:105-114`), so a voice message is removed the same way a typed one is | none | [OPEN] no voice-specific retention or deletion test; the transcript is kept as long as any typed message (owner point O9) |

**Scope note.** If XR-4 moves from placement A to option B (in-page capture, a CSP change at `archeus/api/auth.py:42`, and a QtWebEngine permission that is unverified, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:321`, `:378`) or option C (audio leaves the device, ADR-0035), this entry is wrong on M4 and M5 and must be reopened first.

---

## 2. Tests or evidence that would move each label

| Threat | Moves to | Test or evidence needed |
|---|---|---|
| M1 | DECIDED becomes built | Unit: capture start reachable only from an explicit activation event (PV-2 note `:69`); unit: capture stops at 30 s. Native: owner-present run showing the indicator on while open and off at the act end (native partial). |
| M2 | DECIDED becomes built | Unit: `test_audio_not_retained_after_transcription` (PV-2 note `:71`). Native: after one utterance, a scan of the temp dirs, the engine's cache and the sidecar log for audio bytes; a check that crash dumps for the sidecar are off or excluded. |
| M3 | PROPOSED becomes built | Unit: `test_voice_origin_decision_refused_403` and its `confirm` twin (PV-3 note `:140`); unit: `modality` is refused unless `voice` or `text` (PV-3 note `:135`). Client test: the confirm card has no Enter or voice path. |
| M4 | DECIDED becomes built, and gains evidence | Native: an owner-present probe in which a second local process tries to open the device and to post to Core while the sidecar holds it; the result recorded either way. Unit: the sidecar channel is refused without its credential. The identity question (O2) must be answered first. |
| M5 | DECIDED plus PROPOSED become built | Unit: socket guard (PV-2 note `:76`), engine refusal (`:74`, `:75`). Native: PV-14 capture per component, owner present (readiness E12). Unit: a model file whose hash differs from its pin is refused (no test exists; needs owner point O5). |
| M6 | DECIDED becomes built | Unit: voice and text reach the same command path (`ARCHEUS_V2_ASSISTANT_LAYER.md:145-146`). Client test: nothing is sent without the review step. |
| M7 | OPEN becomes DECIDED | A written owner answer to O7 and O8; no test changes the label on its own. |
| M8 | OPEN becomes DECIDED | A written answer to O9; then a test that deleting a conversation removes its voice transcripts. |

---

## 3. Open points for the owner (one recommendation each)

- **O1 (M2) Discard of audio.** Recommend: keep the audio in a byte buffer that is never written to a file, and turn off or exclude crash dumps for the sidecar; the native scan in section 2 decides it.
- **O2 (M4) Sidecar channel and identity.** Recommend: the sidecar posts text through the same origin gate as the other clients (`archeus/api/origin.py`, T15 in the threat model), holds no Core token and does not read `run/local-token`; a separate identity waits for the PV-20 decision.
- **O3 (M3) Declared modality.** Recommend: refuse `decision` and `confirm` from the sidecar's origin whatever `modality` says, and keep the `voice` check as a second line; the tap stays a client rule with a test.
- **O4 (M1) Indicator and cap.** Recommend: an on-screen window that shows "listening" and a 30 s countdown while the act is open, closing with the act; enforce the cap in the sidecar, not the page.
- **O5 (M5) Model integrity.** Recommend: pin the SHA-256 of each engine model file in its manifest, refuse a load on mismatch, and record the hash with `stt_model` and `stt_version`; answer PV-14 Q1 to Q7 first.
- **O6 (M6) Review step.** Recommend: the review shows the full transcript as plain text, with a separate Send button; no auto-send, and nothing is sent by voice.
- **O7 (M7) Bystanders.** Recommend: rely on push-to-talk, the indicator and the cap only, add a user-facing line that the owner is responsible for others' consent, and make no legal claim in the product.
- **O8 (M7) VAD conflict.** Recommend: strike the "VAD and endpointing" bullet at `ARCHEUS_V2_ASSISTANT_LAYER.md:138` to match Q-A1-14 (no VAD in A1); the owner edits the layer document.
- **O9 (M8) Transcript retention.** Recommend: keep the typed-text rule (Q-A1-10) and add a deletion test that covers voice transcripts; no shorter retention in A1.

Notes on the sources (not owner points):
- Q-A1-7 "(b) local owner action on the machine" (`r59:45` item 3) has no question text in any tracked file, so this entry does not rely on it.
- The layer document's matrix row at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:525` still reads "OPEN (placement)" although `r59:43` item 6 answers it. The owner relabels it; this entry does not.

---

## 4. Limits

- Docs only. Nothing was run: no capture, no engine load, no test, no network call.
- Every citation is on base `5b41530f`. The PV-2 and PV-3 notes quote line numbers from older bases (`f2c0ab08` and others); those were re-read where cited here, and the line numbers above are the base's.
- The owner-answer lines are in the untracked coordination folder, outside this base.
