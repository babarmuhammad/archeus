# PV-24 design note: claim-by-lock work board, dependency field, auto-unblock

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `boot` at `archeus/core/execution/manager.py:1036` (was :998); `follow_mission` at `archeus/core/application/conversation.py:787` (was :642-653).

Corrected 2026-12-10 (r74): `boot` is defined at `archeus/core/execution/manager.py:1067` (`def boot`, line 1067 at a61cc1f9); the `:1036` cite in this paragraph is out of date.

Dated check 2026-12-07 (fyq1149, base `0fc2cfc5`; old text kept below). The fyq1139 re-anchor below holds on its base `34f2826c`. Commit `ea1402bf` (after `34f2826c`) moved `archeus/core/domain/entities.py` by 3 to 6 lines, so on `0fc2cfc5` the entities cites in that paragraph are stale: `Task._FROZEN` is at `:1112` (not `:1109`), `Task.depends_on` at `:1127` (not `:1124`), the self-dependency refusal at `:1161-1162` (not `:1158-1159`), `RELATIONS` at `:557` (not `:554`), `forbid_dependency` at `:621` (not `:618`). The non-entities cites checked on `0fc2cfc5` hold (`work.py:308`, `engine.py:56`, `writer.py:124`, `runtime.py:467`, `authorization.py:986`, `execution/manager.py:1036` and `:1068`, `conversation.py:775`).

Re-anchored 2026-12-07 (fyq1139), on base `34f2826c`. Old text kept below. Every code citation was opened on that base. The fyq1126 corrections (`boot` at `manager.py:1036`, `follow_mission` at `conversation.py:775`) were re-checked and hold. OK = same content on the cited line (or within 2 lines); MOVED = same content at the new line; CHANGED = different behaviour now (old and new stated).

Corrected 2026-12-10 (r74): `boot` is defined at `archeus/core/execution/manager.py:1067` (`def boot`); the `:1036` cite in this paragraph is out of date.
- MOVED: `entities.py:1060` (`Task.depends_on`) to `:1124`; `entities.py:1050` (`Task._FROZEN`) to `:1109` (`:1050` is now `Plan._check`, which lists `round_seq`); `entities.py:1095` (self-dependency refusal) to `:1158-1159` (`:1095` is `PROVENANCE_LEVELS`); `entities.py:1282` (`Session.launch_claimed_seq`) to `:1355` (class `Session` at `:1302`); `entities.py:520` (relation vocabulary) to `RELATIONS` at `:554`; `entities.py:579` (rule vocabulary) to `forbid_dependency` at `:618`.
- CHANGED: `entities.py:981` cited as the plan-level dependency kinds. Line 981 is a class decorator; no dependency kind is named there. The `depend` hits in `entities.py` are `:448` (module dependencies), `:554` (`RELATIONS`) and `:618` (`forbid_dependency`).
- MOVED: `work.py:306-322` (`ready_tasks`) to `:308-324`; its cites `:309`, `:312-315` and `:317-320` are OK at their own lines; `work.py:53` (DONE) to `:54`; `work.py:324` (`dispatch_task`) to `:326`; `work.py:324-340` to `:326-342`. OK: `work.py:282` (key rewrite), `:169` (`problems` call at `:170`), `:203` (`problems` at `:204`), `:306` (section header).
- MOVED: `engine.py:55` (`MISSION_PARALLEL`) to `:56`; `engine.py:82-88` (`_conflict`) to `:83-88`; `engine.py:256-275` (`_execute`) to `:257-278`; `engine.py:268` (`missions.advance`) to `:270`; `engine.py:270` (`ready_tasks`) to `:272`; `engine.py:273` and `:274` (admit and start) to `:275` and `:276`; `engine.py:277-298` (`_admit`) to `:289-311`, with `spawn_wait` at `:297`; `engine.py:300` (`_start`) to `:312`.
- MOVED: `writer.py:121` (`_refuse_frozen`) to `:124`; `writer.py:217` is `insert()`, the `UPDATE ... WHERE id = ? AND version = ?` is at `:243` (`update()` def at `:220`); `writer.py:266` (edge check, cited in 2e and section 5 risk 5) to `transition` def at `:269`, edge check `:303-318`; `writer.py:362` (queue) to `:365`; `writer.py:405` to `execute` def `:408` (`:405` is the `WriterBusy` raise in `submit`); `writer.py:495` (`BEGIN IMMEDIATE`) to `:498`. OK: `writer.py:1-20` (module header), `:362` and `:405` are not OK, see above.
- MOVED: `runtime.py:466` to `:467` (`engine.Engine(` in `Core._start`). OK: `runtime.py:274`, `:309`, `:311`.
- MOVED: `authorization.py:980` (`expire_due`) to `:986` (`:980` is `_expirable`); `authorization.py:978` to `:986`. OK: `verification.py:474`, `world.py:291`, `lifecycle.py:94-115` (`fire` def `:94`).
- MOVED: `worker.py:73-74` (`sweep` returns `[]`) to `:74-75`.
- MOVED: `manager.py:606-609`, `:606`, `:607-608` (`_watch`: status poll and exit collect) to `_watch` def `:627` and `adapter.status` `:639`; `manager.py:763` (`_collect`) to the def at `:817`; `manager.py:1026` (adopt orphans) to `_adopt_orphans` def `:1068`; `manager.py:1087-1088` to `_reconcile_one` def `:1134` (`:1087-1088` sits inside `_adopt_orphans`); `manager.py:982` (boot reconcile) to `boot` def `:1036` (`:982` is `_ceilings`); `manager.py:122` (`lost_after`) to the parameter at `:127`, stored at `:138`. OK: `manager.py:227-230` (`_step` def `:227`).
- CHANGED: "`lost_after` (`manager.py:122`) and `start_timeout` are stored but not read in `manager.py`" (section 3b). Both are read at `manager.py:684-686`: a grace before LOST when the harness status is missing, and `start_timeout` for STARTING. They are not read for a RUNNING process whose status still answers. The hang point in section 3b stands, with this narrower wording (also risk 10).
- MOVED: `executions.py:679-692` (`lost`) to `:680` (still one caller, `executions.py:589`, the old `:588`); `executions.py:705-708` (`failure_class` `human`) to `:709`. OK: `executions.py:684` (`to_lost` map).
- MOVED: `automations.py:290-300` (`_claim`) to `_claim` def `:299`; `automations.py:225-232` (`fire_due`) to `fire_due` `:234` (`due` at `:226`, the claim call at `:260`).
- CHANGED: `automations.py:269-275` ("the automation settle path") is the body of `_waiting`. The settle path is `_settle` at `:283`.
- MOVED: `consumers.py:81` (handler call) to `:83`; `consumers.py:88` is the record-effect write, and the cursor advance is `_advance` (def `:44`, called at `:90`). OK: `consumers.py:51`, `:86`, `:81-88`.
- MOVED: `commands.py:496-503` (resume/unblock) to `resume` `:505-516` (`:496-503` is `reprioritise`); `commands.py:542` (accept) to `accept` def `:547`, fire at `:553`.
- MOVED: `attention.py:113-114` (order) to the sort at `:116`. OK: `attention.py:1-7`, `:19`, `:61-115`, `:64-70`, `:71-80`, `:81-88`, `:89-96`.
- OK: `states.py:95`, `:99`, `:110`, `:135`, `:136`, `:139`, `:143`, `:149`, `:150`, `:153`, `:156`, `:198`, `:269-274`, `:347-348`; `sessions.py:222-234`, `:230-232`; `guards.py:23`, `:180-186`, `:228-235`, `:263-271`; `validate.py:50`, `:79`, `:111`, `:235-237`; `hook.py:175-200`; `discovery.py:3`; `intent.py:89`; `executions.py:588` (now `:589`, see above); `conversation.py:642-653` (its `follow_mission` is at `:775`, fyq1126).
- Effect on the proposal: none on recommendation A. Section 3b and risk 10 need the narrower `lost_after` wording when PV24-Q4 is answered.

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/core/execution/manager.py:998` -> line 1036 (`boot` defined there, moved from line 998); `archeus/core/application/conversation.py:642-653` -> line 775 (`follow_mission` defined there, moved from line 642). 

Status: DRAFT, not accepted. Design note only. No code, no tests, no build. Nothing here authorises V2 production phases or a push.
Date: 2026-12-03.
Base: branch `pv20-int36` at `a4475671`, read in a worktree of that commit. Every file:line below was re-read at this base. Short paths are under `archeus/core/` unless a full path is given.
Checked 2026-12-08 against c74e7cd3 (fyq1256): every claim in sections 2 to 9 still holds in content; no claim is false. Cites moved: boot `archeus/core/execution/manager.py:1055` (was 998), follow_mission `archeus/core/application/conversation.py:793` (was 642, then 787), start_timeout and lost_after read at `archeus/core/execution/manager.py:660` (was 643 to 645), Task.depends_on `archeus/core/domain/entities.py:1127` (was 1060), ready_tasks `archeus/core/application/work.py:310` (was 306), dispatch_task `archeus/core/application/work.py:328` (was 324). Section 2d resume cite corrected in place. Section 8: none of the test names listed exists in tests/ at c74e7cd3; the only existing pin is `test_s19_attention_kinds_are_a_fixed_tuple_that_includes_mission` (`tests/v1/unit/test_v2_seams_pin.py:164`), so the list stays a plan.
Source row: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:503` (PV-24; class V1.x; area Core missions; prerequisite PV-23; "ADR first?" `no`; status `parked`). The V2 document at this base is 686 lines and ends at section 12.
Research: change 9 and its source F5, `docs/research/2026-12-agent-coordination-research.md` (section 3, row 9; section 2, F5).
Build on: `docs/research/2026-12-pv24-pv26-placement-note.md` (Option 2 would move PV-24 to the coordinator backlog; not decided here), the PV-23 ADR draft and design note, the PV-25, PV-26 and PV-28 notes, and owner index rows S14 and S15 (`docs/research/2026-12-v2-owner-decisions-index.md:153-154`). No PV24 row exists in the index yet, so the PV24-Q and PV24-N numbers below are new.

