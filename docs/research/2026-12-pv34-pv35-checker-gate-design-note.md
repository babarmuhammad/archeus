# PV-34 and PV-35 checker and completion gate: design note

Date: 2026-12-12. Status: DESIGN (read-only, no code changed, no tests run, no commit, no network). Staging HEAD read: fb55de32d. Every `file:line` below was opened at fb55de32d unless marked INFERRED or NOT-PROVEN. Repo-relative paths only.

Rows: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:517` (PV-34, V1.x, depends PV-25, parked) and `:518` (PV-35, V1.x, depends PV-26 and PV-27, parked). Source of both rows: `docs/research/2026-12-agent-practice-scan-r1.md` items 2 and 3-4 (lines 96, 97, 98), with the `/goal` evaluator (line 25) and the Anthropic long-running harness note (line 67). Owner answers: none. `grep -e "PV-34" -e "PV-35" .collab/runs/owner-answers-r60.md` returns nothing; neither does `owner-questions-r55.md`. Mentions in other research notes: `2026-12-agent-workflow-videos.md:86`, `2026-12-reel-claims-check.md:102-104` and `:221` (both say "already in Archeus in substance"), `2026-12-pv41-tool-output-design-note.md:28-29` (no note existed for either row).

Estimate before work (given before reading the code, from the row shapes): low 1 h / likely 2 h / high 3 h for this note. Active time at the end (self-estimate, not measured): about 0.5 h.

## 0. Restated goal (own words)

Two rows, one idea: a worker must not be able to make its own work look accepted.

- PV-34: the acceptance status (the verdict that says a task or mission passed, and the review that accepts a mission) can be written only by the checker, which is Core running the verification commands. A worker that edits the tests, or tries to write the status, is refused.
- PV-35: an evaluator with a turn or time bound and a rubric condition that the stored transcript or checks can prove. Task completion is gated by a hook that blocks the agent with the reason (exit 2) through the PV-27 hook path, so the agent sees why it cannot finish.

The job here is to say what already holds, to find the real gap (it is not where the row assumes), and to cut the rows into cards that do not collide with MR-4/SQQ-2, PQ-5, SQQ-4 and MR-8, which all change the same hook decision function.

## 1. What exists today (cites at fb55de32d)

### 1a. The verdict

- `archeus/core/application/verification.py:56-68` `verdict_of(checks)`: FAILED if any check failed; ERROR if any errored or if no `command` check ran; else PASSED. Pure.
- `archeus/core/application/verification.py:241-295` `record(tx, *, actor, missions, verification_id, checks, ...)`: refuses a verification that is not RUNNING (`:245`), re-derives the task or mission lineage from the rows (`:252-266`), computes the verdict (`:276`), writes it through `_fire` (`:280-285`). A task then moves by `settle_task` (`:297`): PASSED for all moves it to SUCCEEDED, FAILED retries or fails.
- Callers of `V.record` are only the verification worker: `archeus/core/verification/worker.py:308, 386, 437, 582`. No route in `archeus/api` or `archeus/cli` calls `record`, `record_review` or `accept` (grep empty, `archeus/api archeus/cli --include=*.py`). The routes module says it on purpose: `archeus/api/routes.py:32-39` ("No route accepts checks ... Deliberately absent: cancel, accept, request-changes").
- The checks are Core's, not the worker's: the commands come from the project's latest completed inspection, `archeus/core/verification/evidence.py:29-37` `commands(conn, project_id, root)`, not from the Task or the agent. They run through `evidence.run_commands` (`evidence.py:133`) in the task workspace `ws` (`archeus/core/verification/worker.py:371`).

### 1b. The acceptance (mission level)

- `archeus/core/application/commands.py:551-559` `accept`: REVIEWING -> COMPLETED, guarded by the `accepted` guard.
- `archeus/core/domain/guards.py:256-260` `accepted`: passes only if `f.review == 'ACCEPTED'`, the latest review of the plan in force. `f.review` is set at `archeus/core/application/commands.py:267` from the latest `Review` row.
- Reviews are written by `archeus/core/application/verification.py:411` `review` (a user's decision or a reviewer's) and `:574` `record_review`, and by `archeus/core/application/work.py:463` `record_review`. No route or CLI command calls them (grep above).

### 1c. The gap the row does not name

The row (PV-34) assumes the risk is an API write. The API write is already closed. The real channel is the worker's own files:

- The verification command runs in the same tree the worker edited (`worker.py:371`). If the worker edits a test file, the next run of the project's test command runs the edited test. `verdict_of` then reads PASSED, and nothing in the write path is refused.
- The policy has no test-path rule: `grep -n -i test archeus/core/policy/rules.py` returns nothing (INFERRED that no other policy file has one; not checked, see section 7).
- The only test-aware checks are advisory and always pass: `evidence.weakening(diff)` at `evidence.py:293` lists deleted tests, removed assertions and added skip markers; `evidence.weakening_check` at `evidence.py:340` says in its own docstring that it "never decides the verdict" and returns `pass`.
- The base-run comparison (`worker.py:325-362` `_with_base`, `evidence.py:171` `with_base`) is advisory too: "no verdict moves" (`evidence.py:173`).

So PV-34's real gap is: a worker can change the tests the checker runs, and nothing decides on that change. The API write path is not the gap.

### 1d. The completion path and the hook

- The hook is the only channel from a running agent to Core: `archeus/harnesses/hook.py:1-30`. Answers: allow (exit 0, JSON), deny (exit 2, reason on stderr, `answer()` at `hook.py:106-110`), halt (exit 0 with `continue: false`). `DENY_EXIT = 2` at `hook.py:75`.
- The Claude Code adapter registers only two hook events: `PreToolUse` (matcher `*`) and `PreCompact`, at `archeus/harnesses/claude_code/adapter.py:193-196`. There is no completion event (Stop, TaskCompleted or similar) in the adapter. `grep -rn "'Stop'\|TaskCompleted\|SubagentStop"` over `archeus` found only UI labels.
- `serve_hook` (`archeus/core/application/executions.py:1327`) answers, in order: halt when the execution is not STARTING or RUNNING and when a seq repeats (`:1338-1342`), halt on emergency stop and on cwd or branch mismatch (`:1349-1360`), then per action `authorization.evaluate_action` (`:1363-1376`); a DENY gives `deny` (`:1378`), an ASK gives a `halt` with "waiting for your approval" (`:1381`), a command form that needs review gives `halt` (`:1386`), else `allow` (`:1388`). There is no plan check and no completion check in it today.
- Completion today is enforced in Core, not in a hook: `settle_task` moves a task to SUCCEEDED only when every verification PASSED (`verification.py:297` onward). A task cannot finish on the agent's word. What is missing is only the in-session feedback: the agent learns of a refusal from the verification row, not from the running turn.

### 1e. Bounds that already exist (reuse, do not add new counters)

- `ERROR_ATTEMPTS = 2` in `verification.py` (around line 39; INFERRED from the sed read, the constant sits under the comment "an ERROR is retried once"): an ERROR is retried once, then the mission waits for the user.
- Failed review calls per plan version: a bound before the worker waits (`verification.py`, comment in the constants block, around line 40).
- `replan_budget_exhausted` guard (`archeus/core/domain/guards.py`, function of that name) counts replans against `mission.max_replans`.

### 1f. Neighbour designs that touch the same code

- PV-26 (the evaluator rubric, row `ARCHEUS_V2_ASSISTANT_LAYER.md:509`): its design is `docs/research/2026-12-pv26-evaluator-rubric-design-note.md` (DRAFT, owner answer PV26-Q2 accepted) and the add-on `docs/research/2026-12-pv26-rubric-design-note.md` (format, provable conditions, cards UQ-1 to UQ-8). An earlier `ls | grep pv26` missed the first because its name differs. PV-35 depends on it.
- MR-4 / SQQ-2 (`docs/research/2026-12-pv39-mr4-side-questions-note.md`, lines 68-76 and card table line 87): a new hand-back status `report_invalid` and a new condition on the `accepted` guard (`guards.py:256`). Owner decision Q-B (option 1 recommended) is open in that note.
- PQ-5 (`docs/research/2026-12-pv47-pv48-design-note.md` line 67, card index line 27): a plan gate inside `serve_hook`, before the policy judge, answering `deny` for write-class calls while the plan is not approved.
- SQQ-4 (pv39 note line 89): a side-question deny inside `serve_hook`, before the policy judge.
- MR-8 (card index line 70): the Claude task contract gate changes `hook.py` and `serve_hook` too; the card index says it is not declared.
- Hook exit-2 behaviour (`docs/research/2026-12-hook-deny-feedback.md` lines 18-21, 44, 55, 77): exit 2 with stderr reaches the model as the denial reason, per the docs the note cites. Whether a completion event exit 2 makes the agent continue is not proven; the note's own live test (line 77) is the check and no result is recorded in it.

## 2. Overlaps, and how to avoid a second gate

1. **Two gates on one decision.** `serve_hook` is already the place for PQ-5 (plan gate) and SQQ-4 (side question). If PV-34 adds a third in-function check for test paths, the order of three deny reasons becomes a hidden contract. Avoid: express the test-path rule as a policy rule that `authorization.evaluate_action` (already called at `executions.py:1363`) returns as DENY. Then `serve_hook` needs no new branch and the deny reason flows through `_reason` (`executions.py:1378`) like any other policy deny.
2. **Accept guard.** MR-4 wants a hand-back check on accept (SQQ-2 edits `guards.py:256`). PV-34 must not add a second condition there. PV-34's rule is about who writes the review, not what it contains. The only accept-side change PV-34 needs is a pin test that no non-Core actor can write a `Review` or the verdict (CQ-2), which keeps `guards.py:256` as it is.
3. **Completion gate vs settle_task.** PV-35's gate would duplicate `settle_task` (`verification.py:297`) if it re-decided the verdict. Avoid: the hook (if built) only reads the stored verdict and quotes its reason; it decides nothing (CQ-5).
4. **Completion hook vs PreToolUse.** A completion event is a new hook event in `adapter.py:193-196` and a new entry point; it must not be a branch of `serve_hook`, which is per tool call. PV-27 (the resource gate) is also a pre-execution PreToolUse-type hook (row line 510); PV-35 should reuse the hook plumbing (`hook.py` answer shape, `DENY_EXIT`) and not a second script.
5. **Bounds.** PV-35's "turn or time bound" should be the existing `ERROR_ATTEMPTS` and the replan budget (section 1e) unless the owner wants a new number (Q-CQ-d). A second bound counter would be a second source of truth.
6. **MR-8 and hook.py.** CQ-5 touches `hook.py` and `adapter.py`; MR-8 touches `hook.py`. Sequence CQ-5 after MR-8 or declare the file shared before either starts.

## 3. Options with recommendation

### PV-34 (checker-only status)

| Option | What it is | For | Against |
|---|---|---|---|
| A. Close the API path only (pin test) | Add a test that pins the absent routes and that `record`, `record_review`, `accept` are not reachable | Cheap; the API path is already closed, so this is a guard against future routes | Does not touch the real gap (worker edits tests) |
| B. Test-path write deny as a policy rule, plus A (recommended) | Policy rule: write-class actions on test paths are DENY for a worker execution while the verification is not yet recorded; A pin | Uses the existing `evaluate_action` path; one reason string; no new branch in `serve_hook` | Which paths count as tests is an owner decision (Q-CQ-a); a worker may need to add a test legitimately |
| C. Checker runs tests from the base revision | Verification copies the test tree from the base revision and runs the project's commands against it; worker test edits have no effect on the verdict | Strongest: the checker's tests cannot be edited by the worker | Larger change in `worker.py` workspace assembly; a worker's new test is then not run until merged; L size |

Recommendation: B now (CQ-1, CQ-2). C only if the owner picks it (Q-CQ-b). Ceiling of B (ponytail): it stops writes through the hook; a worker with a shell that writes the file through a path the policy does not classify is not stopped. NOT-PROVEN how the shell classes its writes; the `Bash` action classification was not read.

### PV-35 (evaluator bound and completion gate)

| Option | What it is | For | Against |
|---|---|---|---|
| A. Rubric only (recommended first) | PV-26 rubric gets a turn or time bound from the existing bounds (section 1e) and a condition that must name a stored fact (a check, a transcript row); a rubric that cannot be proven is refused when loaded (CQ-4) | Core refuses; no new hook; works with what exists | The agent learns of a refusal only from the stored row, not in the turn |
| B. Completion hook, advisory text, exit 0 (CQ-5) | A completion event in the adapter prints the stored verdict's reason and exits 0. The earlier exit-2 refusal is removed (Corrected 2026-12-12 after Codex review #1): it deadlocks, since verification starts only after the execution ends (executions.py:750, worker.py:144) | In-session feedback, which the row asks for | New hook event (not in the adapter today); whether the agent reacts to the text is NOT-PROVEN; L size; overlaps `hook.py` with MR-8 |
| C. Nothing (Core refusal and retry only) | `settle_task` already refuses completion | Zero code | The "exit 2 with feedback" part of the row is not met |

Recommendation: A now (CQ-4; PV-26's rubric note exists). B only if the owner wants in-session feedback and a live check of the event (Q-CQ-c). The row's acceptance line ("a completion without the gate's pass is blocked with its reason") is already met by `settle_task` in substance; B adds the reason to the running turn.

## 4. Thin end-to-end cards (prefix CQ)

Each card has one whole-path red test. Sizes S, M or L. Versions V1.x as the rows say. Red tests are described; they were not written or run.

| # | Card | Size | Files touched | Red test (whole path) | Depends on |
|---|---|---|---|---|---|
| CQ-1 | Policy rule: a write-class action on a test path is DENY for a worker execution while its verification is not recorded; the path set is the owner's answer (default: test paths named by the project's inspection plus `tests/**` and `test_*.py`) | M | `archeus/core/policy/` (rule file, from rules.py pattern), `tests/v1/unit/test_checker_only.py` (new) | Fake run (`archeus/harnesses/fake_agent.py` scenario) emits an Edit on `tests/test_x.py`; the hook answer is `deny` with the policy reason; an Edit on `archeus/x.py` answers `allow`; the verdict row is unchanged. Red now: no such rule | PQ-5 (same serve_hook order), Q-CQ-a |
| CQ-2 | Pin test: no route, CLI verb or hook action reaches `verification.record`, `record_review`, `accept` or the review writers except as the Core worker | S | `tests/v1/unit/test_checker_only.py` (same file as CQ-1) | Walk the route table and the CLI verb list; assert the names are absent, the same way the routes module's own "deliberately absent" list is pinned (that test was not read). Red now: no such pin for these writers (NOT-PROVEN: the existing pin may already cover them; if it does, CQ-2 passes at once and is recorded as such) | none |
| CQ-3 | Checker runs the base revision's tests (only if owner picks C) | L | `archeus/core/verification/worker.py` (workspace assembly near `:371`), `archeus/core/verification/evidence.py` | Fake task edits a test file to pass; the verdict is FAILED because the base test runs; a new test the worker added is reported, not run. Red now: the edited test decides | CQ-1 decided against it, Q-CQ-b = C |
| CQ-4 | PV-26 rubric loader refuses a condition with no stored fact reference and any evaluator without a turn or time bound (existing ERROR_ATTEMPTS or replan budget as the bound) | M | `archeus/core/verification/reviewer.py` (rubric check) or a new rubric module, `tests/v1/unit/test_rubric_gate.py` (new) | Load a rubric with a condition "the code looks clean" and no bound: refused at load and at `record`; with a fact reference and a bound: accepted. Red now: no rubric loader | PV-26 rubric note `docs/research/2026-12-pv26-rubric-design-note.md` (exists; Corrected 2026-12-12), Q-CQ-d |
| CQ-5 | Completion hook, advisory only (only if Q-CQ-c = B): on the completion event the adapter prints the stored verdict's reason into the turn and always exits 0; it never refuses exit. Reads the verdict, decides nothing. (Corrected 2026-12-12 after Codex review design-v2-notes2b #1: exit 2 while the task is not PASSED deadlocks, because verification starts only after the execution has ended: executions.py:750 (ENDED_OK to VERIFYING), worker.py:144) | L | `archeus/harnesses/claude_code/adapter.py:193-196`, `archeus/harnesses/hook.py`, `archeus/harnesses/fake_agent.py` (emit a completion event), `tests/v1/unit/test_completion_hook.py` (new) | Fake agent finishes with a FAILED verification: the completion event returns exit 0 at once and the stored reason appears in the turn; the task reaches FAILED only after the worker has run. Red now: no completion event | CQ-4, MR-8 (shared hook.py), hook-deny live check (NOT-PROVEN event behaviour), Q-CQ-e |

Order: CQ-2 and CQ-4 can start first (CQ-2 needs nothing; CQ-4 needs the PV-26 rubric note, which exists). CQ-1 after PQ-5 lands. CQ-3 and CQ-5 wait for the owner answers.

Estimate for the cards (hours, low / likely / high): CQ-1 2 / 3 / 5; CQ-2 0.5 / 1 / 1.5; CQ-3 6 / 9 / 14; CQ-4 2 / 3 / 5 (PV-26 note already written: no extra hours, Corrected 2026-12-12); CQ-5 5 / 7 / 10. Total without CQ-3 and CQ-5: 5.5 / 7 / 11.5 h.

## 5. Owner questions (parked; the owner is away; recommendation first)

- **Q-CQ-a: which paths the checker treats as tests (for CQ-1).** Options: (1) the test paths named by the project's inspection, plus `tests/**` and `test_*.py` (Recommended: matches the test command the checker already runs); (2) `tests/**` only; (3) no path rule, keep the advisory weakening check only. Recommendation: (1), because option 3 leaves the gap in section 1c open.
- **Q-CQ-b: where the checker's tests come from (for CQ-3).** Options: (1) worker's tree, with the write deny of CQ-1 (Recommended: small, and a worker can still add tests that the owner reviews); (2) base revision's tests (CQ-3, L). Recommendation: (1).
- **Q-CQ-c: in-session completion feedback (for CQ-5).** Options: (1) no completion hook: Core refusal and the stored reason only (Recommended: the row's refusal is already met by `settle_task`); (2) completion hook with exit 2 and the reason (L, needs a live check of the event first). Recommendation: (1) now; revisit after the hook-deny live check in `2026-12-hook-deny-feedback.md`.
- **Q-CQ-d: the evaluator's bound (for CQ-4).** Options: (1) reuse `ERROR_ATTEMPTS` and the replan budget, no new number (Recommended: one source of truth); (2) a new turn cap per task. Recommendation: (1).

- **Q-CQ-e: refusing agent exit on completion (only for CQ-5 if ever wanted; Corrected 2026-12-12 after Codex review #1).** Options: (1) no refusal of exit: the completion hook is advisory (text, exit 0) and `settle_task` stays the gate (Recommended: the only option that does not deadlock with the current stage order); (2) refuse exit while a verification of a frozen revision runs next to the live execution: new card, L, the verifier must run on a snapshot while the agent is alive, not on the task's VERIFYING path. Recommendation: (1).
## 6. Failure modes this design must avoid


- A second gate on accept or on `serve_hook` that duplicates the policy judge (section 2, items 1-2).
- A completion hook that re-decides the verdict from the agent's text. CQ-5 reads the stored verdict only.
- A rubric condition the checker cannot prove (for example "the code looks clean"). CQ-4 refuses it at load.
- Claiming the hook makes the agent continue after exit 2. That is not proven (section 1f); it needs the live check first.
- A completion hook that refuses exit (exit 2 while the task is not PASSED): deadlock, verification starts only after the execution ends (executions.py:750, worker.py:144). Corrected 2026-12-12 after Codex review #1.

## 7. Not checked

- No test, no run, no code change, no commit, no network. Read-only.
- Policy files other than `archeus/core/policy/rules.py` were not read; the claim "no test-path rule" is INFERRED from one grep.
- The shell (`Bash`) action classification was not read, so whether a worker's shell can write a test file past the policy is NOT-PROVEN.
- The route-table pin test (the "deliberately absent" list in `archeus/api/routes.py:32-39`) was not opened; CQ-2 may already be covered by it.
- `archeus/core/application/work.py:463` `record_review` was read only at its docstring; its callers were not traced beyond the grep.
- The completion event name and whether a completion-event exit 2 makes Claude Code continue the turn were not checked against the docs (no network). NOT-PROVEN.
- CQ-4's rubric format is designed in `docs/research/2026-12-pv26-rubric-design-note.md` (cards UQ-1 to UQ-8), not here.
- The `ERROR_ATTEMPTS` line number is INFERRED from a sed read and was not re-grepped.
- The 0.5 h active time is a self-estimate, not a measured figure.

TIME-RECORD: phase=A1 card=pv34-35-note worker=haiku kind=research est=1/2/3 active=0.5 outcome=done
