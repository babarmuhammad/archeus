# V2-A1 readiness (card fyq1023)

Re-anchored 2026-12-08 (fyq1193), on base `5e88cd74`. Old text kept below. Lines marked MOVED or CHANGED give the new anchor on that base; each was opened at the cited line and at the new line, and its identifier grepped:
- MOVED: `tools/v2_research/a0a_bench.py:125-126` (`sherpa_onnx` stub): now `tools/v2_research/a0a_bench.py:253` (`def sherpa_onnx`, still `raise NotImplementedError`).

Refreshed 2026-12-07 (fyq1152). Base a7105fc4 (staging head). Checked: the commits to V2 research and tools since the status section of fyq1087 (fdda5d6c and later). No verdict (MET, OPEN-OWNER, OPEN-OWNER-ACTION, OPEN-WORK, CONFLICT) changed. Changed rows, with the commit and the cite on this base:

| Row | Status now | What changed since the status section | Commit | Cite on base a7105fc4 |
|---|---|---|---|---|
| E6 | MET, unchanged | Cite moved: the "NO ENGINE MEASURED" verdict is now on line 5 (line 3 is the citation check) | a302b480 | `docs/research/2026-12-v2-a0a-results.md:5` |
| E7 | OPEN-OWNER-ACTION + OPEN-WORK, unchanged | Cite moved: the adapters-are-stubs open item is now line 74. The bench gained an output-file refusal; no engine was run | a302b480, f296ae13 | `docs/research/2026-12-v2-a0a-results.md:74`; `tools/v2_research/a0a_bench.py` (no run) |
| E11 | OPEN-WORK, unchanged | CHANGED: owner question Q56 is open. The sidecar origin gate is off, so the microphone entry's O2 ("through the origin gate") is not a live control; the owner answers Q56 before the ADR-0051 entry (W3). Q56 has no O row (the same gap as Q46) | 5d556aa2 (index 2.36), ffd7b3b0 | `archeus/api/origin.py:17`; `tests/v1/unit/test_api_origin.py:94`; `docs/research/2026-12-v2-a1-microphone-threat-entry.md:7` |
| E12 | OPEN-OWNER + OPEN-OWNER-ACTION, unchanged | CHANGED: gap G2 is closed. The guard now also refuses and records `sendto`, `sendmsg`, `gethostbyname`, `gethostbyname_ex`, `gethostbyaddr` and `getnameinfo`, so "gethostbyname, getnameinfo and sendto are not hooked" is stale. G1 (whisper.cpp child env), G3 (one process only) and G5 (module bound before the guard) stay open, so the guard is still not a pass | 2712d507, 59e3036c, 881c3edd | `tools/v2_research/a0a_bench.py:57`, `:62`, `:65`; `docs/research/2026-12-v2-pv14-telemetry-proof-procedure.md:52` (G2), `:59` (G3), `:67` (G5) |
| E16 | OPEN-WORK, unchanged | Cite moved: the "NOT MEASURED" row is now A0a-H line 20 (was 18) and section 1a is line 45 (was 43). The endpoint mode refuses an existing `--endpoint-out` file (f296ae13); still no engine run | d1c1f337, f296ae13 | `docs/research/2026-12-v2-a0a-harness-design.md:20`, `:45` |
| E18 | OPEN-OWNER, unchanged | Cite moved: the "DRAFT, not accepted" line is now PV-2 note line 5 (line 3 is the citation check) | d1c1f337 | `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md:5` |
| W2, C3 | card work and conflict, unchanged | Cite moved, as E16: A0a-H line 20 and line 45 | d1c1f337 | `docs/research/2026-12-v2-a0a-harness-design.md:20`, `:45` |

Not changed, checked: E1 to E5, E8 to E10, E13 to E15, E17, E19 (PV-3 note line 3 still DRAFT), E20 to E23, E24 (the 2d754bae TTS wheel check covers TTS candidates, not the STT path), W1 (`a0a_bench.py:122`, `:189`, `:224-225`, `:285` still hold). Register row 2 is still CONFLICT (`docs/research/2026-12-v2-licence-register.md:50`) and row 13 still CLEAR (`:61`). The PV-9, PV-12, PV-27, PV-24, PV-6 and A0b questions (index 2.35, 2.37 to 2.40) touch no A1 row.

Citation check 2026-12-07 (fyq1126): MOVED: `tools/v2_research/a0a_bench.py:125-126` -> line 224 (`sherpa_onnx` defined there, moved from line 125); `tools/v2_research/a0a_bench.py:33-52` -> line 122 (`faster_whisper` defined there, moved from line 33). 

