# Q143 option (a): output-idle timeout, proposal text

Revised 2026-12-11 (fyq1477, Codex r93): r93-2 REAL. After a restart `tools_open` starts empty, so an open tool call lost its exemption. Section 3 now rebuilds the open ids at adoption from the stream (not persisted), and idle checks stay off until the rebuild ends (`tools_ready`). Tests: 10 replaced. Open point 4 revised, open point 14 added. r93-3 REAL. The size clock starts as None and was compared on the next pass. Section 3 now records the first sample as the baseline with no comparison. Test 15 added. Cites in the restart paragraph rechecked at `0a281266` (fyq1477). Verdicts: `D:\Archeus\.collab\runs\triage-fyq1477.md`.

Revised 2026-12-11 (fyq1452, Codex r84): r84-1 REAL, the end is written through the user-stop order (section 3, step order; open point 9 is the outcome label). r84-2 REAL, reload before the idle decision (section 3). r84-3 REAL, the exemption is per unanswered tool id, not cleared by any output (section 3). r84-4 REAL for an unterminated line below MAX_LINE, the clock follows stream size (section 3). Tests added for each (section 4). Open points 9 to 13 added; point 12 withdrawn as a defect (recoverable at boot). Verdicts: `.collab/runs/triage-fyq1452.md`.

Card fyq1438, phase A1 (V2 docs). Base `ceacc50e`. Worktree `D:/archeus-worktrees/pv20-fyq1438`. Docs only: no code, no test run, no network. Nothing here is applied. Each change below goes in only when the owner says yes to Q143 (`.collab/runs/owner-questions-r55.md`, `## Q143`).

Q143 in one line: a RUNNING execution still answers status but writes no stream bytes. Today nothing ends it except a user stop, the e-stop, the mission ending or the account ceiling (`docs/research/2026-12-v2-hung-executor-stall-note.md` section 1). Option (a) adds an idle clock that ends it LOST and charged. Recommendation in Q143: N set by the owner, and a long silent tool call exempt while a tool request is open.

Code cites are to `archeus/core/execution/manager.py` unless another file is named, at base `ceacc50e`.

## 1. Exact text changes (proposed)

### 1a. `docs/architecture/state-machines.md:407-408` (the LOST bullet)

Before (lines 407-408):

```
- **LOST** is decided by Core, never self-reported: no process-registry liveness *and* no output
  for `lost_after` (default 90 s), or node OFFLINE past grace. Reconciliation at boot either
```

After:

```
- **LOST** is decided by Core, never self-reported: no process-registry liveness *and* no output
  for `lost_after` (default 90 s), or node OFFLINE past grace, or (proposed, Q143) a RUNNING
  execution whose process still answers and whose stream does not grow for `output_idle_s`
  (default N, owner to set; see section 2) while no tool call is unanswered. The idle case is
  charged. Option A (recommended, open point 9): this bullet gets no text, because the idle case ends
  as a stop end (STOPPING, then ENDED_KILLED, section 3). Option B: the bullet lists the idle case under
  LOST, charged, as `heartbeat_missing`. Reconciliation at boot either
```

The rest of the bullet (`adopted` / `reconciled_kill`) is unchanged.

### 1b. `docs/architecture/execution-architecture.md:33` (the Limits row, the per-execution clock)

Before (the parenthesis, the part that says no clock exists):

```
(*as built, neither exists for an execution: `--max-budget-usd` is deliberately not passed, and the only bounds are `--max-turns`, the router ceilings and breaker, and context pressure; a wall clock exists only for Archeus's own calls, `limits['timeout_s']`, default 600 s*)
```

After:

```
(*as built, no wall clock exists for an execution: `--max-budget-usd` is deliberately not passed, and the only bounds are `--max-turns`, the router ceilings and breaker, and context pressure; a wall clock exists only for Archeus's own calls, `limits['timeout_s']`, default 600 s. Proposed, Q143, not decided: an output-idle clock, `output_idle_s`, ends a RUNNING execution, charged, when its stream does not grow for that long, unless a tool call is unanswered (p11-design-gate section 15.4)*)
```

