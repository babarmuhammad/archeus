# Pre-execution resource gate (PV-27): draft amendment

**Status:** PROPOSED (draft, not a decision). **Date:** 2026-12-03. **Owner:** unassigned.
**Checkout read:** `D:\archeus-worktrees\archeus-int36` (branch `pv20-int36`), read only. All `file:line` refs below are in that checkout, read directly.
**Relates to:** PV-27 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:506`); research change 3 (`docs/research/2026-12-agent-coordination-research.md:61`); review finding 9 and Q3 (`D:\Archeus\.collab\runs\review-v2-pv23-28.md:27,39`); ADR-0049 section 3 (`docs/architecture/decisions/ADR-0049.md:122-128`).
**Number:** ADR-0053 exists, so a new record would be ADR-0054.

## Context

1. **What ADR-0049 section 3 covers.** It decides the deny *form* of the per-tool PreToolUse hook: exit 2 with the reason on stderr (`archeus/harnesses/hook.py:20-29`). It says nothing about what the deny is based on, and nothing about starting a process. The review is right: it does not cover a resource deny. Research change 3 is a per-tool hook, but PV-27 says "pre-execution", which is a different point (Core's start path). The two need a decision each.

2. **The start path.**
   - Dispatch creates the execution row in INTENT: `archeus/core/application/work.py:324-377` (`dispatch_task`, tx-only, no node access; `new_execution` at :377).
   - Engine admission checks spawn and route waits before dispatch: `archeus/core/engine.py:277-298`.
   - The manager starts the process: `archeus/core/execution/manager.py:243-254` (`_first`), `:256-432` (`_spawn`). The workspace is made at :307-320; the inventory and `prepare_process` at :384; `node.spawn` at :401. The e-stop is checked at :391 and :429.
   - The estop is a sentinel file read by `node.disarmed()` (`archeus/node/local.py:1059-1060`), and the manager checks it on every tick (`manager.py:158`).

3. **Refusal machinery.**
   - `executions.refuse` (`archeus/core/application/executions.py:345-380`) ends an INTENT as abandoned and sends the task back to READY.
   - `UNCHARGED` (`executions.py:46-48`) and `STOP_REASONS` (`archeus/core/domain/entities.py:1013-1026`) define the reasons.
   - `'spawn'` is the only reason that feeds the O7 breaker: 3 failed starts in 10 min open it for 5 min (`executions.py:55-56, 114-126`). A wait after a failed start is `spawn_wait` (`executions.py:205-215`), 15 s doubling to 5 min.
   - `'binding'` blocks nothing; `BLOCKING` holds only `path_too_long` (`executions.py:51`).

4. **Precedents.**
   - The ceiling check runs in the manager on a timer, reads the usage feed, and stops with the uncharged `ceiling` reason (`manager.py:928-961`, `executions.py:46`).
   - Feed reads must not wait on I/O, because the router runs inside the writer transaction (`archeus/core/routing/usage.py:4-9`).
   - Guards fail closed: "unmeasurable is no progress" (`archeus/core/execution/pressure.py:116-117`).
   - Versioned policy: `ResourcePolicy` is per account (`entities.py:1644-1669`); `PolicyRule` is immutable revisions (`entities.py:1898-1925`).

5. **Signals.**
   - Archeus has no CPU or RAM reader and no `psutil`. `pyproject.toml:79-81` lists only optional dependencies, so the package has no runtime dependencies.
   - The stdlib path is `ctypes` on Windows, as in `archeus/core/homes.py:83-106` and `archeus/node/isolation.py:2083-2101`. `claude_sessions/proc.py:20` already exposes a `WINDOWS` flag.
   - `os.getloadavg` and `/proc` are not used anywhere in the codebase.

6. **Verification runs take another path.** The check commands the user is thinking of (tests) run through `archeus/core/verification/evidence.py:127` (`run_commands`) into `archeus/node/local.py:1473` (`run_check`), not through `manager._spawn`. A gate only on the execution start path would miss them.

## Decision proposed

1. **Where: a Core-side start gate in `manager._spawn`, not in dispatch.**
   - Place it after the isolation decision (`manager.py:283-294`) and before the workspace is made (`:307`). A refusal there writes no workspace and no inventory.
   - Dispatch cannot do it: `dispatch_task` is transactional and takes no node, so a reading passed in would be stale by the time the process starts. The PV-28 note makes the same argument for ancestry (`docs/research/2026-12-pv28-task-fields-design-note.md:54`).
   - Resumes go through `_spawn` too, so they are gated.
   - Add a cheap admission check in `engine.py` that reads the same cached sample and skips the task, so one row is not created on every tick while the machine is busy.

2. **Signals: host CPU busy share and free RAM, sampled by the node, read by Core from a cache.**
   - The node (I/O layer) samples on a background thread every few seconds and keeps the last sample with its timestamp. Core reads only the cache (in memory, as `routing/usage.py` does).
   - Windows: `GetSystemTimes` (two samples give busy %) and `GlobalMemoryStatusEx` (available physical memory), via `ctypes`.
   - Linux: `/proc/stat` (two samples) and `MemAvailable` from `/proc/meminfo`, read as plain files.
   - macOS: no reader in V1.x. Its samples are "unmeasured".
   - No new dependency.

3. **Thresholds are policy, not constants.**
   - A host-scope, versioned policy record: `cpu_max_pct`, `free_ram_min_mb`, `sample_max_age_s`, `enabled`. Each change is a new revision, from a user device only, recorded in the event log. This is the `PolicyRule` pattern, not `ResourcePolicy` (which is per account).
   - Revision 1 is seeded with the values in the user's rule: 60 % CPU, 4096 MB free RAM. Code holds those values only as the seed.

4. **Refusal shape.**
   - A new stop reason `resource`, added to `STOP_REASONS` and `UNCHARGED`. Not `spawn`, because a CPU spike would open the harness breaker and stall every task on that harness for 5 min. Not `binding`, which is named for a different thing.
   - The summary carries the numbers: "CPU 83 % (limit 60 %), free RAM 2.1 GB (floor 4.0 GB), sample taken 12:04:31".
   - The task goes back to READY, uncharged, under a resource wait (30 s doubling to 5 min, as `spawn_wait`).
   - The user sees an Attention item with the numbers. Today a mission blocked by a resource is not an Attention item (`docs/architecture/ARCHEUS_V1_ORCHESTRATION_PLAN.md:531`), so this needs the D-11 extension.
   - **Retry cannot stall forever:** after a cap of continuous refusal (Open question 7), the mission goes BLOCKED with the Attention item and waits for the user. A sample that passes clears the wait.

5. **What the gate must never do.**
   - Never block a stop, the e-stop (sentinel), pause, cancel or handoff. The gate runs only after the `disarmed()` check, and only on a start.
   - Never block a start the user asked for (Open question 4). The numbers are recorded and shown.
   - Never kill a running process because load rose. It is a start gate only.
   - Never read inside the writer transaction, and never write to a repository.
   - Unreadable signal: see Open question 6.

## Alternatives considered

| Option | For | Against |
|---|---|---|
| A. Start gate in `_spawn` with `resource` (proposed) | one point, numbers at the moment of start, execution record exists to carry them | one row per refused attempt without the admission skip |
| B. Dispatch gate in `dispatch_task` | writes nothing when refused, like the breaker's `unblock_at` (`work.py:353-356`) | snapshot is stale at start; the caller must pass the reading in |
| C. Per-tool PreToolUse hook (research change 3 as written) | matches the research's `Bash(*test*)` example | only gates tool calls inside a running agent; does not stop the start; the deny reaches the exit-2 form (ADR-0049 section 3) |
| D. Reuse `spawn` or `binding` | no schema change | opens the breaker or mislabels the cause |

## Consequences

- New stop reason and a policy record; one node sampler; one admission check; Attention extension (D-11).
- ADR-0049 section 3 needs no change under A. It needs one sentence only if C is chosen.
- The review's suggestion to amend ADR-0049 is not what I recommend: a new short ADR-0054 is cleaner, because the decision is about Core's start path and policy, not about settings sources.
- PV-27's prerequisite ("ADR-0049 hook rule (PV-10)") should change to the new record.
- The coordinator's own test gate (research change 3, for the builders) is dev-process. It belongs in the coordinator backlog (review Q2), not in V2.

## Test names (no code)

- `test_start_above_cpu_ceiling_is_refused_with_numbers`
- `test_start_below_free_ram_floor_is_refused_with_numbers`
- `test_start_below_both_thresholds_passes`
- `test_resource_refusal_is_uncharged_and_not_counted_by_spawn_breaker`
- `test_resource_refusal_writes_no_workspace_or_inventory`
- `test_resource_wait_backs_off_and_clears_when_sample_passes`
- `test_resource_cap_blocks_mission_and_raises_attention_item`
- `test_estop_stop_pause_and_handoff_never_read_the_gate`
- `test_user_requested_start_is_not_refused_and_records_numbers`
- `test_stale_sample_is_unmeasured_not_zero`
- `test_unreadable_signal_follows_platform_rule`
- `test_gate_reads_cache_not_sampler_inside_writer_transaction`
- `test_policy_change_is_new_revision_from_user_device_only`
- `test_windows_reader_computes_busy_share_from_two_samples` (fixture numbers)
- `test_linux_reader_parses_meminfo_and_stat_fixtures`

## Open questions for the owner

1. **Scope: agent starts only, or verification runs too?** Recommendation: both, with one policy and one reader. The user's own example (tests over the CPU limit) runs through `evidence.run_commands` (`evidence.py:127`), so an execution-only gate misses it. A refused check goes back to PENDING, uncharged.
2. **Gate point.** Recommendation: A (start gate in `_spawn`). C (per-tool hook) is a separate decision and is the only one that touches the ADR-0049 section 3 deny form.
3. **Stop reason name.** Recommendation: new `resource`. Reusing `spawn` opens the harness breaker; `binding` is the wrong meaning.
4. **User-requested starts** (handoff the user asked for, resume, a verification the user asked for). Recommendation: not refused; the numbers are recorded and shown, as the brief requires. Owner to confirm, because it means a user can start a heavy job on a short machine.
5. **Thresholds and sampling.** Recommendation: 60 % CPU and 4096 MB free RAM, as revision 1 of the host policy; CPU averaged over the last sample pair (a few seconds), not one instant. Owner to confirm the numbers.
6. **Unreadable signal.** Recommendation: fail closed on Windows (where the reader is known to work, so a failure is a fault to surface), and fail open on platforms with no reader, recorded as "unmeasured" and shown in Attention. Failing closed everywhere would stall all work on macOS, and the guards' fail-closed rule (`pressure.py:116-117`) was written for progress, not for a sensor.
7. **Retry cap.** Recommendation: backoff 30 s doubling to 5 min; after 30 min of continuous refusal the mission goes BLOCKED with an Attention item. Owner to confirm the cap.
8. **Attention.** Recommendation: extend D-11 to resource waits in this ADR's work, not a later phase.
9. **Platforms.** Recommendation: Windows and Linux in V1.x; macOS reports "unmeasured" until someone needs it.
10. **Backlog placement.** Recommendation: the product gate stays in V2 (PV-27); the coordinator's builder gate moves to the coordinator backlog, as review Q2 asks.
