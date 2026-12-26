# PV-26 rubric design note: format, provable conditions, and the UQ cards

> Add-on to `docs/research/2026-12-pv26-evaluator-rubric-design-note.md` (the DRAFT PV-26 design, option C recommended, PV26-Q2 accepted by the owner). This note only fixes the rubric file format, what counts as provable, and the CQ-4 loader; where they differ, the DRAFT note's accepted answers win.

Date: 2026-12-12. Status: DESIGN (read-only; no code, no tests, no commit, no network). Staging HEAD read: a58fa4ccd. Every `file:line` below was opened at a58fa4ccd unless marked INFERRED or NOT-PROVEN. Repo-relative paths only.

Estimate before work (given before reading the code, from the row shapes): low 1 h / likely 1.5 h / high 2.5 h. Active time at the end (self-estimate, not measured): about 0.5 h.

Relation to the existing note: `docs/research/2026-12-pv26-evaluator-rubric-design-note.md` (DRAFT, base 982e2bfa) already covers PV-26 in full (options A to D, recommendation C, PV26-Q1 to Q9, PV26-N1 to N4, Codex r66 gaps). This note does not repeat it. It answers the narrower question PV-35 and CQ-4 need: what a "provable condition" is in code terms, and which rubric format the loader in CQ-4 checks. Where the two notes disagree, the DRAFT note's cites are older (982e2bfa); this note's cites are at a58fa4ccd.

## 0. Restated goal

PV-26: a fixed rubric that a mission result must pass before it is accepted (row `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:509`, acceptance cell "rubric document; tests that a result failing the rubric is not accepted", prerequisite PV-25).

PV-35 (row `:518`, depends on PV-26 and PV-27): the evaluator has a turn or time bound and a condition the stored transcript or checks can prove. CQ-4 (`docs/research/2026-12-pv34-pv35-checker-gate-design-note.md`, section 4) is the loader that refuses a rubric condition Core cannot prove and an evaluator with no bound. Q-CQ-d (same note, section 5) asks whether the bound is the existing counters or a new number.

So this note must settle three things: the rubric format, what "provable" means in code, and the bound.

## 1. What exists at a58fa4ccd

### 1a. Verification checks and the verdict

- Check builders: `archeus/core/verification/evidence.py:107` `check_name` (the stored name is `redact('<kind>: <command>')`), `:112` `check_of` (exit 0 gives `pass`, non-zero `fail`, not run or not finished gives `error`; output kept as an artifact hash), `:133` `run_commands` (one unconfined run per command), `:183` `changes_check` (`changes`, a git fact: pass when the numstat is not empty).
- Advisory only: `evidence.py:340` `weakening_check` always returns `pass` and says it never decides the verdict.
- Commands come from the project, not the task: `evidence.py:29` `commands(conn, project_id, root)` returns the test and build commands of the latest COMPLETED repository inspection (`RepositoryInspection`, `archeus/core/domain/entities.py:429`). Empty when there is none.
- Verdict: `archeus/core/application/verification.py:56` `verdict_of`: FAILED if any check failed, ERROR if any errored or no `command` check ran, else PASSED. Pure.
- Stored verification: `verification.py:241` `record` writes the checks and the verdict into the `Verification` row (`checks`, `criteria`, `errors`). A stored-row assertion is therefore a read of this row.

### 1b. Criteria and what an automatic criterion runs

- Mission criteria: `archeus/core/domain/entities.py:834` `CRITERION_CHECKS = ('automatic', 'human')`; `Mission.success_criteria` `{text, check, origin}` at about `:906`.
- Automatic mission criteria do not each run their own command. `archeus/core/verification/worker.py:522` `_verify_mission` builds one battery `cmds = [('test', c) for c in tests] + [('build', c) for c in builds]` (`:543` region) and runs it for every automatic criterion that has no row at the head. So a criterion cannot be bound to one specific command today.
- Task acceptance `{text, check}` is `entities.py:1151`. `worker.py:232` indexes it; `worker.py:266` starts one verification per index. The commands are the same battery (INFERRED from the same `evidence.commands` call path at `:212`; not traced line by line).
- `verified` guard: `archeus/core/domain/guards.py:196` (every automatic criterion PASSED, no human criterion open). `states.py:106` moves VERIFYING to REVIEWING on it.

### 1c. The review step (the only evaluator today)