Date: 2026-12-07. Base: ce00e009 (staging head, last two batches merged). Phase A0, kind docs.
Research and docs only. No product code, no tools code, no test run, nothing installed or downloaded.
The layer document is not edited; section 4 is a paste block for the owner.

Short keys: **V2** = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`. **r59** = `D:\Archeus\.collab\runs\owner-answers-r59.md`.
**r52** = `D:\Archeus\.collab\runs\owner-answers-r52.md`. **Q55** = `D:\Archeus\.collab\runs\owner-questions-r55.md`.
**PRIM** = `docs/research/2026-12-v2-licence-register-primary-sources.md`. **REG** = `docs/research/2026-12-v2-licence-register.md`.
**GATE** = `docs/research/2026-12-pv1-benchmark-gate-plan.md`. **A0a-R** = `docs/research/2026-12-v2-a0a-results.md`.
**A0a-H** = `docs/research/2026-12-v2-a0a-harness-design.md`. **A0c-R** = `docs/research/2026-12-v2-a0c-probe-results.md`.

Verdicts: MET (the line proves it) · OPEN-OWNER (owner decision missing) · OPEN-OWNER-ACTION (only the owner can act on the machine) ·
OPEN-WORK (a card can do it, hours in section 3) · CONFLICT (sources disagree, quoted in section 5).

## Status on 2026-12-07 (fyq1087)

Dated view of the rows as they stand today. No existing line is rewritten. Where a summary line below is now wrong, a dated correction sits directly under it (count line, W1, W7, card-work total, section 4a, C8). Sources: row labels of fyq1065, fyq1067, fyq1072, fyq1080, fyq1081 and fyq1083 (E11, E14, E16, E24, W4, W5, C7) and their triage files `.collab/runs/triage-fyq1065.md`, `-1067`, `-1072`, `-1080`, `-1081`, `-1083`. Owner questions are in `.collab/runs/owner-questions-r55.md` (Q42, Q46, Q48, plus Q43 for O-6).

### 0a. E rows: status now

| Row | Status now | Moved by |
|---|---|---|
| E1-E6, E8, E10, E20 | MET, unchanged | no label today |
| E7 | OPEN-OWNER-ACTION + OPEN-WORK, unchanged | no label today; A0a-R still has no measured engine |
| E9 | OPEN-OWNER-ACTION, unchanged | no label today |
| E11 | OPEN-WORK, unchanged | fyq1072: coverage check in `docs/research/2026-12-v2-microphone-threat-entry-draft.md` (rows M9 to M12, owner points N1 to N4 in Q46). The ADR-0051 entry is not written |
| E12, E13, E15 | OPEN-OWNER, unchanged | no label today |
| E14 | OPEN-OWNER (+ read), unchanged | fyq1065 correction: register row 2 is CONFLICT, register row 13 (Silero) is CLEAR. fyq1063 and fyq1064 kept row 2 CONFLICT and added the small and base cards (register row 2 note). Q42 asks for the local-run reading only |
| E16 | OPEN-WORK, verdict unchanged per labels | fyq1067: endpoint measure built, fake adapters only. fyq1083: faster-whisper and whisper.cpp streaming adapters built, fake engines only. Not run on any engine. Still needed: hand-marked PCM clips, the first run, the install (Q42 and O-2), clip language (Q48), sample floors (Q43) |
| E17, E18, E19, E21, E22, E23 | OPEN-OWNER, unchanged | no label today. E18 and E19: the PV-2 and PV-3 notes are still DRAFT (fyq1080 folded W4 and W5, no acceptance) |
| E24 | OPEN-OWNER (was CONFLICT) | fyq1081: facts resolved in `docs/research/2026-12-v2-py310-wheels-check.md`. onnxruntime 1.23.2 has a cp310 win_amd64 wheel; 1.30.0 and 1.32.0 need Python >=3.11. Version to adopt is Q-A1-9 (owner) |

### 0b. Owner items O-1 to O-8

| Item | Owner questions added today | Status now |
|---|---|---|
| O-1 ADR-0021 observed run | none | open; blocks the P26 chain (E9) |
| O-2 install approval for A0a engines | Q42 (the install gate is still needed after Q42); Q48 (E16 waits for Q42 and O-2) | open |
| O-3 PV-14 Q1 to Q7 | none | open (r59:53 accepts the owner-present capture, not the answers) |
| O-4 Whisper weights file and licence card | Q42: accept the MIT reading for the local A0a run only, keep the OpenAI copyright and MIT notice. Shipping stays CONFLICT (register row 2, LIC section 3) | open; Q42 is a recommendation, not a ruling |
| O-5 Silero licence | none. Register row 13 CLEAR since 2026-12-06; tag v6.0 LICENSE read 2026-12-07 (fyq1033). PV1-Q11 stays open for the PyPI 6.3 tag | open for the 6.3 tag and the ruling |
| O-6 thresholds | Q43: sample floors (60, 100, 20 distinct clips) and the 50 ms pacer limit (fyq1067); Q48: non-English endpoint rows are not comparable until language is passed | open |
| O-7 accept PV-2 and PV-3 notes, idle invariant, Blazing | Q46 (N1 to N4, microphone threat entry) has no O-row. Closest is O-7, but E11 is readiness rule 3 and is not in O-7's list. Gap: owner to say where it goes | open; gap for Q46 |
| O-8 A1 go-ahead | none | open, after E1 to E23 |

Q44, Q45 and Q47 are dated today but touch no A1 row (redact, ledger reconcile, Qwen review). Not mapped here.

### 0c. Card work W1 to W7

| Item | Status now | Open, hours left |
|---|---|---|
| W1 | partly done: batch adapters real (correction fyq1052, section 3); streaming adapters for both engines built (fyq1083) | `sherpa_onnx` still a stub (`tools/v2_research/a0a_bench.py:125-126`). No triage estimates the remainder (2026-12-07, fyq1113: the sherpa stub is now a0a_bench.py:224-225 (batch) and :285 (stream); the :125-126 cite is stale.) |
| W2 | partly done: measure built (fyq1067, active 1.5 h); streaming adapter path built (fyq1083) | hand-marked clips and the first run (owner); OWNER-Q1 and floors (Q43). No card-side hours named |
| W3 | partly done: draft overlay (fyq1072, active 0.5 h) | N1 to N4 answers (Q46), then the ADR-0051 entry (N4 paste). Remainder not estimated (original 1 / 2 / 4 h) |
| W4 | partly done (fyq1080) | O4 stt_version pair, downgrade, old-row value (PV-3 note section 10); option texts of O2, O3, O8 UNKNOWN; status move not made (O-7) |
| W5 | partly done (fyq1080) | PV2R-Q3 (Parakeet), PV2R-Q5 (Silero licence before any VAD), Q-A1-5 and Q-A1-6 (O-6) |
| W6 | partly done: Whisper small and base cards read, no LICENSE at the six pins (fyq1063, fyq1064; evidence cited in Q42); Silero tag v6.0 LICENSE read (register row 13, fyq1033); label fix (fyq1065) | Silero LICENSE at the PyPI 6.3 tag (PV1-Q11); Whisper shipping ruling (owner) |
| W7 | partly done: PyPI index facts for onnxruntime and CTranslate2 cp310 wheels (fyq1081, py310 doc) | clean Python 3.10 venv install not done (py310 doc :42). Needs the heavy-process check first, and O-2 for the install |

Card-side time today: 3.9 h active across the six TIME-RECORDs (fyq1065 0.5, fyq1067 1.5, fyq1072 0.5, fyq1080 0.4, fyq1081 0.5, fyq1083 0.5). No triage gives hours left per item, so none are estimated here.

### 0d. What still blocks A1

- E7, E16: a real engine run needs O-2 (install), Q42 (licence reading), hand-marked clips, and O-6 (thresholds).
- E9: O-1, the ADR-0021 observed run.
- E11: Q46 answers, then the ADR-0051 entry (W3).
- E12, E13: O-3 (PV-14 answers) and O-7 (idle invariant).
- E14: O-4 and O-5. Shipping is still CONFLICT and needs its own ruling. The 6.3 Silero tag is still unread.
- E15, E17: O-6.
- E18, E19: O-7 acceptance of the notes (W4 and W5 open items above).
- E21, E22: PV1-Q5 and PV1-Q7 (matrix), and the Blazing source (O-7).
- E23: O-8.
- E24: Q-A1-9 (version to adopt).

No E row is CONFLICT today as a verdict.

## 1. A1 entry conditions and verdicts

Entry conditions come from V2 §2 "V2-A1" (V2:130-153), the readiness rule (V2:100-104), the shared gates (V2:109-114)
and the backlog rows PV-1, PV-2, PV-3 (V2:484-486).

| # | Condition | Verdict | Evidence (file:line) |
|---|---|---|---|
| E1 | XR-4 speech placement decided | MET | V2:373 "ANSWERED: placement A, no raw-audio retention"; r59:43 item 6 (label conflict: section 5, C1) |
| E2 | XR-7 modality timing decided | MET | V2:401 "ANSWERED: (b) with V2-A1"; r59:43 item 7 |
| E3 | XR-9 component gate decided | MET (decision only) | V2:418; r59:43 item 5 "harness counts, uniform gate (a)". The per-component proof is E12 |
| E4 | XR-10 activation, XR-11 ADR-0050 decided | MET | V2:428 "DECIDED 2026-10-03" (push-to-talk only); V2:433 |
| E5 | Q-A1-1, -2, -3, -4, -7, -8, -9, -10, -11, -12, -13, -14 answered | MET | r59:45 item 3 (Q-A1-7), item 4 (Q-A1-8), item 5 (Q-A1-1); r59:48 (Q-A1-2, -3, -4, -9 to -14). Q-A1-14 conflicts with V2:138, see C2 |
| E6 | Prerequisite "A0a reported" (a dated report exists) | MET | A0a-R:3 "Verdict: NO ENGINE MEASURED", dated 2026-12-06 |
| E7 | PV-1 acceptance: a dated report covering every V2 §3.1 dimension on the hardware matrix | OPEN-OWNER-ACTION + OPEN-WORK | V2:484; A0a-R:15-16 (faster-whisper not installed, whisper.cpp binary absent); A0a-R:72 (adapters are stubs); A0a-R:73 (install needs owner decision); A0a-R:61-64 (no row measured). Work W1, W2 |
| E8 | Prerequisite "A0c reported if XR-4 picks option B" | MET (not applicable) | V2:134; r59:43 item 6 picks A, so A0c is not required. The A0c Q5 status is a conflict, C4 |
| E9 | Prerequisite P26 reported | OPEN-OWNER-ACTION (chain) | V2:114 and V2:134 ("every production phase starts after P26"); V2:624 "PV-19 observed run (needs ADR-0021) ─► G6 ─► P26"; V2:502 PV-19 "blocked (ADR-0021)"; V2:690 ADR-0021 is an owner item. The repo gives no other P26 status: UNKNOWN |
| E10 | Readiness rule 1: every listed decision DECIDED | MET with label fix | XR-4, XR-7, XR-9 read "ANSWERED", not "DECIDED" (V2:373, 401, 418). Section 4 relabels them. Stale "(not a decision)" text at V2:405 (C6) |
| E11 | Readiness rule 3: security boundary has a threat-model entry | OPEN-WORK | V2:143 "the microphone threat entry (ADR-0051 §3)". ADR-0051 names the microphone only as a future surface, `docs/architecture/decisions/ADR-0051.md:61` "the microphone (V2-A1)"; `docs/architecture/pv20-threat-model.md:234` "Future surfaces (none exist in V1): microphone (V2-A1)". No mitigation entry exists. Work W3. 2026-12-07 (fyq1072): coverage check against ADR-0051 §3 at `docs/research/2026-12-v2-microphone-threat-entry-draft.md` (rows M9 to M12, owner points N1 to N4; builds on the fyq1024 entry `docs/research/2026-12-v2-a1-microphone-threat-entry.md`). 2026-12-07 (fyq1090): merged ADR-0051 §3 paste entry in `docs/research/2026-12-v2-a1-microphone-adr0051-paste.md` (rows M1 to M12, owner points O1 to O9 and N1 to N4 deduplicated, CONFLICT marks A to D); the owner pastes it after the Q46 answers. Status stays OPEN-WORK |
| E12 | Shared gate: telemetry off and verified, per adopted component (PV-14) | OPEN-OWNER + OPEN-OWNER-ACTION | V2:112; V2:497 "blocked-decision (PV-14 Q1 to Q7 open)". Q1 to Q7 are unanswered: Q55:941 (Q26), and the draft mapping is at `D:\Archeus\.collab\runs\pv14-r59-mapping-draft.md`. r59:53 accepts "capture on owner machine one session at a time with owner present" but does not answer Q1 to Q7. Label 2026-12-07 (fyq1092): `--no-network` in tools/v2_research/a0a_bench.py gives run-time evidence for the telemetry-off gate: offline env vars set before any engine import, an in-process socket guard that refuses and records every connect or lookup (the attempts list goes into the run results, any attempt fails the run), the whisper.cpp child gets the same env, and its subprocess is a named limit (use an OS firewall rule). Tests in tests/v2_research/test_a0a_netguard.py with fake adapters only; no engine run. E12 verdict unchanged. Label 2026-12-07 (fyq1094): the per-engine proof procedure is in `docs/research/2026-12-v2-pv14-telemetry-proof-procedure.md` (layers L1 to L7, evidence fields, Q1 to Q7 mapping, owner questions O1 to O8). Gaps found in the guard: the whisper.cpp child env is not a proven switch, gethostbyname, getnameinfo and sendto are not hooked, and a firewall rule is the only control for the child. E12 verdict unchanged. |
| E13 | Shared gate: idle invariant (ADR-0024 item 2) | OPEN-OWNER | V2:113; Q55:173 "R1 idle invariant has no text in the docs; confirm ADR-0024 s2 by analogy" |
| E14 | Shared gate: licence attribution and NOTICE for every shipped model | OPEN-OWNER (+ OPEN-WORK for a read) | V2:111. Whisper weights: REG row 2 RESOLVED-CONFLICT, PRIM C1 at PRIM:77-80, owner must name the file (PRIM:179, GATE:186 PV1-Q12). Silero: REG row 13 CONFLICT (GATE:50, PV1-Q11 at GATE:185). Parakeet: V2:78 blocks it as a gate or shipping input (GATE:48). Work W6 Correction 2026-12-07 (fyq1065): register row 2 is CONFLICT, not RESOLVED-CONFLICT. It has been CONFLICT since 2026-12-06 (commit cb1f8e42). RESOLVED-CONFLICT is only the primary-sources file label (PRIM:13, PRIM:71) for both statements quoted and neither chosen; the shipping question is still open (LIC section 3, owner Q42). The Silero part is also out of date: register row 13 is CLEAR since 2026-12-06, not CONFLICT. See .collab/runs/triage-fyq1065.md. |
| E15 | A1 latency target: p95 end of speech to final text | OPEN-OWNER | V2:150 "within the target the owner sets (PV1-Q1; open, Q55 fyq991-Q1)"; Q55:932 fyq991-Q1 (recommend p95 at or under 1.0 s, CPU only, under the thread cap); GATE:175 PV1-Q1. Also see C3 |
| E16 | Measurement of endpoint latency exists | OPEN-WORK | A0a-H:18 "NOT MEASURED. Needs a speech-end timestamp per clip"; A0a-H:43 "1a. ... (designed, not built)". Work W2 | Label 2026-12-07 (fyq1067): built in tools/v2_research/a0a_bench.py and tests/v2_research/test_a0a_endpoint.py: speech_end_s manifest check, 16 kHz WAV frame feeder with pacer lag, endpoint_row, summarise with the latency design sample floors (p50/p95 60, p99 100 clip-runs, 20 distinct clips). Fake adapters only. Still needed from the owner: a real streaming adapter (none exists), hand-marked PCM clips, the first run, and the OWNER items (OWNER-Q1 speech end vs key release; sample floors; p50 floor). E16 verdict unchanged. Label 2026-12-07 (fyq1083): faster-whisper and whisper.cpp streaming adapters built in tools/v2_research/a0a_bench.py (faster_whisper_stream, whisper_cpp_stream: re-decode the growing window every 1 s, fake engines in tests/v2_research/test_a0a_stream_adapters.py); sherpa-onnx still a stub. Not run on a real engine: the install and first run wait for Q42 and O-2. E16 verdict unchanged.
| E17 | Thresholds Q-A1-5 (latency and accuracy) and Q-A1-6 (idle thresholds, keep-warm) | OPEN-OWNER | r59:48 "Q-A1-5 and Q-A1-6 thresholds stay open until the A0a report"; Q55:173. Available only after E7 |
| E18 | PV-2 design note accepted (its row is "blocked-decision") | OPEN-OWNER | V2:485; `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md:3` "DRAFT, not accepted." Q-A1 answers not yet folded in: Work W5 |
| E19 | PV-3 design note accepted ("owner to accept the note") | OPEN-OWNER | V2:486; `docs/research/2026-12-pv3-message-modality-design-note.md:3` "DRAFT, not accepted"; its :128 asks to move PV-3 to ready-to-build, "owner's call". Work W4 |
| E20 | Activation is push-to-talk only; capture indicator form | MET | V2:428 (XR-10); r59:48 Q-A1-4 "minimal indicator window in A1" (the window itself is A1 build work, not a readiness item) |
| E21 | Test machines and hardware matrix assigned | OPEN-OWNER | GATE:181 PV1-Q7; GATE:179 PV1-Q5 (is a partial matrix a pass) |
| E22 | Blazing endpointing source and licence (only if its values are used) | OPEN-OWNER | GATE:57 (REG row 19 UNKNOWN), GATE:187 PV1-Q13 (PRIM Q17 asks the owner for the URL) |
| E23 | Explicit owner go-ahead for A1 | OPEN-OWNER | V2:104 readiness rule 4; GATE:140 "owner gives the go-ahead" |
| E24 | Python 3.10 wheels for the STT engine | CONFLICT | V2:76 vs the survey line 125 (section 5, C7). 2026-12-07 (fyq1081): RESOLVED as facts, see `docs/research/2026-12-v2-py310-wheels-check.md`: the 1.30.0 and 1.32.0 claims are right; V2:76 holds only for 1.30.0 (onnxruntime 1.23.2 has a cp310 win_amd64 wheel). Version to adopt stays OPEN-OWNER (Q-A1-9) |

Counts: MET E1-E6, E8, E10 (label fix), E20; OPEN-OWNER E12-E14, E17-E19, E21-E23; OPEN-OWNER-ACTION E7, E9;
OPEN-WORK E11, E16; CONFLICT E24. Section 3 lists the actions.

Correction 2026-12-07 (fyq1087): this count line is wrong in two places. E15 (OPEN-OWNER) is missing from it. E24 is no longer CONFLICT: its facts are resolved (fyq1081) and it is OPEN-OWNER. Counts from the rows as they stand: MET 9 (E1-E6, E8, E10, E20); OPEN-OWNER 11 (E12-E15, E17-E19, E21-E24); OPEN-OWNER-ACTION 2 (E7, E9); OPEN-WORK 2 (E11, E16); CONFLICT 0 as a verdict. Register row 2 is still CONFLICT (see E14).

## 2. Status of the A1 backlog rows

| Row | Status | Evidence |
|---|---|---|
| PV-2 voice capture, VAD, STT path | blocked-decision | V2:485. Needs E7, E12, E17, E18, and the VAD question in C2 |
| PV-3 Message.modality and provenance | blocked on owner acceptance of the note | V2:486, r59:43 items 7-9, r59:55 (O4 to O7). Needs E19 |
| PV-14 telemetry-off proof per component | blocked-decision | V2:497; Q55:941 |
| PV-19 observed run | blocked (ADR-0021) | V2:502 |

## 3. Critical path to A1 (owner actions first)

Owner actions, in order:
1. **O-1 (OPEN-OWNER-ACTION)** Run the one observed harness that ADR-0021 needs (V2:690; V2:502, V2:624). This is the first link in the P26 chain. Without it, P26 and every production phase stay blocked (E9).
2. **O-2 (OPEN-OWNER-ACTION)** Decide on installing the A0a engines: `faster-whisper` with `ctranslate2`, and a whisper.cpp binary (A0a-R:15-16, A0a-R:73). The approval in r52:437 (A-A0A-1206b) covers model files only, not installs. Any run follows GATE §5 (heavy-process rule).
3. **O-3 (OPEN-OWNER)** Answer PV-14 Q1 to Q7 (Q55:941). Then run the owner-present capture for each engine before adoption (E12, V2:112).
4. **O-4 (OPEN-OWNER)** Name the Whisper weights file and its licence card (PRIM:179, GATE:186 PV1-Q12).
5. **O-5 (OPEN-OWNER)** Rule on the Silero licence after the LICENSE at the release tag is read (W6; REG Q6, GATE:185 PV1-Q11). Rule on Parakeet only if it is ever proposed (V2:78).
6. **O-6 (OPEN-OWNER)** Set the thresholds: latency p95 (Q55:932), Q-A1-5 and Q-A1-6 (r59:48), and PV1-Q2, Q3, Q5, Q7 (GATE:176-181). Needs the A0a measurements (E7).
7. **O-7 (OPEN-OWNER)** Accept the PV-2 and PV-3 notes (V2:485-486; the notes' line 3). Confirm the idle invariant (Q55:173). Name the Blazing source if its values are used (E22).
8. **O-8 (OPEN-OWNER)** Give the go-ahead for A1 (V2:104). Only after E1 to E23 are closed.

Card work (estimates: low / likely / high hours, from the current code and docs; none starts until its owner item is open):
- **W1** Implement the `faster_whisper` and `whisper_cpp` adapters in `tools/v2_research/a0a_bench.py` (a stub today, A0a-R:72). Owned by the V2 tools card, not this one. 3 / 6 / 12 h. Needs O-2 first. Correction (fyq1052): this is stale. `faster_whisper` is real at `tools/v2_research/a0a_bench.py:33-52` and `whisper_cpp` is real at `:91-118`; only `sherpa_onnx` is a stub (`:125-126`).
  Correction 2026-12-07 (fyq1087): streaming adapters `faster_whisper_stream` and `whisper_cpp_stream` were added by fyq1083 (fake engines in tests only, not run on a real engine). The sherpa stub remains. Correction 2026-12-07 (fyq1113): the sherpa cites at :53 and :137 (a0a_bench.py:125-126) are stale; sherpa_onnx() stub is a0a_bench.py:224-225 and the stream stub :285. faster_whisper() is :122 and whisper_cpp() :189.
- **W2** Add the speech-end timestamp and the endpoint-latency measure from A0a-H §1a (A0a-H:18, :43). Needs a manifest field and a streaming or chunked adapter path. 4 / 8 / 16 h.
- **W3** Write the microphone threat-model entry (ADR-0051 §3, pv20-threat-model.md:234 names the surface only). 1 / 2 / 4 h.
- **W4** Fold the r59 answers into the PV-3 note and record the status move (pv3 note :112, :128). 1 / 2 / 3 h. [2026-12-07, fyq1080] Folded into the PV-3 note (sections 3, 4, 5, 6, 8, 10; r59:43 items 5-9, r59:45 item 2, r59:55). Status move not made: r59 has no acceptance of the PV-3 note (O-7 stays open). Still open: O4 stt_version pair, downgrade, old-row value (PV-3 note section 10); option texts of O2, O3, O8 (UNKNOWN).
- **W5** Fold the Q-A1 answers (r59:45, r59:48) into the PV-2 note (its PV2R-Q1 to Q5). 1 / 2 / 3 h. [2026-12-07, fyq1080] Folded into the PV-2 note: PV2R-Q1, Q2, Q4 answered (r59:43 items 5 and 6); PV2R-Q5 partly (r59:48 no VAD in A1); other Q-A1 answers in a block before its section 7. Status line stays DRAFT (no acceptance in r59). Still open: PV2R-Q3 (Parakeet), PV2R-Q5 (Silero licence before any VAD choice), Q-A1-5 and Q-A1-6 thresholds.
- **W6** Read the Silero LICENSE at the release tag and the Whisper weights cards (REG Q6, PRIM:77-80). Facts only, no ruling. 0.5 / 1 / 2 h.
- **W7** Check the Python 3.10 wheels in a clean venv for onnxruntime and CTranslate2 (C7; GATE:79). Needs the heavy-process check before it runs. 1 / 2 / 4 h.
  Correction 2026-12-07 (fyq1087): fyq1081 checked the cp310 wheel index for onnxruntime and CTranslate2 (`docs/research/2026-12-v2-py310-wheels-check.md`). The clean venv install is still not done (that doc, line 42).

Card work total (W1 to W7): 11.5 / 23 / 44 h. The A1 build itself is not estimated here. It starts only after E1 to E23 are closed.

Correction 2026-12-07 (fyq1087): the total is not reduced here, because no triage gives hours left per item. Partly done today: W1 (streaming), W2 (measure and streaming), W3 (draft), W4, W5, W6 (reads) and W7 (index check). Their open parts are in section 0c above.
Section 4 wording fixes are for the owner to paste (0.5 / 1 / 2 h of editing, owner side).

## 4. Proposed replacement text (owner pastes; the layer document is not edited here)

### 4a. Section 12, replace the whole table with this block

```
## 12. Decisions still waiting for the user

