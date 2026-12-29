# Pre-execution resource gate (PV-27): draft amendment

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `STOP_REASONS` at `archeus/core/domain/entities.py:1075` (was :1013-1026); `run_check` at `archeus/node/local.py:1526` (was :1476).

Re-anchored 2026-12-08 (fyq1181), on base `a4fa52bb`. Old text kept below.
- REMOVED: `archeus/core/execution/pressure.py:115-120` never held `ResourcePolicy` (`git log -S ResourcePolicy -- archeus/core/execution/pressure.py` is empty, so there is no removing commit). The class is `archeus/core/domain/entities.py:1755`. The cited span still holds the "guards fail closed" text at `:115`. Owner question Q58 covers this cite.

Dated check 2026-12-07 (fyq1149, base `0fc2cfc5`; old text kept below). The fyq1139 re-anchor below holds on its base `34f2826c`. Commit `ea1402bf` (after `34f2826c`) moved `archeus/core/domain/entities.py`, so on `0fc2cfc5` the entities cites in that paragraph are stale: `STOP_REASONS` is at `:1075` (not `:1072`; `:1072` is `EFFORTS`), the `stop_reason` choices at `:1196-1198` (not `:1195`), and the `_CHOICES` check in the validator is at `:182` (`:179` is a `continue`). `local.py:1508` (`run_check`) and `manager.py:258`, `:924`, `:949`, `:164` hold. Open question 6 and its citation are handled by owner question Q58 (owner decisions index section 2.37).