## 1. What PV-24 is and is not

PV-24 is a rule that a unit of work has one holder at a time, and that a waiting unit becomes ready when the units it depends on are done. The V2 row places it in Core missions and names Attention items as a second target.

It is not:

- a new scheduler: dispatch already runs through one writer (section 2e);
- the coordinator's file board: research change 9 uses an atomic lock file, which is process (placement note, section 1);
- cross-mission dependency: no present need;
- a new lifecycle: ADR-0050 section 1 says the assistant layer owns no task state and Core stays the single writer (`docs/architecture/decisions/ADR-0050.md:24-29`).

Main finding: a dependency field and auto-unblock on completion already exist in Core. What does not exist is a claim: DECIDED by the owner Q276 2026-12-12 (Q141 wins): claim fields on Task, not a separate persisted claim record; those fields are not built yet. Today nothing in the code read needs one, because one writer dispatches every task and each attempt is already an Execution row. The claim design below is a trigger-based design, not a build now. Whether the "V2 external lane" that the index and the missing-seams note attach to PV-24 is a second holder is an open point (PV24-Q9); if it is, the trigger in section 3b fires.

## 2. What exists today (base `a4475671`)

### 2a. Dependency field

- `Task.depends_on: tuple = ()` at `archeus/core/domain/entities.py:1127` (was :1060 at 5a498a8c). Values are plan-local task keys. It is listed in `Task._FROZEN` (`entities.py:1112` (was :1050 at 5a498a8c)), so it is fixed with the plan version.
- Self-dependency is refused in `Task._check` (`entities.py:1157` (was :1095 at 5a498a8c)).
- Plan-time keys are rewritten to `t1..tn` (`archeus/core/application/work.py:282`).
- Cycles: `validate.find_cycle` (`archeus/core/planning/validate.py:50-76`); `validate.problems` adds "the dependencies form a cycle" (`validate.py:235-237`); `validate.order` raises on a cycle (`validate.py:79-93`). `problems` runs when a plan is proposed (`work.py:169`) and when stored tasks are re-read (`work.py:203`).
- No dependency field exists on Mission, Execution, Approval, Verification or any Attention item. A search of `archeus/core` for `depend` finds the plan-level dependency kinds (`entities.py:981` [STALE at 4292ed1f: entities.py:981 is the requirement/constraint origin error message; no 'depend' on that line]), the relation vocabulary (`entities.py:557` (was :520 at 5a498a8c)) and the rule vocabulary (`entities.py:620` (was :579 at 5a498a8c)), not task waits.

### 2b. Auto-unblock on completion (exists, polled)

