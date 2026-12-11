# V2 notes: claim audit of the execution manager and output read

Card fyq1429, phase A1, kind docs. Checked at `57b047ab` (worktree `D:/archeus-worktrees/pv20-fyq1429`, branch `pv20-fyq1429`). Docs only: no product code, no test run, no network. Each STALE marker added in this round is dated 2026-12-11 and sits after the sentence it contradicts. No claim was reworded or deleted. Cite drift (a right behaviour at a wrong line) is recorded in the Claim column and not marked.

## Method

1. Scope: the 18 notes under `docs/research/` that match `2026-12-pv*`, `2026-12-xr*` or `2026-12-v2-*` with `-note`, `-draft` or `-entry`, and that mention `manager.py`, `_watch`, `_collect`, `_reconcile_one`, `_adopt_orphans`, `lost_after`, `start_timeout`, `output.py`, `executions.py` or the states RUNNING, LOST, STARTING (`git grep -l`, then the name filter). Round records (`v2-notes-consistency-r*`, `v2-doc-audit-r*`, `v2-cite-sweep-r*`, `v2-notes-weak-cites-r*`) and `docs/architecture` are skipped as the card says.
2. Code read at `57b047ab`: `archeus/core/execution/manager.py` in full for the tick (`tick`, `_orphans`, `_step`), the start path (`_first`, `_spawn`, `_workspace`, `_seeded`), the watch path (`_watch`, `_tail_budget`, `_tail`, `_progress`, `_hooks`, `_control`), the end path (`_collect`), the stop and ceiling paths (`_stop_account`, `_ceilings`, `_ceiling_of`), boot and adopt (`boot`, `_adopt_orphans`, `_adopt_orphan`, `_reconcile_one`, `_unreadable`, `_unconfirmed`); `archeus/core/execution/output.py` (all 77 lines); the cited parts of `archeus/core/application/executions.py` (`UNCHARGED`, `BLOCKING`, `refuse`, `record_process`, `record_progress`, `prepare_process`, `record_end`, `lost`, `_respond`, `charged_failure`, `stop`, `stop_execution`, `stop_mission`, `_block`, `pause_timed_out`, `HANDOFF_CAUSES`, `record_handoff`, `spawn_breaker`, `spawn_wait`); `archeus/core/domain/states.py` (execution table 163-206, verification row 230-236, mission rows 93-113); `archeus/core/domain/entities.py` (`STOP_REASONS`, `Execution` choices, `_MAX_LEN`, `seed_revision`, `inventory_sha256`, `_check`); `archeus/core/engine.py:105-115`; `archeus/core/runtime.py:270-311`; `archeus/harnesses/claude_code/adapter.py:275-289`; `archeus/harnesses/base.py` (`READ_BUDGET`).
3. For every sentence in scope that states what the code does today (not a proposal, not a historical record), the cited lines were opened and the behaviour was traced through the branch that decides it. `git grep` was used for the names (`lost(`, `X.lost`, `stop_reason=`, `'breaker'`, `SEED_REVISION`, `'human'`, `timeout`, `heartbeat`, `terms_permit`, `sweep_mcp_configs`).
4. Verdict rule: HOLDS (the behaviour the sentence states is what the code does; a line-number error alone is cite drift); CONTRADICTED (the stated behaviour is not what the code does; the code line is given); UNCLEAR (the code read does not settle it). Proposals ("would", "should", "proposed", options, owner questions) are out of scope and not in the table. A HOLDS row marked "qualified" is true only for the path named in its code column.
5. Each CONTRADICTED row got a dated STALE marker after its sentence, in the `[STALE at <sha>, <date> (<card>): ...]` form.

## Table

Columns: note:line | claim (short) | verdict | code line at 57b047ab. Rows are grouped where one sentence block cites several lines.

