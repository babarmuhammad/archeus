# V2 notes: claim audit of the mission, attention and task-state rules

Card fyq1430, phase A1, kind docs. Checked at `6aa53abd` (worktree `D:/archeus-worktrees/pv20-fyq1430`, branch `pv20-fyq1430`). Docs only: no product code, no test run, no network. Each STALE marker added in this round is dated 2026-12-11 and sits after the sentence it contradicts. No claim was reworded or deleted. Cite drift (a right behaviour at a wrong line) is recorded in the verdict column as "cite drift" and not marked.

## Method

1. Scope: the V2 design notes under `docs/research/` that match `2026-12-pv*`, `2026-12-xr*` or `2026-12-v2-*` with `-note`, `-draft` or `-entry`, and that mention `missions.py`, `attention.py`, `states.py`, `attention_items`, or a mission or task state name (`git grep -l`, then read the hits). Round records (`v2-notes-consistency-r*`, `v2-doc-audit-r*`, `v2-cite-sweep-r*`, `v2-notes-weak-cites-r*`), `docs/architecture`, and the two earlier audit tables (`2026-12-v2-execution-claims-audit.md`, `2026-12-v2-conversation-claims-audit.md`) are not re-checked. Rows already verdicted by the execution audit (fyq1429) are not repeated here.
2. Code read at `6aa53abd`: `archeus/core/domain/states.py` (the edge table, `_GUARDED`, `TABLE`, `states`, `initial`, `terminal`); `archeus/core/application/attention.py` in full (177 lines); the mission and task transition sites in `archeus/core/application/commands.py`, `work.py`, `authorization.py`, `verification.py`, `executions.py`, `engine.py`, `grammar.py`; `archeus/core/domain/guards.py` (the mission guards); `archeus/core/domain/entities.py` (field lines); `archeus/core/domain/events.py`; `archeus/core/routing/router.py` and `archeus/core/application/resources.py` (route result); `archeus/core/verification/worker.py` (review due); `archeus/api/routes.py` (the attention routes); `tests/v1/unit/test_v2_seams_pin.py` (read only, not run).
3. Mechanical check: the in and out edge lines of all 17 mission states and all 12 task states in the state tables of `2026-12-pv23-state-vocabulary-design-note.md` were compared with the edges parsed from `states.py` at `6aa53abd`. All 29 match (the terminal edge lines cited as "terminal :N" match the END edges).
4. For every sentence in scope that states what the code does today (not a proposal), the cited code was opened and the behaviour traced through the branch that decides it. A trigger "is fired" only when a call site was found (`git grep` on the quoted trigger name across `archeus/`).
5. Verdict rule: HOLDS (the behaviour the sentence states is what the code does; a line-number error alone is cite drift); CONTRADICTED (the stated behaviour is not what the code does; the code line is given); UNCLEAR (the code read does not settle it). Proposals ("would", "should", "proposed", "recommend", options, display-value mappings, owner questions) are out of scope and not in the table. A HOLDS row marked "qualified" is true only for the path named in its code column.
6. Each CONTRADICTED row got a dated STALE marker after its sentence, in the `[STALE at <sha>, <date> (<card>): ...]` form used by the execution audit. The one row that depends on a stated code path (pv23-design:163, approval rejection to BLOCKED) was read against `authorization.py:776-778` and is HOLDS (qualified), not marked.

## Table

Columns: note:line | claim (short) | verdict | code line at 6aa53abd. Rows are grouped where one sentence block cites several lines. Note short names: pv15 = `2026-12-pv15-spoken-attention-design-note.md`; pv23-adr = `2026-12-pv23-state-vocabulary-adr-draft.md`; pv23-design = `2026-12-pv23-state-vocabulary-design-note.md`; pv24 = `2026-12-pv24-claim-lock-board-design-note.md`; pv24-pv26 = `2026-12-pv24-pv26-placement-note.md`; pv25 = `2026-12-pv25-reports-as-data-design-note.md`; pv26 = `2026-12-pv26-evaluator-rubric-design-note.md`; pv27-adr = `2026-12-pv27-resource-gate-adr-draft.md`; pv28-code = `2026-12-pv28-code-evidence-addendum.md`; pv28-task = `2026-12-pv28-task-fields-design-note.md`; pv4 = `2026-12-pv4-spoken-output-design-note.md`; pv17 = `2026-12-pv17-mcp-server-tool-design-note.md`; xr8 = `2026-12-xr8-design-note.md`.

