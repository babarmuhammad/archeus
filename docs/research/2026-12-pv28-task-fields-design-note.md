# PV-28 design note: Task fields for coordinated work

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `git_is_ancestor` at `archeus/node/local.py:1434` (was :1407); `run_confined_check` at `archeus/node/local.py:1603` (was :1570).

Checkout for every file:line in this note: branch `pv20-int36` at base `21f3494c`, read in a worktree of that commit (`pv20-fyq551`). Not the main checkout of the repo (branch `archeus-v1-rearchitecture`): its line numbers differ and are not used here. Short paths are under `archeus/core/` unless a full path is given.
Checked 2026-12-08 against c74e7cd3 (fyq1256): the claims in sections 2 to 7 still hold; the cites moved. `archeus/core/domain/entities.py:1102` (class Task, was 1040), `archeus/core/verification/worker.py:227` (_workspace_of call, was 225), `archeus/core/verification/worker.py:244` (guarded commands withheld, was 242), `archeus/core/verification/worker.py:291` (single-command rule, was 289), `archeus/core/verification/worker.py:416` (_retry evidence.commands, was 413), `archeus/core/application/work.py:345` (check_dispatch, was 341), `archeus/core/execution/manager.py:412` (prepare_process with seed_revision, was 384), `archeus/core/application/executions.py:287` (seed compared only when process_seq >= 1, was 286), `archeus/core/domain/entities.py:1288` (Execution seed check, was 1221), `archeus/node/local.py:1437` (git_is_ancestor, was 1407), `archeus/node/local.py:1606` (run_confined_check, was 1603). No claim is false; the spawn side still reads no Task base.

Status: design note only. No code, no tests run. Nothing in V2 production phases is authorised by this note. Core work (V1.x) needs its own card and red tests first.

Scope: the Core `Task` entity needs three fields that our file board carries on every card: a base revision, a verification command, and a review gate. This note fixes their types, who sets and reads them, what they touch, and how stored data stays valid. The client card view (the V2 part of PV-28) is out of scope.

## 1. Problem

The coordination research (`docs/research/2026-12-agent-coordination-research.md`, sections 1 and 3) describes what our file board does and Core `Task` cannot:

| File board does (research) | Core `Task` today (int36) |
|---|---|
| Card carries the base commit SHA; builder stops STALE if it differs (change 5). | No base on the task. `Verification.base_revision` (`entities.py:1446` (was :1360 at 5a498a8c)) is a result written after the run. Nothing is checked before dispatch. |
| Card names its own verify command (card format: `scope`, `accept`, `verify`, `review`; see the coordination card T-2249, lines 4-7, in the coordination folder, which is not in git). | No per-task command. Every task runs the latest inspected test and build commands of the project (section 2). |
| Separate review gate before merge (change 11). | `acceptance` has `check: automatic|human` (field at `entities.py:832` (was :1079 at 5a498a8c); the choices are `CRITERION_CHECKS` at `entities.py:832` (was :778 at 5a498a8c)). No way for a task to name its gate or reviewer. |
| File ownership per card; overlapping cards rejected (change 4). | Covered in part: `touches` (`entities.py:1139` (was :1072 at 5a498a8c)) and the overlap check in `engine.py:83-89` (was :80-88 at 5a498a8c). No new field needed. |
| Reports are data: check claims against diff and test output (change 8). | Covered for verification: `_run_and_record` records diff stat and test output (`worker.py:362`). |

Three gaps: no base to check before dispatch, no per-task verification command, no review gate. Research change 9 (claim locks, dependency unblock) is PV-24, not this note.

## 2. Current Task fields and the code that reads them (int36)

Task entity: `entities.py:1102` (was :1040 at 5a498a8c) (`class Task`). `_CHOICES` 1045-1046; `_REFS` 1047; `_FROZEN` 1050-1053 (the dispatch contract is fixed per plan version); fields 1054-1088; `_check` 1090-1107; `from_dict` 1110.

