# V2 claims audit: summary and never-taken transitions

Card fyq1437, phase A1, kind docs. Base `4ede25a9` (worktree `D:/archeus-worktrees/pv20-fyq1437`, branch `pv20-fyq1437`). Docs only: no product code, no test run, no network. The cite checker was not run.

This note closes the six claim audits of the V2 notes:

- `2026-12-v2-conversation-claims-audit.md` (fyq1427)
- `2026-12-v2-execution-claims-audit.md` (fyq1429)
- `2026-12-v2-mission-attention-claims-audit.md` (fyq1430)
- `2026-12-v2-api-auth-claims-audit.md` (fyq1433)
- `2026-12-v2-gui-client-claims-audit.md` (fyq1435)
- `2026-12-v2-verification-claims-audit.md` (fyq1436)

Verdicts are the audits' own. The totals were recounted from each audit's verdict column and match each audit's Counts section. The CONTRADICTED rows were re-read against the note text they point to. The never-taken list in section 3 was re-checked with new greps.

## 1. Summary table

| Audit | Claims checked | HOLDS | CONTRADICTED | UNCLEAR | NOT CHECKED |
|---|---:|---:|---:|---:|---:|
| conversation (fyq1427) | 62 | 52 | 9 | 1 | 0 |
| execution (fyq1429) | 117 | 108 | 6 | 3 | 0 |
| mission-attention (fyq1430) | 105 | 101 | 3 | 0 | 1 | (corrected 2026-12-11, fyq1457, Codex r91) |
| api-auth (fyq1433) | 62 | 57 | 2 | 3 | 0 |
| gui-client (fyq1435) | 61 | 51 | 5 | 5 | 0 |
| verification (fyq1436) | 144 | 137 | 2 | 5 | 0 |
| **Total** | **551** | **506** | **27** | **17** | **1** |  (corrected 2026-12-11, fyq1457, Codex r91)

HOLDS includes rows marked "HOLDS (qualified)" and "HOLDS (cite drift)" or "HOLDS (cite wrong)". The claim holds in each of those; only the line number is off. The one NOT CHECKED row is pv15:129, a test-coverage claim (mission-attention audit).

Check: 506 + 27 + 17 + 1 = 551. (corrected 2026-12-11, fyq1457, Codex r91)

## 2. CONTRADICTED rows by kind

Kinds: wrong behaviour (the code does something else); wrong caller list; wrong line where the claim depended on that line; wrong repo fact (a grep or file-content claim that is false); claim true only at an older base. The last kind has no rows. pv16:47 is judged against today's repo, not against its note base `174a73e3` (gui-client audit, deviations).

Total 27 = 18 + 4 + 2 + 3 + 0. (corrected 2026-12-11, fyq1457, Codex r91)

Corrected 2026-12-11, fyq1457 (Codex r91): pv23-design:164 (mission-attention audit) is no longer CONTRADICTED. Questions reach BLOCKED in the first planning round through `challenge_raised` (`planning.py:106-108`); in PLANNING or REPLANNING they wait in place (`planning.py:110`). Its row is removed from 2a below. Verdict HOLDS (qualified). (corrected 2026-12-11, fyq1457, Codex r91)

### 2a. Wrong behaviour (18) (corrected 2026-12-11, fyq1457, Codex r91)

