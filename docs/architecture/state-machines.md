# Archeus V1 — State Machines

Status: **DECIDED**. Entities are defined in [domain-model.md](domain-model.md).

2026-12-11 (Q146, option 1): removed the edges no code fires, Task RUNNING → BLOCKED
`merge_conflict`, Task RUNNING → AWAITING_APPROVAL `action_needs_approval` and Mission
UNDERSTANDING → BLOCKED `needs_clarification`, and the stop reason `breaker` (the spawn
breaker and account breaker are unchanged). The merge conflict is the integration machine's
`conflict`; execution approvals go through the hook (`hook_asked`) and the Task stays RUNNING.

## 0. How state machines are implemented

- **One table.** `archeus/core/domain/states.py` declares every machine as a flat tuple of
  `(machine, from_state, to_state, trigger, guard_name)`. Diagrams in this document are
  documentation of that table; `tests/v1/unit/test_state_tables.py` parses the Mermaid blocks
  below and fails if a diagram edge is missing from the table or vice versa (the repo's
  "one declaration, everything derived" rule).
- **One mutator.** `Tx.transition(cls, entity_id, to, *, actor, reason, cause=(), expected_version=None, proof=None, fields=None, machine=None)` (`infra/db/writer.py`) validates the edge, runs the
  guard, bumps `version`, writes the row and appends the event in one transaction. Nothing else
  assigns `state`. Two layers: the **persistence primitive** (`Tx.transition`, P2) checks
  `expected_version` and the edge against the table, assigns the state, bumps `version` and
  appends `<machine>.state_changed` with its required reason, atomically, and refuses a guarded
  edge without a matching transition proof; the **application layer** (P3) owns guards, action semantics, policy interaction and
  lifecycle orchestration, and reaches the database only through the primitive.
- **Guards are pure functions** of the entity plus a read-only snapshot. They never call a
  model or a process. A guard that needs a side effect is a bug; the side effect belongs in an
  outbox consumer reacting to the event. They live in `archeus/core/domain/guards.py` (`GUARDS`
  holds exactly the guarded edges of the table). The application layer gathers the snapshot —
  including any Policy port decisions — inside the writer transaction that commits the move.
  Guards **fail closed**: an unknown fact (no active plan, no success criteria, no cost band)
  refuses.
- **The P2/P3 boundary.** P3 turns a passed guard into a `states.TransitionProof` — entity id,
  version, from, to, trigger, and the table's guard name for that trigger — and the P2
  primitive checks every field against the row it is changing and the P1 table. That is all
  persistence knows: `archeus/infra/` imports no guard, no application module and no machine's
  meaning (a test scans it). So a guard can be neither skipped nor judged on a stale row, and
  guard definitions and mission behaviour stay out of P2. The primitive also takes `fields`,
  other fields of the entity written in the same row write (never the state).
- **Legality is not authority.** P3 answers whether a trigger is legal from the current state.
  Whether a principal may *ask* for it is authorisation — route scopes (P3.5) and policy (P9) —
  and no P3 rule refuses or privileges an actor kind. The one policy call P3 makes is the Policy
  port evaluating a plan's action classes, with the acting principal in its context so P9 can
  decide on it. The two actor rules in guards are domain meaning, not permission: `unrecoverable`
  treats a user device's request as a declaration, and `approve` is defined (§5) by who decides.
- **Two refusals, never one.** A trigger with no edge from the current state is an *invalid
  transition* (`422 invalid_transition`, naming machine/from/to and the trigger); an edge whose
  guard refuses is a *failed guard* (`422 guard_failed`, naming the guard and its reason). Both
  write nothing. A stale `expected_version` is `409 version_conflict`, checked before the guard.
- **Actions name triggers.** A caller asks for a trigger (`pause`, `verified`, …), not a
  destination; `(machine, from, trigger)` has one destination (a unit test keeps it so). A
  trigger into `[*]` removes the row and is not a state change (`code_expired`).
- **Terminal states are terminal.** Retrying a FAILED execution creates a new Execution row;
  replanning a mission creates a new Plan version. History is never rewritten.
- **Human intervention** is modelled as triggers with `actor.kind == user_device` — the same
  edges an automation or the brain would use, so every path is audited the same way.
- Naming: states are UPPER_SNAKE; triggers are lower_snake verbs.

Policy decisions use exactly four values everywhere: `ALLOW`, `ASK`, `ALLOW_WITHIN_BOUNDARY`,
`DENY`.

---

## 1. Idea

```mermaid
stateDiagram-v2
    [*] --> CAPTURED
    CAPTURED --> UNDERSTOOD: clarify
    CAPTURED --> SCHEDULED: schedule
    CAPTURED --> PARKED: park
    UNDERSTOOD --> EXPLORED: explore
    UNDERSTOOD --> PLANNED: plan
    EXPLORED --> VALIDATED: validate
    EXPLORED --> DISCARDED: discard
    VALIDATED --> CONCEPT: conceptualise
    VALIDATED --> PLANNED: plan
    CONCEPT --> PLANNED: plan
    PLANNED --> SCHEDULED: schedule
    PLANNED --> IMPLEMENTING: promote
    SCHEDULED --> IMPLEMENTING: promote
    IMPLEMENTING --> COMPLETED: mission_completed
    IMPLEMENTING --> PLANNED: mission_cancelled
    COMPLETED --> LEARNED: learn
    PARKED --> CAPTURED: revive
    DISCARDED --> CAPTURED: revive
    LEARNED --> [*]
```

- `promote` creates a Mission (origin = idea) and links it; the idea's state then follows its
  mission (`mission_completed` / `mission_cancelled` are event-driven triggers).
- Stages may be skipped (spec §6): the diagram's shortcuts are the allowed skips; anything else
  is rejected. A reminder goes CAPTURED → SCHEDULED directly.
- `explore` runs research executions under the idea (they are tasks of a lightweight
  "exploration" mission with `kind=research`, which keeps routing/policy uniform).