### 1c. `docs/architecture/p11-design-gate.md` section 15.4, new rule after line 580

Section 15.4 has no numbered list today, so the new rule starts a numbered list at 1, added as a paragraph after line 580 (`never success**: without an observed exit code 0 there is no ENDED_OK.`) and before the blank line that precedes the `*A7 correction` paragraph. Proposed text:

```
1. **Output idle (proposed, Q143 option (a); not decided).** A RUNNING execution whose process
   answers `status` as running is not covered above. Core reads the stream's size every tick; when it has not
   grown for `output_idle_s` and no tool call is unanswered (a `tool` event whose `tool_result` has not yet been
   read), Core records the stop intent first (STOPPING, charged; open point 9), kills the process by its handle,
   and keeps tracking it until the end is written. A process that writes output is never idle; an unanswered
   tool call is exempt up to the tool cap (section 5). STARTING keeps `start_timeout`; PAUSING, STOPPING and
   HANDING_OFF keep their own clocks.
```

The text above is option A (open point 9). Under option B, step 1 becomes: kill by handle, keep tracking until the process is seen gone, then `lost()` (`executions.py:680`), then the tombstone; a crash between the kill and `lost()` leaves a RUNNING row with no process, which boot ends through `X.lost` (`manager.py:1531-1533` for a non-isolated row).

The list is new, so the label `1.` is the only numbering to settle with the owner; change only that label if the owner wants another.

## 2. The setting

Name: `output_idle_s` (seconds, same `_s` form as `pause_timeout`, `start_timeout`, `lost_after`, `grace_s`).

Where the settings like it are defined and read today:
- Module constant: `PAUSE_TIMEOUT_S = 120.0` (`manager.py:67`). The pattern for a default that engine code may cap against: `engine.py:133` reads `_exec_manager.PAUSE_TIMEOUT_S + 30`.
- Constructor keywords: `ExecutionManager.__init__` (`manager.py:151-152`): `grace_s=10.0, pause_timeout=None, start_timeout=60.0, lost_after=90.0`.
- Validation and storage: `_seconds(name, value)` (`manager.py:142-146`) refuses anything not a finite positive number. Stored at `manager.py:160-163`. `pause_timeout` uses the constant when its keyword is `None` (`manager.py:160-161`).
- Read: `lost_after` and `start_timeout` only in the gone branch (`manager.py:685-686`). `pause_timeout` at `manager.py:855` and `:858`; `grace_s` at `:864`.
- Wiring: `archeus/core/engine.py:110-115` builds the manager with no timeout arguments (only `usage`, `scenarios`, `node`, `broker`, `switches`), so every timeout is its code default.
- Tests set the attributes directly: `tests/test_fyq656_f2_missing_process.py:42`, `tests/v1/unit/test_gaps_core_execution_manager.py:127`, `tests/v1/unit/test_pins_core_execution_manager.py:142`, `tests/test_fyq695_manager_lost_progress.py:23`.

Default: proposed `OUTPUT_IDLE_S = 1200.0` as a module constant beside `PAUSE_TIMEOUT_S` (`manager.py:67`), and a keyword `output_idle_s=None` beside `pause_timeout` (`manager.py:152`), stored like `pause_timeout` (`manager.py:160-161`). Recommendation: 1200 s (20 min). The stall-note prior art (section "Prior art" there) puts vendor idle windows at 5 to 60 min, with 10 min the common CI figure and 30 min the stdio MCP figure.

Bounds: `_seconds` gives finite and positive. Recommendation: also refuse under 60 s and over 3600 s, so a typo cannot kill work in seconds or hold a hung process for hours. This is the one new check; it sits in the constructor next to `_seconds`.

