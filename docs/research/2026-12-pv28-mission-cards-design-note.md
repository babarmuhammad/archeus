# PV-28 design note: mission cards (client view of a plan's tasks)

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `expected_output` (Task field) at `archeus/core/domain/entities.py:1133` (was :1065); `CARD_TYPES` at `archeus/core/domain/entities.py:732` (was :684-686); `_card` at `archeus/core/application/conversation.py:271` (was :175-176); `CardRef` at `clients/app/src/surfaces/Now.tsx:552` (was :454-489).

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/core/application/conversation.py:175-176` -> line 270 (`_card` defined there, moved from line 175); `clients/app/src/surfaces/Now.tsx:454-489` -> line 551 (`CardRef` defined there, moved from line 454). 

Checkout for every file:line in this note: branch `pv20-int36` at base `d8f88e65`, read in a card worktree of that commit (`pv20-fyq742`). Every line number below was opened on that base. Where another PV-28 note cites a different line for the same code, that note used an older checkout. Re-read in r67 (card fyq752) on base `5f52bb6d`: the code, doc and client cites in sections 2 to 8 hold the cited content there (sampled, see `docs/research/2026-12-v2-notes-consistency-r67.md`).

Status: design note only. No code, no tests run, no network. Nothing in V2 production phases is authorised by this note. A build needs its own card and red tests first.

Scope: the owner's card idea for PV-28 (the client view). The Core field gaps (base revision, verification command, review gate) are not restated here. They are in `docs/research/2026-12-pv28-task-fields-design-note.md` and `docs/research/2026-12-pv28-code-evidence-addendum.md`. This note says where the card depends on them and does not repeat their owner questions. The index (`docs/research/2026-12-v2-owner-decisions-index.md`, section 2.3) already holds PV28-Q1 to PV28-Q12 for those fields.

## 1. What a mission card is

The row (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:507`) asks for each mission's Tasks to be shown as self-contained cards in the clients. A card holds: objective, expected output, boundaries, touches, acceptance, the base revision the task was cut from, the verification command, and the review gate. The row gives the reason: "owner idea: cards give each mission clarity" (same line). The coordinator card format it maps to is research change 4 and 5: file ownership per card (`docs/research/2026-12-agent-coordination-research.md:62`) and a base commit SHA on each card (`:63`).

Plain reading: one Task = one card. A card is a view. It answers "what is this task, what must it produce, what may it touch, how is it checked". It does not run anything and does not write state.

Owner idea as the row words it: a card per Task. The word "mission card" is already taken in V1 (see section 2, item 3). This note uses "task card" for the new view and keeps "mission card" for the chat reply.

## 2. What V1 already has and reuses

### 2a. Task and plan data already reach the client

- The Task entity holds the card fields: `objective` (`archeus/core/domain/entities.py:1133` (was :1065 at 5a498a8c)), `expected_output` (`:1066`), `boundaries` (`:1067`), `touches` (`:1072`), `acceptance` as `{text, check}` (`:1079`; the check values are `CRITERION_CHECKS` at `:778`). `estimate` is at `:1080`.
- The dispatch contract on Task is frozen per plan version (`_FROZEN` at `:1050-1052`). A card therefore shows a stable text for a given plan version. The card can show `plan_version` next to it.
- The plan read path sends each task as a full entity dict. `get_plan` builds `tasks` from `view(t)` (`archeus/core/application/queries.py:478` (was :464 at 5a498a8c)), and `view()` returns `row.entity.to_dict()` plus row metadata (`queries.py:58-61` (was :53-56 at 5a498a8c)). So `objective`, `expected_output`, `boundaries`, `touches` and `acceptance` reach the client today. (Route to client: `archeus/api/routes.py:145-147` (was :144-146 at 5a498a8c) returns `queries.mission_plan`; the schema filter in `archeus/api/schemas.py` was not traced: UNVERIFIED that nothing is dropped.)
- The client type `Task` (`clients/app/src/api/generated.ts:1291-1301` (was :1266-1276 at 5a498a8c)) declares `acceptance` and an index signature `[field: string]: unknown`. The fields `objective`, `expected_output`, `boundaries` and `touches` are not typed there. The client would type them by hand or regenerate the file (UNVERIFIED: whether the generator reads the Python schema or an OpenAPI file).
- The plan in force comes from `mission_plan` (`queries.py:500-509` (was :486-495 at 5a498a8c)): the latest version, with every version listed. `MissionPlan` is typed at `generated.ts:738-742`.

