# PV-28 design note: thin end-to-end slices and the away-safe flag

Date: 2026-12-12. Base: staging `39f3dd01`. Read-only design note; no code changed.
Owner answer Q177 (2026-12-12, in session) made two acceptance lines on PV-28:
(a) every mission task is a thin end-to-end slice with its own end-to-end check, not a layer;
(b) an away-safe flag per task: nothing is dispatched unattended while an owner question on that mission is open.

Estimate before starting (hours, active): low 1.0 / likely 2.0 / high 3.5.


## Owner decisions (2026-12-12, in session)

- Q197 (Q-AQ1): away_safe defaults to false; a task runs unattended during an open question only when marked away-safe.
- Q198 (Q-AQ2): unattended means automations and the engine loop; a command the owner starts always runs.
- Q199 (Q-AQ3): the planner refuses a code task with no end-to-end check that names a path in its touches; the coordinator judges thinness when approving the plan (PV-48).

## Restated goal

Two rules for mission tasks. First, a task must cut through every layer it needs and show one behaviour from its entry point to its stored result, with a check that runs that path, so the coordinator and the owner see working output at the end of each card instead of a database layer with no feedback. Second, while the owner has an open question on a mission, Archeus must not start that mission's work on its own; a task may still run unattended only if it is explicitly marked as safe to run that way. The design must fit the existing Task fields, planner validation and dispatch guards, and it must say what code can and cannot check.

Source: the Pocock video practices (vertical slices, AFK versus attended work) recorded in `docs/research/2026-12-agent-workflow-videos.md` (MP3, MP13 rows; practice 1 of the adoption list). Build on `docs/research/2026-12-pv28-task-fields-design-note.md` (field table, §3 proposed fields), `docs/research/2026-12-pv28-mission-cards-design-note.md`, `docs/research/2026-12-pv47-pv48-design-note.md` (MissionQuestion, cards PQ-1..PQ-8, owner answers Q180-Q183) and `docs/research/2026-12-pv43-pv44-design-note.md` (RQ-1..RQ-5). Nothing below duplicates those cards; where a card depends on one, the dependency is named.

## 1. What exists (cites opened in this worktree)

- `Task` entity: `archeus/core/domain/entities.py:1107` (class), `_FROZEN` at `:1118-1120` (dispatch contract fields, digested with the plan), `_TYPED` at `:1121-1125`, fields `objective`, `expected_output`, `boundaries`, `touches` (`:1144`), `acceptance` as `{text, check}` tuples (`:1151`), `estimate` 1-5. `Task._check` at `:1162-1177` validates action classes, self-dependency, capabilities, estimate and acceptance shape.
- No `verify_command`, `review_gate`, `base_revision`, `away_safe` or end-to-end field exists on `Task` (grep of `archeus/core` for `verify_command|review_gate` returns nothing). These are the PV-28 gaps already recorded in the PV-28 row and `task-fields` note §2-§3.
- Planner validation: `archeus/core/planning/validate.py:178` `problems(tasks, ...)` returns sentences for every structural break (labels, depends_on, kind, action classes, capabilities, model tier). Acceptance is not checked as a behaviour, only as a shape. The planner's `propose_plan` raises `ValueError('the plan is not valid: ...')` on any problem (`archeus/core/application/work.py`, the `if found:` block just above `tasks = [entities.Task(...)]` at about line 177). Tasks are built from `_TASK_CONTRACT` keys only (`work.py:177-178`).
- Dispatch: `WorkService.dispatch_task` at `archeus/core/application/work.py:328`. Order: mission must be EXECUTING; plan must be the active one; `authorization.check_dispatch(...)` (defined at `archeus/core/application/authorization.py:541`); if the outcome is not `covered` it returns early with `authorization` and writes nothing more; then `router.route(...)`; then the `dispatch` transition (`_fire`). A `result == 'ask'` branch moves the task to AWAITING_APPROVAL and blocks the mission with reason "waiting for your approval to run task ..." (`work.py`, the `if result == 'ask':` block). This is an existing "hold for a human" pattern.
- READY admission: `archeus/core/engine.py:275` (`if t.state == 'READY' and self._admit(m, t)`), and `ready_tasks` at `work.py:310-326` moves PENDING to READY when dependencies are done. READY is therefore the point where an unattended loop could dispatch (the engine body was only grep-read, not opened in full: INFERRED for the exact call order).
- Unattended runs today: scheduled automations. `Automation` at `archeus/core/domain/entities.py:2197`; `fire_due` at `archeus/core/application/automations.py:242` claims a due schedule and runs it through the same guards as an event. Guards in that path: rate limit (`automations.py:338-340`, `rate_limited`) and the emergency stop (`automations.py:344`, `authorization.estop_armed()`; `automations.py:284` reports `'Core disarmed'`). `estop_armed` is at `archeus/core/application/authorization.py:123`.
- Presence: `archeus/api/presence.py:1-12` states that presence is what this Core process sees of a client's connectivity (connected, recent, absent, revoked), that it claims nothing about a person, and that nothing in `archeus/core` reads it. `archeus/cli/tui/present.py:45-46` and `:104` show "Archeus is idle" from the same transport view. In `clients/app/src/state` the only "idle" hits are UI motion and chip states (`motion.ts`, `chips.ts:123`); there is no owner-away signal anywhere.
- Owner questions on a mission: `MissionQuestion` is not in staging (grep of `archeus` for `MissionQuestion|mission_question` is empty). It is card PQ-1 in the pv47-pv48 note. Until PQ-1 lands, the only "owner must answer" state that blocks dispatch is the route approval (AWAITING_APPROVAL above).

