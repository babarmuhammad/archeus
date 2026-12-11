# V2 owner paste pack: every open wording proposal (card fyq1048)

Base: 306511fa (staging head, with the last two batches merged). Branch pv20-fyq1048.
Scope: the NEEDS-WORDING proposals and owner questions left by cards fyq1018, fyq1029, fyq1033, fyq1037 and fyq1042 in their triage files (`D:\Archeus\.collab\runs\triage-fyq10xx.md`), and by docs/research/2026-12-v2-a1-readiness.md section 4. No target file is edited here: the owner pastes.

How to read an entry:
- **Target** is the line as it stands on base 306511fa (found by text; line numbers in the triage files moved).
- **Proposed** is the replacement text, quoted from the triage file (or from readiness section 4, which the triage file names as the text to paste).
- **Source** is the card and the triage line that carry the proposal; **Answer** is the owner answer it rests on (file:line).
- Line numbers of the target files are on base; the layer document uses CRLF line endings.

Counts: 18 proposals with text (section 1: 10 entries, one of them the CHOOSE pair L8a and L8b for layer line 150; section 2: 1 entry; section 3: 7 entries), 6 "already done or gone" rows (section 4), 6 owner questions (section 6). Items that the triage files mark NEEDS-WORDING but whose answer is still open are WAITING in section 5, with the question id, and get no text.

Counts addendum (fyq1367, 2026-12-10): section 8 entry 10 (Q136, R73-1) added from index section 2.48. The R73-3 row is a correction in the PV-6 draft, not an owner question, so it has no paste entry.

Counts addendum (fyq1371, 2026-12-10): section 8 entry 11 (Q138, R75-1 and R75-2) added from index section 2.49. The R75-3 row is fixed in code (9e7c1e49), so it has no paste entry.

Counts addendum (fyq1386, 2026-12-11): section 8 entry 12 (Q139, R78-2) added from index section 2.50. R78-1 is carried by Q136 (entry 10), so it has no new entry; R78-3 is a dated docs line with no owner decision, so it has no paste entry.
Counts addendum (fyq1391, 2026-12-11): section 8 entry 13 (Q141, R79-1 and R79-2) added from index section 2.51. Neither row changes the ranking (count 1 each, PV-24 trigger B only), so the Counts line above is kept as written.

Counts addendum (fyq1399, 2026-12-11): 24 index rows moved from OPEN to DECIDED on owner answers r59 and r52 (index section 2.33 cross-check set): PV2R-Q2, PV4-Q1, PV4-Q2, PV5-Q1, PV15-Q4, PV25-Q1 to Q6, PV26-Q1, Q2, Q4 to Q7, PV27-Q1 to Q7. Left OPEN with a dated reason: PV1-Q15, Q68; ADR53-Q6 and F959-Q1 wait on Q142. The Counts line above is kept as written; no paste entry changed.
Counts addendum (fyq1402, 2026-12-11): 7 index rows moved from OPEN to DECIDED on owner answers r59 and r52: V2-XR4, V2-XR7, V2-XR8, V2-XR9 (section 2.1, r59:43, r59:60) and A0C-QA, A0C-QB, A0C-QC (section 2.31, r52:430). Left not DECIDED with a dated reason: A0C-QD (no owner answer), A0C-QE (Q1 not named). No paste entry added. Index DECIDED count 31.
Counts addendum (fyq1410, 2026-12-11): section 8 entries 14 to 16 (Q142, Q143, Q144) added from index section 2.52. Three open items, one per question. The touched rows keep their status and get dated notes only, so no row changes the Counts line above. The Counts line above is kept as written.

Addendum 2026-12-10 (fyq1355, base 7b88aefd): section 8 adds 16 open items as 6 numbered entries: Q72 and Q74 (one each), and the 14 rows R65-1 to R68-3 of index section 2.44 under Q123 (amended, 3 rows), Q126 (3), Q127 (4) and Q128 (4). Q68 is not repeated (section 7, item 8). No answered marker is added: owner-answers-r60.md shows none of the section 6 or 7 questions as answered. The Counts line above is kept as written.

Addendum 2026-12-10 (fyq1358, base 3c172345): section 8 adds 3 open items as entry 7, Q131 (R69-1 to R69-3, index section 2.45). The Counts line above is kept as written.
Addendum 2026-12-10 (fyq1359, base b5a893a3): section 8 adds 3 open items as entry 8, Q133 (R70-1 to R70-3, index section 2.46). The Counts line above is kept as written.
Addendum 2026-12-10 (fyq1361, base 6262eb1b): section 8 adds 2 open items as entry 9, Q134 (R71-2 and R71-3, index section 2.47). The Counts line above is kept as written.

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

### L8a. Gate wording, endpoint latency (line 150), CHOOSE A (Q35 option 1)