- LEARNED is an **Idea** state only. Missions do not have a LEARNED state (see §2).
- *As built (P7):* an idea is captured from a message (`idea.created`); made into a mission it
  takes the diagram's shortcuts only — `clarify`, `plan`, `promote` from CAPTURED — and follows
  its mission through `mission_completed` / `mission_cancelled`, consumed from the outbox.

---

## 2. Mission

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> UNDERSTANDING: start
    UNDERSTANDING --> CONTEXT_GATHERING: understood
    CONTEXT_GATHERING --> REASONING: context_ready
    REASONING --> PLANNING: reasoned
    REASONING --> BLOCKED: challenge_raised
    REASONING --> BLOCKED: plan_denied
    PLANNING --> APPROVAL_REQUIRED: plan_needs_approval
    PLANNING --> APPROVED: plan_auto_approved
    PLANNING --> CANCELLED: cancel
    APPROVAL_REQUIRED --> APPROVED: approve
    APPROVAL_REQUIRED --> PLANNING: request_changes
    APPROVAL_REQUIRED --> CANCELLED: reject
    APPROVED --> EXECUTING: dispatch
    EXECUTING --> VERIFYING: all_tasks_done
    EXECUTING --> BLOCKED: block
    EXECUTING --> PAUSED: pause
    EXECUTING --> FAILED: unrecoverable
    EXECUTING --> REPLANNING: task_failed_retryable
    BLOCKED --> RESUMED: unblock
    PAUSED --> RESUMED: resume
    RESUMED --> EXECUTING: redispatch
    RESUMED --> UNDERSTANDING: redispatch_before_plan
    FAILED --> REPLANNING: replan
    REPLANNING --> APPROVAL_REQUIRED: plan_needs_approval
    REPLANNING --> APPROVED: plan_auto_approved
    REPLANNING --> BLOCKED: replan_budget_exhausted
    VERIFYING --> REVIEWING: verified
    VERIFYING --> REPLANNING: verification_failed
    VERIFYING --> BLOCKED: awaiting_human_acceptance
    REVIEWING --> COMPLETED: accepted
    REVIEWING --> REPLANNING: changes_requested
    CREATED --> CANCELLED: cancel
    BLOCKED --> CANCELLED: cancel
    PAUSED --> CANCELLED: cancel
    FAILED --> CANCELLED: cancel
    COMPLETED --> [*]
    CANCELLED --> [*]