Re-anchored 2026-12-07 (fyq1139), on base `34f2826c`. Old text kept below. Every code citation was opened on that base. The fyq1126 corrections (`STOP_REASONS` at `entities.py:1072`, `run_check` at `local.py:1508`) were re-checked and hold. OK = same content at the cited line (or within 2 lines); MOVED = same content at the new line; CHANGED and REMOVED as defined in the PV-24 paragraph above.
- MOVED: `work.py:324-377` (dispatch, "tx-only") to `dispatch_task` `:326`; `new_execution` is a module function at `:79`, called from `:379` (the draft says `:377`). `engine.py:277-298` (admission) to `_admit` `:289-311`; `spawn_wait` call `:297` (the draft says `:285`).
- MOVED: `manager.py:243-254` (`_first`) to `:249-261`; `manager.py:256-432` (`_spawn`) to `:262-450`; workspace `:307-320` to `:305-321` (hook staging `:305-313`, `_workspace` call `:315`); `prepare_process` `:384` to `:397`; disarm check `:391` to `:404`; `record_process` `:427` to `:444` (`X.record_process`); second disarm check `:429` to `:446`.
- MOVED: `manager.py:895-908` (`_resume`) to `:949` (`_spawn(..., resume_state=...)` call at `:962`); `:870-878` (`_paused`) to `:924`; `:880-893` (`_awaiting`) to `:934`; `manager.py:158` (tick check) to `:164` (`tick` def `:161`).
- MOVED: `local.py:1059-1060` (`disarmed`) to `:1061-1062`.
- MOVED: `executions.py:345-380` (`refuse`) to `:346`; the abandoned branch is `:364`, the discarded branch `:366`. OK: `executions.py:46-48` (`UNCHARGED` at `:47`).
- MOVED: `entities.py:1131` (choices for `stop_reason`) to `:1195`. OK: `entities.py:176-178` (validator loop; the `_CHOICES` check is `:179`).
- MOVED: `executions.py:120` and `:146` (the `spawn` breaker test) to `:121` and `:147`; `executions.py:211` (`spawn_wait` filter `!= 'spawn'`) to `:212`; `:205-215` OK (`spawn_wait` def `:206`).
- MOVED: `executions.py:51` (`BLOCKING`) to `:52`; `executions.py:774-777` (`_block`) to `:775-778`. OK: `states.py:95`, `:99`, `:113`.
- CHANGED: `manager.py:252-253` (cited as the non-EXECUTING check) are the disarmed branch. The check is `manager.py:258` (`if m.state != 'EXECUTING'`, inside `_first`).
- MOVED: `manager.py:928-961` (timer ceiling check) to `_ceilings` `:982`, `_ceiling_of` `:994`, the `'ceiling'` stop at `:1012`, `_spend_caps` `:1017`.
- OK: `routing/usage.py:4-9` (in-memory feed read inside the writer transaction).
- REMOVED: `archeus/core/execution/pressure.py:115-120` ("guards fail closed", `ResourcePolicy`). The file is 120 lines and has no `ResourcePolicy`; `git log -S ResourcePolicy -- archeus/core/execution/pressure.py` is empty (as fyq1126 found). The fail-closed rule is now stated generally in `archeus/core/application/commands.py:239` ("the guards that need it refuse: fail closed") and `archeus/core/application/executions.py:869`. See the owner question below.
- MOVED: `entities.py:1644-1669` (`ResourcePolicy`) to `:1751`; `entities.py:1898-1925` (`PolicyRule`) to `:2023`.
- MOVED: `proc.py:23` (`WINDOWS`) to `:26`; `proc.py:391` and `:419` (the `/proc` reads) to `:394` and `:422`.
- CHANGED: `evidence.py:127` ("a check held by the gate ... returns as held") is the result mapping inside `run_commands` (`:124-130`). No gate and no "held" state exists; the held return is the proposal.
- MOVED: `worker.py:352`, `:369`, `:425`, `:565` (`run_commands` calls) to `:351`, `:368`, `:424`, `:564`. OK: `evidence.py:133` (`run_commands` def), `:149` (`node.run_check`).
- MOVED: `work.py:353-356` (`unblock_at`) to `:355-358`.
- OK: `pyproject.toml:79-81`; `isolation.py:2324` (psutil in a comment); `tests/v1/unit/test_r53_fyq308_mutate.py:14` (psutil import); `isolation.py:2083-2101` (ctypes block from `:2083`); `homes.py:83-106` (ctypes name lookups `_win_name`, `_win_api`, `:80-107`); `hook.py:20-29` (deny form, exit 2); `migrate.py:84` and `:112` (`PRAGMA user_version`); `present.ts:22-35` (`STOPPED` map from `:22`); `test_execution_units.py:316-326` (UNCHARGED pin `:315-326`); `tools/mutate_p20.py:745-749` (matching line `:746`).
- Not a citation, but relevant to Decision 5: `archeus/core/application/resources.py:690` (was :621 at 5a498a8c) (`route_wait`) already gives an admission wait for a task whose route found only harnesses that cannot start (O7). `_admit` reads it at `engine.py:297`, next to `spawn_wait`. The proposed `resource_wait` is a second derived-wait function beside it. The draft does not mention `route_wait`; it should say whether `resource_wait` extends it.
- Effect on the proposal: the gate placement (Decision 1) still holds: `dispatch_task` takes no node, and `prepare_process` (`:397`) and `record_process` (`:444`) still follow the workspace. Open question 6 loses the citation that gives its reason (see the dated question in `owner-questions-r55.md`, Q58).

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/core/domain/entities.py:1013-1026` -> line 1072 (`STOP_REASONS` defined there, moved from line 1013); `archeus/node/local.py:1476` -> line 1508 (`run_check` defined there, moved from line 1476). GONE: `archeus/core/execution/pressure.py:115-120` (`ResourcePolicy` not in the file; no removing commit).

**Status:** PROPOSED (draft, not a decision). **Date:** 2026-12-03 (revised after review `.collab/runs/review-v2-pv27-draft.md`).
Owner status (fyq974): owner-answers-r59.md:66 accepts PV-27 Q1-Q7 and the Q8 doc rows (2026-12-02). The PROPOSED status above is unchanged by this line.
**Checkout read:** `pv20-int36` at `aea88f21` (re-checked 2026-12-03; earlier read was `the staging worktree`), read only. All `file:line` refs are in that checkout, read directly.
**Relates to:** PV-27 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:506`); research change 3 (`docs/research/2026-12-agent-coordination-research.md:61`); review finding 9 and Q3 (`.collab/runs/review-v2-pv23-28.md:27,39`); ADR-0049 section 3 (`docs/architecture/decisions/ADR-0049.md:122-128`); ADR-0050 sections 5-6.
**Number:** ADR-0053 exists, so a new record would be ADR-0054.