- `Work.ready_tasks`, `archeus/core/application/work.py:306-322`, one writer command. It requires the mission EXECUTING (`work.py:313` (was :309 at 5a498a8c)). Each PENDING task of the plan in force whose `depends_on` is a subset of the DONE keys gets `deps_satisfied` (`work.py:316-319` (was :312-315 at 5a498a8c)). Each BLOCKED task gets `unblock` (`work.py:321-324` (was :317-320 at 5a498a8c)). DONE is `('SUCCEEDED', 'SKIPPED')` (`work.py:54` (was :53 at 5a498a8c)).
- Edge: `archeus/core/domain/states.py:135` (PENDING to READY, `deps_satisfied`).
- Caller: `Engine._execute`, `archeus/core/engine.py:256-275`. It runs `missions.advance` first (`engine.py:270` (was :268 at 5a498a8c)), then `ready_tasks` (`engine.py:272` (was :270 at 5a498a8c)), on every engine step while the mission is EXECUTING. It is a poll, not an event.

### 2c. Claims and exclusion

- No claim, lock or lease field exists on Task, Mission or Execution. A grep of `archeus/core` and `archeus/infra` for `claimed_`, `lease`, `blocked_by` and `_claim` finds only the items below. No test pins a claim or lease field: a grep of `tests` for `claimed_by`, `lease_until` and `claim_fields` finds nothing, and `tests/v1/unit/test_v2_seams_pin.py` has no claim or dependency pin.
- Claim-like things that exist:
  - `Session.launch_claimed_seq` (`entities.py:1358` (was :1282 at 5a498a8c)), a first-wins launch number written by `sessions.claim_launch` (`archeus/core/application/sessions.py:222-234`, "only the first claim wins", one writer command).
  - AutomationRun: `automation_run` starts in CLAIMED (`archeus/core/domain/states.py:269-274`), created by `_claim` (`archeus/core/application/automations.py:290-300`), called from `fire_due` (`automations.py:225-232`, claim-and-advance: the due check and the claim are in one transaction).
  - Harness mailbox: exclusive create of `<seq>.lock` (`archeus/harnesses/hook.py:175-200`), outside Core.
  - Core process lock: an OS lock held for the life of the Core process (`archeus/infra/discovery.py:3`). It guards the process, not work.
- Exclusion by path: `_conflict` (`archeus/core/engine.py:82-88`) says two tasks of one project may not run at once if either is in place, either has no `touches`, or their globs overlap (`planning/validate.py:111`). It is applied in `Engine._admit` (`engine.py:277-298`, last line `:298`), against live Executions of the same project, computed from a read transaction. Nothing is stored. `MISSION_PARALLEL = 3` (`engine.py:56` (was :55 at 5a498a8c)).
- `_admit` (`engine.py:277-298`) and `_start` (`engine.py:316` (was :300 at 5a498a8c)) run in separate transactions. `dispatch_task` (`archeus/core/application/work.py:328` (was :324 at 5a498a8c)) re-loads the Task and the mission, and checks the plan version (`work.py:328-344` (was :324-340 at 5a498a8c)). `lifecycle.fire` (`archeus/core/application/lifecycle.py:94-115`) loads the row inside its transaction and evaluates the trigger from the row's current state; `Writer.transition` (`archeus/infra/db/writer.py:269` (was :266 at 5a498a8c)) then checks the edge again.

### 2d. How BLOCKED is produced and cleared today

- Task: produced by ROUTING to BLOCKED `no_eligible_resource` (`states.py:139`), AWAITING_APPROVAL to BLOCKED `rejected` (`states.py:143`), RUNNING to BLOCKED `merge_conflict` (`states.py:149`). [STALE at 6aa53abd, 2026-12-11 (fyq1430): no code fires `merge_conflict` (grep of `archeus/`: only `states.py:149` and the UI table `cli/tui/_tables.py:455`). A merge conflict runs the `conflict` trigger on the integration machine (`verification.py:529-530`), records `integration_state` (read at `verification/worker.py:136`) and blocks the mission (`verification.py:531-532`); Task.state does not go RUNNING to BLOCKED.] Cleared by `unblock` to READY (`states.py:153`), which is fired only from `ready_tasks` (`work.py:324` (was :320 at 5a498a8c)) and therefore only while the mission is EXECUTING. Also cleared by `cancel` (`states.py:156`).
- Mission: produced by `block` from EXECUTING (`states.py:95`) and by other edges listed in the PV-23 ADR draft, section 7. Cleared by `unblock` to RESUMED (`states.py:99`), through the resume command at `archeus/core/application/commands.py:509` (trigger `unblock` for a BLOCKED mission at `:518`).

### 2e. Concurrency control

- One writer thread, one write connection, one transaction per command (`archeus/infra/db/writer.py:1-20`); the queue is at `writer.py:365` (was :362 at 5a498a8c); `BEGIN IMMEDIATE` at `writer.py:498` (was :495 at 5a498a8c); `execute` at `writer.py:408` (was :405 at 5a498a8c). A command that changes entity state must append an event or the transaction is rolled back (module header, `writer.py:1-20`).
- Row version check: `Writer.update` (`writer.py:243` (was :217 at 5a498a8c)) uses `WHERE id = ? AND version = ?`; `Writer.transition` (`writer.py:269` (was :266 at 5a498a8c)) checks the edge, the version and the proof in one transaction. `_refuse_frozen` (`writer.py:124` (was :121 at 5a498a8c)) blocks frozen fields.
- One Core runtime builds one Engine (`archeus/core/runtime.py:467` (was :466 at 5a498a8c)).
- Sweeps that are writer commands: `verification.sweep` (`archeus/core/application/verification.py:474`), `world.sweep_inspections` (`archeus/core/application/world.py:291`), `authorization.expire_due` (`archeus/core/application/authorization.py:986` (was :980 at 5a498a8c)). Not writer commands, or not traced: the automation worker `sweep` returns an empty list (`archeus/core/automation/worker.py:74-75` (was `:73-74` at 1426a6c0)), and `ExecutionManager.boot` (`archeus/core/execution/manager.py:1100` (was :1036 at 5a498a8c; checked at ff44acac)) is the boot reconcile, whose write path was not traced.
- Event consumers run after commit. `consumers.deliver` (`archeus/infra/eventlog/consumers.py:51`) calls the handler (`consumers.py:83` (was :81 at 5a498a8c)), then records the effect (`:88`, was :86), then advances the cursor (`:90`, was :88), each in its own writer command. A crash between handler and record re-runs the handler. Existing consumers: `Conversations.follow_mission` (`archeus/core/application/conversation.py:793-804` (was :642-653 at 5a498a8c), driven by `archeus/core/missions/intent.py:89` on a mission moving to COMPLETED or CANCELLED) and the automation settle path (`archeus/core/application/automations.py:283`, `_settle`, called from `react` at `:216`) (reworded at 9ca1cd74, was: settle path at automations.py:269-275).

