# PV-28 mission cards and PV-24 claim-by-lock board: design note

Date: 2026-12-02. Status: design note only. No code, no tests, no schema change in this note.
Plan rows: PV-28 and PV-24 in `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`.
Inputs: `docs/research/2026-12-agent-coordination-research.md` (findings F5, F10; changes 4, 5, 7, 9),
the V1 domain code, and the coordinator's card format in `.collab/QWEN-CARD-T-2249.md`.

Fact marks used below:

- **PINNED path:line** means the fact was read in that file at pv20-int35 = `21d791fc`; code citations last checked there, docs head `dc5cda88`. Earlier cites were taken at commit `661d67ea` (branch
  `archeus-v1-rearchitecture`). Paths are repo-relative.
- **INFERRED** means a reasoned reading that was not checked by running code or by a test.
- **NEW** means the field or rule does not exist yet and this note proposes it.

## 1. What a mission card is

A mission card is one Task rendered as a self-contained work order. It holds everything a builder
(a Core execution, an external agent, or a human) needs to do the task without reading the whole
conversation: the objective, the expected output, what it may touch, the acceptance checks, the
base revision it was cut from, how to verify it, and who reviews it.

The coordinator's card format (PINNED `.collab/QWEN-CARD-T-2249.md`, header and first fields) is:

```
### T-2249 · <title>
owner: qwen · status: ready
auth: <what the actor may do>
scope: <files or area it may change, and what is off limits>
accept: <what must be true when it is done>
verify: <command or check that proves it>
review: <who or what reviews it before merge>
notes: <free text>
```

A card is not a new entity. In V2 it is a view over `Task` (plus the mission and plan around it).
The point of the card is the shape of the contract, not a new store. This follows the research
note (F6, change 10): pass references, not copies.

## 2. Field map: card field to Archeus field

Status legend: **exists** = a field already holds this; **partial** = it holds part of it;
**NEW** = add it; **none** = no field, and this note does not propose one.

| Card field | Archeus field today | Status |
|---|---|---|
| id / header (`T-2249`) | `Task.key` (plan-local key) and `Task.id` | exists (PINNED entities.py:1057, 1054) |
| title | `Task.title` | exists (PINNED entities.py:1058) |
| owner | nothing on `Task`. The running `Execution` names the task (`Execution.task_id`, PINNED entities.py:1138), but nothing records a claim | **NEW**: `Task.claimed_by` (see §6) |
| status | `Task.state` (PINNED entities.py:1088; machine states.py:133-160) | exists, map to A2A names in §4 |
| auth | `Task.action_classes` (PINNED entities.py:1061) and `Task.capabilities_required` (PINNED entities.py:1068). The policy check reads them through `authorization.task_items` (PINNED authorization.py:150) | exists |
| scope (may touch) | `Task.touches` (PINNED entities.py:1072), `Task.workspace_mode` (PINNED entities.py:1071), `Task.boundaries` (PINNED entities.py:1067) | partial: see §5 |
| scope (must not touch) | `Task.boundaries` is free text (a tuple of strings) | partial; the "off limits" list has no structure |
| objective | `Task.objective` (PINNED entities.py:1065) | exists |
| expected output | `Task.expected_output` (PINNED entities.py:1066) | exists |
| accept | `Task.acceptance`, a tuple of `{text, check: automatic|human}` (PINNED entities.py:1079; check enforced at entities.py:1101-1105) | exists |
| verify (the command) | no field. Acceptance `check: automatic` says that a check is automatic, not which command runs it | **NEW**: `Task.verify_command` (§3) |
| review (the gate) | no per-task field. `Review` is a row (PINNED entities.py:1412), and the mission machine has REVIEWING (PINNED states.py:110, `('REVIEWING', 'COMPLETED', 'accepted')`), but both work at mission level | **NEW**: `Task.review_gate` (§3) |
| base revision | `Execution.seed_revision` (PINNED entities.py:1197) is written once per execution, "the only base any later step may use". `Mission.integration_base` (PINNED entities.py:859) is the mission branch's fork point. `Task` has no base field | **NEW**: `Task.issued_base_revision`, write-once when the card is issued, kept apart from the execution seed (§5.1) |
| depends on | `Task.depends_on`, a tuple of task keys (PINNED entities.py:1060; checked by name at entities.py:1094-1095 and mapped to keys at work.py:262-269) | exists |
| notes | none on `Task`. `Feedback` (PINNED entities.py:1447) is user feedback, not a working note | none: keep notes out of the card; see owner question 9 |
| estimate | `Task.estimate` 1-5 (PINNED entities.py:1080) | exists (not a card field, useful for triage) |