| Row | Claim (short) | Code at base |
|---|---|---|
| chat-confirm:33 | confirm by voice needs a carried stop card | `conversation.py:439-446` accept a carried stop, cancel, pause or resume card |
| chat-confirm:42 | non-plan pause and resume written in words act at once | `conversation.py:357-363` send them to `_mission_verb`, which asks for a card (:485-490) |
| chat-confirm:65 | `confirm_by_message` handles three verbs | four verbs (`conversation.py:435`) |
| chat-confirm:70 | confirm verb set is stop/cancel/resume, not pause | pause included (`:435`, handled at `:457-458`) |
| xr7:32 | plain-turn route forwards only text, conversation_id, in_reply_to | also forwards `command` (`routes.py:895-896`) |
| xr8:88 | `cancel` acts at once with no card | asks for a card (`conversation.py:357-363`, `:482-484`); cancels only on confirm (`:466`) |
| xr8:89 | a spoken stop on a paused or planned mission would cancel it | follows from xr8:88 |
| pv3:105 | the server refuses approvals by voice origin | no modality or voice check exists in `archeus/`; the decision branch checks approve scope only (`routes.py:899-903`) |
| hung:15 | the kill follows the grace of 10 s | `manager.py:862-863` kill a STOPPING process at once for `_NOW` reasons, `estop` included (`:61`); the grace applies to a user stop only |
| hung:17 | a limit error or the breaker ends the run | no code writes `stop_reason='breaker'` |
| hung:19 | the pause timeout exists only in PAUSING | also read for HANDING_OFF (`manager.py:855-856`) |
| pv24:106 | no caller fires `heartbeat_missing` for a RUNNING execution | `manager.py:682-695` call `X.lost` for a RUNNING process gone after the grace; `executions.py:685` maps RUNNING to `heartbeat_missing` |
| pv24:163 | `_respond` fails the task with `failure_class` `human` on ENDED_REJECTED | sets `rejected` (`executions.py:706-709`) |
| pv24:83 | Task BLOCKED via `merge_conflict` (`states.py:149`) | no firing site; the merge conflict fires `conflict` on the integration machine (`verification.py:529`) |
| pv24:259 | section 2c describes `_admit` as the path-conflict check only | `engine.py:297-306` also refuse on disarm, an open spawn or route wait, and `MISSION_PARALLEL` |
| pv27-adr:88 | a mission blocked by a resource has no Attention item | `work.py:373-376` block it; `attention.py:103-110` write the `no_resource` item |
| pv17:44 | every route row has a scope | public rows have scope None (`routes.py:1217-1221`, `:1254`, `:1262`) |
| pv17:98 | launch/code, pair/start, pair/redeem and revoke are class authority | revoke is in privileged (`routes.py:1450`); `_NAMED['authority']` lists the other three (`:1431-1433`) |

### 2b. Wrong caller list (4)

| Row | Claim (short) | Code at base |
|---|---|---|
| pv24:106 | `lost()` has one caller, `executions.py:588` | nine callers: `executions.py:589`; `manager.py:695, 1235, 1266, 1310, 1340, 1439, 1448, 1532` |
| pv8:40 | callers of the local-copy installers are gui_api.py:2399, :2404, :2472, provision.py:353 | callers are `gui_api.py:2464, 2469, 2538` and `provision.py:355`; :2399 and :2404 are not calls |
| pv14:148-149 | `gui_qt.py:72` is where the repo sets `QTWEBENGINE_CHROMIUM_FLAGS` | `gui_qt.py:72` is the origin check; the only assignment is `tools/probe_qt.py:444` |
| pv14:296 | same claim, restated | as above |

### 2c. Wrong line where the claim depended on it (2)

| Row | Claim (short) | Code at base |
|---|---|---|
| chat-confirm:55 | guards come before `_intent` (`:144`, `:335`) | `:144` and `:335` are not `_intent` calls; `_intent` is at `:239`, `:341`, `:453`; the user message is written at `:451`, before the confirm-path `_intent` |
| seams:5 (line claim) | `entities.py:1343` is now the `Task.handoff_request` field | `:1343` is `Session.handoff_request` (class `Session`, 1305-1374); `Task` is 1102-1187 and has no such field |

### 2d. Wrong repo fact (3)

| Row | Claim (short) | Code at base |
|---|---|---|
| pv16:47 | no scratch CSP test and no Silero WASM load in the repo | `tools/v2_research/a0c_run/q2_run.py:1` (Silero VAD in QtWebEngine under a test CSP); `tests/v2_research/test_fyq1393_a0c_rows.py:37-38` |
| pv2:41 | "voice" appears in `claude_sessions/versions.py:619` | no "voice" in `versions.py`; line 619 is a comment about the update button |
| seams:5 (verifier claim) | `entities.py` holds no verifier list at this base | the list is at `entities.py:1422-1423`, and it was there at the note's own base `51da536e` |

