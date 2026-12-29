# PV-4 spoken output and sentence chunking: design note

Status: design note, docs only. Dated 2026-12-06. Base commit 3d7b8a74 (branch pv20-fyq699).
No code, no tests, no install, no network, and no existing document changed. Repo facts are
cited as repo-relative path:line and were read in this worktree on the date above. Anything the
repo does not show is marked UNVERIFIED with what would verify it. Owner questions are listed
with one recommendation each and are not decided here.

Why PV-4: of the parked V2 phases with no design note, PV-4 has the most direct dependencies
(PV-18, XR-8, XR-9; `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:483`) and gates PV-15 (`:494`); PV-11 (`:490`) depends on XR-8 and cross-refs PV-4. r64 verdict: BLOCKED-DECISION (`docs/research/2026-12-v2-row-status-audit-r64.md`).

## 1. Scope

In scope (what PV-4 is, V2:483 and V2:155-175):
- client-side TTS of messages, cards and Attention text that Core already returned (Attention text: open question R65F-01, section 7);
  DECIDED by the owner Q299 2026-12-12: speech output (TTS) runs in a shell-fed sidecar (option 1, the r55 recommendation), so the client-side placement above no longer holds. V2 layer text at V2:161-166 still says client-side and needs its own edit.
- sentence-boundary chunking of the text before synthesis;
- half-duplex first: the microphone is muted while speaking, if A1 is present;
- the A2 acceptance measures: time to first audio, interruption latency, CPU while speaking,
  and "an interruption never changes mission state unless XR-8 says so".

Out of scope (owned by other rows):
- the spoken "stop" grammar and barge-in: dropped, interruption is key or button only (owner OPEN-PV4-BARGEIN, 2026-12-02, r59);
- what an interruption cancels in Core (XR-8, its own design note);
- the TTS engine choice (PV-18 survey, A0b);
- spoken Attention items as a separate client surface (PV-15);
- the own-call retry rule for streams (PV-12).

## 2. Sourced facts

| # | Fact | Source |
|---|---|---|
| F1 | PV-4 is "Spoken output, sentence chunking, half-duplex first", phase V2-A2, depends on PV-18, XR-8, XR-9, status parked | V2:483 |
| F2 | PV-15 (spoken Attention items) is parked behind PV-4; PV-11 (interrupting a streamed reply) depends on XR-8 and cross-refs PV-4 | V2:490, V2:494 |
| F3 | V2-A2 prerequisite: "A0b reported" | V2:158 |
| F4 | Spoken output needs no A1, and neither does interruption (key or button only; spoken barge-in is dropped, r59). Voice output speaks text Core already returned, so it can serve typed conversations too | V2:158-160 |
| F5 | A2 boundary: client-side TTS, sentence-boundary chunking, half-duplex (mic muted while speaking, if A1 present), playback stop client-local | V2:161-166 |
| F6 | A2 security boundary: nothing spoken that the screen would not show | V2:168 |
| F7 | A2 acceptance: time to first audio, interruption latency, CPU while speaking, no mission-state change unless XR-8 says so | V2:169-174 |
| F8 | A2 decisions: XR-8, the A0b engine choice, XR-9 | V2:157 |
| F9 | ADR-0050 §3: speech out renders text Core already returned, never speaks what the screen would not show | `docs/architecture/decisions/ADR-0050.md:38-40` |
| F10 | ADR-0050 §4: interrupting speech stops playback in the client; it is not a stop verb; what else an interruption cancels is XR-8 (open) | `ADR-0050.md:41-43` |
| F11 | XR-8 options: (a) client-local playback stop only; (b) also cancel the producing own call. Index recommendation (a) | V2:405-412; `docs/research/2026-12-xr8-design-note.md`; owner index V2-XR8 |
| F12 | XR-9 (telemetry off and verified before adopting a third-party component) blocks A1, A2, A4, A5 | V2:414-421 |
| F13 | Shared gate list at V2:109 says "Every production phase also carries the shared gates"; XR-9 is its bullet at V2:112; V2:421 lists A1, A2, A4, A5. A2 is in both | V2:109-112, V2:421 |
| F14 | The A0b survey exists and names a benchmark table (latency, quality, interruption and cancellation, streaming, offline, resources, APIs, licence) and "an engine shortlist for A2 and the cancellation facts XR-8 needs" | `docs/research/2026-12-v2-a0b-tts-survey.md` (table at V2:296-312 as cited by the r64 audit) |
| F15 | PV-18 status "ready-to-research" is stale: the survey is written; the shortlist is blocked by LIC-G1 and LIC-G4 | r64 audit, row PV-18 (`docs/research/2026-12-v2-a0b-tts-survey.md:103-109`) |
| F17 | Jarvis (X12): half-duplex (mute while speaking) is the simplest echo control; Fury (X13): interrupt keeps the partial, sentence-boundary stream, mid-stream errors raised, never truncated | V2:584-585 |
| F18 | Code: no TTS, sentence chunker or playback code in `archeus/` (grep for `tts`, `text-to-speech`, `sentence`, `barge` in `archeus/**/*.py`: no speech code; prose-only matches, e.g. `archeus/cli/tui/present.py:95`, `archeus/cli/tui/screens.py:275`, `archeus/core/application/grammar.py:14`, `archeus/core/knowledge/passes.py:93`) | repo grep, 2026-12-06 |

