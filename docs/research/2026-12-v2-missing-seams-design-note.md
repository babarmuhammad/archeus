# V2 missing and wrong seams: design note

Re-anchored 2026-12-08 (fyq1174), on base `51da536e`. Old text kept below. Each GONE cite was opened on that base and its identifier grepped (`git log -S` / `-G` for removals). Lines marked MOVED, CHANGED or REMOVED give the new anchor; a cite whose identifier was not in the file is a tool match error and is not listed here:
- MOVED: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:507` is now the PV-24 row. The PV-28 row that says each card shows "the base revision it was cut from" is at `:511`.
- CHANGED: `archeus/core/domain/entities.py:1343` is now the `Task.handoff_request` field, not a verifier choice. [STALE at cc0e1c11, 2026-12-11 (fyq1436): `archeus/core/domain/entities.py:1343` is `Session.handoff_request` (class `Session`, lines 1305-1374), at cc0e1c11 and at 51da536e; `Task` (lines 1102-1187) has no such field.] `entities.py` holds no verifier list at this base. [STALE at cc0e1c11, 2026-12-11 (fyq1436): `archeus/core/domain/entities.py:1422-1423` holds the verifier list (`Verification._CHOICES`: code, research, document, presentation, automation, generic_human); the same two lines are there at 51da536e (`git show 51da536e:archeus/core/domain/entities.py`).] The verifier is `_HUMAN = 'generic_human'` at `archeus/core/verification/worker.py:47` (used at `:246`), and `_verify_task` is at `worker.py:212`. The claim "no such field on `Task`" still holds: `issued_base_revision` is not in `archeus/`.

Citation check 2026-12-07 (fyq1126): GONE: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:507` (`seed_revision` not in the file; no removing commit).

Status: proposal only. No code, test or existing document changed. No owner decision is made here.
Base: commit `560f1677` (branch `pv20-fyq567`). Every code cite was opened at this base.
Covers: the 3 MISSING seams (S14, S15, S16) and the 2 WRONG seams (S20, S21) from
`docs/research/2026-12-v2-seam-audit.md`.

## 0. Source and check notes

- **Section 13 is not in this base.** `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` ends at section 12 (686 lines). The V2 rows quoted below come from commit `77c84b83`, read with `git show 77c84b83:docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`. Line numbers "V2 row L" mean that commit's line L.
- **The audit was read at `7ede114c`.** Its cites drift at this base. The cites below are the ones opened here.
- **The owner ruling of 2026-12-02** is cited in `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11` and `docs/research/2026-12-v2-owner-decisions-index.md:14,127,152`. The primary file (`.collab/runs/owner-answers-r52.md`) is not tracked in this base and was not opened.
- **Missing source notes.** The section 13 rows cite `2026-12-pv28-mission-cards-design-note.md`, which is not in this base. The base has `docs/research/2026-12-pv28-task-fields-design-note.md`, which covers S14 and S16 and is cited below.
- **Scope check.** Grep for `verify_command`, `review_gate`, `claimed_by`, `claimed_at`, `issued_base` in `archeus/**/*.py` returns zero hits.

## 1. S14: Task has no issued base revision (MISSING)

