# V2 notes consistency audit, round 69 (card fyq819, phase A0)

Status: research note, docs only. No product code, no tests, no network, no heavy run. The architecture document (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`) and the ADRs were read and not edited. Nothing here authorises a build.

Base: branch `pv20-fyq819` at `b22905d8` (the card base; worktree `D:/archeus-worktrees/pv20-fyq819`). Not stale: the base is `b22905d8` as briefed.

Abbreviations: `conv:n` = `archeus/core/application/conversation.py` line n. `narrow:n` = `archeus/core/application/narrowing.py` line n. `V2:n` = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line n. `A0c-probe:n` = `docs/research/2026-12-v2-a0c-probe-design.md` line n. `A0c-survey:n` = `docs/research/2026-12-v2-a0c-survey.md` line n. `voice:n` = `docs/research/2026-12-v2-chat-confirm-voice-note.md` line n. `reg:n` = `docs/research/2026-12-v2-licence-register.md` line n. `index:n` = `docs/research/2026-12-v2-owner-decisions-index.md` line n.

## 1. Cites checked

| note | cites checked | method |
|---|---|---|
| seam audit rows S7, S8, S23, S26, S27 | about 30 cites in the rows and the 3a restatement | `grep -n` and `sed -n` on `conv` and `narrow` at `b22905d8`; each cite read against the content it names |
| code behind S27 | `conv:820-929` (`directive`), `conv:464` and `:481` (callers with `brain=True`), `conv:264` (grammar caller, `brain=False`), `narrow:30-41` (`blocks_work`) | read in full |
| code behind S7, S8, S23 | `conv:236-262` (`apply_control`), `conv:310-377` (`confirm_by_message`, `_mission_verb`) | read in full |
| claim greps | `grep -i` for narrow, forbid, at once, cancel, resume, tray, idle over `docs/research/2026-12-v2-*.md` and `V2`; 20 files had hits | claim lines read in: voice note, A0c probe design, A0c survey, owner index (grep lines only), licence register, seam audit, `V2` (grep lines only) |
| licence register row 38 | reg:33 (status key), reg:93 (row 38), reg:172 (C13) | read |
| fixed rows | seam S27, S7 cites, S8 cites, S23 cites, S26 cites, voice:28, A0c-survey:83 and :126, reg row 38 note, index section 2.31 | edited, see section 2 and 3 |

Not read in full (claims UNVERIFIED): see section 6.

## 2. Seam rows: before -> after (`b22905d8`)

| row | verdict before -> after | cites before -> after (file `conv` unless stated) | why |
|---|---|---|---|
| S7 | WRONG -> WRONG | `:235` -> `:236` (apply_control); `:254-258` -> `:255-258`; `:356` -> `:357`; `:361-365` -> `:363`, `:365`; `:366-374` -> `:368-374`; restated 3a `:354-374` -> `:357-365` | the code still matches; cites drifted by one to nine lines. Verdict kept. |
| S8 | EXISTS -> EXISTS | decide `:133-147` -> `:134-147` (decision `:147`); confirm `:309-352` -> `:310-346`; verb set `:317-318` -> `:318`; version check `:331` -> `:332`; stop pause `:343-344` -> `:344-345`; cancel `:345` -> `:346` | the code still matches; no modality refusal |
| S23 | EXISTS -> EXISTS | verb set `:317-318` -> `:318`; card match `:321-325` -> `:320-330`; version `:331` -> `:332`; resume `:339-340` -> `:341`; cancel `:345` -> `:346` | the code still matches |
| S26 | EXISTS -> EXISTS | docstring `:819-825` -> `:820-829`; gate `:826-828` -> `:831-832`; widening `:861-862` -> `:887` (card in `widen` loop `:913-928`); standing `:831-843`, `:921` -> `:835-844`, `:838`, `:934` (`_standing_card` `:942`); `setMissionResources` `:899-900` -> `:928`; TUI handler `archeus/cli/tui/screens.py:431` (checked, unchanged) | widening is still proposed only, on a `change` card. Cites moved. |
| S27 | EXISTS -> **WRONG** | "applies at once, no card" -> applies at once only when it blocks no work and no model proposed it (`conv:878-881`, `:908`); a card otherwise (`conv:864-877`, with `blocks_work` at `:865-866`, `narrow:30-41`; model path `brain=True` at `:464`, `:481`); list write `:899` | the code changed in T-151 slice 3, and the row said "no card" in every case. Verdict change follows the S7 rule. |

Counts (seam audit, line 20): before `EXISTS 21, MISSING 3, WRONG 3`; after `EXISTS 20, MISSING 3, WRONG 4` (27 rows). The WRONG rows are now S7, S20, S21, S27.

Pins: no pin changed. The S7 pin and the S8 pin still pass in their stated scope (parameters only). The S27 row has no pin (`none`).

## 3. Claims in V2 notes about narrowing, forbid, "at once", cancel, resume, tray and idle

Verdicts: STILL TRUE, NOW WRONG (with the code cite), UNVERIFIED (not read beyond the grep line). "Fixed" means edited in a note under `docs/research/`.

| # | claim | where | verdict | code or source cite | action |
|---|---|---|---|---|---|
| 1 | "Narrowing (`don't use X`) applies at once from the words (`conv:874` writes ...)" | voice:28 | **NOW WRONG** (partly) | `conv:864-881`, `:899` | **fixed**: the sentence now gives the two card cases and the new cites |
| 2 | S27 "applies at once with no card (new)" | seam S27 | **NOW WRONG** | as row 1 | **fixed**: verdict WRONG, row rewritten (section 2) |
| 3 | Q3 "May voice narrow a mission at once with no card? Recommend: yes, narrowing only, and keep widening on a card" | voice:64; seam owner Q11 | STILL TRUE as a recommendation; the description of current behaviour around it was wrong | `conv:864-877` | owner Q11 **annotated** in the seam audit with the current behaviour. The recommendation itself is listed for the owner (section 5). |
| 4 | non-plan `pause` and `resume` written in words act at once (`conv:356-374`, `missions.pause`/`resume` at `:367`) | voice:27 | STILL TRUE; cites drifted | `conv:357`, `:368-374` | not edited (cite drift only, in a note outside the S-row scope). Listed in section 5. |
| 5 | `cancel` and resume-with-plan ask first with their own card; "now false" for those verbs (`:356-366`) | voice:52 (S7 line) | STILL TRUE; cites drifted | `conv:357`, `:363`, `:365` | not edited; listed |
| 6 | confirm verb set `stop`, `cancel`, `resume` at `:317-318`, carried-card check `:321-324`, version check `:331`, cancel `:345`, resume `:339-341`, card texts `:364-365` | voice:18-20 | STILL TRUE; cites drifted by 1 to 9 lines | `conv:318`, `:320-330`, `:332`, `:341`, `:346`, `:363-365` | not edited; listed |
| 7 | S8 cites (`:294-318`, `:3xx`) "stale; re-cite" | voice:53 | STILL TRUE (it already says re-cite) | see section 2 | not edited |
| 8 | Guard B: `confirm_by_message` (`conv:309`, verb check `:317-318`) "refuses ... when the message modality is voice" | voice:38 | STILL TRUE as a proposal; no guard in code | `conv:310-346` (no modality parameter; `conv:235` in S7 is now `:236`) | not edited. The note describes a proposed guard; listed. |
| 9 | S7 pin docstring "applied from its verb and message id alone ... now true only for non-plan verbs" | seam:122 | STILL TRUE | `conv:357-368` | not edited |
| 10 | Q-D: "ADR-0024 item 2 states zero animation frames and zero animations while idle, with no CPU number" | A0c-probe:172-174 | STILL TRUE | `docs/architecture/decisions/ADR-0024.md:13-14` | none |
| 11 | probe Q3 PASS: zero animation frames, zero running animations, zero repeating timers over 120 s idle | A0c-probe:108 | STILL TRUE (it matches ADR-0024 item 2) | `ADR-0024.md:13-14` | none |
| 12 | survey row "Idle invariant (ADR-0024 item 2) ... ADR-0024 item 2 text not read in this survey" | A0c-survey:83 | **NOW WRONG** (the text was read on 2026-12-06); the verdict UNKNOWN is still right | `ADR-0024.md:13-14` | **fixed**: the cell now gives the ADR text and says the Qt verdict waits for probe Q3 |
| 13 | survey "Idle invariant undefined in sources. ADR-0024 item 2 was not read; the tray test has no written pass line yet." | A0c-survey:126 | **NOW WRONG** (ADR defines it; probe has a pass line) | `ADR-0024.md:13-14`; `A0c-probe:108` | **fixed** |
| 14 | survey "compare to ADR-0024 item 2 text (read it first)" | A0c-survey:132 | superseded (a to-do now done) | `A0c-probe` section 5 Q-D | not edited; the probe design supersedes it |
| 15 | "Does `QSystemTrayIcon` meet the idle invariant?" open question | V2:320; A0c-survey:11 | STILL TRUE (open until the probe runs) | none; probe not run | none |
| 16 | "the idle invariant for the tray process" as an acceptance point | V2:113, :188, :190 | STILL TRUE | `ADR-0024.md:13-14` | none |
| 17 | "tray and hotkey options were not researched" (V2 section 1 item 22) | V2:87 | **NOW WRONG**: the tray is researched in the A0c survey (section 3.4, `A0c-survey:74-84`) and the hotkey in its Q4 (`A0c-survey:11`, `A0c-probe:117`) | `A0c-survey:74`, `A0c-probe:117` | listed for owner: the architecture document is not edited in this card |
| 18 | narrowing as settings-source narrowing ("if narrowing breaks the login") | V2:47, :343 | STILL TRUE, unrelated sense (login scope, not chat narrowing) | none | none |
| 19 | cancel of the producing own call (XR-8) | V2:166, :409 | STILL TRUE, unrelated to the chat cancel card | none | none |
| 20 | XR8-Q2: "May a spoken stop ... cancel a mission that is not running, at once? A confirmation card, so a voice cancel gets the same confirmation" | index:159 (grep line only) | UNVERIFIED (the recommendation was not read in full) | `conv:357-365` (the typed cancel asks with a card) | not edited |
| 21 | PV4-Q1 interruption scope (cancel of the producing call) | index:392 (grep line only) | UNVERIFIED | none | not edited |
| 22 | C12 "the code names it `stop`" (harness cancel vs stop) | index:522 (grep line only) | UNVERIFIED | none | not edited |

Claims in the other V2 notes that matched only on "idle" or "cancel" in an unrelated sense (a0b harness and TTS survey, cite sweep r66, doc audits r60 to r62, missing-seams note, row-status audit r64) were not read beyond the grep line. They are UNVERIFIED for this round.

## 4. Owner decisions index

Section 2.31 added (A0c probe design, section 5): 7 rows.
- A0C-QA (PySide6 scratch install), A0C-QB (VAD bundle and ONNX Runtime web download), A0C-QC (10 s microphone, after a button press), A0C-QE (foreground run on this machine), A0C-QF (Q5 limits), A0C-QG (Qt binding; no recommendation until the probe reports): OPEN, each with the probe's one recommendation.
- A0C-QD (idle wording for Q3): ANSWERED by ADR-0024 item 2 (`ADR-0024.md:13-14`). The PROPOSED 0.5 % CPU limit is removed in the probe; CPU is recorded only.
- Section 5 has a line for this round. No existing row changed.

## 5. Listed for the owner (not changed here)

- Q3 voice narrowing (voice:64, seam owner Q11): decide whether a model-read narrowing that blocks no work should also ask on a card, since the code asks for model-read directives (`conv:464`, `:481`, `:865`). Current code: asks on a card when a model proposes it or when it blocks work; applies at once otherwise.
- Stop and cancel destructive (voice Q2, index XR8-Q2): the typed cancel asks with a card (`conv:357-365`); the voice refusal (Guard B) is still a proposal, not code (`conv:310-346`).
- Row 38 (PySide6): status kept CONFLICT. See section 6 below.
- Cite drift in `docs/research/2026-12-v2-chat-confirm-voice-note.md` (rows 4-8 above) is not fixed in this round; the cites are listed in section 3.
- Architecture document and ADRs not edited. V2 item 22 (`V2:87`, "tray and hotkey options were not researched") is NOW WRONG (row 17). ADR-0042 section 3 (`docs/architecture/decisions/ADR-0042.md:22-27`) is cited by S27 for narrowing without a card; it was not re-read in full here, so whether it covers the blocking and model-proposed cases is UNVERIFIED. The owner should check it.

## 6. Licence register row 38 (PySide6): decision

Rule (`reg:33`): "**CONFLICT**: two statements in the sources disagree." The rule is about disagreement between sources, not about whether the use Archeus needs is allowed.

- Statement A (registry, PyPI JSON for PySide6 6.12.1): `"license_expression": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"` (`reg:93`, PRIM §9.6 #57).
- Statement B (Qt docs): "This project is available under the LGPLv3/GPLv3 and the Qt commercial license." (PRIM §9.6 #59).
- Both name LGPL-3.0, so the LGPL-3.0 option is in both. The disagreement is the GPL-2.0-only option: named by A, absent from B.

Decision: status stays CONFLICT under the rule. A note sentence was added to row 38 in `reg:93` saying both sources name LGPL-3.0 and that the disagreement is the GPL-2.0-only option. Section C13 (`reg:168-172`) already says the same and is consistent.

## 7. Deviations and denials

- Base check: `git -C D:/archeus-worktrees/archeus-int36 merge-base --is-ancestor b22905d8 HEAD` printed nothing. The worktree was then created at `b22905d8` as the brief names; the base is correct, so the card is not stale.
- Python is not on PATH; the edit scripts ran with `py -3 -I`.
- A0c-survey rows 83 and 126 were edited although the brief names only the seam audit and the index. The brief says to fix NOW WRONG claims in `docs/research/` notes, and these are NOW WRONG.
- Voice note: only the NOW WRONG sentence (row 1) was edited. Cite drift (rows 4 to 8) is listed, not fixed.
- Nothing run: no tests, no pins, no product code.
- No denied tool calls.
- No network request. No push, no stash, no kill, no file deleted.
- The brief names `D:\Archeus\.collab\runs\triage-fyq819.md` for a copy of the report. Not written: the report goes in the caller's hand-off, and this note already carries the detail.
