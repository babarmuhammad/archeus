# V2-A1 microphone entry for ADR-0051 §3 (paste candidate, merged)

Citation check 2026-12-07 (fyq1126): GONE: docs/architecture/decisions/ADR-0051.md:65 (quote 'as the pointer. ADR-0051 has no table: the entry u': never in file history); docs/architecture/pv20-threat-model.md:78 (quote 'as the pointer. ADR-0051 has no table: the entry u': never in file history); archeus/node/staging.py:314 (quote 'scrub_text': never in file history); archeus/core/application/authorization.py:116 (quote 'mxc_pins.artifact': never in file history).

Card fyq1090, phase A0, kind docs. Base `7fe5287c`. Merges the fyq1024 entry (`docs/research/2026-12-v2-a1-microphone-threat-entry.md`, rows M1 to M8, owner points O1 to O9) and the fyq1072 coverage check (`docs/research/2026-12-v2-microphone-threat-entry-draft.md`, rows M9 to M12, owner points N1 to N4). Docs only: no code, no test, no network. None was run.

## 0. Where it goes, and what the owner does

- **Where:** paste below ADR-0051 §3 item 3, after the last bullet at `docs/architecture/decisions/ADR-0051.md:65`. Keep the bullet at `:61` as the pointer. ADR-0051 has no table: the entry uses the column headings of the threat model's Boundary tables (`docs/architecture/pv20-threat-model.md:78`).
- **CONFLICT B (placement).** fyq1024 §1 proposes a new Boundary 9 in the threat model, after `docs/architecture/pv20-threat-model.md:123-128`, with the `:234` bullet pointing to it. fyq1072 N4 says paste into ADR-0051. This file follows the brief and N4. Owner picks one; the other becomes a pointer. See section 3.
- **When:** the owner pastes after answering Q46 (`D:\Archeus\.collab\runs\owner-questions-r55.md`, Q46) per owner point id (O1 to O9, N1 to N4). Until then the entry is a draft.
- **Labels.** PLANNED: a decision sets the control and nothing is built. Qualifier "(decided)" = owner answer or accepted ADR sentence; "(DRAFT note)" = PV-2 or PV-3 design note, not accepted (readiness E18, E19). fyq1024's DECIDED and PROPOSED map to PLANNED here, as fyq1072 does. BUILT: **zero controls built**. CSP (`archeus/api/auth.py:42`), `redact` and `scrub_text` (`archeus/core/brain/intent.py:167`) and launcher pins (`archeus/node/staging.py:314`) are precedent only. MISSING: no control and no decision fixes it. Every row: native evidence NOT_RUN.
- **Readiness E20** (`docs/research/2026-12-v2-a1-readiness.md:104`) marks push-to-talk activation MET. That is a decision label, not a build; it does not turn any PLANNED here into BUILT.
- `r59:N` = `D:\Archeus\.collab\runs\owner-answers-r59.md` line N. Untracked, so a reader of the base cannot open it; the PV-2 and PV-3 notes and the readiness note quote the same lines.

---

## Entry for the owner to paste

### Boundary 9: microphone (V2-A1)

Nothing in this boundary is built. The "Mitigation as built" column reads as the decided, proposed or missing control, with its label first.

**Assets.** The microphone device. The raw audio of one push-to-talk act, held in memory, capped at 30 s (`r59:48` Q-A1-3). The transcript, stored as typed text in the conversation (`r59:48` Q-A1-10). The engine and model identity and version that produced the text (PV-3 note `docs/research/2026-12-pv3-message-modality-design-note.md:58-59`). The sidecar log, which holds times, durations, engine id and error codes only (`r59:48` Q-A1-11).

**Entry points.** The push-to-talk act, a hotkey or a button (ADR-0050.md:33-34). The capture sidecar process (placement A, `r59:43` item 6; PV-2 note `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md:61-63`). The message route, `archeus/api/routes.py:879` `post_message`, which will take `modality` (PV-3 note `:93`, `:97`). The audio buffer (M9). Temp files and the model file on disk (M10, M11). The engine files and the sidecar's own Python environment (`r59:48` Q-A1-9). The operating system audio device, which any local process can name.

**Actors.** The owner, acting on the machine. A local process running as the user. A hostile or buggy client. A model or an automation, which must never open the microphone (ADR-0050.md:35). An engine or model vendor. Bystanders in the room.