## 2. Gap

1. No task says whether it is a thin slice or whether it has an end-to-end check. The planner accepts a layer task (for example "add table") with an acceptance line of `check: automatic` and nothing that runs the entry point.
2. No task says whether it may run while the owner is away. `Task` has no such flag; `dispatch_task` consults only policy, routing and approval.
3. No dispatch guard reads an open owner question. The only waits for a human are approval (route ask) and the emergency stop, which is global and not per mission.
4. "Owner away" cannot be known: presence is transport only and explicitly not a person (`presence.py:8-10`). So the design must not depend on presence. "Unattended" has to be defined by the path that started the dispatch, not by who is watching.

## 3. Smallest design

### 3.1 Thin-slice check (planner, deterministic part)

Add two Task fields: `e2e_check` (str) and, for kinds that change behaviour (`kind` in code-producing kinds), required non-empty. Its value is one command or test id that runs the entry point. The planner rule, in `validate.problems`:

- a code task must have a non-empty `e2e_check`;
- the `e2e_check` must name at least one path that is in the task's `touches` (so the entry point is inside the task's own scope);
- the `e2e_check` string must not be only a unit-level selector if the task declares `expected_output` as a stored row (heuristic; see limits).

What code can check: presence, the field shape, and that the named path is inside `touches`. What code cannot check: that the test really walks entry point to stored result, that the slice is thin, or that the test is not a stub. Those need review (the coordinator's card review) or a run of the check on the built code. The honest rule is "every task names its end-to-end check and the check is run before done", not "the planner proves a slice".

### 3.2 `away_safe` field

`Task.away_safe: bool = False`, added to `_FROZEN` (it belongs to the plan version, like `touches`) and `_TYPED`. Default `False` means: attended by default. The planner may set it True only in its spec; the owner or coordinator sets it at review. Old plans have no field; the default must keep their plan digest unchanged (red test in AQ-1).

### 3.3 Dispatch guard

Where: inside `WorkService.dispatch_task` (`work.py:328`), after the `check_dispatch` call and before `router.route`, in the same transaction, using the existing early-return shape (`{'task_id', 'execution_id': None, 'state': t.state, ...}`) that the `covered` check already uses. Rule:

- if the mission has an open MissionQuestion (PQ-1) and the dispatch is unattended and `task.away_safe` is False, return early with `reason: 'owner question open'`, write nothing, leave the task READY;
- attended dispatch (a command from a client actor) and `away_safe` True tasks are not blocked by this rule.

"Unattended" is defined as: the actor is an automation or the engine's READY loop, not a user command. This needs the actor to carry its kind; if it does not, that is a small addition (INFERRED: `actor` is passed through `dispatch_task` as an object; its kind field was not read).

The guard reuses the `check_dispatch` outcome pattern (`authorization.py:541`) and the emergency-stop style check (`automations.py:344`); it adds no new state machine edge, so `archeus/core/domain/states.py` is unchanged. The task stays READY, so the engine routes it again when the question is answered (the `unblock` pattern in `ready_tasks`, `work.py:310-326`, already re-routes on resume).

Automations: `fire_due` (`automations.py:242`) that would dispatch into a mission with an open question records a `held` end (same style as `rate_limited` at `automations.py:338-340`) instead of creating work. Card AQ-4.

### 3.4 What the TUI and GUI show

- Task row: a chip "away-safe" or "attended only"; and "held: owner question open" when the guard returned early. Source: the task row already carries `state`; the `reason` comes from the early-return dict.
- Mission header: the open question count (PQ-8 display). No presence indicator; the design does not use presence.

## 4. Cards (each a thin slice: entry point to stored result, with its own end-to-end check)

| # | Card | Version / size | Files touched | Red test | Depends |
|---|---|---|---|---|---|
| AQ-1 | `Task.e2e_check` and `Task.away_safe` stored and read back through the plan submit route; old plans keep their digest | V1.x / S | `archeus/core/domain/entities.py` (`Task` `:1107-1186`, `_FROZEN`, `_TYPED`), persistence migration, `archeus/api/schemas.py` (plan task schema), `archeus/api/routes.py` (plan read) | Submit a plan with `away_safe: true` through the API; read the plan back; the field round-trips. A plan stored before the change has the same digest after it | PV-28 field table (task-fields note §3) |
| AQ-2 | Planner refuses a code task with no `e2e_check`, or one whose path is outside `touches` | V1.x / S | `archeus/core/planning/validate.py:178` (`problems`), `archeus/core/application/work.py` (the `found` block) | Plan submitted with a code task lacking `e2e_check` returns the refusal sentence through the planner route and stores nothing; a valid one is stored | AQ-1 |
| AQ-3 | Dispatch holds an unattended, non-away-safe task while the mission has an open question; attended dispatch unaffected | V1.x / M | `archeus/core/application/work.py` (`dispatch_task` `:328`), `archeus/core/application/authorization.py` (reads only) | Open question on mission; unattended dispatch of a task with `away_safe` false returns early, no execution row, task stays READY; same with `away_safe` true dispatches; attended dispatch dispatches | AQ-1, PQ-1 |
| AQ-4 | Scheduled automation on a mission with an open question records `held` and creates no task run | V1.x / S | `archeus/core/application/automations.py` (`fire_due` `:242`, end style `:338-340`) | Automation due on a mission with an open question: run ends `held`, no execution row; after the answer the next due time creates the run | AQ-3 |
| AQ-5 | TUI and GUI show the away-safe chip and "held: owner question open" on the task row | V2 (client view) / S | `archeus/cli/tui/screens.py`, `archeus/cli/gui.py` (row render, as PQ-8) | Snapshot of a task row with `away_safe` false and an open question shows "held"; with the question answered the chip is gone | AQ-3, PQ-8 |

Order: AQ-1, AQ-2 (parallel after AQ-1 is merged), PQ-1 (from the pv47 note), AQ-3, AQ-4, AQ-5. AQ-1 and AQ-2 are V1.x and do not wait for PQ-1; only AQ-3 onward does.

## 5. Owner questions

Q-AQ1 (away_safe default). What is the default of `away_safe` for a new task? Answered by the owner 2026-12-12 (Q197): away_safe defaults to false, the first option.
- Recommended: `false` (attended until the planner or owner marks it safe). Safe by default; costs a few confirmations.
- `true` for read-only kinds (tests, reviews, reads), `false` for writes. Less friction; needs the planner to classify action classes correctly.
- `true` everywhere. Not recommended: it makes the question-hold rule a no-op.

Q-AQ2 (what "unattended" means). Which dispatches are held while a question is open? Answered by the owner 2026-12-12 (Q198): unattended means automations and the engine loop; a command the owner starts always runs, so the first option applies.
- Recommended: any dispatch whose actor is an automation or the engine loop (not a user command). No presence needed; matches what Core can see.
- Also hold dispatches from a client that has gone `absent` in presence. Needs a new meaning for presence, which D6 (`presence.py:8-10`) rules out for now.
- Hold everything, including user commands. Simplest, but blocks the owner from answering work he asked for.

Q-AQ3 (thin-slice check strength). How strict is the planner's `e2e_check` rule? Answered by the owner 2026-12-12 (Q199): the planner refuses a code task without an end-to-end check that names a path in its touches; the coordinator judges thinness at plan approval.
- Recommended: presence and `touches` containment in the planner (AQ-2), plus review by the coordinator that the named check reaches the stored result. Code cannot prove a slice is thin.
- Planner also requires the check to be on an allowlist of test runners or entry-point patterns. Stricter, but brittle across harnesses.
- Human review only, no planner rule. Least work, no enforcement.

## 6. Not checked

- No tests run, by instruction. Red tests above are named, not run.
- The engine body at `engine.py:275` and the `dispatch_task` call order around `work.py:345-368` were read as grep hits and the parts shown, not the whole function; the exact insertion point of the guard should be confirmed in AQ-3.
- The actor type passed to `dispatch_task` was not opened; whether it can tell an automation from a user command is INFERRED and may need a small addition.
- `archeus/cli/gui.py` and the TUI row render were not opened; AQ-5 file names are from the PQ-8 card, not from reading those files.
- The client `clients/app/src/state` search found no owner-away signal; a broader search of the client code outside `state` was not done.
- Migration details (the persistence layer, schema version) were not read.
- The Pocock video was not re-read; practice wording comes from the existing workflow-videos note (rows MP3, MP13).
