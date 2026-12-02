# PV-28 mission cards and PV-24 claim-by-lock board: design note

Date: 2026-12-02. Status: design note only. No code, no tests, no schema change in this note.
Plan rows: PV-28 and PV-24 in `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`.
Inputs: `docs/research/2026-12-agent-coordination-research.md` (findings F5, F10; changes 4, 5, 7, 9),
the V1 domain code, and the coordinator's card format in `.collab/QWEN-CARD-T-2249.md`.

Fact marks used below:

- **PINNED path:line** means the fact was read in that file at commit `661d67ea` (branch
  `archeus-v1-rearchitecture`). Paths are repo-relative. Line numbers were taken from that commit.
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
| id / header (`T-2249`) | `Task.key` (plan-local key) and `Task.id` | exists (PINNED entities.py:908, 906) |
| title | `Task.title` | exists (PINNED entities.py:909) |
| owner | nothing on `Task`. The running `Execution` names the task (`Execution.task_id`, PINNED entities.py:974), but nothing records a claim | **NEW**: `Task.claimed_by` (see §6) |
| status | `Task.state` (PINNED entities.py:938; machine states.py:133-160) | exists, map to A2A names in §4 |
| auth | `Task.action_classes` (PINNED entities.py:912) and `Task.capabilities_required` (PINNED entities.py:919). The policy check reads them through `authorization.task_items` (PINNED authorization.py:127) | exists |
| scope (may touch) | `Task.touches` (PINNED entities.py:922), `Task.workspace_mode` (PINNED entities.py:921), `Task.boundaries` (PINNED entities.py:918) | partial: see §5 |
| scope (must not touch) | `Task.boundaries` is free text (a tuple of strings) | partial; the "off limits" list has no structure |
| objective | `Task.objective` (PINNED entities.py:916) | exists |
| expected output | `Task.expected_output` (PINNED entities.py:917) | exists |
| accept | `Task.acceptance`, a tuple of `{text, check: automatic|human}` (PINNED entities.py:929; check enforced at entities.py:954) | exists |
| verify (the command) | no field. Acceptance `check: automatic` says that a check is automatic, not which command runs it | **NEW**: `Task.verify_command` (§3) |
| review (the gate) | no per-task field. `Review` is a row (PINNED entities.py:1241), and the mission machine has REVIEWING (PINNED states.py:110, `('REVIEWING', 'COMPLETED', 'accepted')`), but both work at mission level | **NEW**: `Task.review_gate` (§3) |
| base revision | `Execution.seed_revision` (PINNED entities.py:1030) is written once per execution, "the only base any later step may use". `Mission.integration_base` (PINNED entities.py:739) is the mission branch's fork point. `Task` has no base field | **NEW**: `Task.base_revision` (§5) |
| depends on | `Task.depends_on`, a tuple of task keys (PINNED entities.py:911; checked by name at entities.py:944 and mapped to keys at work.py:263-276) | exists |
| notes | none on `Task`. `Feedback` (PINNED entities.py:1275) is user feedback, not a working note | none: keep notes out of the card; see owner question 9 |
| estimate | `Task.estimate` 1-5 (PINNED entities.py:930) | exists (not a card field, useful for triage) |

Plan-level context the card also needs and that already exists: `Mission.requirements` and
`Mission.constraints` (PINNED entities.py:682-741 range, the `Mission` class), `Plan.serialised`
edges added by Core with `{task, after, because}` (PINNED entities.py:841-842 and check at 858-859),
and `Plan.coverage`, which says which tasks serve which requirement (PINNED entities.py:834).

## 3. New fields on Task

All new fields are proposed for `Task`. Each one needs a migration test (see §10).

| Field | Type | Frozen in plan version? | Default for old rows | Why |
|---|---|---|---|---|
| `verify_command` | str, `None` allowed | yes (it is part of the dispatch contract, as `expected_output` is) | `None`: no command, so the card says "none" | the card's verify line; a check that a reader can run |
| `review_gate` | one of `none`, `evaluator`, `human` | yes | `none` | the card's review line; `evaluator` ties to PV-26 |
| `base_revision` | commit id or `None` | **no**: it is set at claim time, not at plan time (see §5) | `None` | stale-base check |
| `claimed_by`, `claimed_at` | ref to an execution or principal, timestamp | no (runtime state) | `None` | the claim (§6) |