Relevant fields: `effort` 1070 (a P19 field, already filtered as None in the digest, see section 4), `workspace_mode` 1071, `touches` 1072, `inputs` 1074, `refs` 1075, `serves` 1077, `acceptance` 1079, `estimate` 1080, `depends_on` 1060, `action_classes` 1061.

Where the verification command comes from today:
- `evidence.py:29-46` `commands()`: the test and build commands of the latest COMPLETED `RepositoryInspection` of the project's repository. Project-level, not task-level.
- `worker.py:194` (was :210 at 5a498a8c): `_workspace_of` returns those commands for a task check.
- `worker.py:235` (was :233 at 5a498a8c): the confined route is tried only for a guarded mission (`if guarded else None`).
- `worker.py:244` (was :242 at 5a498a8c): `cmds = [] if guarded else [...]`. Guarded missions get no commands.
- `worker.py:243-247`: no automatic check, no revision, a non-code task, or no command gives a human verdict (`generic_human`) (`:243-244`).
- `worker.py:416` and `:424` (was :413 and :421 at 5a498a8c): `_retry` reads the commands again at retry time.
- `worker.py:274-289`: `_confined_route` declines when there is not exactly one command (`:289`).

Where the base comes from today:
- `worker.py:192-210` `_workspace_of`: for a task-branch execution the base is the merge-base of the result head and the mission branch (or HEAD) (`:208-209`); otherwise it is None. Nothing compares it with a planned base.
  Corrected 2026-12-10 (r74): the merge-base call is at `archeus/core/verification/worker.py:210-211`. Lines 208-209 are the mission-branch selection (`mb = mission_branch(m.id)`, `against = ...`), not the merge-base. Line 109 of this note already gives `:210-211`.
- The execution's seed is `Execution.seed_revision` (`entities.py:1264` (was :1197 at 5a498a8c), checked at `:1221-1223`). It is set when the process is prepared: `execution/manager.py:415-418` (was :384-387 at 5a498a8c) calls `executions.prepare_process` with `seed_revision=seed`. `executions.py:270-272` validates the commit id, and `:286-289` refuses a changed seed on a later process.

Plan validation: `validate.problems(tasks, *, criteria, explicit, asked)` at `planning/validate.py:178`. It takes no inspection and does no I/O. Callers: `work.py:170` (was :169 at 5a498a8c) (propose a plan), `work.py:271` (was :270 at 5a498a8c) (a second plan path), and `planner.py:259`. (`planner.py:286` calls `validate.order`, not `problems`.)

Commit id regex: `entities.py:46`, `SEED_REVISION = re.compile(r'[0-9a-f]{40}|[0-9a-f]{64}')`. Its use: `Execution._check` at `entities.py:1279-1281` (was :1221-1223 at 5a498a8c), and `executions.py:270-272` in `prepare_process`.

Verification entity: `entities.py:1419` (was :1339 at 5a498a8c; the other numbers on this line moved with it). `verifier` choices 1423, including `'generic_human'`. `_FROZEN` 1426-1427 includes `base_revision`. `independent` 1437. `base_revision` 1446. `verifier_version` 1450.

## 3. Proposed fields

All three default to `None` or `()`, so every existing plan and task keeps today's behaviour.