Plan-level context the card also needs and that already exists: `Mission.requirements` and
`Mission.constraints` (PINNED entities.py:823-824, the `Mission` class at entities.py:799), `Plan.serialised`
edges added by Core with `{task, after, because}` (PINNED entities.py:981-982 and check at 999-1001),
and `Plan.coverage`, which says which tasks serve which requirement (PINNED entities.py:974).

## 3. New fields on Task

All new fields are proposed for `Task`. Each one needs a migration test (see §10).

| Field | Type | Frozen in plan version? | Default for old rows | Why |
|---|---|---|---|---|
| `verify_command` | str, `None` allowed | yes (it is part of the dispatch contract, as `expected_output` is) | `None`: no command, so the card says "none" | the card's verify line; a check that a reader can run |
| `review_gate` | one of `none`, `evaluator`, `human` | yes | `none` | the card's review line; `evaluator` ties to PV-26 |
| `issued_base_revision` | commit id or `None` | **no**: write-once when the card is issued; no update path; kept out of the plan digest only by the canonicalisation in §3.1 (PROPOSED), not by declaration | `None` | immutable base the stale check compares against |
| `claimed_by`, `claimed_at` | ref to an execution or principal, timestamp | no (runtime state) | `None` | the claim (§6) |

Adding a field to `Task._FROZEN` (PINNED entities.py:1050-1053) changes what a plan version binds to.
This is the reason for the default values: an existing plan version must keep its meaning after the
migration. INFERRED: the plan digest (`Plan.digest`, PINNED entities.py:970) covers task contract
fields; confirm before adding frozen fields.

### 3.1 Digest canonicalisation (PROPOSED; Codex review finding 3)

Checked at archeus-int35 4b5e7003 (the pins in this note are older):

- `archeus/core/planning/validate.py:255-274` (`digest`) hashes every Plan field except `id`, `state`, `digest` (`_PLAN_SKIP`), and every Task field except `id`, `state`, `failure_class`, `plan_id` (`_TASK_SKIP`). It first resets `integration_state`, `merged_revision` and `conflicts` to defaults (`_TASK_RUNTIME`), and it omits `effort` when that is `None`, so a key added later does not move an old digest. PINNED.
- `archeus/core/application/authorization.py:196-198` (`intact`) recomputes that digest, and `:255` refuses a plan that fails it. PINNED.
- So a new Task field is hashed unless it is listed. The §3 statement that `issued_base_revision` is outside the digest is a declaration, not current behaviour. Issuing a card after plan `ready` would then make every approved plan fail `intact` (INFERRED from the two points above; not run).

Required changes (PROPOSED):

1. Runtime fields (`claimed_by`, `claimed_at`, `lease_until`, `issued_base_revision`) go into `_TASK_RUNTIME` with default `None`, as the P13 merge-back fields already are. They are reset, not dropped, so the key layout of stored digests does not change.
2. The new contract fields `verify_command` and `review_gate` are omitted from the hash while they hold their legacy defaults (`None`, and `none`), by the same rule as `effort`. A digest stored before the change then reproduces exactly (§10 test 1).
3. A test shows that a plan with an issued card still passes `intact` (§10 test 13).

Conflict to record (INFERRED): `docs/architecture/p8-design-gate.md:151` describes the digest as covering the task's contract fields, `depends_on` and `serialised`. The code hashes more than that. The owner decides whether the gate text or the code rule is corrected first (PROPOSED: correct the gate text to the code, then add the runtime exclusions).

## 4. Card states mapped to A2A task states (PV-23)