### 2f. Attention items

- Attention is a read over rows, not a store: `archeus/core/application/attention.py:1-7` ("a read over rows, never a store of its own"). `attention()` is at `attention.py:73-129` (was :61-115). Kinds are fixed at `attention.py:19`; there is no task kind. Items come from a PENDING Approval (`:76-82`, was :64-70), a Verification in AWAITING_HUMAN or an ERROR that holds the mission (`:83-92`, was :71-80), a mission planning question (`:94-102`, was :81-88) and a no-resource route (`:103-110`, was :89-96). Order is kind, then oldest (`:127-128`, was :113-114).
- An Attention item has no row of its own, so nothing can be claimed on it.

### 2g. What would trigger auto-unblock on completion

- A Task is DONE when it reaches SUCCEEDED (`states.py:150`, `checks_passed`) or SKIPPED (`states.py:136`, no caller, see 2h). The verification path settles a task in `settle_task` (`archeus/core/application/verification.py:297`).
- A Mission completes only through REVIEWING to COMPLETED `accepted` (`states.py:110`), fired from `commands.py:557` (`accept`, def at `:551`) (reworded at 9ca1cd74, was: fired at commands.py:542). Completion of a mission does not release tasks: tasks are released inside the mission, by 2b.

### 2h. Not found

- No heartbeat producer for execution rows. `heartbeat_missing` appears in `states.py:198` (RUNNING to LOST) and in the mapping at `archeus/core/application/executions.py:684`. `lost()` (`executions.py:679-692`) has one caller, `executions.py:588`, on a STARTING execution with no output. [STALE at 57b047ab, 2026-12-11 (fyq1429): `lost()` has nine callers: `executions.py:589` (STARTING, no output) and eight `X.lost` calls in `manager.py` (695, 1235, 1266, 1310, 1340, 1439, 1448, 1532).] No caller fires `heartbeat_missing` for a RUNNING execution. [STALE at 57b047ab, 2026-12-11 (fyq1429): `manager.py:682-695` calls `X.lost` for a RUNNING process that is gone with no readable exit after the grace, and `lost()` maps RUNNING to `heartbeat_missing` at `executions.py:685`.] The execution_node ONLINE/GRACE heartbeat edges (`states.py:347-348`) have no caller in `archeus/core` (the only other match is the TUI display table). The mxc channel at `archeus/core/pv20.py:165` is not traced. Process death is seen by polling, not by heartbeat: `ExecutionManager._watch` reads `adapter.status` on every tick for each tracked RUNNING process (`manager.py:680` (was :606-609 at 5a498a8c)), and `_collect` (`manager.py:872` (was :763 at 5a498a8c)) records the end (section 3b).
Corrected 2026-12-11 (r76): `lost()` has no single caller. Its direct call is `archeus/core/application/executions.py:589` (`:588` is `if not output:`). `manager.py` calls it as `X.lost` at `manager.py:695, 1235, 1266, 1310, 1340, 1439, 1448, 1532` (eight calls; the r76 list of six missed 1448 and 1532).
Corrected 2026-12-11 (r76): a RUNNING execution can fire `heartbeat_missing`. `manager.py:682-695` calls `X.lost` for a STARTING or RUNNING execution with no readable exit, after the grace; `archeus/core/application/executions.py:685` maps RUNNING to `heartbeat_missing`.
- No caller of the `skip` trigger: `states.py:136` (PENDING to SKIPPED) is the only occurrence of `'skip'` as a trigger in `archeus/core`.
- No cross-mission dependency and no dependency on any Attention item.
- No S15 claim pin in `tests/v1/unit/test_v2_seams_pin.py`, and no claim field in `archeus/` tests.

## 3. Design options and recommendation

### 3a. Options

- **A. No persisted claim in Core.** The Execution row is the claim: one row per attempt, created by a writer command in dispatch. Keep `depends_on` and `ready_tasks`. PV-24 Core work shrinks to the failed-dependency rule (section 5, risk 1), its owner question (PV24-Q2, PV24-Q8) and tests.
- **B. Claim fields on Task**, as missing-seams S15 describes: `claimed_by`, `claimed_at`, `lease_until`, written in the dispatch or claim transaction, kept out of `_FROZEN` and out of the plan digest.
- **C. A separate Claim entity** (its own table: holder, row kind, row id, lease, state) with writer-only transitions.
- **D. A coordinator file lock** (research change 9 as written: create-exclusive file under the coordinator board). Process, not Core.

### 3b. Recommendation: A now; B only when its trigger fires; not C or D in Core

Premise corrected 2026-12-11 (r76): `archeus/core/application/executions.py:685` maps RUNNING to `heartbeat_missing` in `lost()`, and the poll path calls `lost()` at `archeus/core/execution/manager.py:695` for a RUNNING process gone with no readable exit after the grace (`manager.py:682-695`), so a RUNNING execution can fire `heartbeat_missing` with no heartbeat producer; recommendation A still stands, since this is a loss through the poll, not a heartbeat, and an executor still needs no heartbeat for process death, but the 'no caller fires heartbeat_missing for RUNNING' premise in section 2h is false.

Reasons, on the ladder in the ponytail rule:

1. Does it need to exist? A claim needs a second holder. Today every task is held by its Execution, and one writer creates Executions. B adds three fields, a migration, a frozen-field test and a lease mechanism for no present holder.
2. Already here? Yes: the Execution row is one claim per attempt, and `_conflict` is the existing exclusion rule.
3. C duplicates the Execution row and adds a second lifecycle (ADR-0050 section 1 and consequences, `ADR-0050.md:24-29`, `:112-113`).
4. D is process and does not guard Core rows at all (placement note, section 1).

Trigger for B: a second holder that is not an Execution (a human or an assistant client taking a READY task), or a second Engine that dispatches. The "V2 external lane" (index S15, missing-seams S15) would be such a holder if it exists (PV24-Q9). If B fires, the shape is:

