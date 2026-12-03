# PV-28 design note: Task fields for coordinated work

Checkout for every file:line in this note: `D:\archeus-worktrees\archeus-int36` (branch `pv20-int36`, HEAD `ab7cb79b` when checked). Not `D:\Archeus`. Where `D:\Archeus` numbers differ, they are not used here.

Status: design note only. No code, no tests run, no commit. Nothing in V2 production phases is authorised by this note. Core work (V1.x) needs its own card and red tests first.

Scope: the Core `Task` entity needs three fields that our file board carries on every card: a base revision, a verification command, and a review gate. This note fixes their types, who sets and reads them, what they touch, and how stored data stays valid. The client card view (the V2 part of PV-28) is out of scope.

## 1. Problem

The coordination research (`docs/research/2026-12-agent-coordination-research.md`, sections 1 and 3) describes what our file board does and Core `Task` cannot:

| File board does (research) | Core `Task` today (int36) |
|---|---|
| Card carries the base commit SHA; builder stops STALE if it differs (change 5). | No base on the task. `Verification.base_revision` (`entities.py:1360`) is a result written after the run. Nothing is checked before dispatch. |
| Card names its own verify command (card format: `scope`, `accept`, `verify`, `review`; see `.collab/QWEN-CARD-T-2249.md` lines 4-7). | No per-task command. Every task runs the latest inspected test and build commands of the project (section 2). |
| Separate review gate before merge (change 11). | `acceptance` has `check: automatic|human` (`entities.py:1079`). No way for a task to name its gate or reviewer. |
| File ownership per card; overlapping cards rejected (change 4). | Covered in part: `touches` (`entities.py:1072`) and the overlap check in `engine.py:80-86`. No new field needed. |
| Reports are data: check claims against diff and test output (change 8). | Covered for verification: `_run_and_record` records diff stat and test output (`worker.py:362`). |

Three gaps: no base to check before dispatch, no per-task verification command, no review gate. Research change 9 (claim locks, dependency unblock) is PV-24, not this note.

## 2. Current Task fields and the code that reads them (int36)

Task entity: `entities.py:1040` (`class Task`). `_CHOICES` 1045-1046; `_REFS` 1047; `_FROZEN` 1050-1053 (the dispatch contract is fixed per plan version); fields 1054-1088; `_check` 1090-1107; `from_dict` 1110.

Relevant fields: `effort` 1070 (a P19 field, already filtered as None in the digest, see section 4), `workspace_mode` 1071, `touches` 1072, `inputs` 1074, `refs` 1075, `serves` 1077, `acceptance` 1079, `estimate` 1080, `depends_on` 1060, `action_classes` 1061.

Where the verification command comes from today:
- `evidence.py:29-46` `commands()`: the test and build commands of the latest COMPLETED `RepositoryInspection` of the project's repository. Project-level, not task-level.
- `worker.py:210`: `_workspace_of` returns those commands for a task check.
- `worker.py:233`: the confined route is tried only for a guarded mission (`if guarded else None`).
- `worker.py:242`: `cmds = [] if guarded else [...]`. Guarded missions get no commands.
- `worker.py:243-247`: no command or no automatic check gives a human verdict (`generic_human`).
- `worker.py:413` and `:421`: `_retry` reads the commands again at retry time.
- `worker.py:274-289`: `_confined_route` declines when there is not exactly one command (`:289`).

Where the base comes from today:
- `worker.py:192-210` `_workspace_of`: the base is the merge-base of the result head and the mission branch (or HEAD). Nothing compares it with a planned base.
- The execution's seed is `Execution.seed_revision` (`entities.py:1197`, checked at `:1221-1223`). It is set when the process is prepared: `manager.py:384-387` calls `executions.prepare_process` with `seed_revision=seed`. `executions.py:270-272` validates the commit id, and `:286-289` refuses a changed seed on a later process.