The A2A vocabulary (PINNED only as the research note's summary of the spec, F10:
SUBMITTED, WORKING, INPUT_REQUIRED, AUTH_REQUIRED, COMPLETED, FAILED, CANCELED, REJECTED;
terminal tasks accept no new messages). No mapping exists in the plan yet. The mapping below is a
proposal (INFERRED from the state names). Archeus task states are PINNED at states.py:133-160.

| Archeus `Task.state` | A2A state | Note |
|---|---|---|
| PENDING | SUBMITTED | waiting for dependencies (`deps_satisfied` moves it on, states.py:135) |
| READY | SUBMITTED | accepted, not started |
| ROUTING | WORKING | a resource is being chosen |
| RUNNING | WORKING | |
| VERIFYING | WORKING | checks running |
| AWAITING_APPROVAL | INPUT_REQUIRED | waits for a human decision (PINNED states.py: `action_needs_approval`) |
| BLOCKED | INPUT_REQUIRED (proposed) | covers no eligible resource, merge conflict and a rejected approval; owner question 1 |
| PAUSED | no equivalent | proposed: INPUT_REQUIRED, because resume is a user act; owner question 1 |
| SUCCEEDED | COMPLETED | |
| FAILED | FAILED | |
| CANCELLED | CANCELED | spelling only |
| SKIPPED | no equivalent | proposed: CANCELED with reason `skipped`; owner question 3 |
| (none) | REJECTED | Archeus has no REJECTED task state. A rejected approval goes to BLOCKED (PINNED states.py task table, `rejected`); owner question 2 |
| (none) | AUTH_REQUIRED | not used for tasks; account health is a separate machine (PINNED states.py `account_health`) |

Terminal rule. SUCCEEDED, FAILED, SKIPPED and CANCELLED have no outgoing edges in the table
(PINNED states.py: `_E` end markers in the task table). `lifecycle.fire` raises `IllegalTrigger`
when no edge exists (PINNED lifecycle.py:32-35 and :63-67). So "terminal refuses further edits" is
already the behaviour; the card only needs to show it (INFERRED).

Gaps the mapping names: A2A has no paused and no skipped; Archeus has no rejected. Mapping
Archeus to A2A must be lossy in both directions, so the card should show the Archeus state name,
with the A2A name beside it, never instead of it.

## 5. Base SHA and file-ownership scope

### 5.1 Base revision

Today:
- `Execution.seed_revision` is written once at first preparation and is the only base a later step
  may use (PINNED entities.py:1195-1197; the check is at executions.py:286-289, which refuses a
  process whose seed changed).
- `Mission.integration_base` and `integration_head` are the mission branch's fork point and head
  (PINNED entities.py:859-860). Mission verifications count only at that head.
- `Task.merged_revision` is set when a worktree task merges back (PINNED entities.py:1086).

Gap: the card says "base SHA it was cut from", but a `Task` has no base. The plan is frozen before
any execution exists, so a plan-time base is the wrong place: the same plan can be dispatched later,
after the branch has moved.

Proposal: two bases, kept apart.
- `Task.issued_base_revision` is the immutable base of the card. It is written once, when the card is
  issued (the mission head at issue, or the seed revision of a worktree task), and has no update
  path. A card prepared at H1 keeps H1 after the head moves.
- `Execution.seed_revision` is the execution seed: the runtime base of one run, written at dispatch,
  and the only base later steps may use (existing rule, PINNED entities.py:1197).

A claim is refused with state `STALE` when the issued base and the current head differ on a file the
task touches. The compare reads `issued_base_revision`, never the seed and never a value copied from
the current head. It runs before any runtime field (`claimed_by`, `claimed_at`, `seed_revision`) is
written, in the same writer transaction. So a card prepared at H1 and claimed at H2 is checked
against H1 and cannot pass just because H2 is current. This is research change 5 (STALE check) moved
from the prompt into the harness, which is what F3 asks for.

Rule for the stale check (proposal):
- At claim, diff the card's `issued_base_revision` against the current head.
- If the two differ and the task's `touches` overlap the files changed between them, refuse with
  STALE, write only the refusal event, and leave the task state READY.
