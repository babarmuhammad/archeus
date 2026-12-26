# PV-23 state vocabulary: display value or stored state, and the BLOCKED mapping (ADR draft)

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `STOP_REASONS` at `archeus/core/domain/entities.py:1075` (assignment; was :1013-1026; the checker's :1077 is a body line).

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/core/domain/entities.py:1013-1026` -> line 1072 (`STOP_REASONS` defined there, moved from line 1013). GONE: `docs/architecture/ARCHEUS_V1_ORCHESTRATION_PLAN.md:650` (`_no_resource` not in the file; no removing commit).

**Status:** DRAFT, not accepted. Not an ADR number yet. Build and V2 production phases are not authorised by this draft.
**Blocked by:** not PV20-ID (the PV-20 scope conflict that blocks PV-7). PV-23 has no prerequisite and no open owner decision that gates the draft itself. Ten owner questions (PV23-Q1 to PV23-Q10) are open and must be answered before acceptance. One answer is conditional on PV-27 (PV23-Q7, last row). Section "Blocked by" gives the evidence.
**Date:** 2026-12-03.
**Checkout read:** branch `pv20-fyq623`, base `85252c83`, read only. Every `file:line` below was read on that base. The design note (`docs/research/2026-12-pv23-state-vocabulary-design-note.md`, revision 2) cites checkout `pv20-int36` at `aea88f21`. Each cite was re-read on this base; the corrections to the note are listed in Context, section 11.
**Relates to:** PV-23 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:502`); PV-24 (`:503`) and PV-28 (`:507`), whose prerequisite is PV-23; research change 7 (`docs/research/2026-12-agent-coordination-research.md:65`) and its source F10 (`:44-45`); ADR-0050 sections 1 and 6; the PV-27 draft (`docs/research/2026-12-pv27-resource-gate-adr-draft.md`) for the conditional `resource` stop reason.
**Number:** ADR-0053 exists, so a new record would be ADR-0054. The PV-7 and PV-27 drafts also name ADR-0054. No draft claims a number; see PV23-N5.

## Blocked by

PV-23 is not blocked by PV20-ID. The evidence:

