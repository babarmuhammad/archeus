# PV-23 research note: Archeus states against the seven A2A task states

Card fyq1321. Phase A1 (V2 research). Kind: research and design only. No code, no test runs, no network, no V2 production work is authorised by this note.

Checkout for every file:line below: worktree `D:\archeus-worktrees\pv20-fyq1321` at base `b6022071` (checked at start: `git rev-parse --short HEAD` printed `b6022071`). Every path is relative to that worktree root. Not `D:\Archeus`.

Scope: the states Archeus uses for Mission, Task and Execution (the three entities the PV-23 row names), plus Approval, Verification and Plan where the input-required rule reads them. Session, Idea, Automation and the rest are outside PV-23.

Relation to the existing note: `docs/research/2026-12-pv23-state-vocabulary-design-note.md` (revision 2) was written against checkout `pv20-int36` at `aea88f21`. Its `states.py` line numbers still match this base. Its `entities.py` and `manager.py` line numbers do not (see section 9). This note re-anchors everything at `b6022071`.

## 1. Sources read

- PV-23 row: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:506`. It asks for the comparison with the seven names, the gaps named, and terminal refusal of edits.
- Research change 7: `docs/research/2026-12-agent-coordination-research.md:65`. Names: SUBMITTED, WORKING, INPUT_REQUIRED, COMPLETED, FAILED, CANCELED, REJECTED. AUTH_REQUIRED is left out with no reason given.
- A2A source (research F10): `docs/research/2026-12-agent-coordination-research.md:44-45`. It lists eight names (the seven plus AUTH_REQUIRED) and says "Terminal tasks accept no new messages. Results belong in artifacts." It gives no definition of any state and does not say which states are terminal.
- A2A transport: `docs/research/2026-12-agent-coordination-research.md:75`. Do not adopt A2A as transport. Only the state names are borrowed.
- Owner decisions index: `docs/research/2026-12-v2-owner-decisions-index.md:79-98` (PV23-Q1 to Q10 and PV23-N1 to N6), and the open rows R63-01, R63-03, R63-04, R63-06 (lines 451-456), PV28C-Q6 (line 473), PV24-Q2 and PV24-Q8 (lines 257, 263). The index says a recommendation is not a decision. None of the PV23 rows records an owner answer.
- Seam audit: `docs/research/2026-12-v2-seam-audit.md`. Row S1 (`:48`): attention items have no id and no version. Row S18 (`:65`): the Task machine has PAUSED and SKIPPED but no REJECTED. The seam audit does not describe the V2-to-V1 transport in detail. The routes it cites are in `archeus/api/routes.py`. The attention feed is the read the input-required rule needs (section 7).
- Code: `archeus/core/domain/states.py`, `archeus/core/domain/entities.py`, `archeus/core/application/attention.py`, `archeus/infra/db/writer.py`, `archeus/core/domain/events.py`, `archeus/core/execution/manager.py`, `archeus/core/application/executions.py`.

## 2. State sets in code (all at b6022071)

| Machine | States | Count | Edge table | State field | Class |
|---|---|---|---|---|---|
| Mission | CREATED, UNDERSTANDING, CONTEXT_GATHERING, REASONING, PLANNING, APPROVAL_REQUIRED, APPROVED, EXECUTING, VERIFYING, REVIEWING, BLOCKED, PAUSED, RESUMED, FAILED, REPLANNING, COMPLETED, CANCELLED | 17 | `archeus/core/domain/states.py:77-118` | `archeus/core/domain/entities.py:922` | `entities.py:853` |
| Task | PENDING, READY, ROUTING, RUNNING, AWAITING_APPROVAL, PAUSED, VERIFYING, BLOCKED, SUCCEEDED, FAILED, SKIPPED, CANCELLED | 12 | `states.py:133-162` | `entities.py:1155` | `entities.py:1102` |
| Execution | INTENT, STARTING, RUNNING, AWAITING_APPROVAL, PAUSING, PAUSED, HANDING_OFF, STOPPING, LOST, ABANDONED, ENDED_OK, ENDED_ERROR, ENDED_KILLED, ENDED_HANDOFF, ENDED_REJECTED | 15 | `states.py:163-207` | `entities.py:1277` | `entities.py:1188` |
| Plan (input to Mission) | DRAFT, PROPOSED, APPROVED, REJECTED, SUPERSEDED | 5 | `states.py:123-132` | `entities.py:1048` | `entities.py:1002` |
| Verification (read by the rule) | PENDING, RUNNING, AWAITING_HUMAN, ERROR, PASSED, FAILED | 6 | `states.py:231-243` | `entities.py:1465` | `entities.py:1419` |
| Approval (read by the rule) | PENDING, APPROVED, REJECTED, EXPIRED, SUPERSEDED, CONSUMED | 6 | `states.py:217-230` | `entities.py:2178` | `entities.py:2139` |

Terminal sets come from `states.terminal()` (`states.py:426-428`), which is every `X -> END` edge with no trigger. Terminal per machine: Mission COMPLETED, CANCELLED (`states.py:116-117`). Task SUCCEEDED, FAILED, SKIPPED, CANCELLED (`:158-161`). Execution ABANDONED, ENDED_OK, ENDED_ERROR, ENDED_KILLED, ENDED_HANDOFF, ENDED_REJECTED (`:201-206`). Plan SUPERSEDED, REJECTED (`:130-131`). Verification PASSED, FAILED (`:241-242`). Approval REJECTED, EXPIRED, SUPERSEDED, CONSUMED (`:226-229`).

The state field is validated against the machine's state list (`entities.py:159-166`). An unknown state is refused.

Core has no state named after any A2A name. A search of `archeus/` and `tests/` for input-required, INPUT_REQUIRED, AUTH_REQUIRED, rejected-as-A2A and `a2a` finds only a docstring at `tests/v1/unit/test_v2_seams_pin.py:158`. A search of `archeus/` for `display_state`, `display_value` and `input_required` finds nothing. So no display mapping exists in code today.

Events: each state move emits `<machine>.state_changed` (`archeus/core/domain/events.py:24` mission, `:35` plan, `:38` task, `:40` execution, `:74` approval, `:83` verification). The transition reason is kept in the event payload, not on the row.

## 3. Mapping: Mission

Kind: exact = same meaning, lossy = closer name but meaning lost, none = no A2A name, no = wrong to map. A2A meanings are judged on the names only, because F10 gives no definitions (UNKNOWN beyond the names).

| Archeus state | Edges (states.py) | Terminal | Closest A2A | Match | What is lost in the mapping |
|---|---|---|---|---|---|
| CREATED | in 78; out 79, 112 | no | submitted | exact (name) | none |
| UNDERSTANDING | in 79, 102; out 80, 81 | no | working | lossy | the four steps before planning all show as working; the exit to BLOCKED (81) is not visible in the state |
| CONTEXT_GATHERING | in 80; out 82 | no | working | lossy | step identity |
| REASONING | in 82; out 83, 84, 86 | no | working | lossy | challenge (84) and plan denial (86) both leave to BLOCKED |
| PLANNING | in 83, 91; out 87, 88, 89 | no | working | lossy | a plan that needs approval leaves to APPROVAL_REQUIRED (87); the planning question is read from `planning_blocked` (attention.py:84-90), not from the state |
| APPROVAL_REQUIRED | in 87, 104; out 90, 91, 92 | no | input-required (derived) | lossy | the state says "waiting", not "waiting on the user"; needs the pending Approval row (states.py:218-223; attention.py:64-70). Reject (92) goes to CANCELLED, not to rejected |
| APPROVED | in 88, 90, 105; out 93 | no | working | lossy | granted and not yet dispatched |
| EXECUTING | in 93, 101; out 94-98 | no | working | lossy | whether an Execution waits for approval sits on the Execution row |
| VERIFYING | in 94; out 107, 108, 109 | no | working | lossy | awaiting_human_acceptance (109) goes to BLOCKED, not here |
| REVIEWING | in 107; out 110, 111 | no | working | lossy | none extra |
| BLOCKED | in 81, 84, 86, 95, 106, 109; out 99, 113 | no | input-required or working (derived) | lossy | six different causes (clarification, challenge, plan denial, block, replan budget, human acceptance) under one state. The read in attention.py:84-100 decides: input-required when a planning item or a no_resource item (attention.py:91-100) lists the mission, or its Verification is AWAITING_HUMAN or ERROR holding the mission (attention.py:71-75) |
| PAUSED | in 96; out 100, 114 | no | none | no | a user choice. Mapping it to working hides that; it must never map to input-required |
| RESUMED | in 99, 100; out 101, 102 | no | working | lossy | transient step |
| FAILED | in 97; out 103 (replan), 115 (cancel) | no (open) | failed (terminal in A2A) | no | Core FAILED is not terminal. Mapping it to failed closes a mission that can still replan. Shown as working with reason "replan pending" (PV23-Q4, index line 86) |
| REPLANNING | in 98, 103, 108, 111; out 104, 105, 106 | no | working | lossy | replan budget exhaustion leaves to BLOCKED (106) |
| COMPLETED | in 110; end 116 | yes | completed | exact | none |
| CANCELLED | in 89, 92, 112-115; end 117 | yes | canceled | lossy | reject (92) also ends here. The reason ("rejected") is in the event payload (events.py:24), not on the row; the row alone says canceled |

## 4. Mapping: Task

| Archeus state | Edges (states.py) | Terminal | Closest A2A | Match | What is lost in the mapping |
|---|---|---|---|---|---|
| PENDING | in 134; out 135, 136, 154 | no | submitted | lossy | waiting on dependencies is not shown |
| READY | in 135, 142, 145, 147, 151, 153; out 137, 155 | no | submitted | lossy | READY is also reached again after a retry (147 from RUNNING, 151 from VERIFYING) and after approval (142). After a retry the task is not "just submitted" |
| ROUTING | in 137; out 138-140 | no | working | lossy | a route can block (139) or ask for approval (140) |
| RUNNING | in 138, 145; out 141, 144, 146-149 | no | working | lossy | the Execution doing the work is not on the Task row |
| AWAITING_APPROVAL | in 140, 141; out 142, 143 | no | input-required (derived) | lossy | needs the pending Approval row with this task id (states.py:218-223; attention.py:64-70). Rejection (143) goes to BLOCKED, not to a rejected end |
| PAUSED | in 144; out 145, 157 | no | none | no | a user choice; never input-required |
| VERIFYING | in 146; out 150-152 | no | working | lossy | none extra |
| BLOCKED | in 139, 143, 149; out 153, 156 | no | input-required or working (derived) | lossy | three causes under one state: no eligible resource (139), rejected approval (143), merge conflict (149). The attention feed has no task kind (attention.py:19 KINDS has none), so the read is at Mission level only |
| SUCCEEDED | in 150; end 158 | yes | completed | exact | none |
| FAILED | in 148, 152; end 159 | yes | failed | exact | none |
| SKIPPED | in 136; end 160 | yes | none | no | a skipped dependent is neither failed nor canceled. Mapping it to canceled is wrong. Open row R63-03 (index line 453) |
| CANCELLED | in 154-157; end 161 | yes | canceled | exact | none |

## 5. Mapping: Execution

| Archeus state | Edges (states.py) | Terminal | Closest A2A | Match | What is lost in the mapping |
|---|---|---|---|---|---|
| INTENT | in 164; out 165, 166, 167 | no | submitted | lossy | the process may still fail to start (166, 167) |
| STARTING | in 165, 171, 176; out 168, 169, 189 | no | working | lossy | none extra |
| RUNNING | in 168, 199; out 170, 173, 177, 181, 185, 196-198 | no | working | lossy | a handoff (177) or approval wait (170) can leave it |
| AWAITING_APPROVAL | in 170; out 171, 172, 194 | no | input-required (derived) | lossy | needs the pending Approval row with this execution id (states.py:218-223; attention.py:64-70). Rejection (172) ends ENDED_REJECTED; discard (194) ends ENDED_KILLED |
| PAUSING | in 173; out 174, 175, 190-192 | no | none | no | user or system pause in progress; never input-required |
| PAUSED | in 174; out 176, 193 | no | none | no | a user choice; never input-required |
| HANDING_OFF | in 177, 181; out 178, 182-184 | no | working | lossy | the continuation is a new Execution (executions.py:893-899) |
| STOPPING | in 175, 184, 185, 189, 190; out 195 | no | working | lossy | a stop in progress; the outcome is decided later |
| LOST | in 167, 169, 198; out 199, 200 | no | none | no | not terminal: it can be adopted back to RUNNING (199). Mapping it to failed is wrong |
| ABANDONED | in 166; end 201 | yes | failed | lossy | a spawn that never started; "failed" hides that no run happened |
| ENDED_OK | in 182, 191, 196; end 202 | yes | completed | exact | none |
| ENDED_ERROR | in 183, 192, 197; end 203 | yes | failed | exact | none |
| ENDED_KILLED | in 193, 194, 195, 200; end 204 | yes | canceled or failed, by stop reason | lossy | the name does not carry the outcome. The outcome is in `stop_reason` (table in section 6) |
| ENDED_HANDOFF | in 178; end 205 | yes | none | no | terminal only for this row. The work continues in the continuation (executions.py:893-899: the task and the mission do not move). A2A terminal here would close a live task |
| ENDED_REJECTED | in 172; end 206 | yes | rejected | exact (name) | none |

## 6. Execution ENDED_KILLED by stop reason

The stop reason list is `archeus/core/domain/entities.py:1075-1086` (15 values). It is validated at `entities.py:1196-1199` (Execution `_CHOICES`) and at `archeus/core/application/executions.py:738` (`stop()`).

| stop_reason | Set at (file:line, b6022071) | End state | Display value | Note |
|---|---|---|---|---|
| user | default of `stop()`, `archeus/core/application/executions.py:734` | ENDED_KILLED (via 193-195) | canceled | a person asked for the stop |
| estop | `archeus/core/execution/manager.py:807`; `executions.py:794` | ENDED_KILLED | canceled | emergency stop asked by a person |
| cancel | `manager.py:812` (mission ended); `manager.py:272`; `manager.py:959`, `:969` (when not disarmed) | ENDED_KILLED | canceled | the mission was cancelled |
| disarmed | `manager.py:268`, `:423`, `:471`; `manager.py:959`, `:969`, `:1194`, `:1393` (when disarmed) | ENDED_KILLED | failed (system) | the same reason is set by a user-driven disarm path too. Owner check PV23-Q7 |
| binding | `manager.py:290`, `:296`, `:462`, `:482`, `:508`, `:987`; `executions.py:286`, `:290`, `:296`, `:1258`, `:1499` | ENDED_KILLED | failed | the bound plan or harness changed |
| workspace | `manager.py:337`, `:341`, `:409`, `:436`, `:449` | ENDED_KILLED | failed | the task workspace could not be made |
| path_too_long | `manager.py:333` | ENDED_KILLED | failed | Git refuses the path; the mission waits for the user (index R63 and PV23-N2) |
| spawn | `manager.py:309`, `:314`, `:325`, `:499`, `:1290`, `:1364`; `refuse()` at `executions.py:346` | INTENT goes to ABANDONED (`executions.py:363`); other states go to ENDED_KILLED (`:366`) | failed | the end state depends on the source state. The note's earlier table listed only ENDED_KILLED |
| pause_timeout | `executions.py:831` | ENDED_KILLED (via PAUSING to STOPPING, states.py:175) | failed | a pause did not reach a boundary in time |
| policy_missing | `manager.py:1081` (via `_stop_account`) | ENDED_KILLED (not a HANDOFF_CAUSES value, `executions.py:838`, so no handoff) | failed | no resource policy to check the usage by |
| ceiling | `manager.py:1043` (via `_stop_account`); HANDOFF_CAUSES at `executions.py:838` | RUNNING: ENDED_HANDOFF (`manager.py:1004-1007`); other states: ENDED_KILLED | failed (killed case) | a RUNNING execution is handed off, not killed (PV23-N6) |
| limit | `manager.py:756` (via `_stop_account`); `manager.py:872` (request handoff) | RUNNING: ENDED_HANDOFF; other states: ENDED_KILLED | failed (killed case) | same as ceiling |
| pressure | `manager.py:746` (request handoff) | ENDED_HANDOFF | handed_off label | context handoff, not a kill |
| handoff_user | `executions.py:858` | ENDED_HANDOFF | handed_off label | the user asked for a fresh session |
| breaker | no setter in `archeus/core`. Listed in `manager.py:61` (`_NOW`) and read in `resources.py:627` (was :629 at b6022071) only | unknown | failed (by the existing note) | no code sets it. Owner-visible gap; code check Q7 |
| reconciled_kill | `archeus/core/application/executions.py:690` | LOST to ENDED_KILLED (states.py:200) | failed | no stop reason is set. Nobody asked; the execution was lost |

Counts at b6022071: canceled 3 (user, estop, cancel); handed_off 2 (pressure, handoff_user); failed 9 (disarmed, binding, workspace, path_too_long, spawn, pause_timeout, policy_missing, ceiling, limit) plus breaker (no setter); plus none (reconciled_kill). That is 15 values and the none case.

Conditional: PV-27 Decision 5 would add `resource` (`docs/research/2026-12-pv27-resource-gate-adr-draft.md:51`). Its end state is open (index R63-01, line 451). Not decided here.

## 7. A2A states with no Archeus equivalent

| A2A state | Archeus equivalent | What V2 would need to show it |
|---|---|---|
| INPUT_REQUIRED | none stored in any of the three machines. Derived only: Mission APPROVAL_REQUIRED or BLOCKED with an attention item; Task or Execution AWAITING_APPROVAL with a pending Approval; Mission BLOCKED with a planning or no_resource item; Verification AWAITING_HUMAN or ERROR holding the mission (attention.py:64-100) | a read of the attention feed and the pending Approval rows, plus a rule in V2 (or a display function in V1). The rule does not exist in code today. The feed items carry no id or version (seam audit S1, `:48`), so V2 cannot track an item across polls without a reference |
| REJECTED | Execution ENDED_REJECTED (`states.py:206`), Plan REJECTED (`:131`), Approval REJECTED (`:226`). Mission has no rejected: reject goes to CANCELLED (`:92`). Task has no rejected: rejection goes to BLOCKED (`:143`) | a rule that maps only the three machines that have a rejected end. Mission and Task rejection stay canceled or blocked, with the reason read from the Approval row (PV23-Q6) |
| AUTH_REQUIRED | not in the seven (change 7 drops it, F10 lists it). Nearest Core state: account health UNAUTHENTICATED (`states.py:288`, `:299`, `:300`) with attention reason `reauth` (`attention.py:22`) | nothing in PV-23. It is account sign-in, not a task state (PV23-Q2) |

Names with a direct equivalent: SUBMITTED, WORKING, COMPLETED, FAILED, CANCELED (see sections 3 to 5).

## 8. Transitions that differ

1. Mission FAILED is open. It can go to REPLANNING (`states.py:103`) or CANCELLED (`:115`). A2A failed is terminal (research F10 says terminal tasks accept no new messages). Mapping FAILED to failed would close a live mission.
2. Task FAILED is terminal (`:159`) but Mission FAILED is not (`:103`). The same name has two meanings. The mapping must be per machine, not per string.
3. Execution ENDED_HANDOFF is terminal (`:205`) but the work continues in a new Execution (`executions.py:893-899`). A2A terminal at Execution level is wrong. The A2A task is the Mission or the Task.
4. Execution LOST is not terminal (`:199`, `:200`). It can be adopted back to RUNNING. No A2A state matches it; mapping it to failed is wrong.
5. Task reject goes to BLOCKED (`:143`), not to a rejected end. Mission reject goes to CANCELLED (`:92`). Execution reject goes to ENDED_REJECTED (`:172`), a terminal. So "rejected" means three different transitions.
6. ENDED_KILLED is one terminal state for user stop, ceiling and binding. A2A has canceled and failed. The outcome sits only in `stop_reason` (section 6).
7. Mission BLOCKED is one state for six causes (section 3). The input-required meaning depends on an attention read, not on the state.
8. A RUNNING Execution with ceiling or limit goes to ENDED_HANDOFF, not ENDED_KILLED (`manager.py:1004-1007`; PV23-N6). So "limit" can end as handed_off, not failed.
9. Terminal refusal: the state machine refuses any non-edge (`archeus/infra/db/writer.py:305-306`) and any out-edge from a terminal state is absent, so state moves out of a terminal row are refused. But `Writer.update()` checks only that the state field is not in the update (`writer.py:232-234`). It does not check the current state. A non-state field of a terminal row can change. Terminal refusal is enforced by callers (`archeus/core/application/commands.py:496`, `archeus/core/application/conversation.py:920`, `:1013`, `:1151`), not by the writer. This is the gap in PV23-Q8.

## 9. Differences from the revision-2 note (`docs/research/2026-12-pv23-state-vocabulary-design-note.md`)

The `states.py` line numbers in that note match this base. The `entities.py` and `manager.py` line numbers do not:

| Item | Revision-2 note | This base (b6022071) |
|---|---|---|
| Mission state field | `entities.py:922` (re-anchored at 1c57ebfc, was: `entities.py:861`) | `entities.py:922` (class at `:853`) |
| Task state field | `entities.py:1155` (re-anchored at 1c57ebfc, was: `entities.py:1088`) | `entities.py:1155` (class at `:1102`) |
| Execution state field | `entities.py:1277` (re-anchored at 1c57ebfc, was: `entities.py:1210`) | `entities.py:1277` (class at `:1188`) |
| STOP_REASONS | `entities.py:1075-1086` (re-anchored at 1c57ebfc, was: `entities.py:1013-1026`) | `entities.py:1075-1086` |
| policy_missing setter | `manager.py:1030` (re-anchored at 1c57ebfc, was: `manager.py:945`) | `manager.py:1030` |
| breaker list | `manager.py:61` (`_NOW`; re-anchored at 1c57ebfc, was: `manager.py:57`) | `manager.py:61` (`_NOW`) |
| reconciled_kill | `executions.py:680-689` | `executions.py:690` |

Substance: the revision-2 note's section 3 lists `spawn` under ENDED_KILLED. At this base, `refuse()` sends an INTENT execution with `spawn` to ABANDONED (`executions.py:363`). Revision 2 is not wrong about the display (failed either way), but its end-state column is incomplete.

## 10. Recommendation

The mapping belongs at the V2 boundary. Archeus Core keeps its states and edges. The seven A2A names do not become stored states: that would add edges, a migration and a second lifecycle, against ADR-0050 §1 (`docs/architecture/decisions/ADR-0050.md:24-29`; revision-2 note section 5).

Two options:

- **Option 1: additive display field in V1.** Core computes `display_state` on API responses and attention items (PV23-Q9). Never in events or digests. One rule for every client. Trade-off: touches V1 API and needs a V1.x card with red tests first (revision-2 note section 9 tests 1 to 18). V2 depends on a V1 change.
- **Option 2: translate in the V2 adapter, V1 unchanged.** V2 reads the raw state and the attention feed and maps them in its own table (sections 3 to 5), with the input-required rule over attention and Approval rows. No V1 change, no migration, no edge change. Trade-off: each V2 client must repeat the rule or share the adapter, and the feed items have no stable id (seam audit S1). The mapping is then tested only in V2.

Recommended default: Option 2 for the V2 phase, with a test table that pins every row in sections 3 to 5. Revisit Option 1 in a V1.x card if a second client needs the same rule. Either option keeps the seven names in the card status file only (research change 7), not in Core.

Owner questions (each with a recommended default):

- **PV23-NEW-1. Which entity is the A2A task: the Mission or the Task?** Recommended default: Mission. It is the user-facing unit, the input-required rule reads it, and retries, handoffs and execution restarts do not end it. Task and Execution show as parts of the Mission's status.
- **PV23-NEW-2. Does an Execution end (ENDED_HANDOFF, LOST, ENDED_KILLED) ever end the A2A task?** Recommended default: no. Only Mission COMPLETED or CANCELLED, or Mission FAILED with no replan, ends it. Execution ends are shown as parts of the working status.
- **PV23-NEW-3. Mapping placement: Option 1 (V1 display field) or Option 2 (V2 adapter only)?** Recommended default: Option 2 for V2, V1 unchanged. Trade-off as in section 10.

Existing open rows that this note relies on, not repeated: PV23-Q1 (display or stored), Q3 (Mission BLOCKED), Q4 (Mission FAILED), Q5 (paused, lost, skipped), Q6 (reject), Q7 (ENDED_KILLED table, including `breaker`), Q8 (terminal `update()`), Q9 (where the value appears). The index shows these as recommendations, not decisions.

## 11. Not checked

- A2A state definitions and terminal set: not in the cited research (F10 gives names only). Every "exact" or "lossy" judgment is on the name only. Which A2A states are terminal: UNKNOWN from the research. No web access, so not checked against the spec.
- Whether a Mission in APPROVAL_REQUIRED always has a pending Approval row: not checked. The derived rule assumes it.
- Stop reasons `spawn` and `policy_missing`: setter lines were read, but the end state per source state was not traced through every caller.
- `breaker`: a grep of `archeus/core` found no setter. `archeus/infra`, `archeus/api` and `tests/` were not grepped for a setter.
- `Writer.update()` callers: the claim that no caller checks terminal state was not verified across all callers. Four caller-side terminal checks were found by grep (section 8, item 9).
- No test run. No check that the mapping rules in sections 3 to 5 match runtime behaviour.
- `docs/architecture/state-machines.md` was not read. The diagrams may differ from `states.py`.
- The revision-2 note's section 3 counts (16 values with `resource`) and PV-27's `resource` end state: conditional only, not decided.

Denials: none. No tool call was denied.

## Open design gaps (Codex r68, 2026-12-10)

Source: `D:\Archeus\.collab\reviews\CODEX-REVIEW-design-v2-r68-state-vocab.md` (VERDICT: CHANGES, three rows) and `D:\Archeus\.collab\runs\triage-codex-design-v2-r68.md` (all three rows confirmed). Cite check at base `0161ce69` (card fyq1348): every cite named in the three rows held; no correction needed. Each entry below is a proposal for the owner. Nothing here is decided, and no state, edge, display rule or open question is changed. The design note carries "(see Open design gaps r68-N)" tags after the sentences these gaps contradict.

1. **r68-1. Mission FAILED is not terminal in Core (P1; sections 3 and 10, `:59`, `:180`).** Section 3 and the PV23-NEW-2 recommendation in section 10 allow an A2A terminal failure for Mission FAILED with no replan. Core still lets FAILED move on: FAILED to REPLANNING (`archeus/core/domain/states.py:103`) and FAILED to CANCELLED (`:115`). A failure published on FAILED can later be reopened by a replan.
   PROPOSED: publish no terminal A2A failure from Mission FAILED unless a separately authorised Core finalisation semantics exists. Owner to change the parked Q123 recommendation (PV23-NEW-2, `D:\Archeus\.collab\runs\owner-questions-r55.md:1443`) to COMPLETED or CANCELLED only, and remove the FAILED condition from section 10. Not applied here.

2. **r68-2. PLANNING and REPLANNING show as working while a planner question waits (P1; section 3, `:50` and `:60`).** Section 3 maps both states to working unconditionally. A planner clarification or denial holds the mission in its state with `planning_blocked` set and no state change (`archeus/core/application/planning.py:100-110`; `_block` at `:53-57` writes only the field). `docs/architecture/state-machines.md:226-230` says these states wait in place, and the attention read lists the question (`archeus/core/application/attention.py:84-90`). An adapter that follows the table reports working while the user must answer.
   PROPOSED: an open mission-linked question (the attention item carrying the mission id, from `planning_blocked`) maps to input-required and takes precedence over working for PLANNING and REPLANNING. Codex also asks for the same precedence in design-note section 2a and in the mapping tests.

3. **r68-3. ENDED_REJECTED also covers expired and superseded approvals (P2; section 5, `:99`).** Section 5 maps ENDED_REJECTED to rejected as exact. `approval_answered` ends an execution in ENDED_REJECTED when its approval is REJECTED, EXPIRED or SUPERSEDED alike (`archeus/core/application/executions.py:943-954`). The Task then fails with `failure_class: rejected` (`executions.py:706-709`; `docs/architecture/p11-design-gate.md:253`). An approval timeout or replacement therefore reads as an explicit "no".
   PROPOSED: mark the ENDED_REJECTED mapping lossy. Tell REJECTED, EXPIRED and SUPERSEDED apart through the linked Approval row, and define a display reason for each (rejected, expired, superseded).