Plan validation: `validate.problems(tasks, *, criteria, explicit, asked)` at `planning/validate.py:178`. Callers: `work.py:169` (propose a plan), `work.py:270` (a second plan path), and `planner.py:259` and `:286`.

Commit id regex: `entities.py:46`, `SEED_REVISION = re.compile(r'[0-9a-f]{40}|[0-9a-f]{64}')`.

Verification entity: `entities.py:1339`. `verifier` choices 1343, including `'generic_human'`. `_FROZEN` 1346-1347 includes `base_revision`. `independent` 1351 (`Verification` class; `:1423` is another entity). `base_revision` 1360. `verifier_version` 1364.

## 3. Proposed fields

All three default to `None` or `()`, so every existing plan and task keeps today's behaviour.

| Field | Type | Default | Set by | Read by | Checked where |
|---|---|---|---|---|---|
| `base_revision` | `str`, commit id matching `SEED_REVISION` (`entities.py:46`) | `None` (no check) | Planner, in the plan spec, from the card's base SHA. Core never invents one. | (a) `dispatch_task`, `work.py:324`, before `route` at `:348` and before `new_execution` at `:377`; (b) spawn, `manager.py:384-387`, seed compared through `executions.py:286-289` | Format: `Task._check` (`:1090`). Ancestry: at dispatch, `LocalNode.git_is_ancestor` (`node/local.py:1386`). `dispatch_task` is tx-only (no node), so the caller reads the ancestry before the transaction and passes a flag in. At spawn, a moved seed is refused through `refuse` (`executions.py:345`). |
| `verify_commands` | `tuple` of command strings | `()` = project defaults only | Planner, in the plan spec | `worker._verify_task` (`:212`, command list at `:242`); `_retry` (`:413`, `:421`) | Plan time: a new keyword `commands` on `validate.problems` (`:178`), passed by `work.py:169` and `work.py:270` from `evidence.commands` and `evidence.project_root` (`evidence.py:51`). Run time: see below. |
| `review_gate` | `str` in `('none', 'human')` for V1.x; `None` = today's choice | `None` | Planner | `_verify_task` picks the verifier (`worker.py:245-247`); `verification.py:212` and `:227` handle `generic_human` | `Task._check` choice set (`:1090`) |

Decisions on the three fields:

- **`base_revision` is the planner's stated base.** The task is frozen per plan version (`:1050`), so a base stamped at plan time can be older than the head at dispatch. The dispatch check asks whether the stated base is still an ancestor of the mission head. A stale base is refused, never silently rebased.
- **`verify_commands` cannot narrow.** The task list must cover every project default command, test and build, of the latest COMPLETED inspection. A task cannot drop a default. The field is a pin, not an extension: it records the commands the card was verified with. Commands outside the inspection are refused at plan time. Run-time rule: at `worker.py:242`, if the stored list is not the current inspected list (a new inspection, or a command gone), the verdict is a human one (the same path as `:243-247`). Fail closed. The same check runs in `_retry` (`:413`, `:421`).
- **`review_gate: 'human'` maps to the verifier `'generic_human'`** (`entities.py:1343`, `worker.py:47` `_HUMAN`). `'independent_code'` is deferred until `reviewer.py` is read in full; this note read only `reviewer.py:93` (int36), the acceptance loop.

## 4. Invariants and events touched