## 3. Never-taken paths

Scope: every transition of the task and mission machines in `archeus/core/domain/states.py` (`_EDGES['task']`, lines 133-162; `_EDGES['mission']`, lines 77-118), checked by listing each trigger and looking for a firing site. A firing site is a `fire`, `_fire`, `lifecycle.fire`, `missions.fire`, or `_by_state` call that passes the trigger, or a trigger name in a `DECISIONS` tuple that `advance` tries (`commands.py:274-280`). Greps were run at `4ede25a9` over `archeus/` and `claude_sessions/`, excluding `states.py`. Trigger names that also occur as plain words (`skip`, `pause`, `cancel`) were checked by call site, not by string count.

Result: 11 transition edges with no firing site, under 8 trigger names. Task: `merge_conflict`, `skip`, `action_needs_approval`, `pause` (RUNNING to PAUSED), `resume` (PAUSED to READY), `cancel` (4 edges). Mission: `needs_clarification`, `replan`. Plus the stop reason `breaker`, which is not a transition. Every other task and mission trigger has a firing site, checked trigger by trigger (for example mission `dispatch` at `engine.py:239`, Task `dispatch` at `work.py:361`, and `redispatch_before_plan` through the variable at `commands.py:528`). A trigger reached through a `DECISIONS` tuple or a variable counts as fired.

Extra, outside the task and mission scope: the execution_node machine (`states.py:346-351`) has three triggers with no firing site (section 3.9).

### 3.1 Task RUNNING to BLOCKED on `merge_conflict` (`states.py:149`)

- Grep: `git grep -n -E "['\"]merge_conflict['\"]" -- archeus claude_sessions` gives 1 hit: `archeus/cli/tui/_tables.py:455` (a UI table). Zero fire sites.
- The real conflict path: `verification.py:529` fires `conflict` on `machine='integration'`, which has its own table (`states.py:356-366`, `CONFLICT` state). That trigger has live fire sites (7 quoted hits).
- Test pin: `tests/v1/unit/test_pins_core_application_verification.py:495` (`test_a_merge_conflict_blocks_only_an_executing_mission`) pins the conflict path through `record_merge(outcome='conflict')`, not the `merge_conflict` edge.
- Relied on by: `2026-12-pv24-claim-lock-board-design-note.md:83` (CONTRADICTED above).

### 3.2 Task PENDING to SKIPPED on `skip` (`states.py:136`)

- Grep: `git grep -n -E "['\"]skip['\"]" -- archeus claude_sessions`: the trigger use is `archeus/cli/tui/_tables.py:448` only. The other hits are check-result values (`'skip'` in `CHECK_RESULTS`, `entities.py:1413`, and in tests). Zero fire sites among the 20 Task fire calls.
- Test pins: `tests/v1/unit/test_gaps_core_application_work.py:614` moves the Task to SKIPPED directly (`r.move(..., 'skip')`); `tests/v1/unit/test_gaps_core_domain_states.py:34` pins the table row.
- Relied on by: `2026-12-pv24-claim-lock-board-design-note.md:109` ("no caller of the skip trigger") and `:163`.

### 3.3 Task RUNNING to AWAITING_APPROVAL on `action_needs_approval` (`states.py:141`)

- Grep: `git grep -n -E "['\"]action_needs_approval['\"]" -- archeus claude_sessions`: 1 hit, `_tables.py:451` (UI table). Zero fire sites.
- The approval of a running execution goes through the execution machine: `executions.py:1338` fires `hook_asked` on the execution, and the Task stays RUNNING.
- Test pins: none found by grep.
- Relied on by: the Task edge list in `2026-12-pv23-state-vocabulary-design-note.md:47-60` (line check only; it says the edge exists, not that it fires).

### 3.4 Task RUNNING to PAUSED on `pause` and PAUSED to READY on `resume` (`states.py:144-145`)