### 2b. The plan tab already shows tasks, but thinly

- `TaskRow` in `clients/app/src/surfaces/Mission.tsx:473-483` (was :472-481 at 5a498a8c) shows: state badge, key, title, kind, an "after" hint from `depends_on`, and the merge state. It does not show objective, expected output, boundaries, touches or acceptance. This is the gap the card closes.
- `PlanEditor` (`Mission.tsx:356` (was :355 at 5a498a8c)) edits the same fields. Its field list is `SPEC` (`Mission.tsx:349` (was :348 at 5a498a8c)): key, title, kind, objective, expected_output, boundaries, depends_on, action_classes, capabilities_required, min_model_tier, effort, workspace_mode, touches, refs, serves, inputs, acceptance, estimate. The acceptance editor is at `Mission.tsx:400-413`.
- So the card is a read view of the same fields the editor writes. It needs no new write path.

### 2c. Chat reply cards exist and are a different thing

- The chat reply card is `{type, ref, ...}` on a Message (`archeus/core/domain/entities.py:732` (was :684-686 at 5a498a8c) lists `CARD_TYPES`; `Message.cards` is at `:711`, validated at `:717-723`).
- The helper is `_card(type_, kind, id_, **extra)` (`archeus/core/application/conversation.py:271` (was :175-176 at 5a498a8c)). An approval card is built at `conversation.py:116-131` [STALE at 27f85cbf: the approval card is built in `approval_card` at conversation.py:212-223; :116-131 is `_idea`] and holds the ref only.
- A mission reply card is `_card('mission', 'mission', ...)`, used at `conversation.py:250`, `:527` and `:540` [STALE at 27f85cbf: none of these is a `_card('mission', ...)` call; those are at conversation.py:363, :385, :404, :472, :691, :704]. The V1 docs call it "mission card" (`docs/architecture/ARCHEUS_V1_CONVERSATIONAL_ORCHESTRATION.md:374` and `:608`).
- Client rendering: `CardRef` (`clients/app/src/surfaces/Now.tsx:552` (was :454-489 at 5a498a8c)) turns a generic card into a link to the live object, labelled by type (`:484-485`). Challenge, clarification, approval, estop, stop, route_explanation and change cards render inline action panels instead (`:456-482`). Kind `mission` renders `LiveMission` (`Now.tsx:779` (was :638 at 5a498a8c)). Cards hold refs, never copies (`Now.tsx:779` (was :317 at 5a498a8c)).
- Decision: the task card is not a chat card. It lives in the mission's Plan view. Adding a `task` card type to `CARD_TYPES` would add a Message shape the chat and the TUI would have to render. The row does not ask for that.

### 2d. Events and state

- Task events exist: `task.created` and `task.state_changed` (`archeus/core/domain/events.py:37-38`), and `integration.state_changed` for the merge-back (`events.py:86-87`). A card that shows the state reads the current row. It does not need a new event.
- The task state field is `Task.state`, initial value in the state table (`entities.py:1104` (was :1042 at 5a498a8c) is the `_STATE` declaration). PV-23 defines the display vocabulary for it (`docs/research/2026-12-pv23-state-vocabulary-design-note.md`).
- Mission-level git fields exist: `Mission.integration_base` (`entities.py:920` (was :859 at 5a498a8c)) and `integration_head` (`:860`). These are the mission branch, not a per-task base.