```

| Guard / rule | Definition |
|---|---|
| `plan_auto_approved` | the policy engine evaluates every task's `action_classes` under the mission's scope chain and all are ALLOW or ALLOW_WITHIN_BOUNDARY, **and** every task declares at least one action class (Q341, 2026-12-15: a task with none has no policy row to judge it, so a person decides; `undeclared_tasks`), **and** the plan's estimated cost band is under the mission's auto-approve ceiling, **and** the plan in force is newer than `mission.decided_plan_version`, **and** (as built) the mission does not need its plan approved explicitly (`explicit_plan_approval`, a chat mission) |
| `all_tasks_done` | every non-`human` task is SUCCEEDED, SKIPPED or CANCELLED, and not every one is CANCELLED. Amended 2026-12-22 (fyq1712, owner answer Q438): a cancelled task counts as closed; a task that depends on one is cancelled too; with one cancelled, a model's review neither accepts nor replans, and `accepted` passes only on a person's own review; with all of them cancelled the engine takes `block` ("every task was cancelled"). |
| `verified` | there is at least one mission-level success criterion and every one has a PASSED verification, whether a verifier or a person judged it (Q509, 25 December 2026; before, at least one had to be `check: automatic`). An open `check: human` one is `awaiting_human_acceptance`, which must not be skipped. A plan that would leave its mission with no criterion is refused |
| `awaiting_human_acceptance` | a criterion with `check: human` (GenericVerifier) is open, or (as built since P13) any criterion sits at AWAITING_HUMAN; an Attention item is created. Mission shows `blocked_reason = "waiting for your acceptance"`, which the UI renders as *needs you*, not as failure |
| `replan_budget_exhausted` | `plan_version - 1 >= mission.max_replans` (default 2), judged on the plan **in force** — the one being replaced — before a new plan is proposed. `max_replans` is the number of replans allowed after the initial plan: 0 refuses the first replan, 2 allows two and refuses the third |
| `task_failed_retryable` | a task FAILED after `max_attempts`, or at any attempt with failure class `rejected`, and the failure class is not policy/credential/human |
| `unrecoverable` | policy DENY on a required action, missing capability with no resource, or user-declared failure |
| `verification_failed` | a criterion, automatic or human (as built since P13), has a FAILED verification of the plan in force (guarded since the P3.5 adversarial review: fired by name with nothing failed it was a free replan) |
| `redispatch` | `mission.held_from` is EXECUTING or VERIFYING — an approved plan is in force. Held from anywhere else the mission starts over with `redispatch_before_plan` (guarded since the P3.5 adversarial review: `unblock` + `redispatch` by name reached EXECUTING with no plan) |
| `accepted` | the latest Review of the plan in force is ACCEPTED. A human overrides a verdict by recording their own review, never by firing the edge (guarded since the P3.5 adversarial review: REVIEWING completed with no review at all) |
| `challenge_raised` | a guarded edge since fyq1656 (Q378), as `plan_denied` is: REASONING → BLOCKED needs the card message the challenge is raised on, recorded in the same transaction (`planning.hold`, the clarification or challenge card). Fired by name, or with no card recorded, it refuses (`guards.challenge_raised`) |
| `plan_needs_approval` | a guarded edge since P3.5: the plan in force is newer than `mission.decided_plan_version`, no action class is DENY (a denial is not a question for a human), and there is something to ask — an ASK, a task that declares no action class (Q341), or a cost band not known to be under the ceiling. With nothing to ask it refuses, so the two plan decisions never both pass |
| plan freshness | taking `plan_auto_approved` or `plan_needs_approval` records the judged `plan_version` in `mission.decided_plan_version`; neither guard passes for that plan again. So REPLANNING, or PLANNING after `request_changes`, cannot re-decide the plan it is replacing — `advance` or a trigger fired by name alike — until a newer plan is proposed |
| `pause` | cooperative: tasks move to PAUSED as their executions reach the next tool boundary; mission shows PAUSED immediately and "pausing N executions…" until they settle |

`plan_auto_approved`, `plan_needs_approval`, `all_tasks_done` and `replan_budget_exhausted` refuse when the mission has
no active plan (with tasks); `unrecoverable` from a user device is the user's declaration, from
any other principal it needs a DENY or a missing capability.

**Orchestration** (`Missions` in `archeus/core/application/commands.py`) is deterministic and
changes state only through the triggers above. The `advance` order is domain behaviour, declared
once as `commands.DECISIONS`; a test keeps this table equal to it. Every response says whether
anything `changed`.

| Action | Rule |
|---|---|
| `advance` | at a decision point, take the first exit the facts allow, in this order — PLANNING: `plan_auto_approved`, `plan_needs_approval`; REPLANNING: `replan_budget_exhausted`, `plan_auto_approved`, `plan_needs_approval`; EXECUTING: `unrecoverable`, `task_failed_retryable`, `all_tasks_done`; VERIFYING: `verification_failed` (an automatic criterion FAILED), `awaiting_human_acceptance`, `verified`. Anywhere else, or when no exit is allowed yet, nothing changes. It is the engine's step, not a declaration (`unrecoverable` is judged without the actor). The response lists every exit considered and why. |
| `resume` | PAUSED → `resume`, BLOCKED → `unblock`, then out of RESUMED in the same transaction: `redispatch` if the mission was held from EXECUTING or VERIFYING (an approved plan in force), `redispatch_before_plan` otherwise — read from `Mission.held_from`, recorded with the move into the hold and cleared on the way out of RESUMED. It is current state, not history, so event retention cannot change the answer; a hold with no record is refused, never guessed. |
| `cancel` | the edge into CANCELLED from the current state (`cancel`, or `reject` in APPROVAL_REQUIRED). EXECUTING has none: pause first. |
| `request_changes` | APPROVAL_REQUIRED → PLANNING, or a review verdict overridden: REVIEWING → REPLANNING. |
| `accept` | REVIEWING → COMPLETED, guarded by `accepted` (an accepting review of the plan in force). REVIEWING is reachable only through `verified`, so nothing completes unverified or unreviewed. |
| `pause`, `fire` | `pause`; any trigger by name (what the engine and later phases call). |

Which principal may take which action is policy (P9), not the state machine.

**The walking skeleton (P3.5, as built)** drives these actions from `archeus/core/engine.py`, one
writer command per step: `start`, `understood`, `context_ready` (stub steps until the intent and
context engines exist) → a proposed plan recorded with `reasoned` and its decision
(`plan_auto_approved`, else `plan_needs_approval`) in one transaction — from REPLANNING the
budget is judged first, on the plan being replaced → `dispatch` → per task `deps_satisfied`,
`dispatch`, `routed`, then the execution and the task's checks → `advance` out of EXECUTING → the
mission criteria recorded with `advance` out of VERIFYING → the review recorded with `accept` or
`request_changes`. The engine itself changes no edge and adds no guard: the four guards P3.5
added (`plan_needs_approval`, `verification_failed`, `redispatch`, `accepted`) are P3 table
changes in `states.py` and `guards.py`.

- **One path for a mission move.** Every mission transition goes through `Missions._fire`:
  table legality → guard on the persisted facts → `TransitionProof` → `Tx.transition`, recording
  `held_from` and `decided_plan_version` on the way (a scan in `test_skeleton.py` keeps it the
  only caller). Policy authorization of who may fire a trigger stays P9's and is not in P3.
- **ASK vs DENY.** ASK → APPROVAL_REQUIRED, a human `approve`. DENY → the command is refused
  (`PolicyDenied`, `423 policy_denied`) before anything is written: no plan, task or execution
  row, no approval request, the mission's state and version unchanged. No approval overrides a
  DENY: one that appears after approval is refused at dispatch, and in EXECUTING the existing
  `unrecoverable` edge ends the mission.
- **Plan** (as built, it has edges: DRAFT → PROPOSED → APPROVED / REJECTED / SUPERSEDED, see §2.1; the P3 wording follows) has no declared edges: it stays DRAFT and is the versioned strategy attached to the
  mission; the mission owns lifecycle progression (approval and supersession are its states).
- **Review REJECTED** is a review result, not a mission move: the mission stays in REVIEWING until
  an explicit `request_changes`, or a human's own accepting review (`work.record_review`), which
  `accept` then requires. A rejection never completes.
- **`advance` holds no legality of its own.** Every exit it may take is a guarded edge; it only
  chooses the order (`test_advance_holds_no_legality_of_its_own`).
- **Only the plan in force runs.** `dispatch_task` refuses a task of a superseded plan, so a
  READY task left behind by an earlier plan can never start after a replan.

**P7, as built.** The UNDERSTANDING stub is gone: `Missions.understand` takes `understood`
with the reason naming where the understanding came from (the message and its intent, the idea,
or the explicit title and objective). A mission exists only once its intent is understood and
unchallenged, so `challenge_raised` is not taken in P7 — a challenge happens before any
mission (p7-design-gate §6).

**P9, as built** (p9-design-gate D10–D13). `approve` (APPROVAL_REQUIRED → APPROVED) is guarded:
the plan in force has an APPROVED approval whose `action_hash` equals the one recomputed from its
rows, which only `Authorization.decide` produces — fired by name it approves nothing. `REASONING →
BLOCKED: plan_denied` is new and guarded by a policy denial recorded in the same transaction; it
is never a challenge. A denied plan in PLANNING or REPLANNING waits in place with
`planning_blocked.kind == policy` (P8 D6), and a policy change plans it again. A dispatch whose
ASK nothing covers takes the existing `block` and resumes when the task's approval is approved.

**P8, as built.** Planning moved out of the engine into the planning worker (p8-design-gate
D5): a planning round starts on every move into REASONING, PLANNING or REPLANNING (and when the
mission's inputs change while it waits in one), and records a PlanVersion through
`Work.propose_plan`, whose decision tail — `reasoned`, then `plan_auto_approved` or
`plan_needs_approval` over the Policy port — is unchanged and runs in the same transaction (D4).
REPLANNING judges the budget before the planner is asked. A first plan that needs the user takes
the existing `REASONING → BLOCKED: challenge_raised` (guarded since fyq1656: judged on the card
message recorded in the same transaction), with `Mission.planning_blocked`; leaving it
is the explicit `resume`. PLANNING and REPLANNING gained **no** edge to BLOCKED — a BLOCKED
mission resumes through `redispatch_before_plan` and REASONING, which never judges the replan
budget — so there a blocked round waits in place with `planning_blocked` (D6).

**Session rotation never changes mission state.** An execution handing off (Execution §4) keeps
its task RUNNING and its mission EXECUTING.

**Learning is not a state.** After COMPLETED, an outbox consumer runs the learning pass
(lessons, preferences, architecture updates) and sets `mission.learned_at`. A failed or skipped
learning pass never reopens a mission. This resolves the spec's `COMPLETED → LEARNED`.

### 2.1 Plan (P8)

One row is one immutable **PlanVersion** (p8-design-gate D1, D2). The five states are
domain-model §7.2's; P8 declared their edges.

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> PROPOSED: ready
    PROPOSED --> APPROVED: approved
    PROPOSED --> REJECTED: rejected
    PROPOSED --> SUPERSEDED: superseded
    APPROVED --> SUPERSEDED: superseded
    SUPERSEDED --> [*]
    REJECTED --> [*]
```