- If nothing it touches changed, allow the claim, write the new seed from the current head, and
  record the issued base in the claim event. (Owner question 4 decides whether to allow this silent
  move.)
- If `touches` is empty (unknown scope), treat it as overlapping: refuse with STALE when the two
  heads differ at all. Empty scope is the gap named in §5.2.

### 5.2 File scope

Today `Task.touches` is a policy input and a serialisation input. `authorization.task_items` turns it
into the scope of a policy item (PINNED authorization.py:150-159; also used at authorization.py:471,
:547, :833). Overlap between tasks is already handled: `validate.serialise` (PINNED
`archeus/core/planning/validate.py:137`, called from `work.py:172`; D8 in PINNED
`docs/architecture/p8-design-gate.md:223`, §7.4) adds a dependency edge from the later task to the
earlier one when two tasks have no path between them and their `touches` may overlap. It records
`{task, after, because}` in `Plan.serialised`. Overlap is `validate.overlap`: equal, fnmatch either
way, or literal-prefix match for wildcard globs. So two independent tasks that both name `src/a.py`
are ordered, not refused.

Genuine gaps that remain (PINNED by reading `validate.py` and §7.4):
- Empty `touches` is skipped by `serialise` (§7.4: "Tasks with no `touches` are never serialised by
  this rule"), and `validate.problems` does not check `touches` at all. A task with unknown scope gets
  no ordering edge and no refusal, even when its action class writes.
- The policy check does not stop an execution from editing outside its `touches` (PINNED
  authorization.py:127-159 path). That stays the policy's job, as V1 does today.

Proposal:
- Reuse `validate.serialise` for overlap. Do not add a refusal for overlapping touches: it would
  change the D8 behaviour the owner already accepted.
- Add one check in `validate.problems`: a task with a write action class and empty `touches` is
  refused at plan validation, with its key named. This is the only new refusal in §5.2. Owner point still to confirm: §11 Q7(b).
- Glob overlap stays conservative (`src/**` and `src/a.py` overlap). A false overlap costs ordering,
  not correctness.

Limit: `touches` is a glob list, so the check is only as good as the globs written by the planner.
It does not stop an execution that edits outside its `touches`; that is the policy's job (PINNED
authorization.py:127-159 path), and it is V1 behaviour.

## 6. How a claim is taken

### 6.1 What V1 already does

- Every state change runs inside one writer transaction. The writer is one thread, one connection,
  `BEGIN IMMEDIATE` per command (PINNED archeus/infra/db/writer.py:1-5; archeus/infra/db/connection.py:20-21).
  Two commands cannot interleave their reads and writes.
- `dispatch_task` loads the task, refuses unless the mission is EXECUTING, and moves the task from
  READY through ROUTING to RUNNING, creating an `Execution` in INTENT before any process exists
  (PINNED work.py:324-345; the state guard raises `IllegalTrigger` at work.py:335). A second dispatch
  of the same task finds it no longer READY and is refused (INFERRED from the guard; the dispatch
  test for this is in §10).
- Dependency unblock exists. `ready_tasks` moves every PENDING task whose `depends_on` keys are all
  in the DONE set (SUCCEEDED or SKIPPED, PINNED work.py:53 and :306-322) to READY. The engine calls it
  in its loop (PINNED archeus/core/engine.py:270-271).

So, inside one Core process, "exclusive claim" and "auto-unblock" are already true for Core-run
tasks. PV-24 is not building them from nothing.

This holds only while no external claim exists. A claim is a field that leaves the task READY (§6.2), and Core's selection and dispatch do not read it (§6.3).

### 6.2 What is missing for a card board

The missing piece is a claim by something that is not the Core dispatch path: an external agent (a
Claude Code subagent, a Qwen worker) that takes a card, works in a worktree, and reports back. The
coordinator's file board does this today with files, which the research note lists as a pain
(duplicate work, no shared live board).

Proposal for V2 (not V1):
- A claim is a row, not a file. `Task.claimed_by` and `claimed_at` are set in the same writer
  transaction that moves the task to READY-with-claim, and only after the issued-base compare in §5.1
  passes (INFERRED: a new state is not needed, the claim is a field). A second claim finds `claimed_by` set and is refused with the holder's id.