### 2e. Verification and review data exist, per check, not per card

- `Verification` holds `base_revision` and `revision` (`entities.py:1446` (was :1339 at 5a498a8c) class; `base_revision` at `:1360`) and is written after a run. A card can show the last verification of a task. It cannot show a planned base. That is the gap in the task-fields note.
- The verification command today is project-level: `evidence.commands` returns the test and build commands of the latest completed inspection (`archeus/core/verification/evidence.py:29-50`; the fields are `RepositoryInspection.test_commands` at `entities.py:455` (was :428 at 5a498a8c)). A card cannot show "the command for this task" until the task-fields note settles it (PV28-Q2, PV28-Q3 in the index).
- `Review` (`entities.py:1505` (was :1412 at 5a498a8c)) is per mission, not per task. A review gate per task is a Core change. Out of scope here.
- Stale checks already exist for context, not for the git base: `planner.currency(conn, mission, package_id)` (`archeus/core/planning/planner.py:350`) is read in `get_plan` (`queries.py:486` (was :466-472 at 5a498a8c)). A card can show "context current or not" today from `get_plan`'s `current` and `why`. That is not a git-base check.
- Mission-head notes exist: `note_integration_head` (`archeus/core/application/verification.py:556-562` (was :560-566 at 5a498a8c)) records the mission branch head; a verification of another head is stale from then on.

## 3. Seams the card touches

| Seam | File and line | Touch | Risk |
|---|---|---|---|
| Plan read (existing) | `archeus/core/application/queries.py:470-496` (was :456-481 at 5a498a8c), `:500-509` (was :486-495 at 5a498a8c) | none; read only | a field added to Task appears in the card without a client change |
| Route (existing) | `archeus/api/routes.py:145-147` (was :144-146 at 5a498a8c) | none | UNVERIFIED that the response schema passes every Task field (`archeus/api/schemas.py`) |
| Generated client type | `clients/app/src/api/generated.ts:1291-1301` (was :1266-1276 at 5a498a8c) | add typed fields, or regenerate | a generator change touches every consumer |
| Plan tab row | `clients/app/src/surfaces/Mission.tsx:473-483` (was :472-481 at 5a498a8c) (`TaskRow`) | replace or expand the row | the editor state (`PlanEditor`, `:355`) must not change |
| Chat cards | `archeus/core/domain/entities.py:732-734` (was :684-686 at 5a498a8c); `Now.tsx:552-590` (was :454-487 at 5a498a8c) | none, by decision (section 2c) | a new card type would reach chat and the TUI |
| Task fields for base and command | `docs/research/2026-12-pv28-task-fields-design-note.md` | a later Core card | the card shows "not set" until that card lands |
| State display | PV-23 note | reads its display value | a raw state shown until PV-23 is accepted |

## 4. Open questions for the owner

Each has one recommendation. Nothing here is accepted.

