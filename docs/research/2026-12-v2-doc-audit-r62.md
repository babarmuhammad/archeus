# V2 document audit, round 62 (pv20-fyq594)

Status: research note, docs only. No product code, no tests run, no network. The V2 document
(`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`) and every other file were not edited. Only the
notes named below were edited, and only for cites, quotes, counts and pointers. No decision,
status or owner ruling was changed.

Checked at base `2facc2e5` (worktree `pv20-fyq594`). Line numbers are for that base. Every repo
cite was opened on this base with the line printed. External sources (PyPI, Hugging Face, Qt,
Microsoft Learn, MDN, GitHub, Coqui, Riverbank) were not re-fetched: no network. They are marked
NOT CHECKED, not OK.

## Scope and method

- Read first: `docs/research/2026-12-v2-doc-audit-r61.md` (format and rigour). Its R61-05 (PV-13
  delivered) is applied in V2:492 and V2:636.
- Notes audited: `2026-12-v2-licence-register.md`, `2026-12-pv13-confinement-status-note.md`,
  `2026-12-v2-a0b-tts-survey.md`, `2026-12-v2-a0c-survey.md`, `2026-12-xr9-telemetry-gate-design-note.md`,
  `2026-12-xr8-design-note.md`, and owner index sections 2.11 and 2.12 of
  `2026-12-v2-owner-decisions-index.md`.
- Each item is one cite, quote, count or pointer. OK when the cited file and line on this base say
  what the note says. WRONG when the line says something else, does not exist, or a count does not
  match the real rows. WRONG items are fixed in place when the fix is a cite, quote, count or
  pointer. Where the fix needs a judgement, the item is left as it is and listed as an owner question
  with one recommendation.
- Counts were recounted by script from the tables in this file (IDs and result column).
- Each edited note was checked after the edit: the line count of each note changed by the same
  amount it had before (`git diff --numstat` shows added equal to deleted for all four edited notes).

## Findings (WRONG items)

### R62-01 (wrong, fixed): licence register D1, V2:78 quote
- Note quoted V2:78 as calling the Silero question "a separate open item (survey §8, open question 5)".
- Real V2:78 now reads "a separate open item" and points to the A0a survey: candidate 8, Silero, and
  Gaps item 5 at line 132. The quoted parenthesis is not in the current V2 text.
- Fix: D1 now records the pre-fyq592 wording as history and the current wording with its real pointer.

### R62-02 (wrong, fixed): licence register D6, V2:297 quote
- Note quoted V2:297 as "Windows' built-in speech synthesis [I: not researched]".
- Real V2:297: "Windows' built-in speech synthesis (surveyed in `docs/research/2026-12-v2-a0b-tts-survey.md`,
  candidate 1)".
- Fix: quote V2:297 as it reads.

### R62-03 (wrong, fixed): licence register D6, V2:87 quote
- Note quoted V2:87 as "Windows TTS, tray and hotkey options were not researched".
- Real V2:87: "Windows TTS was surveyed (...); tray and hotkey options were not researched".
- Fix: quote the real sentence. The rest of D6 (the "[I: not researched]" tag is on speech recognition
  at V2:257-258) is left for owner question OQ-01.

### R62-04 (wrong, fixed): licence register section 4 Q0 cite
- Note said: "T1082 §7 and A0c:123 say 'the owner'".
- Real A0c:123 says "an owner decision"; "must be settled by the owner first" is at A0c:149.
- Fix: cite A0c:149.

### R62-05 (wrong, fixed): PV-13 note section 1, owner index claim
- Note said: "the owner decisions index has no row for PV-13".
- Real: owner index section 2.11 (lines 157 to 166) holds PV13-Q1 to PV13-Q6 for this note. No index row
  names the study itself (search for `pv13-windows` gives no hit).
- Fix: section 2.11 is named; the claim that no row names the study is kept. Rewrapped to the same two
  lines, so the question lines stay at 105 to 115 and owner index 2.11 cites stay correct.

### R62-06 (wrong, fixed): XR-8 design note section 1, owner index cite
- Note said: the owner index repeats XR-8 at `:38`.
- Real: `:38` is row V2-XR7. The XR-8 row (V2-XR8) is at `:39`.
- Fix: `:39` (row V2-XR8).

### R62-07 (wrong, fixed): XR-8 design note section 1, answer-first list
- Note said: XR-8 "is not in the index's 'answer first' list (`:24`)".
- Real: `:24` is the XR-4 count line. XR-8 is item 3 of the answer-first list at `:15`.
- Fix: "item 3 of the index's 'answer first' list (`:15`)".

### R62-08 (wrong, fixed): XR-8 design note section 3(c), quote
- Note said: `stop_mission` makes the mission wait (`:765`, "its mission waits").
- Real `executions.py:765` docstring: "which then waits". "its mission waits for them" is the stop_execution
  docstring at `:756`.
- Fix: quote "which then waits" at `:765`.