Shown to the user: no. None of `lost_after`, `start_timeout`, `pause_timeout` or `grace_s` appears in a settings surface today. The only UI mention is the trigger-name list for each state (`archeus/cli/tui/_tables.py:383-393`, the `heartbeat_missing` entry at `_tables.py:387`). Following that pattern, `output_idle_s` is not shown as a setting. The N that applied is carried in the reason text (section 3, what is recorded), which is where the user sees it on the ended execution. No new UI row is needed.

Owner-set N means changing the constructor default, as for `lost_after`. Per-policy fields are not recommended: the stall note found no timeout field on `Execution` (`entities.py:1188`) or `ResourcePolicy` (`entities.py:1755`), and adding one is more than this proposal needs.

## 3. The code change, in words only

Where: in `_watch` (`manager.py:668`), in the running path after `p.pop('gone_since', None)` (`manager.py:700`) and before `return did`.

Reload first (r84-2). The `e` that `_watch` holds is read before `_hooks` and `_control` (`manager.py:678-679`), and `_control` can move the execution to STOPPING (`manager.py:832-833`; it rebinds only its own local). `lost()` refuses STOPPING (`executions.py:688-689`). So the check starts with `e = self._reload(e)` and runs only when the reloaded `e.state == 'RUNNING'`. The pattern is `_maybe_handoff` (`manager.py:766-768`).

What clock it reads (r84-4): the stream's size, not the parsed offset. The parsed offset does not move past an unterminated line. (`_step` returns no event for an unterminated line, `archeus/harnesses/base.py:770-771` inside `_step` at `:759`, and `read_stream` stops there, `:893-894`.) The size is `self._offset(e)` (`manager.py:557-564`, `os.path.getsize` of the stream; a missing file is 0, any other `OSError` raises). It is read once per `_watch` pass, in `_watch` and not in `_tail`, because `_tail` can run twice in a pass (`manager.py:671`, `:792`).
- New per-process keys `p['size']` and `p['advanced']`. `_fresh` (`manager.py:567-572`) sets `advanced` to `time.monotonic()` at spawn or adoption and `size` to None.
- First sample (r93-3): when `p['size']` is None, the pass only records the read: `p['size'] = size`, and `p['advanced']` keeps the `_fresh` stamp. No comparison runs on None.
- Each later pass: if the size read is larger than `p['size']`, set `p['size']` and `p['advanced'] = time.monotonic()`. A pass with the same size leaves the stamp alone. A pass whose size read raises freezes the stamp, and a first sample whose read raises records nothing (open point 3).
- Not `p['reported']`. That key is set in `_progress` (`manager.py:773-782`), which returns early without setting it when nothing changed (`manager.py:775-778`), so it is not an output clock.

What the check does: if `time.monotonic() - p['advanced'] >= self.output_idle_s` and no tool call is unanswered (below), then the end follows the user-stop order (r84-1), not the gone branch's order:
1. Record the stop intent first: `self._do(X.stop, execution_id=e.id, reason='no output for %d s' % N, stop_reason='output_idle')`. `X.stop` takes a live process to STOPPING (`executions.py:734`), durable before any kill. The value `output_idle` is new: it is added to `entities.STOP_REASONS` (`entities.py:1075`). It is not in `UNCHARGED` (`executions.py:47`), so the end is charged by default (open point 9 covers the label).
2. Kill by handle through the existing STOPPING path in `_control` (`manager.py:862-865`): it kills once the state is STOPPING and `grace_s` has passed. The idle path does not kill itself.
3. Keep `_procs` and `_unconfirmed_since` while the process runs. `_collect` writes the end once `status` is no longer running: `node.ended` (`manager.py:885`), tracking popped (`:889`), then the terminal `record_end` commit (`:940`). The old text tombstoned and popped before `X.lost` (`manager.py:692-696`, the gone branch copied in step 3 of the old text), so a crash between left a RUNNING row beside an ended record. The idle path keeps the row STOPPING until `record_end` commits, so a crash in `_collect` leaves a STOPPING row. Boot recovers it: a non-isolated row with no process goes through `_collect_gone`, whose STOPPING branch collects it (`manager.py:1268`, `:1524-1527`); an isolated row needs a Core exit tombstone, `_core_exit` (`:1442-1446`, `:1452`), and without one boot calls `X.lost`, which refuses STOPPING (open point 13, pre-existing, same for a user stop).