| # | Threat | Mitigation as built | Evidence | Open |
|---|---|---|---|---|
| M1 | Capture without the owner's act: an automation, a model, a timer, boot or idle opens the microphone, or capture runs between acts | PLANNED (decided): push-to-talk only. The microphone opens only on an explicit act, is visibly active while open, and closes when the act ends. An automation or model never opens it. Nothing is captured between activations (ADR-0050.md:33-36; XR-10 at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:428`). PLANNED (decided): act cap 30 s (`r59:48` Q-A1-3). PLANNED (decided): minimal indicator window in A1 (`r59:48` Q-A1-4). PLANNED (DRAFT note): `test_capture_opens_only_on_push_to_talk` (PV-2 note `:69`). MISSING: nothing enforces the cap or draws the indicator; no capture code exists | native NOT_RUN | O4: indicator form and what it shows; the cap has no enforcement point named. Start authority: O2 (N3) |
| M2 | Audio kept after transcription: on disk, in a temp file, in a log, in the page file or in a crash dump | PLANNED (decided): no raw-audio retention. The audio stays in memory for one utterance and is discarded after transcription (`r59:43` item 6, PV2R-Q4; PV-2 note `:85`). PLANNED (decided): sidecar log limited to times, durations, engine id and error codes (`r59:48` Q-A1-11). PLANNED (DRAFT note): `test_audio_not_retained_after_transcription` (PV-2 note `:71`). Temp files and crash dumps: MISSING, see M10 and O1 | native NOT_RUN | O1 (with N1): "discarded" is not defined for memory that can be paged out, for temp files the engine may write, or for crash dumps. CONFLICT C with M10 |
| M3 | A transcript approves, confirms, re-arms or decides by voice alone | PLANNED (decided): an approval or destructive confirmation is never accepted by voice alone (ADR-0050.md:32; `r59:45` item 2 "never by voice alone; confirm card needs a tap"). PLANNED (decided): the confirm card is a tap (`r59:45` item 2). PLANNED (DRAFT note): refusal `voice_origin_refused`, HTTP 403, when `modality` is `voice` and the body carries `decision` or `confirm`, checked before the `confirm` branch at `archeus/api/routes.py:887` and before the approve scope check at `:899` (PV-3 note `:97`, which says `:896`; reason and status from `r59:55` O5). PLANNED (DRAFT note): `test_voice_origin_decision_refused_403` (PV-3 note `:142`) | native NOT_RUN; unit only once built | O3: the refusal trusts a `modality` the client declares. The server cannot prove speech origin (PV-3 note `:99`). The tap is client-side and the server cannot see it |
| M4 | Another local process reads the audio stream, opens the device, or posts text into Core as if it were the sidecar | PLANNED (decided): capture in a native sidecar, not in Core (ADR-0050.md:65-66) and not in the page (PV-2 note `:61-63`; `r59:43` item 6). PLANNED (decided): the sidecar holds no provider credential (ADR-0050.md:60). This separates the process. It does not stop another process of the same user from opening the same device. MISSING: device exclusivity under Windows; sidecar channel authentication (PV-2 note `:61` says only "the existing client path"); a sidecar identity of its own | native NOT_RUN | O2 (with N3): the identity question waits for the PV-20 decision |
| M5 | The STT or VAD engine, or its model file, phones home, or a different model is swapped in | PLANNED (decided): an engine makes no LLM call and is a device component, not a routed model (ADR-0050.md:55-57). PLANNED (decided): a third-party component runs with telemetry off and verified, uniform gate (a) (ADR-0050.md:61; `r59:43` item 5). PLANNED (decided): each voice message records `stt_model` and `stt_version` (`r59:55` O4; PV-3 note `:58-59`). PLANNED (DRAFT note): socket guard `test_local_path_makes_no_outbound_connection` (PV-2 note `:76`); refusal of an engine without a telemetry-off manifest (`:75`); refusal of Parakeet TDT v3 while PAR-1 is open (`:74`). MISSING: model-file integrity check (M11) | native NOT_RUN | Per-component telemetry proof: PV-14 Q1 to Q7 unanswered (readiness E12, `docs/research/2026-12-v2-a1-readiness.md:96`). Silero licence open (PV-2 note `:86`). Model integrity: O5 |
| M6 | Prompt injection through speech: spoken words steer a model or a tool | PLANNED (decided): speech is a user `Message` in the same grammar, intent and command path as typed text (ADR-0050.md:30-31). PLANNED (decided): model text is never parsed into a tool call (ADR-0050.md:50-51). PLANNED (decided): no assistant-side tools (ADR-0050.md:46-47). PLANNED (decided): transcript review before it is sent (`r59:48` Q-A1-2 "review required"). MISSING: the content of the review screen and whether Send is a separate tap are not decided | native NOT_RUN | O6. CONFLICT A with M12 |
| M7 | Accidental capture of other people or background speech | PLANNED (decided): push-to-talk and the 30 s cap (M1). PLANNED (decided): no VAD in A1 (`r59:48` Q-A1-14). PLANNED (decided): no wake word; PV-21 needs an amendment of ADR-0050 §2 first (ADR-0050.md:37-38). MISSING: bystander notice and recording consent (no answer, no legal review) | native NOT_RUN | O7: bystanders. O8 and CONFLICT D: "no VAD" as a control |
| M8 | Speech content persists in the Core store longer than the owner expects | PLANNED (decided): transcript retention as typed text (`r59:48` Q-A1-10). The body is the `Message` body (PV-3 note `:44`; `archeus/infra/db/rows.py:105-114`). MISSING: no voice-specific retention or deletion test | none | O9: no shorter retention in A1; the deletion test is missing |
| M9 | The audio buffer outlives the act: paged out, kept after a failed or cancelled transcription, or reused by the next act | PLANNED (DRAFT note): discarded after transcription (PV2R-Q4, `r59:43` item 6; cross-ref M2). MISSING: no byte cap, no zeroing, no release rule for a failed or cancelled run | native NOT_RUN | O1. Add test: after a failed STT run the buffer is released (fyq1072 §2) |
| M10 | The capture wrapper or the STT engine writes audio or partial text to a temp file that survives the act | MISSING: nothing in V2 forbids it, and no audio code exists to write one. Cross-ref M2 native scan | native NOT_RUN | N1. CONFLICT C with M2 |
| M11 | A different model, or a patched engine file, is loaded | MISSING: no pin of the model file and no refusal on mismatch. Precedent only: launcher pins (`archeus/node/staging.py:314`, `mxc_pins.artifact`); SHA-256 over rules (`archeus/core/application/authorization.py:116`) | native NOT_RUN; unit test needed | O5. A swap shows only through provenance (`stt_model`, `stt_version`, M5) |
| M12 | STT output carries a home path, a secret or an instruction, and reaches a model unscrubbed | MISSING for voice: STT output is not typed by the user and has no scrub. Typed user text passes unscrubbed by design (`archeus/core/brain/intent.py:167`, user `m.text` passed without `scrub_text`; `archeus/core/application/public.py:43-45`, "typed, kept byte for byte") | native NOT_RUN | N2. CONFLICT A with M6 |