- `archeus/core/verification/reviewer.py:18-25` `SCHEMA` (verdict `accept | changes_requested | reject`; summary; five lists of at most 20 strings). `:27` `PREFIX`.
- Rules file, read at the base: `reviewer.py:39` `RULES_FILE = 'REVIEW.md'`, `:40` `RULES_OPT_IN = ('project', 'context', 'review_rules')`, `:47` `rules()`. `worker.py:594` checks the opt-in; `worker.py:600-601` reads the file with `node.git_file(root, m.integration_base, RULES_FILE)`, so the agent on the mission branch cannot change it for the review.
- Core's rule beyond the schema: `reviewer.py:66` `check`: an accept that lists a missing requirement is refused. This is the only Core rule on the verdict.
- Review call: `worker.py:617-618` (`schema`, `check`, `no_tools=True`).
- Review row: `archeus/core/application/verification.py:574` `record_review`; `archeus/core/domain/entities.py:1512` `Review`, lists from `:1422` `REVIEW_LISTS`.
- Accept: `archeus/core/application/commands.py:551` `accept`, guard `guards.py:256` `accepted` (reads only the latest review state). `request_changes` at `commands.py:544`; `states.py:110` REVIEWING to REPLANNING.

### 1d. Bounds that exist (the evaluator's "turn or time" bound)

- `archeus/core/calls.py:41` `DEFAULT_TIMEOUT_S = 600`; `:44` `ATTEMPTS = 2` (a call is retried once on a bad answer); `:92` `max_run_s=ATTEMPTS * self.timeout_s`. Read arithmetic: a review call may run at most 2 x 600 s = 1200 s. Not measured.
- `verification.py:41` `REVIEW_CALL_ATTEMPTS = 2`; `worker.py:183` `_review_due` stops scheduling reviews for a plan after that many failed review calls.
- `verification.py:39` `ERROR_ATTEMPTS = 2` (an ERROR verification is retried once).
- `entities.py:892` `Mission.max_replans = 2`; `guards.py:220` `replan_budget_exhausted`.
- There is no "turn" for a review step. The review is one model call with no tools. So "turn bound" maps to the call count and the call time limit above.

### 1e. Test pattern to reuse

`tests/v1/unit/test_review_rules.py` already drives the review path for REVIEW.md. The UQ cards copy its fixture shape. `tests/v1/unit/test_mutation_suites_parse.py` exists and must run when product code changes (project rule).

## 2. Rubric format options

| Option | Where it lives | Who writes it | Pro | Con |
|---|---|---|---|---|
| R1 (recommended) | `REVIEW_RUBRIC.json` at the repository root, read at the mission base with `git_file` beside `REVIEW.md` (`worker.py:600`), under the `review_rules` opt-in | a human commits it to the base; an agent cannot change it for the mission under review | Same trust path as the existing REVIEW.md; a closed list is easy to load-check; matches DRAFT PV26-Q1 (accepted r59:66) | One more file; a closed list must grow in code |
| R2 | A `rubric` field on `RepositoryInspection` (`entities.py:429`), written by the inspection worker | the inspection agent | Uses the existing command discovery | An inspection is an agent's read of the repo, so an agent writes the rubric; not reviewable as a plain file |
| R3 | A Python constant in code | a developer, with a deploy | Simplest | A project cannot tune it; not a document (DRAFT option D) |

Recommendation: R1, with the shape below. It is the DRAFT note's option C, narrowed to what CQ-4 must load.

```
{"version": 1,
 "core": [ <closed names, see 3> ],
 "model": [ {"id": "M1", "text": "<=300 chars"} ]}   # at most 20
```

Rules for the loader: unknown top-level keys refused; unknown `core` names refused; any key that sets a bound (`max_turns`, `timeout`, `attempts`, `max_run_s`, `max_replans`, anything else) refused, because bounds are fixed in code (section 4). A malformed file is "no rubric" plus a review note that says the rubric was refused (DRAFT PV26-Q1; risk 6 there: a silent fallback hides a broken rubric).

## 3. What "provable" means in code

A condition is **provable** when Core computes its truth value from a stored fact, one of three kinds that already exists:

1. **Command exit code.** A `command` check row of a verification: `check_of` (`evidence.py:112`) turns the exit code into `pass`, `fail` or `error`. Reference: the check name, which is `check_name` output (`evidence.py:107`). Fragile point: the name is `redact()`ed, so the rubric should name the command by its exact string from `evidence.commands`, not by a hand-typed label.
2. **Git fact.** `changes_check`-style numstat (`node/local.py:1442` `git_numstat`), `git_file` at a revision (`node/local.py:1455`), `git_dirty` for the tree (`worker.py:512` `_tree_check`).
3. **Stored row.** A `Verification` row's `state` and `checks` (`verification.py:241` writes them), a `Mission` criterion result, or a `Review` row's verdict (`entities.py:1512`).

A condition is **not provable** when its truth needs a model's judgement: a `model` item, "the code looks clean", "requirements are met". These are answers, not facts. Core can record the answer and quote it, but cannot prove it.