- Claims carry a lease: `lease_until`, renewed by heartbeat. Without a lease, a crashed worker holds
  the card forever (deadlock). The lease length is owner question 8.
- Release: the holder releases on finish, or the lease expires and the task returns to READY with
  `claimed_by` cleared, and the old holder's report is refused as stale (its claim id no longer
  matches).
- Only the writer thread writes claims. External workers call a command; they do not write rows.

Why not a lock file: the single-writer guarantee holds only for rows the writer owns. A lock file
is a second source of truth, and it gives no atomic link to the task state. A row keeps the claim and
the state change in one commit.

For V1 nothing changes here. Core dispatch stays the only claim path until a V2 external lane needs
one.

### 6.3 One ownership guard for external claims and Core dispatch (PROPOSED; Codex review finding 2)

Checked at archeus-int35 4b5e7003 (PINNED): `archeus/core/engine.py:273` picks every task with `state == 'READY'` for admission and start. `archeus/core/application/work.py:324-357` (`dispatch_task`) checks the mission state, the plan version and the policy, and the task state only through `lifecycle.fire`. Neither reads a claim field. So a task claimed by an external worker and still READY is dispatched by Core on the next pass. Writer serialisation does not prevent this: the two writes are sequential, and each sees READY.

Proposed rule (PROPOSED; the owner confirms):

1. One guard, used by the external claim command, by `dispatch_task`, and by the READY selection in `engine.py:273`. A task is claimable or dispatchable only when `state == 'READY'` and `claimed_by` is `None`. The check and the write run in one `BEGIN IMMEDIATE` transaction (`archeus/infra/db/writer.py`).
2. The external claim sets `claimed_by` and `claimed_at`. The selection skips a claimed task. `dispatch_task` on a claimed task is refused, names the holder, and writes nothing.
3. A Core dispatch takes the same marker for the life of its Execution and releases it when the Execution ends, so an external claim cannot land on a running task. The release path needs its own test.
4. Test 14 (§10) covers the competition in both orders.

The guard arrives with the external claim row (V2). This note does not change V1 code.

## 7. Surfacing as Attention items

`attention.py` is a read over rows, not a store (PINNED attention.py:1-10). It lists items by kind:
`approval`, `verification`, `mission`, `knowledge`, `drift`, `automation`, `account` (PINNED
attention.py:19). A mission item is made from a BLOCKED or planning-blocked mission (PINNED
attention.py:76-94), with reason codes (`planning_blocked` kinds, `no_resource`).

A card that needs the user is a task in INPUT_REQUIRED (§4). Proposal, in order of cost:

1. Reuse the `mission` kind with a task ref and new reason codes: `card_stale` (STALE at claim),
   `card_merge_conflict`, `card_needs_review` (review gate `human`). No new kind.
2. Only if the owner wants cards listed apart from missions: add a `task` kind to `KINDS`.

Approvals already surface through the `approval` kind (PINNED attention.py:19 lists it; the
approval row is PINNED entities.py:2002). A task in AWAITING_APPROVAL appears there, so a card does
not need its own copy.

Clients (V2 only): the card view reads the same rows. No client keeps its own state.

## 8. What V1 must change first, and what is V2 only

### 8.1 V1 or V1.x (before any V2 client work)

1. PV-23 mapping, as a document (§4). No code.
2. New `Task` fields `verify_command`, `review_gate` (frozen, default None or `none`) with a
   migration test that old plan rows read back with the defaults.
3. `Task.issued_base_revision` written once at card issue (from `Mission.integration_head`, PINNED
   entities.py:860, or the worktree seed). The STALE compare against it runs in `dispatch_task`
   (work.py:324) before `Execution.seed_revision` is written.
4. Plan validation: refuse a write-class task with empty `touches` in `validate.problems`
   (work.py:169 path; owner point still to confirm, §11 Q7(b)). Overlap needs no change: `validate.serialise` (work.py:172) already orders it.