**Scope note.** If XR-4 moves from placement A to option B (in-page capture, a CSP change at `archeus/api/auth.py:42`, and a QtWebEngine permission that is unverified, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:321`, `:378`) or option C (audio leaves the device, ADR-0035), this entry is wrong on M4 and M5 and must be reopened first.

---

## 1. CONFLICT marks (both texts kept)

- **CONFLICT A: M6 against M12, scrub of speech text.**
  - fyq1024 M6, Open column (`docs/research/2026-12-v2-a1-microphone-threat-entry.md:43`): "Speech content that reaches a model is the same surface as typed input and is not controlled by this boundary."
  - fyq1072 M12 (`docs/research/2026-12-v2-microphone-threat-entry-draft.md:74`; failure row `:60`): MISSING for voice; typed text is unscrubbed by design.
  - Cites: ADR-0050.md:30-31; `archeus/core/brain/intent.py:167`; `archeus/core/application/public.py:43-45`. Owner: N2.
- **CONFLICT B: placement.**
  - fyq1024 §1 (`docs/research/2026-12-v2-a1-microphone-threat-entry.md:23`): new Boundary 9 in the threat model after `docs/architecture/pv20-threat-model.md:123-128`, with the `:234` bullet pointing to it.
  - fyq1072 N4 (`docs/research/2026-12-v2-microphone-threat-entry-draft.md:87`): paste into ADR-0051.
  - Cites: `docs/architecture/decisions/ADR-0051.md:58-65`; `docs/architecture/pv20-threat-model.md:123-128`, `:234`. Owner: N4 (section 3).
- **CONFLICT C: temp files, M2 against M10.**
  - fyq1024 M2 (`docs/research/2026-12-v2-a1-microphone-threat-entry.md:39`): discard DECIDED; its native check scans temp dirs for audio bytes (`:56`).
  - fyq1072 M10 (`docs/research/2026-12-v2-microphone-threat-entry-draft.md:69`; `:50`): temp files MISSING, no rule.
  - Cites: PV-2 note `:71`, `:85`. Resolution in this entry: temp files are MISSING (no rule); the temp-dir scan is evidence for the N1 rule, not a control.
- **CONFLICT D: "no VAD" as a control.**
  - fyq1024 M7 (`docs/research/2026-12-v2-a1-microphone-threat-entry.md:44`): Q-A1-14 "no VAD" conflicts with the layer bullet; OPEN.
  - fyq1072 §1d (`docs/research/2026-12-v2-microphone-threat-entry-draft.md:58`): "no VAD" listed as a PLANNED control.
  - Cites: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:138`; `r59:48`. Owner: O8.

## 2. Owner points (deduplicated, each once)

Each line keeps every source id. Recommendation first.

- **O1 (fyq1024 O1) with N1 (fyq1072 N1): audio, temp files, crash dumps.** Recommend: audio stays in a byte buffer that is never written to a file; the sidecar writes no file during an act; crash dumps for the sidecar are off or excluded; a native scan after one utterance (temp dirs, engine cache, sidecar log for audio bytes) is the evidence.
- **O2 (fyq1024 O2) with N3 (fyq1072 N3): sidecar channel, identity, start authority.** Recommend: the sidecar posts text through the origin gate like the other clients (`archeus/api/origin.py`; T15 at `docs/architecture/pv20-threat-model.md:109`); it holds no Core token and does not read `run/local-token`; capture starts only from the client's activation event over that channel, with no timer and no Core-side start; a separate sidecar identity waits for the PV-20 decision. Q-A1-7 "(b) local owner action on the machine" has no question text in any tracked file: the owner restates it (`r59:45` item 3).
- **O3 (fyq1024 O3): declared modality.** Recommend: refuse `decision` and `confirm` from the sidecar's origin whatever `modality` says; keep the `voice` check as a second line; the tap stays a client rule with a test.
- **O4 (fyq1024 O4): indicator and cap.** Recommend: an on-screen window that shows "listening" and a 30 s countdown while the act is open, closing with the act; the cap is enforced in the sidecar, not the page.
- **O5 (fyq1024 O5) with M11 (fyq1072 §1c, §2): model integrity.** Recommend: pin the SHA-256 of each engine model file in its manifest; refuse a load on mismatch; record the hash with `stt_model` and `stt_version`; answer PV-14 Q1 to Q7 first.
- **O6 (fyq1024 O6): review step.** Recommend: the review shows the full transcript as plain text with a separate Send button; no auto-send; nothing is sent by voice.
- **O7 (fyq1024 O7): bystanders.** Recommend: rely on push-to-talk, the indicator and the cap only; add a user-facing line that the owner is responsible for others' consent; make no legal claim in the product.
- **O8 (fyq1024 O8): VAD and endpointing.** The base already annotates the conflict: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:138` reads "VAD and endpointing (no VAD in A1: owner-answers-r59.md:48, Q-A1-14; the endpointing mechanism is not settled there, see readiness C2)", and C2 is at `docs/research/2026-12-v2-a1-readiness.md:193`. Recommend: the owner rewrites that bullet to "endpointing, no VAD in A1; mechanism open (readiness C2)", or confirms no VAD and drops the bullet. The owner edits the layer document; this entry does not.
- **O9 (fyq1024 O9): transcript retention.** Recommend: keep the typed-text rule (Q-A1-10); add a deletion test that covers voice transcripts; no shorter retention in A1.
- **N2 (fyq1072 N2): scrub of a voice transcript before storage (M12).** Recommend: run the transcript through `scrub_text` with the user's home paths before it is stored as a `Message`, because STT output is not typed by the user. Typed text is unchanged.
- **N4 (fyq1072 N4): which draft to paste.** Satisfied by this file: one merged entry, M1 to M12. The placement question is CONFLICT B. Recommend: paste below ADR-0051 §3 (`:65`) and keep a one-line pointer at `pv20-threat-model.md:234`.

## 3. Sources and limits

- Base `7fe5287c`. Cites were re-read on that base, with corrections against the drafts: `routes.py:876` is the slash catalogue, so `post_message` is `:879` (PV-3 note `:42` repeats the stale 876); the approve scope check is `:899`, not `:896` (PV-3 note `:97`, `:42`-`:43`); PV-3 note `:135` is blank (the unknown-value test is `:137`) and the decision-refusal test is `:142`, not `:140`. Stale cites that the drafts carry, such as readiness `:33`, `:75` and `:27`, are not reused: E11 is now at `docs/research/2026-12-v2-a1-readiness.md:95`.
- The matrix row at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:525` already reads "placement now DECIDED, A" on the base. Not a V2 edit from this entry.
- Owner answers are in the untracked coordination folder (`r59:N`), outside this base.
- Docs only. Nothing was run: no capture, no engine load, no test, no network call.
