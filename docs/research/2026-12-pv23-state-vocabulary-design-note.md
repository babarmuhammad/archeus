# PV-23 design note: state vocabulary for coordinated work (revision 2)

Checkout for every file:line in this note: `pv20-int36` at `aea88f21` (re-checked 2026-12-03). Earlier checkout `D:\archeus-worktrees\archeus-int36` at `d8f1f4ad` (the cited Core files are unchanged between the two). Not `D:\Archeus`. Every path is relative to that checkout. The cited Core files (`archeus/core/domain/states.py`, `archeus/core/domain/entities.py`, `archeus/core/domain/events.py`, `archeus/core/domain/actions.py`, `archeus/core/application/attention.py`, `archeus/core/application/executions.py`, `archeus/core/execution/manager.py`, `archeus/core/application/commands.py`, `archeus/core/application/conversation.py`, `archeus/infra/db/writer.py`) have no diff between `1b8c0945` and `d8f1f4ad`.

Status: design note only. No code, no test runs, no network, no account homes opened. Nothing in V2 production phases is authorised by this note. Core work (V1.x) needs its own card and red tests first.

## 1. Problem

Research change 7 (`docs/research/2026-12-agent-coordination-research.md:65`) adopts seven A2A task states for the card status file: SUBMITTED, WORKING, INPUT_REQUIRED, COMPLETED, FAILED, CANCELED, REJECTED. Its source, F10 (`...:44-45`), also lists AUTH_REQUIRED; change 7 drops it with no reason. The PV-23 row (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:502`) asks for a comparison with those names, the gaps named, and terminal refusal of edits.

Three facts shape the answer:

- No Core state carries an A2A name. A search of `archeus/` and `tests/` for input-required, INPUT_REQUIRED, AUTH_REQUIRED and a2a finds no such state name; the one `a2a` hit in `tests/` is a docstring at `tests/v1/unit/test_v2_seams_pin.py:158`.
- Core states are per machine, from one edge table (`archeus/core/domain/states.py:52-366`). "Waiting on the user" is not a stored state. It is derived from pending rows (`archeus/core/application/attention.py:61-115`).
- Terminal refusal holds for state moves only. `Writer.update()` does not read the state (`archeus/infra/db/writer.py:220-247` (was :218-246 at aea88f21)); callers check it (`archeus/core/application/commands.py:497` (was :481 at aea88f21), `archeus/core/application/conversation.py:1013` (`directive`: returns a "has ended ... nothing was changed" reply and writes nothing; reworded at 1c57ebfc, was: conversation.py:716 as a caller)).

Scope: Mission, Task and Execution, plus Approval, Verification and Plan, because the input-required rule reads them. Session, Idea, Automation and the rest are outside PV-23.

## 2. Every Core state, mapped

Edge numbers are lines in `archeus/core/domain/states.py`. "In" lists edges into the state, "out" edges out of it. Terminal means `terminal()` (`states.py:426-428`). Kind: `1:1` one A2A name for this state; `n:1` several Core states share the name; `derived` needs a row read; `ext` Archeus display label with no A2A name; `none` unmapped, reason given.

### 2a. Mission (17 states; initial CREATED `:78`; state field `archeus/core/domain/entities.py:855` (was :861 at aea88f21))

| Core state | In / out edges | Terminal | Display value | Kind |
|---|---|---|---|---|
| CREATED | in `:78`; out `:79, :112` | no | submitted | n:1 |
| UNDERSTANDING | in `:79, :102`; out `:80, :81` | no | working | n:1 |
| CONTEXT_GATHERING | in `:80`; out `:82` | no | working | n:1 |
| REASONING | in `:82`; out `:83, :84, :86` | no | working | n:1 |
| PLANNING | in `:83, :91`; out `:87, :88, :89` | no | working (see Open design gaps r68-2) | n:1 |
| APPROVAL_REQUIRED | in `:87, :104`; out `:90, :91, :92` | no | input-required, derived: a pending Approval row with this `mission_id` (`entities.py:2162` (was :2016 at aea88f21); `attention.py:64`) | derived |
| APPROVED | in `:88, :90, :105`; out `:93` | no | working | n:1 |
| EXECUTING | in `:93, :101`; out `:94, :95, :96, :97, :98` | no | working | n:1 |
| VERIFYING | in `:94`; out `:107, :108, :109` | no | working | n:1 |
| REVIEWING | in `:107`; out `:110, :111` | no | working | n:1 |
| BLOCKED | in `:81, :84, :86, :95, :106, :109`; out `:99, :113` | no | input-required when attention lists the mission (open planning question `attention.py:85-88`; no_resource `:89-96`) or its verification is AWAITING_HUMAN (`:71-80`); otherwise working, reason blocked | derived |
| PAUSED | in `:96`; out `:100, :114` | no | ext: paused | ext |
| RESUMED | in `:99, :100`; out `:101, :102` | no | working | n:1 |
| FAILED | in `:97`; out `:103, :115` | no | working, reason "replan pending" (gap, section 4) | n:1 |
| REPLANNING | in `:98, :103, :108, :111`; out `:104, :105, :106` | no | working (see Open design gaps r68-2) | n:1 |
| COMPLETED | in `:110`; out `:116` (terminal) | yes | completed | 1:1 |
| CANCELLED | in `:89, :92, :112, :113, :114, :115`; out `:117` (terminal) | yes | canceled; reason rejected when entered from an approval reject (`:92`) | n:1 |

### 2b. Task (12 states; initial PENDING `:134`; state field `entities.py:1104` (was :1088 at aea88f21))

| Core state | In / out edges | Terminal | Display value | Kind |
|---|---|---|---|---|
| PENDING | in `:134`; out `:135, :136, :154` | no | submitted | n:1 |
| READY | in `:135, :142, :145, :147, :151, :153`; out `:137, :155` | no | submitted | n:1 |
| ROUTING | in `:137`; out `:138, :139, :140` | no | working | n:1 |
| RUNNING | in `:138`; out `:141, :144, :146, :147, :148, :149` | no | working | n:1 |
| AWAITING_APPROVAL | in `:140, :141`; out `:142, :143` | no | input-required, derived: a pending Approval row with this `task_id` (`entities.py:2166` (was :2017 at aea88f21)) | derived |
| PAUSED | in `:144`; out `:145, :157` | no | ext: paused | ext |
| VERIFYING | in `:146`; out `:150, :151, :152` | no | working | n:1 |
| BLOCKED | in `:139, :143, :149`; out `:153, :156` | no | input-required when attention lists the task's mission (`attention.py:89-96`); otherwise working, reason blocked | derived |
| SUCCEEDED | in `:150`; out none (terminal `:158`) | yes | completed | 1:1 |
| FAILED | in `:148, :152`; out none (terminal `:159`) | yes | failed | 1:1 |
| SKIPPED | in `:136`; out none (terminal `:160`) | yes | ext: skipped | ext |
| CANCELLED | in `:154, :155, :156, :157`; out none (terminal `:161`) | yes | canceled | 1:1 |

### 2c. Execution (15 states; initial INTENT `:164`; state field `entities.py:1190` (was :1210 at aea88f21))

| Core state | In / out edges | Terminal | Display value | Kind |
|---|---|---|---|---|
| INTENT | in `:164`; out `:165, :166, :167` | no | submitted | n:1 |
| STARTING | in `:165, :171, :176`; out `:168, :169, :189` | no | working | n:1 |
| RUNNING | in `:168, :199`; out `:170, :173, :177, :181, :185, :196, :197, :198` | no | working | n:1 |
| AWAITING_APPROVAL | in `:170`; out `:171, :172, :194` | no | input-required, derived: a pending Approval row with this `execution_id` (`entities.py:2167` (was :2017 at aea88f21)) | derived |
| PAUSING | in `:173`; out `:174, :175, :190, :191, :192` | no | ext: paused | ext |
| PAUSED | in `:174`; out `:176, :193` | no | ext: paused | ext |
| HANDING_OFF | in `:177, :181`; out `:178, :182, :183, :184` | no | working, reason handing off | n:1 |
| STOPPING | in `:175, :184, :185, :189, :190`; out `:195` | no | working, reason stopping (ends ENDED_KILLED) | n:1 |
| LOST | in `:167, :169, :198`; out `:199, :200` | no | ext: lost | ext |
| ABANDONED | in `:166`; out none (terminal `:201`) | yes | failed (spawn failed) | n:1 |
| ENDED_OK | in `:182, :191, :196`; out none (terminal `:202`) | yes | completed | 1:1 |
| ENDED_ERROR | in `:183, :192, :197`; out none (terminal `:203`) | yes | failed | 1:1 |
| ENDED_KILLED | in `:193, :194, :195, :200`; out none (terminal `:204`) | yes | canceled or failed, by stop reason (section 3) | derived |
| ENDED_HANDOFF | in `:178`; out none (terminal `:205`) | yes | ext: handed_off (the work continues in the successor, `archeus/core/application/executions.py:891-899` (`record_handoff`, the continuation Execution; reworded at 1c57ebfc, was: successor at entities.py:1181-1182 [STALE at edfc3c2d: entities.py:1181-1182 is a failure_class check; no record_handoff in archeus/core/domain/entities.py])) | ext |
| ENDED_REJECTED | in `:172`; out none (terminal `:206`) | yes | rejected (see Open design gaps r68-3) | n:1 |

### 2d. Verification (6 states; initial PENDING `:232`; state field `entities.py:1421` (was :1379 at aea88f21))

| Core state | In / out edges | Terminal | Display value | Kind |
|---|---|---|---|---|
| PENDING | in `:232, :240`; out `:233, :237` | no | working (check not started) | n:1 |
| RUNNING | in `:233`; out `:234, :235, :236` | no | working | n:1 |
| AWAITING_HUMAN | in `:237`; out `:238, :239` | no | input-required, derived: attention verification item (`attention.py:71-80`) | derived |
| ERROR | in `:236`; out `:240` | no | working while Core retries (`:240`); input-required when it holds the mission (`attention.py:74-75`, `entities.py:1461` (was :1375 at aea88f21)) | derived |
| PASSED | in `:234, :238`; out none (terminal `:241`) | yes | completed | 1:1 |
| FAILED | in `:235, :239`; out none (terminal `:242`) | yes | failed | 1:1 |

### 2e. Approval (6 states; initial PENDING `:218`; state field `entities.py:2144` (was :2041 at aea88f21))

| Core state | In / out edges | Terminal | Display value | Kind |
|---|---|---|---|---|
| PENDING | in `:218`; out `:219, :220, :221, :222` | no | input-required (attention lists PENDING, `attention.py:64`) | 1:1 |
| APPROVED | in `:219`; out `:223, :224, :225` | no | working (granted, action not yet run) | n:1 |
| REJECTED | in `:220`; out none (terminal `:226`) | yes | rejected | n:1 |
| EXPIRED | in `:221, :224`; out none (terminal `:227`) | yes | canceled, reason expired | n:1 |
| SUPERSEDED | in `:222, :225`; out none (terminal `:228`) | yes | canceled, reason superseded | n:1 |
| CONSUMED | in `:223`; out none (terminal `:229`) | yes | completed (action executed) | n:1 |

### 2f. Plan (5 states; initial DRAFT `:124`; state field `entities.py:1007` (was :986 at aea88f21))

| Core state | In / out edges | Terminal | Display value | Kind |
|---|---|---|---|---|
| DRAFT | in `:124`; out `:125` | no | none: transient inside one transaction (`states.py:119-122`) | none |
| PROPOSED | in `:125`; out `:126, :127, :128` | no | working (waiting for the policy stage) | n:1 |
| APPROVED | in `:126`; out `:129` | no | working (approved, not yet executing) | n:1 |
| REJECTED | in `:127`; out none (terminal `:131`) | yes | rejected | n:1 |
| SUPERSEDED | in `:128, :129`; out none (terminal `:130`) | yes | canceled, reason superseded | n:1 |

## 3. Execution ENDED_KILLED by stop reason

ENDED_KILLED is reached four ways: `discarded` from PAUSED (`states.py:193`) or AWAITING_APPROVAL (`:194`), both through `refuse()` with the stop reason its caller passes (`archeus/core/application/executions.py:345-380`); `process_gone` from STOPPING (`states.py:195`, a stop always came first); and `reconciled_kill` from LOST (`states.py:200`, `archeus/core/application/executions.py:680-689`), which may carry no stop reason.

The list is `archeus/core/domain/entities.py:1075-1088` (was :1013-1026 at aea88f21) (STOP_REASONS: 15 values, not 17). Uncharged reasons: `archeus/core/application/executions.py:46-48`. Blocking reason: `:51`. Handoff causes: `:837`.

| stop_reason | Set at (file:line) | Display value | Why |
|---|---|---|---|
| user | default of `stop()`, `archeus/core/application/executions.py:734` (was :733 at aea88f21) | canceled | a principal asked for the stop |
| estop | `archeus/core/execution/manager.py:807` (was :723 at aea88f21); `archeus/core/application/executions.py:794` (was :793 at aea88f21) | canceled | emergency stop asked by a person |
| cancel | `archeus/core/execution/manager.py:812` (was :728 at aea88f21) (mission ended); also `:250`, `:874`, `:884` | canceled | the mission was cancelled |
| pressure | `archeus/core/execution/manager.py:739` (was :664 at aea88f21); read at `archeus/core/application/executions.py:870` | ext: handed_off | context handoff, not a kill; should not reach ENDED_KILLED |
| handoff_user | `archeus/core/application/executions.py:857` | ext: handed_off | the user asked for a fresh session |
| ceiling | `archeus/core/execution/manager.py:1043` (was :958 at aea88f21) | failed | account allocation reached |
| limit | `archeus/core/execution/manager.py:719 (was :637 at aea88f21), :787` | failed | provider refused for a limit |
| breaker | no literal setter found; listed at `manager.py:61` (was :57 at aea88f21) | failed | breaker-driven end; setter to confirm (Q7) |
| pause_timeout | `archeus/core/application/executions.py:830` | failed | a pause did not reach a boundary in time |
| binding | `manager.py:290 (was :268 at aea88f21), :274, :422, :442, :460, :902, :1099, :1240`; `executions.py:285, :1008` | failed | the bound plan or harness changed |
| disarmed | `manager.py:266` (`_first` disarm refusal; re-anchored at 1c57ebfc, was :246), `:394, :431, :874, :884, :1099, :1240` | failed (owner check, Q7) | system disarm, not a stop asked by a person |
| workspace | `manager.py:315, :319, :380, :409` | failed | the task workspace could not be made |
| path_too_long | `manager.py:333` (was :311 at aea88f21); blocking at `executions.py:52` (was :51 at aea88f21) | failed | Git refuses the path; the mission waits for the user |
| spawn | `manager.py:309 (was :287 at aea88f21), :292, :303, :422, :459, :1147, :1220` | failed | the harness did not start |
| policy_missing | `manager.py:1030` (was :945 at aea88f21) | failed | no resource policy to check the usage by |
| none (no stop reason) | `reconciled_kill`, `executions.py:680-689` | failed | nobody asked; the execution was lost and killed |

Counts: canceled 3 (user, estop, cancel); handed_off label 2 (pressure, handoff_user); failed 10 (ceiling, limit, breaker, pause_timeout, binding, disarmed, workspace, path_too_long, spawn, policy_missing); plus the none case. Total: 15 values and none.

**Conditional, not decided:** if PV-27 is accepted (its Decision 5 adds `resource` to `STOP_REASONS`, `docs/research/2026-12-pv27-resource-gate-adr-draft.md:51`), this table needs a `resource` row and the total above becomes 16 values. Its set-at site, display value and whether it counts as failed or canceled are for the owner to decide with PV-27.

## 4. Summary by A2A name, and the gaps

| A2A name | Core states that map (kind) |
|---|---|
| submitted | Mission CREATED; Task PENDING, READY; Execution INTENT (n:1) |
| working | Mission UNDERSTANDING, CONTEXT_GATHERING, REASONING, PLANNING, APPROVED, EXECUTING, VERIFYING, REVIEWING, RESUMED, REPLANNING, FAILED (reason replan pending); Task ROUTING, RUNNING, VERIFYING; Execution STARTING, RUNNING, HANDING_OFF, STOPPING; Verification PENDING, RUNNING; Approval APPROVED; Plan PROPOSED, APPROVED (n:1). Mission BLOCKED and Task BLOCKED when no attention item lists them (derived) (see Open design gaps r68-2) |
| input-required | derived only: Mission APPROVAL_REQUIRED; Mission and Task BLOCKED when attention lists them; Task AWAITING_APPROVAL; Execution AWAITING_APPROVAL; Verification AWAITING_HUMAN, and ERROR holding the mission; Approval PENDING (1:1) |
| completed | Mission COMPLETED; Task SUCCEEDED; Execution ENDED_OK; Verification PASSED (1:1); Approval CONSUMED (n:1) |
| failed | Task FAILED (1:1); Execution ENDED_ERROR (1:1), ABANDONED, ENDED_KILLED by section 3 (n:1); Verification FAILED (1:1) |
| canceled | Mission CANCELLED (1:1); Task CANCELLED (1:1); Execution ENDED_KILLED by section 3 (n:1); Approval EXPIRED, SUPERSEDED; Plan SUPERSEDED (n:1) |
| rejected | Execution ENDED_REJECTED; Plan REJECTED; Approval REJECTED. **Kind: n:1, on purpose.** Three machines share one meaning: a decision said no (see Open design gaps r68-3) |
| auth-required | none at Mission, Task, Execution, Verification, Approval or Plan level. Nearest is account health UNAUTHENTICATED (`states.py:288, :300`) with attention reason `reauth` (`attention.py:22`), outside PV-23 scope |

Archeus display labels with no A2A name: paused (Mission PAUSED; Task PAUSED; Execution PAUSING, PAUSED), lost (Execution LOST), skipped (Task SKIPPED), handed_off (Execution ENDED_HANDOFF; ENDED_KILLED with pressure or handoff_user). Unmapped: Plan DRAFT (transient, `states.py:119-122`).

Gaps, each stated once:

- Mission FAILED is open in Core (`states.py:103, :115`) but A2A failed is terminal. It is shown as working with reason "replan pending", so no client treats it as closed. The mapping claims no A2A terminal meaning for it.
- PAUSED and LOST have no A2A name. PAUSED is a user choice, not a question, so it never maps to input-required.
- SKIPPED has no A2A name. Mapping it to canceled would be wrong.
- Task has no rejected terminal: an approval rejection moves a task to BLOCKED (`states.py:143`).
- Mission BLOCKED covers challenges, denials, replan budget, questions and resource waits (`states.py:81-86, :95, :106, :109`). [corrected 2026-12-11, fyq1457, Codex r91: questions do enter BLOCKED in the first planning round, REASONING to BLOCKED through `challenge_raised` (`planning.py:106-108`, as `p8-design-gate.md:290` D6 requires). In PLANNING or REPLANNING they do not: the mission waits in place with `planning_blocked` set (`planning.py:110`, `attention.py:97-98`). The edge `needs_clarification` (`states.py:81`) has no caller (`commands.py:416`). The other four do enter BLOCKED: challenges `commands.py:444`, denials `authorization.py:498`, replan budget `work.py:302-303`, resource waits `work.py:376`.] Its display value depends on the attention read, not on the state.

## 5. Where the vocabulary lives

Option (a): a new stored state. Option (b): a display value computed from the row's state and, where needed, its pending row or attention reason.

Recommend (b), display/API only:

- `archeus/core/domain/states.py` is authoritative (`:3-8, :10-14`). A stored state adds edges, diagram changes in `docs/architecture/state-machines.md`, parity with `tests/v1/unit/test_state_tables.py:1-5`, a state-change event, and a migration.
- input-required depends on pending rows and attention reads. A stored state would copy them and go stale.
- ADR-0050 §1: the assistant layer "owns no mission, plan, task or execution state, and Core stays the single writer" (`docs/architecture/decisions/ADR-0050.md:24-29`). Its consequences say a proposal needing a new loop, router, memory or approval path must supersede it (`:112-113`). A stored A2A state would be a second lifecycle.

## 6. Invariants that must not change

- The edge table and terminal sets (`states.py:52-366`, `:426-428`). PV-23 adds no edge.
- Transition refusal: a non-edge is refused (`archeus/infra/db/writer.py:302-303`); a guarded edge without a proof is refused (`:317-320`). Terminal states have no out-edge, so transitions out of them are refused.
- State-change events: each move emits `<machine>.state_changed` in the same transaction (`writer.py` transition; `archeus/core/domain/events.py:24` for missions). No display value adds or renames an event.
- Digests: `Plan.digest` (`entities.py:1032` (was :970 at aea88f21), validated `:989-990`); `Execution.plan_digest` (`:1160`); `Execution.end_state_digest` (`:1255`; was `:1188`, which never held it on this branch); the binding digest over a fixed body (`archeus/core/domain/actions.py:120-127`); `request_hash` over command args (`writer.py:103-107`). No display value goes into a hashed body.
- Raw state names are validated: an unknown state is refused (`entities.py:154-162`).
- Frozen fields: Task (`entities.py:1112` (was :1050-1053 at aea88f21)), Verification (`:1346-1347`).

## 7. Compatibility with stored data and old clients

- Stored rows hold raw state strings. Under option (b) nothing is stored: no migration, no backfill.
- Old clients read the raw `state` and event payloads (for example `mission.state_changed` with from and to). Both stay unchanged. The display value is an additive field that old clients ignore.
- The attention item's `state` (`attention.py:55-58`) stays raw.
- The seven A2A words appear in no stored file today. Only the card status file (the coordinator's file board, not Core) would use them.
- A state added to `states.py` later must fail a test until it has a display value. It must not default to working.

## 8. Out of scope and failure modes

Out of scope: no second mission system, board, router or approval path (`ADR-0050.md:1, :112-113`); PV-24 (claim locks, dependencies) stays separate; no A2A transport (`research:75`); no change to the card status file (PV-28, `ARCHEUS_V2_ASSISTANT_LAYER.md:507`); no change to approval, policy or verification logic; no change to `Writer.update()`.

| Failure | Effect | Guard |
|---|---|---|
| A new Core state with no display value | Silently shown as working | Test that every `states.states(machine)` member has a row |
| Mission FAILED shown as terminal | Client stops watching a mission that replans (`states.py:103`) | Mapping test |
| BLOCKED always input-required | False "waiting on you" for challenges and denials | Rule reads the attention item |
| Killed execution shown as failed after a user stop | Wrong outcome | Rule reads `stop_reason` (`entities.py:1075-1088` (was :1013-1026 at aea88f21)) |
| Display value written into a digested body | Digests change, approvals break | Digest pin tests |
| Display value replaces raw `state` | Old clients break | Additive-field test |
| Terminal refusal assumed for `update()` | A non-state field of a COMPLETED row can change if the caller does not check (`writer.py:220-247` (was :218-246 at aea88f21)) | Documented gap, Q8 |
| Case mismatch (A2A CANCELED, Core CANCELLED) | Lookup misses | Map by table, not by string |

Corrected 2026-12-10 (r74): the `stop_reason` field is `archeus/core/domain/entities.py:1240` (`stop_reason: str = None`, class Execution). Lines 1075-1088 are the `STOP_REASONS` value list (`entities.py:1075`); they contain no rule that reads `stop_reason`.

## 9. Test plan outline (red test names, no code)

Written first, all red until the display function exists:

1. `test_every_core_state_has_a_display_value` (fails on a state with no row)
2. `test_display_values_are_the_seven_a2a_names_plus_listed_labels`
3. `test_mission_failed_shows_working_not_terminal`
4. `test_blocked_without_attention_item_shows_working_with_reason`
5. `test_blocked_with_planning_question_shows_input_required`
6. `test_pending_approval_shows_input_required`
7. `test_execution_killed_by_user_stop_shows_canceled` (stop reasons user, estop, cancel)
8. `test_execution_killed_by_ceiling_shows_failed`
9. `test_execution_killed_without_stop_reason_shows_failed` (reconciled_kill)
10. `test_execution_ended_handoff_shows_handed_off_label`
11. `test_display_terminal_set_matches_states_terminal_per_machine`
12. `test_display_value_is_additive_and_raw_state_unchanged_in_api`
13. `test_attention_item_state_stays_raw`
14. `test_plan_digest_and_binding_digest_unchanged_by_display_value`
15. `test_state_changed_event_payload_unchanged`
16. `test_state_table_unchanged` (existing `test_state_tables.py` stays green)
17. `test_transition_refuses_edge_out_of_terminal_state` (pins current behaviour)
18. `test_update_on_terminal_row_refused` (red today; only if Q8 says yes)

## 10. Open questions for the owner

1. **Display/API only, or a stored state?** Recommend display/API only (section 5).
2. **Does AUTH_REQUIRED belong?** Recommend no for the task vocabulary. Keep account sign-in as attention reason `reauth` (`attention.py:22`). F10 lists it (`research:44-45`); change 7 drops it with no reason (`research:65`).
3. **Mission BLOCKED: input-required or working?** Recommend input-required only when attention lists the mission (`attention.py:85-96`) or its verification is AWAITING_HUMAN (`:71-80`). Otherwise working, reason blocked.
4. **Mission FAILED shown as what?** Recommend working with reason "replan pending", never terminal (section 4). Making Core FAILED terminal is a separate card, not PV-23.
5. **Paused, lost, skipped and handed_off have no A2A name.** Recommend Archeus labels beside the seven. Paused must not map to input-required.
6. **Mission reject (`states.py:92`) ends CANCELLED: canceled or rejected?** Recommend canceled, reason rejected, read from the approval row (`states.py:226`).
7. **Execution ENDED_KILLED: confirm the section 3 table.** Recommend it as written. Three rows need the owner's call: `disarmed` (a system disarm mapped to failed; a user-driven disarm would be canceled), `pause_timeout` (failed), and `binding` (failed). `breaker` has no literal setter in the code read, so its setter must be checked before its test is written. Tests 7 and 8 need the confirmed table; test 9 is already defined.
8. **Should the writer refuse edits to terminal rows in `update()`?** Recommend no change in PV-23. Document the gap, file a separate card with a red test (test 18).
9. **Where does the value appear?** Recommend an additive `display_state` field on API responses and attention items only. Never in events or digests.
10. **Does the owner want an external A2A endpoint?** Recommend no in V2 (`research:75`). If yes, it is an adapter with its own table and its own decision.
