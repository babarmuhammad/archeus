# V2 notes consistency audit, round 72 (card fyq1322, phase A1)

Status: research note, docs only. No product code, no test changed, no test run, no network. Edits are line-number and marker changes only; no claim was reworded and no contradiction was resolved.

## 1. Base and scope

Base: `b07c4011` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1322`, branch `pv20-fyq1322`. HEAD checked as `b07c4011` before editing (not stale).

Notes in scope (10, in `docs/research/`): `2026-12-pv23-state-vocabulary-design-note.md`, `...-adr-draft.md`, `2026-12-pv24-claim-lock-board-design-note.md`, `2026-12-pv24-pv26-placement-note.md`, `2026-12-pv25-reports-as-data-design-note.md`, `2026-12-pv26-evaluator-rubric-design-note.md`, `2026-12-pv27-resource-gate-adr-draft.md`, `2026-12-pv28-mission-cards-design-note.md`, `2026-12-pv28-task-fields-design-note.md`, `2026-12-pv28-code-evidence-addendum.md`. Reference for PV-23 cites: `2026-12-v2-pv23-task-state-vocabulary.md` (fyq1321, not edited).

Method: `tools/v2_research/cite_check.py` (not edited) run over the notes, with two adjustments made in a scratch wrapper outside the repo:

- Bare basenames (`entities.py:N`, `worker.py:N`) resolved to the repo path the same note uses in full, or to the unique repo match.
- Line numbers counted by `\n` only, as grep and editors do. The tool's own `str.splitlines()` counts form feed and U+2028 as line breaks; in `archeus/core/domain/entities.py` that gave a drift of two lines (e.g. `STOP_REASONS` reported at 1077, grep at 1075). The tool itself was not changed; see section 6.

Each note's "was" base is the base the note states as its latest anchor: pv23 design `aea88f21`; pv23 ADR, pv24 claim-lock, pv24/pv26 placement, pv27, pv28 mission-cards and task-fields `5a498a8c`; pv25 `cc16ede6`; pv26 `982e2bfa`; pv28 code-evidence `d463035b`.

## 2. Counts

| class | before edit (840 rows) | after edit (846 rows: 840 + 6 new cites inside STALE markers) |
|---|---|---|
| total rows | 840 | 846 |
| OK | 293 | 363 |
| REANCHORED (dated paragraph, body cite not updated) | 14 | 0 |
| MOVED | 73 | 4 (see below) |
| GONE | 5 | 5 (all now marked STALE) |
| WEAK (no backticked identifier or name negated/across clause) | 446 | 465 |
| UNRESOLVED | 9 | 9 |

Raw tool alone (no bare-name resolution, splitlines numbering) on the same 10 notes: total 840, checked 223, OK 68, REANCHORED 14, MOVED 3, GONE 0, WEAK 138, UNRESOLVED 617. Most of the 617 are bare basenames the raw tool cannot path-resolve.

Cites checked against the code: 831 (840 minus 9 UNRESOLVED), of which 293 by the checker as OK, 85 re-anchored by hand, 5 stale. Of the 446 WEAK rows: not verified against the code (see section 5).

Re-anchored: 85 cites in total. 73 MOVED plus 14 REANCHORED flagged = 87 rows; 2 of them still hold by hand and were left unchanged (`validate.py:235-237` in claim-lock line 57, where `cycle = find_cycle(tasks)` at 235 and the cycle message at 237; `attention.py:19` in claim-lock line 92, where `KINDS` is still at 19). So 85 edits.

The 14 REANCHORED cites: body cites now carry the current definition line. Where the dated paragraph's number is not the current definition line, the definition line was used: `git_numstat` 1442 (dated 1439), `git_is_ancestor` 1437 (dated 1434), `run_check` 1529 (dated 1526), `run_confined_check` 1606 (dated 1603), `follow_mission` 793 (dated 787), `CARD_TYPES` 732. `STOP_REASONS` stays at 1075 as the dated paragraphs say.

Overrides made by hand after the checker output (the nearest-name match picked the wrong entity): `Approval` fields `mission_id`/`task_id`/`execution_id` at 2162/2166/2167 (not `RouteDecision` or `UsageLedger`); `Task._FROZEN` at 1112 (not `Plan` at 1015); `Task` class and `_CHOICES` (Task) at 1102 (not Plan at 1012); `Verification._check` at 1467 (not Session); the consumers handler call at 83 (quote says `deliver`); `STOP_REASONS` list at 1075-1088 where the quote says `stop_reason` (the field at 1240 is a different thing).

## 3. Stale list (GONE, marked inline, numbers kept)

1. `2026-12-pv23-state-vocabulary-adr-draft.md:231`: `test_v2_seams_pin.py:157-161` cited as `test_s18_task_machine_pins_stay_green`. [STALE at b07c4011: test_v2_seams_pin.py:157 is `test_s18_task_machine_has_paused_and_skipped_but_no_rejected`; asserts PAUSED and SKIPPED present and REJECTED absent.]
2. `2026-12-pv24-claim-lock-board-design-note.md:136`: `consumers.py:81-88` cited for a `task.state_changed` consumer. [STALE at b07c4011: archeus/infra/eventlog/consumers.py:81-88 is the deliver loop (handler call :83, effect record :88); no state_changed name in that file.]
3. `2026-12-pv24-claim-lock-board-design-note.md:161`: `lifecycle.py:94-115` cited for `dispatch_task, _admit`. [STALE at b07c4011: archeus/core/application/lifecycle.py:94 is fire (trigger check); dispatch_task is archeus/core/application/work.py:328; no _admit in the repo.]
4. `2026-12-pv28-mission-cards-design-note.md:128`: `Mission.tsx:348` cited for `test_card_fields_match_plan_editor_spec`. [STALE at b07c4011: clients/app/src/surfaces/Mission.tsx:348 is the SPEC const (task fields a plan edit carries); no test_card_fields_match_plan_editor_spec in the repo.]
5. `2026-12-pv28-task-fields-design-note.md:112`: `worker.py:242-247` cited for `verify_commands`. [STALE at b07c4011: archeus/core/verification/worker.py:243-247 is the A6 guarded-command block (cmds = [] if guarded, :244); no verify_commands in the file.]

## 4. Contradictions (listed, not resolved)

1. `2026-12-pv28-task-fields-design-note.md`: where the Verification base comes from. Line 42 places the base (merge-base with the mission branch) in `_workspace_of` at `worker.py:192-210` (`:208-209`), and line 34 cites `worker.py:194`. Line 109 says `Verification.base_revision` "is written from the base of `_workspace_of` (`worker.py:243-247`)". At b07c4011, 243-247 is the A6 guarded-command block, not the base computation.
2. `2026-12-pv24-claim-lock-board-design-note.md`: the dated paragraph at line 87 says `boot` is at `manager.py:1036`; the current definition is at `archeus/core/execution/manager.py:1067` (body cites at lines 98 and 130 now use 1067). The dated paragraph and the body disagree at b07c4011.

Cross-note field placement checked and consistent: `base_revision` (Verification, in pv28 task-fields, mission-cards and code-evidence); `holds_mission` (Verification); `STOP_REASONS` and state counts (15 values, with the conditional 16 after the resource row, pv23 design line 141 vs ADR line 72). Not a full cross-note pass.

## 5. Not checked

- 446 WEAK rows (before) were not verified against the code: the checker only looks at cites with a backticked identifier. Known stale WEAK cites, left as written: `work.py:324` (`dispatch_task`, now 328) in claim-lock lines 75 and 158 and code-evidence line 142; `work.py:341-342` (`check_dispatch`, now 345) in code-evidence lines 137, 179, 236; `executions.py:345-380` (`refuse`, now 346) in pv23 design line 116 and ADR line 52; `manager.py:566-584` and `551-563` in code-evidence lines 166 and 237; `worker.py:225` in code-evidence line 240; `entities.py:1110-1117` in code-evidence line 244; `entities.py:1040-1088` in placement line 76; `entities.py:1060` (Task.depends_on) in claim-lock line 54. Fixed one WEAK stale cite: pv23 design line 118 (STOP_REASONS now 1075-1088, to agree with line 202).
- Bare `:N` mentions without a path (e.g. `:1050`, `:87`, `(:86)`) are not checked.
- Dated paragraphs are not checked (by design of the tool) and were not edited.
- Re-anchored body cites that are ranges or class fields were accepted by name and nearest definition, not by reading each line, except the overrides in section 2.
- UNRESOLVED, 9 rows:
  - `owner-answers-r59.md:63`/`:66` (placement line 16; pv25 lines 4 x2; pv26 line 4; pv27 line 35) and `review-v2-pv23-28.md:27` (pv27 line 37): files not in the repo; not checked.
  - `agent-coordination-research.md:69` (pv26 line 181): the file is `docs/research/2026-12-agent-coordination-research.md`; line 69 is research item 11 (lane review gate). The claim was not compared.
  - `pyproject.toml:79-81` (pv27 line 60): root file lines 79-81 are the `[project.optional-dependencies]` block; the claim was not read.
  - `engine.py:80-88` (pv28 task-fields line 21): resolved to `archeus/core/engine.py`; lines 80-88 hold `_ENDED` and `_conflict` (82-88), the overlap check. Claim holds by hand.
- Two of the checker's remaining MOVED flags are false positives left as written (validate.py:235-237, attention.py:19); two are applied edits the checker still flags because its quote names a different identifier (design line 202 `stop_reason`, claim-lock line 88 `deliver`).

## 6. Tool finding for the tool owner

`tools/v2_research/cite_check.py` reads files with `str.splitlines()`, which also breaks on form feed, vertical tab and U+2028. Editors and grep count only `\n`. On `archeus/core/domain/entities.py` the checker's numbers are off by two lines before about 1075. Suggest reading bytes and splitting on `\n`. Not changed here (the brief said no tool edit).

## 7. Denials

None.
