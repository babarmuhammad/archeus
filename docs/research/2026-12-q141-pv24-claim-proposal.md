# Q141 PV-24 claim rules: proposal text, not applied

Card fyq1441, phase A1 (V2 docs). Base `bda1b8b4`. Worktree `D:/archeus-worktrees/pv20-fyq1441`. Docs only: no code, no test run, no network. Nothing here is applied. Each change goes in only when the owner says yes to Q141 (`D:\Archeus\.collab\runs\owner-questions-r55.md`, `## Q141`), and then the note `docs/research/2026-12-pv24-claim-lock-board-design-note.md` takes it.

Q141 in one line: the note's claim shape (trigger B, not built) has two gaps from Codex r79. (a) dispatch ignores a live claim and a late request has no generation fence. (b) the note says nothing about a claim when the holder's execution is LOST. Recommended options: (a)(1) dispatch skips a live claim and every claim carries a generation number; (b)(1) settle the claim in the same transaction as the execution's end.

Cites are to `archeus/` at base `bda1b8b4`. Source notes: `docs/research/2026-12-pv24-claim-lock-board-design-note.md` section 3b and "Open design gaps (Codex r79, 2026-12-11)" (lines 255-263); `D:\Archeus\.collab\runs\triage-codex-design-v2-r79.md`.

## 0. Finding that changes the reading of (b)

The note's trigger-B shape allows a claim only while the task is READY (note line 136: "A claim succeeds only when the task is READY"). Under (a)(1) the engine also skips a task with a live claim (section 1a below). So a live claim never sits on a RUNNING task, and the r79-2 case (a holder's execution is LOST while its claim is live) cannot arise as written. What can arise is an expired claim left in the row, and an execution that ends in a retry or a failure while the row still holds that claim fields. The settlement in 1b is therefore hygiene under the READY-only rule. It becomes a real guard only if the owner wants a claim to survive its execution (open point O1). Recommendation for O1 is to keep the READY-only rule.

## 1. Part (a), option (1): dispatch skips a live claim, and the generation fence

### 1a. Where the check sits

Two checks, one cheap filter and one authoritative check. They are separate transactions (note risk 6), so the filter alone is not enough.

**Filter, `Engine._admit`, `archeus/core/engine.py:293`.** Add as the first statement of the body (before the `disarmed()` test at `:297`). `t` is the Task snapshot the loop at `archeus/core/engine.py:274` already holds, so no extra read:

Before (`archeus/core/engine.py:293-297`):
```python
    def _admit(self, m, t):
        """Admission (p11-design-gate §16): not disarmed, under the mission's
        parallelism, no workspace conflict with live work of the project, and
        not waiting after a failed start or on a harness that cannot start (O7)."""
        if self.manager.node.disarmed():
```
After:
```python
    def _admit(self, m, t):
        """Admission (p11-design-gate §16): not disarmed, under the mission's
        parallelism, no workspace conflict with live work of the project, and
        not waiting after a failed start or on a harness that cannot start (O7),
        and no live claim held by a client (PV-24)."""
        if t.claimed_by and t.lease_until and t.lease_until > time.time():
            return False
        if self.manager.node.disarmed():
```
Effect: the loop at `archeus/core/engine.py:274-276` moves on to the next READY task, so a claimed head task does not stop the others each tick.

**Authoritative check, `Work.dispatch_task`, `archeus/core/application/work.py:328`.** Insert after the plan-version check (`work.py:341-344`) and before the authorisation call (`work.py:345`), so a refused claim writes nothing (no route decision, no Execution row):

Before (`work.py:341-345`):
```python
        plan = active_plan(tx.conn, m.id).entity
        if t.plan_id != plan.id:
            raise lifecycle.IllegalTrigger('task', t.state, 'dispatch',
                                           'the task belongs to a superseded plan')
        auth = authorization.check_dispatch(tx, actor=actor, policy=self.policy,
```
After:
```python
        plan = active_plan(tx.conn, m.id).entity
        if t.plan_id != plan.id:
            raise lifecycle.IllegalTrigger('task', t.state, 'dispatch',
                                           'the task belongs to a superseded plan')
        if t.claimed_by and t.lease_until and t.lease_until > (time.time() if now is None else now):
            return {'task_id': task_id, 'execution_id': None, 'state': t.state,
                    'claimed_by': t.claimed_by}
        auth = authorization.check_dispatch(tx, actor=actor, policy=self.policy,
```

**Engine `_start`, `archeus/core/engine.py:316-326`.** Only reached on the race between the filter and the writer. Add one line before the `if out['execution_id'] is None:` test at `:319`, so the return is not mistaken for a route wait:
```python
        if out.get('claimed_by'):
            return 'claimed'
```