Consequence for CQ-4 (and a conflict to put to the owner, Q-UQ-a): PV26-Q2 was accepted (`.collab/runs/owner-answers-r59.md:66`): a model item marked not met blocks an accept through the extended `reviewer.check` rule. That means model items do gate the review. CQ-4 as written ("refuses a condition with no stored fact reference") would refuse every model item. The two only fit if model items gate the **accept** (a review judgement) and never the **completion** of a task (PV-35's gate). Recommendation: keep the owner's accepted PV26-Q2, and let CQ-4 refuse model items in any list that PV-35 uses as a completion gate. Those lists do not exist yet, so CQ-4 can be narrow.

Closed `core` list for V1.x (recommendation, the smallest set that is provable):

- `criteria_passed`: every automatic criterion PASSED at the head (fact kind 3; already true by `guards.py:196`, named for the reader).
- `changes_present`: the mission numstat over `integration_base..integration_head` is not empty (fact kind 2; the same rule as `evidence.changes_check` at `evidence.py:183`, at mission level). Gating for human-only missions is open (DRAFT r66-3).
- `command_passed`: a named command check of the latest verification at head is `pass` (fact kind 1). Not in the DRAFT list; this is the one new name that PV-35 needs for "the checks prove it".
- Drop from the DRAFT list: `no_failed_check` and `tree_clean`. Both repeat `criteria_passed` and the tree check, and DRAFT r66-2 says tree cleanliness is not observed for guarded missions. Keep them out until that is decided.

Not added in V1.x (ponytail): free-form file assertions ("path X exists at head"). Add one only when a real rubric needs it; the git facts above already cover file presence through numstat.

## 4. The bound (answers Q-CQ-d)

No new counter. Bounds already fixed in code (section 1d): per call `ATTEMPTS = 2` and `max_run_s = 2 x 600 s`; per plan `REVIEW_CALL_ATTEMPTS = 2`; per mission `max_replans = 2`. The rubric may not set any of them (section 2, loader rule). So "an evaluator with no bound" cannot be written in the rubric file at all. CQ-4's bound check becomes: the rubric parser refuses bound keys. That is one check, not a second source of truth.

## 5. Where the UQ cards go (cards of the PV-26 row, prefix UQ)

Each card has one whole-path red test. Sizes S, M, L. All red tests are described, not written. Hours are low / likely / high.

- **UQ-1 (M, 2 / 3 / 5 h). Load REVIEW_RUBRIC.json at the base and refuse a bad file.** Files: `archeus/core/verification/reviewer.py` (new `rubric()` beside `rules()` at `:47`), `archeus/core/verification/worker.py` (read beside `:600`), `tests/v1/unit/test_review_rubric.py` (new). Red test: a mission whose base commit has `REVIEW_RUBRIC.json` with `{"core": ["bogus"]}` gets a review note "rubric refused" and the review prompt carries no rubric item; with no file the prompt is byte-identical to today. Depends on: none (PV26-Q1 accepted).
- **UQ-2 (S, 1 / 1.5 / 2 h). Core rule `changes_present` at mission level.** Files: `archeus/core/verification/evidence.py` (reuse `changes_check` at `:183`), `archeus/core/verification/worker.py` (`_verify_mission` `:522`). Red test: a code mission whose base and head are equal gets a failed `changes_present` check and the mission does not reach ACCEPTED. Depends on: Q-UQ-b (the mission has no automatic slot when its criteria are human-only; DRAFT r66-3).
- **UQ-3 (S, 1 / 1.5 / 2 h). Core item `command_passed` reads the stored verification.** Files: `archeus/core/verification/reviewer.py` (rubric item check against the latest Verification row), `tests/v1/unit/test_review_rubric.py`. Red test: rubric `command_passed: "pytest -q"` with a stored `fail` check for that command yields a review note that the item is not met and the accept is refused by `reviewer.check`. Depends on: UQ-1.
- **UQ-4 (M, 2 / 3 / 4 h). CQ-4 loader: refuse unknown core names, bound keys, and model items in a completion list.** Files: `archeus/core/verification/reviewer.py`, `tests/v1/unit/test_rubric_gate.py` (new). Red test: a rubric with `"timeout": 9999` or `"max_turns": 50` is refused at load; a rubric with only known core names and model items loads. Depends on: UQ-1, Q-UQ-a.
- **UQ-5 (S, 0.5 / 1 / 1.5 h). Bounds are not rubric keys.** Files: `archeus/core/verification/reviewer.py`, the test file of UQ-4. Red test: the bound constants in `calls.py:44`, `verification.py:41` and `entities.py:892` are unchanged by loading any rubric (pin test). Depends on: UQ-1. Partly covered by UQ-4; keep as a pin if UQ-4 is cut.
- **UQ-6 (S, 0.5 / 1 / 1.5 h). Quote mission diff paths in the review prompt (DRAFT PV26-N3).** Files: `archeus/core/verification/reviewer.py` (`prompt` at `:73`, the diff rows at about `:115`). Red test: a diff path containing an instruction string appears JSON-quoted and cut in the prompt. Depends on: none.
- **UQ-7 (M, 2 / 3 / 5 h). End to end: a failing rubric never gets an accept.** Files: `tests/v1/unit/test_review_rubric_e2e.py` (new), using the scripted review call of `test_review_rules.py`. Red test: mission with `command_passed` on a failed command, a scripted reviewer answering `accept`: the mission does not reach COMPLETED; the verdict recorded is `changes_requested` (REPLANNING), never `reject`. Depends on: UQ-1, UQ-3.
- **UQ-8 (S, 1 / 1.5 / 2 h). Review findings stay out of the lesson input (DRAFT PV26-Q7, accepted r59:66).** Files: `archeus/core/knowledge/passes.py` (findings collected near `:347-349`, added to the prompt near `:355-356`). Red test: a review with `requirements_missing` does not create a lesson input line. Depends on: UQ-1. Check first that PV25-N2 is not already implemented (NOT-PROVEN here).

Totals: low 10 h, likely 15.5 h, high 23 h (UQ-1 to UQ-8).

Order: UQ-1 and UQ-6 first (no owner dependency). UQ-2 after Q-UQ-b. UQ-4 after Q-UQ-a. UQ-7 last, as the end-to-end proof of the row's acceptance cell.

## 6. Owner questions (parked; the owner is away; recommendation first)

- **Q-UQ-a: do model items gate a completion, or only an accept?** Answered by the owner 2026-12-02 (r59, PV26-Q2 accepted): option (1), model items gate only the accept. Options: (1) model items gate only the accept, as accepted in PV26-Q2; completion gates use only the core items (Recommended; keeps r59:66 and makes CQ-4 narrow); (2) model items are advisory everywhere, so no model item ever blocks (reverses PV26-Q2); (3) model items block completion too (PV-35 would then rest on judgement, not proof). Recommendation: (1).
- **Q-UQ-b: how does `changes_present` block a human-only code mission (DRAFT r66-3, PV26-Q8).** Options: (1) a mission-level Verification row with its own gate, independent of criterion scheduling (Recommended; the check then blocks in all missions); (2) a note only, no block; (3) defer `changes_present` until guarded-mission gating (r66-2) is decided. Recommendation: (1).
- **Q-UQ-c: is the PV26-Q3 and PV26-Q9 conflict (index R63-05) still open?** Answered by the owner 2026-12-02 (r59): PV26-Q9 accepted, so option (1) is recorded here. The index row R63-05 is not edited by this note. Owner accepted Q1-Q7 and Q9 at r59:66; the owner-decisions index still lists a conflict. Options: (1) record the accepted Q9 as the answer and close R63-05 (Recommended, after a read of the index row); (2) reopen Q9. Recommendation: (1), but only after the index row is checked (NOT-PROVEN here: the index was not read in this pass).
- **Q-UQ-d: how a rubric names a command.** Options: (1) the exact command string as `evidence.commands` returns it (Recommended; no new name, matches `check_name`); (2) a free label mapped in the rubric. Recommendation: (1).
- **Q-UQ-e (link, not new): in-session completion feedback for CQ-5 is still Q-CQ-c** in the CQ note. Not repeated here.

## 7. Failure modes this design must avoid

- A rubric that changes its own bound (section 4 keeps bounds in code).
- A model item treated as proof in a completion gate (section 3, Q-UQ-a).
- A second counter for review attempts (section 4 reuses three existing ones).
- A rubric read from the mission head or the workspace (the agent would write its own rules; `worker.py:600` reads at the base).
- A silent fallback on a bad rubric file (UQ-1 writes a note).

## 8. Not checked

- No test run, no code change, no commit, no network. Read-only.
- The DRAFT PV-26 note's cites are at 982e2bfa; this note re-read the cited lines at a58fa4ccd, but only the ones listed in section 1. Other DRAFT cites were not re-checked.
- The owner-decisions index was not read in this pass, so Q-UQ-c's conflict status is NOT-PROVEN.
- The line-by-line trace of the task acceptance path (`worker.py:214-266`) was not done; the "same battery" claim for task criteria is INFERRED.
- Whether PV25-N2 (lesson exclusion) is already implemented was not checked (UQ-8 first step).
- The 1200 s review call time limit is read arithmetic from `calls.py:41` and `:92`; it was not measured against a real call.
- Whether the owner's accepted PV26-Q2 (model items block accept) is actually implemented in `reviewer.check` at a58fa4ccd was not traced beyond the current rule at `reviewer.py:66`, which covers only `requirements_missing`, not item ids.
- The `test_mutation_suites_parse.py` anchors were not read; UQ cards that touch product code must run it.
- Hours are estimates, not measurements.

TIME-RECORD: phase=A1 card=pv26-note worker=haiku kind=research est=1/1.5/2.5 active=0.5 outcome=done
