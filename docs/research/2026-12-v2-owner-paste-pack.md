# V2 owner paste pack: every open wording proposal (card fyq1048)

Base: 306511fa (staging head, with the last two batches merged). Branch pv20-fyq1048.
Scope: the NEEDS-WORDING proposals and owner questions left by cards fyq1018, fyq1029, fyq1033, fyq1037 and fyq1042 in their triage files (`D:\Archeus\.collab\runs\triage-fyq10xx.md`), and by docs/research/2026-12-v2-a1-readiness.md section 4. No target file is edited here: the owner pastes.

How to read an entry:
- **Target** is the line as it stands on base 306511fa (found by text; line numbers in the triage files moved).
- **Proposed** is the replacement text, quoted from the triage file (or from readiness section 4, which the triage file names as the text to paste).
- **Source** is the card and the triage line that carry the proposal; **Answer** is the owner answer it rests on (file:line).
- Line numbers of the target files are on base; the layer document uses CRLF line endings.

Counts: 14 proposals with text (sections 1 and 3: 7 layer-document entries, 7 research entries), no CHOOSE pairs (section 0), 6 "already done or gone" rows (section 4), 6 owner questions (section 6). Items that the triage files mark NEEDS-WORDING but give no text for are listed in section 5, not invented here.

---

## 0. Duplicates and conflicts

- Duplicate removed: the flow graph lines (layer 645 and 646) appear in triage-fyq1029.md:26 and in readiness section 4b. Listed once, under the layer document (entries L5 and L6).
- Duplicate removed: the section 12 replacement (readiness section 4a) is named by triage-fyq1029.md:26 and by readiness section 4c. Listed once (entry L7).
- Same line, two texts: none found. Each target line carries one proposal across the five triage files.

---

## 1. Layer document: docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md

### L1. Readiness vocabulary, item 1 (line 102)

- Target (base): `  1. every listed decision is DECIDED;`
- Proposed: replace the words `every listed decision is DECIDED` with `every listed decision is DECIDED (an owner answer recorded as ANSWERED counts as DECIDED)`
- Source: triage-fyq1029.md:14 (C6 vocabulary) and :27.
- Answer: the ANSWERED labels at layer 373 (XR-4), 401 (XR-7), 418 (XR-9): owner-answers-r59.md:43 items 5, 6 and 7.
- Status: NEEDS-WORDING, not applied anywhere.

### L2. XR-11 status (line 433, wrapped to 434 "resolved by XR-10.")

- Target (base): `**XR-11 — ADR-0050** — **DECIDED 2026-10-03.** Approved with A1, A2, A4 and A5 folded in; A3` / `resolved by XR-10.`
- Proposed (appended to the XR-11 status): `(answered: Q-A2-11 adopt the §4 key or button wording now, r59:60; confirm it is already folded as the A2 amendment)`
- Source: triage-fyq1042.md:24 (XR-11 is NEEDS-WORDING there).
- Answer: owner-answers-r59.md:60 (Q-A2-11).
- Status: NEEDS-WORDING. The triage card could not confirm that the §4 wording is already folded in; the owner confirms before the mark is pasted.

### L3. PV-1 acceptance (line 484)

- Target cell (base): `dated report covering every §3.1 dimension on the hardware matrix`
- Proposed (added to the cell): `(this PC only to start, Q-A0a-9, r59:15)`
- Source: triage-fyq1042.md:33.
- Answer: owner-answers-r59.md:15 (Q-A0a-1 to 9, Q-A0a-9 "this PC only to start").
- Status: NEEDS-WORDING.

### L4. PV-11 prerequisite (line 494)

- Target cell (base): `XR-8 (answered)`
- Proposed: `XR-8 (answered), PV-12 (answered: r59:61)`
- Source: triage-fyq1042.md:43.
- Answer: owner-answers-r59.md:61 (PV-12 Q1 to Q7 accepted), r59:60 (Q-A2-8).
- Status: NEEDS-WORDING.

### L5. Flow graph, line 645

- Target (base): `    XR-4 ○ + XR-7 ○ + XR-9 ○ + A0a (+ A0c if XR-4 = B) ─► PV-2, PV-3 ─► V2-A1 ─► [A1 gate = §2 V2-A1 acceptance] ─► evidence`
- Proposed (readiness section 4b, line 112):
  ```
      XR-4 ✔ + XR-7 ✔ + XR-9 ✔ (decision) + PV-14 proof per component ○ + A0a report with PV-1 acceptance ○ + A0c only if XR-4 = B ─► PV-2, PV-3 ─► V2-A1 ─► [A1 gate = §2 V2-A1 acceptance] ─► evidence
  ```
