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
- A user stop, the e-stop, or a mission that ends or is cancelled: `_control` (`manager.py:829-870`), edge `RUNNING → STOPPING: stop` (`archeus/core/domain/states.py:185`). The kill follows the grace `grace_s` = 10 s (`manager.py:863-864`; `p11-design-gate.md:439`). [STALE at 57b047ab, 2026-12-11 (fyq1429): the e-stop is not on the grace. `estop` is in `_NOW` (`manager.py:61`), and at `manager.py:862-863` a STOPPING process is killed at once when `disarmed` or its `stop_reason` is in `_NOW`; only a user stop waits for `grace_s`.]
- An account usage ceiling: `_ceilings` (`manager.py:1046-1053`) and `_ceiling_of` (`manager.py:1058-1077`) stop every execution on an account when the worst usage window reaches `allocation_pct`. With no windows in the feed it returns 0 (`manager.py:1071-1072`). This is account usage, not time per execution, and it does not see a silent process.
- A limit error or the breaker (`STOP_REASONS`, `archeus/core/domain/entities.py:1075`). [STALE at 57b047ab, 2026-12-11 (fyq1429): nothing ends a run with `breaker`. No code writes `stop_reason='breaker'` (grep of `archeus/`: the value appears only in tuples, `resources.py:653` reads and the `manager.py:61` list). A stream limit does end it: `manager.py:738-743` calls `_stop_account` with `limit`.]
- No wall clock: `docs/architecture/execution-architecture.md:33` says the wall-clock timeout "neither exists for an execution"; the only one is `limits['timeout_s']` for Archeus's own calls.
- Nothing else. The pause timeout exists only in PAUSING (`manager.py:858`). [STALE at 57b047ab, 2026-12-11 (fyq1429): `pause_timeout` is also read for HANDING_OFF at `manager.py:855-856`, which kills the process after the same timeout.]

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

## Prior art for the idle timeout N (fyq1414, 2026-12-11)

Primary vendor documentation only, read 2026-12-11 by a read-only fetch (User-Agent of the fetch tool, no account, no login). Q143 option (a) asks for N; these are the defaults vendors ship.

| System | Setting | What counts as activity | Default | Silent step exempt? | Source |
| :- | :- | :- | :- | :- | :- |
| CircleCI | `run` step `no_output_timeout` | "Elapsed time the command can run without output" (what counts as output not defined) | 10 min per run step; job cap by plan (1 h Free, 3 h Performance, 5 h Scale) | Raise the key on that step only | circleci.com/docs/reference/configuration-reference/ |
| GitLab CI | project `Timeout` (Settings > CI/CD) | Wall clock; separately "Jobs without an output for one hour are dropped regardless of the timeout" | 60 min (min 10 min) | No per-job override on the page; a runner timeout can only lower it | docs.gitlab.com/ee/ci/pipelines/settings.html |
| Jenkins | Build Timeout plugin, "No activity" strategy | Not confirmed: the plugin page lists the strategy names only; the README fetch failed | not confirmed | not confirmed | plugins.jenkins.io/build-timeout/ (partial) |
| Buildkite | command step `timeout_in_minutes` | Wall clock ("maximum number of minutes a job ... is allowed to run"); no output-idle key | not stated (set in the UI) | Raise the key on that step | buildkite.com/docs/pipelines/configure/step-types/command-step |
| Azure Pipelines | job `timeoutInMinutes`, `cancelTimeoutInMinutes` | Wall clock; no idle key | 60 min | Raise the key on that job | learn.microsoft.com/en-us/azure/devops/pipelines/yaml-schema/jobs-job |
| GitHub Actions | `jobs.<id>.timeout-minutes`, `steps[*].timeout-minutes` | Wall clock; no idle key seen | Max 360 stated; the job default (360) is not in the fetched excerpt | Raise the key, up to 360 | docs.github.com/en/actions/using-workflows/workflow-syntax-for-github-actions (read in two parts) |
| Travis CI | build no-output limit (no key) | "If no output is received from a build for 10 minutes" (output not defined on the page) | 10 min | Yes, by `travis_wait [minutes]`, which prints a line every minute; default window 20 min | docs.travis-ci.com/user/common-build-problems/ |
| Claude Code | `BASH_DEFAULT_TIMEOUT_MS`, `BASH_MAX_TIMEOUT_MS` | Wall clock on a foreground Bash or PowerShell command; no idle key | 120000 ms (2 min); max 600000 ms (10 min) | No; the model sets a value up to the max | code.claude.com/docs/en/env-vars |
| Claude Code | `MCP_TOOL_TIMEOUT` | Wall clock on an MCP tool call | 100000000 ms (about 28 h) | Per-server `timeout` in `.mcp.json` overrides it | code.claude.com/docs/en/env-vars |
| Claude Code | `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` | "no response and no progress notification" for this long aborts the call | 300000 ms network, 1800000 ms stdio | Yes: `0` disables; per-server `timeout` of at least 1000 sets that server's idle window | code.claude.com/docs/en/env-vars |
| Claude Code | `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS` | Elapsed time, not idle: a slow MCP call moves to a background task | 120000 ms | `0` turns it off | code.claude.com/docs/en/env-vars |
| OpenAI Codex CLI | `mcp_servers.<id>.tool_timeout_sec` | Wall clock per MCP tool call (no idle rule shown) | 60 s | Raise per server | learn.chatgpt.com/docs/config-file/config-reference (redirect from developers.openai.com/codex/config-reference) |
| OpenAI Codex CLI | `model_providers.<id>.stream_idle_timeout_ms` | Idle on the model SSE stream | 300000 ms | Not stated | same page |

Shell or command timeout for Codex: not found in the first 100000 characters of the page (the rest was not read). Not verified.

Defaults seen run from 60 s (Codex MCP tool, a per-call wall clock) to about 28 h (Claude Code MCP overall); the idle windows that end a silent run run from 10 min (Travis, CircleCI-style output limits) and 5 min (Claude Code network MCP, Codex model stream) to 30 min (Claude Code stdio MCP) and 1 h (GitLab drops silent jobs). Vendors that have an idle rule use 5 to 60 min; the wall clocks are 60 min to 6 h for CI jobs.

A legitimately silent step is handled in one of three ways: a per-step or per-server raise of the limit (CircleCI, Buildkite, Azure, GitHub, Claude Code `MCP_TOOL_TIMEOUT`); a heartbeat that counts as activity (Travis `travis_wait` prints a line each minute; Claude Code counts a progress notification as activity and lets `0` switch the idle check off); or no exemption at all, the step is simply killed (GitLab, Azure, Buildkite). Only the progress-notification rule of Claude Code is an activity-based exemption that the harness itself sends.

Suggestion for the owner (proposed, not decided): N in the 10 to 30 min range fits the vendor idle windows, with 10 min the common CI figure and 30 min the stdio MCP figure. For Q143's silent-tool-call question, the vendors that exempt a silent step do it per step or per server with an explicit raise, or with a heartbeat that counts as activity; none turns the rule off for a whole run. So a silent tool call could be exempt only while its tool request is open, with a longer window, and the exemption should be stated in the design, not left as a blanket.