- **DRAFT is transient.** A version is inserted DRAFT and takes `ready` in the same transaction;
  only a plan Core's validator passed is ever recorded, so no DRAFT row is visible.
- `ready` is **guarded**: the validator found no problem in this version and its content matches
  the digest recorded with it. **PROPOSED means structurally valid, validated and ready for the
  policy stage.** It does not mean approved, authorised, user-approved or executable.
- `superseded` is taken by the version in force in the same transaction that makes the next one
  PROPOSED.
- `approved` and `rejected` belong to **P9** (authorisation). No P8 code fires them; until P9, a
  mission the P3 stub gate approves has a PROPOSED plan, because no real policy approved it.
- The mission owns lifecycle progression: no plan move changes the mission, and no mission move
  is derived from a plan state. Every field of a version but its state is frozen at insert
  (`Entity._FROZEN`, enforced by the writer).

---

## 3. Task

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> READY: deps_satisfied
    PENDING --> SKIPPED: skip
    READY --> ROUTING: dispatch
    ROUTING --> RUNNING: routed
    ROUTING --> BLOCKED: no_eligible_resource
    ROUTING --> AWAITING_APPROVAL: route_needs_approval
    AWAITING_APPROVAL --> READY: approved
    AWAITING_APPROVAL --> BLOCKED: rejected
    RUNNING --> PAUSED: pause
    PAUSED --> READY: resume
    RUNNING --> VERIFYING: execution_succeeded
    RUNNING --> READY: execution_failed_retry
    RUNNING --> FAILED: execution_failed_final
    VERIFYING --> SUCCEEDED: checks_passed
    VERIFYING --> READY: checks_failed_retry
    VERIFYING --> FAILED: checks_failed_final
    BLOCKED --> READY: unblock
    PENDING --> CANCELLED: cancel
    READY --> CANCELLED: cancel
    BLOCKED --> CANCELLED: cancel
    PAUSED --> CANCELLED: cancel
    SUCCEEDED --> [*]
    FAILED --> [*]
    SKIPPED --> [*]
    CANCELLED --> [*]
```

- `approved` returns the task to READY; the resumed execution receives the one-shot allow bound
  to the approved action hash (execution-architecture §5). *Corrected 2026-10-07 (ADR-0053 §7 A7):*
  the "allow" is not something the execution holds — as built, the covering Approval is consumed
  Core-side, single-use, when the resumed execution's request for that action hash is evaluated
  (p11-design-gate §10.4 step 6); authoring approval state is never the execution's (PV-20 §3.6).
- `execution_failed_retry`: charged attempts < `max_attempts` (as built, uncharged ends such as hand-offs do not consume the budget, `executions.charged_failure`). A retry re-enters ROUTING, which may pick
  a different resource (affinity is kept unless the failure was resource-attributable).
- **The three-strikes rule (migration kit; not built, nothing in `archeus/` counts failure signatures or sets `rule_bug`):** if the same failure signature (normalised error
  class + task kind) is seen three times across a mission, the task goes FAILED with
  `reason = rule_bug` and Attention gets a "this looks like a process problem" item instead of a
  fourth retry.
- `human` tasks skip ROUTING: READY → AWAITING_APPROVAL (the Attention item *is* the task) (not built: a `human` task takes READY → ROUTING like any other).
- *As built (P10, p10-design-gate §9):* `no_eligible_resource` also blocks the mission with the
  decision's explanation; resuming the mission unblocks the task and it routes again.
  `route_needs_approval` requests a PENDING `route` approval (consent to run on a fallback
  account whose policy says `ask`); approving it fires `approved` and resumes the mission,
  rejecting it fires `rejected`. No transition was added.

---

## 4. Execution

```mermaid
stateDiagram-v2
    [*] --> INTENT
    INTENT --> STARTING: spawn
    INTENT --> ABANDONED: spawn_failed
    INTENT --> LOST: spawn_unconfirmed
    STARTING --> RUNNING: first_output
    STARTING --> LOST: start_timeout
    RUNNING --> AWAITING_APPROVAL: hook_asked
    AWAITING_APPROVAL --> STARTING: resume_approved
    AWAITING_APPROVAL --> ENDED_REJECTED: rejected
    RUNNING --> PAUSING: pause_requested
    PAUSING --> PAUSED: halted_at_boundary
    PAUSING --> STOPPING: pause_timeout
    PAUSED --> STARTING: resume
    RUNNING --> HANDING_OFF: pressure_or_account_change
    HANDING_OFF --> ENDED_HANDOFF: checkpoint_written
    RUNNING --> HANDING_OFF: user_handoff
    HANDING_OFF --> ENDED_OK: exited_success
    HANDING_OFF --> ENDED_ERROR: exited_error
    HANDING_OFF --> STOPPING: stop
    RUNNING --> STOPPING: stop
    STARTING --> STOPPING: stop
    PAUSING --> STOPPING: stop
    PAUSING --> ENDED_OK: exited_success
    PAUSING --> ENDED_ERROR: exited_error
    PAUSED --> ENDED_KILLED: discarded
    AWAITING_APPROVAL --> ENDED_KILLED: discarded
    STOPPING --> ENDED_KILLED: process_gone
    RUNNING --> ENDED_OK: exited_success
    RUNNING --> ENDED_ERROR: exited_error
    RUNNING --> LOST: heartbeat_missing
    LOST --> RUNNING: adopted
    LOST --> ENDED_KILLED: reconciled_kill
    ABANDONED --> [*]
    ENDED_OK --> [*]
    ENDED_ERROR --> [*]
    ENDED_KILLED --> [*]
    ENDED_HANDOFF --> [*]
    ENDED_REJECTED --> [*]
