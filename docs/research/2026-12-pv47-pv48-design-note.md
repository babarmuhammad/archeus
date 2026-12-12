# PV-47 and PV-48 design note: mission intake interview and worker plan approval

Date: 2026-12-12. Status: DESIGN (read-only, no code changed). Rows: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` PV-47 (line 530) and PV-48 (line 531). Owner answers: `.collab/runs/owner-answers-r60.md` Q173 (line 103) and Q174 (line 104).

Restated goal: two owner-approved V1.x rows. PV-47 makes the assistant interview the owner before any plan exists, one question at a time, each with a recommended answer, and keeps that Q&A as a Core record of the mission; a plan cannot be settled while an intake question is open. PV-48 makes a worker's first edit wait until the coordinator approves that worker's plan against its card; a plan that changes the card's scope goes to the owner as a question instead of being approved by the coordinator.

Estimate before work: low 3 h / likely 5 h / high 8 h (reading and writing this note). Active time recorded at the end.

Sources: every `file:line` below was opened in the staging tree at commit 194112f9 (commit state of that tree, not re-verified against `main`). Items marked INFERRED were not opened in full.


## Owner decisions (2026-12-12, in session)

- Q180 (Q-PV47-a): a new MissionQuestion record (open, answered, superseded), one per question.
- Q181 (Q-PV47-b): every open intake question blocks settling the plan.
- Q182 (Q-PV48-a): the gated first edit is every write-class action, Bash writes included; reads and read-only tests stay free.
- Q183 (Q-PV48-b and c): the coordinator checks the planned paths against Task.touches and reads the stated goal against the card; the worker sends its plan with `archeus plan submit`.

## 1. What exists today

### PV-47 (intake interview)

- Mission states: `archeus/core/domain/states.py:80-91` run UNDERSTANDING, CONTEXT_GATHERING, REASONING, PLANNING, then APPROVAL_REQUIRED or APPROVED (PINNED). There is no intake state. Edges: `PLANNING -> APPROVAL_REQUIRED` on `plan_needs_approval` (states.py:86), `PLANNING -> APPROVED` on `plan_auto_approved` (states.py:87), `APPROVAL_REQUIRED -> APPROVED` on `approve` (states.py:89).
- Mission entity: `archeus/core/domain/entities.py:855`. It has `planning_blocked: dict` and `decided_plan_version: int` in `_TYPED` (PINNED, lines 855-875). Nothing holds owner questions.
- Plan entity: `archeus/core/domain/entities.py:1004`. It is an immutable PlanVersion (docstring 1004-1007). It has `questions: tuple = ()` at entities.py:1041, described as "the planner's ... non-blocking questions" (PINNED). These are planner notes, not owner Q&A, and they are frozen per plan version, so an answer cannot be stored on them without a new plan.
- Planner hold path: `archeus/core/application/planning.py:73` class `Planning`, with `apply` (80), `hold` (94), `deny` (114). `hold` is the existing way to park a planning round (PINNED for the signatures; the body of `hold` was not opened, INFERRED that it parks the mission in a blocked state).
- Event log: `archeus/core/application/work.py:114` `_event(tx, type_, subject, actor, mission, payload)` (PINNED). Every state change already writes an event, so a Q&A can be made auditable through it.
- Plan settle guard: `archeus/core/domain/guards.py:274` `approve_mission` needs an APPROVED approval of the plan in force (PINNED, lines 274-283). Nothing checks intake questions.
- Owner answers arrive as a user turn: `archeus/api/routes.py:889` mentions "A user turn. One carrying the displayed approval card's `decision`" (PINNED docstring). Answer routing for intake questions is INFERRED to follow the same route.
- Surfaces: `archeus/cli/tui/screens.py`, `archeus/cli/tui/app.py`, `archeus/cli/gui.py` reference approvals (PINNED by grep only; contents not opened).

### PV-48 (worker plan approval)

- Dispatch gate: `archeus/core/application/work.py:328` `dispatch_task` requires mission state EXECUTING and that the task belongs to the active plan (PINNED, lines 328-343). It has no notion of a worker plan.
- Execution entity: `archeus/core/domain/entities.py:1193`, with `_REFS` for task, mission, plan, account and session (PINNED, 1193-1200). No plan field and no plan state.
- Task entity: `archeus/core/domain/entities.py:1107`. `touches` is in `_FROZEN` (PINNED, 1113-1125), so the declared paths of a card are fixed per plan version. `acceptance`, `objective` and `boundaries` are frozen too. This is the card the coordinator must check a worker plan against.
- Approval entity: `archeus/core/domain/entities.py:2146`. Its docstring says it is "A decision a user device makes about one exact identity" (PINNED). `decision` takes approve, reject or request_changes (2146-2170).
- Approval guard: `archeus/core/domain/guards.py:306` `approve(approval, f)` returns False unless `f.actor_kind == 'user_device'` with the approve scope (PINNED, 306-313). A coordinator principal can never pass it.
- Hook: `archeus/harnesses/hook.py:1-28` (PINNED header): the hook asks Core, Core answers allow, deny or halt; deny is exit 2 with the reason on stderr (`DENY_EXIT = 2`, line 75). `decision()` at line 86.
- Core side of the hook: `archeus/core/application/executions.py:1339` `serve_hook(tx, *, actor, policy, execution_id, seq, request, canon, cwd_ok, branch_ok, disarmed, command_eligibility=None)` (PINNED). It halts unless the execution is STARTING or RUNNING (1351-1352), checks the token, then judges the canonical actions. It has no plan check. The verdict is a `(decision, reason)` pair.
- Policy judge: `archeus/core/application/authorization.py:162` `judge(policy, action, ctx)` (PINNED). It judges by action class, not by any worker plan.
- Manager: `archeus/core/execution/manager.py:920-969` `_hooks` reads pending requests, calls `X.serve_hook` inside `_do` (around 955-960), responds with `out['decision']`, and calls `_close_denied` on deny or halt (968-969). An exception in judging becomes a halt, so the path fails closed (PINNED).
- Plan-version edit path: `archeus/api/routes.py:156-157` is a person's edit of the plan awaiting approval (PINNED docstring). It is per mission plan, not per worker.

### Gap

- PV-47: no record of owner intake Q&A; no gate that stops a plan settling while a question is open; no way to park a question per mission.
- PV-48: no worker plan record on an execution; the hook decides a write from the policy class alone, so the first edit is allowed as soon as the execution runs; the coordinator has no approve/refuse action for a worker; a scope change has no path to the owner.

## 2. Smallest design that fits the boundaries

Principle: reuse the hook deny path and the event log; do not reuse `Approval` for coordinator decisions (its invariant is user-device-only, entities.py:2146 and guards.py:306).

### PV-47

- New entity `MissionQuestion` (`_ID = 'mission_question'`, `_REFS = {'mission_id': 'mission'}`), one row per question: `mission_id`, `seq` (order, one at a time), `text`, `recommended` (text), `options` (short list), `answer` (None until answered), `state` in open, answered, superseded, `kind` in intake, scope. Registered like the other entities (persistence registration and a migration, as in MR-1). Rationale: a Plan is immutable per version (entities.py:1004-1007), so a Plan field would not survive a replan; a Mission field would not keep history.
- Write path: `work.py` gets `ask_question` and `answer_question` (both emit `_event`, work.py:114). Answers come through the existing user-turn route (routes.py:889 pattern, INFERRED).
- Gate: a guard in `guards.py` (same shape as `approve_mission`, guards.py:274) returns False while any `mission_question` for the mission is `open` with kind intake. It is checked on the planning triggers `plan_needs_approval` and `plan_auto_approved` (states.py:86-87). The facts gatherer for those triggers was not opened (INFERRED: it lives next to the guards).
- Loop: the planner asks one question through `Planning.hold` (planning.py:94), then resumes when the answer arrives. Each question carries its recommended answer.
- No new mission state. Intake is an open-question count, not a state, so the state machine (states.py) is unchanged.

### PV-48

- Fields on `Execution` (entities.py:1193): `plan_state` in none, proposed, approved, refused (default none), `plan_digest` (sha256 of the plan text), `plan_text` (max 10 000 chars, like `summary` at entities.py:1010 `_MAX_LEN`). Not an `Approval`.
- Write path in `work.py` next to `dispatch_task` (328): `submit_worker_plan` (worker, sets proposed, only while the execution is STARTING or RUNNING), `review_worker_plan` (coordinator principal: approve sets approved; refuse sets refused with a reason). The coordinator check compares the plan's declared paths with `Task.touches` (entities.py:1107-1125, frozen) and its stated goal with the card's objective (PV-44 restatement is a dependency).
- Scope change: if a declared path is outside `Task.touches`, or the plan changes `acceptance`, `review_worker_plan` writes an intake-kind `mission_question` (kind scope) instead of approving (PV-47 record, reused). The execution stays refused until the owner answers.
- Gate: in `serve_hook` (executions.py:1339), before the policy judge, a call whose canonical actions include a write class is answered `deny` with reason "worker plan not approved" while `plan_state != 'approved'`. This reuses `_hook_answer` (already used for every decision in that function, executions.py:1339-1401) and the existing deny path (manager.py:968-969, hook.py exit 2). Read-only calls are not blocked, so the worker can read its card and submit the plan.
- The plan reaches Core through a small command the worker runs, `archeus plan submit` (new CLI verb in `archeus/cli/main.py`, INFERRED to be a Bash call the hook already allows as a non-write class). Alternative: parse the worker's first message; rejected because the harness output is not a contract (manager `_collect`, manager.py:1015, not opened in full). Corrected 2026-12-12 after Codex review design-v2-notes2b #3: the claim that the hook already allows this call is wrong. `archeus` is not in the command allowlist (`archeus/core/execution/command_allowlist.py`, ROWS hold no archeus row), so the call becomes an unclassified exec (`canonical.py:411`), judged as the task's strictest class plus exec (`policy/engine.py:139-145`); it asks or denies. Card PQ-7a adds the allowlisted, token-checked submit.

### State transitions

- Execution: none -> proposed (submit) -> approved (coordinator) | refused (coordinator). refused -> proposed (worker resubmits). Edits allowed only in approved.
- mission_question: open -> answered (owner) -> superseded (never reused).
- Mission state machine: unchanged.

### What the GUI and TUI show

- V1.x (read-only): the task row shows `plan_state`; a refused plan shows its reason and the open scope question; the intake list shows open questions with the recommended answer first. Surfaces: `archeus/cli/tui/screens.py`, `archeus/cli/tui/app.py`, `archeus/cli/gui.py` (INFERRED where they render tasks).
- V2 (Q173): the conversational intake UI. Not in V1.x.

## 3. Proposed cards

Versions are V1.x (both rows). Each card is a thin end-to-end slice and carries one check that runs the whole path.

| # | Card | Version/size | Files touched | Red test | Depends |
|---|---|---|---|---|---|
| PQ-1 | MissionQuestion record: entity, persistence, ask and answer through work.py, read route | V1.x / M | `core/domain/entities.py`, persistence registration and migration, `core/application/work.py`, `api/routes.py`, `api/schemas.py` | Ask a question on a mission, read it back by route; answer it; event row written; before the answer it reads `open` | none |
| PQ-2 | Intake loop and settle gate: planner asks one question, plan settle refused while one is open | V1.x / M | `core/domain/guards.py`, `core/application/planning.py`, `core/domain/states.py` (trigger facts only) | Mission with an open intake question: `plan_needs_approval` refused; after answer, allowed | PQ-1 |
| PQ-3 | Execution plan fields and worker submit | V1.x / S | `core/domain/entities.py` (Execution), persistence and migration, `core/application/work.py` | Default `plan_state` is none; submit in RUNNING sets proposed with digest; submit in FINISHED refused | none |
| PQ-4 | Coordinator review: approve or refuse a worker plan against its card | V1.x / M | `core/application/work.py`, `core/domain/guards.py` (coordinator actor for worker_plan) | Plan inside `touches` approved; plan outside refused with reason; digest mismatch refused | PQ-3, PV-44 (RS-2 brief line) |
| PQ-5 | Hook gate: first write denied until plan approved | V1.x / S | `core/application/executions.py` (`serve_hook`), tests for the hook | Hook request Edit before approval answered `deny`; Read allowed; after approval Edit allowed; deny path closes the request (manager.py:968-969) | PQ-4 |
| PQ-6 | Scope change raises owner question | V1.x / S | `core/application/work.py` (review), `core/application/executions.py` | Plan touching a path outside `Task.touches` produces an open scope question and stays refused; owner answer re-opens review | PQ-1, PQ-4 |
| PQ-7a | Allowlisted `archeus plan submit` and `archeus question ask` (SQQ-7) with an execution-authenticated submission: the hook admits exactly these two verbs, each with its own narrow argv (plan submit: verb plus one file path inside the workdir, size cap), when the execution's token is valid; any other archeus call stays unclassified and is judged as exec. Covers the SQQ-7 question verb too (Corrected 2026-12-12 after Codex review design-v2-index12 #3) | V1.x / S | archeus/core/execution/command_allowlist.py (new row beside A01-A09), archeus/core/execution/canonical.py (archeus verb class), archeus/core/application/executions.py (`serve_hook`, token path), tests | worker with a valid token runs `archeus plan submit <file>` before any approval: answered allow with no approval card, plan proposed; the same call with no token: not allowed; `archeus plan submit --other`: unclassified, asks (Corrected 2026-12-12, Codex #3) | PQ-3, PQ-5 |
| PQ-7 | Brief line and `archeus plan submit` verb: worker round trip | V1.x / S | brief template, `archeus/cli/main.py`, `archeus/cli/_api.py` | Built brief tells the worker to submit; whole path: dispatch, submit, approve, edit allowed, verified by one run | PQ-5, PV-44, PQ-7a |
| PQ-8 | Read-only display of intake Q&A and plan_state | V1.x / S | `archeus/cli/tui/screens.py`, `archeus/cli/tui/app.py`, `archeus/cli/gui.py` | Task row shows plan_state; intake question shown with recommendation (snapshot of the rendered row) | PQ-1, PQ-3 |

Order: PQ-1, PQ-3 (parallel), PQ-2, PQ-4, PQ-5, PQ-6, PQ-7a, PQ-7, PQ-8. The V2 conversational UI for Q173 is not a card here.

## 4. Owner questions (with recommendations)

- **Q-PV47-a (storage):** Answered by the owner 2026-12-12 (Q180): a new MissionQuestion record (open, answered, superseded), one per question. where intake Q&A lives.
  1. New `MissionQuestion` entity (Recommended): history survives replans; one row per question.
  2. A list field on Mission: one row, but no per-question state.
  3. Events only: no query by state; the gate would scan the log.
- **Q-PV47-b (what blocks settle):** Answered by the owner 2026-12-12 (Q181): every open intake question blocks settling the plan. which open questions stop a plan.
  1. Every open intake question blocks settle (Recommended): simplest and matches "cannot be marked settled while open".
  2. Only questions the planner flags as blocking: less interview, a flag to maintain.
  3. Advisory only: fails the PV-47 check; not recommended.
- **Q-PV48-a (write class for the gate):** Answered by the owner 2026-12-12 (Q182): every write-class action, Bash writes included, is refused until the plan is approved; reads stay free. which calls count as the first edit.
  1. Every write-class action, including Bash that writes (Recommended): matches the policy classes the hook already judges.
  2. Only Edit and Write tools: Bash writes slip through.
  3. Every call except Read: blocks test runs before approval, too strict.
- **Q-PV48-b (who judges the plan):** Answered by the owner 2026-12-12 (Q174, Q183): the coordinator approves the plan against the card before the first edit, and checks planned paths against Task.touches plus a read of the goal. what the coordinator checks.
  1. Deterministic check of declared paths against `Task.touches`, plus a coordinator read of the stated goal (Recommended): repeatable; the goal read is judgement.
  2. Deterministic only: fast, misses goal drift.
  3. Model judgement only: not repeatable; not recommended.
- **Q-PV48-c (how the plan arrives):** Answered by the owner 2026-12-12 (Q183): the worker sends the plan with `archeus plan submit`. a submit verb or parsing the worker's output.
  1. `archeus plan submit` verb (Recommended): explicit contract, allowed by the hook as a non-write call.
  2. Parse the first assistant message: no contract, fragile.

- **Q-PQ7a: how the worker's plan reaches Core (for PQ-7a; Corrected 2026-12-12, Codex #3).** Options: (1) one narrow `archeus plan submit <file>` row in the allowlist, judged with the execution token (Recommended: one row, no shell authority); (2) a dedicated hook action with no shell command (more code: a new request kind in the adapter). Recommendation: (1).

## 5. Not checked

- No tests were run and no code was changed; this is a design read only.
- Not opened in full: the facts gatherer that feeds the planning-trigger guards; the body of `Planning.hold` (planning.py:94); the canonicaliser and its action-class list (executions.py `_judge_command`, 1260, opened only by name); the persistence registration and migration pattern; `archeus/cli/main.py`, `archeus/cli/_api.py`, the TUI and GUI files (named by grep only); the manager `_collect` path (manager.py:1015).
- PV-43 and PV-44 are dependencies only; their designs (RS-1, RS-2) were not checked.
- Whether the staging tree matches `main` was not verified.