- **Claim record.** Three fields on Task, `claimed_by` (an actor id Core knows, never free text), `claimed_at` and `lease_until` (instants). Not in `_FROZEN`, not in the plan digest (PV-28 test 15 is the check). Trigger B waits for the PV-28 digest filter (`2026-12-pv28-task-fields-design-note.md:68-69`), so PV-28 lands before any claim field. Written only inside a writer command that also appends an event. No state change: a claimed READY task stays READY. (see Open design gaps r79-1) (see Open design gaps r67-2)
- **Exclusive semantics.** A claim succeeds only when the task is READY and `claimed_by` is empty or `lease_until` is past, checked and written in the same writer command (the `claim_launch` pattern, `sessions.py:222-234`). Corrected 2026-12-11 (r77): the pattern holds (`claim_launch`, `archeus/core/application/sessions.py:222-234`, def `:222`, checks and writes in one writer command), but its conditions are session launch numbers (`launch_seq != s.launch_seq` at `:230`), not task READY, `claimed_by` or `lease_until`; `sessions.py` has no `claimed_by` or `lease_until`. Two claims in one command cannot both win.
- **Expiry and heartbeat.** The lease length is an owner choice (PV24-Q4); no number is proposed here. An executor holder needs no heartbeat for process death. The tick loop calls the manager every pass (`runtime.py:309`, idle wait `EXEC_S` of 0.05 s at `runtime.py:274` and `:311`), and `_step` routes each RUNNING tracked process to `_watch` (`manager.py:268`, `_step`) (reworded at 9ca1cd74, was: routes to _watch at manager.py:227-230), which polls `adapter.status` (`manager.py:680` (was :606 at 5a498a8c)) and collects on exit (`manager.py:698` (was :607-608 at 5a498a8c), `_collect` at `:999`). A new heartbeat is needed only for holders this polling cannot observe: a human claim or an assistant client (no process at all), and a process the manager does not track. The untracked case was not found in the code read beyond two paths: `_adopt_orphans` returns with nothing adopted when the node has no `unended` (`manager.py:1142-1144` (was :1026 at 5a498a8c)), and `_reconcile_one` returns with no observation when `_adapter` gives None (`manager.py:1214-1216`, `_reconcile_one`) (reworded at 9ca1cd74, was: None-adapter return at manager.py:1087-1088). A human claim has no heartbeat; it expires by `lease_until` only. A hung process that stays RUNNING is not covered by exit polling: `lost_after` (`manager.py:122` [STALE at 4292ed1f: lost_after and start_timeout are read in manager.py:668-670 (_watch)]) and `start_timeout` are stored but not read in `manager.py` (not found: any read of them). Corrected 2026-12-11 (r77): the marker's `manager.py:668-670` is not the read site. `_watch` is defined at `archeus/core/execution/manager.py:668`; `lost_after` and `start_timeout` are read at `:686`, inside `_watch` (`self.start_timeout if e.state == 'STARTING' else self.lost_after`), and stored at `:162-163`. Whether a claim needs hang detection is an owner item (PV24-Q4).
Corrected 2026-12-11 (r76): both are read at `manager.py:686` (the grace check at `:685`, after the `gone_since` setdefault): `lost_after` for RUNNING, `start_timeout` for STARTING. The read runs only when the process is gone with no readable exit; a hung process whose status still answers is not covered by it.
- **Claimer dies.** An expired human claim clears `claimed_by` in a sweep command, and the task stays READY. An executor process that exits while Core runs is collected by the poll (`manager.py:607-608` [STALE at 4292ed1f: manager.py:607-608 is the project-root check in _workspace; the exit collect is in _watch (manager.py:682)]), so its attempt ends on exit, as today. A process left by a Core that stopped is reconciled by `ExecutionManager.boot` (`manager.py:1100` (was :982 at 5a498a8c)) at the next start; a process that is gone and left no exit ends through `lost()` (`executions.py:680`) and the Task retries as today. (see r79-2) No new state edge is added.
Corrected 2026-12-11 (r76): the exit collect call is `manager.py:698` (`self._collect(...)`). `:682` is the `if st.exit_code is None` check inside `_watch` (def `:668`).

**Dependency field.** Keep `Task.depends_on`: plan-local keys, frozen with the plan, validated acyclic at proposal. Do not add a second field, and do not add one to Attention items.

**Cycle handling.** Refused at plan time (`validate.py:50`, `:79`, `:235-237`; `work.py:170` (was :169 at 5a498a8c)). A cycle cannot be introduced through `ready_tasks` because the plan is frozen after validation. Tests pin the refusal; no runtime cycle detection is proposed.

**Auto-unblock on completion.** Keep one place: `Work.ready_tasks` (`work.py:310` (was :306 at 5a498a8c)), called from the engine tick (`engine.py:272` (was :270 at 5a498a8c)). It is idempotent: the PENDING filter (`work.py:316` (was :312-313 at 5a498a8c)) makes a second run a no-op, and the writer serialises runs. Ordering: the tick runs `advance` (`engine.py:270` (was :268 at 5a498a8c)) before `ready_tasks` (`engine.py:272` (was :270 at 5a498a8c)), and admission and dispatch follow (`engine.py:275-276` (was :273-274 at 5a498a8c)). An event-driven release (a consumer on `task.state_changed`, as in `consumers.py:81-88` [STALE at b07c4011: archeus/infra/eventlog/consumers.py:81-88 is the deliver loop (handler call :83, effect record :88); no state_changed name in that file]) is possible but not recommended: it is a second release path, and the handler can run twice, so it would need the same state guard anyway.

**Failed dependencies.** Recommended, pending PV24-Q2: when a Task reaches FAILED for good, its PENDING dependents take `skip` (`states.py:136`) with reason "dependency failed", transitively. The transitive part matters: SKIPPED counts as DONE (`work.py:54` (was :53 at 5a498a8c)), so a grand-dependent would otherwise be released after a skipped middle task and run without its input. This makes the dependents' state true. It does not unstick the mission (risk 1): the mission exit is a separate question (PV24-Q8).

**Attention items.** No claim is stored on an item (`attention.py:1-7`). Where a claim is needed (trigger B), claim the row that makes the item. Approval PENDING and Verification AWAITING_HUMAN are already one-shot: the first decision edge wins and the second is refused by `transition` (`writer.py:269` (was :266 at 5a498a8c)). They need no claim unless two humans may decide them (PV24-Q3).

**State names (PV-23 draft, option b, display only, pending PV23-Q1).** PV-24 adds no Core state. A PENDING task whose dependencies are not done displays as `submitted` (PV-23 design note, section 2b, row PENDING) with reason `waiting_dependency`. A READY task that is claimed displays as `submitted` with reason `claimed`. An expired claim has no state. If the owner picks stored states (PV23 option a), PV-24 still adds none.