1. **What V2 needs.** V2 row L764 (`77c84b83`): "Add `Task.issued_base_revision`, written once at card issue and kept outside `_FROZEN`. Run the STALE compare in `dispatch_task` before `seed_revision` is written." Gated phases: PV-28 (V1.x part), PV-24. The PV-28 backlog row (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:507`) says each card shows "the base revision it was cut from".
2. **What V1 does today.**
   - `Task` is `archeus/core/domain/entities.py:1040-1120`. It has no base field. `_FROZEN` is at `:1050`.
   - The only base fields are on `Verification`: `base_revision` at `:1360`, a result written after the run.
   - `Execution.seed_revision` is at `:1197`, validated as a commit id at `:1221-1223`.
   - The seed compare is `archeus/core/application/executions.py:286-291`. It applies only when `process_seq >= 1`, not at issue.
   - `dispatch_task` is `archeus/core/application/work.py:324-378`. It runs the authorization check and then the router. It has no STALE compare.
3. **Smallest V1-side change.** One optional field on `Task`: `base_revision` (commit id or `None`), validated with the same pattern as `Execution.seed_revision`. The planner writes it in the plan spec. `dispatch_task` compares it with the current head before routing. When it is `None`, there is no check. The field joins the plan digest. Size: **M** (plan spec, digest, one tolerant-reader release).
   - Name: the V2 row says `issued_base_revision`; the PV-28 note (`docs/research/2026-12-pv28-task-fields-design-note.md`, section 3) says `base_revision`. This note uses `base_revision`, to match `Verification.base_revision`.
4. **ADR constraints.**
   - ADR-0050 Decision 1 (shape): the compare goes inside `dispatch_task`, before `router.route`. The router stays the one route picker.
   - ADR-0050 Decision 6 (no assistant-side tools): V2 may read or set the base only through Core.
   - ADR-0049, ADR-0051 and ADR-0052 do not constrain this field.
5. **Must not change.** `dispatch_task` stays the only dispatch path. `ResourceRouter` stays the one place that picks harness, account, model and effort. `authorization.py` stays the only approval check. `Verification.base_revision` stays the post-run record.
6. **Test sketch (names only; proposed, none exist).** `test_task_base_revision_rejects_non_commit_id`, `test_task_base_revision_none_keeps_legacy_dispatch`, `test_dispatch_refuses_stale_base_before_router`, `test_plan_digest_changes_when_base_revision_set`, `test_tolerant_reader_drops_new_keys_in_rollout_release`. The first five names are from the PV-28 note section 8.

## 2. S15: Task has no claim and no lease (MISSING)

1. **What V2 needs.** V2 row L765: "Add `claimed_by`, `claimed_at` and a lease, written only by the writer thread, with the claim in the same transaction as the state change." Gated: PV-24 (V2 external lane). PV-24 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:503`) is a V1.x claim-by-lock board that depends on PV-23. The PV-28 note (line 21) says the claim work is PV-24, not its own.
2. **What V1 does today.** `Task` (`entities.py:1040-1120`) has no claim or lease field. The only claim-like field is `Session.launch_claimed_seq` at `entities.py:1282`, which records a launch request. Grep for `claimed_by|claimed_at|lease` in `archeus/**/*.py` finds nothing on tasks.
3. **Smallest V1-side change.** Three optional fields on `Task`: `claimed_by` (string or `None`), `claimed_at` (time or `None`) and `lease_until` (time or `None`). Core writes them in the same transaction as the `READY -> ROUTING` change in `dispatch_task`. No client writes them. Size: **M**. Note: the lease length is not decided (see the table).
4. **ADR constraints.** ADR-0050 Decision 1 (claims belong to Core missions, not a second loop) and Decision 6 (no assistant-side tools). No ADR among 0049 to 0053 covers claims. I did not search the whole ADR set.
5. **Must not change.** No second dispatch path. No client-side lock. The task state machine (`archeus/core/domain/states.py:133-160`) stays the source of state. Only the writer thread writes claim fields.
6. **Test sketch (names only; proposed).** `test_task_claim_written_in_dispatch_transaction`, `test_claim_fields_only_writable_by_core`, `test_expired_lease_returns_task_to_ready`, `test_claim_is_exclusive_under_two_writers`, `test_old_task_rows_read_claim_fields_as_none`.

## 3. S16: Task has no verify_command or review_gate (MISSING)