- Target (base): `- endpoint latency p95 (end of speech to final text, measured as A0a harness design §1a) within the target`
- Proposed (replaces the text after the dash): `endpoint latency p95 (from the speech-end mark on hand-marked test clips to final text, measured as A0a harness design §1a) within the target; key release is reported as a separate usability figure`
- Source: triage-fyq1029.md:15 and :28 (C3); docs/research/2026-12-v2-a1-endpoint-latency-design.md (fyq1028).
- Answer: OPEN, owner question Q35 (owner-questions-r55.md:1020). Recommendation is this option. No owner answer yet.
- Status: NEEDS-WORDING, CHOOSE. The owner keeps L8a or L8b and deletes the other.

### L8b. Gate wording, endpoint latency (line 150), CHOOSE B (Q35 option 2)

- Target (base): as L8a.
- Proposed (replaces the text after the dash): `endpoint latency p95 (from the push-to-talk key release to final text, including the time the key is held after speech; measured as A0a harness design §1a) within the target`
- Source and Answer: as L8a.
- Status: NEEDS-WORDING, CHOOSE. Not recommended by Q35; listed so the owner can pick it.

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

### L10. Option B CSP row (line 532)

- Target (base): `| CSP as a boundary (WASM) | XR-4 option B | OPEN |`
- Proposed: `| CSP as a boundary (WASM) | XR-4 option B | NOT USED under placement A (r59:43 item 6); a CSP change for option B stays OPEN (index AUD-D2) |`
- Source: triage-fyq1018.md:35.
- Answer: owner-answers-r59.md:43 item 6 (XR-4 placement A, no raw-audio retention). The answer does not accept a CSP change; AUD-D2 (index:57) stays open.
- Status: NEEDS-WORDING. "NOT USED" is the implication fyq1018 drew from placement A; the owner confirms it before paste.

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

### L11. Message modality row (line 664)

- Target (base): `| 5 | Message modality | **consistent, open.** Domain-model §6 points to XR-7, ADR-0050 §9 binds the provenance to it, and the code has no field (as expected) |`
- Proposed: `| 5 | Message modality | **ANSWERED: XR-7 (b) with V2-A1** (owner-answers-r59.md:43 item 7). Modality is in the message.created payload (owner-answers-r59.md:55, O6) and stored in the message body with no SQL migration (O7). The code has no field until V2-A1 |`
- Source: triage-fyq1018.md:36.
- Answer: owner-answers-r59.md:43 item 7; owner-answers-r59.md:55 O6 and O7.
- Status: NEEDS-WORDING (ANSWERED label, same vocabulary as L1).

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

Only one row has an answer that settles its wording (I1). The other index items that need wording are WAITING in section 5 (no text pasted). Rows that were already answered are in section 4.

### I1. C9 XR-7 migration (index line 624)

- Target (base): `Status: open. The note asks for the register's wording to change.` (end of the C9 bullet)
- Proposed: `Status: answered (owner-answers-r59.md:43 item 7; owner-answers-r59.md:55 O7: body JSON, no migration 0019). The register wording at layer line 401 is not changed by this entry.`
- Source: triage-fyq1018.md:46.
- Answer: owner-answers-r59.md:43 item 7; owner-answers-r59.md:55 O7.
- Status: NEEDS-WORDING. The layer line 401 wording ("one small migration") is a separate item, not written here (section 5).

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
- Answer: docs/research/2026-12-v2-licence-register.md:58 (row 13 CLEAR, MIT, tag v6.0 read 2026-12-07). Correction 2026-12-07 (coordinator, base 9ed9340a): row 13 is at line 61 now; line 58 is row 10.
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
- Answer: licence register row 13 sits at line 58 on base (the register moved from line 55). Correction 2026-12-07 (fyq1156, base 9ed9340a): row 13 is at line 61 now (`grep -n Silero` on the register gives line 61; line 58 is row 10, onnxruntime-web). The Proposed line above keeps its old :58 text; the owner should paste line 61.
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
- Proposed: `Until Parakeet is settled (PAR-1) and the Whisper weights row (register UNKNOWN) is read, whisper.cpp is blocked; Silero is CLEAR (MIT, tag v6.0).` Correction 2026-12-07 (fyq1065): register row 2 is CONFLICT, not UNKNOWN (since 2026-12-06, commit cb1f8e42). The proposed wording should read: Whisper weights row (register CONFLICT, owner Q42 open).
- Source: triage-fyq1037.md:40 (P5), :28.
- Answer: licence register row 13; Whisper weights row still UNKNOWN (register line 44). Correction 2026-12-07 (fyq1065): the Whisper weights row is register line 48 and its status is CONFLICT, not UNKNOWN. Register line 44 is the old cite.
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

## 5. WAITING: NEEDS-WORDING items with no answer yet (no text written)

Each item below has no owner answer that settles its wording. It stays here until the named question is answered; then its text goes into section 1 or 2 in the same style. Nothing here is invented.