| note:line | claim | verdict | code line |
|---|---|---|---|
| hung:7 | each tick `_step` sends a tracked RUNNING execution to `_watch` | HOLDS | manager.py:265-268 (cite drift: note says 265-267) |
| hung:8 | `_watch` reads the stream (`:671`, `_tail` `:711`, offset `:722`) | HOLDS | manager.py:671, 711, 722 |
| hung:8 | `adapter.status` at `:680`; a running state skips the gone branch, clears `gone_since` (`:700`), returns (`:701`) | HOLDS | manager.py:680-681, 700, 701 |
| hung:8 | no timer is read on the running path | HOLDS | manager.py:680-701; the only clock read in the branch is at 685 (gone branch) |
| hung:9 | the status is an OS identity test (`adapter.py:275-288`) | HOLDS | claude_code/adapter.py:280-282 (create-time match) |
| hung:9 | the harness is not asked anything | HOLDS | claude_code/adapter.py:275-289 (no request in `status`) |
| hung:10 | `_progress` records output at most once per `PROGRESS_S` (`:744`) | HOLDS (qualified) | manager.py:744-745 is the gate on the tail path; `_progress` callers at 689, 740, 765, 887 record without it |
| hung:10 | `_progress` changes no state and starts no clock | HOLDS (qualified) | executions.py:423-424: `record_progress` fires `first_output` only from STARTING; a RUNNING execution keeps its state (`:440` updates fields only) |
| hung:11 | `lost_after` and `start_timeout` are constructor arguments | HOLDS | manager.py:152, 162-163 |
| hung:11 | read only in the gone branch (`:685-686`) | HOLDS | manager.py:685-686 (grep: no other read of either name in manager.py) |
| hung:11 | `engine.py:110-115` builds the manager without them | HOLDS | engine.py:110-115 (no `lost_after`/`start_timeout` argument) |
| hung:12 | no stall or idle field on Execution or ResourcePolicy; grep finds nothing in `entities.py` | HOLDS | grep `lost_after\|start_timeout` in entities.py: no hit |
| hung:15 | a user stop, the e-stop or a mission end: `_control` (`:829-870`), edge `RUNNING → STOPPING` (`states.py:185`) | HOLDS | manager.py:829-866; states.py:185 |
| hung:15 | the kill follows the grace `grace_s` = 10 s (`:863-864`) | CONTRADICTED | manager.py:862-863: a STOPPING process is killed at once when `disarmed` or `stop_reason` is in `_NOW` (`estop` is in `_NOW`, `:61`); the grace applies to a user stop only |
| hung:16 | `_ceilings` and `_ceiling_of` stop every execution on an account when the worst window reaches `allocation_pct` | HOLDS | manager.py:1030-1044 (`_stop_account`), 1058-1079 (`_ceiling_of`, cite drift: 1058-1077) |
| hung:16 | with no windows in the feed it returns 0 (`:1071-1072`) | HOLDS | manager.py:1071-1072 |
| hung:17 | a limit error ends the run | HOLDS | manager.py:738-743 (stream `limit` event calls `_stop_account`); manager.py:901-906 (exit with limit) |
| hung:17 | the breaker ends the run | CONTRADICTED | no code writes `stop_reason='breaker'` (grep of `archeus/`: only tuples at executions.py:47, entities.py:1075, manager.py:61, and reads at resources.py:653); the breaker is an event payload (executions.py:228) |
| hung:18 | no wall clock for an execution; the only timeout is `limits['timeout_s']` for Archeus's own calls | HOLDS | grep `timeout` in manager.py and executions.py: pause, start and lost timeouts only; calls.py:139 is the `timeout_s` limit (the `execution-architecture.md:33` quote is a doc claim, not checked) |
| hung:19 | the pause timeout exists only in PAUSING (`:858`) | CONTRADICTED | manager.py:855-856 also reads `pause_timeout` for HANDING_OFF; `:858-859` is the PAUSING branch |
| hung:25 | the code checks only "gone" (`:682-686`), not output | HOLDS | manager.py:682-686 |
| hung:35 | `lost()` charges the run (`executions.py:691`) | HOLDS | executions.py:691 (`'charged': True`) |
| hung:34 | `lost()` mapping at `:685`: RUNNING to `heartbeat_missing` | HOLDS | executions.py:684-685 (dict opens at 684, RUNNING entry at 685) |
| hung:45 | a hung run holds its account's concurrency slot (`manager.py:1033-1035` counts STARTING and RUNNING) | UNCLEAR | manager.py:1033-1035 is the `_stop_account` filter; no slot count is read there, and the slot accounting was not traced |
| hung:45 | the ceiling does not fire without usage windows (`:1071-1072`) | HOLDS | manager.py:1071-1072 |
| hung:46 | the user path `RUNNING → STOPPING: stop` (`states.py:185`) is the only edge | HOLDS | states.py:185 (only RUNNING edge on `stop`) |
| pv24:106 | `heartbeat_missing` appears in `states.py:198` (RUNNING to LOST) | HOLDS | states.py:198 |
| pv24:106 | `heartbeat_missing` in the mapping at `executions.py:684` | HOLDS (cite drift) | executions.py:685 (mapping entry; 684 is the dict opening) |
| pv24:106 | `lost()` has one caller, `executions.py:588`, on a STARTING execution with no output | CONTRADICTED | executions.py:589 is one caller (STARTING, no output); manager.py calls `X.lost` at 695, 1235, 1266, 1310, 1340, 1439, 1448, 1532 (nine callers in all) |
| pv24:106 | no caller fires `heartbeat_missing` for a RUNNING execution | CONTRADICTED | manager.py:682-695 calls `X.lost` for a RUNNING process gone with no readable exit after the grace; executions.py:685 maps RUNNING to `heartbeat_missing` |
| pv24:106 | no heartbeat producer; ONLINE/GRACE edges (`states.py:347-348`) have no caller in `archeus/core` | HOLDS | grep `heartbeat_missed\|'heartbeat'` in archeus/core: states.py:347-348 only; pv20.py:165 is the mxc channel (not traced, as the note says) |
| pv24:106 | `_watch` reads `adapter.status` on every tick for each tracked RUNNING process (`:680`) | HOLDS | manager.py:680 |
| pv24:106 | `_collect` (`:872`) records the end | HOLDS | manager.py:872 (def), 884-889 |
| pv24:108 | (r76 correction) `lost()` fired for STARTING or RUNNING after the grace (`:682-695`); `executions.py:685` maps RUNNING | HOLDS | manager.py:682-695; executions.py:685 |
| pv24:137 | the tick loop calls the manager every pass (`runtime.py:309`); idle wait `EXEC_S` 0.05 s (`:274`, `:311`) | HOLDS | runtime.py:274, 309, 311 |
| pv24:137 | `_step` routes each RUNNING tracked process to `_watch` (`manager.py:268`) | HOLDS | manager.py:265-268 |
| pv24:137 | `_watch` polls `adapter.status` (`:680`) and collects on exit (`:698`) | HOLDS | manager.py:680, 698 |
| pv24:138 | (r76) `lost_after` and `start_timeout` read at `:686`, grace check at `:685` after `gone_since` | HOLDS | manager.py:685-686 |
| pv24:138 | read only when gone with no readable exit; a hung process whose status answers is not covered | HOLDS | manager.py:681-686 |
| pv24:139 | a process that exits while Core runs is collected by the poll, so its attempt ends on exit | HOLDS | manager.py:698 (`_collect` from `_watch`) |
| pv24:139 | a process left by a stopped Core is reconciled by `ExecutionManager.boot` (`:1100`) | HOLDS | manager.py:1100 (def boot), 1108-1118 |
| pv24:139 | a process gone with no exit ends through `lost()` (`executions.py:680`) | HOLDS | executions.py:680 (def lost) |
| pv24:163 | `_respond` fails the task with `failure_class` `human` when an execution ends ENDED_REJECTED | CONTRADICTED | executions.py:706-709: ENDED_REJECTED sets `failure_class` `rejected`; `'human'` is not set in executions.py |
| pv24:172 | (r76) `manager.py:652` is in `_seeded` (def `:640`) and calls `_store_inputs` | HOLDS | manager.py:640 (def), 652 (`_store_inputs`) |
| pv24:173 | (r76) the per-tick poll is `adapter.status` at `:680` in `_watch` (def `:668`) | HOLDS | manager.py:668, 680 |
| pv24:181 | (r76) `lost_after` and `start_timeout` read only in the not-running, no-exit branch (`:681-682`) | HOLDS | manager.py:681-686 |
| pv24:262 | a process gone with no readable exit ends through `lost()`; the Task retries as today | HOLDS | executions.py:691 (charged), 715-729 (`charged_failure`: retry while attempts remain) |
| pv24:262 | the manager calls `X.lost` for STARTING or RUNNING gone with no exit (`:695`, state test `:682`) | HOLDS | manager.py:682, 695 |
| pv23-design:44 | `ENDED_KILLED` four ways: `discarded` from PAUSED (`:193`) or AWAITING_APPROVAL (`:194`); `process_gone` from STOPPING (`:195`); `reconciled_kill` from LOST (`:200`) | HOLDS | states.py:193-195, 200 |
| pv23-design:52 | Task RUNNING rows (`:138`, `:141`, `:144`, `:146-149`) | HOLDS | states.py:138, 141, 144, 146-149 (Task section, checked for line match only) |
| pv23-design:67-68 | Execution STARTING in `:165, :171, :176`; out `:168, :169, :189`; RUNNING in `:168, :199`; out `:170, :173, :177, :181, :185, :196-198` | HOLDS | states.py:165, 171, 176, 168, 169, 189, 199, 170, 173, 177, 181, 185, 196-198 |
| pv23-design:74 | Execution LOST in `:167, :169, :198`; out `:199, :200` | HOLDS | states.py:167, 169, 198; out 199, 200 |
| pv23-design:79 | ENDED_HANDOFF in `:178`, terminal `:205`; successor at `executions.py:891-899` | HOLDS | states.py:178, 205; executions.py:891 (`record_handoff`) |
| pv23-design:87 | Verification RUNNING in `:233`; out `:234-236` | HOLDS | states.py:233-236 |
| pv23-design:118 | `STOP_REASONS` has 15 values | HOLDS | entities.py:1075-1088 (15 values) |
| pv23-design:122 | `user` is the default of `stop()` (`executions.py:734`) | HOLDS | executions.py:734 |
| pv23-design:123 | `estop` set at `manager.py:807` and `executions.py:794` | HOLDS (cite drift on manager) | manager.py:832 (`stop_reason='estop'`); executions.py:794 |
| pv23-design:124 | `cancel` set at `manager.py:812` and `:250`, `:874`, `:884` | HOLDS (cite drift) | manager.py:288, 837, 992, 1002 |
| pv23-design:125 | `pressure` set at `manager.py:739`, read at `executions.py:870` | HOLDS (cite drift) | manager.py:770 (`request_handoff`, `stop_reason='pressure'`); executions.py:870 is the `pressure` import in `no_progress` |
| pv23-design:126 | `handoff_user` at `executions.py:857` | HOLDS (cite drift) | executions.py:857-858 |
| pv23-design:127 | `ceiling` at `manager.py:1043` (account allocation reached) | HOLDS (cite drift) | manager.py:1042 (pass-through in `_stop_account`), 1076-1077 (the `ceiling` call in `_ceiling_of`) |
| pv23-design:128 | `limit` at `manager.py:719`, `:787` | HOLDS (cite drift) | manager.py:743 (`_stop_account`), 905 (`request_handoff`) |
| pv23-design:129 | `breaker`: no literal setter; listed at `manager.py:61` | HOLDS | manager.py:61 (`_NOW` tuple); no literal `stop_reason='breaker'` in archeus/ |
| pv23-design:130 | `pause_timeout` at `executions.py:830` | HOLDS | executions.py:830-831 |
| pv23-design:131-135 | `binding`, `disarmed`, `workspace`, `path_too_long`, `spawn` set in the manager at the cited regions | HOLDS (cite drift) | manager.py:284, 306, 312, 353-357, 349, 325-341, 478, 498, 524, 1231 |
| pv23-design:136 | `policy_missing` at `manager.py:1030` | HOLDS (cite drift) | manager.py:1063 (the set site); 1030 is `_stop_account` |
| pv23-design:137 | `reconciled_kill` has no stop reason; `executions.py:680-689` | HOLDS | executions.py:690-692 (no `stop_reason` key) |
| pv23-adr:73 | `UNCHARGED` at `executions.py:46-48`; `BLOCKING` at `:51`; spawn breaker counts `spawn` rows (`:120`) | HOLDS (cite drift) | executions.py:47-49 (UNCHARGED), 52 (BLOCKING), 121 (spawn rows) |
| pv23-adr:74 | `refuse()` from INTENT fires `spawn_failed` to ABANDONED; from other states fires `discarded` to ENDED_KILLED | HOLDS | executions.py:362-366 |
| pv23-adr:75 | `lost()` at `:679-689`; `reconciled_kill` at `:689` | HOLDS (cite drift) | executions.py:680-692; reconciled_kill at 690 |
| pv23-adr:80-95 | stop-reason table: user, estop, cancel, pressure, handoff_user, ceiling, limit, pause_timeout, binding, disarmed, workspace, path_too_long, spawn, policy_missing, none | HOLDS (cite drift on manager lines) | see pv23-design:122-137 rows; `none` at executions.py:690-692 |
| pv23-adr:99 | `_stop_account` calls `request_handoff` instead of `stop` for a RUNNING execution with a reason in `HANDOFF_CAUSES` (pressure, limit, ceiling) | HOLDS | manager.py:1037-1042; executions.py:838 |
| pv23-adr:99 | the row moves RUNNING to HANDING_OFF (`states.py:177`) | HOLDS | states.py:177 |
| pv23-adr:108 | `_block` blocks the mission on a BLOCKING refusal (`path_too_long`) | HOLDS (cite drift) | executions.py:377-378 (BLOCKING call), 775-778 (`_block`) |
| pv23-adr:115 | `refuse()` docstring: the task goes back to READY | HOLDS | executions.py:348-353 |
| pv23-adr:139 | `binding` and `disarmed` set at `manager.py:1192-1194` (`_reconcile_one`, `X.refuse`) | HOLDS (cite drift) | manager.py:1231 (`_reconcile_one`, `stop_reason='disarmed' if disarmed else 'binding'`) |
| pv23-adr:251 | a BLOCKED mission after `path_too_long`; `executions.py:49-51` | HOLDS (cite drift) | executions.py:52 (BLOCKING) |
| pv23-adr:254 | `limit` and `ceiling` on a RUNNING execution become a handoff (`HANDOFF_CAUSES` `:837-838`) | HOLDS | executions.py:838; manager.py:1037-1040 |
| pv27-adr:47 | the manager starts the process in `_first` then `_spawn` | HOLDS (cite drift) | manager.py:281-292 (`_first`), 294 (`_spawn`) |
| pv27-adr:48 | resumes reach `_spawn` from `_resume`, called from `_paused` and `_awaiting` | HOLDS (cite drift) | manager.py:996 (`_paused` calls `_resume`), 1011 (`_awaiting`), 1013 (`_resume`) |
| pv27-adr:49 | the e-stop is a sentinel read by `node.disarmed()` (`archeus/node/local.py:1062-1063`) | HOLDS | local.py:1061-1063 (`disarmed` body `sentinel_present(stop_sentinel())` at 1063); manager.py:190 reads it each tick (cite note says :174) |
| pv27-adr:52 | `refuse` from INTENT ends abandoned (`:362-364`); other states fire `discarded`, ENDED_KILLED (`:365-366`) | HOLDS (cite drift) | executions.py:362-366 |
| pv27-adr:54 | only `spawn` feeds the O7 breaker (`executions.py:121`, `:147`); `spawn_wait` counts back to the last non-spawn row (`:206-215`) | HOLDS | executions.py:121-124, 147, 206-216 |
| pv27-adr:55 | `BLOCKING` holds only `path_too_long` (`:52`); `_block` (`:775-777`); `unblock` (states.py:99) or cancel (`:113`) leaves BLOCKED; `:95` is the entry from EXECUTING | HOLDS | executions.py:52, 775-778; states.py:95, 99, 113 |
| pv27-adr:56 | a non-EXECUTING mission does not start anything (`manager.py:274`) | HOLDS (cite drift) | manager.py:290-291 (`if m.state != 'EXECUTING': return False`) |
| pv27-adr:58 | the ceiling check runs on a timer and stops with the uncharged `ceiling` reason | HOLDS | manager.py:215-217 (`USAGE_S` timer), 1076-1077; executions.py:47 (`ceiling` in UNCHARGED) |
| pv27-adr:58 | the `ceiling` stop is at `:1043` in `_ceiling_of` | HOLDS (cite drift) | the stop is at manager.py:1076-1077 |
| pv27-adr:110 | `STOP_REASONS` has no `resource` value yet | HOLDS | entities.py:1075-1088 |
| pv27-note:59 | Core already imports `archeus.node` in `manager.py` | HOLDS | manager.py:37 (`from ...node import broker as broker_mod, staging`) |
| pv24-pv26:67 | start path: `_spawn` (`:278`), `prepare_process` (`:384`), disarm check (`:391`), `record_process` (`:427`), in that order | HOLDS (cite drift) | manager.py:294 (`_spawn`), 429 (`prepare_process`), 436 (disarm check), 483 (`record_process`) |
| pv24-pv26:96 | `local.py:1061-1063` holds `disarmed`; `record_process` is `executions.py:384`; manager call sites at `:444`, `:1167`, `:1173`, `:1184` | HOLDS (cite drift on the manager call sites) | local.py:1061-1063; executions.py:384; manager.py:483, 1239, 1245, 1256 |
| pv19:31 | Core takes the inventory before the spawn | HOLDS (cite drift) | manager.py:415-431 (inventory, then `X.prepare_process`); cite note says 364-372 (broker grant and account lines) |
| pv19:31 | the execution records `inventory_sha256` (`entities.py:1189-1190`) | HOLDS (cite drift) | entities.py:1257 (field), 1284-1285 (check); 1189 is `_ID` |
| pv19:35 | `terms_permit()` at `resources.py:731` | HOLDS (cite drift) | resources.py:836 (def) |
| pv19:35 | called at `manager.py:261` before the adapter runs and at `:476` for a resume binding | HOLDS (cite drift) | manager.py:299 (before the adapter, ADR-0021), 548 (grant check) |
| pv17:36 | the MCP config sweep at `manager.py:1017` | HOLDS (cite drift) | manager.py:1119 (`base.sweep_mcp_configs`); 1017 is the `capabilities` call in `_resume` |
| pv9:130 | `output.py:15-55` holds `MAX_EVENTS`, `MAX_BYTES` and the UI event window | HOLDS | output.py:16 (`MAX_EVENTS`), 19 (`MAX_BYTES`), 30-48 (`_window`), 51-77 (`read`) |
| pv25:55 | `record_end` takes `summary=''`; stored at `executions.py:561` as `summary or e.summary` | HOLDS | executions.py:521-522 (param), 561 |
| pv25:55 | summary capped at 10 000 characters (`entities.py:1191`) | HOLDS | entities.py:1191 (`_MAX_LEN` summary 10_000) |
| pv25:57 | `spawn_breaker` (`:195-199`) puts the failing summary into the breaker `error` | HOLDS | executions.py:195-199 (`error=...summary`) |
| pv25:66 | hand-off checkpoint in `record_handoff` (`:891`) | HOLDS | executions.py:891 |
| pv28-task:44 | `Execution.seed_revision` at `entities.py:1264`, set at `manager.py:415-418` through `prepare_process` | HOLDS (cite drift on manager) | entities.py:1264; manager.py:429-431 (`prepare_process`, `seed_revision=seed`) |
| pv28-task:44 | `executions.py:270-272` validates the commit id; `:286-289` refuses a changed seed | HOLDS (cite drift) | executions.py:271-273, 287-290 |
| pv28-task:48 | `SEED_REVISION` (`entities.py:46`); used in `Execution._check` (`entities.py:1279-1281`) | HOLDS (cite drift) | entities.py:46; the seed check is at 1288-1290 inside `_check` (1279 is its def) |
| pv28-task:109 | `prepare_process` compares the seed only when `process_seq >= 1`; the first isolated spawn takes the mission branch as base (`manager.py:624`) | HOLDS (cite drift) | executions.py:287; manager.py:625-626 (`_seeded`), 656 (`resolve_base` with `mission_branch`) |
| pv28-add:88 | `prepare_process` seed check 270-272; resume-only seed refusal 286-289 | HOLDS (cite drift) | executions.py:271-273, 287-290 |
| pv28-add:127 | first isolated spawn sends the work to `_seeded` (`manager.py:624-625`) | HOLDS (cite drift) | manager.py:625-626 |
| pv28-add:130 | first non-isolated worktree spawn uses the mission branch if it exists, else `HEAD` (`manager.py:618-621`) | HOLDS (cite drift) | manager.py:628-636 |
| pv28-add:165 | the seed comparison runs only on a resume (`process_seq >= 1`) | HOLDS | executions.py:287 |
| pv28-add:166 | a first isolated spawn takes its base from the mission branch (`manager.py:624-648`) | HOLDS (cite drift) | manager.py:625-626, 656 (`resolve_base(root, mission_branch(...))` when no seed base) |
| m11:74 | the inventory is stored as an Artifact (`executions.py:297-305`) | HOLDS | executions.py:297-299 |
| missing-seams:29 | the seed compare is `executions.py:286-291`; applies only when `process_seq >= 1` | HOLDS (cite drift) | executions.py:287-290 |
| xr8:75 | `stop_execution` (`executions.py:755-757`) and `stop_mission` (`:764-766`) | HOLDS (cite drift) | executions.py:756 (`stop_execution`), 765 (`stop_mission`) |
| xr8:76 | the stop reason is `user` (`:733`) | HOLDS (cite drift) | executions.py:734 (default `stop_reason='user'`) |
| xr9:53 | the "usage report" hits are context pressure (`pressure.py:25`, `manager.py:643`) | HOLDS (cite drift) | pressure.py:25; manager.py:749 and 789 (no "usage report" text at 643) |
| xr2:47 | file writes are classed by path (`canonical.py:405-412`, `executions.py:1091-1094`) | UNCLEAR | executions.py:1088-1094 are PowerShell assignment regexes, not path classing; the classing is in canonical.py, which was not read here |
| xr2:49 | local-file tools are classed by workspace path (`canonical.py:405-412`, `executions.py:1093`) | UNCLEAR | executions.py:1093 is a regex line (see xr2:47); canonical.py not read here |