### 1b. What is stored and where (the generation number)

Four runtime fields on the Task row, in the entity class `Task` (`archeus/core/domain/entities.py:1102`), declared next to `depends_on` (`entities.py:1127`):

- `claimed_by`: the holder's actor id, a value Core knows (never free text), or NULL.
- `claimed_at`: epoch seconds (REAL), or NULL.
- `lease_until`: epoch seconds (REAL), or NULL. The lease length is PV24-Q4, not set here.
- `claim_gen`: INTEGER, default 0. Incremented by one on every acquisition and never reset, not even on release (O2).

None of the four is in `Task._FROZEN` (`entities.py:1112`) and none is in the plan digest, as the note already requires (section 4, PV-28 test 15). Each write goes in the same writer command as its event (`archeus/infra/db/writer.py` module rule).

Acquisition (new writer command `claim`, next to `dispatch_task` in `work.py`): refused unless `t.state == 'READY'` and the claim is free (`claimed_by` NULL or `lease_until` past). On success it writes `claimed_by`, `claimed_at`, `lease_until` and `claim_gen = t.claim_gen + 1`, and returns the new `claim_gen`. The holder keeps that number.

Every later claim action (`renew`, `release`, and the holder's settle request) takes `(holder, gen)` and is checked against the row inside the writer:

```python
def _holds(t, holder, gen):
    return t.claimed_by == holder and t.claim_gen == gen
```

A stale action (`not _holds(...)`) returns `{'refused': 'stale_claim', 'claim_gen': t.claim_gen}` and writes nothing. So a late request from holder A carrying gen 1 is refused once B has acquired gen 2, even after A's lease has run out (the case in note section 3b: "after expiry a delayed request from the old holder has no generation fence").

Refusal writes no event by the writer rule (it changes nothing). O6 asks whether to record it.

## 2. Part (b), option (1): settle the claim at the execution's end

Every end of an execution writes the task's next state in one of two places. Both need the same clear:

**`_respond`, `archeus/core/application/executions.py:696-717`.** All execution ends reach it through `_ended` (`executions.py:654-662`, called from `record_end` at `:586` and `:610`, and from `lost` at `:693`), plus two direct callers: `refuse` at `:376` and `approval_answered` at `:959`. Insert after the if/elif/else chain that ends at `:716`, before the `return` at `:717`:

Before (`executions.py:714-717`):
```python
    else:
        t = charged_failure(tx, actor, t, 'execution_failed_retry', 'execution_failed_final',
                            failure_class, why).entity
    return {**out, 'task_state': t.state}
```
After:
```python
    else:
        t = charged_failure(tx, actor, t, 'execution_failed_retry', 'execution_failed_final',
                            failure_class, why).entity
    if t.state in ('READY', 'FAILED'):          # PV-24: a retry releases, a final failure closes
        tx.update(entities.Task, t.id, {'claimed_by': None, 'claimed_at': None,
                                        'lease_until': None}, actor=actor)
    return {**out, 'task_state': t.state}
```
`claim_gen` is not in the clear, so a late request from the released holder stays refused (section 1b).

The guard at `executions.py:701-702` (task not RUNNING, return early) skips the clear. Under the READY-only rule that is correct: no live claim exists on a task that is not READY.

**Second task-end path, `record_handoff`, `archeus/core/application/executions.py:925-931`.** It calls `charged_failure` directly (`:930`), without `_respond`. Add the same clear after that call, inside the `if t.state == 'RUNNING':` branch.

**Paths that move a task out of RUNNING without an execution end, and that this text does not cover:** `checks_failed_retry` (`archeus/core/application/verification.py:312`, VERIFYING to READY) and `cancel` (`archeus/core/domain/states.py:155`, READY to CANCELLED). See O4.

**ENDED_OK** (`executions.py:703-705`) sends the task to VERIFYING, not READY or FAILED, so the claim is not cleared there (O5).

## 3. Tests (V2 test list, nothing built)

File: the V2 seam pin file `tests/v1/unit/test_v2_seams_pin.py` is the natural home for the pins. Names only, each with a one-line intent. All are red until the rules are built, and all are conditional on trigger B (the claim fields exist).

Dispatch and fence (part a):
- `test_admit_skips_task_with_live_claim`: a READY task with a live lease is not admitted; the next READY task starts in the same tick.
- `test_dispatch_task_refuses_live_claim_and_writes_nothing`: `dispatch_task` on a live-claimed READY task returns `claimed_by` and creates no route decision, no Execution row and no event.
- `test_dispatch_task_ignores_expired_claim`: a lease past `now` does not block dispatch.
- `test_claim_gen_increments_on_each_acquisition`: the first acquisition is gen 1; after expiry, a second acquisition is gen 2; the value is never reset.
- `test_stale_generation_refused_on_renew_release_settle`: holder A with gen 1 is refused on renew, release and settle after B holds gen 2; the row does not change.
- `test_claim_only_taken_while_ready`: `claim` is refused on PENDING, ROUTING, RUNNING and BLOCKED tasks.

Settlement (part b):
- `test_respond_releases_claim_on_uncharged_retry`: an uncharged end (for example `stop_reason` `user`) sends the task to READY and clears the three fields; `claim_gen` is kept.
- `test_respond_releases_claim_on_charged_retry`: a charged end with attempts left sends the task to READY and clears the fields.
- `test_respond_closes_claim_on_final_failure`: a charged end at the attempt maximum, and an ENDED_REJECTED end, send the task to FAILED and clear the fields.
- `test_lost_execution_clears_claim_before_retry`: `lost()` on a RUNNING execution (the poll path `manager.py:695`) clears the claim before the retry is visible.
- `test_no_output_start_clears_claim`: `record_end` on a STARTING execution with no output (`executions.py:589`) clears the claim.
- `test_refuse_and_approval_rejection_clear_claim`: the `_respond` call inside `refuse` (line `executions.py:376`) and the one inside `approval_answered` (line `executions.py:959`) clear the claim.
- `test_handoff_refusal_clears_claim`: the `charged_failure` call inside `record_handoff` (line `executions.py:930`) is followed by the clear.
- `test_verified_success_keeps_claim`: an ENDED_OK end moves the task to VERIFYING and leaves the fields as they were.

Shape (already in the note, section 8, reused):
- `test_claim_fields_are_outside_frozen_and_plan_digest`.

Existing pins that must stay green: `test_ready_tasks_releases_only_pending_tasks_with_done_dependencies`, `test_ready_tasks_second_call_changes_nothing`, `test_skipped_counts_as_done_for_dependents`.

## 4. Open points for the owner

Each with a recommendation.

- **O1. Does a claim ever survive into an execution?** As written, no: a claim is taken only while READY and dispatch skips it. Options: (i) keep that rule, so section 2 is a hygiene clear; (ii) let the holder keep its claim through its execution, which needs a holder id on Execution and a fence at the execution's end. **Recommendation: (i).** (ii) is the only way the r79-2 case becomes live, and it is a new lifecycle (ADR-0050 consequences).
- **O2. Keep `claim_gen` after a release or a close?** **Recommendation: never reset.** A late request from a released holder must stay refused. It costs one integer per task.
- **O3. Clear an expired claim at dispatch?** Without it, a RUNNING task can show a claim row whose lease has passed. **Recommendation: yes**, clear `claimed_by`, `claimed_at` and `lease_until` in `dispatch_task` in the same writer command as the Execution row (one more guarded `tx.update` next to `work.py:361`). Keep `claim_gen`.
- **O4. Claim exits not covered by section 2.** `checks_failed_retry` (`verification.py:312`) and `cancel` (`states.py:155`, READY to CANCELLED). **Recommendation: clear on both**, one line each. Leave resume and unblock alone: a claim is READY-only, so they add no claim to lose.
- **O5. A verified success keeps the claim?** Under O1(i) there is none to keep. **Recommendation: keep the fields unchanged** on ENDED_OK, so the rule stays "only READY and FAILED are settled".
- **O6. Record a refused stale action as an event?** A refusal changes nothing, so the writer rule does not require one. **Recommendation: yes**, a `task.claim_refused` event (holder, presented gen, current gen) in the same transaction. A late request is what the fence exists to catch, and it should be visible.
- **O7. Lease length and the clock.** Still PV24-Q4. This text stores `lease_until` as epoch seconds, matching `time.time()` in `archeus/core/engine.py:299`. **Recommendation: keep epoch seconds (REAL)**; no default lease is proposed here.

## 5. Where the note changes, once the owner says yes

- Insert the section 1a and 1b bullets after the "Exclusive semantics" bullet of note section 3b (note line 136), and mark the r79-1 gap (note line 260) as decided: replace `PROPOSED (Q141 (a), recommendation (1))` with `DECIDED (Q141 (a)(1))`.
- Insert the section 2 bullet after the "Claimer dies" bullet (note line 139), and mark the r79-2 gap (note line 263) as decided: `PROPOSED (Q141 (b), recommendation (1))` becomes `DECIDED (Q141 (b)(1))`.
- Add the O1 to O7 answers to note section 6 as PV24-Q10 to PV24-Q16 when the owner decides.
- Do not edit the code. The text above applies only when trigger B is built.