- layer 138, "VAD and endpointing" (A1 endpointing residual): WAITING Q37 (owner-questions-r55.md:1034-1038; recommendation: A1 endpoints on push-to-talk release only). Same question covers docs/research/2026-12-v2-a1-microphone-threat-entry.md:44 (M7).
- layer 681-686 gate table timing: resolved by entry L7 (the whole table is replaced there); no separate text.
- layer 150: CHOOSE pair L8a and L8b, waiting for Q35 (owner-questions-r55.md:1020) to pick the variant.
- index 57, AUD-D2 (CSP change for XR-4 option B): WAITING AUD-D2 (the index row is the question; no answer in r59 or r52).
- index 159, XR8-Q2 (spoken "stop" reaching cancel): WAITING XR8-Q2. r59:60 answers playback stop only; the spoken cancel path is not answered.
- index 312, PV7-Q10 (which XR-9 rows apply to the browser component): WAITING PV7-Q10. The r59 uniform gate does not name rows.
- index 356, PV18R-Q6 (does XR-8 wait for the cancel measurement): WAITING PV18R-Q6 (owner call; the survey recommends waiting).
- index 481 (generic "Status of every row: OPEN" sentence): WAITING. Needs the owner index refresh (triage-fyq1033.md:39, 81 hits), not a one-line text: the sentence covers rows that are not all open.
- index 625, C10 (telemetry line in the A2 text, or drop the link): WAITING C10. Not answered: r59:43 item 5 sets the uniform gate but says nothing about the A2 text.
- index 626, C11 (XR-8 cites F-41, F-47, F-48 that no document defines): WAITING C11. Not an owner answer; a document defect for the XR-8 author.
- layer 401, "one small migration" (the register side of C9): not in the fyq1018 section 5 list; the answer exists (r59:55 O7), but no text is written here. Residual for a later pass.
- docs/research/2026-12-v2-owner-decisions-index.md, 81 hits (triage-fyq1033.md:39): WAITING owner index refresh; no question id.
- PV-14 cell (triage-fyq1042.md:87, 93): WAITING Q26 (owner-questions-r55.md:941). r59:53 does not answer Q1 to Q7 per the mapping draft.

---

## 6. Open owner questions, each once, with the recommendation

1. **Q-C1 (XR-13, PV-13, PV-20): is the AppContainer ruling in force?** r52:413 says build and design follow the native AppContainer named-pipe broker; r59:6 says ADR-0053 (MXC) and the 2026-12-02 AppContainer ruling stay both parked, with Q-MXC-1 "defer, run probe P6 first". Recommendation: treat the AppContainer ruling as parked (r59:6, the later and specific answer). Build nothing from r52:413 until probe P6 has run. XR-13 stands. (triage-fyq1042.md:70-74)
2. **Q-C2 (PV-5): may the tray start Core at sign-in?** r59:49 Q2 says yes (tray may start Core); r59:12 OPEN-PV5-ESTOP bars the tray from reading the local token; r59:50 flags the conflict. Recommendation: allow the sign-in start only through a launcher that owns the control token and gives the tray an observe-only credential; the tray never reads the token. (triage-fyq1042.md:76-79)
3. **Q-C3 (PV-3, ADR-first cell): which ADR carries §1.6, and does it need an amendment record?** r59:45 item 2 says amend to "never by voice alone". Recommendation: owner confirms which ADR is §1.6; then the ADR-first cell reads "yes (amends §1.6)", or stays "no". Not edited. (triage-fyq1042.md:81-84)
4. **C5 (decision order): does XR-4 placement A stand although A0a has no measured row?** layer 118 and 685 say A0a feeds XR-4 before A1. Recommendation: yes; placement rests on the design facts, not on A0a numbers. The owner records that in layer 685 and layer 118. (triage-fyq1029.md:13, :21)
5. **C2 residual (A1 endpointing): does A1 endpoint on push-to-talk release only, with no VAD (ADR-0050 §2)?** Recommendation: yes; add one line to the A1 boundary (layer 138). (triage-fyq1029.md:22; triage-fyq1033.md:38)
6. **PV-14 Q26 (owner-questions-r55.md:941): map the r59 answers to PV-14 Q1 to Q7.** The mapping draft (`D:\Archeus\.collab\runs\pv14-r59-mapping-draft.md`) finds none of the seven answered by r59:53; Q1 elevated capture, Q2 DNS, Q3 online speech, Q4 offline run, Q5 idle window, Q6 AccessKey, Q7 raw capture location stay open. Recommendation: confirm the draft; until then keep PV-14 open and do not paste the R1 "Q1 and Q5" rewording. (owner-questions-r55.md:941-942; triage-fyq1042.md:46, :87)

---

## 7. Added 2026-12-07 (fyq1152): V2 owner questions from index sections 2.35 to 2.40

Not in sections 1 to 6 before this pass. Each question is copied from its index row; the recommendation is the index's wording, verbatim. No decision is made here. Cites checked on base a7105fc4.