## Counts

- Rows in the table: 117 (one row per claim or short block of cites; counted from the table with awk on the verdict column).
- Notes with at least one verdicted row: 18 of 18 in scope.
- HOLDS: 108 (of which 39 carry a "cite drift" note in the Claim or Code column; 2 are HOLDS (qualified): hung:10, the `_progress` rate limit and state rows, true only for the path named).
- CONTRADICTED: 6, each with a STALE marker in its note:
  - v2-hung-executor-stall-note.md: line 15 (e-stop kill is not on the grace), line 17 (breaker ends a run), line 19 (pause timeout only in PAUSING).
  - pv24-claim-lock-board-design-note.md: line 106 (`lost()` has one caller), line 106 (no caller fires `heartbeat_missing` for RUNNING), line 163 (`_respond` sets `failure_class` `human`).
- UNCLEAR: 3 (hung:45 concurrency slot; xr2:47 and xr2:49 classing cites).

Check: 108 + 6 + 3 = 117.

## CONTRADICTED rows (detail)

1. hung:15 "The kill follows the grace `grace_s` = 10 s". Code: manager.py:862-863 kills a STOPPING process at once when `disarmed` or `stop_reason` is in `_NOW`; `estop` is in `_NOW` (manager.py:61). The e-stop does not wait for the grace.
2. hung:17 "A limit error or the breaker". Code: no code writes `stop_reason='breaker'`; the breaker is only a `STOP_REASONS` value, a `_NOW` member, and an event payload (executions.py:228). Nothing ends a run with it.
3. hung:19 "The pause timeout exists only in PAUSING (`manager.py:858`)". Code: manager.py:855-856 also uses `pause_timeout` for HANDING_OFF.
4. pv24:106 "`lost()` has one caller, `executions.py:588`". Code: nine callers (executions.py:589; manager.py:695, 1235, 1266, 1310, 1340, 1439, 1448, 1532).
5. pv24:106 "No caller fires `heartbeat_missing` for a RUNNING execution". Code: manager.py:682-695 calls `X.lost` for RUNNING after the grace; `lost()` maps RUNNING to `heartbeat_missing` (executions.py:685).
6. pv24:163 "`_respond` fails the task with `failure_class` `human` when an execution ends ENDED_REJECTED". Code: executions.py:706-709 sets `rejected`.