Adding a field to `Task._FROZEN` (PINNED entities.py:901-904) changes what a plan version binds to.
This is the reason for the default values: an existing plan version must keep its meaning after the
migration. INFERRED: the plan digest (`Plan.digest`, PINNED entities.py:830) covers task contract
fields; confirm before adding frozen fields.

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
when no edge exists (PINNED lifecycle.py:32-35 and :92). So "terminal refuses further edits" is
already the behaviour; the card only needs to show it (INFERRED).

Gaps the mapping names: A2A has no paused and no skipped; Archeus has no rejected. Mapping
Archeus to A2A must be lossy in both directions, so the card should show the Archeus state name,
with the A2A name beside it, never instead of it.

## 5. Base SHA and file-ownership scope

### 5.1 Base revision

Today:
- `Execution.seed_revision` is written once at first preparation and is the only base a later step
  may use (PINNED entities.py:1027-1030; the check is at executions.py:279-284, which refuses a
  process whose seed changed).
- `Mission.integration_base` and `integration_head` are the mission branch's fork point and head
  (PINNED entities.py:739-740). Mission verifications count only at that head.
- `Task.merged_revision` is set when a worktree task merges back (PINNED entities.py:936).

Gap: the card says "base SHA it was cut from", but a `Task` has no base. The plan is frozen before
any execution exists, so a plan-time base is the wrong place: the same plan can be dispatched later,
after the branch has moved.

Proposal: `Task.base_revision` is written at claim time (not plan time), copied from
`Mission.integration_head` (or the seed revision of a worktree task). A claim is refused with state
`STALE` when the current head of the mission branch is not `base_revision`. This is research change
5 (STALE check) moved from the prompt into the harness, which is what F3 asks for.

Rule for the stale check (proposal):
- At claim, read the head the claim would build on.
- If it differs from the card's `base_revision` and the task's `touches` overlap with the files that
  changed between the two heads, refuse with STALE and do not change the task state.
- If nothing it touches changed, rebase the base silently and record the old base in the claim
  event. (Owner question 4 decides whether to allow the silent rebase.)

### 5.2 File scope

Today `Task.touches` is used only as a policy input. `authorization.task_items` turns it into the
scope of a policy item (PINNED authorization.py:127-136; also used at authorization.py:430, :501,
:732). A grep of `archeus/core` at this commit found no code that compares `touches` between two
tasks. So two tasks in one plan can name the same file, and nothing refuses it (PINNED by search,
INFERRED that this is the complete picture).

The plan validator already refuses bad plans before they are stored: `validate.problems` runs in
`work.propose_plan` (PINNED work.py:169). An overlap check belongs there.

Proposal:
- At plan validation, two tasks whose `touches` globs overlap must have a dependency edge between
  them (`depends_on` or a `Plan.serialised` edge). If not, the plan is refused with the two keys and
  the overlapping pattern. Core may add the edge itself, as it already does for `serialised`
  (PINNED entities.py:841-842, "dependencies Core added (D8)").
- Glob overlap is conservative: `src/**` and `src/a.py` overlap. Refusing on a false overlap is a
  safe failure; allowing a real one is not.

Limit: `touches` is a glob list, so the check is only as good as the globs written by the planner.
It does not stop an execution that edits outside its `touches`; that is the policy's job (PINNED
authorization.py:127 path), and it is V1 behaviour.

## 6. How a claim is taken

### 6.1 What V1 already does

- Every state change runs inside one writer transaction. The writer is one thread, one connection,
  `BEGIN IMMEDIATE` per command (PINNED infra/db/writer.py:1-5; infra/db/connection.py:20-21).
  Two commands cannot interleave their reads and writes.
- `dispatch_task` loads the task, refuses unless the mission is EXECUTING, and moves the task from
  READY through ROUTING to RUNNING, creating an `Execution` in INTENT before any process exists
  (PINNED work.py:318-329; the state guard raises `IllegalTrigger` at work.py:329). A second dispatch
  of the same task finds it no longer READY and is refused (INFERRED from the guard; the dispatch
  test for this is in §10).
- Dependency unblock exists. `ready_tasks` moves every PENDING task whose `depends_on` keys are all
  in the DONE set (SUCCEEDED or SKIPPED, PINNED work.py:53 and :300-316) to READY. The engine calls it
  in its loop (PINNED engine.py:260-261).

So, inside one Core process, "exclusive claim" and "auto-unblock" are already true for Core-run
tasks. PV-24 is not building them from nothing.

### 6.2 What is missing for a card board

The missing piece is a claim by something that is not the Core dispatch path: an external agent (a
Claude Code subagent, a Qwen worker) that takes a card, works in a worktree, and reports back. The
coordinator's file board does this today with files, which the research note lists as a pain
(duplicate work, no shared live board).