| Field | Type | Default | Set by | Read by | Checked where |
|---|---|---|---|---|---|
| `base_revision` | `str`, commit id matching `SEED_REVISION` (`entities.py:46`) | `None` (no check) | Planner, in the plan spec, from the card's base SHA. Core never invents one. | (a) `dispatch_task`, `work.py:328` (was :324 at 5a498a8c), before `route` at `:348` and before `new_execution` at `:377`; (b) spawn: `archeus/core/execution/manager.py` `prepare_process` at `:384-387` (seed compared through `executions.py:287-290` (was :286-289 at 5a498a8c)), then the process start `node.spawn` at `:401` | Format: `Task._check` (`:1090`). Ancestry: at dispatch, `LocalNode.git_is_ancestor` (`archeus/node/local.py:1437` (was :1407 at 5a498a8c)). `dispatch_task` is tx-only (no node), so the caller reads the ancestry before the transaction and passes a flag in. At spawn, a moved seed is refused through `refuse` (`executions.py:345`). |
| `verify_commands` | `tuple` of command strings | `()` = no pin: every project default runs, as today | Planner, in the plan spec | `worker._verify_task` (`:214`, command list at `:244`); `_retry` (`:416`, `:424`) (was :212, :242, :413, :421 at 5a498a8c) | Plan time: a new keyword `commands` on `validate.problems` (`:178`), passed by `work.py:169` and `work.py:270` from `evidence.commands` and `evidence.project_root` (`evidence.py:51`). Run time: see below. |
| `review_gate` | `str` in `('none', 'human')` for V1.x; `None` = today's choice. `'human'` maps to verifier `'generic_human'`; `'none'` keeps today's choice | `None` | Planner | `_verify_task` picks the verifier (`worker.py:246`, `_HUMAN` at `:47`); `archeus/core/application/verification.py:212` and `:227` handle `generic_human` | `Task._check` choice set (`:1090`) |

Decisions on the three fields:

- **`base_revision` is the planner's stated base.** The task is frozen per plan version (`:1050`), so a base stamped at plan time can be older than the head at dispatch. The dispatch check asks whether the stated base is still an ancestor of the mission head. A stale base is refused, never silently rebased.
- **`verify_commands` cannot narrow.** Proposed (PV28-Q2): a non-empty list must equal the latest COMPLETED inspection's test and build commands, every default and nothing else. A task cannot drop a default, and a command outside the inspection is refused at plan time. The field is a pin: it records the commands the card was verified with. Run-time rule: in `_verify_task`, the current inspected commands are read at `worker.py:225` (through `_workspace_of`, which calls `evidence.commands` at `:210`). Before the command list is built at `:242`, a non-empty stored list is compared with them. (see Open design gaps r67-1) A mismatch (a new inspection, or a command gone) gives the human verdict at `:246`. Fail closed. `_retry` makes the same comparison before it runs commands (`:413`, `:421`). An empty list is no pin and no comparison.
- **`review_gate: 'human'` maps to the verifier `'generic_human'`** (`entities.py:1423` (was :1343 at 5a498a8c), `worker.py:47` `_HUMAN`); the planner writes `'human'` and Core maps it. `'independent_code'` is deferred until `reviewer.py` is read in full; this note read only `reviewer.py:93` (int36), the acceptance loop. PV-26 read the whole file: `independent` is stored and gated by nothing (PV-26 section 2b and PV26-N1, `docs/research/2026-12-pv26-evaluator-rubric-design-note.md:167`); enforcement is the owner's call.

## 4. Invariants and events touched

| Invariant or event | Touch |
|---|---|
| Plan content frozen per version (`_FROZEN`, `:1050-1053`) | Add the three names to the tuple. |
| Plan digest (`planning/validate.py:263-274`) | The task comprehension (`:270-271`) needs a new filter for the three keys, in the same shape as the `effort` filter at `:271` (`not (k == 'effort' and v is None)`). The `edited_by` filter at `:268` is on the plan dict only, so the pattern does not carry over as it is. `_TASK_RUNTIME` (`:260`) resets P13 keys and is not the right place for these. Without the filter, every stored digest changes. |
| Accepted spec keys (`work.py:48`, `frozen_fields()`) | New fields enter automatically. `validate.problems` must still reject bad values. |
| Entity loading (`entities.py:228-231` (was :218-221 at 5a498a8c)) | Unknown keys raise. See section 5. |
| Single writer | No new writer. A dispatch refusal returns without a write, like the authorization refusal at `work.py:345-349` (was :343-345 at 5a498a8c). |
| `task.created` (emitted `work.py:198-199`; `events.py:37`) | Payload is `plan_id` and `key`. Unchanged. |
| `task.state_changed` (`events.py:38`) | Unchanged. A dispatch refusal moves no task. |
| `execution.intent` (`work.py:96`; `events.py:39`) | Unchanged. Written only if dispatch passes the check. |
| `STOP_REASONS` (`entities.py:1075` (was :1013 at 5a498a8c)) | Not extended. A spawn-time seed mismatch uses the existing `'binding'` reason, as at `executions.py:289`. |
| Verification frozen fields (`:1346-1347`) | Unchanged. The new comparison reads `base_revision` from the verification. |