5. Reason codes `card_stale`, `card_merge_conflict`, `card_needs_review` in `attention.py` (no new
   kind unless owner question 9 says so).

### 8.2 V2 only

1. The claim row and lease for external workers (§6.2), and the command they call.
2. The card view in the clients (PV-28 "clients (card view)").
3. Any export of cards in A2A form. Research says do not adopt A2A transport (research §4); only the
   state names are borrowed.

Out of scope for both: a shared live board over the network, the experimental agent-teams feature,
and any automatic merge (the research note says the coordinator owns merges).

## 9. Risks

- **Silent file overlap.** `validate.serialise` only orders tasks that both name globs. An empty
  `touches` means "no scope", and today that is allowed (PINNED authorization.py:153 uses `None`
  for empty touches). Treat empty touches as "unknown", not "none": refuse write-class tasks with
  empty `touches` at plan validation (§5.2).
- **Stale base race.** Two claims read the same head; one merges; the other merges on a stale base.
  The check runs in the writer transaction at claim time, but the merge runs later. The merge needs
  the same check (INFERRED: the merge path is `Task.merged_revision`, PINNED entities.py:1086).
- **Lease deadlock.** A claim without a lease blocks a card forever. A lease that is too short gives
  two workers the same card. Owner question 8.
- **Frozen fields change plan meaning.** Adding frozen fields with a non-default value changes what
  existing plans are. Defaults must be the old behaviour (§3).
- **Mapping loss.** A2A has no paused or skipped; Archeus has no rejected. Reports in A2A terms lose
  information. Show Archeus names first (§4).
- **Reports are data.** A worker's report can carry instructions. The card's `verify_command` is
  run by Core, from a fixed field, never from report text (research change 8, PV-25).
- **Over-building the board.** Research says keep the file board until it hurts; the Core dispatch
  path already gives exclusive claims inside one process. Build the external claim only when an
  external lane needs it.
- **Auth is not file scope.** `action_classes` is the policy class; `touches` is a glob. Nothing
  checks that they agree. A card that says "docs only" with `action_classes` including `shell` is
  allowed today (INFERRED from the field definitions).

## 10. Acceptance tests

Each test names the behaviour, not the code. They go in `tests/v1/integration` (the existing
integration suite, using the `x.do(...)` helper seen in test_execution.py:78).

1. **Migration defaults.** A plan stored before the change reads back with `verify_command` None,
   `review_gate` `none`, and an identical plan digest. (Fails if a frozen field changes an old digest; §3.1 rule 2 makes it pass.)
2. **Verify command kept.** A task created with `verify_command` keeps it after reload, and it is
   shown on the card. A task with `None` shows "none", not an empty command.
3. **Exclusive dispatch.** Two `dispatch_task` calls on the same READY task: one returns an execution,
   the other raises `IllegalTrigger`, and exactly one `Execution` row exists.
4. **No double claim (V2).** Two claim commands on one card: one succeeds, the other is refused with
   the holder's id. The task state is unchanged by the refused call.
5. **Lease expiry (V2).** A claim whose lease passes returns the task to READY and clears
   `claimed_by`. The old holder's release afterwards is refused.
6. **Dependency unblock once.** Completing task A moves task B from PENDING to READY exactly once; a
   second `ready_tasks` call changes nothing (idempotent).
7. **Stale base refused.** A card issued at H1, claimed after H2 changed a file in its `touches`, is
   refused with STALE. The task state stays READY, `seed_revision` and `claimed_by` are not written,
   and the refusal event carries H1.
8. **Benign base move.** A card issued at H1, claimed after H2 changed only files outside `touches`,
   proceeds. The new seed is H2, and the claim event records the issued base H1.
9. **Touches overlap at plan time.** Two tasks with overlapping `touches` and no path between them:
   the stored plan has a `Plan.serialised` edge naming both keys (no refusal). A write-class task with
   empty `touches` is refused at plan validation, with its key named.
10. **A2A mapping is total.** Every value of the task state set maps to exactly one A2A name or is
    listed as "no equivalent" with a reason. A test reads `states.py` and fails on a new state that
    has no entry in the mapping table.
