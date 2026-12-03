# PV-28 design note: Task fields for coordinated work

Status: design note only. No code, no tests run, no commit. Nothing in V2 production phases is authorised by this note. Field work for the Core part (V1.x) needs its own card and red tests first.

Scope: the Core `Task` entity needs three fields that our file board carries on every card: a base revision, a verification command, and a review gate. This note fixes their types, who sets and reads them, what they touch, and how stored data stays valid. The client card view (the V2 part of PV-28) is out of scope here.

Line numbers are for `D:\Archeus` at the current HEAD of branch `archeus-v1-rearchitecture`. The brief named `entities.py:1050-1072` for the Task entity; at this HEAD those lines hold `Execution` and `Session`. `Task` is at lines 889-955. The V2 audit (`docs/research/2026-12-v2-doc-audit-r60.md`, section 3) gives Task at 1050-1072 and Verification at line 1360. Those numbers came from another checkout (`9fcd9906`, int35) and do not match this HEAD. Verification is at lines 1163-1199 here. The audit numbers should not be used without re-checking.

## 1. Problem

The coordination research (`docs/research/2026-12-agent-coordination-research.md`) describes what our file board does and what hurts when it does not:

| What the file board does (research section 1 and 3) | What Core `Task` can express today |
|---|---|
| Each card carries the base commit SHA. The builder runs `git rev-parse HEAD` and stops with STALE if it differs (change 5). | No base revision on the task. `Verification.base_revision` exists (line 1184) but is a result, written after a run. Nothing is checked before dispatch. |
| Each card names its own verification command (the card format has `verify:`, see `.collab/QWEN-CARD-T-2249.md` lines 4-7). | No per-task command. Every task runs the project's latest inspected test and build commands (section 2). |
| A review gate: a separate evaluator step with a fixed rubric before merge (change 11). | `Task.acceptance` has `check: automatic|human` (line 926), and `Verification.verifier` has a fixed set (line 1166). A task cannot say which reviewer or gate it needs. |
| File ownership per card, overlapping cards rejected before spawn (change 4). | Partly covered: `touches` (line 920) and the overlap check in `engine.py:80-86`. The check is applied, not stated as a card rule. No change needed. |
| Reports are data: check claims against the diff and the test output (change 8). | Covered for verification: `_run_and_record` records the diff stat and test output as checks (`worker.py:285-296`). |

So three gaps: no base to check against before dispatch, no per-task verification command, and no review gate. Research change 9 (claim locks, dependency unblock) is PV-24 and is not part of this note.

## 2. Current Task fields (cited)

| Field | Line | Role |
|---|---|---|
| `class Task(Entity)` | 889 | Entity; `_STATE = ('state', 'task')` line 891 |
| `_FROZEN` | 899-902 | The dispatch contract is fixed per plan version |
| `objective`, `expected_output`, `boundaries` | 914-916 | Four-part contract with `action_classes` (910) |
| `touches` | 920 | File globs; overlap check in `engine.py:80-86` |
| `acceptance` | 927 | `{text, check}` criteria; validated at 949-953 |
| `depends_on` | 909 | Validated for self-dependency only (942-943) |
| `workspace_mode` | 919 | `in_place` or worktree; read in `engine.py:83` |
| `estimate` | 928 | 1-5 |
| `_check` | 938-955 | Validates action classes, capabilities, estimate, acceptance, refs |

Where the verification command comes from today:

- `archeus/core/verification/evidence.py:25-42` `commands()`: returns the test and build commands of the latest COMPLETED `RepositoryInspection` of the project's repository. Project-level, not task-level.
- `worker.py:219`: a guarded mission gets no commands (`cmds = [] if guarded else ...`).
- `worker.py:250-255`: the confined route runs only when there is exactly one command; otherwise it returns None.
- `worker.py:325`: retries read the same project commands again.

Where the base comes from today: `worker.py:179-194` `_workspace_of` computes the base as the merge-base of the result head and the mission branch (or HEAD). The execution's seed is `Execution.seed_revision` (line 1028), fixed for the execution (`executions.py:127-132`: a changed seed is refused). Nothing compares the seed with what the plan intended.

Plan and digest: `validate.py:229-239` hashes every task field except `_TASK_SKIP` (line 222). `_TASK_RUNTIME` (line 226) resets P13 fields to defaults so old digests stay valid. `_PLAN_SKIP`/`edited_by` (line 233-234) is the same trick for a late field.

Storage: `tasks.body` is a JSON blob (`0002_work.sql:23-36`). New fields are not SQL columns.

## 3. Proposed fields