- Grep: the quoted `'pause'` and `'resume'` sites in `archeus/` are mission sites (`commands.py:450, 467, 518-524`) and the execution machine (`executions.py:390`, `resume` for an execution). No Task fire call uses `pause` or `resume`. Zero Task fire sites.
- The Task fire sites are the 20 calls from `git grep -n "entities.Task" -- archeus | grep -E "fire"`: `authorization.py:777, 907`; `executions.py:704, 707, 711, 725, 727`; `verification.py:320, 501, 518, 529, 540, 551`; `work.py:319, 324, 361, 363, 375, 379`; `execution/handoff.py:50`. None uses `pause`, `resume`, `cancel`, `skip`, `action_needs_approval` or `merge_conflict`.
- Mission pause does not reach the Task rows in the code read (`commands.py:450, 467` act on the mission).
- Test pins: table pins only (`test_gaps_core_domain_states.py:34` lists the PENDING row). No test fires these Task edges that the grep found.
- Relied on by: `2026-12-pv23-state-vocabulary-design-note.md:54` (Task PAUSED row, "ext: paused").

### 3.5 Task cancel edges, PENDING, READY, BLOCKED, PAUSED to CANCELLED (`states.py:154-157`)

- Grep: `cancel` sites are mission sites (`commands.py:537`, `_by_state` with `pick` on CANCELLED) and approval withdrawal. No Task fire call uses `cancel`. Zero Task fire sites.
- Test pins: table pin only (`test_gaps_core_domain_states.py:34`).
- Relied on by: the Task edge lists in `2026-12-pv23-state-vocabulary-design-note.md` (table rows, line check).

### 3.6 Mission UNDERSTANDING to BLOCKED on `needs_clarification` (`states.py:81`)

- Grep: `git grep -n -E "['\"]needs_clarification['\"]" -- archeus claude_sessions`: 1 hit, `_tables.py:434` (UI table). Zero fire sites.
- `archeus/core/application/commands.py:416-420` documents it: "`needs_clarification` is therefore never taken here (p7-design-gate §6)".
- Test pins (the tests fire it directly, so it is exercised but never by production code): `tests/v1/integration/test_lifecycle.py:112, 485, 661`; `tests/v1/integration/test_skeleton.py:687, 694`.
- Relied on by: `2026-12-pv23-state-vocabulary-design-note.md:164` (questions part corrected 2026-12-11, fyq1457, Codex r91: HOLDS (qualified), no longer CONTRADICTED above).

### 3.7 Mission FAILED to REPLANNING on `replan` (`states.py:103`)

- Grep: `git grep -n -E "['\"]replan['\"]" -- archeus claude_sessions`: 1 hit, `_tables.py:425` (UI table). The `DECISIONS` table (`commands.py:274-280`) has no `FAILED` key. Zero fire sites.
- Test pins (fired directly): `tests/v1/integration/test_skeleton.py:709` (`trigger='replan'`); `tests/v1/integration/test_lifecycle.py:519`. Also named in `tests/v1/unit/test_execution_boundaries.py:63` and `tests/v1/unit/test_gaps_core_application_attention.py:298`.
- Relied on by: `2026-12-pv23-state-vocabulary-design-note.md:40` ("working, reason 'replan pending'"); `2026-12-pv23-state-vocabulary-adr-draft.md:240` (PV23-Q4, open); a comment at `executions.py:927` ("FAILED -> replan takes over").

### 3.8 Stop reason `breaker` (`manager.py:61` in `_NOW`; `executions.py:47` in `UNCHARGED`; `entities.py:1075` in `STOP_REASONS`)

- Grep: `git grep -n "stop_reason='breaker'\|stop_reason=\"breaker\"" -- archeus claude_sessions` gives 0 hits. Quoted `'breaker'` in `archeus/`: tuples (`executions.py:47`, `entities.py:1075`, `manager.py:61`), reads (`resources.py:653`), an event payload key (`executions.py:228`, `payload={'breaker': 'open', ...}`, which is not a stop reason), and router step names (`eliminated_at_step`). Zero writers of the stop reason.
- Test pins: membership only (`tests/v1/unit/test_execution_units.py:315`; `tests/v1/unit/test_gaps_core_execution_manager.py:33, 433`; `tests/v1/unit/test_pins_core_execution_manager.py:543, 585-586`). `tests/v1/integration/test_gaps3_core_application_resources_breaker.py:212` calls `stop(rd1.id, 'breaker', 1)` directly, so the only writer is a test.
- Relied on by: `2026-12-v2-hung-executor-stall-note.md:17` (CONTRADICTED above); `2026-12-pv23-state-vocabulary-design-note.md:129`; the breaker row in `2026-12-pv23-state-vocabulary-adr-draft.md:87`.