The kill is needed: an idle process is alive, and without a kill it keeps running after the end is recorded. Step 2 is the existing STOPPING kill, so no new kill call is added.

The tool exemption, and the set that holds it: a new key `p['tools_open']`, an empty set in `_fresh`. The old single flag `p['tool_open']` is gone (r84-3).
- Add the id on a `tool` event: `archeus/harnesses/claude_code/adapter.py:105-107` gives it an `id`. Read in `_tail`, in the event loop at `manager.py:723-733`.
- Remove the id on a `tool_result` event whose `tool_use_id` matches (`adapter.py:115-117`). A result for another id leaves this one open. A set, not a flag, because parallel and sub-agent calls overlap.
- The old rule cleared the flag on any offset advance (`manager.py:722`), so model text or usage that arrived during a long silent tool call ended the exemption early. That is the r84-3 finding (`manager.py:722-737` accepts all output).
- Why the stream and not the mailbox or the hook: `LocalNode.pending_requests` (`archeus/node/local.py:1155`) returns only unanswered requests, and the hook request body has no tool id (`archeus/harnesses/hook.py:255-256`), so an allow cannot be tied to a stream id. The stream's own `tool` and `tool_result` pair carries the id; `archeus/core/application/trace.py:43-54` already pairs them the same way. The PreToolUse and PreCompact registrations (`adapter.py:193-196`) give no completion signal.
- Exemption: while `p['tools_open']` is non-empty the idle check uses a separate cap (section 5, open point 2) instead of `output_idle_s`. A denied or halted call's result line is open point 10.

What is recorded:
- Stop intent: STOPPING with `stop_reason='output_idle'` (`X.stop`, step 1 above). Then the end is written by `_collect`'s `record_end` (`manager.py:940`) with `killed=True`.
- Charged and ended (verified): `record_end` in STOPPING fires `process_gone` (`archeus/core/domain/states.py:195`, to ENDED_KILLED) with `exit_reason='killed'` and `charged = stop_reason not in UNCHARGED` (`executions.py:581-586`). `output_idle` is not in `UNCHARGED` (`executions.py:47`), so the end is charged. `_ended` then `_respond` (`executions.py:654`, `:696-717`) retries while attempts remain (`charged_failure`, `:720-729`), the same as the LOST design. Open point 9 covers only which state name the owner wants.
- The earlier LOST `heartbeat_missing` design (edge `archeus/core/domain/states.py:198`, `executions.lost()` at `executions.py:680-693`, charged at `:691`) is the alternative, kept as open point 9. `lost()` refuses STOPPING (`:688-689`), so it cannot follow step 1 as written.
- Reason text: names N, for example `no output for 1200 s`.