## 4. Interaction with PV-23, PV-25, PV-26, PV-28

- **PV-23.** Display only (the draft's recommended option b, PV23-Q1 open). PV-24 adds reason codes, not states. PV-24 depends on PV-23 (V2 row, `:503`); the draft says PV-24 uses the names once accepted (`2026-12-pv23-state-vocabulary-adr-draft.md`, section "Consequences").
- **PV-25.** A claim says who holds work; the report check says whether the report's facts match the diff and test output. PV-25 section 4 already finds no overlap in Core. A claim field must not become a report field.
- **PV-26.** The rubric is read from the base commit, never from a claim, so no lock is involved (PV-26 note, section 4). The evaluator stays out of claim semantics.
- **PV-28.** The PV-24 claim fields (trigger B) are runtime fields: outside `_FROZEN` and excluded from the plan digest, which PV-28 test 15 (`test_plan_digest_unchanged_without_new_fields`) pins. PV-28 `base_revision` is different. It is a planner contract field: PV-28 adds it to the frozen set (`2026-12-pv28-task-fields-design-note.md:68`, Task `_FROZEN` at `entities.py:1112` (was :1050 at 5a498a8c)), and it is hashed when set to a non-default value (`:69`, `planning/validate.py:263`; section 5 at `:83`; test 16 `test_plan_digest_changes_when_base_revision_set`). Do not exclude it from `_FROZEN` or the digest; only the runtime claim fields are excluded. PV-28 names the claim work as PV-24 in its section 1 (`2026-12-pv28-task-fields-design-note.md:21`). The PV-28 stale-base refusal and the PV-24 claim check both run at dispatch: keep them in the same writer command.

## 5. Risks and failure modes

1. **A final FAILED task leaves its dependents PENDING, and the mission has no exit.** `ready_tasks` releases only when every key is DONE (`work.py:312-313`), and no code fires `skip` (`states.py:136`). One source of a FAILED task with a non-retryable class: `_respond` (`archeus/core/application/executions.py:705-708`) fails the task with `failure_class` `human` when an execution ends ENDED_REJECTED. [STALE at 57b047ab, 2026-12-11 (fyq1429): `_respond` sets `failure_class` `rejected` for ENDED_REJECTED (`executions.py:706-709`); `human` is not set there.] Mission exit from EXECUTING, read from the guards (not run): `unrecoverable` needs a policy DENY, a missing capability or a `user_device` declaration (`archeus/core/domain/guards.py:263-271`), none of which a `human` failure sets; `task_failed_retryable` needs a class outside `NOT_RETRYABLE` (`guards.py:23`, `:228-235`); `all_tasks_done` needs every non-human task SUCCEEDED or SKIPPED, and the FAILED task is neither (`guards.py:180-186`). `advance` runs first in the tick (`engine.py:270` (was :268 at 5a498a8c)), so a retryable failure at the attempt maximum moves the mission to REPLANNING before this matters; only the non-retryable classes reach the stuck case. Attention shows no item for it: its mission items need a planning question or a BLOCKED task (`attention.py:81-96`), and there is no task kind (`attention.py:19`). So the mission can sit in EXECUTING with no item. Reachability is not run.
2. **Transitive skip trap.** A direct-only skip lets grand-dependents run, because SKIPPED is DONE (`work.py:54` (was :53 at 5a498a8c)). Use the transitive rule in section 3b.
3. **Stale claim** (trigger B only). An expired lease not cleared blocks the task forever. Mitigation: the claim check ignores an expired lease even before the sweep clears it.
4. **Double claim.** A check in a read transaction and a write in a second one would race. Mitigation: check and write in one writer command, as `claim_launch` does (`sessions.py:230-232`).
5. **Double unblock.** A consumer handler can re-run (`consumers.py:81-88`). Mitigation: the PENDING filter in `ready_tasks` (`work.py:312-313`) and the trigger check in `lifecycle.fire` (`lifecycle.py:94-115`).
6. **Admission race.** `_admit` (`engine.py:277-298`) and `dispatch_task` (`work.py:328` (was :324 at 5a498a8c)) are separate transactions, so a conflicting Execution could start between them. Not observed in code read; no test. Mitigation if a second Engine or holder ever exists: move the `touches` check into the dispatch writer command.
7. **Deadlock.** Path conflicts are refused, not waited on: `_admit` returns False and the task stays READY (`engine.py:273`, `:298`). Waits follow only the `depends_on` DAG, which is acyclic. Starvation is possible: a READY task is re-tested each tick, and a long task holding overlapping `touches` can delay it. Not measured.
8. **Dependency cycles.** Refused at plan time (section 3b). No runtime path creates one.
9. **Sweep races.** The writer sweeps (`verification.py:474`, `world.py:291`, `authorization.py:986` (was :978 at 5a498a8c)) serialise with dispatch (section 2e). The risk is a sweep moving a task between `_admit` and dispatch; `dispatch_task` then refuses through the trigger check (`lifecycle.py:94-115` [STALE at b07c4011: archeus/core/application/lifecycle.py:94 is fire (trigger check); dispatch_task is archeus/core/application/work.py:328; no _admit in the repo]). Corrected 2026-12-11 (r77): `_admit` is in the repo: `Engine._admit` is defined at `archeus/core/engine.py:293` and called from `Engine._execute` at `:275`.
10. **Holder liveness outside the poll.** An executor whose process dies while Core runs is seen by the per-tick poll (`manager.py:606-608` [STALE at 4292ed1f: manager.py:606-608 is the project-root check in _workspace; the per-tick poll is _watch (manager.py:652, exit collect :682)], section 3b), so it is not a risk here. A holder the poll cannot see (a human or client holder, or an untracked process, section 3b) has no liveness signal, and a hung process that stays RUNNING has no stall timeout in `manager.py` (section 3b). A claim design that relies on such a holder's liveness needs a heartbeat for that holder first.
Corrected 2026-12-11 (r76): `manager.py:652` is in `_seeded` (def `:640`), not `_workspace` (def `:610`); it calls `_store_inputs`. The per-tick poll is `adapter.status` at `manager.py:680` in `_watch` (def `:668`), and the exit collect call is `manager.py:698`.

## 6. Owner questions

1. **PV24-Q1. Persist a claim record in Core for V2?** Answered (owner, 2026-12-11): claim fields on Task, as Q141 proposed (`.collab/runs/owner-questions-r55.md:1522`), each claim carrying a generation number; owner Q152 (`.collab/runs/owner-answers-r60.md:75`) accepted the revised proposal: a claim is consumed into the execution it starts and settled at every end. V2 design only.
2. **PV24-Q2. A FAILED dependency: skip its dependents transitively, or leave them PENDING?** Recommendation: skip transitively, reason "dependency failed", with a red test first. This does not release the mission (PV24-Q8).
3. **PV24-Q3. Claim Attention items?** Recommendation: no. Claim the underlying row only if PV24-Q1 is yes; Approval and Verification decisions are already one-shot edges.
4. **PV24-Q4. Lease length and heartbeat cadence.** Recommendation: no number chosen here. Executors need no heartbeat for process death (the per-tick poll, section 3b). A heartbeat is needed only for human or client holders and untracked processes, if any exist. A human claim gets a lease length the owner sets.
   Premise corrected 2026-12-11 (r76): `lost_after` (`archeus/core/execution/manager.py:686`) and `start_timeout` are read only inside the not-running, no-exit-code branch (`manager.py:681-682`); a RUNNING process whose status still answers (`manager.py:680`) is never checked against them; the question still stands, and its premise that only human, client and untracked holders need a heartbeat misses a hung tracked executor, which has no stall timeout.
   Pointer 2026-12-11 (fyq1404): the hung-executor gap, the code path and three options with their costs are in `docs/research/2026-12-v2-hung-executor-stall-note.md`; no answer proposed as decided.
5. **PV24-Q5. Cross-mission dependencies.** Recommendation: no, until a mission needs another mission's output.
6. **PV24-Q6. Auto-unblock: keep the engine poll, or add a consumer?** Recommendation: keep the poll in `ready_tasks` (`work.py:310` (was :306 at 5a498a8c)).
7. **PV24-Q7. Placement.** Recommendation: follow the placement note's Option 2 for the coordinator file board, and narrow the Core PV-24 scope to PV24-Q2, PV24-Q8 and their tests.
8. **PV24-Q8. A final FAILED task with a non-retryable class leaves the mission EXECUTING with no exit and no Attention item.** Recommendation: a read-only mission Attention item for a mission holding such a task, reason set to its `failure_class`, with no state change; a separate Core card with a red test first.
9. **PV24-Q9. Is the "V2 external lane" in scope?** The index (`2026-12-v2-owner-decisions-index.md:154`) and the missing-seams note (`2026-12-v2-missing-seams-design-note.md:36`, `:89`) gate claim fields on it. The phrase is not in the V2 document at this base (section 7, item 1). Recommendation: confirm it before any claim field is designed; if it is a client or assistant holder, trigger B applies, with its ADR (PV24-N1).

New questions, from this note:

- **PV24-N1. The V2 row says "ADR first? no" (`ARCHEUS_V2_ASSISTANT_LAYER.md:503`).** Recommendation: "yes" if Core claim fields or a second lifecycle are added (ADR-0050 consequences, `:112-113`); Option A alone needs no ADR.
- **PV24-N2. "Claim for Attention items" conflicts with the read model (`attention.py:1-7`).** Recommendation: reword the row to "claim the underlying rows that make Attention items".
- **PV24-N3. Research change 9 uses create-exclusive file locks.** Recommendation: state that this mechanism applies to the coordinator board only; Core guards work in the writer (section 2e).

## 7. Corrections to other V2 docs

1. **V2 rows S14 and S15 cite lines that are not in this base.** `2026-12-v2-missing-seams-design-note.md` quotes "V2 row L764" and "V2 row L765" from commit `77c84b83` (its section 0 says so), and the index rows S14 and S15 (`2026-12-v2-owner-decisions-index.md:165-166`) cite `ARCHEUS_V2_ASSISTANT_LAYER.md:764` and `:765` at 77c84b83. At this base the V2 document has 686 lines, ends at section 12, and contains no claim or lease text (grep for `claimed_by`, `lease`, `external lane`: no match). The quoted wording cannot be checked here. Recommendation: the index and the missing-seams note cite the commit they read, or are updated once the V2 text is on the branch.
2. **Missing-seams S15 section 2, item 4** (`2026-12-v2-missing-seams-design-note.md:36-41`) cites "ADR-0050 Decision 1 (claims belong to Core missions, not a second loop)". ADR-0050 at this base has no claim or lease wording (grep: no match). Recommendation: cite ADR-0050 for the single-writer and no-second-loop rule only, and say that no ADR covers claims.
3. **V2 row PV-24** (`ARCHEUS_V2_ASSISTANT_LAYER.md:503`): "ADR first? no" (PV24-N1) and "Attention items" wording (PV24-N2).
4. **Placement note** (`docs/research/2026-12-pv24-pv26-placement-note.md`, section 1, PV-24): cites `work.py:306-313` for `ready_tasks`. At this base the function body is `work.py:306-322`; the release call is at `:315`, and `:313` is the comparison. The note also cites base `50425073`, not this base; its line numbers were not reused here.
5. **Research change 9** (`docs/research/2026-12-agent-coordination-research.md`, section 3, row 9): it asks for "an explicit dependency field". Core already has one (`entities.py:1127` (was :1060 at 5a498a8c)); the research should say so, so the coordinator board does not copy a field Core has.

No correction is proposed to the PV-23, PV-25, PV-26 or PV-28 notes from this read.

## 8. Test plan outline (names only, not written here)

Pins of current behaviour (green today):

- `test_ready_tasks_releases_only_pending_tasks_with_done_dependencies`
- `test_ready_tasks_second_call_changes_nothing`
- `test_task_cannot_depend_on_itself`
- `test_plan_with_dependency_cycle_is_refused`
- `test_skipped_counts_as_done_for_dependents` (pins the trap in risk 2, until PV24-Q2 is decided)
- `test_attention_kinds_have_no_task_kind` (extends the existing `test_s19` pin)

Red tests, only after PV24-Q2 is yes:

- `test_failed_dependency_skips_dependents`
- `test_failed_dependency_skips_grand_dependents`

Red test, only after PV24-Q8 is yes:

- `test_mission_with_final_failed_task_of_non_retryable_class_shows_attention`

Conditional on PV24-Q1 (trigger B):

- `test_claim_fields_are_outside_frozen_and_plan_digest`
- `test_second_claim_refused_while_lease_live`
- `test_expired_claim_is_ignored_then_cleared_by_sweep`
- `test_claim_and_transition_in_one_writer_command`

## 9. Sources

Read at base `a4475671`:

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` rows PV-23 to PV-28 (lines 502 to 507); grep for claim, lease and external lane.
- `docs/architecture/decisions/ADR-0050.md` (lines 24-29, 112-113); grep for claim and lease.
- `docs/research/2026-12-agent-coordination-research.md` (change 9, F5; change 7 and F10 for the state names).
- `docs/research/2026-12-pv24-pv26-placement-note.md`.
- `docs/research/2026-12-pv23-state-vocabulary-adr-draft.md` and `...-design-note.md`.
- `docs/research/2026-12-pv25-reports-as-data-design-note.md`, `...-pv26-evaluator-rubric-design-note.md`, `...-pv28-task-fields-design-note.md`.
- `docs/research/2026-12-v2-owner-decisions-index.md` (rows S14, S15) and `docs/research/2026-12-v2-missing-seams-design-note.md` (sections 0, 2, 6).
- Code: `archeus/core/domain/entities.py`, `states.py`, `guards.py`; `archeus/core/application/work.py`, `attention.py`, `commands.py`, `executions.py`, `verification.py`, `sessions.py`, `automations.py`, `conversation.py`, `lifecycle.py`, `authorization.py`, `world.py`; `archeus/core/engine.py`; `archeus/core/planning/validate.py`; `archeus/core/missions/intent.py`; `archeus/core/runtime.py`; `archeus/core/execution/manager.py`; `archeus/core/automation/worker.py`; `archeus/core/pv20.py`; `archeus/infra/db/writer.py`; `archeus/infra/eventlog/consumers.py`; `archeus/infra/discovery.py`; `archeus/harnesses/hook.py`.

No network access was used. No test was run.

## Open design gaps (Codex r67, 2026-12-10)

Proposals for the owner; the answered ones say so in their entry. Source: Codex design-v2-r67 review (`.collab/reviews/CODEX-REVIEW-design-v2-r67-claim-board.md`), triage `.collab/runs/triage-codex-design-v2-r67.md`. Cites checked at base `5d0bbdc1`.

1. **Gap r67-2 (P1): a claimed READY task has no dispatch ownership check.** Section 3b keeps a claimed task READY and specifies claim acquisition only. `Engine._execute` admits and starts any READY task (`archeus/core/engine.py:275-276`). `Work.dispatch_task` (`archeus/core/application/work.py:336`, the Task load; checks at `:338-349`) checks mission state, plan version and policy, and no claim holder. Under trigger B, a human claim held during a live lease can be overtaken by an ordinary engine dispatch, which starts a competing Execution.
   Corrected 2026-12-10 (r74): `Engine._execute` loops over the tasks and starts the first READY task that `_admit` accepts, then returns: one start per tick (`archeus/core/engine.py:274-276`, `for t in tasks` at 274, `return self._start` at 276).
   PROPOSED: under trigger B, validate and consume the claim atomically inside `dispatch_task`: the holder must be authorised, and an expired claim is ignored until a sweep clears it, all in the same writer command. Answered by the owner 2026-12-11 (Q152, accepting the revised Q141 proposal): a claim is consumed into the execution it starts and settled at every end, success included; a dispatch that ends blocked or waiting for approval releases it in the same transaction.

## Open design gaps (Codex r79, 2026-12-11)

Proposals for the owner; the answered ones say so in their entry. Source: Codex design-v2-r79 review (`.collab/reviews/CODEX-REVIEW-design-v2-r79-pv24.md`), triage `.collab/runs/triage-codex-design-v2-r79.md`. Owner question Q141 in `.collab/runs/owner-questions-r55.md`. Cites opened at base `fcb02050`.

1. **Gap r79-1 (P1): dispatch ignores a live claim, and a late request has no generation fence.** Section 3b keeps a claimed READY task READY. `Engine._execute` starts the first READY task that `_admit` accepts (`archeus/core/engine.py:275-276`). Section 2c describes `_admit` as the path-conflict check only, with no holder check. [STALE at 6aa53abd, 2026-12-11 (fyq1430): `_admit` (`archeus/core/engine.py:293-314`) is more than the path-conflict check: it returns False when the node is disarmed (`:297-298`), a spawn or route wait is open (`:301-302`) or the mission is at `MISSION_PARALLEL` (`:305-306`); the path-conflict check is `:309-314`.] `Work.dispatch_task` (`archeus/core/application/work.py:336`, the Task load) checks mission state, plan version and authorisation (`work.py:338-349`), and no claim holder. Under trigger B the engine can therefore start a task that client A holds under a live lease. After the lease expires and client B acquires the claim, a delayed request from A carries no generation number that could refuse it. The r67 ownership check (gap r67-2, above) covers the dispatch check but not this late-request case.
   PROPOSED (Q141 (a), recommendation (1)): dispatch skips a task with a live claim held by someone else, and every claim carries a generation number checked on each later claim action, so a late request from an expired holder is refused. No new task state. Answered by the owner 2026-12-11 (Q141): accepted as proposed.

2. **Gap r79-2 (P2): no claim disposition when the holder's execution is LOST.** Section 3b says a process that is gone with no readable exit ends through `lost()` and the Task retries as today. The manager calls `X.lost` for a tracked process in STARTING or RUNNING whose status is gone with no readable exit (`archeus/core/execution/manager.py:695`, inside `_watch`, the state test at `:682`, after the grace at `:684-686`). `lost()` (`archeus/core/application/executions.py:680`) fires `heartbeat_missing` for a RUNNING execution (`:684-687`), then `reconciled_kill` with `charged: True` (`:690`). The Task then retries or fails by the charged budget in `charged_failure` (`executions.py:720`; retry fire at `:725-726`, final fire at `:727-729`). Neither path defines what happens to a claim on the task: no release, transfer or close. Under trigger B a retry could stay blocked by the dead holder's lease for the lease's length, and a final FAILED task would keep a claim whose holder is dead. Section 2h (`:106`) says no caller fires `heartbeat_missing` for a RUNNING execution, which the r76 correction at `:108` already contradicts; this entry does not edit that text.
   PROPOSED (Q141 (b), recommendation (1)): settle the claim in the same transaction as the execution's end: released when the task goes back to READY for a retry, closed when the task FAILS. Answered by the owner 2026-12-11 (Q141, widened by Q152): the claim is settled in the transaction that ends the execution, at every end, success included; a dispatch that ends blocked or waiting for approval releases it in the same transaction. Option (2), leaving the claim to expire on its lease, is not recommended, because a dead holder's lease would then block the retry for the lease's length.