- The PV-23 row lists prerequisites `none`, "ADR first?" `no`, class `R` and status `ready-to-research` (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:502`). The PV-7 row names PV-20 (`:486`). PV-23 does not.
- The owner index section 2.4 holds the PV23 questions (`docs/research/2026-12-v2-owner-decisions-index.md:71-84`). None names PV20-ID. The index's answer-first list (section 1, lines 9-26) does not name PV-23.
- Other index rows that mention PV-23, read on this base, none of them a PV-20 link: `:94` (PV27-Q3, "PV-23 table"), `:149` (R61-02, asks that PV23-Q1 be listed as an open item in V2 section 12), `:246` (C3, stop reasons, the conditional `resource` row).

Open owner decisions this draft records (none is a prerequisite that gates the draft):

- PV23-Q1 (display or stored state) and PV23-Q3 (Mission BLOCKED mapping) are the two decisions that shape the design.
- The rest of PV23-Q1 to Q10 are open and listed in section "Open questions for the owner".
- Conditional: the `resource` row of the ENDED_KILLED table (PV23-Q7) exists only if PV-27 is accepted. PV-27 is PROPOSED (`docs/research/2026-12-pv27-resource-gate-adr-draft.md:3`) and has its own open questions. The stop-reason table can be accepted without that row, and the row is added when PV-27 is decided.

Downstream: PV-28 wording waits for the chosen names (PV28-Q8, `docs/research/2026-12-pv28-task-fields-design-note.md:147`, read on this base). PV-24 lists PV-23 as its prerequisite (`:503`).

## Context

### 1. The request

- PV-23 asks for a comparison of Archeus states with the seven A2A task states that research change 7 adopts: SUBMITTED, WORKING, INPUT_REQUIRED, COMPLETED, FAILED, CANCELED, REJECTED (`docs/research/2026-12-agent-coordination-research.md:65`; row at `ARCHEUS_V2_ASSISTANT_LAYER.md:502`). It asks for the gaps to be named and for a terminal state to refuse further edits.
- F10 lists eight names, including AUTH_REQUIRED (`docs/research/2026-12-agent-coordination-research.md:45`). Change 7 drops AUTH_REQUIRED without a reason (`:65`). Owner question PV23-Q2.
- Research `:75` says to borrow the state names only, with no A2A transport.

### 2. No Core state carries an A2A name

- A case-insensitive search of `archeus/` for `input-required`, `INPUT_REQUIRED`, `AUTH_REQUIRED` and `a2a` finds nothing.
- The same search of `tests/` finds one docstring: `tests/v1/unit/test_v2_seams_pin.py:158`, inside `test_s18_task_machine_has_paused_and_skipped_but_no_rejected` (`:157-161`). That test asserts that the task machine contains PAUSED and SKIPPED and does not contain REJECTED. `grep -rn "PV-23\|PV23" tests` finds only that line (`:158`), so it is the one test that names PV-23. The design note does not cite it.

### 3. Core states come from one edge table per machine

- `archeus/core/domain/states.py:52-366` (`_EDGES`). The flat `TABLE` is built at `:388-390`. `states(machine)` is at `:406-415`, `initial(machine)` at `:418-423`, and `terminal(machine)` at `:426-428` (a state is terminal when it has an edge to END with no trigger).
- Counts, each read from the edge list: Mission 17 (edges `:78-117`), Task 12 (`:134-161`), Execution 15 (`:164-206`), Verification 6 (`:232-242`), Approval 6 (`:218-229`), Plan 5 (`:124-131`).
- A stored state is checked against the table. `archeus/core/domain/entities.py:154-162` refuses a state that is not in `states.states(machine)`.
- State fields: Mission `entities.py:855` (was :861 at 5a498a8c), Plan `:986`, Task `:1088`, Execution `:1210`, Verification `:1379`, Approval `:2041`. Each class names its machine in `_STATE` (`:801`, `:945`, `:1042`, `:1123`, `:1341`, `:2007`).

### 4. "Waiting on the user" is derived from rows, not stored

`archeus/core/application/attention.py` is a read over rows. Its rules:

- `KINDS` is a fixed tuple at `:19` with no task kind. `test_s19` (`tests/v1/unit/test_v2_seams_pin.py:164-167`) pins that it is a tuple containing `mission`; it does not pin the absence of a task kind.
- `ACCOUNT` at `:22` maps UNAUTHENTICATED to reason `reauth`.
- `attention()` is at `:61-115`.
- A PENDING Approval becomes an item at `:64`. Approval's frozen fields name `mission_id`, `task_id` and `execution_id` (`entities.py:2167` (was :2016-2017 at 5a498a8c)).
- A Verification in AWAITING_HUMAN is an item (`attention.py:71-80`). An ERROR verification is an item only when `holds_mission` is set (`:74-75`; field at `entities.py:1461` (was :1375 at 5a498a8c)).
- A planning question on a mission that is not COMPLETED, CANCELLED or FAILED is an item (`:85-88`).
- A BLOCKED mission held from EXECUTING is an item only when `_no_resource` (`:26-40`) finds a route with result `blocked` for every BLOCKED task of that mission (`:89-96`). If there is no BLOCKED task, `_no_resource` returns None and no item is written.

### 5. Terminal refusal holds for transitions, not for field updates

- `Writer.update()` (`archeus/infra/db/writer.py:220-247` (was :217-247 at 5a498a8c)) does not read `row.state`. It refuses only the id, state fields (`:229-231`) and frozen fields (`:232`). A non-state field of a COMPLETED row can change if the caller does not check.
- `Writer.transition()` starts at `writer.py:269` (was :266 at 5a498a8c). A non-edge is refused at `:302-303`; a terminal state has no out-edge, so every move out of it is refused there. A guarded edge without a proof is refused at `:317-320`. The `<machine>.state_changed` event type is built at `:292`.
- Callers that test terminal state before acting: `archeus/core/application/commands.py:497` (was :481 at 5a498a8c) refuses reprioritise on an ended mission; `archeus/core/application/conversation.py:1013` (`directive`: the terminal test returns a "has ended ... nothing was changed" reply and writes nothing) is a caller guard that answers the user (reworded at 1c57ebfc, was: is a reply to the user, not a write guard).
- Mission state events carry from, to and reason (`archeus/core/domain/events.py:24`).
### 6. STOP_REASONS: the count is 15

- `archeus/core/domain/entities.py:1075-1088` (was :1013-1026 at 5a498a8c) defines `STOP_REASONS`. Verified count is 15: user, estop, ceiling, limit, breaker, pause_timeout, cancel, binding, disarmed, workspace, pressure, handoff_user, path_too_long, spawn, policy_missing. The design note (section 3) and the R61 audit (`docs/research/2026-12-v2-doc-audit-r61.md`, C3) both say 15. Confirmed; `none` is not a member of the tuple.
- The field validator refuses a value outside the tuple (`entities.py:182-185` (was :176-178 at 5a498a8c); choices at `:1131`).
- The design note (section 3) gives 15 values. The tuple on this base has 15. The R61 audit (`docs/research/2026-12-v2-doc-audit-r61.md`) states no count: a grep of R61 and R62 for stop-reason terms finds no count, and R62 cites only `executions.py:733`. The index's C3 entry (`docs/research/2026-12-v2-owner-decisions-index.md:246`) discusses `STOP_REASONS` without a count.
- `UNCHARGED` is at `archeus/core/application/executions.py:46-48`. `BLOCKING` (only `path_too_long`) is at `:51`. The spawn breaker counts only `spawn` rows (`:120`).
- `refuse()` is at `executions.py:345-380`. From INTENT it fires `spawn_failed` to ABANDONED (`:361-363`). From any other state it fires `discarded` to ENDED_KILLED (`:364-365`).
- `lost()` is at `executions.py:679-689`; `reconciled_kill` (no stop reason) is at `:689`.
- Set-at sites, read on this base (display values follow the design note, section 3):

| stop_reason | Set at (file:line) | Display value |
|---|---|---|
| user | default of `stop()`, `executions.py:734` (was :733 at 5a498a8c) | canceled |
| estop | `manager.py:807` (was :723 at 5a498a8c); `executions.py:794` (was :793 at 5a498a8c) | canceled |
| cancel | `manager.py:812` (was :728 at 5a498a8c), `:250`, `:874`, `:884` | canceled |
| pressure | `manager.py:739` (was :664 at 5a498a8c); read at `executions.py:870` | ext: handed_off |
| handoff_user | `executions.py:857` | ext: handed_off |
| ceiling | `manager.py:997` (was :958 at 5a498a8c) (via `_stop_account`) | failed |
| limit | `manager.py:719` (was :637 at 5a498a8c), `:787` | failed |
| breaker | no literal setter in `archeus/` (grep of `'breaker'` finds only tuples, reads and `eliminated_at_step` values); listed at `manager.py:61` (was :57 at 5a498a8c); read at `resources.py:693` (was :548 at 5a498a8c) | failed (setter to confirm, Q7) |
| pause_timeout | `executions.py:830` | failed |
| binding | `manager.py:290 (was :268 at 5a498a8c), :274, :422, :442, :460, :902, :1099, :1244`; `executions.py:285`, `:1008` | failed |
| disarmed | `manager.py:266` (`_first` disarm refusal; re-anchored at 1c57ebfc, was :246), `:394, :431, :874, :884, :1099`, `:1194` (`_reconcile_one`; re-anchored at 1c57ebfc, was :1244) | failed (owner check, Q7) |
| workspace | `manager.py:315, :319, :380, :409` | failed |
| path_too_long | `manager.py:333` (was :311 at 5a498a8c); BLOCKING at `executions.py:52` (was :51 at 5a498a8c) | failed |
| spawn | `manager.py:309 (was :287 at 5a498a8c), :292, :303, :423, :459, :1147, :1220` | failed |
| policy_missing | `manager.py:1030` (was :945 at 5a498a8c) | failed |
| none | `executions.py:690-691` (was :689-691 at 5a498a8c) (reconciled_kill; the dict sets no `stop_reason` key) | failed |

Totals: canceled 3, handed_off 2 (labels), failed 10, plus the none case. The `resources.py:627` (was :548 at 5a498a8c) read (affinity drop on `ceiling`, `limit`, `breaker`) is a consumer the display mapping must not change.

Callers of the `limit` and `ceiling` reasons are not all stops. `_stop_account` (`manager.py:997-1009` (was :912-924 at 5a498a8c)) calls `request_handoff` instead of `stop` when the execution is RUNNING and the reason is in `HANDOFF_CAUSES` (`executions.py:837-838` (was :837 at 5a498a8c): pressure, limit, ceiling). The row then moves RUNNING to HANDING_OFF (`states.py:177`) and may end ENDED_HANDOFF (display handed_off), not ENDED_KILLED. A display keyed on `stop_reason` alone would show failed for a row that ended handed off. The table needs the end state as its first key (PV23-N6).

### 7. Mission BLOCKED has several entry paths, and the attention read covers only some

Edges into BLOCKED from the mission machine: `states.py:81, :84, :86, :95, :106, :109`. Out: `:99` (unblock to RESUMED), `:113` (cancel). Call sites that fire `block` while the mission is EXECUTING, read on this base:

- `archeus/core/application/authorization.py:588`: digest mismatch, DENY.
- `archeus/core/application/authorization.py:596-600`: a pending Approval is created (`request`, `:596-597`), then the mission is blocked with the reason "waiting for your approval".
- `archeus/core/application/work.py:361-366`: a route needs approval; the approval request is made, then the mission is blocked.
- `archeus/core/application/executions.py:777` (via `_block`, `:774-777`): a BLOCKING refusal, `path_too_long`.
- `archeus/core/application/verification.py:393`: an ERROR verification holds the mission while it is EXECUTING. A further `block` call at `verification.py:532` (was :534 at 5a498a8c) was not traced.

Attention writes no mission-kind item in two of these cases:

- Pending approval, dispatch path (authorization.py:541-545 (was :596-600 at 5a498a8c)). `check_dispatch` (`authorization.py:541` (was :540 at 5a498a8c)) is called from `work.py:345` (was :341 at 5a498a8c), before the dispatch edge READY to ROUTING (`states.py:137`) fires at `work.py:361` (was :357 at 5a498a8c). The task is therefore still READY and not BLOCKED. The Approval row is an attention item and carries the mission id (`attention.py:64`, `:67`), but no mission-kind item is written at `:89-96`, because `_no_resource` needs BLOCKED tasks (`:26-40`).
- Pending approval, route path (work.py:361-366). The task moves to AWAITING_APPROVAL (`states.py:140`, `work.py:363` (was :359 at 5a498a8c)), not BLOCKED. Same result: no mission-kind item.
- path_too_long (executions.py:346 (was :777 at 5a498a8c)). The docstring of `refuse()` says the task goes back to READY (`executions.py:348-351` (was :348-349 at 5a498a8c)). With no BLOCKED task, `_no_resource` returns None, so no mission-kind item is written.

Whether the first two cases count as "attention lists the mission" depends on the reading of that phrase. If it means any item carrying the mission id, the approval items already satisfy it and PV23-N1 is a wording point only. If it means a mission-kind item, the mission shows working with reason blocked while the user must act. The owner chooses (PV23-N1).

The design note's section 2a also says Mission BLOCKED is input-required when "its verification is AWAITING_HUMAN (`:71-80`)". Section 2d of the same note says an ERROR verification that holds the mission is input-required. The Q3 text omits that case, and attention lists it (`attention.py:74-75`).

### 8. Task BLOCKED reads mission-level attention

Edges into Task BLOCKED: `states.py:139, :143, :149`. Out: `:153` (unblock to READY), `:156` (cancel). The design note maps Task BLOCKED to input-required "when attention lists the task's mission". Attention has no task-kind item (`attention.py:19`), so the only route to input-required is the mission item. A Task BLOCKED in a mission that has an open planning question (`attention.py:85-88`) would therefore show input-required, even if the task is blocked for a reason the user does not need to act on (for example a merge conflict, `states.py:149`).

### 9. Derived rows read pending rows, not state

- Task AWAITING_APPROVAL (in `states.py:140-141`, out `:142-143`) and Execution AWAITING_APPROVAL (in `:170`, out `:171, :172, :194`) are input-required when a PENDING Approval row carries the task or execution id (`entities.py:2166-2167` (was :2017 at 5a498a8c)).
- Approval PENDING is input-required (1:1, `attention.py:64`).

### 10. Scope rules from ADR-0050

- ADR-0050 section 1 (`docs/architecture/decisions/ADR-0050.md:24-29`): the assistant layer "owns no mission, plan, task or execution state, and Core stays the single writer".
- Section 6 (`:46-52`): browser and desktop control exist only as harness capabilities declared through the descriptor, and model text is never parsed into a tool call.
- Consequences (`:112-113`): a proposal that needs a new loop, router, memory or approval path must supersede the ADR explicitly. A stored A2A state would be a second lifecycle.
- `tests/v1/unit/test_state_tables.py:1-5` fails when `states.TABLE` and the diagrams in `docs/architecture/state-machines.md` differ.

### 11. Corrections to the design note (checked on base 85252c83)

1. Binding and disarmed set-at: the note cites `manager.py:1240` (line 1240 is code, `pid, create_time = getattr(iso, 'pid', None), ...`). The set-at call is `archeus/core/execution/manager.py:1192-1194` (`_reconcile_one`, `X.refuse` with `stop_reason='disarmed' if disarmed else 'binding'`) (re-anchored at 1c57ebfc, was: The call is at manager.py:1244). Fixed in the table above.
2. The binding digest body is built at `archeus/core/domain/actions.py:125-127` (hashed at `:127`). The note cites `:120-127`, which includes the validation above it.
3. "No A2A name in tests": the code search holds, but `tests/v1/unit/test_v2_seams_pin.py:158` mentions A2A names in a docstring, and `:157-161` pins PAUSED and SKIPPED present and REJECTED absent. The note does not cite that test.
4. Section 2a's Mission BLOCKED rule omits the ERROR verification that holds the mission, which section 2d counts as input-required (`attention.py:74-75`).
5. Section 2a's Mission BLOCKED rule does not say whether a pending Approval counts as "attention lists the mission" (section 7 above).
6. The note's section 3 says the R61 audit gives 15. The R61 audit does not state the count on this base (section 6 above).

All other line numbers in the note's sections 2, 3 and 4 that were re-read on this base match.

## Decision options

**Option (a). Stored state.** Add the seven A2A-style values, or per-row display states, to the row. This changes `states.py`, `docs/architecture/state-machines.md`, the parity test, the state-changed event and the schema.

**Option (b). Display value only.** Compute a display value on read from the row's state and, where needed, its pending row or attention reason. Nothing is stored. The raw `state` and all events stay as they are.

**Option (c). Vocabulary outside Core (added in this draft, not in the note).** Keep the seven names only in the coordinator's card status file (research change 7, `:65`). Core shows no display value. The note says the card file would be the only user of the names (section 7); it does not list this as an option.

## Recommended option

**Option (b), display and API only.** Why:

- `archeus/core/domain/states.py` is authoritative (`:3-8`, `:10-14`). A stored state adds edges, diagram edits, a parity change, a state-change event and a migration (the note's section 5).
- The input-required value depends on pending Approval rows and attention reads (`attention.py:64`, `:71-80`, `:85-96`). Those change without any state write. A stored state would copy them and go stale.
- ADR-0050 section 1 (`:24-29`) and its consequences (`:112-113`) rule out a second lifecycle in Core without a superseding ADR. A stored A2A state is one.

Cost: one display function, its tests, and an additive field. No migration and no digest change.

Caveat: under option (b) the correctness of input-required depends on attention coverage. Section 7 shows two BLOCKED paths that attention does not cover. The rule text must be fixed before the display function is written (PV23-N1 to PV23-N3).

Option (c) is the fallback if the owner rejects a display value in Core for V2 clients. It is not recommended, because PV-28 and the client status need the Archeus state names beside the seven.

## Consequences

- No edge, event, digest, schema or migration change. `states.TABLE` and `test_state_tables.py` stay as they are.
- A display function reads the row state, the pending Approval rows and the attention read. The raw `state` is unchanged in every API response.
- An additive `display_state` field appears on API responses and attention items only, never in events or digests (PV23-Q9).
- Existing pin `test_s18` stays green (PAUSED and SKIPPED present, REJECTED absent). Option (b) does not change the task machine.
- Gaps remain visible: Mission FAILED (`states.py:97`, out `:103` and `:115`) shows working with reason "replan pending", so no client treats it as closed. Task has no rejected terminal; an approval rejection moves the task to BLOCKED (`states.py:143`).
- PV-24 and PV-28 can use the names once accepted.
- Adding a state to `states.py` later must fail a test until it has a display value. It must not default to working.

## What this draft does NOT decide

- Whether option (b) is accepted (PV23-Q1).
- Whether AUTH_REQUIRED belongs in the vocabulary (PV23-Q2).
- Making Core FAILED terminal (a separate card, PV23-Q4).
- Refusing field edits on terminal rows in `Writer.update()` (PV23-Q8; a separate card with a red test).
- An external A2A endpoint (PV23-Q10).
- The `resource` stop reason and its display value (decided with PV-27; PV23-Q7 conditional row).
- The breaker setter. It is a code check, not an owner decision, and must be found before tests 7 and 8 are written.
- The client labels, the UI copy and the coordinator card format (PV-28).
- Whether a Task BLOCKED should get a task-kind attention item (PV23-N4).
- Any PV-20, PV-7 or PV-27 decision, or any V2 build.

## Alternatives considered

| Option | For | Against |
|---|---|---|
| (a) Stored state | the value is in the row; queries can filter on it | adds edges, diagrams, parity, event and migration; copies pending-row reads and goes stale; second lifecycle (ADR-0050) |
| (b) Display value only (recommended) | no edge, event, digest or migration change; always current | correctness depends on attention coverage (section 7) |
| (c) Outside Core | Core stays unchanged | clients have no Archeus-side view; PV-28 and the client status lack the names |

## Test names (not written here)

From the design note's section 9, with the rules as they stand in this draft:

1. `test_every_core_state_has_a_display_value`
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
18. `test_update_on_terminal_row_refused` (red today; only if PV23-Q8 says yes)

Added by this draft, conditional on the matching NEW answer:

- `test_mission_blocked_on_pending_approval_shows_input_required` (PV23-N1)
- `test_mission_blocked_after_path_too_long_shows_input_required` (PV23-N2)
- `test_mission_blocked_by_error_verification_holding_mission_shows_input_required` (PV23-N3)
- `test_task_blocked_in_mission_with_unrelated_question_is_documented` (PV23-N4; documents the mission-level read)
- `test_execution_handed_off_by_ceiling_shows_handed_off_not_failed` (PV23-N6)
- `test_s18_task_machine_pins_stay_green` (existing `test_v2_seams_pin.py:157-161` [STALE at b07c4011: tests/v1/unit/test_v2_seams_pin.py:157 is test_s18_task_machine_has_paused_and_skipped_but_no_rejected; it asserts PAUSED and SKIPPED present and REJECTED absent])

## Open questions for the owner

Copied from the design note, section 10, and the index section 2.4 (`docs/research/2026-12-v2-owner-decisions-index.md:75-84`). Recommendations are the note's.

1. **PV23-Q1. Display and API only, or a stored state?** Recommendation: display and API only (section 5 of the note). Options (a), (b), (c) above.
2. **PV23-Q2. Does AUTH_REQUIRED belong in the task vocabulary?** Recommendation: no. Keep account sign-in as attention reason `reauth` (`attention.py:22`).
3. **PV23-Q3. Mission BLOCKED: input-required or working?** Recommendation: input-required only when attention lists the mission (`attention.py:85-96`) or its verification is AWAITING_HUMAN (`:71-80`). Otherwise working, reason blocked. Widened by PV23-N1 and PV23-N3 if the owner accepts them.
4. **PV23-Q4. Mission FAILED shown as what?** Recommendation: working, reason "replan pending", never terminal. Making Core FAILED terminal is a separate card.
5. **PV23-Q5. Paused, lost, skipped and handed_off have no A2A name.** Recommendation: Archeus labels beside the seven. Paused never maps to input-required.
6. **PV23-Q6. Mission reject ends CANCELLED: canceled or rejected?** Recommendation: canceled, with reason rejected, read from the approval row (`states.py:92`, `:226`).
7. **PV23-Q7. Confirm the ENDED_KILLED stop-reason table.** Recommendation: confirm as written. `disarmed`, `pause_timeout` and `binding` keep the values in the table. The `breaker` setter is a code check that must come first (section 6). Tests 7 and 8 need the confirmed table; test 9 is defined already. Conditional: add a `resource` row if PV-27 is accepted.
8. **PV23-Q8. Should the writer refuse edits to terminal rows in `update()`?** Recommendation: no change in PV-23. Document the gap and file a separate card with a red test (test 18).
9. **PV23-Q9. Where does the display value appear?** Recommendation: an additive `display_state` field on API responses and attention items only. Never in events or digests.
10. **PV23-Q10. Does the owner want an external A2A endpoint?** Recommendation: no in V2 (`research:75`). If yes, it is an adapter with its own table and decision.

NEW questions, from this draft (not in the design note or the index):

- **PV23-N1 (NEW). Does a pending Approval make a BLOCKED mission input-required?** The dispatch and route paths block the mission while an Approval is PENDING (`authorization.py:596-600`, `work.py:361-366`). The Approval is an attention item carrying the mission id (`attention.py:64`, `:67`), but no mission-kind item is written (section 7). Recommendation: read "attention lists the mission" as any item carrying the mission id, so these cases are input-required, and write that reading into the Q3 text. The alternative (mission-kind items only) leaves the mission showing working while the user must act. Blocks: PV-23 display rule text.
- **PV23-N2 (NEW, checked against D-11). Mission BLOCKED after path_too_long.** The mission waits for the user (`executions.py:49-51`), but no attention item exists because the task returns to READY (`executions.py:348-351` (was :348-349 at 5a498a8c)) and `_no_resource` finds no blocked route (`attention.py:26-40`). D-11 (`docs/architecture/ARCHEUS_V1_ORCHESTRATION_PLAN.md:650`, gap at `:531`) covers "resource-blocked missions". A path_too_long refusal is a workspace or path fault, not a resource block, so D-11 as written does not name it. Recommendation: input-required, as the code comment at `executions.py:49-51` says, and name it in D-11's scope if the owner agrees. Blocks: PV-23 display rule.
- **PV23-N3 (NEW). Q3 text omits an ERROR verification that holds the mission.** Section 2d of the note counts it as input-required; section 2a and Q3 do not (section 11, item 4 above). Recommendation: Mission BLOCKED is input-required when attention lists the mission, or lists its verification as AWAITING_HUMAN or as ERROR holding the mission (`attention.py:71-75`). Blocks: PV-23 display rule text.
- **PV23-N4 (NEW). Task BLOCKED reads mission-level attention.** `KINDS` has no task kind (`attention.py:19`, pinned by `test_v2_seams_pin.py:164-167`). Recommendation: accept the mission-level read for V2 and record the imprecision (section 8). A task kind is a Core change for a later card. Blocks: PV-23 display rule.
- **PV23-N6 (NEW). Key the display on the end state before the stop reason.** `limit` and `ceiling` on a RUNNING execution become a handoff (`manager.py:1004-1007` (was :919-922 at 5a498a8c), `HANDOFF_CAUSES` at `executions.py:837-838` (was :837 at 5a498a8c)), so the row may end ENDED_HANDOFF, not ENDED_KILLED. Recommendation: the display reads the end state first (ENDED_HANDOFF gives handed_off), and uses the stop-reason table only for ENDED_KILLED. Blocks: PV-23 ENDED_KILLED table (tests 7 to 10).
- **PV23-N5 (NEW). ADR number.** The PV-7, PV-27 and PV-23 drafts each name ADR-0054. Recommendation: the owner assigns numbers at acceptance, in acceptance order. No draft claims a number. Blocks: none (record hygiene).