1. **A0B-N3 (A0b: model load inside the timed call): should an adapter load its model once before the timed call, and is the load time its own field?** Recommendation: Yes to both: load the model before the clock starts, and record the load time as its own field, never inside the two timing fields. The design should say so in one line. Source: index section 2.35, row A0B-N3; `tools/v2_research/a0b_bench.py:72-73`, `:135-136`. Not an A1 row (A0b feeds V2-A2).
2. **A0B-R2 (A0b: may the harness accept array or sequence audio chunks?)** Recommendation: Bytes only, as the design's adapter contract states. Refuse other chunk types, as the code does now. Reopen only when an adapter needs arrays, with a sample-count rule and a red test first. Source: index section 2.35, row A0B-R2; `tools/v2_research/a0b_bench.py:79-81`.
3. **Q56 (capture sidecar origin gate is switched off; V2 microphone entry O2): (a) keep O2 as written; (b) the sidecar gets its own credential on a named channel, and the origin gate is not cited as its control until it is switched on; (c) switch `ORIGIN_ENFORCEMENT_ENABLED` on before A1.** Recommendation: (b): the entry shows the sidecar channel as OPEN, PV-20 decides the credential, and the entry does not cite `origin.py` as an enforced control. Source: index section 2.36, row Q56; `archeus/api/origin.py:17`; `tests/v1/unit/test_api_origin.py:94`; `.collab/runs/owner-questions-r55.md:1168-1171`. Blocks the microphone entry (readiness E11).
4. **Q58 (PV-27 draft: the fail-closed reason cites a rule that is gone): keep open question 6 as the draft has it, or change the citation?** The question lists no options. Recommendation: Keep open question 6 as written (fail closed on Windows, fail open elsewhere, recorded as unmeasured), point its citation at `commands.py:239`, and drop the reason unless the author can cite it. Source: index section 2.37, row Q58; `archeus/core/application/commands.py:239`; `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:510` (PV-27 row); `.collab/runs/owner-questions-r55.md:1177-1178`. Blocks the PV-27 row.
5. **Q60 (PV-9 thresholds for building a context summary): (a) accept the thresholds as written; (b) accept them, but measure one full P21 cycle before any summary design; (c) drop the summary idea and only raise the 600-token default (`memory_budget`) if the skip rate is high.** Recommendation: (b): the thresholds are guesses until P21 gives real fire rates, so measure one cycle first. The budget can be raised later without a summary (option c) if the measured skip rate is high and re-asks are common. Source: index section 2.38, row Q60; `claude_sessions/recall.py:314` (was :309), `:545` (was :538); `claude_sessions/config.py:194` (was :181); `.collab/runs/owner-questions-r55.md:1189-1190`. Blocks the PV-9 row (parked after P21).
6. **Q64 (failover stream that dies mid-reply closes with no error): (a) keep the silent close; (b) on a mid-stream failure write an Anthropic-style SSE error event and then close, as the gateway already does; (c) raise and log only, no client event.** Recommendation: (b): it matches the gateway, costs a few lines in `_relay`, and lets the client tell a failed reply from a finished one. Source: index section 2.39, row Q64; `claude_sessions/failover.py:414-416`; `claude_sessions/gateway.py:687-691`; `.collab/runs/owner-questions-r55.md:1205-1206`. Blocks the PV-12 row.
7. **Q65 (failover retries a request whose header timeout may already be billed): (a) keep retrying on a header timeout, as now; (b) retry only on connect errors and HTTP 4xx before any request body was sent, not on a timeout after sending; (c) keep retrying but log the first attempt as possibly billed.** Recommendation: (b): a timeout after sending does not prove the upstream did nothing, and a second paid run is the cost the owner wants to avoid. Connect errors and 4xx verdicts still fail over. Source: index section 2.40, row Q65; `claude_sessions/failover.py:47`, `:336`, `:480`; `.collab/runs/owner-questions-r55.md:1209-1210`. Blocks the PV-12 row.

8. **Q68 (run the one-minute foreground hotkey probe that settles Q4?): (a) run it once, about 1 minute, scratch window focused, owner away from the keyboard and not in a call, under the load gate; (b) do not run it, keep Q4 INCONCLUSIVE and PV-5 parked; (c) run only the PostThreadMessageW partial check (no focus, no key), which cannot give PASS.** Recommendation: (a), when the owner is not in a call and away from the keyboard, and at a time he chooses. It is the only run that can give PASS or FAIL. The PASS and FAIL lines stay as written in `docs/research/2026-12-v2-a0c-probe-design.md` lines 129-132. Running it needs your OK; nothing has been run. Source: index section 2.41, row Q68; `.collab/runs/owner-questions-r55.md:1221-1223`; `docs/research/2026-12-v2-a0c-probe-results.md:82-86`. Blocks PV-5 and the PV-16 Q4 answer. Note (added fyq1156): owner answer A-A0C-1206b (`.collab/runs/owner-answers-r52.md:441`) already allows one supervised focus run of about 1 minute; the owner decides whether Q68 is needed on top of it.

Note: `claude_sessions/failover.py` and `gateway.py` are changed on other branches (pv20-fyq1144, pv20-fyq1150); the cites above are on a7105fc4 and may move after those merge.

## 8. Added 2026-12-10 (fyq1355): V2 owner questions from index sections 2.41 to 2.44

Not in sections 1 to 7 before this pass. Each question and recommendation is copied verbatim from its index row; no decision is made here. Q68 is not repeated (it is item 8 of section 7). The 14 rows of index section 2.44 are grouped under their owner question (Q123 amended, Q126, Q127, Q128); each row keeps its own question and recommendation. The index section is the source.