## 5. Migration and compatibility

- **Storage.** `tasks.body` is a JSON blob (`0002_work.sql:23-36`). New names need no SQL migration.
- **One rule for the rollout:** ship a tolerant reader first. The release that ships the new names accepts them and drops them when they are present on read (`Task.from_dict`, `entities.py:1177` (was :1110 at 5a498a8c), and the base check at `:218-221`). Only a later release lets plans write them. Any build with the tolerant reader can then read rows written by later builds, so rollback is safe. (see Open design gaps r67-4) Without this, an older build fails on stored rows that carry the names (`:219-221`).
- **Digests.** The filter in section 4 keeps every stored digest valid. A plan that sets a new field gets a new digest, which is correct.
- **Old events.** `task.created` carries no contract fields today. Nothing is replayed for contract content.
- **Running missions.** A task in flight keeps its frozen contract. The new fields apply only to plans created after the change.
- **Guarded missions: the fallback.** The confined route is tried only on a guarded mission (`worker.py:235` (was :233 at 5a498a8c)). It declines when the check does not give exactly one command (`_confined_route`, `:289`). Then the commands are withheld (`:242`) and a human verdict is given (`:246`). So the fallback is a human verdict on guarded missions only. Unguarded tasks never try the confined route and run every default command unconfined, as today. UNVERIFIED: whether `Isolation.run_confined` (called through `node.run_confined_check`, `archeus/node/local.py:1606` (was :1570 at 5a498a8c), call at `:1604`) uses the MXC path today. ADR-0054 (`docs/architecture/decisions/ADR-0054.md:21-29`) replaces the MXC boundary with a native AppContainer and owns the boundary; the guarded rule lives in Core and does not depend on it.

## 6. What stays out of scope

Per `docs/architecture/decisions/ADR-0050.md`, Decision items:
- Item 1 (lines 24-29, "Shape"): the assistant owns no mission, plan, task or execution state. Core stays the single writer. This note adds no state outside Core.
- Item 6 (lines 46-52, "No assistant-side tools"): approvals stay on the existing path. `review_gate` picks a verifier and approves nothing.
- Item 7 (from line 53, "No assistant memory"): no memory field is added.

Also out of scope: no second router (`ResourceRouter` stays the one place that picks harness, account, model and effort); no approval path (`authorization.py` is unchanged); no mission system change; no new task states (vocabulary is PV-23); no claim locks or dependency unblock (PV-24); no A2A or MCP transport; no client card view (V2 part of PV-28).

## 7. Failure modes

Effect and Guard describe current code, except rows whose guard is a parameter, check or comparison not in code yet (`problems(commands=...)`, the ancestry read, the verify-command comparison, the tolerant reader); those are proposed (§3, §5).

