# V2 research: a hung but answering executor (stall)

Date 2026-12-11. Card fyq1404, phase A1 (V2 research). Base `4b220343` (staging head). Follows the gap that fyq1396 found under PV24-Q4 (`.collab/runs/triage-fyq1396.md`). Every code cite was opened at base `4b220343`. Design cites are to the files named. Nothing here is decided; section 4 is a proposal for the owner.

## 1. What happens today to a RUNNING process that still answers and writes nothing

- Each tick `_step` sends a tracked RUNNING execution to `_watch` (`archeus/core/execution/manager.py:265-267`).
- `_watch` reads the stream (`manager.py:671`; `_tail` `:711`, offset advance `:722`), then calls `adapter.status(handle)` (`manager.py:680`). When the state is `running` the gone branch (`manager.py:681-698`) is skipped, `gone_since` is cleared (`:700`) and the tick returns (`:701`). No timer is read on this path.
- The status is an OS identity test: `archeus/harnesses/claude_code/adapter.py:275-288` returns `running` when the PID's creation time matches the handle. The harness is not asked anything. A hung process whose PID still exists reads `running` every tick.
- `_progress` (`manager.py:773-782`) records output at most once per `PROGRESS_S` = 1.0 s (`manager.py:62`, `:744`). It changes no state and starts no clock.
- `lost_after` (default 90 s, `manager.py:152`, `:163`) and `start_timeout` (default 60 s, `manager.py:152`, `:162`) are constructor arguments of `ExecutionManager`. They are read only in the gone branch (`manager.py:685-686`). `archeus/core/engine.py:110-115` builds the manager without them, so the defaults apply.
- No field of the execution entity or of `ResourcePolicy` holds a stall or idle timeout: `archeus/core/domain/entities.py:1188` (Execution), `:1755` (ResourcePolicy); grep for `lost_after` and `start_timeout` in `entities.py` finds nothing.

What ends it, if anything:
- A user stop, the e-stop, or a mission that ends or is cancelled: `_control` (`manager.py:829-870`), edge `RUNNING → STOPPING: stop` (`archeus/core/domain/states.py:185`). The kill follows the grace `grace_s` = 10 s (`manager.py:863-864`; `p11-design-gate.md:439`).
- An account usage ceiling: `_ceilings` (`manager.py:1046-1053`) and `_ceiling_of` (`manager.py:1058-1077`) stop every execution on an account when the worst usage window reaches `allocation_pct`. With no windows in the feed it returns 0 (`manager.py:1071-1072`). This is account usage, not time per execution, and it does not see a silent process.
- A limit error or the breaker (`STOP_REASONS`, `archeus/core/domain/entities.py:1075`).
- No wall clock: `docs/architecture/execution-architecture.md:33` says the wall-clock timeout "neither exists for an execution"; the only one is `limits['timeout_s']` for Archeus's own calls.
- Nothing else. The pause timeout exists only in PAUSING (`manager.py:858`).

## 2. What the design documents require for this case

- `docs/architecture/p11-design-gate.md:575-580` (section 15.4) covers a process that is gone without an observed exit: grace `lost_after` (90 s), then `heartbeat_missing`, then LOST. **The design is silent** on a live process that writes nothing.
- `docs/architecture/state-machines.md:407-408`: "LOST is decided by Core, never self-reported: no process-registry liveness *and* no output for `lost_after` (default 90 s)". Read literally, a live process is not LOST under this text, because the liveness clause fails. The text names output but does not require stall detection.
- `docs/architecture/p11-design-gate.md:218`: "`STARTING → LOST: start_timeout` ... no output for `start_timeout` (60 s) and the process is gone". The code checks only "gone" (`manager.py:682-686`), not output. This is wording drift, not a hang rule.
- `docs/architecture/p11-design-gate.md:434-441` (section 12.2): the ceiling is usage-based and stops gracefully, uncharged.
- `docs/architecture/pv20-threat-model.md:88` and `:139-159` cover a hung Core with the mxc heartbeat. That is Core hung, not an executor hung.
- Grep of `docs/architecture` for hang, stall, idle timeout and heartbeat finds no execution rule for a silent live process. The heartbeat that exists is for remote nodes (`execution-architecture.md:371`, deferred).

## 3. Options