- Source: triage-fyq1029.md:17 (C9); docs/research/2026-12-v2-a1-readiness.md:109-115 (section 4b).
- Answer: owner-answers-r59.md:43 items 5, 6, 7 (XR-9, XR-4, XR-7).
- Status: NEEDS-WORDING. Note the proposal also keeps PV-14 and A0a as open markers, which matches the PV-14 status (section 4 below).

### L6. Flow graph, line 646

- Target (base): `    XR-8 ○ + XR-9 ○ + A0b ─► PV-4, PV-11 ─► V2-A2 (spoken barge-in also needs A1)` (the base text says "A0b"; the triage quotes "A0b ○" as the marker)
- Proposed (readiness section 4b, line 113):
  ```
      XR-8 ✔ + XR-9 ✔ + A0b ○ ─► PV-4, PV-11 ─► V2-A2 (spoken barge-in also needs A1)
  ```
- Source: triage-fyq1029.md:17 (C9); readiness section 4b.
- Answer: owner-answers-r59.md:60 (Q-A2-8), owner-answers-r59.md:43 item 5.
- Status: NEEDS-WORDING.

### L7. Section 12 table (base lines 679 to 690: rows XR-7 modality timing ... ADR-0021)

- Target (base), rows removed by the proposal: `| XR-7 modality timing | before A1 (or now, if V1) | only if (a) |`, `| XR-9 telemetry gate | before the first component adoption | no |`, `| XR-4 speech placement | before A1, after A0a | no |`, `| XR-8 interruption scope | before A2, after A0b | no |` (layer 681, 684, 685, 686; readiness 4c).
- Proposed: replace the whole table with the block below (readiness section 4a, lines 89 to 106, verbatim):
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
- Source: triage-fyq1029.md:26 (C9: "section 4a (§12 block)"); readiness section 4a (lines 86 to 107) and 4c (line 118).
- Answer: owner-answers-r59.md:43 items 5, 6, 7 and owner-answers-r59.md:60 (Q-A2-8); layer 373, 401, 409, 418 for the ANSWERED labels.
- Status: NEEDS-WORDING.
- Drift to check when pasting: the ADR-0021 row on base ends "(blocks the P20 observed-run evidence)"; the proposal adds "and the P26 chain". The proposal wins as written; the owner confirms it.

---

## 2. Owner decisions index: docs/research/2026-12-v2-owner-decisions-index.md

No verbatim proposal text exists for this file in the five triage files. The items that need owner wording are listed in section 5 (no text pasted). Rows that were already answered are in section 6.

---

## 3. Research notes

### 3.1 docs/research/2026-12-v2-a1-readiness.md

#### R1. O-3 owner action (line 65)

- Target (base): `3. **O-3 (OPEN-OWNER)** Answer PV-14 Q1 to Q7 (Q55:941). Then run the owner-present capture for each engine before adoption (E12, V2:112).`
- Proposed: reword "Answer PV-14 Q1 to Q7" to "Answer PV-14 Q1 and Q5" (the recommendation the triage gives: owner-answers-r59.md:53 answers the rest). Triage gives only "Q1 and Q5" as the new scope; the rest of the sentence is kept.
- Source: triage-fyq1033.md:37.
- Answer: owner-answers-r59.md:53 (PV-14, read in triage-fyq1033.md:37 as answering Q2, Q3, Q4, Q6, Q7). Contested: triage-fyq1042.md:87 and the PV-14 mapping draft say r59:53 answers none of the seven (0 of 7). The owner resolves this before R1 is pasted (see section 6, item 6).
- Status: NEEDS-WORDING, owner decision.

### 3.2 docs/research/2026-12-pv1-benchmark-gate-plan.md

#### P1. Silero row, gate cell (line 50)

- Target (base, gate column): `No, until the LICENSE at the release tag is read (REG Q6; A0a gap 5 at A0a:132). Note V2:249 states "(MIT) natively" as settled; REG D1 records that this is not settled`
- Proposed: `Yes, once the PV-1 number is taken on the VAD release; the PyPI 6.3 build tag must be read first (PV1-Q11).`
- Source: triage-fyq1037.md:36 (P1), :18.
- Answer: docs/research/2026-12-v2-licence-register.md:58 (row 13 CLEAR, MIT, tag v6.0 read 2026-12-07).
- Status: NEEDS-WORDING.