1. **Q1. Plan tab view, or a new chat card type?** Recommend: the plan tab view only (section 2c). No `task` entry in `CARD_TYPES` (`entities.py:732` (was :684 at 5a498a8c)).
2. **Q2. Name: "mission card" or "task card"?** The word "mission card" already means the chat reply card (`conversation.py:250` [STALE at 27f85cbf: `_card('mission', ...)` call sites are at conversation.py:363, :385, :404, :472, :691, :704]). Recommend: "task card" for the new view, in the UI and in new docs. Keep "mission card" for the chat reply. The V2 row is titled "Mission cards" (`ARCHEUS_V2_ASSISTANT_LAYER.md:507`), so renaming the row is also the owner's call.
3. **Q3. Which fields show now?** Recommend: `objective`, `expected_output`, `boundaries`, `touches`, `acceptance`, `kind`, `depends_on`. These exist today (section 2a). The base revision, verification command and review gate show only after the task-fields Core card lands (PV28-Q1 to PV28-Q4).
4. **Q4. Read only, or editable on the card?** Recommend: read only. Edits stay in `PlanEditor` (`Mission.tsx:356` (was :355 at 5a498a8c)), which already writes the plan. No second write path.
5. **Q5. Which plan does the card show?** Recommend: the plan in force from `mission_plan` (`queries.py:500-509` (was :486-495 at 5a498a8c)), with its `plan_version`. Older versions are not shown as cards.
6. **Q6. Raw state or display state on the card?** Recommend: the raw `state` until PV-23's display value is accepted. Then the display value, with the raw state in a tooltip or a detail line.
7. **Q7. Where does the card appear?** Recommend: the mission's Plan tab only. Not in the Now thread, which is the chat (`Now.tsx`).
8. **Q8. Stale-base line on the card now?** Recommend: no git-base line until PV28-Q1 and PV28-Q10 are decided. Show the existing context `current`/`why` from `get_plan` (`queries.py:486` (was :466-472 at 5a498a8c)) and label it as context, not as the git base.
9. **Q9. Confirm V2 for the client view.** Recommend: V2, as PV28-Q7 already says (index line 70). PV28-Q7 also says the card view comes after the Core fields land, while Q3 above would show the existing fields first. The owner picks that order. This note does not move the card into V1.x.

## 5. Risks and failure modes

| Risk | Cause | Guard |
|---|---|---|
| Empty objective shown as a blank card | `Task.objective` defaults to `''` (`entities.py:1132` (was :1065 at 5a498a8c)); the planner schema requires it (`archeus/core/planning/planner.py:66`) | show "no objective set" text, do not hide the card |
| Model text rendered as markup | task text comes from planner output (`planner.py:49`) | React escapes text by default; a test that a `<script>` string renders as text |
| Long text clipped | the card is a text view; the documentation rule forbids clipping labels or values without the full text shown elsewhere | wrap text (`overflow-wrap: anywhere`); no ellipsis on acceptance text |
| Card read as a live approval | acceptance text sounds like a command | the card is data; it has no action buttons |
| Stale card after a replan | a replan makes a new plan version | show `plan_version`; the card reads the plan in force only |
| Field shown but never filled by planner | `expected_output` is required by the planner schema but the Task default is `''` | show the state of each field, not a green tick |

## 6. Out of scope

- Core field additions (base revision, verification command, review gate). Task-fields note and its questions.
- Any stale-base enforcement, spawn check or dispatch refusal.
- A new chat card type, a new event, or a new state.
- Editing a task from the card. The plan editor keeps that.
- The coordinator card file format (outside git; not read for this note, see section 7).
- An external A2A endpoint.
- Any V2 production phase.

## 7. Sizing for a later build (client view only)

Hours, judgement, not measured. Excludes the Core field work, which has its own card.

| Item | Low | Likely | High |
|---|---|---|---|
| Typed fields in `generated.ts` (or regenerate) | 0.5 | 1 | 2 |
| Task card component in `Mission.tsx` (fields in section 4 Q3, plan-in-force only, escaped text, wrap) | 2 | 3 | 5 |
| Tests: one per shown field, markup escape, no action buttons, plan version shown | 1 | 1.5 | 3 |
| Styles and both viewport checks (wide and 390 px, light and dark) | 0.5 | 1 | 2 |
| Total, client view | 4 | 6.5 | 12 |

Core work for the three missing fields is not in this total. Use the task-fields note's own sizing, which this note does not give.

## 8. Test plan outline (names only, not written here)

1. `test_task_card_shows_objective_expected_output_boundaries_touches_acceptance`
2. `test_task_card_reads_plan_in_force_only`
3. `test_task_card_text_is_escaped`
4. `test_task_card_has_no_write_control`
5. `test_empty_objective_shows_placeholder`
6. `test_plan_tab_row_still_shows_state_badge_and_merge_tag`
7. `test_card_fields_match_plan_editor_spec` (names must match `Mission.tsx:348` [STALE at b07c4011: clients/app/src/surfaces/Mission.tsx:348 is the SPEC const (task fields a plan edit carries); no test_card_fields_match_plan_editor_spec in the repo])