| Invariant or event | Touch |
|---|---|
| Plan content frozen per version (`_FROZEN`, `:1050-1053`) | Add the three names to the tuple. |
| Plan digest (`planning/validate.py:263-274`) | Task comprehension (`:270-272`) needs a new filter for the three keys, in the same shape as the `effort` filter at `:271` (`not (k == 'effort' and v is None)`). The `edited_by` filter at `:268-269` is on the plan dict only and does not carry over. `_TASK_RUNTIME` (`:260`) resets P13 keys and is not the right place for these. Without the filter, every stored digest changes. |
| Accepted spec keys (`work.py:48`, `frozen_fields()`) | New fields enter automatically. `validate.problems` must still reject bad values. |
| Entity loading (`entities.py:218-221`) | Unknown keys raise. See section 5. |
| Single writer | No new writer. A dispatch refusal returns without a write, like the authorization refusal at `work.py:343-345`. |
| `task.created` (emitted `work.py:198-199`; `events.py:37`) | Payload is `plan_id` and `key`. Unchanged. |
| `task.state_changed` (`events.py:38`) | Unchanged. A dispatch refusal moves no task. |
| `execution.intent` (`work.py:96`; `events.py:39`) | Unchanged. Written only if dispatch passes the check. |
| `STOP_REASONS` (`entities.py:1013`) | Not extended. A spawn-time seed mismatch uses the existing `'binding'` reason, as at `executions.py:289`. |
| Verification frozen fields (`:1346-1347`) | Unchanged. The new comparison reads `base_revision` from the verification. |

## 5. Migration and compatibility

- **Storage.** `tasks.body` is a JSON blob (`0002_work.sql:23-36`). New names need no SQL migration.
- **One rule for the rollout:** ship a tolerant reader first. The release that ships the new names accepts them and drops them when they are present on read (`Task.from_dict`, `entities.py:1110`, and the base check at `:218-221`). Only a later release lets plans write them. Any build with the tolerant reader can then read rows written by later builds, so rollback is safe. Without this, an older build fails on stored rows that carry the names (`:219-221`).
- **Digests.** The filter in section 4 keeps every stored digest valid. A plan that sets a new field gets a new digest, which is correct.
- **Old events.** `task.created` carries no contract fields today. Nothing is replayed for contract content.
- **Running missions.** A task in flight keeps its frozen contract. The new fields apply only to plans created after the change.
- **Several commands on a guarded task.** `_confined_route` declines (`worker.py:289`), and the guarded path gives a human verdict (`:242-247`). Unguarded tasks never try the confined route (`:233`), so they run all commands unconfined as today.

## 6. What stays out of scope

Per ADR-0050 (`docs/architecture/decisions/ADR-0050.md`):
- §1 (lines 24-29): the assistant owns no mission, plan, task or execution state. Core stays the single writer. This note adds no state outside Core.
- §6 (lines 46-52): no assistant-side tools. Approvals stay on the existing path. `review_gate` picks a verifier and approves nothing.
- §7 (lines 53 on): no assistant memory. No memory field is added.

Also out of scope: no second router (`ResourceRouter` stays the one place that picks harness, account, model and effort); no approval path (`authorization.py` is unchanged); no mission system change; no new task states (vocabulary is PV-23); no claim locks or dependency unblock (PV-24); no A2A or MCP transport; no client card view (V2 part of PV-28).

## 7. Failure modes

| Failure | Effect | Guard |
|---|---|---|
| Planner gives a base that is not a commit id | Plan refused | `Task._check` format rule |
| Base is not an ancestor of the mission head at dispatch | Dispatch refused before `route` (`work.py:348`); no route row, no execution row | Ancestry read before the transaction; red test |
| Seed moved between dispatch and spawn | Spawn refused through `refuse` (`executions.py:345`); the execution row ends ABANDONED or ENDED_KILLED, uncharged, stop reason `binding` | `prepare_process` (`executions.py:286-289`) |
| Base is an ancestor but the mission moved on | Accepted; `Verification.base_revision` (`:1360`) records the base used; a mismatch is a check | Comparison in verification |
| `verify_commands` names a command outside the inspection | Plan refused | `problems(commands=...)` at `work.py:169` and `:270` |
| `verify_commands` no longer matches the latest inspection at run time | Human verdict, fail closed | `worker.py:242-247`, and `_retry` at `:413` and `:421` |
| `verify_commands` on a guarded mission | Commands withheld; human verdict | `worker.py:242-247` |
| `review_gate: human` on an automatic task | Mission waits for a person; not a failure | Test pins the wait |
| Digest drift for old plans | Plans look tampered | Filter in section 4 |
| Old build reads rows with the new names | Load error | Tolerant-reader rule (section 5) |
| Task edited after plan created | Refused | `_FROZEN` (`:1050-1053`) |