### R62-09 (wrong, fixed): XR-9 design note section 1, owner index cites
- Note said: the owner index repeats XR-9 at `:16` (item 4 of section 1) and `:39` (row V2-XR9).
- Real: `:16` is item 4 (XR-2). XR-9 is item 1 at `:13`. `:39` is row V2-XR8. Row V2-XR9 is at `:40`.
- Fix: `:13` (item 1 of section 1) and `:40` (row V2-XR9).

### R62-10 (wrong, fixed): XR-9 design note section 4, research-phase pointer
- Note said: research phases A0a to A0c add no product code (`ARCHEUS_V2_ASSISTANT_LAYER.md:112`).
- Real V2:112 is the shared gate "telemetry off and verified (XR-9's answer, once decided)". The
  statement is at V2:98-100.
- Fix: `:98-100`.

### R62-11 (wrong, fixed): XR-9 design note section 1 table, "XR-10 entry"
- Note said: XR-10 decided push-to-talk (`ADR-0050.md`, XR-10 entry).
- Real: ADR-0050 has no entry labelled XR-10. The ruling is named in its status (line 3) and in section 2
  (line 33, "Activation is push-to-talk").
- Fix: `ADR-0050.md:3` and `:33`.

### R62-12 (wrong, not fixed, owner question OQ-03): PV-13 note section 3A, ADR-0051 wording
- Note said: "ADR-0051's 2026-10-07 note says no native run is authorised."
- Real ADR-0051:152-153 (item 8 under "Current status (2026-10-07)"): "implementation is not started and not
  authorised". The phrase "native run" is not in ADR-0051 (a search for "native" matches only "Alternatives").
  The note's wording is a paraphrase, narrower than the ADR. Judgement on whether the paraphrase is acceptable:
  OQ-03. Not edited.

### R62-13 (wrong, not fixed, owner question OQ-04): stale "A0b survey is not in the repo" statements
- XR-8 design note, lines 35, 96 and 124: "No 2026-12 TTS survey exists in this worktree", "the survey is not
  in the repo", "The A0b TTS survey is not in this worktree".
