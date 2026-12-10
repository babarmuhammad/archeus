# V2 notes consistency audit, round 74 (card fyq1356, phase A1)

Status: research note, docs only. No product code, no test changed, no test run, no network. Edits are one line-number change and one STALE marker; no claim was reworded and no contradiction was resolved.

## 1. Base and scope

Base: `edfc3c2d` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1356`, branch `pv20-fyq1356`. HEAD checked as `edfc3c2d` before editing (not stale).

Notes in scope (15): every `docs/research/*.md` and `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` touched by `git log --name-only 0161ce69~20..edfc3c2d` that is a V2 note (`2026-12-pv2*`, `2026-12-v2-*`, `ARCHEUS_V2_ASSISTANT_LAYER.md`):

- `2026-12-pv23-state-vocabulary-adr-draft.md`
- `2026-12-pv23-state-vocabulary-design-note.md`
- `2026-12-pv24-claim-lock-board-design-note.md`
- `2026-12-pv24-pv26-placement-note.md`
- `2026-12-pv25-reports-as-data-design-note.md`
- `2026-12-pv26-evaluator-rubric-design-note.md`
- `2026-12-pv27-host-load-reader-note.md`
- `2026-12-pv27-resource-gate-adr-draft.md`
- `2026-12-pv28-code-evidence-addendum.md`
- `2026-12-pv28-mission-cards-design-note.md`
- `2026-12-pv28-task-fields-design-note.md`
- `2026-12-v2-notes-weak-cites-r73.md`
- `2026-12-v2-owner-decisions-index.md`
- `2026-12-v2-owner-paste-pack.md`
- `2026-12-v2-pv23-task-state-vocabulary.md`
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`

(The r72 scope was 10 notes; the five `v2-*` files and the ARCHEUS layer file are added here.)

Method: `tools/v2_research/cite_check.py` (not edited) run through a scratch wrapper outside the repo, with the two adjustments r72 describes:

- Bare basenames (`worker.py:N`, `entities.py:N`) resolved to the unique tracked file with that name, or, when several share it, to the one full path the same note cites (`verification/worker.py` style cites resolve only when the note gives the full path; otherwise UNRESOLVED).
- Lines counted by `\n` only, for target files and for the notes themselves. The tool's `str.splitlines()` numbering shifted note lines (e.g. claim-lock line 136 read as another line), so the note side was re-implemented with the same logic and `\n` splitting.

Since r72 (`47a7e8cc..edfc3c2d`), 669 distinct lines were added to the in-scope files. Counts for rows whose note line is one of those lines are shown separately in section 2 (matched by exact text, so an approximation).

## 2. Counts

| class | before edit (1909 rows) | after edit (1910 rows) | added since r72, before (849 rows) |
|---|---|---|---|
| total rows | 1909 | 1910 | 849 |
| OK | 462 | 463 | 293 |
| REANCHORED (dated paragraph, body cite not updated) | 0 | 0 | 0 |
| MOVED | 29 | 28 | 22 |
| GONE | 6 | 6 (all STALE or superseded records) | 3 |
| WEAK (no backticked identifier, or name negated or across a clause) | 1176 | 1177 | 445 |
| UNRESOLVED | 236 | 236 | 86 |

The after row count is one higher because the new STALE marker cites `entities.py:1181-1182` (WEAK, no signal). Checked against code by the tool: 1673 before, 1674 after (1909 or 1910 minus 236 UNRESOLVED).

Of the 29 MOVED rows before the edit: 1 re-anchored (section 3), 14 held by hand on reading (the claimed code is on the cited lines or in the cited function), 14 left as written because they are records of earlier checks or of a quoted error (section 3). Of the 6 GONE rows: 5 were already STALE from r72, 1 is new and now marked.

## 3. Re-anchored, stale, held

Re-anchored (1):

1. `2026-12-pv27-resource-gate-adr-draft.md:29`: `archeus/core/application/resources.py:673` to `:690`. `def route_wait` is at `resources.py:690` (opened); line 673 is the end of another function. The "(was :621 at 5a498a8c)" annotation is kept.

Stale (GONE, marked inline, numbers kept):

1. `2026-12-pv23-state-vocabulary-adr-draft.md:231`: `test_v2_seams_pin.py:157-161`. Marker from r72, still present.
2. `2026-12-pv24-claim-lock-board-design-note.md:136`: `consumers.py:81-88`. Marker from r72, still present.
3. `2026-12-pv24-claim-lock-board-design-note.md:161`: `lifecycle.py:94-115`. Marker from r72, still present.
4. `2026-12-pv28-mission-cards-design-note.md:128`: `Mission.tsx:348`. Marker from r72, still present.
5. `2026-12-pv28-task-fields-design-note.md:112`: `worker.py:242-247`. Marker from r72, still present.
6. `2026-12-pv23-state-vocabulary-design-note.md:79`: `entities.py:1181-1182` (the "was:" part of a reworded cite). New marker added: the lines are a `failure_class` check and `record_handoff` is not in `entities.py`; the live cite `executions.py:891-899` is unchanged.

Held by hand (MOVED flag, claim still on the cited lines; not edited):

- `pv24-claim-lock:57` `validate.py:235-237` and `:92` `attention.py:19`: r72 holds (cycle message at 237; KINDS at 19).
- `pv24-claim-lock:88` `consumers.py:83`: r72 holds (handler call at 83).
- `pv24-claim-lock:238` `engine.py:275-276` and `pv28-task-fields:168` `engine.py:275`: admit and return lines (275-276) inside `_execute` (def 257). See section 4 item 1.
- `pv25-reports-as-data:199` `verification/worker.py:236-242`: the confined-route block (`_confined_route` def 276, `_run_confined` def 301); the `V.record` cite is at `:306-309`.
- `pv26-evaluator-rubric:145` `reviewer.py:100-102`: advisory findings JSON-quoted at 100-102 (PREFIX at 27 is a neighbour name in the same sentence).
- `pv27-resource-gate:54` `executions.py:121`: `if` feeding the breaker is at 120-121 in `spawn`-filter loop.
- `pv28-mission-cards:82` `queries.py:486`: P9 `current`/`why` lines inside `get_plan` (470-499).
- `pv28-mission-cards:141` `conversation.py:271`: the `_card` helper (def 271).
- `pv28-task-fields:107` `work.py:345-349`: `authorization.check_dispatch` call and policy refusal (dispatch_task def 328).
- `v2-pv23-task-state-vocabulary:114`, `:164` `executions.py:363`: INTENT to ABANDONED (`spawn_failed`) inside `refuse` (def 346).
- `v2-pv23-task-state-vocabulary:118` `manager.py:872`: `X.request_handoff` call on the limit path (`_stop_account` def 997).

Records left as written (MOVED flag on a line that records an earlier check or a quoted error; re-anchoring would falsify the record):

- `pv23-adr-draft:139` (`manager.py:1244` in a "was:" phrase); `pv23-design:202` see section 4 item 2 (cite not re-anchored; r72 already applied its number).
- `pv27-host-load-reader:99` (`_resume` at `manager.py:908`, quoted as the ADR's wrong cite).
- `pv28-mission-cards:40` and `:141` (`conversation.py:116-131` in "was:" phrases).
- `pv28-task-fields:109` (`worker.py:243-247` in the 2026-12-10 correction).
- `v2-notes-weak-cites-r73` lines 39, 85, 87, 124, 178, 245, 311, 359. These are records of r73 checks. Current defs for the same names, if the owner wants them current: `_watch` 652 (not 682), `_reconcile_one` 1165 (not 1182-1183), `approval_card` 212 (not 116-131), `_facts` 945 (not 57), `source_kind` 690 (not 746), `route_wait` 690 (not 673), `CONTEXT_OPT_INS` 1800 (not 1685-1686).

## 4. Claims the code contradicts (listed, not edited)

1. `2026-12-pv24-claim-lock-board-design-note.md:238`: "`Engine._execute` admits and starts any READY task (`archeus/core/engine.py:275-276`)." The code (`engine.py:274-276`) loops over the tasks, starts the first READY task that `_admit` accepts and returns; one start per tick. `2026-12-pv28-task-fields-design-note.md:168` says the same ("returns after the first admitted READY task"). "any" in the claim-lock line does not match.
2. `2026-12-pv23-state-vocabulary-design-note.md:202`: "Rule reads `stop_reason` (`entities.py:1075-1088`)". Lines 1075-1088 are the `STOP_REASONS` value list. `stop_reason` is a field of the Execution class at `entities.py:1240` (`stop_reason: str = None`). The cited lines contain no rule that reads it. r72 already flagged the same pairing.
3. `2026-12-pv24-claim-lock-board-design-note.md`, dated paragraphs at lines 3 and 7 (r72 contradiction 2, still open): `boot` at `manager.py:1036`. The current definition is `archeus/core/execution/manager.py:1067`. Dated text, not edited.
4. `2026-12-pv28-task-fields-design-note.md:42` places the merge-base at `worker.py:192-210` (`:208-209`). At edfc3c2d, lines 208-209 are the mission-branch selection; the merge-base call is at 210 (`archeus/core/verification/worker.py:210-211`). Line 109 of the same note says "merge-base at `:210-211`". The two cites in one note disagree; not edited (within the checker's window, so not a MOVED flag).
5. r72 contradiction 1 (`pv28-task-fields` base source): resolved in the note text by the 2026-12-10 correction at line 109, which now names `_workspace_of` (def 194) and not `worker.py:243-247`. The residual is item 4 above.

## 5. Not checked

- The 1176 WEAK rows were not verified against the code (the tool only checks cites with a backticked identifier). Looked at by hand: 4 of the 11 "identifier present, not a definition" rows. Holds: `pv24-claim-lock:75` `work.py:328-344` (dispatch_task def at 328), `v2-owner-decisions-index:500` `authorization.py:733-770` (`decide` def at 733), `:631` `schemas.py:641` (RouteDecision schema). Read only partly, claim not compared: `pv24-claim-lock:102` `states.py:347-348` (transition tuples). Not read: `pv23-adr-draft:72` (index:246), `pv25:60`, `pv25:139`, `pv28-task-fields:45`, `r73:46` (`manager.py:1087-1088` is a compaction comment), `r73:244`, `v2-owner-decisions-index:643`.
- r72 section 5 WEAK items: `pv24-claim-lock:75` (`work.py:324` in r72) now reads `work.py:328-344`, so that one is fixed since r72. The others (`work.py:341-342`, `executions.py:345-380`, `manager.py:566-584`, `worker.py:225`, `entities.py:1110-1117`, `entities.py:1040-1088`, `entities.py:1060`) were not re-checked in this round.
- UNRESOLVED (236 rows): partial paths relative to `archeus/core/` (`application/verification.py`, `domain/entities.py`, `node/local.py`, `calls.py`, `planning/validate.py`) that the checker's root-relative rule does not resolve; bare basenames with several candidates and no full path in the same note (`worker.py`, `manager.py`-type ties); and files outside the repo (`owner-answers-r59.md`, `owner-questions-r55.md`, `review-v2-pv23-28.md`, `triage-fyq*.md`). Not counted as checked.
- Dated paragraphs and bare `:N` mentions without a path are not checked (by design of the tool).
- The cites in the "Open design gaps (Codex r65..r68)" sections were covered only where they are MOVED, GONE or among the WEAK rows read above.

## 6. Tool finding for the tool owner

`tools/v2_research/cite_check.py` reads target files and notes with `str.splitlines()`, which also breaks on form feed, vertical tab and U+2028. Editors and grep count only `\n`. For the notes this moved some rows by two lines (claim-lock:136 read as a different line). Also, partial paths relative to `archeus/core/` are UNRESOLVED; a suffix match against tracked files would resolve most of the 236. Not changed here (the card said no tool edit).

## 7. Denials

None.