1. **Q72 (index section 2.42): M11 has no code precedent: the SHA-256 "over rules" is a policy stamp, not a file pin. Options: (a) M11 is a new control: a hash pin of the STT model in its manifest, refused on mismatch, designed on its own (O5 stays open); (b) drop the two precedent lines from the M11 rows and keep M11 MISSING with no design until O5 is answered.**
   - Recommendation: (a). A model file swapped on disk is caught by no existing code, and the MXC pins go away with ADR-0054, so neither precedent carries over.
   - Source: index section 2.42 (`docs/research/2026-12-v2-owner-decisions-index.md:657-661`). Status in the index: OPEN.

2. **Q74 (index section 2.43): Where the STT model file pin lives, and who writes it. Options: (a) a repo manifest beside the code, with a digest constant in code, the way mxc_pins.json and PINS_DIGEST work (archeus/node/mxc_pins.py:18-19, :71-72); a model update is a reviewed commit; (b) a release asset or a file in the user home, shipped with the model download.**
   - Recommendation: (a). A file in the user home can be rewritten by a process running as the user, so it proves nothing; a repo commit leaves a review record. The cost is one commit per model update.
   - Source: index section 2.43 (`docs/research/2026-12-v2-owner-decisions-index.md:663-667`). Status in the index: OPEN.

3. **Q123 (parked, amended by its 2026-12-10 addendum): rows R68-1 to R68-3 of index section 2.44.**
   - R68-1. Question: Can Mission FAILED publish a terminal A2A failure? Recommendation: No: only Mission COMPLETED or CANCELLED ends the A2A task; FAILED publishes no terminal state unless a separately authorised Core finalisation exists. Amends PV23-NEW-2 of Q123 (addendum 2026-12-10).
   - R68-2. Question: Should an open planner question map PLANNING and REPLANNING to input-required? Recommendation: Yes: an open mission-linked question maps to input-required and takes precedence over working for both states.
   - R68-3. Question: Is ENDED_REJECTED exactly "rejected"? Recommendation: No: mark the mapping lossy; tell REJECTED, EXPIRED and SUPERSEDED apart through the linked Approval, with a display reason for each.
   - Source: index section 2.44, rows R68-1 to R68-3 (`docs/research/2026-12-v2-owner-decisions-index.md:686-688`); design note `docs/research/2026-12-v2-pv23-task-state-vocabulary.md`, "Open design gaps (Codex r68)" items 1 to 3. PROPOSED in the note.

4. **Q126 (new, index section 2.44): rows R65-1 to R65-3 (PV-27 resource gate).**
   - R65-1. Question: Does an owner unblock reset the 30-minute resource-wait cap? Recommendation: Stamp a resource-wait generation on unblock; `resource` rows written before the stamp do not count toward the streak or the cap.
   - R65-2. Question: Should a resource hold on verification use the ERROR retry path? Recommendation: No: a separate held state with its own timer, uncharged, not counted in `errors`, persisted across a Core restart, with worker transitions defined.
   - R65-3. Question: Should the resource gate cover the confined verification path? Recommendation: Yes: one Core gate called before both `run_commands` and `run_confined_check`, with the same policy and the same held return.
   - Source: index section 2.44, rows R65-1 to R65-3 (`docs/research/2026-12-v2-owner-decisions-index.md:675-677`); `docs/research/2026-12-pv27-resource-gate-adr-draft.md`, "Open design gaps (Codex r65)" items 1 to 3. PROPOSED in the note.

5. **Q127 (new, index section 2.44): rows R66-1 to R66-4 (PV-25 and PV-26).**
   - R66-1. Question: Should confined verification run the report check? Recommendation: Yes, on both routes; for confined diffs compare against Core-held revision facts, never the workspace, and record the verdict after that comparison.
   - R66-2. Question: Does an unobserved clean tree count as satisfied for guarded missions? Recommendation: No: separate satisfied criteria from observed Core facts; a missing cleanliness observation stays unknown, with an explicit human-override rule (owner sets the rule).
   - R66-3. Question: Should a mission-level `changes_present` check gate human-only missions? Recommendation: Yes: define mission-wide Core-check storage and gating, independent of criterion command scheduling.
   - R66-4. Question: How complete must a rubric answer set be? Recommendation: Unique rubric IDs and exactly one unambiguous answer per configured ID; reject missing, duplicate, unknown or conflicting answers.
   - Source: index section 2.44, rows R66-1 to R66-4 (`docs/research/2026-12-v2-owner-decisions-index.md:678-681`); `docs/research/2026-12-pv25-reports-as-data-design-note.md` (R66-1) and `docs/research/2026-12-pv26-evaluator-rubric-design-note.md` (R66-2 to R66-4), "Open design gaps (Codex r66)". PROPOSED in the notes.