Restart: `_procs` is in memory. A Core restart rebuilds it through `_adopt_orphan` (`manager.py:1167`, which passes the persisted `stream_offset` at `:1205`) or `_adopt` (`manager.py:1524-1528`), both of which call `_fresh`. These cites are rechecked at `0a281266` (fyq1477).
- `p['advanced']` is reset at adoption, so the idle window starts again after each restart. A hung process can survive up to N past each restart. Accepted (open point 4).
- Open tool ids (r93-2). `_adopt` resumes reading at the persisted `stream_offset` (`manager.py:1525`), so the `tool` events read before the restart are not read again, and `p['tools_open']` would start empty. The fix rebuilds the set at adoption and does not persist it. The rebuild reads the stream from byte 0 up to the persisted offset with the adapter's `inspect(handle, offset)` (`archeus/harnesses/claude_code/adapter.py:297-300`, which calls `base.read_stream` in `READ_BUDGET` steps, `archeus/harnesses/base.py:862`). Its normalised events carry the `tool` id (`adapter.py:105-107`) and the `tool_use_id` of each `tool_result` (`adapter.py:115-117`). The replay applies the same rule as `_tail`: add the id on a `tool` event, drop it on a `tool_result` with that id. It starts at byte 0 because no point where the set was empty is stored; the replay gives the set a live run would hold at that offset.
- The replay runs in `_watch` ticks, one `READ_BUDGET` step per tick, as `_tail` does, so adoption never holds the tick. `p['tools_ready']` is False at adoption and True once the replay reaches the persisted offset. The idle branch requires `p['tools_ready']`, so no idle check runs before the rebuild ends. A spawned process starts with `tools_ready` True, since there is no history to replay.
- A read can pass the persisted offset by one line (`read_stream` stops after the line that crosses its budget). The live tail then re-reads from the persisted offset. Add and drop are idempotent, so the overlap does no harm.
- No state is written for the clock, so no migration. Tool ids are not persisted; open point 14 says when that changes.

Unreadable stream: `_tail` returns False on `OSError` and sets `p['unreadable']` (`manager.py:716-718`), and `_offset` raises on any `OSError` other than a missing file. On a pass where either read fails, the stamp is frozen (neither reset nor moved). A read error is not silence (open point 3).

Nothing changes for STARTING (`start_timeout` covers it), PAUSING, STOPPING or HANDING_OFF (their own clocks at `manager.py:855-864`).

## 4. Tests that would pin it

New file (one): `tests/test_q143_output_idle.py`, fake adapter and monkeypatched `time.monotonic`, in the style of `tests/test_fyq656_f2_missing_process.py`.
1. `test_a_running_process_with_no_growth_past_the_window_is_stopped_then_killed`: status running, stream size never grows, clock passes N; expects `X.stop` with `stop_reason='output_idle'` recorded before the kill, one kill by `_control` once STOPPING and `grace_s` has passed, reason text naming N, and no `X.lost` from the idle path.
2. `test_stream_growth_restarts_the_idle_clock`: size grows at N minus 1 s; no stop at N plus 1 s after the first read. Changed from offset to size (r84-4).
3. `test_an_unchanged_size_does_not_restart_the_idle_clock`: a pass with the same size leaves `p['advanced']` unchanged, and an `OSError` in the size read freezes it.
4. `test_an_unanswered_tool_call_exempts_the_silent_call_up_to_its_cap`: a `tool` event with id X and no `tool_result` yet, past N, below `tool_idle_s`, no stop.
5. `test_the_exemption_ends_when_its_own_result_arrives`: a `tool_result` with `tool_use_id` X removes X; the next idle window is the normal N. A `tool_result` for another id leaves X open.
6. `test_a_denied_or_halted_call_is_judged_by_its_result_line`: open point 10 decides what a denied call writes; the test pins the decision once taken. Until then this test is pending.
7. `test_the_idle_end_is_charged_and_the_task_retries`: the end recorded for a killed STOPPING execution with `stop_reason='output_idle'` is charged; the task goes to `execution_failed_retry` while attempts remain. Pending open point 9 for the state name.
8. `test_starting_pausing_and_stopping_keep_their_own_clocks`: none of these states reaches the idle branch.
9. `test_output_idle_s_outside_its_bounds_is_refused`: 0, negative, NaN, 59 and 3601 refused.
10. `test_a_restart_rebuilds_open_tool_ids_before_idle_checks` (r93-2): a `tool` event with id X sits before the persisted offset and has no `tool_result`. After adoption `tools_ready` is False and no stop is recorded past N. Once the replay reaches the offset, X is in `p['tools_open']` and the call stays exempt. A `tool_result` for X read after the restart removes it. The fresh window is pinned here too: `advanced` is now at adoption. Fails on the old text, which set `tools_open` empty at adoption.
11. `test_the_stop_intent_is_durable_before_any_kill` (r84-1): `X.stop` is called before `node.kill`; a failure raised between them leaves the row STOPPING with no ended tombstone; `_procs` is kept until `_collect` writes the end. Fails on the old text, which tombstoned and popped before `X.lost` (`manager.py:692-696`).
12. `test_a_stop_landing_in_hooks_or_control_is_not_idled` (r84-2): `_control` moves the row to STOPPING in the same pass, with the idle deadline reached; expects no second `X.stop` and no `X.lost`. Fails on the old text, which read the `e` from before `_control`.
13. `test_unrelated_output_keeps_an_unanswered_call_exempt` (r84-3): after a `tool` event, `model`, `usage` and assistant text events advance the offset; the call stays exempt. Fails on the old text, which cleared the flag on any offset advance (`manager.py:722`).
14. `test_a_long_partial_line_written_across_N_is_not_idle` (r84-4): the file grows by bytes with no newline, the parsed offset stays still, the size grows; no stop at N plus 1 s after the last growth. Fails on the old text, which read the parsed offset.
15. `test_first_sample_sets_the_baseline_without_comparison` (r93-3): a process with `size` None: the first pass records the size read and runs no comparison (no TypeError). A grown size on the next pass moves `advanced`. A first size read that raises records nothing and leaves `size` None.