11. **Terminal refusal.** Any trigger from SUCCEEDED, FAILED, SKIPPED or CANCELLED raises
    `IllegalTrigger`.
12. **Attention reason codes.** A card in INPUT_REQUIRED with a human review gate appears as one
    `mission` item with reason `card_needs_review` and the task ref. No item for a card that is READY
    or RUNNING.
13. **Digest survives card issue (PROPOSED).** A plan that is `ready` still passes `intact` (`authorization.py:196-198`) after a card is issued (`issued_base_revision` written) and after a claim is taken.
14. **Claim versus dispatch (PROPOSED).** One READY, unclaimed task; one external claim and one `dispatch_task`, issued in either order: exactly one succeeds, the other is refused, one holder is recorded, and the refused call writes nothing.

## 11. Open owner decisions

1. **BLOCKED and PAUSED.** PARKED by the owner 2026-12-02: parked until V1.x (Claude's suggestion, owner chose it). Earlier text: Map both to INPUT_REQUIRED (user must act), or split BLOCKED: resource blocks as WORKING, merge conflicts and rejected approvals as INPUT_REQUIRED?
2. **REJECTED.** PARKED by the owner 2026-12-02: parked until V1.x (Claude's suggestion, owner chose it). Earlier text: Add a REJECTED task state, or keep the existing route (rejected approval goes to BLOCKED) and map nothing to A2A REJECTED?
3. **SKIPPED.** PARKED by the owner 2026-12-02: parked until V1.x (Claude's suggestion, owner chose it). Earlier text: Keep it as its own terminal state with no A2A name, or map it to CANCELED with reason `skipped`?
4. **Base revision.** DECIDED by the owner 2026-12-02: always refuse STALE and make the planner re-plan (the index gives no recommendation). Earlier text: Silent rebase when no touched file changed (§5.1), or always refuse STALE and make the planner re-plan?
5. **Verify command.** DECIDED by the owner 2026-12-02: acceptance checks only; the free-text verify command is not used (owner words "acceptance checks only"). Earlier text: One free-text command per task, or only acceptance criteria with `check: automatic`? Free text means the command must be a fixed allowlist to be safe.
6. **Review gate.** PARKED by the owner 2026-12-02: parked until V1.x (Claude's suggestion, owner chose it). Earlier text: Values `none`, `evaluator` (PV-26) and `human`: enough, or does the owner want per-task reviewers?
7. **Empty `touches`.** Two parts. (a) Overlapping touches: DECIDED by the owner 2026-12-02 as the serialisation edge (owner words; the answer is brief): tasks whose touches overlap are ordered by `validate.serialise` (`Plan.serialised`, p8 §7.4), not refused. (b) A write-class task with empty `touches`: STILL TO CONFIRM, not decided. The answer does not say whether it is refused at plan validation; the note recommends refusing (§5.2, §10 test 9). That refusal is a separate point from (a). Earlier text: Refuse a write-class task with empty `touches` at plan validation (recommended), or let it run with no scope check? Overlap itself stays serialised by `validate.serialise` (`Plan.serialised`, p8 §7.4); the owner decides only the empty-scope case.
8. **Lease length.** PARKED by the owner 2026-12-02: parked until V1.x (Claude's suggestion, owner chose it). Earlier text: How long a claim lasts without a heartbeat before it returns to READY.
9. **Attention kind.** DECIDED by the owner 2026-12-02: reuse the mission kind with new reason codes (matches rec). Earlier text: Reuse `mission` with new reason codes (recommended), or add a `task` kind?
10. **Notes.** PARKED by the owner 2026-12-02: parked until V1.x (Claude's suggestion, owner chose it). Earlier text: Keep a free-text notes field on the card, or leave working notes in the verification and review rows?

## 12. Notes on what was not checked

- The A2A state list is taken from the research note (F10), not from the spec page in this session.
- No test was run. Line numbers are from commit `661d67ea`; if the branch moves, re-pin them.
- The plan digest's coverage of task fields (§3) was not read in full; it is INFERRED.
- The `.collab` card format was read from its header and first fields only.