6. **Q128 (new, index section 2.44): rows R67-1 to R67-4 (PV-28 and PV-24).**
   - R67-1. Question: Should the verify-command pin check run before the confined/unconfined split? Recommendation: Yes: enforce `base_revision` and `verify_commands` before the split in `_verify_task`, and again in the confined retry path.
   - R67-2. Question: Should dispatch of a claimed task check the claim? Recommendation: Yes: validate and consume the claim atomically inside `dispatch_task` (holder authorised, expired claim ignored until a sweep clears it), in the same writer command.
   - R67-3. Question: Should a stale-base refusal stop the tick at the first READY task? Recommendation: No: the dispatch returns an explicit stale outcome, the tick keeps scanning other READY tasks, and the refusal shows in the task/Attention read model.
   - R67-4. Question: Should rollback by dropping the new task fields be allowed? Recommendation: No: keep the new fields and canonical hashing in the compatibility release (no rollback ban, per Q128).
   - Source: index section 2.44, rows R67-1 to R67-4 (`docs/research/2026-12-v2-owner-decisions-index.md:682-685`); `docs/research/2026-12-pv28-task-fields-design-note.md` (R67-1, R67-3, R67-4) and `docs/research/2026-12-pv24-claim-lock-board-design-note.md` (R67-2), "Open design gaps (Codex r67)". PROPOSED in the notes.

7. **Q131 (R69-1 to R69-3): index section 2.45, V2 voice path gaps from Codex r69 (PV-2 and PV-21 notes).**
   - R69-1. Question: Does the microphone close when the client, the key, the indicator or the device is lost, or only at the 30 s cap? Recommendation: a sidecar-owned deadline plus an activation lease that the client renews. Losing the lease, the indicator, the key or the device closes the microphone at once and releases the device. Fault-injection checks are listed as an A1 entry criteria.
   - R69-2. Question: Can a late or truncated transcript from an old activation land in the next turn? Recommendation: every capture, decode and review step carries the activation generation. A cancel or a device loss invalidates it, a late result of an old generation is dropped, and incomplete audio needs an explicit review before it becomes a `Message`.
   - R69-3. Question: Can one false wake accept store background speech as a user message? Recommendation: a detector activation creates only volatile capture and review state; a separate Send creates the `Message`. Test: a false activation followed by a cancel stores nothing.
   - Source: index section 2.45, rows R69-1 to R69-3 (`docs/research/2026-12-v2-owner-decisions-index.md`, section 2.45); `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md`, "Open design gaps (Codex r69)" items 1 to 3; the R69-3 pointer tag at `docs/research/2026-12-pv21-wake-word-design-note.md:86`. PROPOSED in the notes.