1. **What V2 needs.** V2 row L766: "Add the two fields with defaults (`None`, `none`) and a migration test that old plans keep their digest." Gated: PV-28 (V1.x part). The PV-28 backlog row (`ARCHEUS_V2_ASSISTANT_LAYER.md:507`) says each card shows "the verification command, and the review gate".
2. **What V1 does today.** No such field on `Task`. The verifier is chosen in `archeus/core/verification/worker.py`: `_HUMAN = 'generic_human'` at `:47`, and `_verify_task` at `:212`. The verifier choices are at `archeus/core/domain/entities.py:1343`.
3. **Smallest V1-side change.** Two plan-spec fields on `Task`: `verify_commands` (tuple, default `()` meaning no pin) and `review_gate` (`'none'` or `'human'`, default `None` meaning today's choice). A non-empty `verify_commands` must equal the latest inspection's commands and cannot narrow them. `'human'` maps to `generic_human`. Size: **M**.
   - Name: the V2 row says singular `verify_command`; the PV-28 note says the list `verify_commands`. This note uses the list, per the PV-28 note.
4. **ADR constraints.** ADR-0050 Decision 1 and Decision 6. The PV-28 note (line 92) says `review_gate` picks a verifier and approves nothing. No other ADR among 0049 to 0053 applies.
5. **Must not change.** `authorization.py` stays the approval path. The verification worker stays the one runner of checks. No assistant-side command. Inspected default commands cannot be dropped.
6. **Test sketch (names only; proposed).** `test_verify_commands_cannot_drop_a_project_default`, `test_verify_commands_outside_inspection_refused_at_plan`, `test_review_gate_rejects_unknown_choice`, `test_review_gate_none_keeps_current_verifier`, `test_review_gate_human_routes_to_generic_human`. Names from the PV-28 note section 8.

## 4. S20: no named-pipe broker in isolation code (WRONG in the audit)

1. **What V2 needs.** V2 row L770: "Accept the named-pipe broker as the only provider transport ... The pipe is not in the code, so PV-20 builds it." Gated: V2-A4, V2-A5 through PV-20. PV-20 (`ARCHEUS_V2_ASSISTANT_LAYER.md:499`) is "required before V2-A4 and V2-A5".
2. **What V1 does today.**
   - `archeus/node/isolation.py:40` (`CAPABILITIES = ()`) and `:56` (`PRODUCTION_DISPATCH_ENABLED = False`). No pipe API in `archeus/**/*.py`.
   - `archeus/node/broker.py:4` draws the path as "execution-local HTTP bridge -> named pipe -> this broker". The transport is injected (`:13-16`).
   - `archeus/node/broker.py:292-305` (`NativeTransport`): every operation refuses. `create` raises `BrokerUnavailable` at `:297`.
   - `archeus/node/broker_listener.py:1-3` describes one loopback listener per grant "in place of the named pipe". Its tests are behind fakes (design doc, `docs/architecture/pv20-execution-isolation-design.md`, row B10).
   - `docs/architecture/decisions/ADR-0053.md` has no pipe text.
   - Ruling: the 2026-12-02 owner ruling is "native AppContainer with a named-pipe broker (no admin step, no loopback exemption)" (amendment proposal, line 11). The owner index (`docs/research/2026-12-v2-owner-decisions-index.md:127`, conflict C1) says the seam audit's loopback recommendation conflicts with this ruling.
   - Verdict: the audit's WRONG holds for the documents. Its replacement text ("the named-pipe design was replaced by the loopback listener") contradicts the ruling. Do not apply that replacement until the owner confirms.
3. **Smallest V1-side change.** Implement `NativeTransport` (create, launch bridge, cancel, close) for a named pipe with a security descriptor that admits only the execution principal. Add a `transport` value (`pipe` or `loopback`) to the grant binding. Size: **L** (native work; needs the N3 native run, which cannot happen in docs).
4. **ADR constraints.** ADR-0053 Decision 1 (mechanism, `:60`) and Decision 2 (effect boundary, `:107`). R3 (`:159-170`): the broker "must never become an R1 path" and never accepts the local token. ADR-0051 Decision 1 (no Archeus OS sandbox). The ruling changes ADR-0053's network text (`:101`, MXC proxy), so ADR-0053 needs an amendment first.
5. **Must not change.** The broker stays the only provider access. No provider credential reaches the execution. No TCP fallback (`broker.py:14-16`). Token, principal, live-generation, route and limit checks stay (`broker.py:6-11`). The broker does not become a second router.
6. **Test sketch (names only; proposed).** `test_pipe_transport_refuses_tcp_fallback`, `test_pipe_descriptor_admits_only_execution_principal`, `test_pipe_grant_closed_on_cancel`, `test_pipe_client_principal_checked_each_request`, plus a native-only `test_native_pipe_run_gated_by_n3`.

## 5. S21: Claude CLI takes a URL, not a pipe (WRONG in the audit)

1. **What V2 needs.** V2 row L771: "Run probe P6: one request from the CLI through the pipe broker to a stub provider, with no credential and no loopback listener. If it fails, R3-A needs its own owner decision." Gated: V2-A4, V2-A5.
2. **What V1 does today.**
   - `archeus/harnesses/base.py:142` sets `ANTHROPIC_BASE_URL` to `http://127.0.0.1:<port>`, plus a broker token. The CLI reads a URL, not a pipe.
   - R3 is `docs/architecture/decisions/ADR-0053.md:159-170`. The target is R3-B (Core-brokered). It is conditional on the production CLI working through the broker (`:163-166`). If it cannot, R3-A needs "a separate, explicit owner security decision" (`:165-166`). Line 167 says isolated executions do not run until one is viable.
   - The audit's cite `ADR-0053.md:120-126` is R4b (confined verification), which starts at `:119`.
   - `ADR-0053.md:439` says "R3 remains conditional". `docs/architecture/pv20-execution-isolation-design.md:921` says "R3-B approved as the target (§6.15)". These two conflict.
   - No P6 run record: grep for `P6` in `docs/` gives only unrelated hits.
3. **Smallest V1-side change.** No code. Record the P6 result as a run record. If P6 fails, a separate R3-A decision adds a per-execution credential mode to the grant (`credential_mode` field). Size: **S** for the probe; **L** for R3-A.
4. **ADR constraints.** ADR-0053 R3 (`:159-170`), including the fresh `CLAUDE_CONFIG_DIR` rule (`:169-170`). ADR-0049 Decision 1 covers the CLI's settings sources and is only indirectly relevant.
5. **Must not change.** The execution holds no provider credential. No Core route is added for the broker. The broker never accepts the local token. The `CLAUDE_CONFIG_DIR` stays fresh per execution.
6. **Test sketch (names only; proposed).** `test_cli_base_url_points_only_at_execution_bridge`, `test_cli_env_carries_no_provider_credential`, `test_isolated_dispatch_fails_closed_without_r3_decision`, `test_config_dir_is_fresh_per_execution`, `test_p6_run_record_required_before_isolated_dispatch`.
   - Open point (not verified): the CLI needs a URL, so the execution-local bridge must listen on loopback. Whether the "no loopback exemption" ruling allows that bridge is not settled. See the table.

## 6. Summary table

| seam | status | change | size | blocks (V2 phase) | owner question (one recommendation) |
|---|---|---|---|---|---|
| S14 | MISSING | `Task.base_revision` (commit id or None), planner-written, STALE compare in `dispatch_task` before routing | M | PV-28 (V1.x), PV-24 | Refuse or silently move a task whose base is stale at dispatch? Recommend: refuse, using the existing `binding` stop reason (PV-28 note, PV28-Q5). |
| S15 | MISSING | `claimed_by`, `claimed_at`, `lease_until` on `Task`, written in the dispatch transaction only | M | PV-24 (V2 external lane) | Lease length? Recommend: add no claim fields until the PV-24 design note is accepted. |
| S16 | MISSING | `verify_commands` (pin, default empty), `review_gate` (`none` or `human`, default None) on `Task` | M | PV-28 (V1.x) | Which `review_gate` values in V1.x? Recommend: `none` and `human` only; `independent_code` waits for a full read of `reviewer.py`. |
| S20 | WRONG | Named-pipe `NativeTransport` plus a `transport` value on the grant; ADR-0053 amended to match the ruling | L | V2-A4, V2-A5 (via PV-20 card B) | Named pipe or loopback listener as provider transport? Recommend: follow the 2026-12-02 named-pipe ruling, write it into ADR-0053, and drop the audit's loopback recommendation. |
| S21 | WRONG | None now; run probe P6; R3-A only on a separate owner decision if P6 fails | S (probe) / L (R3-A) | V2-A4, V2-A5 | Is R3-B approved or conditional? Recommend: keep R3 conditional, treat R3-B as the target only, and run P6 before PV-20 card B sign-off. |

## 7. What I could not verify

- The 2026-12-02 ruling text was checked only through the amendment proposal and the owner index, not the primary file.
- The five section 13 source notes named in the audit are absent from this base. I checked the rows against code only, not against note text. The PV-28 note was read because it is present.
- Whether a named pipe can serve as the CLI's provider endpoint. The CLI takes a URL, so the execution-local bridge probably needs a loopback socket. This is not tested.
- No P6 or P1 run record exists in this base. Native behaviour (AppContainer, pipe descriptors, MXC) was not run and is not claimed.
- The audit's S2 to S22 rows other than these five were not re-checked here.
- The U2 seam (paired devices default to `approve`) is not in scope and was not checked.