```

*Correction recorded 2026-10-07 (PV-20, ADR-0053 R5 / H2, R6-A and §7 A7; not admitted to production dispatch (PV-20 status 2026-11-01)). For an
execution launched under PV-20 isolation, the diagram is read with these guards:*
- **`exited_success` is Core's own observation, not a report.** It fires only on an exit 0 Core
  observed through the process handle it holds (or its own `ended` tombstone). An
  execution-authored stream `result`, `halted.json`, `precompact.json` or `pid.json` never fires it.
- **ENDED_OK is an execution-level fact, not success.** It moves the task to VERIFYING only;
  completion needs PASSED, which needs authoritative verification evidence (p13-design-gate §8.1),
  and a missing verifier never yields it.
- **`PAUSING --> ENDED_OK` and `HANDING_OFF --> ENDED_OK`** need a cause Core can classify from its
  own state; no execution report is one. Otherwise an exit 0 from PAUSING takes
  `halted_at_boundary` → PAUSED and one from HANDING_OFF takes `checkpoint_written` →
  ENDED_HANDOFF; a non-zero exit takes `exited_error`. A forged or replayed halt report can move a
  classification only toward a non-advancing state. Ambiguous termination never advances.
- **`LOST --> RUNNING: adopted`** never fires (R6-A): a restarted Core resolves every non-terminal
  isolated execution through terminate / reap / fail. For one PAUSING at the restart, PAUSED versus
  failed is a **non-security policy detail**, open.

- **INTENT is committed before spawn.** The row (with the planned argv, workdir and account)
  exists before any process does; the outbox consumer writes the **spawning marker**, spawns,
  and records `{pid, create_time}` in the execution's `pid.json`, the on-disk registry
  (`<ARCHEUS_HOME>/run/processes.jsonl`) and the DB (process I/O contract:
  execution-architecture §3.1). Boot reconciliation of an INTENT row: no spawning marker →
  `spawn_failed` → ABANDONED (nothing was started); marker present but no `pid.json` →
  `spawn_unconfirmed` → LOST (a process may exist; it is never spawned again under the same
  attempt); marker and `pid.json` present → adopted like a RUNNING execution.
- **Pause is cooperative** (Windows has no SIGSTOP; a headless agent cannot be frozen and
  thawed safely). `pause_requested` sets a flag the PreToolUse hook reads; at the next tool call
  the hook returns halt (`continue:false`). The adapter's `pause()` then records the provider
  session ref. `resume` starts a new process with `--resume` (same account). `pause_timeout`
  (default 120 s with no tool boundary) escalates to STOPPING and a checkpoint is derived.
- **ASK mid-execution:** hook denies the action with a reason and halts → `hook_asked` → an
  Approval row bound to the action hash. `resume_approved` resumes the provider session with a
  one-shot allow token for that hash. *Corrected 2026-10-07 (ADR-0053 §7 A7): no token reaches the
  execution; the Approval is consumed Core-side, single-use, when the resumed request for that hash
  is evaluated (p11-design-gate §10.4 step 6; execution-architecture §5).*
- **HANDING_OFF → ENDED_HANDOFF** ends this execution; the Execution Manager creates the next
  Execution (the next attempt number, uncharged, `handoff_from` set — as built in P12, below) for
  the same task, fed by the checkpoint.
- **LOST** is decided by Core, never self-reported: no process-registry liveness *and* no output
  for `lost_after` (default 90 s), or node OFFLINE past grace. Reconciliation at boot either
  `adopted` (pid + create_time match a live process that is still writing its stream) or
  `reconciled_kill`.
- ENDED_OK does not mean the task succeeded — the task goes to VERIFYING.
- **As built in P3.5**, reconciliation does not adopt: an execution no running Core is watching
  has its process killed (pid + creation time) and ends ABANDONED (never spawned) or
  LOST → ENDED_KILLED (`spawn_unconfirmed` / `start_timeout` / `heartbeat_missing`, then
  `reconciled_kill`), and its task retries with a new execution. Adoption (`LOST → RUNNING`) is
  the execution manager's (P11).

**P12 hand-off** (p12-design-gate §10.1, D20): Core decides `pressure_or_account_change`
(pressure ≥ 0.75 or the PreCompact backstop, a provider limit, a ceiling crossing); the user asks
with `user_handoff`. The hook halts at the next tool call; the end, the checkpoint and the
continuation (P9 `check_dispatch`, P10 `route`, a new INTENT with `handoff_from` and the next
attempt number, uncharged) are one transaction. Work that finished before the boundary ends as
usual from HANDING_OFF; a stop takes it to STOPPING. Every end with a process derives exactly one
Checkpoint. *(ADR-0047, DECIDED and built in P21: a pressure continuation whose recorded end state shows no
progress over its chain takes the same `checkpoint_written` edge with `charged True` and creates
no continuation; its task takes `execution_failed_retry` or `execution_failed_final`
(`context_insufficient`). No new state or edge.)*

### 4.1 Session (P12)

```mermaid
stateDiagram-v2
    [*] --> OPEN
    OPEN --> CLOSED: close
    CLOSED --> OPEN: reopen
    OPEN --> LOST: vanished
    LOST --> OPEN: reappeared