Existing pins that would change or must be checked:
- `tests/v1/unit/test_p24_fyq1025_fixes.py:39` (`test_start_timeout_and_lost_after_are_refused_unless_finite_seconds`): add `output_idle_s` to the parameter set. Changes.
- `tests/v1/unit/test_gaps_core_execution_manager.py:127` and `tests/v1/unit/test_pins_core_execution_manager.py:142`: set the four or three timeouts by hand. Add `output_idle_s` or rely on the default. Small change.
- `tests/test_fyq656_f2_missing_process.py:36-42` (`_mgr`) and `tests/test_fyq695_manager_lost_progress.py:23`: gone-path tests. Behaviour unchanged. Their fake status is not running, so the new branch is not reached. Check that `_mgr` sets no status `running` path with a patched clock.
- `tests/test_fyq684_gone_grace.py:7` (`test_a_running_tick_resets_the_grace_for_the_next_gap`): a running tick is the path the new check sits on. It must still pass with the new check and a clock that does not reach N. Check, not expected to change.
- `tests/v1/unit/test_pins_core_execution_manager.py:364` (`test_a_quiet_read_of_the_stream_writes_nothing`) and `:373` (`test_a_new_byte_alone_is_still_a_read_of_the_stream`): they pin `_tail`. Their expectations are unchanged; add an assertion on `p['advanced']` in test 3 above, do not change these.
- `tests/v1/unit/test_p24_fyq984_watch.py:50` and `:59` (pausing and stopping with an unreadable stream): unchanged, since those states are not idle-checked.
- `tests/test_fyq1375_manager_reads.py:123` calls `_tail_budget` directly. Unchanged, but the size read in `_watch` must not raise on a `_fresh` built without it (`p['size']` is None there); check.
- `tests/v1/unit/test_execution_units.py:276` and `tests/v1/integration/test_gaps3_core_application_replay.py:247-277` pin the RUNNING → LOST `heartbeat_missing` edge. Unchanged: under option A (recommended) the idle path does not use that edge, and under option B it reuses it (open point 9).
- `tests/test_fyq717_halted_process_restart.py:69` and `tests/test_fyq863_manager_owner.py:41` replace `_watch`. Unaffected.

Note: the tests above were matched by name and by grep for `lost_after`, `heartbeat_missing`, `_watch`, `_fresh(` and `gone_since`. Their bodies were not read in full, and no test was run.

## 5. Open points for the owner