| note:line | claim | verdict | code line |
|---|---|---|---|
| pv15:43 | F10: read over rows; item names its row, state and reason; order kind then oldest; nothing scored | HOLDS (cite drift) | attention.py:65-70 (`_item`), 127-128 (sort) |
| pv15:44 | F11: seven kinds | HOLDS | attention.py:19 |
| pv15:45 | F12: item carries reason, reason_code, mission_id, project_id, since (the open index is the API doc, not read) | HOLDS (qualified) | attention.py:65-70 |
| pv15:46 | F13: GET /v1/attention, scope observe | HOLDS (cite drift) | routes.py:1406 (handler 686-690) |
| pv15:53 | F20: since is the row's updated_at; reprioritise updates priority alone; mission items take since from the row | HOLDS (cite drift) | commands.py:502-503; writer.py:240; attention.py:70 |
| pv15:127 | the attention route has no cursor | HOLDS | routes.py:686-690 (handler reads only `now` and homes) |
| pv15:129 | no test for reason contents under real data | NOT CHECKED | test-coverage claim, not a code-behaviour claim |
| pv23-adr:45 | states.py `_EDGES` 52-366; TABLE 388-390; states() 406-415; initial() 418-423; terminal() 426-428 | HOLDS | states.py:52, 388-390, 406-415, 418-423, 426-428 |
| pv23-adr:52 | attention.py is a read over rows | HOLDS | attention.py:1-7 |
| pv23-adr:56 | attention() is at :61-115 | HOLDS (cite drift) | attention.py:73-129 |
| pv23-adr:58 | AWAITING_HUMAN verification is an item (attention.py:71-80) | HOLDS (cite drift) | attention.py:83-92 |
| pv23-adr:58 | ERROR verification is an item only when holds_mission is set (:74-75; entities.py:1461) | HOLDS (cite drift) | attention.py:86-87; entities.py:1461 |
| pv23-adr:59 | a planning question on a mission not COMPLETED, CANCELLED or FAILED is an item (:85-88) | HOLDS (cite drift) | attention.py:97-102 |
| pv23-adr:60 | a BLOCKED mission held from EXECUTING is an item only when _no_resource finds a blocked route for every BLOCKED task; no BLOCKED task gives none | HOLDS (cite drift) | attention.py:38-52, 103-110 |
| pv23-adr:67 | mission state events carry from, to and reason | HOLDS | events.py:24 |
| pv23-adr:103 | edges into mission BLOCKED: states.py :81, :84, :86, :95, :106, :109; out :99, :113 | HOLDS | states.py:81, 84, 86, 95, 99, 106, 109, 113 |
| pv23-adr:106 | dispatch path: a pending Approval is created, then the mission is blocked | HOLDS | authorization.py:597-599 |
| pv23-adr:107 | route path: an approval is requested, then the mission is blocked | HOLDS (cite drift) | work.py:363-367 |
| pv23-adr:109 | an ERROR verification holds the mission while it is EXECUTING (verification.py:393) | HOLDS | verification.py:373-382 (hold()), 385-393 (_hold) |
| pv23-adr:113 | dispatch path (ASK): the task stays READY, the mission is blocked, the Approval item carries the mission id, and no mission-kind item is written | HOLDS (cite drift) | work.py:345-348; authorization.py:597-599; attention.py:76-82, 38-52 |
| pv23-adr:114 | route path: the task moves to AWAITING_APPROVAL, not BLOCKED | HOLDS | work.py:362-364; states.py:140 |
| pv23-adr:115 | path_too_long: the task returns to READY and no mission item is written (the refuse docstring; checked in code, not only the docstring) | HOLDS | executions.py:48, 356, 362-366, 710-713 (_respond, uncharged: execution_failed_retry) |
| pv23-adr:123 | edges into Task BLOCKED states.py :139, :143, :149; out :153, :156 | HOLDS | states.py:139, 143, 149, 153, 156 |
| pv23-adr:123 | attention has no task-kind item | HOLDS | attention.py:19 |
| pv23-adr:127 | Task AWAITING_APPROVAL in :140-141, out :142-143 | HOLDS | states.py:140-143 |
| pv23-adr:128 | a PENDING Approval is an attention item (1:1) | HOLDS (cite drift) | attention.py:76-82 |
| pv23-adr:161 | attention reads derive from rows and change with no state write | HOLDS (cite drift) | attention.py:73-129 (read only) |
| pv23-adr:176 | Mission FAILED: in :97, out :103 and :115 | HOLDS | states.py:97, 103, 115 |
| pv23-adr:238 | account sign-in is attention reason `reauth` (attention.py:22) | HOLDS | attention.py:22 |
| pv23-adr:242 | mission reject ends CANCELLED (states.py:92) | HOLDS | states.py:92 (the :226 cite is the approval REJECTED terminal, not a mission edge) |
| pv23-adr:250 | dispatch and route paths block the mission while an Approval is PENDING | HOLDS | authorization.py:599; work.py:367 |
| pv23-adr:251 | BLOCKED after path_too_long: the mission waits for the user (executions.py:49-51); no attention item | HOLDS (cite drift) | executions.py:50-52; attention.py:38-52 |
| pv23-adr:253 | KINDS has no task kind (pinned by test_v2_seams_pin.py:164-167) | HOLDS | attention.py:19; tests/v1/unit/test_v2_seams_pin.py:164-167 (read) |
| pv23-design:14 | Core states per machine from one edge table (states.py:52-366); "waiting on the user" is derived from rows | HOLDS (cite drift) | states.py:52-366; attention.py:73-129 |
| pv23-design:21 | terminal() is states.py:426-428 | HOLDS | states.py:426-428 |
| pv23-design:23 | Mission: 17 states; initial CREATED :78; state field entities.py:855 | HOLDS | states.py:78; entities.py:855 |
| pv23-design:24-44 | Mission in/out edge lines of all 17 states (script-checked) | HOLDS | states.py:78-117 |
| pv23-design:32 | APPROVAL_REQUIRED is input-required via a pending Approval with mission_id (entities.py:2162; attention.py:64) | HOLDS (cite drift) | entities.py:2162; attention.py:76-82 |
| pv23-design:37 | BLOCKED: attention lists the mission via a planning question (:85-88), no_resource (:89-96) or verification AWAITING_HUMAN (:71-80) | HOLDS (cite drift) | attention.py:97-102, 103-110, 83-92 |
| pv23-design:45 | Task: 12 states; initial PENDING :134; state field entities.py:1104 | HOLDS | states.py:134; entities.py:1104 |
| pv23-design:47-60 | Task in/out edge lines of all 12 states (script-checked) | HOLDS | states.py:134-161 |
| pv23-design:56 | Task BLOCKED: in :139, :143, :149; out :153, :156 | HOLDS | states.py:139-156 |
| pv23-design:88 | AWAITING_HUMAN (verification): in :237, out :238-239; attention verification item | HOLDS (cite drift) | states.py:237-239; attention.py:83-92 |
| pv23-design:89 | ERROR (verification): in :236, out :240; holds the mission (attention :74-75; entities.py:1461) | HOLDS (cite drift) | states.py:236, 240; attention.py:86-87; entities.py:1461 |
| pv23-design:97 | Approval PENDING: in :218, out :219-222 | HOLDS | states.py:218-222 |
| pv23-design:102 | Plan DRAFT: in :124, out :125; transient inside one transaction (:119-122) | HOLDS | states.py:119-125 |
| pv23-design:154 | auth-required: no state at any machine; nearest is account UNAUTHENTICATED (states.py:288, :300), reason `reauth` (attention.py:22) | HOLDS | states.py:288, 300; no AUTH_REQUIRED in archeus/; attention.py:22 |
| pv23-design:156 | Plan DRAFT is unmapped (states.py:119-122) | HOLDS | states.py:119-122 |
| pv23-design:160 | Mission FAILED is open in Core (states.py:103, :115) | HOLDS | states.py:103, 115 |
| pv23-design:163 | Task has no rejected terminal; an approval rejection moves a task to BLOCKED (states.py:143) | HOLDS (qualified: route-kind approvals only) | states.py:143; authorization.py:776-778 (kind `route` only) |
| pv23-design:164 | Mission BLOCKED covers challenges, denials, replan budget, questions and resource waits | HOLDS (qualified: questions reach BLOCKED only in the first planning round, REASONING via challenge_raised; in PLANNING or REPLANNING they wait in place) (corrected 2026-12-11, fyq1457, Codex r91) | planning.py:106-108 (REASONING fires challenge_raised); planning.py:110 _block only writes planning_blocked, no state change; p8-design-gate.md:290 (D6); states.py:81 has no caller; commands.py:416; challenges commands.py:444, denials authorization.py:498, replan budget work.py:302-303 and resource waits work.py:376 do hold |
| pv23-design:172 | states.py is authoritative (:3-8, :10-14) | HOLDS | states.py:1-14 |
| pv23-design:178 | the edge table and terminal sets (states.py:52-366, :426-428); PV-23 adds no edge | HOLDS | states.py:52-366, 426-428 |
| pv23-design:189 | the attention item's state stays the raw row state (attention.py:55-58) | HOLDS (cite drift) | attention.py:65-70 |
| pv23-design:236 | account sign-in is attention reason `reauth` (attention.py:22) | HOLDS | attention.py:22 |
| pv23-design:240 | mission reject ends CANCELLED (states.py:92) | HOLDS | states.py:92 |
| pv24:27 | attention cites: docstring 1-7, KINDS 19, the ranges listed; the order sort moved to :116 | HOLDS (cite drift) | attention.py:1-7, 19, 127-128 |
| pv24:28 | OK states.py lines 95, 99, 110, 135, 136, 139, 143, 149, 150, 153, 156 | HOLDS | states.py:95, 99, 110, 135, 136, 139, 143, 149, 150, 153, 156 (each edge's content matches) |
| pv24:66 | Work.ready_tasks: PENDING to READY when deps are DONE; BLOCKED to READY via unblock; requires EXECUTING; DONE = SUCCEEDED, SKIPPED | HOLDS (cite drift) | work.py:310-326; 313; 315-319; 322-325; 54 |
| pv24:67 | edge states.py:135 (PENDING to READY, deps_satisfied) | HOLDS | states.py:135; work.py:319 |
| pv24:68 | Engine._execute runs advance, then ready_tasks, on every step while EXECUTING; it is a poll | HOLDS (cite drift) | engine.py:242-243, 270, 272 |
| pv24:83 | Task BLOCKED via no_eligible_resource (:139) and via rejected from AWAITING_APPROVAL (:143) | HOLDS | work.py:375; authorization.py:776-778 |
| pv24:83 | Task BLOCKED via merge_conflict (:149) | CONTRADICTED | no firing site in archeus/ (grep); verification.py:529-532 runs `conflict` on the integration machine; verification/worker.py:136 reads integration_state |
| pv24:84 | Task cleared by unblock to READY only from ready_tasks (work.py:324), so only while EXECUTING | HOLDS (cite drift) | work.py:322-325; states.py:153 |
| pv24:84 | Mission produced by block from EXECUTING (:95); cleared by unblock to RESUMED through the resume command (commands.py:509, trigger at :518) | HOLDS (cite drift) | states.py:95, 99; commands.py:509-518; block sites authorization.py:589, 599; executions.py:778; verification.py:393, 532; work.py:367, 376 |
| pv24:101 | Task DONE at SUCCEEDED (:150) or SKIPPED (:136, no caller); settle_task in verification.py | HOLDS | states.py:150, 136; verification.py:297; work.py:54 |
| pv24:102 | Mission completes only through REVIEWING to COMPLETED accepted (:110), fired at commands.py:557 (def :551) | HOLDS | states.py:110; commands.py:551-557 |
| pv24:102 | completing a mission does not release tasks | HOLDS | work.py:312-313 (ready_tasks needs EXECUTING); states.py:116 (COMPLETED terminal) |
| pv24:109 | no caller fires the skip trigger; states.py:136 is the only occurrence in archeus/core | HOLDS | grep: `'skip'` as trigger only at states.py:136 (cli/tui/_tables.py:448 is UI) |
| pv24:110 | no cross-mission dependency and no dependency on any Attention item | HOLDS | grep depends_on: plan-scoped (work.py:315-317, graph.py:141); attention.py has none |
| pv24:150 | no claim is stored on an Attention item (attention.py:1-7) | HOLDS | attention.py:1-7; no claimed_by/lease_until in archeus/ |
| pv24:163 | a final FAILED task leaves its dependents PENDING; ready_tasks releases only when every key is DONE (work.py:312-313) | HOLDS (cite drift) | work.py:315-317 |
| pv24:163 | no code fires skip (states.py:136) | HOLDS | grep (see pv24:109) |
| pv24:163 | mission exit from EXECUTING: unrecoverable needs a policy DENY, a missing capability or a user_device declaration (guards.py:263-271) | HOLDS | guards.py:263-271 |
| pv24:163 | task_failed_retryable needs a class outside NOT_RETRYABLE (guards.py:23, :228-235); all_tasks_done needs every non-human task SUCCEEDED or SKIPPED | HOLDS (cite drift) | guards.py:23, 180-186, 228-235 |
| pv24:163 | attention shows no item: mission items need a planning question or a BLOCKED task (attention.py:81-96); no task kind (:19) | HOLDS (cite drift) | attention.py:19, 94-110. The `_respond` "human" sentence in this line was already STALE-marked by fyq1429 |
| pv24:169 | path conflicts are refused, not waited on: _admit returns False and the task stays READY (engine.py:273, :298) | HOLDS (cite drift) | engine.py:293-314 (returns False at 298, 302, 306, 314); engine.py:275 |
| pv24:186 | PV24-Q8: a final FAILED non-retryable task leaves the mission EXECUTING with no exit and no Attention item | HOLDS (qualified: no automatic exit; a user can pause then cancel, or declare it unrecoverable) | guards.py:263-271; attention.py:94-110; states.py:96, 114 |
| pv24:192 | PV24-N2: a claim on Attention items conflicts with the read model (attention.py:1-7) | HOLDS | attention.py:1-7 |
| pv24:251 | Gap r67-2: Engine._execute starts any READY task (engine.py:275-276); dispatch_task checks mission, plan and policy, and no claim holder (work.py:336-349) | HOLDS | engine.py:274-276; work.py:336-349; no claim field in archeus/ |
| pv24:259 | Gap r79-1: _execute starts the first READY task that _admit accepts (engine.py:275-276) | HOLDS | engine.py:275-276 |
| pv24:259 | section 2c describes _admit as the path-conflict check only | CONTRADICTED | engine.py:297-306 (disarm, spawn/route wait, MISSION_PARALLEL) plus the path check at :309-314 |
| pv24:262 | the Task retries or fails by the charged budget (charged_failure, executions.py:720-729); the lost() part is in the execution audit | HOLDS | executions.py:720-729 |
| pv24-pv26:32 | ready_tasks moves a PENDING task to READY when every depends_on key is done (work.py:306-313) | HOLDS (cite drift) | work.py:310-319 |
| pv25:148 | REVIEWING is reachable only through verified (states.py:107; guards.py:196-207; commands.py:555-557) | HOLDS | states.py:107; guards.py:196-207; commands.py:551-557 |
| pv26:33 | Mission reaches REVIEWING via verified: every automatic criterion PASSED and no human criterion open | HOLDS | states.py:107; guards.py:196-207 |
| pv26:34 | verification_failed sends VERIFYING to REPLANNING (states.py:108); no review runs for a failed criterion | HOLDS | states.py:108; worker.py:138 |
| pv26:37 | request_changes sends REVIEWING to REPLANNING (states.py:111) via commands.py:544-550 | HOLDS | commands.py:544-549; states.py:111 |
| pv26:38 | replan budget: used = plan_version - 1 against max_replans; default 2 (guards.py:220-225; entities.py:890) | HOLDS | guards.py:220-225; entities.py:890 |
| pv26:54 | review due only when REVIEWING (worker.py:138); one review per plan; stops after REVIEW_CALL_ATTEMPTS = 2 (verification.py:41) | HOLDS (cite drift) | worker.py:138, 183-190; verification.py:41 |
| pv26:119 | verification_failed moves VERIFYING to REPLANNING (states.py:108) | HOLDS | states.py:108 |
| pv26:136 | PV-23 lists the route to REPLANNING (states.py:108, :111) | HOLDS | states.py:108, 111 |
| pv26:150 | replan_budget_exhausted is checked in REPLANNING (commands.py:277) | HOLDS | commands.py:277 |
| pv26:164 | after the review calls fail, the mission stays REVIEWING until a user reviews it (worker.py:181-188) | HOLDS (cite drift) | worker.py:183-190 |
| pv26:169 | REVIEWING is reachable only through verified; a failing automatic criterion never reaches review | HOLDS | states.py:107-108; guards.py:196-207 |
| pv26:178 | verified requires every automatic criterion PASSED and no open human criterion (guards.py:196-207; states.py:107) | HOLDS | guards.py:196-207; states.py:107 |
| pv27-adr:18 | MOVED executions.py:51 to :52 and _block to :775-778; OK states.py:95, :99, :113 | HOLDS (cite drift) | executions.py:52, 775-778; states.py:95, 99, 113 |
| pv27-adr:88 | today a mission blocked by a resource has no Attention item | CONTRADICTED | work.py:373-376; attention.py:103-110, 38-52 (see STALE marker) |
| pv27-adr:89 | once BLOCKED, the mission waits for the user (states.py:99) | HOLDS | states.py:99; commands.py:509-518 (the only mission unblock path) |
| pv28-code:90 | refuse: the task returns to READY when uncharged; a charged refusal retries while attempts remain | HOLDS (qualified) | executions.py:356, 362-366, 710-716 |
| pv28-task:169 | a stale-base refusal stops the tick at the first admitted READY task (engine.py:275, :276) | HOLDS (cite drift) | engine.py:274-276 |
| pv28-task:170 | the Attention read model has no task kind | HOLDS | attention.py:19 |
| pv4:151 | Core Attention is mutable snapshot data: attention.py reads the pending approvals when called | HOLDS (cite drift) | attention.py:76-82 |
| pv17:63 | list_attention is GET /v1/attention at routes.py:1335 | HOLDS (cite drift) | routes.py:1406 (the route); routes.py:1335 is the execution stream route |
| xr8:87 | grammar: a stop on a mission that is not EXECUTING becomes cancel (grammar.py:160-162) | HOLDS (cite drift) | grammar.py:161-165 |

## Counts

- Rows in the table: 105 (one row per claim or short block of cites; counted from the table with awk on the verdict column).
- HOLDS: 101 (60 plain; 36 carry a "cite drift" note; 5 are HOLDS (qualified), true only for the path named in their code column) (corrected 2026-12-11, fyq1457, Codex r91).
- CONTRADICTED: 3, each with a STALE marker in its note: `2026-12-pv24-claim-lock-board-design-note.md` lines 83 and 259; `2026-12-pv27-resource-gate-adr-draft.md` line 88 (corrected 2026-12-11, fyq1457, Codex r91: `2026-12-pv23-state-vocabulary-design-note.md` line 164 removed, now HOLDS (qualified)).
- UNCLEAR: 0.
- NOT CHECKED: 1 (pv15:129, a test-coverage claim).

Check: 101 + 3 + 0 + 1 = 105. (corrected 2026-12-11, fyq1457, Codex r91)

The in/out edge lines of the 17 mission states (pv23-design:24-44) and the 12 task states (pv23-design:47-60) were checked mechanically against `states.py` and all 29 match. Each table is one grouped row in the count above.

## CONTRADICTED rows (detail)

1. `2026-12-pv24-claim-lock-board-design-note.md:83`: "RUNNING to BLOCKED `merge_conflict`". No code fires the trigger. The merge-conflict path (`verification.py:529-532`) fires `conflict` on the integration machine, blocks the mission, and leaves `Task.state` alone; `verification/worker.py:136` reads `integration_state`. The `merge_conflict` name appears only in `states.py:149` and the UI table `cli/tui/_tables.py:455`. Marked STALE.
2. `2026-12-pv24-claim-lock-board-design-note.md:259`: "Section 2c describes `_admit` as the path-conflict check only". `_admit` (`engine.py:293-314`) also returns False when the node is disarmed (`:297-298`), a spawn or route wait is open (`:301-302`), or the mission is at `MISSION_PARALLEL` (`:305-306`). Marked STALE.
3. `2026-12-pv27-resource-gate-adr-draft.md:88`: "Today a mission blocked by a resource has no Attention item". A resource-blocked mission does get one: `work.py:373-376` blocks the task and the mission on a route with result `blocked`, and `attention.py:103-110` writes the `no_resource` item when every BLOCKED task's last route is `blocked`. Marked STALE.
4. (corrected 2026-12-11, fyq1457, Codex r91) `2026-12-pv23-state-vocabulary-design-note.md:164`: "Mission BLOCKED covers ... questions" is HOLDS (qualified), not CONTRADICTED. A blocking question in the first planning round goes REASONING to BLOCKED through `challenge_raised` (`planning.py:106-108`, as `p8-design-gate.md:290` D6 requires). In PLANNING or REPLANNING it does not: `planning.py:110` (`_block`) only writes `planning_blocked`, so the mission waits in place (`attention.py:97-98`). The `needs_clarification` edge (`states.py:81`) has no caller (`commands.py:416`). No STALE marker is left for this row.

## Deviations from the brief

- `archeus/core/application/missions.py` does not exist at `6aa53abd` (nor did it in the history checked: `git log --all -- archeus/core/application/missions.py` is empty). The mission transitions live in `commands.py`, `work.py`, `authorization.py`, `verification.py`, `executions.py` and `engine.py`; the mission guards in `domain/guards.py`. Claims were checked against those.
- The brief lists mission states "PLANNED, ACTIVE, PAUSED". The mission machine (`states.py:77-118`) has 17 states with no PLANNED or ACTIVE; PLANNED is an idea state, and PAUSED is a mission state. No in-scope note names ACTIVE as a mission state (grep).
- pv23-adr:113-115 and pv23-design rows that use "(was :N at 5a498a8c)" or "(was :N at aea88f21)" cites: the current lines were used; the old cites were not re-checked.
- The earlier execution audit's row pv23-adr:115 (HOLDS) was based on the `refuse()` docstring. This round read `_respond` (`executions.py:710-713`) and the UNCHARGED list (`executions.py:47-49`): the behaviour holds for uncharged refusals, so no change to that row.

## What was not checked

- Proposals, options and recommendations in every in-scope note (pv23-adr sections 3-6 and 9-11 options; pv23-design section 5 and the Q-recommendations; pv24 sections 3b, 4, 5 and the PV24 question list; pv27-adr sections 4-7; pv26 Q-list). These are out of scope by the method.
- The pv23 display-value and kind columns (the proposed mapping), and the pv23-design section 3 display labels beyond the states named in the table rows above.
- Test names and test-coverage statements: pv15:129; pv23-adr:41 (a tests docstring); pv23-adr:208-217 and pv23-design:217-226 (proposed test names); pv24:214, :223; pv27-adr:129. `test_v2_seams_pin.py` was read, not run.
- API schema and doc claims: pv15:45 "open index" (from `docs/architecture/api-reference.md`, not code); the `api-reference.md` cites in pv15:34-46.
- Rows about the execution machine and other machines, already covered by the execution audit or out of the mission and attention scope: pv24:106, :108, :137-139, :172-181, :262 (lost part); pv27-adr:55, :70; pv23-design:44-137 (execution, approval rows beyond the in/out check); pv23-adr:73-99; the automation_run, account_health, session and approval machines beyond the lines above.
- Speech and presence claims (pv4, pv15 open items, pv5): not code claims.
- pv13-readiness-checklist-note: no mission or task state claim found (grep). `2026-12-v2-microphone-threat-entry-draft.md`: "PLANNED" there is a control status label, not a mission state.
- pv27-host-load-reader-note:94 and pv28-code:201 (claims about other notes or ADRs, not code).
- v2-missing-seams-design-note:94 (MISSING Task.base_revision): a Task field claim, not a state claim.
- v2-m11-stt-model-pin-note:70: a question, not a claim.
- The cite checker was not run in this round (line numbers only; the brief asks for claims).
- The per-claim verdicts depend on a grep of `archeus/` for trigger names; a trigger fired through a variable name (not a quoted literal) would not be seen. The `_fire` and `lifecycle.fire` call sites were read for the CONTRADICTED rows.