| Failure | Effect | Guard |
|---|---|---|
| Planner gives a base that is not a commit id | Plan refused | `Task._check` format rule |
| Base is not an ancestor of the mission head at dispatch | Not refused today. `dispatch_task` (`work.py:328` (was :324 at 5a498a8c)) checks only the policy (`work.py:345-349` (was :341-345 at 5a498a8c)), then calls `router.route` (`work.py:352` (was :348 at 5a498a8c)) and `new_execution` (`work.py:381` (was :377 at 5a498a8c), which inserts the Execution at `:95` and writes `execution.intent` at `:96`). No code reads ancestry at dispatch. `git_is_ancestor` is called in core only at `worker.py:487` (was :484 at 5a498a8c) (merge before a restart, not a base check); `archeus/node/local.py:1313` (was :1303 at 5a498a8c) calls it too. Proposed (§3): ancestry read before the transaction, refusal before `route`, no route or execution row | Proposed, not in code: red tests 3 and 5 (§8) |
| Seed moved between dispatch and first spawn | Not caught. `prepare_process` compares the seed only when `process_seq >= 1` (`executions.py:287-290` (was :286-289 at 5a498a8c)), and the first isolated spawn resolves the current mission branch as its base (`manager.py:624` (was :582 at 5a498a8c), from `_seeded` at `manager.py:624` (was :566 at 5a498a8c)), so the seed is the branch head at spawn. A seed moved before a second or later process is refused through `refuse` (`executions.py:345`), uncharged, stop reason `binding` | Second and later process only (`executions.py:286-289`); first spawn has no check. Owner question 9 in section 9 |
| Base is an ancestor but the mission moved on | Accepted. `Verification.base_revision` (`:1360`) is written from the base of `_workspace_of` (`worker.py:194-212`, merge-base at `:210-211`) [corrected 2026-12-10: the source is `_workspace_of`, not `worker.py:243-247`; that block only passes the base into the human verdict at `:249`]. No code compares it with the mission head | Proposed only; owner question 10 |
| `verify_commands` names a command outside the inspection | Plan refused | `problems(commands=...)` at `work.py:170` and `:271` (was :169 and :270 at 5a498a8c) |
| `verify_commands` no longer matches the latest inspection at run time | Human verdict, fail closed | `worker.py:404` (was :225 at 5a498a8c) (read), `:246` (verdict); `_retry` at `:416` and `:424` (was :413 and :421 at 5a498a8c) |
| `verify_commands` on a guarded mission | Commands withheld; human verdict | `worker.py:242-247` [STALE at b07c4011: archeus/core/verification/worker.py:243-247 is the A6 guarded-command block (cmds = [] if guarded, :244); no verify_commands in the file] |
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
2. **Keep `verify_commands` as a pin?** Recommendation: yes. A non-empty list equals the inspected defaults and cannot narrow. It records what the card was verified with and fails closed on drift.
3. **Commands outside the inspection in V1.x?** Recommendation: refuse. Adding a command source widens execution and plan text is model output. Decide separately, with a security card.
4. **Which `review_gate` values in V1.x?** Decided (owner Q295, 2026-12-12):  `none` and `human` (`generic_human`). `independent_code` waits for a full read of `reviewer.py`.
5. **Stale spawn refusal with the existing `'binding'` stop reason?** Recommendation: yes, so `STOP_REASONS` is unchanged.
6. **Rollout rule in section 5?** Recommendation: accept it: tolerant reader in release N, plans write the names from release N+1.
7. **Client card view?** Decided (owner Q295, 2026-12-12):  a separate V2 card after the Core fields land. Nothing here authorises it.
8. **PV-23 before PV-28 field work?** Recommendation: yes, so the STALE and refusal wording matches the chosen state names. This note adds no task states.
9. **Seed check at first spawn.** Decided (owner Q308, 2026-12-12): dispatch-only, no extra check at first spawn. The §7 row "Seed moved between dispatch and first spawn" is not guarded: the first spawn has no earlier seed to compare (`executions.py:287-290` (was :286-289 at 5a498a8c) runs only when `process_seq >= 1`), and the base is the mission branch at spawn (`manager.py:624` (was :582 at 5a498a8c)). Recommendation: state dispatch-only semantics. The guarantee covers a resumed process only, and a base moved between dispatch and first spawn is accepted as the seed. Adding first-spawn validation needs a dispatch-time base stored on the Execution row; `seed_base` (`executions.py:323-342`) reads only earlier attempts, so that field does not exist today.
10. **Does a base that is an ancestor of the mission head but differs from it fail verification?** Recommendation: no. Record the base in `Verification.base_revision` and accept the mission's move (§7, row "Base is an ancestor but the mission moved on"); a mismatch is shown, not a failure.