## Context

1. **What ADR-0049 section 3 covers.** The deny *form* of the per-tool PreToolUse hook: exit 2, reason on stderr (`archeus/harnesses/hook.py:20-29`). Nothing on what a deny is based on, and nothing on starting a process. Research change 3 is a per-tool hook; PV-27 says "pre-execution", which is Core's start path. Two decisions, not one.

2. **The start path.**
   - Dispatch creates the INTENT row: `archeus/core/application/work.py:328-381` (was :324-377 at a4fa52bb) (tx-only, no node; `new_execution` at :381 (was :377, base not recorded; :379 at 34f2826c)).
   - Engine admission skips tasks in a wait: `archeus/core/engine.py:293-302` (was :277-298 at a4fa52bb) (`spawn_wait` at :301 (was :285, base not recorded; :297 at 34f2826c)).
   - The manager starts the process: `archeus/core/execution/manager.py:265-277` (was :243-254 at a4fa52bb) (`_first`), `:278-472` (`_spawn`; was :256-432 at a4fa52bb, :262-450 at 34f2826c). Workspace (`_workspace` call) at :330 (was :307-320, base not recorded; :315 at 34f2826c); `prepare_process` at :413 (was :384, base not recorded; :397 at 34f2826c); disarm check at :420 (was :391, base not recorded; :404 at 34f2826c); `record_process` at :467 (was :427, base not recorded; :444 at 34f2826c); second disarm check at :469 (was :429, base not recorded; :446 at 34f2826c).
   - Resumes reach `_spawn` from `_resume` (`manager.py:980-993` (was :895-908 at 5a498a8c)), called from `_paused` (:955-963, was :870-878, base not recorded; state PAUSED) and `_awaiting` (:965-978, was :880-893, base not recorded; state AWAITING_APPROVAL).
   - The estop is a sentinel read by `node.disarmed()` (`archeus/node/local.py:1062-1063` (was :1059-1060 at a4fa52bb)); the manager checks it each tick (`manager.py:174` (was :158 at 5a498a8c)).

3. **Refusal machinery.**
   - `executions.refuse` (`archeus/core/application/executions.py:346-381` (was :345-380, base not recorded)): from INTENT it ends as abandoned (:362-364, was :361-363, base not recorded); from any other state it fires `discarded`, ENDED_KILLED (:365-366, was :364-365, base not recorded).
   - `UNCHARGED` (`executions.py:46-48`); `STOP_REASONS` (`archeus/core/domain/entities.py:1075-1088` (was :1013-1026 at 5a498a8c)); the field validator (`entities.py:182-185`, the `_CHOICES` loop (was :174-176, base not recorded; :176-178 at 5a498a8c)).
   - Only `'spawn'` feeds the O7 breaker (`executions.py:121` (was :120 at 5a498a8c; `:206` named `spawn_wait`, not the breaker), :147 (was :146, base not recorded)). `spawn_wait` counts failed starts back to the last non-`spawn` row (`executions.py:206-215` (was :205-215 at a4fa52bb), :212 (was :211, base not recorded)).
   - `BLOCKING` holds only `path_too_long` (`executions.py:52` (was :51 at a4fa52bb)). `_block` (`executions.py:775-777` (was :774-777 at a4fa52bb)) blocks a mission; `unblock` (`archeus/core/domain/states.py:99`) or cancel (`:113`) is the way out of BLOCKED; `:95` is the entry edge from EXECUTING.
   - A non-EXECUTING mission does not start anything (`manager.py:274` (was :252-253 at a4fa52bb)).