```

A Session is a provider conversation (p12-design-gate §6–§7). OPEN: Archeus can resume it.
CLOSED: the user closed it; `reopen` is resuming it again. LOST: its provider session was looked
for and is gone; `reappeared` when a later look finds it. Only a user device closes or reopens;
only Core marks a session LOST or found. Nothing is terminal. A hand-off leaves its source
unchanged (the target records `handoff_from_session_id`), and an interruption — a Core restart,
a closed terminal — changes no session.

---

## 5. Approval

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> APPROVED: approve
    PENDING --> REJECTED: reject
    PENDING --> EXPIRED: ttl_elapsed
    PENDING --> SUPERSEDED: plan_replaced
    APPROVED --> CONSUMED: action_executed
    APPROVED --> EXPIRED: ttl_elapsed
    APPROVED --> SUPERSEDED: plan_replaced
    REJECTED --> [*]
    EXPIRED --> [*]
    SUPERSEDED --> [*]
    CONSUMED --> [*]
```

- Guard on `approve`: actor is a `user_device` principal with scope `approve`; if `step_up`, the
  command carries a valid step-up proof; the command's `action_hash` equals the row's.
- `action_executed`: the policy engine, asked about an action whose hash matches an APPROVED
  approval, returns ALLOW once and consumes it. A second identical action needs a new approval
  (single-use; replay-safe).
- `plan_replaced`: a replan supersedes every approval tied to the old `plan_version`.
- *As built (P9):* `approve`, `reject` and `request_changes` are one command
  (`Authorization.decide`) that echoes the displayed `action_hash`; a plan approval moves its
  plan (`approved` / `rejected`) and its mission (`approve`, `reject`, `request_changes`) in the
  same transaction, a task approval resumes its mission. `plan_replaced` is fired in the
  transaction that supersedes the version; `ttl_elapsed` by the `archeus-policy` sweep (and
  judged at every decision and use); `action_executed` on the first covered use of an action
  approval. An APPROVED plan or task approval never expires and is never CONSUMED. An approval with
  no expiry is due at once: the sweep ends it EXPIRED, as the approve gate refuses it (Q363). A cancelled
  mission's pending approvals are rejected by the system.
- Deciding commands are idempotent by `idempotency_key`: a repeated approve returns the existing
  decision.

---

## 6. Verification

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> RUNNING: start
    RUNNING --> PASSED: all_checks_pass
    RUNNING --> FAILED: a_check_fails
    RUNNING --> ERROR: verifier_crashed
    PENDING --> AWAITING_HUMAN: generic_verifier
    AWAITING_HUMAN --> PASSED: user_accepts
    AWAITING_HUMAN --> FAILED: user_rejects
    ERROR --> PENDING: retry
    PASSED --> [*]
    FAILED --> [*]
```

ERROR (the verifier itself broke: missing test runner, timeout) is not FAILED (the work is
wrong). ERROR retries once, then becomes an Attention item; it never silently passes.

---

## 7. Review

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> IN_REVIEW: start
    IN_REVIEW --> ACCEPTED: verdict_accept
    IN_REVIEW --> CHANGES_REQUESTED: verdict_changes
    IN_REVIEW --> REJECTED: verdict_reject
    PENDING --> IN_REVIEW: user_reviews
    ACCEPTED --> [*]
    CHANGES_REQUESTED --> [*]
    REJECTED --> [*]
```

Review compares result vs intent, requirements, constraints and success criteria. The router
prefers a model/account different from the one that executed the work; when none is free the
review runs anyway with `independent = false`, and the mission's inspector shows it. The user
can always override a verdict (it is recorded as a second Review by `user`).

---

## 8. Automation and AutomationRun

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> PENDING_APPROVAL: enable_requested
    PENDING_APPROVAL --> ENABLED: approve
    PENDING_APPROVAL --> DRAFT: reject
    DRAFT --> ENABLED: enable_within_policy
    ENABLED --> DISABLED: disable
    DISABLED --> ENABLED: enable_within_policy
    ENABLED --> SUSPENDED: loop_guard_tripped
    SUSPENDED --> ENABLED: user_reenables
    ENABLED --> ARCHIVED: archive
    DISABLED --> ARCHIVED: archive
    ARCHIVED --> [*]
```

```mermaid
stateDiagram-v2
    [*] --> CLAIMED
    CLAIMED --> SKIPPED: condition_false
    CLAIMED --> SKIPPED: rate_limited
    CLAIMED --> ESCALATED: depth_exceeded
    CLAIMED --> POLICY_CHECK: conditions_met
    POLICY_CHECK --> SKIPPED: denied
    POLICY_CHECK --> ESCALATED: asks
    POLICY_CHECK --> MISSION_CREATED: allowed
    MISSION_CREATED --> SUCCEEDED: mission_completed
    MISSION_CREATED --> FAILED: mission_failed_or_cancelled
    SKIPPED --> [*]
    ESCALATED --> [*]
    SUCCEEDED --> [*]
    FAILED --> [*]