### 3.9 Extra: execution_node machine, `heartbeat_missed`, `grace_elapsed`, `reconnect` (`states.py:347, 349, 350`)

- Grep: each name quoted in `archeus/` and `claude_sessions/` outside the table and `replay.py`: 0 hits each. `heartbeat` (quoted) has 3 hits, all in the TUI client's SSE events and the mxc channel, not this machine.
- Outside the brief's task and mission scope; listed because the execution audit (fyq1429) raised the same point for the pv24 heartbeat claim.

## 4. Owner list (recommendations only, not decisions)

| # | Never-taken path | Recommendation |
|---|---|---|
| 1 | Task RUNNING to BLOCKED `merge_conflict` (`states.py:149`) | Remove (dead). The live merge-conflict path is the integration machine's `conflict` (`states.py:358`, fired at `verification.py:529`). Fix pv24:83 to cite it. |
| 2 | Task PENDING to SKIPPED `skip` (`states.py:136`) | Remove unless V2 adds a skip action. No V2 phase in the notes read fires it (pv24:109). Owner call. |
| 3 | Task RUNNING to AWAITING_APPROVAL `action_needs_approval` (`states.py:141`) | Remove (dead). Execution approvals use `hook_asked` (`executions.py:1338`) and the Task stays RUNNING. |
| 4 | Task RUNNING to PAUSED `pause`, PAUSED to READY `resume` (`states.py:144-145`) | Keep only if a V2 phase pauses single tasks. No phase found in the notes read. Otherwise remove. Owner call. |
| 5 | Task cancel edges to CANCELLED (`states.py:154-157`) | Keep only if V2 cascades a mission cancel to its tasks. Today no Task fire site exists. Owner call. |
| 6 | Mission UNDERSTANDING to BLOCKED `needs_clarification` (`states.py:81`) | Remove (dead). `commands.py:416-420` already documents it as never taken. Remove the edge and the `_tables.py:434` entry, and update the tests that fire it (`test_lifecycle.py`, `test_skeleton.py`) and pv23-design:164 (done 2026-12-11, fyq1457). (checked 2026-12-11, fyq1460) |
| 7 | Mission FAILED to REPLANNING `replan` (`states.py:103`) | Owner decision. The retryable path already goes EXECUTING to REPLANNING (`task_failed_retryable`). Keep only if V2 adds a replan command from FAILED; the open question is PV23-Q4 (pv23-adr:240). |
| 8 | Stop reason `breaker` (`manager.py:61`, `executions.py:47`, `entities.py:1075`) | Remove from the three tuples (dead). The breaker acts at routing and spawn (`resources.py`, `work.py:358`) and in an event payload, which is what the V2 notes describe. Update the pins listed in 3.8. |
| 9 | Execution_node `heartbeat_missed`, `grace_elapsed`, `reconnect` (`states.py:347, 349, 350`) | Owner decision. Keep only if a V2 phase adds a heartbeat producer; pv24 states there is none. |

No row here is an implementation instruction. Each is a recommendation for the owner.

## 5. Deviations

- Totals are the audits' own verdicts, recounted. The 551 verdicts were not re-run one by one; only the CONTRADICTED rows and the never-taken list were re-checked, with the greps above.
- The mission-attention audit noted that `archeus/core/application/missions.py` does not exist at this base; its claims were checked in `commands.py`, `work.py`, `authorization.py`, `verification.py`, `executions.py` and `engine.py`.
- pv16:47 is judged against today's repo, not its note base (`174a73e3`), as the gui-client audit states.
- Test pins were located by grep and the cited lines only; the test bodies were not run or read in full.
- The task machine's `integration` edges (`states.py:356-366`) are not never-taken: all five triggers have fire sites.