4. **Precedents.** The ceiling check runs on a timer in the manager and stops with the uncharged `ceiling` reason (`manager.py:1013-1046` (the 'ceiling' stop is at :1043 in `_ceiling_of`; was :1013-1024, base not recorded; :928-961 at a4fa52bb)). Feed reads must not wait on I/O because the router runs inside the writer transaction (`archeus/core/routing/usage.py:4-9`). Guards fail closed (`archeus/core/execution/pressure.py:115-120`). Per-account policy is `ResourcePolicy` (`entities.py:1755-1812`, was `:1644-1669` at 15136d82); versioned rules are `PolicyRule` (`entities.py:2028-2055` (was :1898-1925 at 5a498a8c)).

5. **Signals.** No CPU or RAM reader exists. `pyproject.toml:79-81` has only optional `dev` and `gui` extras, no runtime dependency key. `psutil` is imported only in a test (`tests/v1/unit/test_r53_fyq308_mutate.py:14`); `archeus/node/isolation.py:2324` names it in a comment only. The Windows path is `ctypes`, as in `archeus/core/homes.py:83-106` and `archeus/node/isolation.py:2083-2101`; `WINDOWS` is defined at `claude_sessions/proc.py:26` (was :23 at a4fa52bb). Linux already reads `/proc` files with plain `open()` (`claude_sessions/proc.py:403` (was :391 at a4fa52bb), :431 (was :419, base not recorded)). `os.getloadavg` is unused.

6. **Verification runs take another path.** Check commands (tests) run through `archeus/core/verification/worker.py:354,371,428,568` (was :352,369,425,565 at a4fa52bb) into `archeus/core/verification/evidence.py:133` (`run_commands`) and `evidence.py:149` (`node.run_check`, defined at `archeus/node/local.py:1529` (was :1476 at 5a498a8c)). A gate only on `_spawn` misses them.

## Decision proposed

1. **Where: a Core-side start gate in `manager._spawn`, before the workspace (`manager.py:278` (was :307 at 5a498a8c)).**
   - The gate first re-reads `node.disarmed()`. If the sentinel is armed, the refusal is `disarmed`, not `resource`; the second check at `:420` (was :391, base not recorded) stays as it is.
   - Placed before `prepare_process` (:413, was :384, base not recorded) and `record_process` (:467, was :427, base not recorded), so a refusal writes no workspace or inventory and never follows a recorded process. A test pins this.
   - Dispatch cannot do it: `dispatch_task` is transactional and takes no node, so a passed-in reading is stale at start (the PV-28 note makes a similar point about a value stamped before dispatch, `docs/research/2026-12-pv28-task-fields-design-note.md:60`).
   - **Resumes are held, not refused.** When `resume_state` is set (`_resume`, :980, was :908, base not recorded), the gate returns without calling `refuse`: the row keeps its PAUSED or AWAITING_APPROVAL state, no end is recorded, the approval is not consumed, and the resume is retried on the next tick. Attention shows "resume waiting for resources". No cap applies, because the user paused or approved the work and it is the user's to resume.

2. **Verification checks: the same policy, one reader.** A check held by the gate (proposed, no code path yet: `archeus/core/verification/evidence.py:126-129` sets only pass, fail or error, and the existing `held: True` return is `_hold` at `archeus/core/application/verification.py:394`, a mission hold for the user; reworded at 1c57ebfc, was: A check held by the gate at evidence.py:127) returns to the verification as "held", uncharged, and is retried on a later pass under the same derived wait (Decision 5) keyed by verification id. (see Open design gaps r65-2) (see Open design gaps r65-3) Own test.