- XR-9 design note, lines 48, 115 and 146: "The A0b TTS survey is not in the repo" (and "blocked by ... the A0b
  survey, which is not in the repo").
- Real: `docs/research/2026-12-v2-a0b-tts-survey.md` exists on this base (19 KB, read in this audit).
  The statements are stale. They drive "blocked by" and UNKNOWN statuses, so they are a judgement: OQ-04. Not edited.

## Withdrawn draft finding

- A draft R62-13 said the owner index 2.12 heading "12 questions in 5 pointer rows" was wrong. Withdrawn after
  review: the five LIC rows hold Q0 and Q2 to Q12, which is 12 questions, and the 2.12 intro already says Q1 is
  PAR-1 in section 2.7. The heading was reverted; the file is unchanged in git for the owner index.

## Checked items, by note

Status key: OK, WRONG, or NOT CHECKED (external). "Real" gives the value found on this base where it differs.
"Fixed" in the result column means the WRONG item was corrected in place; "owner" means it is listed for a
judgement and not edited.

### Licence register (`docs/research/2026-12-v2-licence-register.md`)

| ID | Cite or count checked | Result | Real value or note |
|---|---|---|---|
| LR-01 | Section 5 CLEAR list (20 rows) | OK | Recount of section 1 status column: 20 CLEAR |
| LR-02 | Section 5 CONFLICT list (7 rows) | OK | 11, 13, 16, 25, 26, 28, 35 |
| LR-03 | Section 5 UNKNOWN list (20 rows) | OK | 2, 3, 6, 8, 10, 18, 19, 20, 24, 27, 34, 39 to 47 |
| LR-04 | Section 1 total (47 rows) | OK | Rows 1 to 47 present, no gaps |
| LR-05 | Row 2, A0a:13 and A0a:24 (weights not fetched) | OK | A0a:13 "Whisper sizes not fetched" |
| LR-06 | Row 3, A0a:11 (CTranslate2 cp310 wheel not verified) | OK | Line matches |
| LR-07 | Row 4, A0a:20 (whisper.cpp MIT, GitHub) | OK | Line matches |
| LR-08 | Row 5, A0a:23 (pywhispercpp MIT) | OK | Line matches |
| LR-09 | Row 6, A0a:33 (Vosk, info.license empty) | OK | Line matches |
| LR-10 | Row 7, A0a:42 (sherpa-onnx Apache) | OK | Line matches |
| LR-11 | Row 8, T1082:176 (onnx-asr MIT, F7) | OK | Line matches |
| LR-12 | Row 9, A0a:125 (onnxruntime MIT, 1.32.0) | OK | Line matches |
| LR-13 | Row 10, A0c:71 (onnxruntime-web not read) | OK | Line matches |
| LR-14 | Row 11, PARA:29, :38, :41, :44 (conflict quotes) | OK (2026-12-03 text) | Re-pointed 2026-12-06: PARA:41 now names the NVIDIA API Trial Terms; CC-BY-4.0 is PARA:44 |
| LR-15 | Row 11, PARA:81-85 (conflict inside NVIDIA page) | OK | Lines match |
| LR-16 | Row 12, PARA:115 and A0a:64 | OK | Both match |
| LR-17 | Row 13, A0c:65 (silero MIT in ricky0123 LICENSE) and A0a:85 | OK | Both match |
| LR-18 | Row 14, A0c:64 (ISC) | OK | Line matches |
| LR-19 | Row 16, A0a:95 and A0a:133 (TEN VAD) | OK | Both match |
| LR-20 | Row 17, A0a:72 (Moonshine small, MIT HF metadata) | OK | Line matches |
| LR-21 | Row 18, A0a:73 and T1082:178 | OK | Both match |
| LR-22 | Row 19, V2:74 quote "ideas only (MIT; macOS-only code)" | OK | Exact |
| LR-23 | Row 20, V2:257 and A0a:142 | OK | V2:257-258 carries the "[I: not researched...]" text |
| LR-24 | Row 21 to 23, A0a:113, :114-115, :120-121 | OK | All match |
| LR-25 | Row 24, A0b:14 quote "no official licence text found" | OK | Exact words in A0b:14 |
| LR-26 | Row 24, T1082:179 "default Windows voices: free, offline" | OK | Exact |
| LR-27 | Row 25, A0b:31 and T1082:180 | OK | Both match |
| LR-28 | Row 26, A0b:33 and T1082:181 | OK | Both match |
| LR-29 | Row 27, T1082:182 and A0b:32 | OK | Both match |
| LR-30 | Row 28, T1082:185 and A0b:51 | OK | Both match |
| LR-31 | Row 29 to 30, A0b:46 and :48, T1082:183 and :184 | OK | All match |
| LR-32 | Row 31 to 34, A0b:65, :66, :79, :80-81 | OK | All match |
| LR-33 | Row 35 to 38, A0c:38, :40, :41, :42-43, T1082:105, :149 | OK | All match |
| LR-34 | Row 35, cite V2:134 for "A1 option B" | OK | V2:134 is the A1 prerequisite line; see OQ-02 |
| LR-35 | Row 35, V2:179 (A3a prerequisite) | OK | Line matches |
| LR-36 | Row 39, T1082:150 and :272 | OK | Both match |
| LR-37 | Row 40 to 47, T1082:168, :169, :186 to :191 | OK | Each matches its tool name |
| LR-38 | Row 13 and row 22, V2:249 "Silero VAD v6 (MIT) natively" | OK | Exact |
| LR-39 | D1, A0a:85 quote "Treat as a conflict to close with the repo's release file" | OK | Exact |
| LR-40 | D1, A0a:81 (section 8) and A0a:132 (gap 5) | OK | Both match |
| LR-41 | D1, V2:78 quote | WRONG, fixed | R62-01 |
| LR-42 | D2, A0b:30 quote "archived by the owner on Oct 6, 2025" and T1082:180 "2025-08" | OK | Both match |
| LR-43 | D4, T1082:175 "CC-BY-4.0 (F7)" and T1082:3 (dated 2026-11-09) | OK | Both match |
| LR-44 | D5, T1082:178 "non-commercial (F9)" and A0a:73 | OK | Both match |
| LR-45 | D6, V2:297 quote | WRONG, fixed | R62-02 |
| LR-46 | D6, V2:87 quote | WRONG, fixed | R62-03 |
| LR-47 | D7, T1082:173, :184, :150 | OK | All three say "not stated" or "[?]" as quoted |
| LR-48 | D8, V2:76 and A0a:125, A0b:52 (onnxruntime 1.30 / 1.32.0) | OK | Both match |
| LR-49 | C2, A0c:65 and A0a:85 quotes | OK | Exact |
| LR-50 | C4, A0b:14 and T1082:179 | OK | Exact |
| LR-51 | C8, A0c:38, T1082:105, :149 | OK | Exact |
| LR-52 | Section 4 Q0, PARA:124 and V2:78 "a person with authority" | OK | V2:78 contains it; PARA:124 no longer does (asks counsel, 2026-12-06 rewrite) |
| LR-53 | Section 4 Q0, "the owner" at A0c:123 | WRONG, fixed | R62-04: real line is A0c:149 |
| LR-54 | Section 4 Q1, PARA:124 | OK | Line matches |
| LR-55 | Section 4 Q2, T1082:232-235 rule and :228-232 recommendation | OK | Both match |
| LR-56 | Section 4 Q4, T1082:262 verdict quote; item 97 at T1082:313 | OK | Both match |
| LR-57 | Section 4 Q5, T1082:316-318 | OK | Lines match |
| LR-58 | Section 4 Q7, A0b:119 (item 8) | OK | Line 119 is item 8 |
| LR-59 | Section 4 Q8, A0a:131 (gap 4) | OK | Line matches |
| LR-60 | Section 4 Q9, A0a:95 quote "Read the LICENSE file before use." | OK | Exact |
| LR-61 | Section 4 Q11 and Q12, T1082:319-320 and :323-325 | OK | Both match |
| LR-62 | Section 6, T1082:153 and :321 (vendored web files) | OK | Both match |
| LR-63 | Section 6, T1082 section 0 (line 22) and section 4(d) (line 239) | OK | Headings match |
| LR-64 | Section 6, ADR-0053:105 (MXC SDK/runtime) | OK | Line matches |
| LR-65 | Section 6, PARA:118 and A0a:131, A0a:133, A0c:43, A0c:71, A0b:81, A0b:31 | OK | Each matches |
| LR-66 | Section 6, A0a:86 (v6 release date not confirmed) | OK | Line matches |

### PV-13 confinement status note (`docs/research/2026-12-pv13-confinement-status-note.md`)

| ID | Cite or count checked | Result | Real value or note |
|---|---|---|---|
| PV-01 | V2:492 row: class R, phase "before PV-20" | OK | Row matches |
| PV-02 | V2:492 status cell "delivered 2026-10-07 (pv13 study)" | OK | R61-05 is applied |
| PV-03 | V2:636 graph "(delivered)" | OK | Line matches |
| PV-04 | Study:3 DELIVERED, 2026-10-07, research only | OK | Line matches |
| PV-05 | Study:5-8 "No implementation" | OK | Lines match |
| PV-06 | Study:11-12 and :21-23 spike not completed | OK | Lines match |
| PV-07 | Study:238-265 recommendation; ADR-0051:136-137 | OK | Both match |
| PV-08 | Study:210-215 Job object is not an identity boundary | OK | Lines match |
| PV-09 | Study:232-234 and :259-262 Windows Sandbox not on Home | OK | Lines match |
| PV-10 | Study:31-39 superseded by ADR-0053 / PV-20 | OK | Lines match |
| PV-11 | Study:277-282 and ADR-0051:142-144 (attempted, not complete) | OK | Both match |
| PV-12 | ADR-0051:3 DECIDED | OK | Line matches |
| PV-13 | ADR-0051:110-114 PV-13 delivered | OK | Lines match |
| PV-14 | ADR-0051:141 PV-20 built in parts, not admitted | OK | Line matches (amended 2026-11-01) |
| PV-15 | ADR-0051:133-135 G1 and G2 open | OK | Lines match |
| PV-16 | ADR-0053:3 DECIDED, MXC, amended 2026-10-29 | OK | Line matches |
| PV-17 | ADR-0053:53 PV-13 study is a prerequisite | OK | Line matches |
| PV-18 | ADR-0053:480-486 and :489-492 (open items and hardlink disposition) | OK | Both match |
| PV-19 | Amendment proposal :11 and :88 (native AppContainer, named pipe) | OK | Both match |
| PV-20 | `archeus/node/mxc.py:24` NATIVE_RUN_ENABLED = False | OK | Line 24 (the PV-20 design doc says :23; see "Other notes found in passing") |
| PV-21 | `archeus/node/mxc_pins.json` holds UNSET (design :67-70) | OK | Design doc lines 67 to 70 state it |
| PV-22 | `archeus/node/mxc_boundary.py:82` available() | OK | Line matches |
| PV-23 | Study:242-243 (B2 trigger conditions) | OK | Lines match |
| PV-24 | Study:267-276 (booleans-only proof) and :261-262 (Windows Sandbox tier) | OK | Both match |
| PV-25 | Study:288-290 (internetClient overlap with P23) | OK | Lines match |
| PV-26 | V2:227 "PV-20 admitted to production dispatch" in section 2 | OK | Line 227 is in section 2 (starts line 91) |
| PV-27 | Section 1: "the owner decisions index has no row for PV-13" | WRONG, fixed | R62-05: section 2.11 exists; no row names the study |
| PV-28 | Section 1: "No note under docs/research/ indexes it" | OK | No index names it; the 2026-12 amendment proposal (line 39) cites the study, which is a citation |
| PV-29 | Section 3A: "ADR-0051's 2026-10-07 note says no native run is authorised" | WRONG, owner | R62-12 (OQ-03): paraphrase, not edited |
| PV-30 | Section 4 PV13-Q1 to Q6, lines 105 to 115 | OK | Owner index 2.11 cites the same six lines |

### A0b TTS survey (`docs/research/2026-12-v2-a0b-tts-survey.md`)

| ID | Cite or count checked | Result | Real value or note |
|---|---|---|---|
| AB-01 | Count "19 pages with content read (S1 to S13, S15 to S20)" | OK | 13 + 6 = 19 source keys listed |
| AB-02 | Count "4 URLs returned HTTP 404" | OK | CPML: 2 URLs (S14). Piper LICENSE: 2 URLs (row 31 "HTTP 404 on two URLs") |
| AB-03 | Count "4 search summaries (S21 to S24)" | OK | S21 to S24 in the Sources list |
| AB-04 | Count "6 repo notes" | OK | Six listed in the Sources list, line 150 |
| AB-05 | A0b:14 "no official licence text found" | OK | Exact |
| AB-06 | A0b:30 "T-1082 gives the archive date as 2025-08" | OK | T1082:180 says 2025-08 |
| AB-07 | A0b:33 and T1082:181 "separate files with their own licences" | OK | T1082:181 |
| AB-08 | A0b:32 and T1082:182 (espeak-ng GPL, F12) | OK | T1082:182 |
| AB-09 | A0b:51 and T1082:185 (espeakng-loader GPL, [I] tag) | OK | T1082:185 |
| AB-10 | A0b:52 and A0a:125 (onnxruntime 1.32.0 needs Python 3.11) | OK | A0a:125 |
| AB-11 | A0b:15 and T1082:179 (Cosimo and Elsa, F10) | OK | Row corrected during review: the text is at A0b:15, not :14 |
| AB-12 | A0b:47 and T1082:183 (sizes about 300 MB, 80 MB) | OK | T1082:183 |
| AB-13 | A0b:119 "item 8" (licence files per voice) | OK | Line 119 is item 8 |
| AB-14 | A0b section 4 repo note: MeloTTS on `mps` in Jarvis | OK | External research line 602 says it |
| AB-15 | A0b section 2 "T-1082 §4(c)" for the GPL rule | OK | T1082 section 4(c) heading at line 228 |
| AB-16 | A0b:104 "T-1082 §4(c) keeps GPL code out of the Archeus process" | OK | T1082:232-235 |
| AB-17 | A0b Windows wheel and install facts (PyPI, Microsoft pages) | NOT CHECKED | External, no network |
| AB-18 | Header (lines 1 to 8): V2 §3.2 at line 294 (rows 22 and 23 in section 1); XR-8 §2 and §6; XR-9 §3.2 TTS row; T-1082 F10 to F14, F21, §4(c) | OK | All pointers exist |

### A0c desktop shell survey (`docs/research/2026-12-v2-a0c-survey.md`)

| ID | Cite or count checked | Result | Real value or note |
|---|---|---|---|
| AC-01 | V2:125-128 A0c definition, backlog PV-16, output quote | OK | Lines match |
| AC-02 | V2:314-327 five questions, "scratch build, never the product CSP" | OK | Questions at V2:317 to 323 |
| AC-03 | V2:325-327 output and legacy shell "evidence, not a commitment" | OK | Lines match |
| AC-04 | V2:134 "A0c reported if XR-4 picks option B" | OK | Line matches |
| AC-05 | V2:481 PV-2 repeats the condition | OK | Line matches |
| AC-06 | V2:179 A3a "Prerequisites: A0c reported", no condition | OK | Line matches |
| AC-07 | V2:180 tray needs nothing else; V2:181 hotkey also needs A1 | OK | Both match |
| AC-08 | V2:643 pipeline; V2:661 correction row | OK | Both match |
| AC-09 | V2:369 XR-4 OPEN | OK | Line matches |
| AC-10 | V2:373-374 option B: CSP change, QtWebEngine permission unverified | OK | Lines match |
| AC-11 | V2:98-100 research may run any time, no dependency | OK | Lines match |
| AC-12 | V2:495 PV-16 "ready-to-research" | OK | Line matches |
| AC-13 | `pyproject.toml:81` gui extra | OK | Line matches |
| AC-14 | `claude_sessions/gui_qt.py:76-79` and `:166-169` PyQt6 imports | OK | Both ranges import PyQt6 classes |
| AC-15 | `gui_qt.py:197` and `:294` QSystemTrayIcon | OK | Both lines match |
| AC-16 | `gui_qt.py` has no permission handler (grep "permission", "MediaAudio", "featurePermission") | OK | Zero hits |
| AC-17 | `archeus/api/auth.py:41-42` CSP text | OK | Two-line string, same content |
| AC-18 | `auth.py` has no `'wasm-unsafe-eval'` | OK | Grep "wasm" gives no hit |
| AC-19 | T1082:149 and T1082:105 (repo statements that disagree) | OK | Both match |
| AC-20 | Section 4 "A0a survey row 8" (Silero CC BY-NC snippet) | OK | A0a section 8 (heading at :81), line 85; "row" means candidate 8 |
| AC-21 | Section 5: A0c needed for A1 only if option B; A3a needs A0c regardless | OK | V2:134 and V2:179 |
| AC-22 | Section 3.4: ADR-0024 item 2 (idle invariant) | OK | ADR-0024.md:13 is item 2 "Idle invariant" |
| AC-23 | Count "13 primary pages with content read; 1 truncated" | OK | Source keys S1 to S13 listed; S6 is the truncated one |
| AC-24 | Vendor and registry facts (PyPI, Riverbank FAQ, Qt docs, MDN, Microsoft Learn) | NOT CHECKED | External, no network |

### XR-9 telemetry gate design note (`docs/research/2026-12-xr9-telemetry-gate-design-note.md`)

| ID | Cite or count checked | Result | Real value or note |
|---|---|---|---|
| X9-01 | V2:414 register header quote | OK | Header line matches the quote |
| X9-02 | V2:415-421 options (a) uniform gate, (b) inconsistent; phase line | OK | Lines match |
| X9-03 | Owner index `:16` for XR-9 (item 4) | WRONG, fixed | R62-09: item 1 at `:13` |
| X9-04 | Owner index `:39` for row V2-XR9 | WRONG, fixed | R62-09: row at `:40` |
| X9-05 | Owner index `:13` (XR-9 item 1, count 7) | OK | Line 13 says "Count 7: A1, A2, A4, A5, PV-2, PV-4, PV-14" |
| X9-06 | V2:112 shared gate "telemetry off and verified" | OK | Line matches |
| X9-07 | V2:602 "any component with telemetry on" on the exclusion list | OK | Line 602, within section 9 list |
| X9-08 | V2:83 row 18 "off and verified, or not adopted" | OK | Row matches |
| X9-09 | V2:216 and V2:240 "a telemetry-off proof" (A4, A5) | OK | Both match |
| X9-10 | V2:421 phase "before the first adoption (A1, A2, A4, A5)" | OK | Line matches |
| X9-11 | V2:151 "a network capture showing no audio egress" | OK | Line matches |
| X9-12 | V2:98-100 research phases add no product code | WRONG, fixed | R62-10: note cited :112 |
| X9-13 | ADR-0050:61 telemetry rule; :58 provider rule; :56 local STT makes no LLM call | OK | All three lines match |
| X9-14 | ADR-0050 "XR-10 entry" | WRONG, fixed | R62-11 |
| X9-15 | ADR-0037:62 "telemetry off and verified" | OK | Line matches |
| X9-16 | ADR-0051:20 network off; ADR-0053:101 network containment | OK | Both match |
| X9-17 | ADR-0049 and ADR-0052 contain no telemetry text | OK | Grep "telemetry" gives no hit in either |
| X9-18 | Research :140, :141, :142 (X1, X2, X3) quotes | OK | Exact phrases present |
| X9-19 | Research :266-267 four projects telemetry on by default | OK | Lines match |
| X9-20 | Research X3 is Windows Harness | OK | Research table line 120 maps X3 to Windows Harness |
| X9-21 | Owner index `:7` (`.collab` not tracked) | OK | Line matches |
| X9-22 | `broker.py:31-33` sk-ant-api allow-list | OK | Lines match |
| X9-23 | `broker.py:69` BROKER_DISPATCH_ENABLED = False | OK | Line matches |
| X9-24 | `broker.py:214-265` check_destination | OK | Function spans these lines |
| X9-25 | `broker.py:233` https only | OK | Line matches |
| X9-26 | `broker.py:259-263` every address global | OK | Lines match |
| X9-27 | `broker.py:97` `_API_KEY = 'sk-ant-api'` | OK | Line matches |
| X9-28 | `broker.py:267-290` pinned https connection | OK | Class and function span these lines |
| X9-29 | `broker.py:292` NativeTransport | OK | Class line |
| X9-30 | `broker.py:346` audit deque | OK | Line matches |
| X9-31 | `broker.py:401` and `:603` check on issue and forward | OK | Both match |
| X9-32 | `broker.py:520` and `:592` audit row | OK | Both match |
| X9-33 | `mxc.py:168`, `:171` network deny, telemetry false | OK | Both match |
| X9-34 | `mxc.py:148-149` egress refusal; `:243-244` and `:264-266` validator | OK | All match |
| X9-35 | `tests/v1/unit/test_node_mxc_policy.py:240-244` | OK | Lines match |
| X9-36 | `pressure.py:25` and `manager.py:643` usage report (not outbound) | OK | Both are docstrings about usage reports |
| X9-37 | `archeus/cli/tui/client.py:20` LOOPBACK | OK | Line matches |
| X9-38 | `archeus/cli/main.py:593-622` http.client use | OK | Range contains `import http.client` at 593 |
| X9-39 | A0a:7 to 110 candidates; A0a:137 gap 10 (network capture) | OK | Lines match |
| X9-40 | A0a:110-122 licence notes for wake words | OK | Sections 11 and 12 |
| X9-41 | T1082:179 OS voices offline | OK | Line matches |
| X9-42 | Section 2 table (line 48): "The A0b TTS survey is not in the repo" | WRONG, owner | R62-13 (OQ-04): survey exists; not edited |
| X9-43 | Section 4 (line 115): "the A0b survey, which is not in the repo" | WRONG, owner | R62-13 (OQ-04) |
| X9-44 | Section 6 (line 146): "The A0b TTS survey is not in the repo" | WRONG, owner | R62-13 (OQ-04) |

### XR-8 design note (`docs/research/2026-12-xr8-design-note.md`)

| ID | Cite or count checked | Result | Real value or note |
|---|---|---|---|
| X8-01 | V2:405-412 XR-8 register entry (options, phase, blocks) | OK | Entry matches the paraphrase |
| X8-02 | V2:155-175 A2 section; :166-167 boundary; :173 acceptance quote | OK | Lines match |
| X8-03 | V2:483 PV-4 blocked by PV-18, XR-8, XR-9 | OK | Line matches |
| X8-04 | V2:490 PV-11 acceptance "no mission state change without a recorded command" | OK | Line matches |
| X8-05 | V2:123 and V2:312 "cancellation facts XR-8 needs" | OK | Both match |
| X8-06 | V2:80, :88, :555, :585, :642 register and index cross-references | OK | Each matches |
| X8-07 | Owner index `:38` for XR-8 | WRONG, fixed | R62-06: row V2-XR8 at `:39` |
| X8-08 | Owner index `:24` "not in answer first list" | WRONG, fixed | R62-07: item 3 at `:15` |
| X8-09 | ADR-0050:41-43 section 4 quote | OK | Exact |
| X8-10 | ADR-0050:39-40 section 3; :32 section 2; :84 section 13 | OK | Lines match (section 13 starts at :79) |
| X8-11 | V1 plan:1571 "interruption that is not a stop verb" | OK | Exact |
| X8-12 | ADR-0042:11-12 section 1 and :47-48 section 6 | OK | Both match |
| X8-13 | ADR-0037:33 "covers execute, stream, cancel" | OK | Exact |
| X8-14 | `archeus/harnesses/base.py:291` stop | OK | Line matches |
| X8-15 | Seam audit row S7 (:28), row S10 (:31), section 2 (:50) | OK | Rows match; :50 is in section 2 (lines 45 to 51) |
| X8-16 | `archeus/core/calls.py:60-61` timeout, `:76-78` run | OK | Lines match |
| X8-17 | `executions.py:733` stop_reason 'user' | OK | Default argument |
| X8-18 | `executions.py:755-757` and `:764-766` stop_execution and stop_mission | OK | Both match |
| X8-19 | `executions.py:765` quote "its mission waits" | WRONG, fixed | R62-08: real "which then waits" |
| X8-20 | `grammar.py:160-162` bare stop becomes cancel off EXECUTING | OK | Line 162 |
| X8-21 | `conversation.py:246-248` and `:323-333` cancel with no card | OK | Both match |
| X8-22 | ADR-0053:355 own calls only | OK | Line matches |
| X8-23 | External research :339 X13 quote "executions stop; nothing interrupts a spoken reply" | OK | Exact |
| X8-24 | V2:491 PV-12 "only if own calls stream"; :630 | OK | Both match |
| X8-25 | F-41, F-47, F-48 defined in no document in this worktree | OK | Only V2:555 maps them; no definition row found |
| X8-26 | Section 2 (line 35): "No 2026-12 TTS survey exists in this worktree" | WRONG, owner | R62-13 (OQ-04): survey exists |
| X8-27 | Section 4 item 4 (line 96): "the survey is not in the repo" | WRONG, owner | R62-13 (OQ-04) |
| X8-28 | Section 6 (line 124): "The A0b TTS survey is not in this worktree" | WRONG, owner | R62-13 (OQ-04) |

### Owner index sections 2.11 and 2.12 (`docs/research/2026-12-v2-owner-decisions-index.md`)

| ID | Cite or count checked | Result | Real value or note |
|---|---|---|---|
| OI-01 | 2.11 heading "6 questions" | OK | Six rows PV13-Q1 to Q6 |
| OI-02 | 2.11 PV13-Q1 cite `pv13-confinement-status-note.md:105` | OK | Line 105 is PV13-Q1 |
| OI-03 | 2.11 PV13-Q2 cite `:107` | OK | Line matches |
| OI-04 | 2.11 PV13-Q3 cite `:109` | OK | Line matches |
| OI-05 | 2.11 PV13-Q4 cite `:111` | OK | Line matches |
| OI-06 | 2.11 PV13-Q5 cite `:113` | OK | Line matches |
| OI-07 | 2.11 PV13-Q6 cite `:115` | OK | Line matches |
| OI-08 | 2.11 PV13-Q4 study lines 242-243 | OK | Lines match |
| OI-09 | 2.11 PV13-Q5 ADR-0053.md:489-492 | OK | Lines match |
| OI-10 | 2.11 PV13-Q2 "differs from ADR53-Q1 (section 2.6), which recommends native AppContainer" | OK | ADR53-Q1 answer is "Yes" to replacing MXC |
| OI-11 | 2.11 "related: ADR53-Q5 (section 2.6)" | OK | ADR53-Q5 exists in section 2.6 |
| OI-12 | 2.12 heading "12 questions in 5 pointer rows" | OK | The five rows hold 12 questions (Q0, Q2 to Q12); Q1 is PAR-1 in 2.7 |
| OI-13 | 2.12 LIC-G1 cites `:163`, `:165`, `:166`, `:168` (Q0, Q2, Q3, Q5) | OK | Each line is that question |
| OI-14 | 2.12 LIC-G2 cites `:167` (Q4); T1082:262 verdict | OK | Both match |
| OI-15 | 2.12 LIC-G3 cites `:169`, `:171`, `:172` (Q6, Q8, Q9); A0a gaps 4 to 6 at lines 131 to 133 | OK | All match |
| OI-16 | 2.12 LIC-G4 cites `:170`, `:173` (Q7, Q10); A0b:119 and A0b:81 | OK | All match |
| OI-17 | 2.12 LIC-G5 cites `:174`, `:175` (Q11, Q12) | OK | Both match |
| OI-18 | 2.12 LIC-G2 blocks "A3a prerequisite (V2:179)" | OK | Line 179 |
| OI-19 | 2.12 LIC-G2 owner item 97 at T-1082:313 and A0c:123 | OK | A0c:123 names item 97 |
| OI-20 | 2.12 LIC-G4 terms conflict "A0b:14 and T-1082:179 (register C4)" | OK | Both lines match C4 |

## Counts

Recounted by script from the tables above (IDs and result column).

| Note | Items | OK | WRONG | NOT CHECKED (external) | Fixed | Owner (WRONG, not edited) |
|---|---|---|---|---|---|---|
| Licence register (LR) | 66 | 62 | 4 | 0 | 4 | 0 |
| PV-13 status note (PV) | 30 | 28 | 2 | 0 | 1 | 1 |
| A0b TTS survey (AB) | 18 | 17 | 0 | 1 | 0 | 0 |
| A0c desktop shell survey (AC) | 24 | 23 | 0 | 1 | 0 | 0 |
| XR-9 telemetry gate note (X9) | 44 | 37 | 7 | 0 | 4 | 3 |
| XR-8 interruption note (X8) | 28 | 22 | 6 | 0 | 3 | 3 |
| Owner index 2.11 and 2.12 (OI) | 20 | 20 | 0 | 0 | 0 | 0 |
| Total | 230 | 209 | 19 | 2 | 12 | 7 |

So 228 items were checked on this base (209 OK, 19 WRONG); 2 are external and not checked. The 19 WRONG
rows are: 12 fixed in place (R62-01 to R62-11; R62-09 covers two rows, X9-03 and X9-04) and 7 left for
the owner (R62-12 covers PV-29; R62-13 covers X9-42 to X9-44 and X8-26 to X8-28). None of the 7 can be
fixed without a judgement.

## Owner questions (judgement, not edited)

- OQ-01. Licence register D6 (Windows speech research status). After R62-02 and R62-03, V2 says Windows TTS
  was surveyed. The only "not researched" tag left is on Windows speech RECOGNITION (V2:257-258), which
  register row 20 already covers. Should D6 stay as a coverage note or be deleted?
  Recommendation: delete D6; row 20 carries the point. Owner or register editor decides.
- OQ-02. Licence register row 35 "blocks" column cites V2:134 for the PyQt6 link. V2:134 is the A1
  prerequisite line and names no shell or binding. The binding link is at A0c:123 and T-1082:313.
  Recommendation: cite A0c:123 and T-1082:313 for the binding link, and keep V2:134 only for the A0c
  condition.
- OQ-03. PV-13 note section 3A says "ADR-0051's 2026-10-07 note says no native run is authorised". ADR-0051:152-153
  says "implementation is not started and not authorised". Recommendation: quote the ADR words exactly.
  The note's narrower "native run" is a paraphrase; whether it is acceptable is the owner's call.
- OQ-04. Stale "A0b TTS survey is not in the repo" statements in the XR-8 note (lines 35, 96, 124) and the XR-9
  note (lines 48, 115, 146). The survey is at `docs/research/2026-12-v2-a0b-tts-survey.md`. Recommendation:
  refresh those sentences to point at the survey, and keep UNKNOWN wherever the survey does not close the fact
  (for example WinRT cancellation, which the survey marks UNKNOWN). Blocked-by statuses are the owner's call.
- OQ-05. Licence register section 2 lists conflicts C1 to C8, but section 5 counts 7 CONFLICT rows: row 24 (C4) is
  UNKNOWN. Recommendation: keep row 24 as UNKNOWN and say in C4 that it is an UNKNOWN conflict. No edit made.

## Other notes found in passing (not counted, not edited)

- `docs/architecture/pv20-execution-isolation-design.md` (around line 67) cites `archeus/node/mxc.py:23` for
  NATIVE_RUN_ENABLED. The line on this base is 24 (the PV-13 note cites 24, correctly). Belongs to the PV-20
  design card.
- Owner index section 2.6 ADR53-Q1 recommends replacing MXC; ADR-0053 still names MXC (ADR-0053:3). This is
  the same open backend question as R61-02. Not a cite error.

## Not checked

- Every external fact in the notes (PyPI and Hugging Face metadata, Qt documentation and registry fields, MDN,
  Microsoft Learn, Riverbank FAQ, GitHub sidebars, Coqui pages, Qt WebEngine version headers). No network.
- The base SHAs in the note headers (`b56a2756`, `bf266bb8`, `fadc5cc4`, `fe34b9ba`) were not verified as
  commits. This worktree is at `2facc2e5`.
- The `.collab/` runs and owner answers cited by the index are not in this worktree.
- No test was run and no code was executed. Line numbers were read on this base with a line viewer.
- ADR-0051, ADR-0053 and ADR-0042 were checked by the cited lines and headings only, not read in full.