## 10. Sources

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` row PV-28 (line 507) and PV-23 (line 502), at `21f3494c`: PV-28 status `ready-to-research`, depends on PV-23.
- `docs/research/2026-12-agent-coordination-research.md` sections 1, 3 (changes 4, 5, 8, 9, 11).
- `docs/research/2026-12-v2-doc-audit-r60.md` section 3: its Task and Verification line numbers come from another checkout and are not used here.
- Code at `21f3494c` (branch `pv20-int36`), cited inline: `archeus/core/domain/entities.py`, `archeus/core/domain/events.py`, `archeus/core/planning/validate.py`, `archeus/core/application/work.py`, `archeus/core/application/executions.py`, `archeus/core/execution/manager.py`, `archeus/core/verification/worker.py`, `archeus/core/verification/evidence.py`, `archeus/core/verification/reviewer.py`, `archeus/core/application/verification.py`, `archeus/node/local.py`, `archeus/infra/db/migrations/0002_work.sql`.
- `docs/architecture/decisions/ADR-0050.md`, Decision items 1, 6 and 7 (section 6 above).

## Open design gaps (Codex r67, 2026-12-10)

Proposals for the owner, not decided. Source: Codex design-v2-r67 review (`.collab/reviews/CODEX-REVIEW-design-v2-r67-claim-board.md`), triage `.collab/runs/triage-codex-design-v2-r67.md`. Cites checked at base `5d0bbdc1`. Cite correction, not edited in place: the command list is built at `archeus/core/verification/worker.py:244` (`cmds = [] if guarded else ...`); `:242` is the confined route's return, so the sentence in section 3 that cites `:242` for the command list is off by two lines.

1. **Gap r67-1 (P1): the verify-command pin check is placed after the confined route returns.** Section 3 puts the `verify_commands` comparison before the command list is built, but a guarded mission tries the confined route first (`archeus/core/verification/worker.py:235`) and returns there (`:241-242`), before `:244` builds the list and before the human verdict at `:246`. The confined retry (`_retry_confined`, reached at `:407`) also runs before any comparison. So a guarded task with one runnable inspected command skips the pin check and the human gate.
   PROPOSED: enforce both `base_revision` and `verify_commands` before the confined/unconfined split in `_verify_task`, and again in the confined retry path (`:407`), so every route is covered.
2. **Gap r67-3 (P2): a stale-base refusal stops the whole tick at the first READY task.** `Engine._execute` returns after the first admitted READY task (`archeus/core/engine.py:275`, return at `:276`). A refused dispatch comes back through `_start` (`:319`, `if out['execution_id'] is None`) and the tick still ends there. A READY task with a permanently stale base is tried again on every tick and blocks later independent READY tasks. Section 7 says only that the dispatch refuses.
   PROPOSED: make the dispatch return an explicit stale outcome, keep scanning the other READY tasks in the same tick, and show the refusal in the task/Attention read model (today there is no task kind, `archeus/core/application/attention.py:19`).
3. **Gap r67-4 (P2): rollback by dropping the new fields breaks the plan digest.** Section 5 says the tolerant reader drops the new names on read, so rollback is safe. Section 4 keeps the three fields in the digest when they are set. A plan that sets one hashes it (`archeus/core/planning/validate.py:270-272`). A rollback build drops the field, so its digest no longer matches the stored one, and `authorization.check_dispatch` refuses with `digest_mismatch` and blocks the mission (`archeus/core/application/authorization.py:585-590`).
   PROPOSED: in the compatibility release keep the new fields and their canonical hashing, or forbid rollback for plans that set them. Dropping the fields cannot give the section 5 guarantee.
   Narrowed 2026-12-10 (Codex r74-1): the recommendation carried by Q128 and index row R67-4 is the first option only: keep the new fields and their canonical hashing in the compatibility release; a rollback ban is not proposed.