3. **Signals.** The node samples host CPU busy share and free RAM on a background thread every few seconds and keeps the last sample with its time. Core reads only that cache (in memory, as `routing/usage.py` does).
   - Windows: `GetSystemTimes` (two samples give busy %) and `GlobalMemoryStatusEx` (available physical memory), via `ctypes`.
   - Linux: `/proc/stat` (two samples) and `MemAvailable` in `/proc/meminfo`, read with the same `open()` style as `claude_sessions/proc.py`.
   - macOS: no reader in V1.x; samples are "unmeasured".
   - No new dependency.

4. **Thresholds are policy, not constants.** A host-scope, versioned record (`cpu_max_pct`, `free_ram_min_mb`, `sample_max_age_s`, `enabled`). Each change is a new revision, from a user device only, recorded as an event. Revision 1 is seeded with the values in the user's rule (60 % CPU, 4096 MB free RAM); code holds them only as the seed. Not `ResourcePolicy`, which is per account.

5. **Refusal shape.**
   - New stop reason `resource`, in `STOP_REASONS` and `UNCHARGED`. Not `spawn` (it would open the harness breaker and stall every task on that harness for 5 min); not `binding`.
   - The summary carries the numbers, e.g. "CPU 83 % (limit 60 %), free RAM 2.1 GB (floor 4.0 GB), sampled 12:04:31".
   - The refusal is an ordinary Execution row (INTENT abandoned). The task returns to READY uncharged.
   - **Wait and cap, derived from rows (no migration, no timer).** `resource_wait(conn, task_id, now)` counts the trailing run of `resource` rows, as `spawn_wait` does for `spawn`. Until = last refusal's end + 30 s doubling to 5 min. Engine admission (`engine.py:293-302` (was :277-298 at a4fa52bb)) skips the task while the wait runs, so no row is written per tick. The cap is checked by admission on every pass, which needs no row: when the streak's first refusal is 30 min old, admission issues `block` through the command path, `_block` (`executions.py:775` (was :774 at a4fa52bb)), and the mission waits for the user's `unblock` (`states.py:99`). (see Open design gaps r65-1) A sensor that stays unreadable keeps producing refusal rows every wait, so the cap still fires.
   - `spawn_wait` must skip `resource` rows (change at `executions.py:212`, was :211, base not recorded), so a resource refusal does not reset the spawn wait. The breaker already ignores them (`executions.py:120-126`).
   - The user sees an Attention item with the numbers. Today a mission blocked by a resource has no Attention item (`docs/architecture/ARCHEUS_V1_ORCHESTRATION_PLAN.md:531`) [STALE at 6aa53abd, 2026-12-11 (fyq1430): a mission blocked by no eligible resource does get an item. `work.py:373-376` blocks the task (`no_eligible_resource`) and the mission on a route with result `blocked`, and `attention.py:103-110` writes the `no_resource` mission item when every BLOCKED task's last route is `blocked` (`_no_resource`, `attention.py:38-52`).]; D-11 is planned in P21 (:650).
   - A passing sample clears the pre-cap wait only. Once BLOCKED, the mission waits for the user (`states.py:99`).

6. **What the gate must never do.**
   - Never block a stop, the estop, pause, cancel or handoff. The gate runs only on a start (Decision 1).
   - Never refuse-and-end a resume (Decision 1).
   - Never block a start the user asked for. This holds only if Open question 4 is answered that way; until then the default is: not refused, numbers recorded.
   - Never kill a running process because load rose.
   - Never read inside the writer transaction; never write to a repository.
   - Unreadable signal: Open question 6.

## Alternatives considered

| Option | For | Against |
|---|---|---|
| A. Start gate in `_spawn` with `resource` (proposed) | one point, numbers at start, the row carries them | a refusal row per wait interval (bounded, 5 min) |
| B. Dispatch gate in `dispatch_task` | writes nothing when refused, like `unblock_at` (`work.py:357-360`, was :353-356, base not recorded) | snapshot stale at start; caller must pass the reading in |
| C. Per-tool PreToolUse hook (research change 3 as written) | matches the research's `Bash(*test*)` example | gates tool calls inside a running agent, not the start; the deny uses ADR-0049 section 3's exit-2 form |
| D. Reuse `spawn` or `binding` | no schema change | opens the breaker, or mislabels the cause |

## Consequences

- Code touchpoints for `resource`: `entities.py:1075-1088` (was :1013-1026 at 5a498a8c) (`STOP_REASONS`, validated at :182-185 (was :176-178, base not recorded), choices at :1198 (was :1131, base not recorded)); `executions.py:46-48` (`UNCHARGED`); `executions.py:212` (`spawn_wait` skip; was :211, base not recorded); `tests/v1/unit/test_execution_units.py:316-326` (pins the UNCHARGED set, which fails until updated); `tools/mutate_p20.py:745-749` (mutant Q137 matches the literal line `'handoff_user', 'path_too_long', 'spawn',` at :746, which changes); `clients/app/src/state/present.ts:22-35` (`STOPPED` map, otherwise the user sees generic "stopped").
- `stop_reason` is a JSON body field, so no SQL change for the reason. The host policy record needs a migration (`archeus/infra/db/migrate.py:84,112`, `PRAGMA user_version`).
- The wait and cap need no migration: they are derived from rows.
- ADR-0049 section 3 needs no change under A. One sentence only if C is chosen.
- ADR-0050 checked: section 5 (proactive speech only from Attention items) means the new Attention item is the only spoken notice, which is intended; section 6 (no assistant tools) is untouched, and the gate adds no approval or action.
- PV-27's prerequisite ("ADR-0049 hook rule (PV-10)") should change to the new record.
- The coordinator's builder gate (research change 3, dev-process) belongs in the coordinator backlog, not V2.

## Test names (no code)

- `test_start_over_cpu_or_under_ram_is_refused_with_numbers`; `test_start_within_both_thresholds_passes`
- `test_resource_refusal_is_uncharged_and_not_counted_by_spawn_breaker` (kept name)
- `test_resource_refusal_leaves_spawn_wait_unchanged`
- `test_gate_is_never_placed_after_record_process` (ordering guard; also no workspace or inventory written)
- `test_armed_sentinel_during_gate_is_labelled_disarmed_not_resource`
- `test_paused_resume_held_by_gate_keeps_state_and_approval`
- `test_approval_resume_held_by_gate_is_not_consumed`
- `test_resource_wait_backs_off_and_clears_when_sample_passes`
- `test_cap_blocks_mission_with_no_refusal_rows_written` (admission-side cap)
- `test_cap_raises_attention_item_and_mission_waits_for_unblock`
- `test_unreadable_sensor_keeps_refusing_and_cap_still_fires`; `test_unreadable_signal_follows_platform_rule`
- `test_verification_check_held_uncharged_and_retried_on_wait`
- `test_estop_stop_pause_and_handoff_never_read_the_gate`
- `test_user_requested_start_is_not_refused_and_records_numbers` (conditional on Q4)
- `test_stale_sample_is_unmeasured_not_zero`; `test_gate_reads_cache_not_sampler_inside_writer_transaction`
- `test_policy_change_is_new_revision_from_user_device_only`
- `test_windows_and_linux_readers_parse_fixture_samples`

## Open questions for the owner

1. **Scope: agent starts only, or verification checks too?** Recommendation: both, one policy and one reader. Tests the user runs go through `evidence.py:133` (was :127 at a4fa52bb) (`run_commands`), so an execution-only gate misses the user's own example.
2. **Gate point.** Recommendation: A (start gate in `_spawn`). C is a separate decision and is the only one that touches the ADR-0049 section 3 deny form.
3. **Stop reason name.** Recommendation: new `resource`. Reusing `spawn` opens the breaker; `binding` means something else.
4. **User-requested starts** (a handoff the user asked for, a verification the user asked for). Recommendation: not refused; numbers recorded and shown, as the brief requires. Owner to confirm, because it lets a user start a heavy job on a short machine. Resumes are held in any case (Decision 1).
5. **Thresholds and sampling.** Recommendation: 60 % CPU and 4096 MB free RAM as revision 1; CPU from the last sample pair, not one instant. Owner to confirm the numbers.
6. **Unreadable signal.** Recommendation: fail closed on Windows (the reader is known to work, so a failure is a fault to surface); fail open elsewhere, recorded as "unmeasured" and shown in Attention. Failing closed everywhere would stall all work on macOS, and the guards' fail-closed rule (`pressure.py:115`) was written for progress, not sensors.
7. **Retry cap (changed).** Recommendation: wait 30 s doubling to 5 min, derived from refusal rows; cap of 30 min from the streak's first refusal, checked by admission on every pass, then the mission goes BLOCKED. Owner to confirm the 30 min.
8. **Attention and D-11 (changed).** This moves D-11's resource-blocked item out of P21 (`ARCHEUS_V1_ORCHESTRATION_PLAN.md:650`). Recommendation: yes, done with this ADR's work. Owner decides, since it reorders P21. DECIDED by the owner Q288 2026-12-12: yes, moved out of P21 with this ADR's work.
9. **Platforms.** Recommendation: Windows and Linux in V1.x; macOS reports "unmeasured" until someone needs it. DECIDED by the owner Q289 2026-12-12: Windows and Linux in V1.x; macOS reports "unmeasured".
10. **Backlog placement.** Recommendation: the product gate stays in V2 (PV-27); the coordinator's builder gate moves to the coordinator backlog, as review Q2 asks. DECIDED by the owner Q290 2026-12-12: the product gate stays in V2 (PV-27); the builder gate moves to the coordinator backlog.

## Open design gaps (Codex r65, 2026-12-10)

Source: Codex read-only review `.collab/reviews/CODEX-REVIEW-design-v2-r65-resource-gate.md`, triaged in `.collab/runs/triage-codex-design-v2-r65.md`. Each entry is a proposal for the owner, not a decision. Cites were read on base 08349058 (fyq1339).

1. **The 30-minute cap does not reset on unblock.** Decision 5 derives the cap from the trailing run of `resource` rows only, so refusal rows written before an owner unblock still count, and the mission blocks again on the next admission pass. Code: `archeus/core/application/commands.py:526` (`resume` fires the mission trigger and writes no reset; holds).
   PROPOSED: stamp a resource-wait generation on unblock; `resource` rows written before the stamp do not count toward the streak or the 30-minute cap.

2. **A resource hold on verification uses the verifier ERROR path.** Decision 2 makes a held check uncharged, but the verifier counts every ERROR as an attempt (`errors + 1`), and ERROR retries are bounded, so sustained pressure can use up the retries. The check-result vocabulary has no held state, and the worker only skips RUNNING rows. Code: `archeus/core/application/verification.py:284` (`errors=v.errors + 1`; holds); `archeus/core/domain/entities.py:1413` (`CHECK_RESULTS` has no `held`; holds); `archeus/core/verification/worker.py:165` (skips RUNNING rows; holds); `docs/architecture/p13-design-gate.md:174` (ERROR retries bounded; holds).
   PROPOSED: a separate held state with its own timer, uncharged and not counted in `errors`, persisted so it survives a Core restart, with worker transitions defined for it.

3. **The gate misses the confined verification path.** Decision 2 hangs the check gate on the `run_commands` path (`evidence.py`). Confined checks are called directly from the worker through `run_confined_check` and never reach `run_commands`, so they would run above the resource limits. Code: `archeus/core/verification/worker.py:320` (direct call; holds); `archeus/core/verification/evidence.py:136-137` (the `CONFINED_VERIFIER` guard that keeps confined rows out of `run_commands`; the Codex cite :135 is the docstring line, corrected); `docs/architecture/pv20-execution-isolation-design.md:581` (confined verification identity; holds).
   PROPOSED: one Core gate called before both `run_commands` and `run_confined_check`, with the same policy and the same held return.