1. **N (`output_idle_s`).** Recommendation: 1200 s (20 min), inside the 10 to 30 min range from the stall note's prior art, bounds 60 s to 3600 s (section 2). Blocker for everything else: first confirm that a healthy Claude Code run does not go longer than N without stream bytes, including a long model turn with no output. The docs and code read here do not settle that, and no run was made (no network, no test run). Check on one real long run before fixing N.
2. **Is a silent tool call exempt, and for how long.** Recommendation: exempt while `p['tools_open']` is non-empty, with a separate cap of 3600 s. An uncapped exemption would let a stuck tool hold the slot forever. The cap is not 600 s: MCP tools have no short default (`MCP_TOOL_TIMEOUT`, about 28 h, per the stall note), so 600 s would kill a legitimate long MCP call. The cap is a second setting, `tool_idle_s`, same bounds rule; owner may merge it into `output_idle_s` if one number is wanted.
3. **Unreadable stream.** Recommendation: freeze the clock on a pass where `p['unreadable']` is set (neither reset nor advance). A read error is not silence, and a clock that keeps running would kill a working process over a transient `OSError`.
4. **Restart.** Revised 2026-12-11 (fyq1477). The tool exemption no longer lapses on a restart: the owner's answer says an open tool call is exempt until its own result, and section 3 rebuilds the open ids at adoption. Recommendation for the window part, unchanged: accept a fresh window after each restart (`p['advanced']` is reset). Persisting the stamp needs a schema column and the case is rare. The reason text notes the restart if it happens.
5. **The kill.** Recommendation: kill by handle, through the STOPPING kill in `_control` (step 2, section 3). Without the kill an idle process lives on after the end. This is decided by the design, not an open choice, but the owner should see it.
6. **Scope.** Recommendation: RUNNING only (section 3, last paragraph). STARTING is covered by `start_timeout`. PAUSING, STOPPING and HANDING_OFF have their own clocks.
7. **Wording drift already on record.** The stall note found that `docs/architecture/p11-design-gate.md:218` says "no output for `start_timeout`" for STARTING, while the code checks only "gone". Not fixed here. Recommendation: fix it in the same change as 1a and 1c, since both sections describe the same clock.
8. **Doc sign-off.** Sections 1a to 1c change two architecture docs. Recommendation: the owner signs the text, since `state-machines.md` is the state contract.
9. **Outcome label (new, owner).** Option A, recommended: the idle end goes through the user-stop order (section 3, steps 1 to 3): `stop_reason='output_idle'` added to `entities.STOP_REASONS` (`entities.py:1075`), ends as a killed STOPPING execution through `record_end`, charged by default (not in `UNCHARGED`, `executions.py:47`). Reason for the recommendation: it reuses the path a user stop already takes, and keeps one terminal writer. Option B: keep LOST `heartbeat_missing` (`states.py:198`, `executions.lost()` charged, `:691`), which needs the kill to come first, then tracking kept until the process is seen gone, then `lost()`, then the tombstone. A crash between the kill and `lost()` leaves a RUNNING row with no process; boot ends it through `X.lost` (`manager.py:1531-1533` for a non-isolated row, `:1442-1449` for an isolated one). Option B keeps Q143's wording ("ends LOST and charged"), Option A changes it. Option A is verified to end charged (section 3, "What is recorded"). Footprint of A: `STOP_REASONS` (`entities.py:1075`) feeds `stop()` (`executions.py:738`) and the `_CHOICES` check (`entities.py:1198`). The API types `stop_reason` as a plain string (`archeus/api/schemas.py:755`), and a grep found no DB CHECK on it, so no migration is expected; tests that pin the tuple were not searched.
10. **Denied and unreadable tool calls (new).** Does a denied or halted call write a `tool_result` line? If not, its `tool` id stays in `p['tools_open']` until `tool_idle_s`, which exempts a call Core refused. Recommendation: the hook body carries the tool id (`hook.py:255-256` has none today), so Core can close the id on a deny without a result line; check on one real denied call before fixing it. Also: a `tool_result` line over `MAX_LINE` is dropped (`archeus/harnesses/base.py:792`), so its id never closes and the exemption runs to the cap. Recommendation: cap only, with the cap at 3600 s, and log the id on the reason text.
11. **Adjacent: the gone branch reads the same stale `e` (new).** `_watch`'s gone branch (`manager.py:681-697`) tests `e.state` from before `_hooks` and `_control`. A stop that lands in the same pass hits `lost()` in STOPPING, which refuses (`executions.py:688-689`). Not part of Q143; the same reload should go there. Recommendation: reload once after `_control` in `_watch` and use that `e` for both the gone branch and the idle check, in one change with 1a to 1c.
12. **Pop before commit in `_collect` (withdrawn as a defect).** `_collect` pops `_procs` (`manager.py:889`) before `record_end` (`:940`). For the idle path this is recoverable (section 3, step 3): the row stays STOPPING until the commit, and boot collects a processless STOPPING row. No change proposed in Q143.
13. **Isolated STOPPING row with no Core exit tombstone (new, pre-existing).** Boot `_reconcile_isolated` calls `X.lost` when the process is gone and no Core exit tombstone exists (`manager.py:1442-1449`, `_core_exit` at `:1452`). `lost()` refuses STOPPING (`executions.py:688-689`), so a user stop or an idle stop that crashed before `_collect` wrote the tombstone fails at boot. A STOPPING row with no recorded handle also reaches `X.lost` (`manager.py:1266`). Recommendation: boot treats a processless STOPPING row as `_collect_gone` does (`manager.py:1524-1527`), in its own card. The Q143 change needs it only for isolated executions.