## 9. Sources and UNVERIFIED items

Read on base `d8f88e65`:

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:502-507` (PV-23 to PV-28 rows).
- `docs/research/2026-12-agent-coordination-research.md:8, 10, 62, 63, 65`.
- `docs/research/2026-12-pv28-task-fields-design-note.md` section 9 and `docs/research/2026-12-pv28-code-evidence-addendum.md` section 9 (questions referenced, not restated); index section 2.3 at `docs/research/2026-12-v2-owner-decisions-index.md:60-70`.
- `docs/research/2026-12-pv23-state-vocabulary-design-note.md` (format and the display-value rule).
- `archeus/core/domain/entities.py`: `CARD_TYPES` 732-734 (was :684-686 at 5a498a8c), `Message.cards` 761, validated 766-772 (was :711-723 at 5a498a8c), `RepositoryInspection.test_commands` 455 (was :428 at 5a498a8c), `Mission` 853 (was :799 at 5a498a8c), `integration_base` 920 (was :859 at 5a498a8c), `success_criteria` 904 (was :843 at 5a498a8c), `Task` 1102 (was :1040-1082 at 5a498a8c), `Verification` 1419 (was :1339 at 5a498a8c) and `base_revision` 1446 (was :1360 at 5a498a8c), `Review` 1505 (was :1412 at 5a498a8c), `Approval` 2139 (was :2002 at 5a498a8c).
- `archeus/core/domain/events.py:37-38, 82, 86-87`.
- `queries.py:58-61, 470-496, 500-509` (was :53-56, 456-481, 486-495 at 5a498a8c).
- `conversation.py:116-131` [STALE at 27f85cbf: approval card is in `approval_card` at conversation.py:212-223], `conversation.py:271` (was :175-176 at 5a498a8c), `250`, `527`, `540` [STALE at 27f85cbf: none is a `_card('mission', ...)` call; those are at conversation.py:363, :385, :404, :472, :691, :704].
- `archeus/core/application/verification.py:556-562` (was :560-566 at 5a498a8c); `archeus/core/verification/evidence.py:29-50`; `archeus/core/planning/planner.py:49, 66, 350`; `archeus/api/routes.py:145-147` (was :144-146 at 5a498a8c).
- `clients/app/src/surfaces/Mission.tsx:349, 356, 400-413, 473-483` (was :348, 355, 472-481 at 5a498a8c); `clients/app/src/surfaces/Now.tsx:317, 552-590, 779` (was :454-487, 638 at 5a498a8c); `clients/app/src/api/generated.ts:755-759, 1291-1301` (was :738-742, 1266-1276 at 5a498a8c).
- `docs/architecture/ARCHEUS_V1_CONVERSATIONAL_ORCHESTRATION.md:374, 608` (the "mission card" term).

UNVERIFIED:

- The response schema (`archeus/api/schemas.py`) passes every Task field through to the client. Not traced.
- Whether `generated.ts` comes from a Python schema or an OpenAPI file, and how it is regenerated. Not traced.
- The coordinator card format (the card file outside git, as the row says). Not read. Its field names `scope, accept, verify, review` come from the row (`ARCHEUS_V2_ASSISTANT_LAYER.md:507`), not from the file.
- Whether any client test names `TaskRow`, `data-task`, `PlanEditor` or `MissionPlan`. A grep of `clients/app/test` for those names found none; the names occur only in `clients/app/src` (`Mission.tsx`, `generated.ts`), 16 lines at `d8f88e65`. Not a full read of the 113 files in `clients/app/test`.
- The sizing hours. Judgement only, no build attempted.

No denials. No network access used. No personal data in this note.