```

- Enabling an automation whose template exercises any ASK/DENY action class needs approval
  (`enable_requested`); purely ALLOW templates enable directly.
- `depth_exceeded`: the triggering event's `cause_chain` contains ≥ `max_depth` automation runs
  → **escalate, never silently drop** (Munder Difflin's hop cap dropped messages; its docs said
  it escalated; we take the documented behaviour).
- `loop_guard_tripped`: the same automation escalated 3 times in 1 hour, or its rate limit was
  hit 3 windows in a row → SUSPENDED with an Attention item (as built, one rule: runs in the last hour, `matcher.WINDOW_S`, counted by state, `SUSPEND_AFTER = 3`; there is no count of consecutive windows).
- Claiming uses the single writer: select-due + insert run + advance `next_run_at` happen in one
  transaction, so a schedule cannot fire twice (Vicoa's claim-and-advance, without needing
  `SKIP LOCKED` because only one writer exists).

---

## 9. Account health (resource availability + circuit breaker)

```mermaid
stateDiagram-v2
    [*] --> UNVERIFIED
    UNVERIFIED --> AVAILABLE: auth_ok
    UNVERIFIED --> UNAUTHENTICATED: auth_failed
    AVAILABLE --> CONSTRAINED: near_ceiling
    CONSTRAINED --> AVAILABLE: usage_dropped
    AVAILABLE --> LIMITED: window_exhausted
    CONSTRAINED --> LIMITED: window_exhausted
    LIMITED --> AVAILABLE: reset_time_passed
    AVAILABLE --> DEGRADED: error_storm
    CONSTRAINED --> DEGRADED: error_storm
    DEGRADED --> AVAILABLE: probe_ok
    DEGRADED --> OPEN: errors_persist
    OPEN --> DEGRADED: cooldown_elapsed
    AVAILABLE --> UNAUTHENTICATED: auth_failed
    UNAUTHENTICATED --> UNVERIFIED: relogin
    AVAILABLE --> DISABLED: user_disables
    CONSTRAINED --> DISABLED: user_disables
    DISABLED --> UNVERIFIED: user_enables
```

- `near_ceiling`: observed utilisation ≥ `ceiling(account, task) − 15`, i.e.
  `allocation_pct − reserve_pct − brain_reserve_pct − 15` (router §4; it was 5 until Q471). Below a
  ceiling of 30 it is half the ceiling, so that a small ceiling is not "near" at 0 %.
- `window_exhausted`: provider says so (`quota.is_limit_error` / `is_window_limit` on a failure,
  or usage ≥ 100%). `limited_until = resets_at`.
- DEGRADED/OPEN is a circuit breaker adapted from Munder Difflin's `breaker.ts`: move **at most
  one level per beat** (beat = 60 s), de-escalate on a successful probe. OPEN accounts are never
  routed to; DEGRADED accounts only receive work when no AVAILABLE candidate exists and policy
  permits fallback.
- The machine lives on Account; Harness has a simpler AVAILABLE/MISSING/MISCONFIGURED state set
  by discovery.
- *As built (P10):* only `auth_ok` / `auth_failed` (the adapter's probe, made before the
  registering command) and `user_disables` / `user_enables` are fired. `near_ceiling`,
  `window_exhausted` and `reset_time_passed` are also computed by the router from each decision's own
  snapshot (so a decision replays); the limit-error and breaker moves come with execution
  failures in P11 (p10-design-gate §21.1). *As built since P11:* `window_exhausted`, `reset_time_passed`, `error_storm`, `errors_persist`, `probe_ok` and `cooldown_elapsed` are fired from `core/application/executions.py` (`accounts_tick`). `near_ceiling` and `usage_dropped` are fired by the execution manager's usage pass (`resources.follow_usage`): the task ceiling of the account's policy against the fullest window that has not reset, without the stale penalty.

---

## 10. Repository inspection and architecture consistency

```mermaid
stateDiagram-v2
    [*] --> SCHEDULED
    SCHEDULED --> RUNNING: start
    RUNNING --> COMPLETED: inspected
    RUNNING --> FAILED: error
    FAILED --> SCHEDULED: retry
    COMPLETED --> [*]
```

```mermaid
stateDiagram-v2
    [*] --> UNKNOWN
    UNKNOWN --> CONSISTENT: first_inspection
    UNKNOWN --> DRIFTED: first_inspection_drift
    CONSISTENT --> STALE: revision_moved
    DRIFTED --> STALE: revision_moved
    CONSISTENT --> STALE: constraints_changed
    DRIFTED --> STALE: constraints_changed
    STALE --> CONSISTENT: reinspected_no_drift
    STALE --> DRIFTED: reinspected_drift
    DRIFTED --> CONSISTENT: architecture_updated
    DRIFTED --> CONSISTENT: drift_accepted_as_change
    DRIFTED --> DRIFTED: drift_rejected_mission_created
    UNKNOWN --> UNREADABLE: unreadable_payload
    CONSISTENT --> UNREADABLE: unreadable_payload
    DRIFTED --> UNREADABLE: unreadable_payload
    STALE --> UNREADABLE: unreadable_payload
    UNREADABLE --> CONSISTENT: first_inspection
    UNREADABLE --> DRIFTED: first_inspection_drift
```

The second machine is `Repository.architecture_state`. `unreadable_payload` (fyq1648, owner Q368):
an assessment of a COMPLETED inspection found its stored payload corrupt (ValueError). Each such
failure counts on the repository (`unreadable_inspection_id`, `unreadable_attempts`, and one
`repository.unreadable` event each). A transient read error (OSError) is no assessment and no
count (Q403): the next pass reads it again. At `MAX_ATTEMPTS` (3) of the same inspection the
repository goes UNREADABLE and the worker's plan skips it until HEAD moves to a revision that is
inspected afresh, or until the project's constraints change (the capped row keeps the constraint
token it saw, and a change releases it for one new assessment); that assessment then leaves
UNREADABLE by `first_inspection` or `first_inspection_drift`.

The other triggers: `revision_moved`: HEAD SHA differs from
the last inspection's `revision` (checked cheaply from `.git/HEAD`, as `statusline` already
does). `constraints_changed`: a constraint was declared for the repository's project, so the
current assessment was made against a different set. `reinspected_drift`: the new inspection's
module graph or dependency set violates a CONFIRMED ARCHITECTURE/DECISION item
(context-and-knowledge §6). A drifted repository is left by a fix (`revision_moved`, then a
clean re-inspection) as well as by the drift proposal, which lands in Attention with three
actions: update the architecture knowledge, accept as intended change, or create a mission to
fix the code (P6; not fired before).

The four assessment edges (`first_inspection`, `first_inspection_drift`,
`reinspected_no_drift`, `reinspected_drift`) are guarded (p4-design-gate §5): each is taken
only on a COMPLETED inspection of this repository (whose revision is the one recorded), and only
when its findings say what the edge says — so no path can record drift that the findings do not
show, or its absence when they do.

---

## 11. KnowledgeItem

```mermaid
stateDiagram-v2
    [*] --> CANDIDATE
    CANDIDATE --> CONFIRMED: confirm
    CANDIDATE --> RETRACTED: reject
    CONFIRMED --> SUPERSEDED: superseded
    CONFIRMED --> RETRACTED: retract
    CONFIRMED --> EXPIRED: validity_ended
    EXPIRED --> CONFIRMED: revalidated
    SUPERSEDED --> [*]
    RETRACTED --> [*]