## Deviations and observations

- Scope reading: the card says "every sentence in scope that states what the code does today". Conversation, chat-confirm, grammar and pv2/pv3 sentences in these notes are conversation-path claims covered by the fyq1427 audit; they were not re-verdicted here (xr8:87-89 and xr7 are in that group).
- Records skipped inside the notes: every "Re-anchored", "Corrected", "Checked ... against <sha>", "MOVED", "was :N" and "Premise corrected" sentence is a record of an old base and was not verdicted (pv24 lines 3, 5, 7, 9, 20-22, 31, 36, 76, 97, 107, 108 in part; pv27 line 99; pv28 addendum line 8). Where a record line states a current-tense fact that was re-checked (r76 corrections), the fact is verdicted as a row.
- Sentences the r76 corrections already address (pv24:106) still got a STALE marker, because the rule is a marker after each contradicted sentence; the correction line was left as written.
- The pv23 ADR row at line 87 says the breaker grep finds "only tuples, reads and eliminated_at_step values". It also finds a breaker event payload (executions.py:228) and a dict key write (resources.py:721). The conclusion (no stop-reason setter) holds; the grep description is incomplete. Verdicted HOLDS, not marked.
- pv24:163 also says "none of which a `human` failure sets" (guards.py:263-271). That sentence depends on the contradicted `human` premise. It is left unmarked: it is a guard read, outside this card's execution scope.
- Test file names in hung:36-47 were checked by `git ls-files` (path match): every one exists at 57b047ab. Their assertions were not read; the hung note itself says "matched by name, not read in full". No test was run.
- pv19:76 names `test_pv19_no_real_spawn_without_a_terms_record`, which does not exist at 57b047ab. It sits in the note's section 5 "First tests", a plan, so it is out of scope (a proposal).
- Cite drift: 39 HOLDS rows carry a wrong or moved line number with the right behaviour; they are recorded in the Claim or Code column and not marked, as the rule requires.
- Estimate: the numeric estimate was not written before the work started (the brief asked for it first). Stated after the fact: about 90 minutes of work, not timed.