Answered since 2026-10-03 (owner-answers-r59.md lines 43 to 60; merges 94645c05, 32854326, ce00e009):
XR-4 (placement A, no raw-audio retention), XR-7 ((b), with V2-A1), XR-8 (playback stop only, client-local),
XR-9 (uniform gate (a), harness counts). XR-9 decides the gate only: "telemetry off and verified" is still proven
per component by PV-14, which is not decided.

| ID | Needed by | V1-facing? |
|---|---|---|
| PV-14 telemetry-off proof, Q1 to Q7 | before the first component adoption (A1) | no |
| A1 thresholds: Q-A1-5 latency and accuracy, Q-A1-6 idle and keep-warm | after the A0a measurement report | no |
| PV1-Q1 to PV1-Q16 (PV-1 gate thresholds, hardware matrix, licence rulings) | before the A0a report is read as a gate | no |
| XR-2 browser boundary | the browser capability ADR, before A4 | no |
| XR-6 desktop capability | the desktop capability ADR, before A5 | no |
| XR-3 skills trust | before V1.x-O5 | no |
| XR-5 summaries | only if P21 measures truncation | no |
| ADR-0037 approval itself | before P22 | yes (pre-existing; unchanged by this pass) |
| ADR-0021, one harness observed by the owner | before the PV-19 and PV-22 observed runs in P20 | yes (blocks the P20 observed-run evidence and the P26 chain) |
```

Correction 2026-12-07 (fyq1087): the block above omits the owner questions added today. Each needs an owner answer before the item it gates: Q42 (A0a licence reading, local run only) before the A0a run and O-2; Q46 (microphone entry, N1 to N4) before the ADR-0051 entry (E11); Q48 (clip language for the streaming adapters) before endpoint rows are compared; Q43 (sample floors) with the A1 thresholds.

### 4b. Flow graph, lines 645 and 646 (the other lines unchanged)

```
    XR-4 ✔ + XR-7 ✔ + XR-9 ✔ (decision) + PV-14 proof per component ○ + A0a report with PV-1 acceptance ○ + A0c only if XR-4 = B ─► PV-2, PV-3 ─► V2-A1 ─► [A1 gate = §2 V2-A1 acceptance] ─► evidence
    XR-8 ✔ + XR-9 ✔ + A0b ○ ─► PV-4, PV-11 ─► V2-A2 (spoken barge-in also needs A1)