All three default to `None` or `()`, so every existing plan and task keeps today's behaviour.

| Field | Type | Default | Set by | Read by | Checked where |
|---|---|---|---|---|---|
| `base_revision` | `str` (40-hex commit id, same rule as `SEED_REVISION`, entities 1045-1047) | `None` | Planner writes it in the plan spec (the card's base SHA). Core never fills it in silently. | Dispatch (before the seed is built, `executions.py` around 127 and `manager.py:634-673`); the stale check; `Verification` comparison after the run | `Task._check` (format); dispatch (is `base_revision` an ancestor of, or equal to, the current mission head) |
| `verify_commands` | `tuple` of command strings; each must be one of the latest inspection's test or build commands (allowlist, `evidence.commands`) | `()` = project default | Planner, in the plan spec | `worker._verify_task` (219), `_retry` (325), confined route (250-255) | `Task._check` cannot see the inspection, so the allowlist check runs in plan validation (`planning/validate.py`, `problems()` at line 156) |
| `review_gate` | `str` in `('none', 'human')` for V1.x; `'independent_code'` only after `reviewer.py` is read in full | `None` = today's verifier choice | Planner | `worker._verify_task` chooses the verifier and `Verification.independent` (entities 1175) | `Task._check` (choice set) |

Notes on the choices:

- `base_revision` is the planner's stated base, not a Core-observed one. The task is frozen per plan version (899-902), so a base stamped at plan time can be older than the integration head at dispatch. The dispatch check is what makes it useful: it asks whether the stated base is still an ancestor of the head. A stale base is refused, not silently rebased.
- `verify_commands` is an allowlist subset, not free text. Plan text comes from a model. Accepting arbitrary argv from a plan would widen the execution surface. The allowlist keeps the command the user already inspected.
- `review_gate` maps onto the existing verifier kinds. It does not add an approval path (see section 6).

## 4. Invariants and events touched

| Invariant or event | Touch |
|---|---|
| Plan content is frozen per version (`_FROZEN`, 899-902) | Add the three new names to `_FROZEN`. A change after `plan.created` is refused, as for the other contract fields. |
| Plan digest (`validate.digest`, 229-239) | A new key changes the hash of every new plan. Exclude a new key from the body when it is `None` or `()`, the same way `edited_by` is handled (233-234). Old digests then stay valid. A test pins this. |
| Contract fields come from `Task.frozen_fields()` (`work.py:48`) | New fields enter the accepted spec keys automatically. `validate.problems` must still reject unknown keys and bad values. |
| Single writer (every Task write is one `tx.insert`/update, `work.py:176-199`) | No new writer. Dispatch refusal is a refusal, not a write. |
| `task.created` (`work.py:198`, `events.py:36`) | Payload is `plan_id` and `key`. No payload change needed. |
| `task.state_changed` (`events.py:37`) | Unchanged. A stale refusal does not move the task, so no state event. |
| `STOP_REASONS` (entities 870-879) | Not extended. A stale base is a refusal before any execution row exists, so no stop reason is written. |
| Verification frozen fields (1170-1171, incl. `base_revision`, `verifier_version`) | Unchanged. A new comparison reads them; nothing writes them differently. |

## 5. Migration and compatibility

- **Stored data:** `tasks.body` is JSON. Additive fields with defaults need no SQL migration. Old rows load with the defaults. Open point: `entities.py:147` raises on unknown field names. Old rows do not have the new names, so they are safe. Rows written by the new build read by an older build would fail on the new names. Roll-forward only once a row has a new field. The owner should accept that or ship the reader first.
- **Digests:** the `None`/`()` exclusion keeps every stored digest valid. A plan that sets a new field gets a new digest, which is correct.
- **Old events:** `task.created` payloads carry no contract fields today. They are not replayed for contract content. No event change.
- **Running missions:** a task in flight keeps its frozen contract. The new fields apply only to plans created after the change.
- **Confined route:** today it needs exactly one command (`worker.py:255`). A task with several `verify_commands` falls back to the existing path. That is a known limit, not a regression.

## 6. What stays out of scope (ADR-0050)

Per the brief and ADR-0050 as cited there, this note adds none of the following:

- no second router: `ResourceRouter` stays the one place that picks harness, account, model and effort;
- no memory: no new store, no context package field;
- no approval path: `review_gate` picks a verifier, it does not approve anything; the authorization path in `authorization.py` is unchanged;
- no mission system: missions, plans and their states are unchanged; no new task states (the vocabulary question is PV-23);
- no claim locks or dependency unblock (PV-24);
- no A2A transport and no MCP as a card channel;
- no client card view (V2 part of PV-28).

## 7. Failure modes

| Failure | Effect | Guard |
|---|---|---|
| Planner gives a base that is not a commit id | Plan refused | `Task._check` format rule |
| Base is not an ancestor of the mission head at dispatch | Dispatch refused, no execution row | Dispatch ancestor check; red test |
| Base is an ancestor but the mission moved on | Accepted, verification compares bases | `Verification.base_revision` vs task base; mismatch recorded as a check |
| `verify_commands` names a command not in the inspection | Plan refused | Plan-time allowlist |
| `verify_commands` set on a guarded mission | Commands withheld (`worker.py:219`); human verdict | Existing guard; test pins it |
| Several `verify_commands` on a confined task | Confined route declines (`worker.py:255`) | Existing fallback |
| `review_gate: human` on an automatic task | Mission waits for a person; not a failure | Documented; test pins the wait |
| Digest drift for old plans | Plans appear tampered | `None` exclusion; test |
| Old build reads a row with new fields | Load error | Roll-forward rule (section 5) |
| Task edited after plan created | Refused | `_FROZEN` |

## 8. Test plan outline (red tests, names only)

1. `test_task_base_revision_rejects_non_commit_id`
2. `test_task_base_revision_none_keeps_legacy_dispatch`
3. `test_dispatch_refuses_base_revision_not_ancestor_of_head`
4. `test_dispatch_accepts_base_revision_ancestor_of_head`
5. `test_stale_refusal_creates_no_execution_row`
6. `test_verify_commands_must_be_inspected_commands`
7. `test_task_verify_commands_replace_project_defaults_for_that_task`
8. `test_empty_verify_commands_keep_project_defaults`
9. `test_guarded_mission_withholds_task_verify_commands`
10. `test_review_gate_human_routes_to_human_verifier`
11. `test_review_gate_none_keeps_current_verifier`
12. `test_review_gate_rejects_unknown_choice`
13. `test_new_contract_fields_frozen_after_plan_created`
14. `test_plan_digest_unchanged_for_plans_without_new_fields`
15. `test_plan_digest_changes_when_base_revision_set`
16. `test_old_task_row_loads_with_defaults`
17. `test_verification_base_mismatch_recorded_as_check`

Each test sets a temp `ARCHEUS_HOME` and `CLAUDE_CONFIG_DIR` first. Heavy runs only through `testlock.py`, after the CPU and RAM check.

## 9. Open questions for the owner

1. **Who writes `base_revision`?** Recommendation: the planner, from the card's base SHA; Core checks it and never invents one. When omitted, no check (legacy).
2. **Should `verify_commands` be an allowlist subset or free argv?** Recommendation: allowlist subset of the latest inspection. Free argv widens the execution surface and the plan text is model output.
3. **Which `review_gate` values in V1.x?** Recommendation: `none` and `human` only. Add `independent_code` after `reviewer.py` is read in full and its contract is pinned.
4. **Refusal or stop reason for a stale base?** Recommendation: refusal at dispatch with no execution row, so no new `STOP_REASONS` value.
5. **Digest rule for new keys?** Recommendation: exclude `None` and `()` values from the digest body, as `edited_by` already does (`validate.py:233-234`).
6. **Roll-forward rule for old builds?** Recommendation: accept it and note it in the release notes; ship the reader before any plan writes the new fields if a downgrade path matters.
7. **Is the client card view a V2 item?** Recommendation: yes, a separate card after the Core fields land. Nothing in this note authorises it.
8. **Does PV-23 land first?** Recommendation: yes for vocabulary, since STALE and the refusal wording should match the chosen state names. This note adds no task states.

## 10. Sources

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` row PV-28 (worktree `D:\archeus-worktrees\archeus-int36`, branch `pv20-int36`, read only): PV-28 is "V1.x (field gaps) / V2 (client view)", depends on PV-23, parked "ready-to-research".
- `docs/research/2026-12-agent-coordination-research.md` sections 1, 3 (changes 4, 5, 7, 8, 9, 11), 4.
- `docs/research/2026-12-v2-doc-audit-r60.md` section 3 (T-2385 F-1 and F-2 are the same finding as this note; the line numbers there are from another checkout).
- `archeus/core/domain/entities.py` (lines cited inline).
- `archeus/core/verification/evidence.py`, `worker.py`, `archeus/core/planning/validate.py`, `archeus/core/application/work.py`, `archeus/core/engine.py`, `archeus/core/domain/events.py`, `archeus/infra/db/migrations/0002_work.sql`.