#### P2. PV1-Q11 question (line 185)

- Target (base): `| PV1-Q11 | Silero licence: which statement counts? | Read the LICENSE at the release tag before any Silero number counts for the gate | Basis: A0a:85; A0a gap 5 (A0a:132); REG Q6 |`
- Proposed (the text in the "question" cell): `Silero licence: read the LICENSE at the tag of each build measured. Tag v6.0 read 2026-12-07 (MIT); PyPI 6.3 build tag not read.`
- Source: triage-fyq1037.md:37 (P2), :19.
- Answer: licence register row 13 (2026-12-v2-licence-register.md:58).
- Status: NEEDS-WORDING. PV1-Q11 stays open for the 6.3 build tag.

#### P6. ricky0123/vad row, CSP cell (line 51)

- Target (base): `Only with the Silero row cleared and a CSP check (A0c)`
- Proposed: `Only with the Silero row cleared (done for tag v6.0) and a CSP check (A0c).`
- Source: triage-fyq1037.md:41 (P6).
- Answer: licence register row 13.
- Status: NEEDS-WORDING.

### 3.3 docs/research/2026-12-pv21-wake-word-design-note.md

#### P3. Cite list (line 121)

- Target (base): `- \`docs/research/2026-12-v2-licence-register.md\`: lines 55 (row 13, Silero), 63 to 65 (rows 21 to 23).`
- Proposed: `- \`docs/research/2026-12-v2-licence-register.md\`: line 58 (row 13, Silero), 63 to 65 (rows 21 to 23).`
- Source: triage-fyq1037.md:38 (P3), :24.
- Answer: licence register row 13 sits at line 58 on base (the register moved from line 55).
- Status: NEEDS-WORDING (a pure citation fix).

### 3.4 docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md

#### P4. PV2R-Q5 recommendation (line 86)

- Target (base): `- **PV2R-Q5:** Must the Silero licence question be settled before any VAD engine is chosen? **Recommendation: yes; Silero is the VAD candidate in the row (ext:323), and its licence is a separate open item (\`docs/research/2026-12-v2-a0a-survey.md\`, Gaps item 5).**`
- Proposed (the recommendation sentence, replaces "Recommendation: yes; ... Gaps item 5)."): `Recommendation: no VAD is chosen until the PyPI 6.3 build tag LICENSE is read; the tag v6.0 read (MIT, register row 13) is already on file.`
- Source: triage-fyq1037.md:39 (P4), :26.
- Answer: licence register row 13.
- Status: NEEDS-WORDING.

#### P5. Engine licences line (line 91)

- Target (base, sentence after "Parakeet is blocked for shipping (PAR-1)."): `Until both are settled, whisper.cpp is blocked by the Whisper weights row`
- Proposed: `Until Parakeet is settled (PAR-1) and the Whisper weights row (register UNKNOWN) is read, whisper.cpp is blocked; Silero is CLEAR (MIT, tag v6.0).`
- Source: triage-fyq1037.md:40 (P5), :28.
- Answer: licence register row 13; Whisper weights row still UNKNOWN (register line 44).
- Status: NEEDS-WORDING.

---

## 4. Already done or gone (no paste needed)

| Item | Target (base) | Evidence | Source |
|---|---|---|---|
| fyq1018 index row V2-XR4 "Leave open" | docs/research/2026-12-v2-owner-decisions-index.md:37 | Base already reads "Decided by owner (owner-answers-r59.md:43, :48): placement A, no raw-audio retention, no VAD in A1." | triage-fyq1018.md:38 |
| fyq1018 index row F967-Q2 | docs/research/2026-12-v2-owner-decisions-index.md:591 | Base already reads "ANSWERED: r59:43 item 6". | triage-fyq1018.md:39 |
| fyq1037 P1 to P6 target text | pv1:50 / :51 / :185, pv21:121, pv2:86 / :91 | Each target text is still present on base (not gone). Only the STALE-LABEL appends from fyq1037 are on base; the proposals are not. | triage-fyq1037.md |
| fyq1033 C4 A0c Q5 body rows | docs/research/2026-12-v2-a0c-probe-results.md:19, 21, 29, 142 | Already PASS at 700 MB with A-A0C-1206b on base (fyq1033 item 1). No proposal needed. | triage-fyq1033.md:12 |
| fyq1029 C1 XR-4 label at layer 525 | layer 525 | Base already carries "(answered: placement A, no raw-audio retention, r59:43 item 6)"; the label word update is applied. | triage-fyq1029.md:9 |
| fyq1029 C4 A0c footprint, PV-16 row | layer 499 | Cite appended on base (fyq1029 applied in place). Not a proposal. | triage-fyq1029.md:12 |

