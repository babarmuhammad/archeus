# PV-23 design note: state vocabulary for coordinated work

Checkout for every file:line in this note: `D:\archeus-worktrees\archeus-int36` (branch `pv20-int36`, HEAD `1b8c0945` when read). Not `D:\Archeus`. All paths below are relative to that checkout.

Status: design note only. No code, no test runs, no network, no account homes opened. Nothing in V2 production phases is authorised by this note. Core work (V1.x) needs its own card and red tests first.

## 1. Problem

Research change 7 (`docs/research/2026-12-agent-coordination-research.md:65`) adopts A2A task states for the card status file: SUBMITTED, WORKING, INPUT_REQUIRED, COMPLETED, FAILED, CANCELED, REJECTED. Its source, finding F10 (`...:44-45`), lists eight states and includes AUTH_REQUIRED. Change 7 drops it with no reason given. The PV-23 row (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:502`) asks for a comparison of Archeus states with those seven, naming the gaps, and states that a terminal state refuses further edits.

Three facts shape the answer:

- No Core state carries an A2A name. A search of `archeus/` and `tests/` for input-required, INPUT_REQUIRED, AUTH_REQUIRED and a2a finds nothing.
- Core states are per machine and come from one edge table (`archeus/core/domain/states.py:52-366`). "Waiting on the user" is not a stored Core state. Attention items derive it by reading other rows (`archeus/core/application/attention.py:61-115`).
- Terminal refusal holds for state moves only. `Writer.update()` does not read the state (`archeus/infra/db/writer.py:218-246`), so the PV-23 invariant is enforced per caller, not in the writer.

## 2. Current Core states per entity

Terminal sets are the `X -> [*]` edges with no trigger (`states.py:426-428`, `terminal()`).

| Entity (state field) | All states (initial) | Terminal states, file:line | Notes, file:line |
|---|---|---|---|
| Mission (`entities.py:861`) | CREATED (`states.py:78`), UNDERSTANDING, CONTEXT_GATHERING, REASONING, PLANNING, APPROVAL_REQUIRED, APPROVED, EXECUTING, VERIFYING, REVIEWING, BLOCKED, PAUSED, RESUMED, FAILED, REPLANNING, COMPLETED, CANCELLED (`states.py:77-118`) | COMPLETED (`:116`), CANCELLED (`:117`) | FAILED is not terminal: edges to REPLANNING (`:103`) and CANCELLED (`:115`). BLOCKED is entered from six edges (`:81, :84, :86, :95, :106, :109`); the cause is not in the state. |
| Task (`entities.py:1088`) | PENDING (`states.py:134`), READY, ROUTING, RUNNING, AWAITING_APPROVAL, PAUSED, VERIFYING, BLOCKED, SUCCEEDED, FAILED, SKIPPED, CANCELLED (`states.py:133-162`) | SUCCEEDED (`:158`), FAILED (`:159`), SKIPPED (`:160`), CANCELLED (`:161`) | A rejected approval moves to BLOCKED, not a terminal (`:143`). `failure_class` says why FAILED (`entities.py:1082`). `integration_state` is a second machine (`entities.py:1085`, `states.py:356-365`). |
| Execution (`entities.py:1210`) | INTENT (`states.py:164`), STARTING, RUNNING, AWAITING_APPROVAL, PAUSING, PAUSED, HANDING_OFF, STOPPING, LOST (`states.py:163-207`) | ABANDONED (`:201`), ENDED_OK (`:202`), ENDED_ERROR (`:203`), ENDED_KILLED (`:204`), ENDED_HANDOFF (`:205`), ENDED_REJECTED (`:206`) | LOST is not terminal (`:199-200`). `stop_reason` says why a stop was asked (`entities.py:1131`). |
| Verification (`entities.py:1379`) | PENDING (`states.py:232`), RUNNING, AWAITING_HUMAN, ERROR, PASSED, FAILED (`states.py:231-243`) | PASSED (`:241`), FAILED (`:242`) | ERROR is retried (`:240`); it waits on the user only when it holds the mission (`attention.py:74-75`). |
| Approval (`entities.py:2041`) | PENDING (`states.py:218`), APPROVED, REJECTED, EXPIRED, SUPERSEDED, CONSUMED (`states.py:217-230`) | REJECTED (`:226`), EXPIRED (`:227`), SUPERSEDED (`:228`), CONSUMED (`:229`) | PENDING is what attention lists (`attention.py:64`). |
| Plan (`entities.py:986`) | DRAFT (`states.py:124`), PROPOSED, APPROVED, REJECTED, SUPERSEDED (`states.py:123-132`) | REJECTED (`:131`), SUPERSEDED (`:130`) | Plan is the unit a Mission decides on. |

Attention kinds (`attention.py:19`): approval (PENDING), verification (AWAITING_HUMAN, or ERROR holding the mission), mission (an open planning question in any non-closed state, `:85-88`, or BLOCKED with no resource, `:89-96`), knowledge (CANDIDATE), drift, automation (SUSPENDED), account (UNAUTHENTICATED, LIMITED, DEGRADED, OPEN; `:22-23`). Attention sorts by kind, then oldest first (`:113-114`).

One inconsistency: attention excludes FAILED with COMPLETED and CANCELLED when it lists mission questions (`attention.py:85`), so the read side treats FAILED as closed while the edge table keeps it open (`states.py:103`).

## 3. Proposed vocabulary and the mapping

Mapping kinds: one to one (one Core state, one A2A state, same meaning), many to one (several Core states), or nothing exists.

| A2A state | Core states that map | Kind | Notes |
|---|---|---|---|
| submitted | Task PENDING (`states.py:134`), READY (`:135`); Mission CREATED (`:78`); Execution INTENT (`:164`) | many to one | Accepted, nothing started. |
| working | Task ROUTING, RUNNING, VERIFYING (`:137-138, :146, :150`); Mission UNDERSTANDING through REPLANNING and RESUMED (`:79-108`); Execution STARTING, RUNNING, PAUSING, HANDING_OFF (edges into them at `:165, :168, :173, :177`) | many to one | Also the closest fit for Mission FAILED, which is open (see gaps). |
| input-required | Derived, not stored: Approval PENDING (`:219`); Verification AWAITING_HUMAN (`:237`); Task AWAITING_APPROVAL (`:140`); Execution AWAITING_APPROVAL (`:170`); Mission APPROVAL_REQUIRED (`:87`); Mission BLOCKED or PLANNING/REPLANNING only when `planning_blocked` holds a question (`attention.py:85-88`) | many to one, partly derived | Cannot be read from the state alone. Needs the attention read. |
| completed | Task SUCCEEDED (`:158`); Mission COMPLETED (`:116`); Execution ENDED_OK (`:202`); Verification PASSED (`:241`) | one to one per machine | Verification is a check, not a unit of work. Show it, do not treat it as a task state. |
| failed | Task FAILED (`:159`); Execution ENDED_ERROR (`:203`); Verification FAILED (`:242`); Execution ABANDONED (`:201`, spawn failed) | one to one (Task, Execution ENDED_ERROR); many to one (Execution) | Mission FAILED is not terminal (gap). |
| canceled | Task CANCELLED (`:161`); Mission CANCELLED (`:117`); Execution ENDED_KILLED (`:204`) when a stop was asked (`:195`, `stop_reason`) | one to one (Task, Mission); many to one (Execution) | Mission reject ends in CANCELLED (`:92`). |
| rejected | Execution ENDED_REJECTED (`:206`); Plan REJECTED (`:131`); Approval REJECTED (`:226`) | one to one | Mission reject goes to CANCELLED (`:92`), so the mission reads canceled with the approval as its reason. |
| auth-required | Nothing at task, mission or execution level. Nearest: account health UNAUTHENTICATED (`states.py:288, :300`), attention reason `reauth` (`attention.py:22`) | nothing exists | Recommend it stays out of the task vocabulary (open question 2). |

Gaps, where a Core state has no clean A2A name:

- PAUSED (Mission `states.py:96, :100, :114`; Task `:144-145, :157`; Execution `:173-176, :193`): no A2A name. It is a user choice, not a question, so it must not map to input-required.
- LOST (Execution `states.py:167-169, :198-200`): no A2A name.
- SKIPPED (Task `states.py:136, :160`): no A2A name. Mapping it to canceled would be a lie.
- Mission FAILED (`states.py:97, :103-104, :115`): A2A failed is terminal; Core FAILED is not.
- Task has no rejected terminal (`states.py:143`).
- Mission BLOCKED covers resource waits, challenges, denials and questions (`states.py:81-86, :95, :106, :109`). One A2A state cannot describe all four.

Recommendation: keep the seven A2A names as the external labels. Add Archeus-only labels (paused, lost, skipped) as display extensions. Do not claim A2A terminal semantics for Mission FAILED.

## 4. Where the vocabulary lives

Option (a): a new stored state. Option (b): a display/API value computed from the row's state and, where needed, its attention reason.

Recommend (b), display/API only:

- `states.py` is authoritative (`states.py:3-8, :10-14`). A stored state adds edges, diagram changes in `docs/architecture/state-machines.md`, parity with `tests/v1/unit/test_state_tables.py:1-5`, a state-change event (`writer.py` transition, `events.py:24` for missions), and a migration.
- input-required depends on attention reads. A stored state would copy them and go stale.
- ADR-0050 §1 says the assistant layer "owns no mission, plan, task or execution state, and Core stays the single writer" (`docs/architecture/decisions/ADR-0050.md:24-29`). Its consequences say a proposal needing a new loop, router, memory or approval path must supersede it (`:112-113`). A stored A2A state would be a second lifecycle.

Only an external A2A endpoint with its own durable task ids would need more. Even then it is an adapter with its own table outside Core, not a Core state. Out of scope here (open question 10).

## 5. Invariants that must not change

- The edge table and terminal sets (`states.py:52-366`, `:426-428`). PV-23 adds no edge.
- Transition refusal: a non-edge is refused (`writer.py:302-303`); a guarded edge without a proof is refused (`writer.py:317-320`). Terminal states have no outgoing edge, so transitions out of them are refused.
- State-change events: each move emits `<machine>.state_changed` in the same transaction (`writer.py`, transition; `events.py:24` for missions). No display label adds or renames an event.
- Digests: `Plan.digest` is sha256 and validated (`entities.py:970, :989-990`); `Execution.plan_digest` (`:1160`) and `end_state_digest` (`:1188`); the binding digest over a fixed body (`archeus/core/domain/actions.py:120-127`); `request_hash` over command args (`writer.py:103-107`). No display label goes into any hashed body.
- Raw state names are validated: an unknown state is refused (`entities.py:154-162`).
- Frozen fields: Task (`entities.py:1050-1053`), Verification (`:1346-1347`).

## 6. Compatibility with stored data and old clients

- Stored rows hold raw state strings. Under option (b) nothing is stored: no migration, no backfill.
- Old clients read the raw `state` field and event payloads (for example `mission.state_changed` with from and to). Both stay unchanged. The display value is an extra, additive field that old clients ignore.
- The attention item's `state` (`attention.py:55-58`) stays raw. A display value must never replace it.
- The seven A2A words appear in no stored file today, so there is no stored data to convert. Only the card status file (the coordinator's file board, not Core) would use them.
- A state added to `states.py` later must fail a test until it has a display value. It must not default to working.

## 7. Out of scope (ADR-0050)

- No second mission system, board, router or approval path (`ADR-0050.md:1, :112-113`). PV-24 (claim locks, dependencies) is parked and separate.
- No A2A transport or HTTP server. The research says "Do not adopt A2A as transport" (`docs/research/2026-12-agent-coordination-research.md:75`).
- No change to the card status file format (PV-28, `ARCHEUS_V2_ASSISTANT_LAYER.md:507`).
- No change to approval, policy or verification logic, and no change to `Writer.update()`.

## 8. Failure modes

| Failure | Effect | Guard |
|---|---|---|
| A new Core state with no display value | Shown as working silently | Test that every `states.states(machine)` member has a mapping |
| Mission FAILED shown as terminal | A client stops watching a mission that is about to replan (`states.py:103`) | Mapping test: FAILED is not terminal in display |
| BLOCKED always shown as input-required | False "waiting on you" for resource waits (`attention.py:89-96`) | Rule reads the attention reason, not the state |
| Killed execution shown as failed after a user stop | Wrong outcome in reports | Rule reads `stop_reason` (`entities.py:1131`) |
| Display value written into a digested body | Plan or binding digest changes; approvals break | Digest pin tests |
| Display value replaces raw `state` | Old clients break | Additive-field test |
| Terminal refusal assumed for `update()` | A non-state field of a COMPLETED row can change if the caller does not check (`writer.py:218-246`; callers check at `commands.py:481`, `conversation.py:716`) | Documented gap; open question 8 |
| Case mismatch (A2A CANCELED, Core CANCELLED) | Lookup misses | Map by table, not by string |

## 9. Test plan outline (red test names, no code)

Written first, all red until the display function exists:

1. `test_every_core_state_has_a_display_value` (fails on a state with no mapping)
2. `test_display_values_are_the_seven_a2a_names_plus_listed_extensions`
3. `test_mission_failed_is_not_terminal_in_display`
4. `test_blocked_without_open_question_shows_working_with_reason`
5. `test_blocked_with_planning_question_shows_input_required`
6. `test_pending_approval_shows_input_required`
7. `test_execution_killed_after_stop_shows_canceled`
8. `test_execution_killed_without_stop_shows_failed`
9. `test_display_terminal_set_matches_states_terminal_per_machine`
10. `test_display_value_is_additive_and_raw_state_unchanged_in_api`
11. `test_attention_item_state_stays_raw`
12. `test_plan_digest_and_binding_digest_unchanged_by_display_value`
13. `test_state_changed_event_payload_unchanged`
14. `test_state_table_unchanged` (the existing `test_state_tables.py` stays green)
15. `test_transition_refuses_edge_out_of_terminal_state` (pins current behaviour)
16. `test_update_on_terminal_row_refused` (red today; only if open question 8 says yes)

## 10. Open questions for the owner

1. **Display/API only, or a stored state?** Recommend display/API only (section 4). A stored state needs a reason that the display cannot meet.
2. **Does AUTH_REQUIRED belong?** Recommend no for the task vocabulary. Keep account sign-in as the attention reason `reauth` (`attention.py:22`). F10 lists it (`research:44-45`); change 7 drops it with no reason (`research:65`).
3. **Mission BLOCKED: input-required or working?** Recommend input-required only while a planning question is open (`attention.py:85-88`). Otherwise working, with reason blocked.
4. **Mission FAILED shown as what?** It is open in Core (`states.py:103`). Recommend working with reason "replan pending", never terminal. Making Core FAILED terminal is a separate card, not PV-23.
5. **Paused, lost and skipped have no A2A name.** Recommend Archeus extension labels beside the seven. Paused must not map to input-required.
6. **Mission reject (`states.py:92`) ends CANCELLED: canceled or rejected?** Recommend canceled, with reason rejected read from the approval row (`states.py:226`).
7. **Execution ENDED_KILLED: canceled or failed?** Recommend canceled when `stop_reason` (`entities.py:1131`) shows a user or e-stop stop, failed otherwise. The owner should confirm the `STOP_REASONS` values before the rule is written.
8. **Should the writer refuse edits to terminal rows in `update()`?** Recommend no change in PV-23. Document the gap, file a separate card with a red test (test 16).
9. **Where does the value appear?** Recommend an additive field `display_state` on API responses and attention items only. Never in events or digests. The name avoids coupling Core to A2A.
10. **Does the owner want an external A2A endpoint?** Recommend no in V2 (`research:75`). If yes, it is an adapter with its own table and its own decision.