## 3. Dependency chain

```
A0b survey (PV-18) ── engine shortlist, LIC-G1, LIC-G4 ──┐
XR-8 (a or b) ─────────────────────────────────────────┼─► PV-4 ─► V2-A2 acceptance ─► PV-11, PV-15
XR-9 (telemetry off, verified) ────────────────────────┘
A1 (PV-2) ── only for the half-duplex mic mute ──► PV-4 (optional part)
```

PV-4 can start its design work now, but no engine is chosen until A0b's shortlist clears its
licences (F15). The XR-8 choice changes only the cancel path, not the chunking or playback.

## 4. Threat-model text (proposed, not filed)

Proposed "Residual risks" entry for `docs/architecture/pv20-threat-model.md` or ADR-0051 §3
(where it belongs is UNVERIFIED; see §8):

> Spoken output reads text that Core already returned. Risks: (1) text the screen does not show
> is spoken (a mismatch between the card view and the speech input); (2) playback continues after
> the user interrupts (a client bug); (3) the open microphone hears the speaker output and feeds
> it back as user input (echo), until half-duplex is in force. Mitigations: speak only the
> payload the client renders; playback stop is client-local and tested; microphone muted while
> speaking when A1 is present; no spoken output path bypasses the client render function. (see Open design gaps r71-2)

Neither `pv20-threat-model.md` nor ADR-0051 §3 has a TTS or speech-output entry today (grep: no hits).

## 5. Acceptance test names (red, names only, no code)

- `test_speech_out_speaks_only_text_core_returned`
- `test_speech_out_never_speaks_text_absent_from_rendered_card`
- `test_sentence_chunker_splits_on_sentence_boundaries_only`
- `test_sentence_chunker_keeps_partial_on_interrupt` (Fury mechanism, F17)
- `test_playback_stop_is_client_local_and_leaves_mission_state_unchanged`
- `test_interrupt_cancels_own_call_only_when_xr8_option_b_is_decided`
- `test_microphone_muted_while_speaking_when_a1_present`
- `test_spoken_stop_routes_through_grammar_as_user_message` (A2 evidence, V2:172-173)
- `test_time_to_first_audio_recorded_against_a0b_baseline` (measurement, not a pass gate yet)

## 6. Risks without a mitigation yet

| Risk | Why it matters | Mitigation status |
|---|---|---|
| Engine licence blocks the A0b shortlist (LIC-G1, LIC-G4) | A2 cannot pick an engine, so PV-4 has no synthesis code to test | Owner: the licence register rows (`docs/research/2026-12-v2-licence-register.md`) |
| XR-8 undecided | Cancel path and PV-11 wait on it | Owner question below |
| Echo without A1 | Without the mic, half-duplex is moot; echo risk exists only once A1 is in | Mitigation text in §4; no test of it exists |
| XR-9 scope for A2 unclear | V2:109 says every production phase; V2:421 omits A3a but includes A2 | Owner to confirm the reading; the r64 audit flags the same |
| Sentence chunking on mixed-language text (English, Italian) | Italian boundaries are UNVERIFIED | UNVERIFIED (§8, U3) |

## 7. Owner questions (one recommendation each, not decided)

1. **XR-8 (interruption scope).** Options (a) client-local playback stop only, (b) also cancel the
   own call as a recorded command distinct from `stop`. **Recommendation: (a)**, as the owner
   index already recommends (section 2.1, V2-XR8). Under (b), PV-4 needs a cancel command in the V1 command set.
2. **XR-9 reading for A2.** Does the telemetry gate apply to the A2 engine as a production
   component? **Recommendation: yes, apply it to A2**, because V2:109 says "Every production
   phase also carries the shared gates" and V2:421 is the list that omits A3a, not A2.
3. **Half-duplex without A1.** Should PV-4 ship speech output with no microphone mute at all until
   A1 exists? **Recommendation: yes**, ship output without mute and gate half-duplex on A1, since
   F4 says output does not need A1.