Also gone: the four §12 rows that section 4c removes are still on base (layer 681, 684, 685, 686); they are not gone, they are covered by L7.

---

## 5. Items marked NEEDS-WORDING with no text in the triage file (not pasted)

These are not invented. The triage files name the gap; the owner or the note's author writes the text.

- fyq1018 (triage-fyq1018.md:21, :36, :40-48): layer 532 (XR-4 option B CSP row), layer 664 (message modality), layer 681-686 gate table timing, index 57 (AUD-D2), index 159 (XR8-Q2 spoken stop), index 312 (PV7-Q10), index 356 (PV18R-Q6), index 481 (generic OPEN summary), index 624 to 626 (C9 to C11). Owner call or new wording needed.
- fyq1029 (triage-fyq1029.md:15, :28): layer 150 gate wording for endpoint latency (owner work, per the fyq1028 design note). Layer 138 endpointing residual (see Q-list, section 6).
- fyq1033 (triage-fyq1033.md:38-39): docs/research/2026-12-v2-a1-microphone-threat-entry.md:44 (M7, recommendation only); docs/research/2026-12-v2-owner-decisions-index.md, 81 hits, owner refresh.
- fyq1042 (triage-fyq1042.md:87 and 93): the PV-14 cell stays open; no text.

---

## 6. Open owner questions, each once, with the recommendation

1. **Q-C1 (XR-13, PV-13, PV-20): is the AppContainer ruling in force?** r52:413 says build and design follow the native AppContainer named-pipe broker; r59:6 says ADR-0053 (MXC) and the 2026-12-02 AppContainer ruling stay both parked, with Q-MXC-1 "defer, run probe P6 first". Recommendation: treat the AppContainer ruling as parked (r59:6, the later and specific answer). Build nothing from r52:413 until probe P6 has run. XR-13 stands. (triage-fyq1042.md:70-74)
2. **Q-C2 (PV-5): may the tray start Core at sign-in?** r59:49 Q2 says yes (tray may start Core); r59:12 OPEN-PV5-ESTOP bars the tray from reading the local token; r59:50 flags the conflict. Recommendation: allow the sign-in start only through a launcher that owns the control token and gives the tray an observe-only credential; the tray never reads the token. (triage-fyq1042.md:76-79)
3. **Q-C3 (PV-3, ADR-first cell): which ADR carries §1.6, and does it need an amendment record?** r59:45 item 2 says amend to "never by voice alone". Recommendation: owner confirms which ADR is §1.6; then the ADR-first cell reads "yes (amends §1.6)", or stays "no". Not edited. (triage-fyq1042.md:81-84)
4. **C5 (decision order): does XR-4 placement A stand although A0a has no measured row?** layer 118 and 685 say A0a feeds XR-4 before A1. Recommendation: yes; placement rests on the design facts, not on A0a numbers. The owner records that in layer 685 and layer 118. (triage-fyq1029.md:13, :21)
5. **C2 residual (A1 endpointing): does A1 endpoint on push-to-talk release only, with no VAD (ADR-0050 §2)?** Recommendation: yes; add one line to the A1 boundary (layer 138). (triage-fyq1029.md:22; triage-fyq1033.md:38)
6. **PV-14 Q26 (owner-questions-r55.md:941): map the r59 answers to PV-14 Q1 to Q7.** The mapping draft (`D:\Archeus\.collab\runs\pv14-r59-mapping-draft.md`) finds none of the seven answered by r59:53; Q1 elevated capture, Q2 DNS, Q3 online speech, Q4 offline run, Q5 idle window, Q6 AccessKey, Q7 raw capture location stay open. Recommendation: confirm the draft; until then keep PV-14 open and do not paste the R1 "Q1 and Q5" rewording. (owner-questions-r55.md:941-942; triage-fyq1042.md:46, :87)

---

## Checks

- Docs only. No target file edited, no test run, no CPU check needed (no heavy process).
- Every target line in sections 1 to 3 was found on base 306511fa by text, and quoted from base.
- The proposed text in sections 1 to 3 is copied from the triage files or readiness section 4; no new wording invented.
- Network: none.