**(a) Output-idle timeout per execution policy.** No new bytes for N seconds, the execution goes LOST with a new reason.
- Code path: stamp the time of the last offset advance in `_tail` (`manager.py:722`), check it in `_watch` for RUNNING, and call `X.lost` (`manager.py:695`).
- State edge: reuse `RUNNING → LOST: heartbeat_missing` (`states.py:198`) through `lost()` (`archeus/core/application/executions.py:680-692`, mapping at `:685`) with a new reason text, or add a named edge.
- Costs: `lost()` charges the run (`executions.py:691`), so a legitimate silent run (a long model turn or a long tool call that writes no stream event) is charged and killed. N has no home today: it is a new per-execution or per-policy field. Stamps live in `_procs` and reset on Core restart. `state-machines.md:407` needs wording. Whether Claude Code writes stream events during a long tool call is not verified (no network, no run).
- Tests that would move (matched by name, not read in full): `test_fyq656_f2_missing_process.py`, `test_fyq684_gone_grace.py`, `test_fyq695_manager_lost_progress.py`, `test_p24_fyq1231_unconfirmed_grace.py`, `test_execution.py`, `test_gaps15_execution_manager_a.py`, `test_gaps_core_execution_manager.py`, `test_pins_core_execution_manager.py`.

**(b) Liveness probe that the harness answers.**
- Code path: a new adapter operation beside `status` (`archeus/harnesses/base.py:293`; implementations `claude_code/adapter.py:275`, `fake.py:130`). Today `status` answers from OS identity only (section 1).
- State edge: the same `heartbeat_missing` edge if the probe fails.
- Costs: every harness adapter must implement and declare it (`ADR-0022`, adapters declare capabilities). The Claude Code request that would answer is not identified in the code read. A probe answered by a stuck runtime may still answer; that is unknown here. Protocol drift per CLI.
- Tests that would move (names matched): `test_gaps_harnesses_claude_code_adapter.py`, `test_pins_harnesses_claude_code_adapter.py`, `test_pins_core_execution_manager.py`, `test_gaps_core_execution_manager.py`.

**(c) Leave it to the user stop and the usage ceiling.** No code.
- Costs: a hung run holds its account's concurrency slot (`manager.py:1033-1035` counts STARTING and RUNNING) and its mission until a person notices. The ceiling does not fire without usage windows (`manager.py:1071-1072`). An unattended run stalls with no end (`test_fyq1141_unattended_p24.py` matches the unattended name).
- Edge: the user path `RUNNING → STOPPING: stop` (`states.py:185`) only.
- Tests (names matched): `test_gaps15_execution_manager_b.py`, `test_gaps18_execution_manager_a.py`, `test_plan_execute.py`.

## 4. Proposal (for the owner, not decided)

Option (a), with N set by the owner and a default the owner chooses. Reason: it is the only option that bounds a hung executor inside Core with no harness protocol (b needs a protocol nobody has read), and it reuses an existing edge (c leaves slots held with no end). Its cost is accepted up front: a long silent run can be charged and killed, and the owner must decide whether a long silent tool call is exempt.

OWNER QUESTION TO FILE (coordinator files it; not numbered here): "A RUNNING execution still answers status but writes no stream output for a set time. Should Core end it LOST and charged? If yes: what default N, and is a long silent tool call exempt? Note that `state-machines.md:407` ties LOST to liveness AND no output, so its wording would change with a yes."

## 5. Corrections found

- `archeus/core/execution/manager.py:122` (cited in the PV-24 note, section 3b line 137): at base `4b220343` the argument is at `:152` and `:163`. Read at `:685-686`.
- The brief's premise "execution policy entity fields": none exist. `lost_after` and `start_timeout` are `ExecutionManager` constructor arguments only. This matters for option (a), which assumes a per-execution policy.
- PV-24 note line 106 cites `executions.py:588` for the one `lost()` caller; at base it is `executions.py:589`.
- `docs/architecture/p11-design-gate.md:218` says "no output for start_timeout" for STARTING; the code tests only "gone" (`manager.py:682-686`).
- PV-24 note line 181 (the r76 line): its cites `manager.py:686`, `:681-682` and `:680` are confirmed at base.

## 6. Cite list (verified at base `4b220343`)

manager.py: 62, 152, 163, 265-267, 671, 680-701, 711, 722, 744, 773-782, 829-870, 858, 863-864, 1033-1035, 1046-1077, 1071-1072. executions.py: 47, 589, 680-692, 685, 689-691. states.py: 185, 198. entities.py: 1075, 1188, 1755. adapter.py (claude_code): 275-288. engine.py: 110-115. execution-architecture.md: 33, 371. p11-design-gate.md: 218, 434-441, 575-580. state-machines.md: 407-408. pv20-threat-model.md: 88, 139-159. ADR-0022 (line 7 of the file).