4. **Engine selection timing.** Pick the A2 engine only after the A0b shortlist and licence
   clearance (F15)? **Recommendation: yes**, no engine work before the licence question is
   answered.

5. **Open questions from the r65 audit** (`docs/research/2026-12-v2-notes-consistency-r65-fyq711.md`, section 1). Not decided here; each has one recommendation in the owner index under the same id (section 2.25 or 2.26). Constraints kept: ADR-0050 section 2 (push-to-talk, closes on release, `docs/architecture/decisions/ADR-0050.md:33-34`) and ADR-0054 (the Windows execution boundary, `docs/architecture/decisions/ADR-0054.md:21-29`).
   - **R65F-01** (index 2.26): Attention text is in this note's scope (`:16`) while spoken Attention is opt-in in PV-15 (V2:195). Same id in PV-15 section 6.
   - **R65F-02** (index 2.25): section 1 says an interruption stops playback in the client (ADR-0050 section 4) but names no trigger; does a key or button stop it? Same id in PV-5 section 6.
   - **R65F-03** (index 2.25): does a hotkey press during playback open the microphone, given the mute at `:18`? Same id in PV-5 section 6.
   - **R65F-06** (index 2.26): is an announcement cut off mid-phrase counted as announced, given the partial kept on interrupt (`:82`)? Same id in PV-15 section 6.

## 8. UNVERIFIED items

- **U1.** Whether the A0b survey's engine shortlist is complete. Verify: read
  `docs/research/2026-12-v2-a0b-tts-survey.md` in full; this note read only the summary table
  references.
- **U2.** That the A0b survey's measurement table (F14) is the one at V2:296-312. Verify: open the
  V2 doc at those lines and compare with the survey.
- **U3.** Whether Italian sentence boundaries are handled by the chosen engine. Verify: a
  listening and chunking test on the fixed Italian text set after A0b.
- **U4.** Whether the threat-model entry belongs in `pv20-threat-model.md` or ADR-0051 §3.
  Verify: the P20 owner decision (not recorded in the repo).
- **U5.** That LIC-G1 and LIC-G4 are still open. Verify: the owner-decisions index rows at
  `docs/research/2026-12-v2-owner-decisions-index.md:182` and `:185` (r64 cites them).
- **U6.** Whether a half-duplex mute exists in the client today. Verify: no client code under
  `archeus/` covers speech; a client-side check needs the client repo.
- **U7.** Latency and CPU targets for A2. Verify: no numeric targets in V2:169-174; they come from
  the A0b baseline, which is not measured.
- **U8.** Whether XR-8 option (a) is enough for PV-11 (streamed text reply interrupt). Verify:
  the PV-11 row (V2:490) says only "no mission state change without a recorded command"; the
  own-call stream behaviour is unverified because PV-12 has no stream code (r64, row PV-12).

## 9. Sources read

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` lines 112, 155-175, 296-312, 405-421, 483-494, 584-585
- `docs/architecture/decisions/ADR-0050.md` lines 38-43
- `docs/research/2026-12-xr8-design-note.md` (sections 1-2)
- `docs/research/2026-12-v2-row-status-audit-r64.md` (rows PV-4, PV-18; section 3.2)

## Open design gaps (Codex r71, 2026-12-10)

Source: `.collab/reviews/CODEX-REVIEW-design-v2-r71-desktop.md` (VERDICT: CHANGES, row 2) and `.collab/runs/triage-codex-design-v2-r71.md` (r71-2 REAL, design gap). Cite check at base `6262eb1b` (card fyq1361): layer file `:169` and `:184`, this note `:67`, `archeus/core/application/attention.py:64` (see the r87 section of `docs/research/2026-12-v2-notes-weak-cites-r73.md`). Nothing here is decided. This entry is a proposal for the owner (owner question Q134 in `.collab/runs/owner-questions-r55.md`). No step, threat text or acceptance name in this note is changed.

1. **r71-2. Queued speech can say text that is no longer true (P2 in Codex r71; this note `:67` to `:72`, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:169`, `archeus/core/application/attention.py:64`).** The layer requires spoken text that the screen would show (`:169`). Section 4 checks only the rendered payload (`:71`), and neither this note nor the layer says what happens to queued synthesis or audio while it waits. Core Attention is mutable snapshot data: `attention.py:64` reads the pending approvals when called. INFERRED trigger: an approval is resolved, the conversation is switched or a credential is revoked while audio is still queued, so obsolete text is still spoken.
   PROPOSED: Each queued utterance carries its source revision and the client generation, and is dropped when either moves (source removal, navigation, revocation or interruption); add acceptance cases.
