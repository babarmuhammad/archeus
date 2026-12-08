# V2 notes consistency audit, round 70 (card fyq1149, phase A0)

Status: research note, docs only. No product code, no tests, no network, no heavy run. The architecture document (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`) and the ADRs were read and not edited. Nothing here authorises a build or decides a question.

## 1. Base and cites checked

Base: `0fc2cfc5` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1149`, branch `pv20-fyq1149`. Base checked as ancestor of HEAD before editing.

Other live cards' changes (`git diff --name-only 0fc2cfc5...HEAD` in their worktrees): fyq1144 changes `claude_sessions/failover.py` and `archeus/core/application/conversation.py`; fyq1150 changes `claude_sessions/gateway.py`; fyq1122, fyq1141, fyq1148 change code files only. No card changed any `docs/` file, so no docs edit was blocked.

| note or item | cites checked | result |
|---|---|---|
| owner questions Q58, Q60, Q64, Q65 (`.collab/runs/owner-questions-r55.md`) | 13 code and doc cites | all hold on 0fc2cfc5, with the notes below (Q58 range is not empty; see section 2) |
| PV-9 note (`docs/research/2026-12-pv9-truncation-sites-note.md`) | 14 code cites at random (`memory.py:2020-2022`, `:1946`, `:1916`; `claude_md.py:476`; `loops.py:71`; `review.py:25`; `brief.py:279-281`; `reviewer.py:58-60`; `assemble.py:247`; `worklog.py:26`; `recall.py:538`; `lessons.py:23-24`; `evidence.py:359-362`; `passes.py:81`) | 14 of 14 hold. Also: the "45 kept sites" count is right (5 + 4 + 6 + 21 + 4 + 5). Two V2 doc cites WRONG: `:486` (should be `:492`), `:378-381` (should be `:385-388`). |
| PV-12 evidence note (`docs/research/2026-12-pv12-own-call-retry-evidence-note.md`) | 10 cites at random (`failover.py:407`, `:412-413`, `:422-435`; `gateway.py:577`, `:587-589`, `:646-652`; `llmcall.py:138`; `calls.py:44`, `:141-161`; `omniroute.py:560`; `proxy_base.py:238-243`) | 10 of 10 hold. Path 1 and 2 cites for Q64 and Q65 also hold. |
| PV-24 re-anchor paragraph (fyq1139, base 34f2826c) | 13 cites at random | 8 hold on 0fc2cfc5. 5 stale: all in `archeus/core/domain/entities.py`, moved by `ea1402bf` (after 34f2826c). |
| PV-27 re-anchor paragraph (fyq1139, base 34f2826c) | 13 cites at random | 10 hold. 3 stale: all in `entities.py` (`:1072` is now `EFFORTS`, `STOP_REASONS` at `:1075`; `:1195` is `_MIN1`, the stop_reason choices at `:1196-1198`; `:179` is a `continue`, the `_CHOICES` check at `:182`). |
| PV-6 re-anchor paragraph (fyq1139, base 34f2826c) | 12 cites at random | 10 hold. 2 stale: `entities.py:1066` is `TASK_KINDS` (`CAPABILITIES` at `:1069`); the unknown-capability refusal is at `:1163` (not `:1160-1162`, which are the unknown-action-class and self-dependency refusals). |

Stale re-anchor cites are base drift, not a wrong re-anchor: each was true on 34f2826c. The three notes now carry a dated check paragraph saying so (section 5).

## 2. Owner questions: triage

| question | on V2? | cites on 0fc2cfc5 | finding |
|---|---|---|---|
| Q58 (PV-27 open question 6) | yes (PV-27 row, `ARCHEUS_V2_ASSISTANT_LAYER.md:510`) | `pressure.py:115-120` lands on the tail of `progressed()`'s docstring ("Unmeasurable is no progress (guards fail closed)"), not on a resource-gate rule. `commands.py:239` and `executions.py:869` hold. `ResourcePolicy` is in `archeus/api/schemas.py:641`, not in `pressure.py`. | The question's premise "the rule is gone" holds for the resource gate, but the cited range still holds a fail-closed sentence about a different rule. Recommendation's pointer to `commands.py:239` is valid. |
| Q60 (PV-9 thresholds) | yes (PV-9 row `:492`; XR-5 `:385`) | `recall.py:309` (`if used + cost > budget_tokens:`), `recall.py:553` (was :538 at d3c3aaac), `config.py:181` hold. The file is `claude_sessions/recall.py`. | none beyond the V2 cites in the note (section 5) |
| Q64 (failover silent close) | yes (PV-12 row `:495`) | `failover.py:414-416` (the `TimeoutError` branch), `:412-413`, `gateway.py:646-652` hold. | `failover.py` is changed on fyq1144 and `gateway.py` on fyq1150: the cites may move after those merge. |
| Q65 (failover retry after header timeout) | yes (PV-12 row `:495`) | `failover.py:47` (`_FIRST_BYTE_TIMEOUT = 45`), `:336-366` (`_open`), `:480` (`_failover`) hold. | as Q64 |

No question skipped as non-V2. Q59 and Q61 to Q63 are in the same notes file but are not in this card's brief: not triaged here.

Index rows added: section 2.37 (Q58), 2.38 (Q60), 2.39 (Q64), 2.40 (Q65), all OPEN, each with the question's own recommendation. No existing row changed status.

## 3. Note claims against plan rows (`ARCHEUS_V2_ASSISTANT_LAYER.md`)

**C1. PV-12: note finds the rule broken in shipped streaming paths; plan says parked and answered.** Plan row `:495`: "parked (deferrable indefinitely) (answered: Q1 to Q7 accepted, stays parked, r59:61)". Plan dependency line `:634`: "PV-12 (only if own calls stream)". The note: own calls do stream (`failover.py:407` `read1`, the relay loop; `gateway.py:640` SSE loop), and it marks two BREAKS: `failover.py:414-416` (client gets a truncated reply with no error event) and `gateway.py:391-428` (a clean EOF before `[DONE]` finishes as a normal reply). The note's gateway item says "recommend a code card, not a question", while the plan says parked. The plan's own condition in `:634` is met. Owner decision needed: whether PV-12 stays parked after these BREAKS. Not decided here; Q64 and Q65 are the questions raised.

**C2. PV-27: row says "questions accepted"; open question 6 is under a new OPEN question.** Plan row `:510`: "questions accepted". Q58 asks to re-cite open question 6 and drop its reason. A question accepted before its cited rule was checked is not settled for that citation. Owner to confirm. Not a contradiction of a phase or dependency.

**C3. PV-9: no contradiction.** Plan row `:492` ("after P21", parked), `:388` ("safe to stay open indefinitely, unless truncation is measured") and `:86` ("measure first") match the note's Q60 framing (measure before any summary). The index row V2-XR5 ("Leave open", "PV-9 only, after P21") matches too.

**C4. PV-6: plan row `:489` blocked-decision on XR-6 "this doc line 390"; V2 XR-6 heading is at about `:390`.** Consistent. The re-anchor paragraph says nothing about status.

**C5. PV-24: plan row `:507` parked, dependency PV-23, "design note first".** The re-anchor paragraph says nothing about status. Consistent.

## 4. Consistency of the V2 cites in the three notes

| note | cite in note | actual on 0fc2cfc5 | verdict |
|---|---|---|---|
| PV-9 | `ARCHEUS_V2_ASSISTANT_LAYER.md:486` (PV-9 row, Scope) | PV-9 row is `:492`; `:486` is row 21 (OpenViking) | WRONG, corrected |
| PV-9 | `ARCHEUS_V2_ASSISTANT_LAYER.md:378-381` (XR-5, section 4) | XR-5 entry `:385-388`; `:378-381` is the A1 microphone text | WRONG, corrected |
| PV-9 | `docs/research/2026-12-v2-owner-decisions-index.md` "has no PV-9 row; names PV-9 only in the XR-5 row (line 40)" | line 40 is the V2-XR5 row; no PV-9 row | holds |

## 5. What was edited

- `docs/research/2026-12-v2-owner-decisions-index.md`: sections 2.37 to 2.40 (Q58, Q60, Q64, Q65) added before section 3, all OPEN; a "Changed in pv20-fyq1149" paragraph added at the end. No existing row changed.
- `docs/research/2026-12-pv9-truncation-sites-note.md`: dated correction paragraph under the title (old text kept): the two V2 cites above.
- `docs/research/2026-12-pv24-claim-lock-board-design-note.md`: dated check paragraph under the title (old text kept): the five stale `entities.py` cites with their `0fc2cfc5` lines.
- `docs/research/2026-12-pv27-resource-gate-adr-draft.md`: dated check paragraph under the title (old text kept): the three stale `entities.py` cites.
- `docs/research/2026-12-pv6-desktop-control-adr-draft.md`: dated check paragraph under the title (old text kept): the two stale `entities.py` cites.
- This note.

Not edited: the PV-12 note (its findings are right; the conflict in C1 is for the owner), the architecture document, any ADR, any code or test.

## 6. What was not read

- Each re-anchor paragraph was checked by sampling (12 to 13 cites per note), not in full. The rest of each re-anchor list is UNVERIFIED on 0fc2cfc5.
- PV-9 note, sections 2.1 to 2.7: 14 of about 45 sites checked by cite; the rest were read as written, not re-cited.
- PV-12 note, row 6 and row 7 beyond the cites above: read, not re-cited beyond the listed lines.
- The `.collab/` files other than the question text in `owner-questions-r55.md` (lines 1177 to 1210) were not read.
- `docs/research/2026-12-pv27-resource-gate-adr-draft.md` open question 6 text was not re-read in full; Q58 is taken as the question states it.

## 7. Deviations and denials

- No tests run (docs only). No pins touched.
- Q59 and Q61 to Q63 were not added: not in this card's brief.
- No denied tool calls. No network request. No push, no stash, no kill, no file deleted.
- Edits to `docs/research/` notes are limited to dated paragraphs under each note title, as the brief allows; no old text was removed.
