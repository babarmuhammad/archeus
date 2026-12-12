# PV-38 design note: fan-out replay and run budget

Date: 2026-12-12. Status: DESIGN (read-only, no code changed, no tests run, no commit, no network). Staging HEAD read: 4fc498d58. Row: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:521` (PV-38, class "execution, resources", V1.x, status parked, criterion "replay reruns exactly the changed suffix; a run over the cap is stopped with the numbers"). Source of the row: `docs/research/2026-12-agent-practice-scan-r1.md:27` (finding) and `:101` (replay rule, item 7) and `:102` (budget cap, item 8).

Every `file:line` below was opened at 4fc498d58 (through `git show HEAD:<path>` or `git grep HEAD`) unless marked INFERRED or NOT-PROVEN. Repo-relative paths only.

Estimate before work (given before reading): low 1.5 h / likely 2.5 h / high 4 h. Active time at the end (self-estimate, not measured): about 0.6 h.

## Owner decisions

None recorded for PV-38. `grep -n "PV-38"` on `.collab/runs/owner-answers-r60.md` and `.collab/runs/owner-answers-r59.md` returns nothing. The row's own text is the only source. The questions in section 6 are therefore open and parked (owner away).

## 0. Restated goal (own words)

Two parts in one row. (a) Replay: when a run fans out into several agent executions, a rerun after an edit should reuse the saved result of every agent before the first changed prompt, and rerun only the changed suffix. (b) Budget: a run has a token ceiling and an agent-count cap; past the cap it is stopped, and the stop shows the numbers; a large run gets a warning first. Done when a replay test shows only the changed suffix reruns, and a capped run stops with its numbers.

## 1. What exists today

Archeus has no "fan-out" unit. The nearest units are a mission's tasks (run as executions) and plan waves. Replay exists only as a read view. The budget parts are partly built.

### 1a. Replay (none for executions)

- `archeus/core/application/replay.py:1` and `:157` `def replay(conn, mission_id, *, homes=None)` is the "Replay & Recovery read": it reads durable rows and attributes settlements. It does not start or rerun anything. Its rows carry `charged` (`archeus/core/application/replay.py:197`).
- `archeus/core/application/queries.py:471` derives "the parallel waves" of one plan version from its tasks. That is a read-only grouping. No code re-dispatches a wave.
- `archeus/core/application/executions.py:755` `charged_failure` retries while charged attempts remain. A retry starts a new execution from the task's current brief. Nothing stores per-agent output keyed by prompt, so nothing can be reused (INFERRED from the grep below; NOT-PROVEN for the whole repo, see section 7).
- `archeus/core/application/executions.py:102` `charged_attempts(tx, task_id)` counts charged executions of one task.
- `archeus/core/application/executions.py:351` and `:364` show seeds and continuations, which carry a base from an earlier link. This is the closest thing to "continue from a saved point". It continues one execution chain, not a fan-out.

Grep used: `git grep -n -i "replay\|budget\|max_replans\|fan.out\|parallel\|charge" HEAD -- archeus/core/execution archeus/core/application`. Hits for "replay" in execution code are the restart tool-call replay (`archeus/core/execution/manager.py:747-770`, `_replaying`, `_replay_tools`), which re-reads a live stream after a Core restart. It is not a rerun of agent work.

### 1b. Per-mission token cap (exists, T-1101)

- `archeus/core/domain/entities.py:846` `SPEND_CAP_KEYS = ('max_tokens', 'max_cost_usd')`. `:844` lists them among `RESOURCE_PREFERENCE_KEYS`. Default None (no cap).
- `archeus/core/application/resources.py:418` `mission_spend(conn, mission_id)` sums `UsageLedger` rows of the mission's executions: tokens for every account, cost only for API-key accounts. A measure is None when nothing reported it, never 0. The sum is a lower bound (its docstring).
- `archeus/core/application/resources.py:436` `spend_over_cap(spend, mission)` returns the reason text when spend >= cap, e.g. `spend cap reached: <got> of <cap> tokens`.
- `archeus/core/execution/manager.py:128` `pause_over_cap(tx, *, actor, missions, mission_id)` pauses an EXECUTING mission through the existing `pause` edge (`:136` the check, reason stored). A cap pauses once; resume is the owner's.
- `archeus/core/execution/manager.py:1226-1232` the tick loop checks only missions with a cap key set, reading first and writing only on a crossing.

So the token ceiling exists per mission, as a pause at a boundary, after the fact. It is not per run and not per agent. It does not stop an execution mid-run by itself (the pause happens at the next tick boundary; the overshoot is not measured, NOT-PROVEN).

### 1c. Per-account concurrency and budgets (exist, not per run)

- `archeus/core/domain/entities.py:1756` `BUDGET_KEYS = ('tokens_per_day', 'cost_per_day', 'concurrency')`, a ResourcePolicy budget.
- `archeus/core/routing/router.py:403` `BUDGET_MEASURES` maps `concurrency` to no measure (a count).
- `archeus/core/application/resources.py:360` `live_counts(conn, today, now, account_id=None)` counts `running` live executions and own calls per account. `:583` says a concurrency slot is never granted twice (the refresh comment).
- `archeus/core/application/resources.py:217` validates a budget key against `R.BUDGET_MEASURES`.

So a per-account concurrency limit exists. It limits how many executions run on one account at a time. It is not a per-mission or per-run agent-count cap. No code found that caps the number of executions a mission or task creates (grep in section 7).

### 1d. Replan budget (exists, different unit)

- `archeus/core/domain/entities.py:892` `max_replans: int = 2` on Mission, validated non-negative (`:864`).
- `archeus/core/domain/guards.py:221-224` `replan_budget_exhausted(mission, f)`: `used = plan_version - 1`; exhausted when `used >= mission.max_replans`; text `'%d of %d replans used'`.
- `archeus/core/application/work.py:145-163` judges the budget first from REPLANNING; over budget the mission goes BLOCKED and no plan is recorded. `:298` `replan_budget_spent` is the writer.
- `archeus/core/application/commands.py:79` default `max_replans=2` at mission creation.

This is the only existing "run count" cap. It counts replans of a plan, not agent executions.

### 1e. Charges (exist, per attempt)

- `archeus/core/application/executions.py:51` `UNCHARGED = ('user', 'estop', 'ceiling', 'limit', 'pause_timeout', 'cancel', 'binding', 'disarmed', 'pressure', 'handoff_user', 'path_too_long', 'spawn', 'policy_missing')`. An execution ended with one of these does not spend a task attempt.
- `archeus/core/application/executions.py:102` `charged_attempts` (section 1a).
- `archeus/core/application/outcomes.py:56` and `:65` and `:216` use `charged` to decide which executions count as outcomes.
- `archeus/core/application/live.py:133` shows "(charged)" in the live summary.

Charges count attempts of one task. They are not a token or agent count for a run.

### 1f. Context budget (exists, not a run budget)

- `archeus/core/application/commands.py:57` the context package event carries `used_tokens` (`pkg.budget['used_tokens']`).
- `archeus/core/context/assemble.py:421-447` the per-level context budget (limit and used tokens of one assembled package). It bounds what goes into one prompt, not what a run spends.

### 1g. What is missing (grep result)

- No agent-count cap per mission or run. `git grep -n -i "max_agents\|agent_cap\|agent-count\|large.run\|warning" HEAD -- archeus/core` was not run as a separate search; the check was `git grep -n -i "max_concurrent\|max_running\|max_parallel\|concurren\|fan\|ceiling\|used_tokens\|budget" HEAD -- archeus/core/execution archeus/core/application`. Hits listed in 1b to 1f. None caps executions per mission or task. Recorded as NOT-PROVEN beyond this grep.
- No large-run warning. No hit for a warning on count or projected tokens (same grep).
- No per-agent result store keyed by a prompt hash. The execution row is keyed by id, not by brief (`archeus/core/domain/entities.py` Execution, not re-read in full; NOT-PROVEN that no such field exists elsewhere).

## 2. Options, with recommendation

Option A: extend the existing mission cap (recommended for the budget half).
Add an agent-count cap and a large-run warning next to `max_tokens`: a new key in `SPEND_CAP_KEYS` (or a sibling key) and a count of the mission's executions from `rows.where(conn, entities.Execution, mission_id=...)`, the same way `mission_spend` reads rows (`resources.py:418`). Warn at a count (default 25, the scan's figure), stop by the same pause path (`manager.py:128`). Cost: small, reuses `pause_over_cap` and `spend_over_cap`. Ceiling: the cap is post-hoc and per mission; a single runaway execution is only stopped at the next tick.

Option B: per-execution token ceiling with an UNCHARGED stop (for the "per-run" wording).
Stop one execution mid-run when its own ledger crosses a ceiling, ending it with stop reason `ceiling`, which is already UNCHARGED (`executions.py:51`). Cost: medium, touches the manager's live loop (`manager.py:1189-1219`, `_ceilings` / `_ceiling_of`, which already stops an ACCOUNT at its allocation). Ceiling: needs a per-execution number from the harness (INFERRED: the ledger rows are written by the harness reading; NOT-PROVEN for live counts).

Option C: replay as a new fan-out entity keyed by prompt hash (for the replay half).
Store, per task execution, the brief hash and the result. A replay walks the plan's tasks in order, reuses the stored result while the brief hash matches, and reruns from the first changed brief. Cost: medium to large. It needs a stored result per task (a new field or table: `Execution` plus a migration, which collides with PQ-3 and RQ-4 in the card index). Scope question: the unit must be a plan task, since Archeus has no other fan-out unit (Q-PV38-1).

Option D: park both halves (status quo).
Cost zero. The cap gap stays, and the existing pause is per mission only.

Recommendation: A now (small, reuses T-1101 pattern), then B only if the owner wants a per-run stop inside one execution. For C, do not start until Q-PV38-1 is answered and the migration is coordinated with PQ-3 and RQ-4. C is the only option that touches the shared Execution migration.

## 3. Thin end-to-end cards

Each card: files, one whole-path red test (through the Core command or the manager tick, with the fake harness where a run is needed), size, depends-on. Sizes S = 0.5 d, M = 1.5 d, L = 3 d (card-index convention).

- FQ-1 (S, 0.5 d) Count the mission's executions and pause over an agent-count cap.
  Files: `archeus/core/domain/entities.py` (key in `SPEND_CAP_KEYS` at `:846`, `RESOURCE_PREFERENCE_KEYS` at `:844`), `archeus/core/application/resources.py` (`mission_spend` at `:418` and `spend_over_cap` at `:436`: add the count), `archeus/core/execution/manager.py` (`pause_over_cap` `:128`, tick loop `:1226`), one new test file.
  Red test: create a mission with cap 2, start 3 executions through the FakeHarness path, tick; the mission ends PAUSED with reason `agent cap reached: 3 of 2 executions`. Red on HEAD (key rejected or no pause).
  Depends on: none. Mutation-suite rule applies (`tests/v1/unit/test_mutation_suites_parse.py`) if product code changes.

- FQ-2 (S, 0.5 d) Large-run warning at a count, read-only.
  Files: `archeus/core/application/resources.py` (threshold and warning text beside FQ-1), the mission read in `archeus/core/application/queries.py` (warning field), `archeus/api/schemas.py` (field), one test file.
  Red test: a mission with 25 executions read through the query returns `large_run: true` with the count; with 24 it returns false.
  Depends on: FQ-1.

- FQ-3 (M, 1.5 d) Per-execution token ceiling ends that execution UNCHARGED.
  Files: `archeus/core/execution/manager.py` (`_ceilings` `:1189`, `_ceiling_of` `:1201`), `archeus/core/application/executions.py` (`UNCHARGED` `:51`, stop path), one test file.
  Red test: an execution whose fake scenario emits usage above a per-run ceiling ends with stop reason `ceiling`, charged false, and the reason shows the tokens and the ceiling.
  Depends on: FQ-1 (same spend readers). Owner question Q-PV38-2 decides whether this card is wanted at all.

- FQ-4 (M, 1.5 d) Record a brief hash and a stored result on each task execution.
  Files: `archeus/core/domain/entities.py` (Execution fields), a migration, `archeus/core/execution/manager.py` (`_collect` writes the result), `archeus/core/application/executions.py` (summary write). Collides with PQ-3 and RQ-4 (same Execution fields and migration): merge into one migration or run after them.
  Red test: run a 3-task plan with the FakeHarness; each task execution row has a brief hash and a result; a changed brief changes the hash of that row only.
  Depends on: RQ-3 and PQ-3 (card index), Q-PV38-1 answered.

- FQ-5 (M, 1.5 d) Replay a plan: rerun from the first changed brief.
  Files: `archeus/core/application/work.py` (command beside the plan flow), `archeus/api/routes.py` (route), `archeus/api/schemas.py`, one test file.
  Red test: a 4-task plan run once; edit the brief of task 2; replay; the FakeHarness call count shows tasks 2 to 4 ran and task 1 did not (exact suffix, no more, no less).
  Depends on: FQ-4.

- FQ-6 (S, 0.5 d) Give the replay and cap cases to the PV-40 eval set.
  Files: `tests/v1/fixtures/` case file used by the PV-40 design (`docs/research/2026-12-pv40-eval-set-design-note.md`), one shape test.
  Red test: the case with a capped run and the case with a replay suffix both run and pass against FQ-1 and FQ-5.
  Depends on: PV-40 (parked), FQ-1, FQ-5. Optional; skip if PV-40 stays parked.

Order: FQ-1, FQ-2, then (after owner answers) FQ-3 or FQ-4, FQ-5, FQ-6.

## 4. Failure modes this design has to avoid

- Replay that reruns too little: a changed prompt with the same brief hash (for example a changed tool list or model). The brief hash must cover every input of the run, not only the prompt text (INFERRED from the scan's rule "the first changed prompt reruns").
- Replay that reruns too much: a brief hash that changes on a timestamp or an id. Test with an unchanged brief and check the call count is 0.
- Cap counts only charged work: an UNCHARGED ended execution (`executions.py:51`) should not count against an agent cap, or a harness failure would pause a healthy mission. Decide in FQ-1 (Q-PV38-3).
- Lower-bound spend: `mission_spend` is a lower bound (`resources.py:418`). A cap can be crossed late; the reason text must say the figure is a lower bound.
- Two migrations on Execution (FQ-4 against PQ-3 and RQ-4): coordinate in the card index.

## 5. What the row's criterion needs

- "Replay reruns exactly the changed suffix": FQ-5 red test with a call count (exact suffix).
- "A run over the cap is stopped with the numbers": FQ-1 red test (pause with `N of cap`). Option B (FQ-3) is needed only if "stopped" means the execution stops, not the mission.

## 6. Owner questions (with recommendations)

Parked, the owner is away. Options first, recommended one marked.

- Q-PV38-1 (blocking for FQ-4, FQ-5): what is a "fan-out" in Archeus?
  (1) A plan's tasks, run as executions in plan order (Recommended: the only unit Archeus has, `queries.py:471` waves).
  (2) Sub-agents spawned inside one harness run (Core cannot see them; needs harness-side result capture, NOT-PROVEN feasible).
  (3) Both, later. Recommendation: (1) now; (2) is a V2 question for a harness that reports sub-agent results.

- Q-PV38-2 (blocks FQ-3 only): is "per-run ceiling" per mission or per execution?
  (1) Per mission, reuse T-1101 (Recommended: already built, FQ-1 and FQ-2 only).
  (2) Per execution, stop the execution UNCHARGED (FQ-3, medium).
  (3) Both. Recommendation: (1) now; decide (2) after FQ-1 is measured on a real run.

- Q-PV38-3 (affects FQ-1): does an UNCHARGED ended execution count toward the agent cap?
  (1) No, count charged executions only (Recommended: a harness failure does not pause a healthy mission).
  (2) Yes, count every execution (simpler, stricter).

- Q-PV38-4 (sets the numbers in FQ-1 and FQ-2): agent-count warning and cap values.
  (1) Warn at 25 executions, hard pause at 100 (Recommended: 25 is the scan's figure; 100 is a guess and must be confirmed).
  (2) Warn only, no pause (no stop).
  (3) Owner's own figures.

- Q-PV38-5 (affects FQ-5): what triggers a replay?
  (1) A changed brief on an edited plan only (Recommended, matches the row).
  (2) Also a manual "rerun from task N" request from the owner.

## 7. Not checked

- The dynamic-workflows source (`https://code.claude.com/docs/en/workflows`, quoted in the scan note) was not fetched: no network by rule of this task. The replay rule and limits are taken from the scan note, marked INFERRED there.
- `archeus/core/domain/entities.py` Execution fields were not read in full; "no brief-hash field exists" is NOT-PROVEN beyond the grep in 1g.
- The dispatch path for a task (which decides when a READY task becomes an execution) was not traced end to end. Only `manager.py:222` `tick` was located. Whether a mission has a global cap on parallel executions is NOT-PROVEN.
- No test was run. The FakeHarness call-count and pause behaviour in the red tests are designed from `archeus/harnesses/fake.py` and `manager.py` reads, not executed.
- `docs/research/2026-12-v2-critical-path.md` and the other 2026-12 notes were not read for PV-38 beyond the grep (`grep -l "PV-38" docs/research/*.md` returned two notes: the videos note at `docs/research/2026-12-agent-workflow-videos.md:87` and the PV-41 note at `docs/research/2026-12-pv41-tool-output-design-note.md:31`, which says PV-38 "cited once, in the videos note; no note").
- Card conflicts: the card index `docs/research/2026-12-v1x-card-index.md` names PQ-3, RQ-3 and RQ-4 on the Execution fields and migration. It does not name PV-38 (its own honest-limit line says so). FQ ids are new and do not clash with PQ, RQ or SQ.
- The UI for the warning (mission view, PV-39) was not checked.
- The overshoot of the mission token cap (how far spend passes the cap before the pause) was not measured.
