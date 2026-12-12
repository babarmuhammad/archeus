# PV-21 design note: wake-word activation

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `Message` at `archeus/core/domain/entities.py:746` (class line; was :698-716).

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/core/domain/entities.py:698-716` -> line 743 (`Message` defined there, moved from line 698). 

Status: **DRAFT, not accepted.** Design note only. No code, no tests, no build, no model download, no audio run. Nothing here authorises a V2-A1 slice, a V2 production phase, an amendment of ADR-0050, a push, or a change to the backlog row. Owner questions PV21R-Q1 to PV21R-Q5 are open; each has one recommendation, and the owner decides. Blockers R63-01, R63-02 and R63-05 were not read for content and not touched.
Owner status (fyq974): owner-answers-r59.md:66 accepts PV-21 Q1-Q4 and Q6-Q9 (2026-12-02); Q5 (detector licence) stays open. The DRAFT status above is unchanged by this line.

This note covers PV-21 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line 500), the one row picked for card pv20-fyq665. The card asked for a note on PV-21 only, and no note on PV-21 existed in `docs/research/` on the base. PV-21 is parked. Its row needs four things before any build: V2-A1 (after which it may start), an amendment of ADR-0050 section 2 that has no owner-index row, an on-device detector with a licence-clean model, and the rest of the row's rules (rolling buffer, no storage before activation, visible indicator, opt-in). The note starts from the amendment and the licence facts, because those decide whether the row can move at all.

Base: branch `pv20-int36` at `a17297dd` (read only; integration worktree not edited). Card branch `pv20-fyq665`. Every file:line below was opened on that SHA. Repo-relative paths only.

Abbreviations: `V2:n` = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line n. `ADR-0050:n` = `docs/architecture/decisions/ADR-0050.md` line n. `index:n` = `docs/research/2026-12-v2-owner-decisions-index.md` line n. `r64:n` = `docs/research/2026-12-v2-row-status-audit-r64.md` line n. `reg:n` = `docs/research/2026-12-v2-licence-register.md` line n. `a0a:n` = `docs/research/2026-12-v2-a0a-survey.md` line n. `pv1plan:n` = `docs/research/2026-12-pv1-benchmark-gate-plan.md` line n.

Isolation note: the detector is a voice device component (V2:500), not a step inside the execution sandbox. This note does not depend on the PV-20 backend. The 2026-12-02 answer, quoted in the tracked file `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md` line 11, is native AppContainer with a named-pipe broker. ADR-0053 is unchanged and still names Microsoft MXC (`docs/architecture/decisions/ADR-0053.md` line 3); ADR53-Q1 (`index:115`) is open on whether that replaces MXC. This note does not assume MXC as the working backend.

## 1. What PV-21 asks

**Row text (V2:500):** "Wake-word activation (new 2026-10-03)". Sources F-38, F-39, XR-10. Owner: voice device component. Phase: after V2-A1. Prerequisites: an ADR-0050 section 2 amendment; an on-device detector with a licence-clean model (PV-1's candidates); a short rolling buffer discarded unless activated; nothing before activation becomes a `Message` or is stored; a visible always-listening indicator; opt-in only. ADR first: yes (amends ADR-0050 section 2). Class: V2. Acceptance: false-accept and false-reject rates; a no-retention proof; an indicator check. Status: "parked".

The row is a decision followed by a build, like PV-2:

1. **Amendment (open, no index row).** XR-10 is decided as push-to-talk only (V2:424-426; index:47). ADR-0050 section 2 says a wake word is "not part of this decision" and needs "an explicit amendment of this clause before any implementation" (`ADR-0050:37-38`). The owner index has no row for that amendment (`r64:44`; `r64:109`, section 3.4). This is the index gap.
2. **Licence-clean detector (open).** The row names "PV-1's candidates", but the PV-1 plan puts the wake-word detectors out of its scope (`pv1plan:60`, `pv1plan:202`). The register rows for the two named candidates are not clean (section 2c).
3. **Rolling buffer and no retention.** Audio is held in a short buffer and discarded unless an activation fires. Nothing before activation becomes a `Message` or is stored. The row gives no buffer length.
4. **Indicator and opt-in.** A visible always-listening indicator, and the detector is off unless the user opts in.
5. **Build.** V2-A1 comes first (V2:500, V2:79). V2-A1 needs P26 and A0a (V2:134), so PV-21 cannot start before those either.

## 2. What the repo already has (base a17297dd)

### 2a. Not found: wake-word, detector or always-listening code

- `git grep` on `a17297dd`, excluding `docs/`, for `wake word`, `wakeword`, `porcupine`, `openwakeword`, `rolling buffer`, `always listening`, `sounddevice`, `pyaudio`, `onnxruntime`, `silero` and `modality` returns three hits, all in `tests/v1/unit/test_v2_seams_pin.py`: line 46 (a docstring that names V2-A1 adding modality to `Message`), line 76 (the test name `test_s07_apply_control_acts_on_a_verb_and_message_id_with_no_modality`) and line 80 (`assert 'modality' not in params` on `Conversations.apply_control`). None is a wake-word or audio path. The scope is the whole tree except `docs/`, all file types.
- `pyproject.toml` has no audio, ONNX or wake-word dependency (grep for `onnx`, `audio` and `sound` returns nothing).
- No file under `archeus/` or `claude_sessions/` opens a microphone, reads audio or mentions activation by voice.

### 2b. `Message` has no modality field

- `archeus/core/domain/entities.py:698-716`: `Message` has `id`, `conversation_id`, `author`, `text`, `in_reply_to`, `cards`, `links`, `intent_id` and `principal_id`. No modality field. This matches V2:77 and the XR-7 index row (index:40). A wake-word activation would need the same field as push-to-talk, so PV-21 depends on the PV-3 and XR-7 outcome.

### 2c. ADR-0050 section 2 and the licence register

- `ADR-0050:30`: speech in is a user `Message` with its input modality recorded. `ADR-0050:32`: an approval is never accepted by voice alone. `ADR-0050:33-34`: activation is push-to-talk, the microphone opens only on an explicit user act and is visibly active. `ADR-0050:35`: an automation or a model never opens the microphone. `ADR-0050:36`: nothing is captured between activations. `ADR-0050:37-38`: a wake word is not part of the decision, and needs an amendment of that clause.
- Licence register, detector rows: `reg:63` openWakeWord code, Apache 2.0 (CLEAR, vendor claim, `a0a:113`); `reg:64` openWakeWord pre-trained models, CC BY-NC-SA 4.0 (CLEAR as a label; the terms are non-commercial, `a0a:114-115`); `reg:65` Porcupine SDK, Apache-2.0, with an AccessKey from the Picovoice Console (`a0a:120-121`). The register marks rows 21 to 23 CLEAR because the labels are not disputed. That is not the same as licence-clean for shipping: openWakeWord models are non-commercial, and Porcupine cannot run without a key. Correction 2026-12-07 (fyq1066): rows 21, 22, 23 are at register:67, :68, :69 (not reg:63, :64, :65); statuses CLEAR, unchanged.
- `reg:55` Silero VAD model: CONFLICT, MIT against CC BY-NC 4.0. [STALE-LABEL fyq1037: register row 13 is CLEAR now, MIT (2026-12-v2-licence-register.md:58; tag v6.0 read 2026-12-07).] Silero is a VAD candidate, not a wake-word detector; it reaches PV-21 only because "PV-1's candidates" includes it. Its owner question is LIC-G3 and CON-C05 (index:184, index:232), and PV2R-Q5 (`docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md` line 85). This note cites those and does not ask again. Correction 2026-12-07 (fyq1066): Silero is register row 13 at register:59 with status CLEAR (MIT), not CONFLICT.

### 2d. The scope conflict on detector candidates

- `V2:118-119` says the A0a report "feeds ... PV-21's detector candidates" and `V2:291` says it records "the detector candidates and their licences, recorded, not chosen".
- `pv1plan:60` says "Out of PV-1 scope: openWakeWord and Porcupine (REG rows 21-23, PV-21, V2:500)". `pv1plan:202` says the same for the detector.
- No index row asks who records the detector candidates. Before this card, the index named PV-21 only at lines 184 and 232, both as licence questions (LIC-G3, CON-C05). Section 2.23 (`index:359-379`) now names it as well. Section 2.14 (PV-1 questions) has no detector row.

### 2e. Not found

- Before this card: no PV-21 note, no `PV21` or `PV21R` id in `docs/`, and no index row for the ADR-0050 section 2 amendment (`r64:44`, `r64:109`).
- No draft of an ADR-0050 amendment in `docs/architecture/decisions/`. `ADR-0050:37-38` is the only place in the ADR that names the wake word.
- No measurement of false-accept or false-reject rates, and no buffer length in any document on the base. The row gives none, so this note gives none.

## 3. Design options

**A. Amend ADR-0050 section 2 now.** Write the amendment that allows an opt-in wake word, and accept it before any detector is chosen. Pro: the owner's decision is taken early, and the index gap closes. Con: the amendment would authorise an always-listening microphone posture with no licence-clean detector, no buffer design and no acceptance numbers. ADR-0050 rejected "leave undecided until voice is scheduled" on the grounds that every proposal would re-derive the boundary; an amendment with no detector would be the same kind of undecided boundary, with the privacy cost already taken.

**B. Keep ADR-0050 section 2 as it is; amend only together with a chosen detector.** PV-21 stays parked. The amendment is written in the same card as the detector choice, after V2-A1 and once a detector passes the licence gate. Pro: the privacy posture changes only with a concrete design and a measured detector; the row's order (amendment, detector, build) is kept. Con: no amendment text exists to review until the detector is chosen, and the index gap stays open until the owner adds a row.

**C. Drop PV-21.** Record that the wake word is refused for V2 and needs a new decision to return. Pro: removes the always-listening question for good. Con: forecloses a feature the row keeps, and the row's acceptance tests would never run.

**Recommendation: option B.** Keep ADR-0050 section 2 push-to-talk, leave PV-21 parked, and write the amendment only with a chosen, licence-clean detector and V2-A1 in place. Option A makes the privacy change before any evidence exists; option C gives up a feature the owner has kept on the list.

## 4. Recommendation

Option B, as in section 3. Concretely:

1. ADR-0050 section 2 is not edited in this card or the next one.
2. The index gets one row for the amendment, status OPEN, pointing to this note, so the gap in `r64:44` closes without a decision being taken (PV21R-Q1).
3. A detector is chosen only when it passes the licence rule in PV21R-Q3. Today no candidate in the register passes it (section 2c).
4. The rolling buffer, the indicator, the opt-in and the acceptance numbers are fixed in the PV-21 card, before any measurement.

## 5. First tests (names and what each asserts; no code)

Proposed location: new test modules beside the voice-free tests, written only when PV-21 is scheduled. Names only; none is written here. Each maps to a row acceptance item or a row rule.

1. `test_wake_word_off_by_default`: no detector starts unless the owner opt-in setting is on (row: opt-in only).
2. `test_nothing_stored_before_activation`: with the detector armed and no activation, no `Message`, store write or file is created (row: nothing before activation becomes a `Message` or is stored; no-retention proof).
3. `test_rolling_buffer_discarded_without_activation`: after the buffer window passes with no activation, the buffer is empty and no disk path was written (row: discarded unless activated). The window length is set by the owner (PV21R-Q4).
4. `test_activation_creates_one_user_message`: an activation yields exactly one user `Message` with the input modality recorded (`ADR-0050:30`; XR-7). (see PV-2 note, Open design gaps r69-3)
5. `test_indicator_visible_while_armed`: the indicator state is on while the detector is armed and off when it is disarmed (row: indicator check).
6. `test_detector_refused_unless_licence_clean`: the engine registry refuses a detector whose code or model is not clean under PV21R-Q3, or that needs an account key (`reg:63-65`).
7. `test_detector_makes_no_outbound_connection`: with the detector armed, no socket is opened (on-device rule; socket guard in the test, as PV2 test 8).
8. `test_push_to_talk_unchanged_with_wake_word_on`: the push-to-talk activation path still passes its own tests with the wake-word setting on (`ADR-0050:33-34`).
9. `test_rates_read_from_owner_targets`: the false-accept and false-reject measurement reads its targets from a setting the owner fixes, and fails if the setting is unset (row acceptance; no number is invented here).

## 6. Owner questions

Each has one recommendation. The owner decides. The ids PV21R-Q1 to PV21R-Q5 are new (checked: no `PV21R` id exists in `docs/`). They are added to `index:` section 2.23 in this card.

- **PV21R-Q1:** Should ADR-0050 section 2 be amended now to allow an opt-in wake word, or only together with a chosen detector? **Decided (owner Q295, 2026-12-12): only together with a chosen detector (option B). Section 2 stays push-to-talk until then, and the index gets one row for the amendment, status OPEN.**
- **PV21R-Q2:** Who records the detector candidates and their licences, since V2:118-119 and V2:291 give them to the A0a report and the PV-1 plan puts them out of scope (`pv1plan:60`, `pv1plan:202`)? **Decided (owner Q295, 2026-12-12): the A0a report records the licence facts only, as register rows 21 to 23 already do; detector measurement waits for a PV-21 card.**
- **PV21R-Q3:** What does "licence-clean" mean for a detector under the row? **Recommendation: the code and the model are both CLEAR in the register, the terms allow commercial use, and no account key is needed. Under that rule no candidate passes today (`reg:64`, `reg:65`, `reg:55`).**
- **PV21R-Q4:** Where does the rolling buffer live, and how long is it kept? **Decided (owner Q295, 2026-12-12): memory only, never written to disk, discarded when the window passes with no activation. The window length is an owner number and is not proposed here.**
- **PV21R-Q5:** Must the detector run on-device with no network call, and must its weights be bundled and not downloaded at run time? **Recommendation: yes to both, with weights bundled only after the licence check in PV21R-Q3 passes. The false-accept and false-reject targets are the owner's to fix before any measurement; this note proposes none.**

## 7. Risks and failure modes

- **Privacy posture.** An always-listening microphone is a different posture from push-to-talk (ADR-0050 section 2 and its Why section). The amendment is the place where that is accepted or refused, and option B keeps it out of this card.
- **Licence.** Both named candidates are not clean for shipping as the register reads them (`reg:64`, `reg:65`). A licence change or a third detector would reopen the row. Silero, a VAD candidate, is CONFLICT (`reg:55`) under LIC-G3 and CON-C05. [STALE-LABEL fyq1037: register row 13 CLEAR, MIT (2026-12-v2-licence-register.md:58); the CONFLICT wording above is superseded.]
- **Dependency on V2-A1.** The row needs V2-A1, which needs P26 and A0a (V2:134). PV-21 cannot run before them, and XR-7 (modality, index:40) decides the field that every voice message carries.
- **Scope gap.** The detectors are named in V2 as PV-1 candidates but are outside the PV-1 plan (section 2d). Until PV21R-Q2 is answered, no report owns the detector evaluation.

## 8. Limits of this note

- Docs only. Nothing was run: no audio capture, no detector load, no test, no build, no network call.
- No false-accept rate, false-reject rate, buffer length, latency or CPU number is given. None was measured or stated in any tracked document on the base.
- The repo search in section 2a covers the whole tree except `docs/`, for the terms listed. A term not on the list would not be seen.
- The licence facts are the register's and the A0a survey's, which record vendor claims (`a0a:113`, `a0a:120`). This note did not read the primary licence files.
- Owner ruling text is taken from the tracked proposal file, not from any untracked owner-answers file.

## 9. Sources

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`: lines 78 (row 13), 79 (row 14), 118-119, 134, 291, 424-426, 500.
- `docs/architecture/decisions/ADR-0050.md`: lines 30, 31, 33-38.
- `docs/architecture/decisions/ADR-0053.md`: line 3.
- `docs/research/2026-12-v2-owner-decisions-index.md`: lines 40 (V2-XR7), 47 (XR-10 decided), 184 (LIC-G3), 232 (CON-C05).
- `docs/research/2026-12-v2-row-status-audit-r64.md`: lines 44 (PV-21 row), 109 (section 3.4, index gap).
- `docs/research/2026-12-v2-licence-register.md`: lines 55 (row 13, Silero), 63 to 65 (rows 21 to 23).
- `docs/research/2026-12-v2-a0a-survey.md`: lines 110 to 122 (sections 11 and 12).
- `docs/research/2026-12-pv1-benchmark-gate-plan.md`: lines 28-29, 60, 202.
- `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md`: lines 81 to 85 (PV2R-Q1 to Q5), in particular line 85 (PV2R-Q5).
- `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md`: line 11.
- `archeus/core/domain/entities.py`: lines 698-716. `tests/v1/unit/test_v2_seams_pin.py`: lines 46-47, 76-80.