## 8. Test plan outline (red tests, names only)

1. `test_task_base_revision_rejects_non_commit_id`
2. `test_task_base_revision_none_keeps_legacy_dispatch`
3. `test_dispatch_refuses_base_not_ancestor_of_head_before_route`
4. `test_dispatch_accepts_base_ancestor_of_head`
5. `test_stale_dispatch_refusal_writes_no_route_or_execution_row`
6. `test_spawn_refuses_moved_seed_as_binding_and_ends_uncharged`
7. `test_verify_commands_cannot_drop_a_project_default`
8. `test_verify_commands_outside_inspection_refused_at_plan`
9. `test_verify_commands_drift_after_inspection_gives_human_verdict`
10. `test_guarded_mission_withholds_task_verify_commands`
11. `test_review_gate_human_routes_to_generic_human`
12. `test_review_gate_none_keeps_current_verifier`
13. `test_review_gate_rejects_unknown_choice`
14. `test_new_contract_fields_frozen_after_plan_created`
15. `test_plan_digest_unchanged_without_new_fields`
16. `test_plan_digest_changes_when_base_revision_set`
17. `test_tolerant_reader_drops_new_keys_in_rollout_release`
18. `test_old_task_row_loads_with_defaults`

Each test sets a temp `ARCHEUS_HOME` and `CLAUDE_CONFIG_DIR` first. Heavy runs only through `testlock.py`, after the CPU and RAM check.

## 9. Open questions for the owner

1. **Who writes `base_revision`?** Recommendation: the planner, from the card's base SHA. Core checks it and never invents one. No check when absent.
2. **Keep `verify_commands` as a pin?** Recommendation: yes. It must cover every inspected default and cannot narrow. It records what the card was verified with and fails closed on drift. If the owner sees no value in a pin, drop the field and rely on the inspection alone.
3. **Commands outside the inspection in V1.x?** Recommendation: refuse. Adding a command source widens execution and plan text is model output. Decide separately, with a security card.
4. **Which `review_gate` values in V1.x?** Recommendation: `none` and `human` (`generic_human`). `independent_code` waits for a full read of `reviewer.py`.
5. **Stale spawn refusal with the existing `'binding'` stop reason?** Recommendation: yes, so `STOP_REASONS` is unchanged.
6. **Rollout rule in section 5?** Recommendation: accept it: tolerant reader in release N, plans write the names from release N+1. Confirm the release order.
7. **Client card view?** Recommendation: a separate V2 card after the Core fields land. Nothing here authorises it.
8. **PV-23 before PV-28 field work?** Recommendation: yes, so the STALE and refusal wording matches the chosen state names. This note adds no task states.

## 10. Sources

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` row PV-28 (line 507) and PV-23 (line 502), int36 worktree: PV-28 status `ready-to-research`, depends on PV-23.
- `docs/research/2026-12-agent-coordination-research.md` sections 1, 3 (changes 4, 5, 8, 9, 11).
- `docs/research/2026-12-v2-doc-audit-r60.md` section 3: its Task and Verification line numbers come from another checkout and are not used here.
- int36 code, cited inline: `archeus/core/domain/entities.py`, `archeus/core/domain/events.py`, `archeus/core/planning/validate.py`, `archeus/core/application/work.py`, `archeus/core/application/executions.py`, `archeus/core/execution/manager.py`, `archeus/core/verification/worker.py`, `archeus/core/verification/evidence.py`, `archeus/core/verification/reviewer.py`, `archeus/core/application/verification.py`, `archeus/node/local.py`, `archeus/infra/db/migrations/0002_work.sql`.
- `docs/architecture/decisions/ADR-0050.md` §1, §6, §7.
