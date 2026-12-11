# Q143 option (a): output-idle timeout, proposal text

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
  execution whose process still answers and writes no new stream bytes for `output_idle_s`
  (default N, owner to set; see section 2) while no tool request is open. The idle case ends
  as `heartbeat_missing`, is charged, and Core kills the process first. Reconciliation at boot either
```

The rest of the bullet (`adopted` / `reconciled_kill`) is unchanged.

### 1b. `docs/architecture/execution-architecture.md:33` (the Limits row, the per-execution clock)

Before (the parenthesis, the part that says no clock exists):

```
(*as built, neither exists for an execution: `--max-budget-usd` is deliberately not passed, and the only bounds are `--max-turns`, the router ceilings and breaker, and context pressure; a wall clock exists only for Archeus's own calls, `limits['timeout_s']`, default 600 s*)
```

After:

```
(*as built, no wall clock exists for an execution: `--max-budget-usd` is deliberately not passed, and the only bounds are `--max-turns`, the router ceilings and breaker, and context pressure; a wall clock exists only for Archeus's own calls, `limits['timeout_s']`, default 600 s. Proposed, Q143, not decided: an output-idle clock, `output_idle_s`, ends a RUNNING execution LOST when it writes no new stream bytes for that long, unless a tool request is open (p11-design-gate section 15.4)*)
```

### 1c. `docs/architecture/p11-design-gate.md` section 15.4, new rule after line 580

Section 15.4 has no numbered list today, so the new rule starts a numbered list at 1, added as a paragraph after line 580 (`never success**: without an observed exit code 0 there is no ENDED_OK.`) and before the blank line that precedes the `*A7 correction` paragraph. Proposed text:

```
1. **Output idle (proposed, Q143 option (a); not decided).** A RUNNING execution whose process
   answers `status` as running is not covered above. Core reads its stream every tick; when no new
   stream bytes have arrived for `output_idle_s` and no tool request is open (the Core-allowed PreToolUse
   whose tool result has not yet been written), Core kills the process by its handle, records the end as
   `heartbeat_missing` (RUNNING → LOST, charged), and then reconciles it as `reconciled_kill`. A
   process that writes output is never idle; a tool request open is exempt up to the tool cap (section 5).
   STARTING keeps `start_timeout`; PAUSING, STOPPING and HANDING_OFF keep their own clocks.
```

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

Shown to the user: no. None of `lost_after`, `start_timeout`, `pause_timeout` or `grace_s` appears in a settings surface today. The only UI mention is the trigger-name list for each state (`archeus/cli/tui/_tables.py:383-393`, the `heartbeat_missing` entry at `_tables.py:387`). Following that pattern, `output_idle_s` is not shown as a setting. The N that applied is carried in the LOST reason text (section 3, what is recorded), which is where the user sees it on the ended execution. No new UI row is needed.

Owner-set N means changing the constructor default, as for `lost_after`. Per-policy fields are not recommended: the stall note found no timeout field on `Execution` (`entities.py:1188`) or `ResourcePolicy` (`entities.py:1755`), and adding one is more than this proposal needs.

## 3. The code change, in words only

Where: in `_watch` (`manager.py:668`), in the `st.state` running path, after `p.pop('gone_since', None)` (`manager.py:700`) and before `return did`. The check runs only when `e.state == 'RUNNING'`.

What clock it reads: a new monotonic stamp in the per-process dict, `p['advanced']`.
- Set to `time.monotonic()` in `_fresh` (`manager.py:567-572`) at spawn or adoption.
- Re-set in `_tail` (`manager.py:711`) at the offset advance, after the early return for "no events and no offset change" (`manager.py:720`) and beside `p['offset'] = snap.offset` (`manager.py:722`). A read with no new bytes does not move it.
- Not `p['reported']`. That key is set in `_progress` (`manager.py:773-782`), which returns early without setting it when nothing changed (`manager.py:775-778`), so it is not an output clock.

What the check does: if `time.monotonic() - p['advanced'] >= self.output_idle_s` and the tool exemption does not hold (below), then:
1. `self.node.kill(p['adapter'], p['handle'], reason='output idle')`, the same call shape as `_control` (`manager.py:864`).
2. `_progress(e, p)` inside a try, as the gone branch does (`manager.py:687-691`), so the last read is kept.
3. `self._procs.pop(e.id)`, `self._unconfirmed_since.pop(e.id, None)`, `self._tombstone(e)` (`manager.py:1503`), as the gone branch does (`manager.py:692-694`).
4. `self._do(X.lost, execution_id=e.id, reason='no output for %d s and no tool request open' % N)`.

The kill is new and needed. The gone branch has no process to kill; an idle process is alive, so without step 1 it keeps running after LOST, and `reconciled_kill` would have to find it at the next boot.

The tool exemption, and the field that holds it: a new key `p['tool_open']`, default False in `_fresh`.
- Set True in `_hooks` where Core answers a PreToolUse with allow: after `self.node.respond(e.id, seq, req, out['decision'], out['reason'])` (`manager.py:826`), when `out['decision'] == 'allow'`.
- Cleared in `_tail` when the offset advances (the tool's result line has been written).
- Why a manager-side field and not the mailbox: `LocalNode.pending_requests` (`archeus/node/local.py:1155`) returns only unanswered requests. After an allow there is nothing open in the mailbox. The hook registers PreToolUse and PreCompact only (`archeus/harnesses/claude_code/adapter.py:193-196`), so there is no PostToolUse signal to read either. The field is the only signal Core has.
- Exemption: while `p['tool_open']` is True the idle check uses a separate cap (section 5, open point 2) instead of `output_idle_s`. A denied, halted or unreadable request sets nothing.

What is recorded:
- Execution state: RUNNING → LOST through the existing edge `('RUNNING', 'LOST', 'heartbeat_missing')` (`archeus/core/domain/states.py:198`), via `executions.lost()` (`archeus/core/application/executions.py:680-692`; mapping `:685`). No new state and no new edge, so `archeus/core/domain/states.py` does not change.
- Charged: `lost()` sets `'charged': True` (`executions.py:691`). `heartbeat_missing` is not in `UNCHARGED` (`executions.py:47`). The task failure class is the default `'execution'` through `_ended` and `_respond` (`executions.py:654`, `:696`), and `charged_failure` retries while attempts remain (`executions.py:720-729`). An idle end is therefore one charged attempt, retried like a crash.
- Reason text: states the N and the tool state, for example `no output for 1200 s and no tool request open`.

Restart: `_procs` is in memory. A Core restart rebuilds it through `_adopt_orphan` (`manager.py:1194`) or `_adopt` (`manager.py:1513-1516`), both of which call `_fresh`.
- `p['advanced']` is reset at adoption, so the idle window starts again after each restart. A hung process can survive up to N past each restart. Accepted (open point 4).
- `p['tool_open']` is False after adoption, so a silent tool call that spans a restart loses its exemption. Accepted, with a note in the LOST reason if it happens (open point 4).
- No state is written for the clock, so no migration.

Unreadable stream: `_tail` returns False on `OSError` and sets `p['unreadable']` (`manager.py:716-718`). The stamp is not moved there, so the clock keeps running. Recommendation in open point 3 is to freeze it instead.

Nothing changes for STARTING (`start_timeout` covers it), PAUSING, STOPPING or HANDING_OFF (their own clocks at `manager.py:855-864`).

## 4. Tests that would pin it

New file (one): `tests/test_q143_output_idle.py`, fake adapter and monkeypatched `time.monotonic`, in the style of `tests/test_fyq656_f2_missing_process.py`.
1. `test_a_running_process_with_no_new_bytes_past_the_window_is_killed_and_lost`: status running, offset never advances, clock passes N; expects one kill with reason `output idle`, one `X.lost`, reason text naming N.
2. `test_new_bytes_restart_the_idle_clock`: offset advances at N minus 1 s; no LOST at N plus 1 s after the first read.
3. `test_a_quiet_read_does_not_restart_the_idle_clock`: `_tail` with the same offset leaves `p['advanced']` unchanged.
4. `test_an_allowed_tool_request_exempts_the_silent_call_up_to_its_cap`: `tool_open` True past N, below the tool cap, no kill.
5. `test_the_tool_exemption_ends_when_its_result_line_arrives`: offset advance clears `tool_open`; the next idle window is the normal N.
6. `test_a_denied_or_halted_request_grants_no_exemption`: decisions `deny` and `halt` leave `tool_open` False.
7. `test_the_idle_end_is_charged_and_the_task_retries`: `lost()` result has `charged` True; task goes to `execution_failed_retry` while attempts remain.
8. `test_starting_pausing_and_stopping_keep_their_own_clocks`: none of these states reaches the idle branch.
9. `test_output_idle_s_outside_its_bounds_is_refused`: 0, negative, NaN, 59 and 3601 refused.
10. `test_a_restart_gives_a_fresh_window_and_no_tool_exemption`: `_fresh` after adoption has `advanced` now and `tool_open` False.

Existing pins that would change or must be checked:
- `tests/v1/unit/test_p24_fyq1025_fixes.py:39` (`test_start_timeout_and_lost_after_are_refused_unless_finite_seconds`): add `output_idle_s` to the parameter set. Changes.
- `tests/v1/unit/test_gaps_core_execution_manager.py:127` and `tests/v1/unit/test_pins_core_execution_manager.py:142`: set the four or three timeouts by hand. Add `output_idle_s` or rely on the default. Small change.
- `tests/test_fyq656_f2_missing_process.py:36-42` (`_mgr`) and `tests/test_fyq695_manager_lost_progress.py:23`: gone-path tests. Behaviour unchanged. Their fake status is not running, so the new branch is not reached. Check that `_mgr` sets no status `running` path with a patched clock.
- `tests/test_fyq684_gone_grace.py:7` (`test_a_running_tick_resets_the_grace_for_the_next_gap`): a running tick is the path the new check sits on. It must still pass with the new check and a clock that does not reach N. Check, not expected to change.
- `tests/v1/unit/test_pins_core_execution_manager.py:364` (`test_a_quiet_read_of_the_stream_writes_nothing`) and `:373` (`test_a_new_byte_alone_is_still_a_read_of_the_stream`): they pin `_tail`. Their expectations are unchanged; add an assertion on `p['advanced']` in test 3 above, do not change these.
- `tests/v1/unit/test_p24_fyq984_watch.py:50` and `:59` (pausing and stopping with an unreadable stream): unchanged, since those states are not idle-checked.
- `tests/test_fyq1375_manager_reads.py:123` calls `_tail_budget` directly. Unchanged, but the `_tail` stamp must not raise on a `_fresh` built without it; check.
- `tests/v1/unit/test_execution_units.py:276` and `tests/v1/integration/test_gaps3_core_application_replay.py:247-277` pin the RUNNING → LOST `heartbeat_missing` edge. Unchanged, because the recommended design reuses that edge. If the owner asks for its own edge instead, these change.
- `tests/test_fyq717_halted_process_restart.py:69` and `tests/test_fyq863_manager_owner.py:41` replace `_watch`. Unaffected.

Note: the tests above were matched by name and by grep for `lost_after`, `heartbeat_missing`, `_watch`, `_fresh(` and `gone_since`. Their bodies were not read in full, and no test was run.

## 5. Open points for the owner

1. **N (`output_idle_s`).** Recommendation: 1200 s (20 min), inside the 10 to 30 min range from the stall note's prior art, bounds 60 s to 3600 s (section 2). Blocker for everything else: first confirm that a healthy Claude Code run does not go longer than N without stream bytes, including a long model turn with no output. The docs and code read here do not settle that, and no run was made (no network, no test run). Check on one real long run before fixing N.
2. **Is a silent tool call exempt, and for how long.** Recommendation: exempt while `p['tool_open']` is True, with a separate cap of 3600 s. An uncapped exemption would let a stuck tool hold the slot forever. The cap is not 600 s: MCP tools have no short default (`MCP_TOOL_TIMEOUT`, about 28 h, per the stall note), so 600 s would kill a legitimate long MCP call. The cap is a second setting, `tool_idle_s`, same bounds rule; owner may merge it into `output_idle_s` if one number is wanted.
3. **Unreadable stream.** Recommendation: freeze the clock on a pass where `p['unreadable']` is set (neither reset nor advance). A read error is not silence, and a clock that keeps running would kill a working process over a transient `OSError`.
4. **Restart.** Recommendation: accept the two losses in section 3 (a fresh window after each restart, and no exemption for a tool call that spans a restart). The alternative is to persist the stamp, which needs a schema column and is not worth it for a rare case. The LOST reason text notes the restart if it happens.
5. **The kill.** Recommendation: kill by handle (step 1, section 3), not only LOST. Without the kill an idle process lives on after LOST. This is decided by the design, not an open choice, but the owner should see it.
6. **Scope.** Recommendation: RUNNING only (section 3, last paragraph). STARTING is covered by `start_timeout`. PAUSING, STOPPING and HANDING_OFF have their own clocks.
7. **Wording drift already on record.** The stall note found that `docs/architecture/p11-design-gate.md:218` says "no output for `start_timeout`" for STARTING, while the code checks only "gone". Not fixed here. Recommendation: fix it in the same change as 1a and 1c, since both sections describe the same clock.
8. **Doc sign-off.** Sections 1a to 1c change two architecture docs. Recommendation: the owner signs the text, since `state-machines.md` is the state contract.

## 6. Cites (verified at base `ceacc50e`)

manager.py: 61, 67, 142-146, 151-152, 160-163, 567-572, 668, 680-701 (685-686 gone-branch clock; 700 `gone_since` pop), 703-708, 711, 716-718, 720, 722, 773-782 (775-778 early return), 826 (`respond` in `_hooks`), 855-864 (PAUSING/HANDING_OFF/STOPPING clocks and `kill` at 864), 1194, 1503, 1513-1516. engine.py: 110-115, 133. executions.py: 47, 654, 680-692 (691 `charged`), 696, 720-729. states.py: 198. local.py: 1155 (`pending_requests`). claude_code/adapter.py: 193-196 (PreToolUse and PreCompact only). entities.py: 1188, 1755. cli/tui/_tables.py: 383-393 (387 `heartbeat_missing`). state-machines.md: 407-408. execution-architecture.md: 33. p11-design-gate.md: 218, 575-580 (577-580 the 15.4 paragraph), 669-691 (section 19: tailing and events, the offset clock context, unchanged). Tests: as listed in section 4.

Cite checker: no cite-checker script was found in `tools/` of this worktree (grep for `cite`), so none was run.