8. **Q133 (R70-1 to R70-3): index section 2.46, PV-14 telemetry proof gaps from Codex r70 (procedure note and verification design note).**
   - R70-1. Question: Does the 10 minute idle in the PV-14 proof watch a live engine, or does the bench exit before it? Recommendation: a bench option that keeps the engine loaded for a timed idle after the clips, then unloads it and waits 30 s; capture spans the whole run.
   - R70-2. Question: With whisper.cpp outbound blocked and no firewall log, can packet capture alone pass the telemetry-off proof? Recommendation: without firewall-log evidence of blocked attempts, the XR-9 result is "not measured", never "pass"; the unblocked capture run (telemetry) is kept apart from the offline functionality run.
   - R70-3. Question: Does the capture run record the configuration it tests? Recommendation: the capture run writes the effective environment of the engine process (the launcher's switches) to its jsonl, so the shipped config is recorded, not assumed.
   - Source: index section 2.46, rows R70-1 to R70-3 (`docs/research/2026-12-v2-owner-decisions-index.md`, section 2.46); `docs/research/2026-12-v2-pv14-telemetry-proof-procedure.md`, "Open design gaps (Codex r70)" items 1 to 3; the pointer tag at `docs/research/2026-12-pv14-telemetry-off-verification-design-note.md:201`. PROPOSED in the notes.

9. **Q134 (R71-2, R71-3): index section 2.47, V2 desktop surface gaps from Codex r71 (PV-4 spoken output and PV-5 tray notes).**
   - R71-2. Question: Can queued spoken output say text that is no longer true (approval resolved, conversation changed or credential revoked while audio waits)? Recommendation: Each queued utterance carries its source revision and the client generation, and is dropped when either moves (source removal, navigation, revocation or interruption); add acceptance cases.
   - R71-3. Question: Does the tray show a Core-lost state, and what does it show after a Core restart? Recommendation: An explicit disconnected mark (ADR-0027's hollow mark), a freshness expiry, and reattach when Core restarts; add Core-exit and restart acceptance cases.
   - Source: index section 2.47, rows R71-2 and R71-3 (`docs/research/2026-12-v2-owner-decisions-index.md`, section 2.47); `docs/research/2026-12-pv4-spoken-output-design-note.md` and `docs/research/2026-12-pv5-tray-hotkey-design-note.md`, "Open design gaps (Codex r71)" item 1 each. PROPOSED in the notes; Q134 (a) and (b) in `D:\Archeus\.collab\runs\owner-questions-r55.md`.

10. **Q136 (R73-1): index section 2.48, V2 voice approvals trust a client field from Codex r73 (PV-3 note).**
   - R73-1. Question: Can a transcript of another speaker saying "approve", sent without a `modality` field, pass the voice refusal? Recommendation: Voice origin comes from the channel's authority (a restricted voice-capable paired device or the capture sidecar's own channel), not from a body field; an approval always needs a separate tap bound to the exact approval and hash.
   - Source: index section 2.48, row R73-1 (`docs/research/2026-12-v2-owner-decisions-index.md`, section 2.48); `docs/research/2026-12-pv3-message-modality-design-note.md`, "Open design gaps (Codex r73)" item 1. PROPOSED in the note; Q136 in `D:\Archeus\.collab\runs\owner-questions-r55.md`. Option (b) keeps the client field and the documented limit.

11. **Q138 (R75-1, R75-2): index section 2.49, V2 endpoint and A2 readiness gaps from Codex r75 (A1 endpoint design note).**
   - R75-1. Question: Does the endpoint bench produce Whisper endpoint numbers by re-decoding growing audio, when the design says an engine with no streaming API is recorded as "no streaming adapter" and not measured by chunked batch calls? Recommendation: Option (2) as recommended in Q138 (a): keep the windowed numbers, label them "windowed batch, not streaming" and never use them for the A1 gate; option (1) drops the windowed path and records those engines as unmeasured for endpoint latency.
   - R75-2. Question: Can A2 become ready when its readiness needs a playback-probe report that only the A2 build can produce, while A2 work starts only after readiness? Recommendation: Make the playback report an A2 exit criterion; require at A2 entry only an approved probe design and the cancel contract (fyq991-Q2).
   - Source: index section 2.49, rows R75-1 and R75-2 (`docs/research/2026-12-v2-owner-decisions-index.md`, section 2.49); `docs/research/2026-12-v2-a1-endpoint-latency-design.md`, "Open design gaps (Codex r75)" items 1 and 2. PROPOSED in the note; Q138 (a) and (b) in `D:\Archeus\.collab\runs\owner-questions-r55.md`.

12. **Q139 (R78-2): index section 2.50, step-up on a confirmed stop or cancel from Codex r78 (V1 message post, P19 item 32 against ADR-0042 §6).**
   - R78-2. Question: Should a stop or cancel confirmation through the message post need step-up, as ADR-0042 §6 says? Recommendation: Option (2), step-up for cancel only: cancel loses work and cannot be undone; stop, pause and resume keep the `control` scope, since a PIN on an emergency stop slows the one action that must be fast.
   - Source: index section 2.50, row R78-2 (`docs/research/2026-12-v2-owner-decisions-index.md`, section 2.50); `.collab/reviews/CODEX-REVIEW-design-v2-r78-approvals.md`, row 2. Q139 in `D:\Archeus\.collab\runs\owner-questions-r55.md` also lists options (1) keep P19 and record the exemption in ADR-0042 §6, and (3) step-up for all four. OPEN owner question; no note text is proposed.

13. **Q141 (R79-1, R79-2): index section 2.51, PV-24 dispatch against a live claim and claim disposition on LOST, from Codex r79 (PV-24 claim-lock design note).**
   - R79-1. Question: Should dispatch skip a READY task that another client holds under a live claim, with a generation number on each claim that refuses late requests from an expired holder? Recommendation: Option (1) as recommended in Q141 (a): dispatch skips a task with a live claim held by someone else, and every claim carries a generation number checked on each later claim action; no new task state.
   - R79-2. Question: When the claim holder's execution is LOST, what happens to the claim? Recommendation: Option (1) as recommended in Q141 (b): settle the claim in the same transaction as the execution's end, released when the task goes back to READY for a retry and closed when it FAILS; option (2), leaving it to expire on its lease, is not recommended.
   - Source: index section 2.51, rows R79-1 and R79-2 (`docs/research/2026-12-v2-owner-decisions-index.md`, section 2.51); `docs/research/2026-12-pv24-claim-lock-board-design-note.md`, "Open design gaps (Codex r79, 2026-12-11)" items 1 and 2. PROPOSED in the note; Q141 (a) and (b) in `D:\Archeus\.collab\runs\owner-questions-r55.md`. OPEN owner question; no decision recorded.

14. **Q142 (index section 2.52): two owner answers disagree on the AppContainer ruling (r52:413 against r59:6).**
   - Q142. Question: Which owner answer governs the AppContainer ruling? Options: (1) r59 wins: the AppContainer ruling is parked; native build work on the boundary waits for probe P6. (2) r52 wins: build follows AppContainer now; only the MXC choice (ADR-0053) is parked until P6. Recommendation: (2). r59's question was about MXC; parking the AppContainer ruling with it looks like a side effect of the wording, and the native build already follows r52.
   - Source: index section 2.52, row Q142 (`docs/research/2026-12-v2-owner-decisions-index.md`); `.collab/runs/owner-questions-r55.md:1527-1532`. Touched rows: ADR53-Q1, ADR53-Q2, SEAM-Q2, PV13-Q2, F967-Q7, ADR53-Q6, F959-Q1 (each with a dated note). OPEN owner question; no decision recorded.

15. **Q143 (index section 2.52): a RUNNING execution that answers status but writes nothing has no end rule (fyq1396, fyq1404).**
   - Q143. Question: What ends an execution that is RUNNING, still answers status, but writes nothing? Options: (a) output-idle timeout: no new stream bytes for N seconds → LOST (heartbeat_missing), charged; needs a new setting N and a wording change in state-machines.md:407. (b) a liveness probe each harness answers (new adapter operation, no protocol exists). (c) leave it to the user stop and the ceiling. Recommendation: (a), with N set by the owner and a long silent tool call exempt while a tool request is open. Questions inside: what default N, and is a silent tool call exempt?
   - Source: index section 2.52, row Q143 (`docs/research/2026-12-v2-owner-decisions-index.md`); `.collab/runs/owner-questions-r55.md:1534-1537`; `docs/research/2026-12-v2-hung-executor-stall-note.md`. Touched row: PV24-Q4 (dated note). OPEN owner question; no decision recorded.

16. **Q144 (index section 2.52): a wake-word detector that passes PV21R-Q3 on licence, and which register treatment (fyq1407, fyq1409).**
   - Q144. Question: Which register treatment for the only detector that passes the licence rule on paper? Options: (1) mark register row 65 CLEAR (with a note that the training corpus is unnamed) and keep Pocketsphinx as the only candidate for a later PV-21 measurement; (2) keep row 65 UNKNOWN until the training corpus is known; (3) drop on-the-shelf detectors and plan own-trained weights on clean data (PV21R-Q5). Recommendation: (1), measurement still gated by PV-21's own open questions; no download or run until you approve one.
   - Source: index section 2.52, row Q144 (`docs/research/2026-12-v2-owner-decisions-index.md`); `.collab/runs/owner-questions-r55.md:1539-1543`; `docs/research/2026-12-v2-wake-word-detector-licence-scan.md`. Touched rows: PV21R-Q3, PV21R-Q5 (dated notes); register row 65 not edited. OPEN owner question; no decision recorded.

## Checks

- Docs only. No target file edited, no test run, no CPU check needed (no heavy process).
- Every target line in sections 1 to 3 was found on base 306511fa by text, and quoted from base.
- The proposed text in sections 1 to 3 is copied from the triage files or readiness section 4; no new wording invented.
- Network: none.
- fyq1355 pass (2026-12-10): section 8 added from index sections 2.41 to 2.44; owner-answers-r60.md checked for every section 6 and 7 question, none answered, no answered marker added; Q68 not repeated; no target file changed except this one; no test run; no network.
- fyq1358 pass (2026-12-10): entry 7 (Q131, R69-1 to R69-3) added to section 8 from index section 2.45, text copied from the new rows; Counts addendum added; no answered marker added; no test run; no network.
- fyq1359 pass (2026-12-10): entry 8 (Q133, R70-1 to R70-3) added to section 8 from index section 2.46, text copied from the new rows; Counts addendum added; no answered marker added; no test run; no network.
- fyq1361 pass (2026-12-10): entry 9 (Q134, R71-2 and R71-3) added to section 8 from index section 2.47, text copied from the new rows; Counts addendum added; no answered marker added; R71-1 has no paste entry (fixed in code); no test run; no network.
- fyq1367 pass (2026-12-10): entry 10 (Q136, R73-1) added to section 8 from index section 2.48, text copied from the new row; Counts addendum added; R73-3 has no paste entry (correction in the PV-6 draft); no answered marker added; no test run; no network.
- fyq1371 pass (2026-12-10): entry 11 (Q138, R75-1 and R75-2) added to section 8 from index section 2.49, text copied from the new rows; Counts addendum added; R75-3 has no paste entry (fixed in code 9e7c1e49); no answered marker added; no test run; no network.
- fyq1386 pass (2026-12-11): entry 12 (Q139, R78-2) added to section 8 from index section 2.50, text copied from the new row; Counts addendum added; R78-1 is carried by Q136 (entry 10) and R78-3 is a docs line, so neither has an entry; no answered marker added; no test run; no network.
- fyq1391 pass (2026-12-11): entry 13 (Q141, R79-1 and R79-2) added to section 8 from index section 2.51, text copied from the new rows; Counts addendum added; no answered marker added; no test run; no network.
- fyq1398 pass (2026-12-11): every OPEN row of the index checked against owner-answers r51, r52, r59 and r60; result and owner-look list in the index section "Cross-check against owner answers (fyq1398, 2026-12-11)" (`docs/research/2026-12-v2-owner-decisions-index.md`). Includes a CONFLICT on the Windows backend (`owner-answers-r59.md:6` against `owner-answers-r52.md:413`). No status, question or recommendation changed here; no test run; no network.

- fyq1410 pass (2026-12-11): entries 14 to 16 added to section 8 from index section 2.52, text copied from owner-questions-r55.md lines 1527-1543 and the new rows; Counts addendum added; no answered marker added; no test run; no network.