```

### 4c. Section 12 rows in the old table that are replaced in 4a

Remove: "XR-7 modality timing", "XR-9 telemetry gate", "XR-4 speech placement", "XR-8 interruption scope". Each is answered (V2:373, 401, 409, 418).

## 5. Conflicts (both sides quoted)

- **C1. XR-4 label.** V2:373 "ANSWERED: placement A" vs V2:525 "DECIDED (activation); OPEN (placement)". The readiness rule (V2:101) needs DECIDED. Section 4a and the owner's paste of V2:525 settle it.
- **C2. VAD in A1.** V2:138 "VAD and endpointing" (A1 architecture boundary) vs r59:48 "Q-A1-14 no VAD in A1". Q55:173 lists "VAD in A1" as a question. The owner's answer (no VAD in A1) governs; V2:138 is stale.
- **C3. A1 latency gate.** V2:150 "endpoint latency p95 ... (measured as A0a harness design §1a) within the target" vs A0a-H:18 "NOT MEASURED. Needs a speech-end timestamp per clip" and A0a-H:43 "(designed, not built)". Q55:685 recommends two separate measures (batch processing time and endpoint latency). A0a results are not A1 gate evidence until W2 exists.
- **C4. A0c Q5 footprint.** A0c-R:45 "Q5 ... FAIL (footprint)" and V2:499 "Q5 FAIL (footprint)" vs A0c-R:19 "PASS under the owner footprint limit of 700 MB" citing r52:441 (A-A0C-1206b: "raised from 300 MB to 700 MB"). The answer is PASS at 700 MB; the 300 MB value is superseded. Only option B needs A0c (V2:134), so this does not block A1 under XR-4 = A.
- **C5. Decision order.** V2:118 says A0a "feeds XR-4, XR-7, A1's latency target", and V2:685 "XR-4 speech placement | before A1, after A0a". r59:43 decided XR-4 while A0a-R has no measured row (A0a-R:61-64). The decision rests on the design facts, not on A0a numbers. The owner should record that.
- **C6. Stale wording.** V2:405 "Recommendation (not a decision): (b)" after r59:43 item 7 answered (b). Readiness rule V2:101 "DECIDED" vs V2:373, 401, 418 "ANSWERED".
- **C7. Python 3.10 wheel for onnxruntime.** V2:76 "onnxruntime 1.30 has no Windows wheel for Python 3.10" vs the survey `docs/research/2026-12-v2-a0a-survey.md` line 125 "onnxruntime 1.32.0 requires Python >=3.11", and its line 151 "the 1.30 claim was not re-verified" (GATE:79, GATE:209). Not resolved. Matters for the sidecar Python environment (r59:48 Q-A1-9). 2026-12-07 (fyq1081): RESOLVED as facts, see `docs/research/2026-12-v2-py310-wheels-check.md`. The two statements concern different versions and do not conflict; V2:76 read as "onnxruntime has no Windows Python 3.10 wheel" is wrong (1.23.2 has one). Survey line 151 is stale. Adoption choice still OPEN-OWNER.
- **C8. Silero licence.** V2:249 "(MIT) natively" (settled) vs REG row 13 CONFLICT (MIT vs "CC BY-NC 4.0"), GATE:50 and GATE:208. Not settled.
  Correction 2026-12-07 (fyq1087): the "REG row 13 CONFLICT" part is stale. Register row 13 is CLEAR since 2026-12-06, and the tag v6.0 LICENSE read on 2026-12-07 (fyq1033) says "MIT License". What stays open is the PyPI 6.3 tag (PV1-Q11, O-5).
- **C9. Flow graph and section 12 are stale.** V2:645-646 mark XR-4, XR-7, XR-8, XR-9 with ○ (open) and V2:681-686 list them as waiting, although r59:43 and r59:60 answer them. Section 4 replaces both.

## 6. Checks

- Docs only. No tests run (docs-only change; no red or green run applies). No new failures to compare with known-failures-base-r60.md.
- Every cite was read on this base (ce00e009). The owner files under `D:\Archeus\.collab\runs\` are cited as the owner gave them and were read there.
- UNKNOWN: P26 status beyond the ADR-0021 chain (E9). Engine install state beyond A0a-R:15-16 (E7). Whether ADR-0024 s2 covers the idle invariant (E13).