```

- `confirm`: explicit user action, or automatic when `origin = explicit`, or for a LESSON corroborated by two distinct missions (as built, `CORROBORATION = 2` in `core/application/knowledge.py`; the `autoconfirm_threshold` rule below is not built), or when
  `confidence ≥ autoconfirm_threshold` and the type is FACT/ENTITY from an EXTRACTED source
  (today's `memory_lessons_autoapprove`, generalised; the switch defaults to 0 = off).
  PREFERENCE never auto-confirms, even with the switch on; STANDARD never auto-confirms
  from inferred sources.
- `superseded`: a newer CONFIRMED item with `supersedes_id = this` → sets `valid_until`,
  `superseded_by_id`. Superseded items are excluded from context by default and shown as history.
- Staleness is a flag (`stale = now > stale_after` or anchor revision moved), not a state; stale
  items are down-ranked and labelled in context packages rather than dropped.

---

## 12. Device and ExecutionNode

```mermaid
stateDiagram-v2
    [*] --> PAIRING
    PAIRING --> ACTIVE: code_redeemed
    PAIRING --> [*]: code_expired
    ACTIVE --> REVOKED: revoke
    REVOKED --> [*]
```

```mermaid
stateDiagram-v2
    [*] --> ONLINE
    ONLINE --> GRACE: heartbeat_missed
    GRACE --> ONLINE: heartbeat
    GRACE --> OFFLINE: grace_elapsed
    OFFLINE --> ONLINE: reconnect
    ONLINE --> RETIRED: retire
    OFFLINE --> RETIRED: retire
```

Revocation closes the device's live SSE streams in the same request. Host sleep: the local node
goes GRACE when the OS suspends (missed heartbeats); on grace elapsed its RUNNING executions
become LOST and are reconciled on wake.

---

## 13. Integration (merge-back of worktree results)

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> MERGING: task_verified
    MERGING --> MERGED: fast_forward_or_clean
    MERGING --> CONFLICT: conflict
    CONFLICT --> PENDING: conflict_task_done
    CONFLICT --> ABANDONED: user_abandons
    MERGED --> [*]
    ABANDONED --> [*]
```

The machine is held on `Task.integration_state` (domain-model §7.3), not on an entity of its
own. Only Core merges (executions have no rights to the main branch). CONFLICT sets the owning task
BLOCKED and creates a follow-up `code_change` task "resolve conflict" in the same plan (as built, neither: `record_merge` fires `conflict` on the task's integration machine and blocks the **mission**; the mission resumes through `retry_merge` / `conflict_task_done` when the user resolves it on the mission branch; no task is created).
`git_commit` on the main branch and `git_push` are separate action classes evaluated by policy
at MERGING time.

---

## 14. Event handling (consumer cursors)

Each outbox consumer (spawner, notifier, automation matcher, learning pass, inspector scheduler,
SSE fan-out) owns a row in `consumer_cursors(name, last_seq)`. A consumer processes events in
`seq` order, performs its side effect idempotently (keyed by `(consumer, event_seq)` in
`consumer_effects`), then advances its cursor. A crash re-delivers from the cursor; the effects
table makes re-delivery harmless. This is Munder Difflin's `cursor.json` plus Vicoa's
wake-and-requery, on one SQLite file.

A row that the reader cannot decode is a poison row. The consumer delivers every readable row
before it, then raises at the poison row and stops there; the cursor never moves past it, so no
row is skipped. A reader with no effects (SSE and REST replay) skips the row with a log line and
moves past it (`outbox.page_after`), so one bad row never ends a stream.

---

## 15. Migration run (one snapshot of the old app)

```mermaid
stateDiagram-v2
    [*] --> PLANNED
    PLANNED --> SNAPSHOTTING: snapshot_started
    SNAPSHOTTING --> SNAPSHOTTED: sources_recorded
    SNAPSHOTTED --> DRY_RUN: dry_run_started
    DRY_RUN --> DRY_RUN_PASSED: dry_run_passed
    DRY_RUN --> DRY_RUN_FAILED: dry_run_failed
    DRY_RUN_PASSED --> IMPORTING: import_started
    IMPORTING --> IMPORTED: import_finished
    IMPORTED --> VERIFYING: verification_started
    VERIFYING --> VERIFIED: verification_passed
    VERIFYING --> FAILED: verification_failed
    VERIFIED --> CUTOVER_APPROVED: cutover_approved
    CUTOVER_APPROVED --> CUT_OVER: cut_over
    IMPORTED --> ROLLED_BACK: rolled_back
    VERIFIED --> ROLLED_BACK: rolled_back
    FAILED --> ROLLED_BACK: rolled_back
    CUT_OVER --> ROLLED_BACK: rolled_back
    DRY_RUN_FAILED --> [*]
    ROLLED_BACK --> [*]
```

The states and moves are those of legacy-context-migration.md §6. `SNAPSHOTTING` lasts while the
run's source records are written; a run stopped there is finished by running it again. There is no
edge from it to a failed state: a snapshot with a missing or altered copy is refused before the
first record is written.