14. **Replay cost at adoption (new, fyq1477).** The rebuild in section 3 reads the stream once per adoption, in `READ_BUDGET` steps, before the idle check turns on. A very long stream means a long replay with no idle check meanwhile. **Recommendation:** rebuild now. If a real adoption shows a long replay, persist the open ids with the offset (a column and a migration, its own card).

## 6. Cites (verified at base `ceacc50e`)

manager.py: 61, 67, 142-146, 151-152, 160-163, 567-572, 668, 680-701 (685-686 gone-branch clock; 700 `gone_since` pop), 703-708, 711, 716-718, 720, 722, 773-782 (775-778 early return), 826 (`respond` in `_hooks`), 855-864 (PAUSING/HANDING_OFF/STOPPING clocks and `kill` at 864), 1194, 1503, 1513-1516. engine.py: 110-115, 133. executions.py: 47, 654, 680-692 (691 `charged`), 696, 720-729. states.py: 198. local.py: 1155 (`pending_requests`). claude_code/adapter.py: 193-196 (PreToolUse and PreCompact only). entities.py: 1188, 1755. cli/tui/_tables.py: 383-393 (387 `heartbeat_missing`). state-machines.md: 407-408. execution-architecture.md: 33. p11-design-gate.md: 218, 575-580 (577-580 the 15.4 paragraph), 669-691 (section 19: tailing and events, the offset clock context, unchanged). Tests: as listed in section 4.

Revised 2026-12-11 cites, read at 573455e9. `manager.py` is unchanged since `ceacc50e`, so its cites above hold. `executions.py` changed only in command judging after line 980 (`git diff ceacc50e 573455e9`), so `lost()` at 680-693 holds. New cites: manager.py 557-564 (`_offset`), 671, 678-679, 681-697, 723-737, 766-768, 792, 832-833, 862-865, 872-889, 940, 1247, 1268, 1417, 1446; base.py 770-771, 792, 893-894; adapter.py 105-107, 115-117; hook.py 255-256; trace.py 43-54; entities.py 1075; executions.py 47, 688-689, 734.

Revised 2026-12-11 (fyq1477) cites, read at `0a281266`: manager.py 557-564 (`_offset`), 567-572 (`_fresh`), 1167 (`_adopt_orphan`), 1205 (`stream_offset`), 1524-1528 (`_adopt`, resume at 1525); base.py 862 (`read_stream`); adapter.py 105-107, 115-117, 297-300.

Cite checker: `tools/v2_research/cite_check.py` (found in the revision, run on this note; see the triage file for the result).