Proposal for V2 (not V1):
- A claim is a row, not a file. `Task.claimed_by` and `claimed_at` are set in the same writer
  transaction that moves the task to READY-with-claim (INFERRED: a new state is not needed, the claim
  is a field). A second claim finds `claimed_by` set and is refused with the holder's id.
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
approval row is PINNED entities.py:1798). A task in AWAITING_APPROVAL appears there, so a card does
not need its own copy.

Clients (V2 only): the card view reads the same rows. No client keeps its own state.

## 8. What V1 must change first, and what is V2 only

### 8.1 V1 or V1.x (before any V2 client work)

1. PV-23 mapping, as a document (§4). No code.
2. New `Task` fields `verify_command`, `review_gate` (frozen, default None or `none`) with a
   migration test that old plan rows read back with the defaults.
3. `Task.base_revision` written at dispatch, and the STALE refusal in `dispatch_task` (work.py:318).
   The mission branch head is `Mission.integration_head` (PINNED entities.py:740).
4. The touches overlap check in plan validation (`validate.problems` path, work.py:169).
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

- **Silent file overlap.** Glob overlap is only checked when both tasks name globs. An empty
  `touches` means "no scope", and today that is allowed (PINNED authorization.py:130 uses `None`
  for empty touches). The overlap check must treat empty touches as "unknown", not "none".
- **Stale base race.** Two claims read the same head; one merges; the other merges on a stale base.
  The check runs in the writer transaction at claim time, but the merge runs later. The merge needs
  the same check (INFERRED: the merge path is `Task.merged_revision`, PINNED entities.py:936).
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
   `review_gate` `none`, and an identical plan digest. (Fails if a frozen field changes an old digest.)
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
7. **Stale base refused.** A claim whose base differs from the mission head, on an overlapping file,
   is refused with STALE. The task state stays READY and nothing is written except the refusal event.
8. **Benign base move.** The same case with no overlapping files proceeds, and the event records the
   old base.
9. **Touches overlap at plan time.** Two tasks with overlapping `touches` and no edge between them:
   the plan is refused and names both keys. Empty `touches` is refused in the same way when the task
   has a write action class.
10. **A2A mapping is total.** Every value of the task state set maps to exactly one A2A name or is
    listed as "no equivalent" with a reason. A test reads `states.py` and fails on a new state that
    has no entry in the mapping table.
11. **Terminal refusal.** Any trigger from SUCCEEDED, FAILED, SKIPPED or CANCELLED raises
    `IllegalTrigger`.
12. **Attention reason codes.** A card in INPUT_REQUIRED with a human review gate appears as one
    `mission` item with reason `card_needs_review` and the task ref. No item for a card that is READY
    or RUNNING.

## 11. Open owner decisions

1. **BLOCKED and PAUSED.** Map both to INPUT_REQUIRED (user must act), or split BLOCKED: resource
   blocks as WORKING, merge conflicts and rejected approvals as INPUT_REQUIRED?
2. **REJECTED.** Add a REJECTED task state, or keep the existing route (rejected approval goes to
   BLOCKED) and map nothing to A2A REJECTED?
3. **SKIPPED.** Keep it as its own terminal state with no A2A name, or map it to CANCELED with reason
   `skipped`?
4. **Base revision.** Silent rebase when no touched file changed (§5.1), or always refuse STALE and
   make the planner re-plan?
5. **Verify command.** One free-text command per task, or only acceptance criteria with
   `check: automatic`? Free text means the command must be a fixed allowlist to be safe.
6. **Review gate.** Values `none`, `evaluator` (PV-26) and `human`: enough, or does the owner want
   per-task reviewers?
7. **Overlap rule.** Refuse an overlapping plan, or let Core add a serialisation edge automatically
   as it already does for other ordering (`Plan.serialised`)?
8. **Lease length.** How long a claim lasts without a heartbeat before it returns to READY.
9. **Attention kind.** Reuse `mission` with new reason codes (recommended), or add a `task` kind?
10. **Notes.** Keep a free-text notes field on the card, or leave working notes in the verification
    and review rows?

## 12. Notes on what was not checked

- The A2A state list is taken from the research note (F10), not from the spec page in this session.
- No test was run. Line numbers are from commit `661d67ea`; if the branch moves, re-pin them.
- The plan digest's coverage of task fields (§3) was not read in full; it is INFERRED.
- The `.collab` card format was read from its header and first fields only.