## Not checked

- Conversation and chat-path sentences (chat-confirm, xr7, xr8:87-89, pv2, pv3, pv28:40-41): covered by the fyq1427 audit.
- Task, Mission, Verification and attention states, except the rows listed above: pv24:83-101 (Task BLOCKED and dependency claims), pv24:163 guard and attention claims beyond the `_respond` sentence, pv23-design:52-64 Task rows (line match only), pv28-task:58 (planner `base_revision` claim, out of the execution manager).
- Doc claims about other docs: hung:23-28 (`p11-design-gate.md`, `state-machines.md`, `execution-architecture.md`, `pv20-threat-model.md`), pv24 doc references, and the pv23 A2A display mapping (pv23-design:148-161).
- Proposals and options: hung:32-53 (options and owner question), pv27-adr touchpoints and proposals (lines 66, 86-87, 110 in part), pv25 options (line 89), pv19:76 and section 5, pv28-task:58.
- Code not read: canonical.py classing (xr2:47-49, UNCLEAR), resources.py `terms_permit` body (pv19), node/local.py beyond 1061-1063, the engine admission at engine.py:293-302 (pv27-adr:86), verification.py:284 and worker.py:364 (pv27-adr:158, pv25:89), grammar.py, the claude_code adapter beyond `status` (adapter.py:275-289), `execution-architecture.md`.
- `archeus/core/execution/manager.py` ranges not traced in detail: `_hooks` body beyond the pending-request path, `_import`, `_facts`, `_reconcile_isolated` (1383-1450), `_collect_gone` (1519-1538), and the isolation helpers.
- Cite checker script: not run (not needed for claim verdicts).
- Round records and `docs/architecture`: skipped per the card.
- Files outside the glob, not in scope: `2026-12-v2-pv14-telemetry-proof-procedure.md`, `2026-12-v2-pv23-task-state-vocabulary.md` (both match the execution term grep but not the card's file glob).
