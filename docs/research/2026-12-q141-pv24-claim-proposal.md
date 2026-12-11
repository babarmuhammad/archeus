# Q141 PV-24 claim rules: proposal text, not applied

Revised 2026-12-11 (fyq1477, Codex r93): r93-1 REAL. No step turned a claim into an execution, and the dispatch check refused the holder too. Added the claim consumption step (section 1c) and a holder-aware check (section 1a). r93-4 REAL. The "verified success keeps claim" test passed with settlement absent; replaced by settlement tests (section 3). Settlement now runs before the RUNNING guard and on every end, ENDED_OK included (section 2). Section 0, O1, O3, O4, O5 revised; O8 added. Cites rechecked at `0a281266` (fyq1477 worktree). Verdicts: `D:\Archeus\.collab\runs\triage-fyq1477.md`.

Card fyq1441, phase A1 (V2 docs). Base `bda1b8b4`. Worktree `D:/archeus-worktrees/pv20-fyq1441`. Docs only: no code, no test run, no network. Nothing here is applied. Each change goes in only when the owner says yes to Q141 (`D:\Archeus\.collab\runs\owner-questions-r55.md`, `## Q141`), and then the note `docs/research/2026-12-pv24-claim-lock-board-design-note.md` takes it.

Q141 in one line: the note's claim shape (trigger B, not built) has two gaps from Codex r79. (a) dispatch ignores a live claim and a late request has no generation fence. (b) the note says nothing about a claim when the holder's execution is LOST. Recommended options: (a)(1) dispatch skips a live claim held by someone else, and every claim carries a generation number; (b)(1) settle the claim in the same transaction as the execution's end.

Cites are to `archeus/` at base `bda1b8b4`. Rechecked at `0a281266` (fyq1477): `work.py:345` (authorisation) and `work.py:361` (the `dispatch` event); `executions.py:700` (`_respond`) and `:705-706` (its guard). Source notes: `docs/research/2026-12-pv24-claim-lock-board-design-note.md` section 3b and "Open design gaps (Codex r79, 2026-12-11)" (lines 255-263); `D:\Archeus\.collab\runs\triage-codex-design-v2-r79.md`.

## 0. Finding that changes the reading of (b)

The note's trigger-B shape allows a claim only while the task is READY (note line 136: "A claim succeeds only when the task is READY"). Under (a)(1) the engine also skips a task with a live claim (section 1a). The owner's 2026-12-11 answer (`D:\Archeus\.collab\runs\owner-answers-r60.md`, Q141) says dispatch skips a task with a live claim held by someone else, and that the claim is settled in the transaction that ends its execution. The second part only works if a claim survives into its execution. So the holder's dispatch consumes the claim into the execution (section 1c). A live claim then sits on a RUNNING task, and the r79-2 case (the holder's execution goes LOST while its claim is live) is reachable. The settlement in section 2 is therefore a real guard, not hygiene. The READY-only reading of the earlier draft is withdrawn; O1 asks the owner to confirm this reading.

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
Effect: the loop at `archeus/core/engine.py:274-276` moves on to the next READY task, so a claimed head task does not stop the others each tick. The engine never presents a claim, so this filter skips every live claim; the holder dispatches through section 1c instead.

**Authoritative check, `Work.dispatch_task`, `archeus/core/application/work.py:328`.** `dispatch_task` gains an optional `claim=(holder, gen)` argument; the engine's own dispatch passes none. Insert after the plan-version check (`work.py:341-344`) and before the authorisation call (`work.py:345`), so a refused claim writes nothing (no route decision, no Execution row):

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
        now_ = time.time() if now is None else now
        live = bool(t.claimed_by and t.lease_until and t.lease_until > now_)
        if claim is not None:                      # the holder (section 1c)
            if not (live and _holds(t, *claim)):
                return {'task_id': task_id, 'execution_id': None, 'state': t.state,
                        'refused': 'stale_claim', 'claim_gen': t.claim_gen}
        elif live:                                 # the engine's dispatch: skipped
            return {'task_id': task_id, 'execution_id': None, 'state': t.state,
                    'claimed_by': t.claimed_by}
        auth = authorization.check_dispatch(tx, actor=actor, policy=self.policy,
```
The holder's dispatch passes this check when its `(holder, gen)` matches the row and the lease is live (`_holds`, section 1b). A late request from a holder with an old generation is refused by the same check, even after the lease has run out.

**Engine `_start`, `archeus/core/engine.py:316-326`.** Only reached on the race between the filter and the writer. Add one line before the `if out['execution_id'] is None:` test at `:319`, so the return is not mistaken for a route wait:
```python
        if out.get('claimed_by'):
            return 'claimed'
```

### 1b. What is stored and where (the generation number)

Five runtime fields on the Task row, in the entity class `Task` (`archeus/core/domain/entities.py:1102`), declared next to `depends_on` (`entities.py:1127`):

- `claimed_by`: the holder's actor id, a value Core knows (never free text), or NULL.
- `claimed_at`: epoch seconds (REAL), or NULL.
- `lease_until`: epoch seconds (REAL), or NULL. The lease length is PV24-Q4, not set here. The lease governs only an unconsumed claim (section 1c).
- `claim_gen`: INTEGER, default 0. Incremented by one on every acquisition and never reset, not even on release (O2).
- `claim_execution_id`: the id of the Execution the claim started, or NULL. Set by the consumption in section 1c, cleared by the settlement in section 2.

None of the five is in `Task._FROZEN` (`entities.py:1112`) and none is in the plan digest, as the note already requires (section 4, PV-28 test 15). Each write goes in the same writer command as its event (`archeus/infra/db/writer.py` module rule).

Acquisition (new writer command `claim`, next to `dispatch_task` in `work.py`): refused unless `t.state == 'READY'` and the claim is free (`claimed_by` NULL or `lease_until` past). On success it writes `claimed_by`, `claimed_at`, `lease_until` and `claim_gen = t.claim_gen + 1`, and returns the new `claim_gen`. The holder keeps that number.

Every later claim action (`renew`, `release`, and the holder's dispatch) takes `(holder, gen)` and is checked against the row inside the writer:

```python
def _holds(t, holder, gen):
    return t.claimed_by == holder and t.claim_gen == gen
```

A stale action (`not _holds(...)`) returns `{'refused': 'stale_claim', 'claim_gen': t.claim_gen}` and writes nothing. So a late request from holder A carrying gen 1 is refused once B has acquired gen 2, even after A's lease has run out (the case in note section 3b: "after expiry a delayed request from the old holder has no generation fence").

Refusal writes no event by the writer rule (it changes nothing). O6 asks whether to record it.

### 1c. Claim consumption, one transaction (r93-1)

The holder calls `dispatch_task(..., claim=(holder, gen))`. Inside the one `dispatch_task` transaction the check in section 1a passes, the route and authorisation run as today, and the Execution insert writes `claim_execution_id` on the task with the new Execution's id. The task moves READY to ROUTING to RUNNING as today. `claimed_by`, `claimed_at`, `lease_until` and `claim_gen` are not touched: the claim now belongs to that execution until section 2 settles it. Once consumed, the lease no longer applies; the execution holds the claim until its end.

The consumption is one writer command, so a crash leaves either the READY task with its unconsumed claim, or the RUNNING task with its link. There is no state in between.

A dispatch that does not start an execution (route `blocked`, `ask` / AWAITING_APPROVAL, or the breaker wait in `dispatch_task`) does not consume the claim. Open point O8 covers releasing it there.

## 2. Part (b), option (1): settle the claim at the execution's end

Every end of an execution settles its claim in the transaction that writes the end, ENDED_OK included (owner wording, 2026-12-11). A claim linked to the execution (`claim_execution_id == e.id`) is cleared there: `claimed_by`, `claimed_at`, `lease_until` and `claim_execution_id` go to NULL. `claim_gen` is kept.

**`_respond`, `archeus/core/application/executions.py:700`.** All execution ends reach it through `_ended` (`executions.py:658`, called from `record_end` at `:586` and `:610`, and from `lost` at `:684`), plus two direct callers: `refuse` at `:376` and `approval_answered` at `:959`. The clear goes first in the function, before the guard at `executions.py:705-706` (`if t.state != 'RUNNING': return`). That guard returns early when the task has already left RUNNING, and the claim must still clear then. (Codex r93 cited `_respond` at 696 and the guard at 701-702; at `0a281266` they are 700 and 705-706.)

Before (`executions.py:703-706`):
```python
    t = lifecycle.load(tx, entities.Task, e.task_id).entity
    out = {'execution_id': e.id, 'state': e.state, 'charged': e.charged}
    if t.state != 'RUNNING':
        return {**out, 'task_state': t.state}
```
After:
```python
    t = lifecycle.load(tx, entities.Task, e.task_id).entity
    if t.claim_execution_id == e.id:            # PV-24: the claim ends with its execution
        tx.update(entities.Task, t.id, {'claimed_by': None, 'claimed_at': None,
                                        'lease_until': None, 'claim_execution_id': None},
                  actor=actor)
    out = {'execution_id': e.id, 'state': e.state, 'charged': e.charged}
    if t.state != 'RUNNING':
        return {**out, 'task_state': t.state}
```
The later code reads only the task state, which the clear does not change, so the stale `t` is safe.

**Second task-end path, `record_handoff`, `archeus/core/application/executions.py:895`.** It calls `charged_failure` directly (`:934` at `0a281266`; Codex-era text said 930), without `_respond`. Add the same clear, guarded by `t.claim_execution_id == e.id`, before its state test, for the same reason as in `_respond`.

**Paths that move a task out of RUNNING or READY without an execution end:**
- `checks_failed_retry` (`archeus/core/application/verification.py:312`, VERIFYING to READY): no clear needed. ENDED_OK already settled the claim (below).
- `cancel` (`archeus/core/domain/states.py:155`, READY to CANCELLED): a READY task holds an unconsumed claim if one was taken and not dispatched. Clear there (O4).

**ENDED_OK** (`executions.py:703-705`) sends the task to VERIFYING. The claim is cleared there too, by the same clear (O5).

## 3. Tests (V2 test list, nothing built)

File: the V2 seam pin file `tests/v1/unit/test_v2_seams_pin.py` is the natural home for the pins. Names only, each with a one-line intent. All are red until the rules are built, and all are conditional on trigger B (the claim fields exist).

Every settlement test asserts three things in the committed transaction: `claim_gen` unchanged, `claim_execution_id` equal to the ended execution before the end and NULL after, and the resulting task state. A settlement test is only valid if it fails when the settlement is removed.

Dispatch and fence (part a):
- `test_admit_skips_task_with_live_claim`: a READY task with a live lease is not admitted; the next READY task starts in the same tick.
- `test_dispatch_task_refuses_live_claim_without_holder_and_writes_nothing`: `dispatch_task` with no `claim` on a live-claimed READY task returns `claimed_by` and creates no route decision, no Execution row and no event.
- `test_holder_dispatch_consumes_claim_in_one_transaction` (new): the holder with the current generation dispatches its live-claimed READY task; the Execution row, `claim_execution_id` and the RUNNING state are in one committed transaction; `claim_gen` unchanged.
- `test_holder_dispatch_with_stale_generation_writes_nothing` (new): holder A with gen 1, after B holds gen 2, is refused `stale_claim`; no route decision, no Execution row, no event.
- `test_dispatch_task_ignores_expired_claim`: a lease past `now` does not block dispatch.
- `test_claim_gen_increments_on_each_acquisition`: the first acquisition is gen 1; after expiry, a second acquisition is gen 2; the value is never reset.
- `test_stale_generation_refused_on_renew_release_settle`: holder A with gen 1 is refused on renew, release and settle after B holds gen 2; the row does not change.
- `test_claim_only_taken_while_ready`: `claim` is refused on PENDING, ROUTING, RUNNING and BLOCKED tasks.

Settlement (part b):
- `test_idle_stop_with_held_claim_settles_claim_and_task_state` (new; replaces the unreachable test of the earlier draft): a RUNNING execution holding a consumed claim is idle-stopped (Q143: STOPPING, then ENDED_KILLED). The committed end clears the claim fields and the link, keeps `claim_gen`, and sets the task to READY (attempts left) or FAILED (none left). Fails if settlement is absent: the claim and the link stay on the task.
- `test_lost_execution_clears_claim_before_retry`: `lost()` on a RUNNING execution holding a consumed claim clears the claim in the same commit that makes the retry visible (the poll path `manager.py:695`).
- `test_task_not_running_still_clears_claim` (new): `_respond` on an execution whose task has already left RUNNING still clears the linked claim. Fails if the clear sits after the guard.
- `test_respond_releases_claim_on_uncharged_retry`: an uncharged end (for example `stop_reason` `user`) sends the task to READY and clears the fields and the link; `claim_gen` is kept.
- `test_respond_releases_claim_on_charged_retry`: a charged end with attempts left sends the task to READY and clears the fields and the link.
- `test_respond_closes_claim_on_final_failure`: a charged end at the attempt maximum, and an ENDED_REJECTED end, send the task to FAILED and clear the fields and the link.
- `test_no_output_start_clears_claim`: `record_end` on a STARTING execution with no output (`executions.py:589`) clears the claim.
- `test_refuse_and_approval_rejection_clear_claim`: the `_respond` call inside `refuse` (line `executions.py:376`) and the one inside `approval_answered` (line `executions.py:959`) clear the claim.
- `test_handoff_refusal_clears_claim`: the `record_handoff` path (line `executions.py:934`) clears the claim before its state test.
- `test_verified_success_settles_claim` (replaces `test_verified_success_keeps_claim`): an ENDED_OK end moves the task to VERIFYING and clears the claim fields and the link in that transaction; `claim_gen` is kept. The earlier test passed with settlement absent, because no claim could sit on a RUNNING task under the READY-only reading. It is withdrawn (r93-4).

Shape (already in the note, section 8, reused):
- `test_claim_fields_are_outside_frozen_and_plan_digest`: now covers the five fields, `claim_execution_id` included.

Existing pins that must stay green: `test_ready_tasks_releases_only_pending_tasks_with_done_dependencies`, `test_ready_tasks_second_call_changes_nothing`, `test_skipped_counts_as_done_for_dependents`.

## 4. Open points for the owner

Each with a recommendation.

- **O1. Does a claim survive into an execution?** **DECIDED by the owner 2026-12-11 (Q152): as recommended.** Revised 2026-12-11 (fyq1477). The owner's answer ("settled in the transaction that ends its execution") reads as yes: the holder's dispatch consumes the claim into the execution (section 1c), and section 2 settles it at the end. **Recommendation: this reading.** The earlier recommendation (the claim never survives, so section 2 is hygiene) is withdrawn with the READY-only reading in section 0. The owner confirms the reading before the build; it is not a new decision.
- **O2. Keep `claim_gen` after a release or a close?** **Recommendation: never reset.** A late request from a released holder must stay refused. It costs one integer per task.
- **O3. Clear an expired, unconsumed claim at dispatch?** Without it, a READY task can show a claim row whose lease has passed. **Recommendation: yes**, clear `claimed_by`, `claimed_at` and `lease_until` in `dispatch_task` in the same writer command as the Execution row (a guarded `tx.update` next to `work.py:361`). Keep `claim_gen`.
- **O4. Claim exits not covered by section 2.** Only `cancel` (`states.py:155`, READY to CANCELLED) is left: a READY task can hold an unconsumed claim. `checks_failed_retry` needs no clear, because ENDED_OK already settled the claim. **Recommendation: clear on cancel**, one line. Leave resume and unblock alone.
- **O5. A verified success settles the claim?** **DECIDED by the owner 2026-12-11 (Q152): as recommended.** Revised 2026-12-11 (fyq1477). Settlement runs at every end (section 2), so ENDED_OK clears the fields and the link too. **Recommendation: clear.** The earlier recommendation to keep the fields on ENDED_OK is withdrawn with the READY-only reading (O1).
- **O6. Record a refused stale action as an event?** A refusal changes nothing, so the writer rule does not require one. **Recommendation: yes**, a `task.claim_refused` event (holder, presented gen, current gen) in the same transaction. A late request is what the fence exists to catch, and it should be visible.
- **O7. Lease length and the clock.** Still PV24-Q4. This text stores `lease_until` as epoch seconds, matching `time.time()` in `archeus/core/engine.py:299`. **Recommendation: keep epoch seconds (REAL)**; no default lease is proposed here.
- **O8. A dispatch that starts no execution (new, fyq1477).** **DECIDED by the owner 2026-12-11 (Q152): as recommended.** A dispatch that ends in `blocked`, `ask` / AWAITING_APPROVAL or the breaker wait (section 1c) does not consume the claim, so the holder keeps a READY task it did not start until the lease ends. **Recommendation: release the claim in the same transaction as those writes** (one line per branch). The lease expiry stays the fallback.

## 5. Where the note changes, once the owner says yes

- Insert the section 1a and 1b bullets after the "Exclusive semantics" bullet of note section 3b (note line 136), and mark the r79-1 gap (note line 260) as decided: replace `PROPOSED (Q141 (a), recommendation (1))` with `DECIDED (Q141 (a)(1))`.
- Insert the section 1c and section 2 bullets after the "Claimer dies" bullet (note line 139), and mark the r79-2 gap (note line 263) as decided: `PROPOSED (Q141 (b), recommendation (1))` becomes `DECIDED (Q141 (b)(1))`. The section 1c bullet and the ENDED_OK settlement are the part the owner must confirm (O1, O5).
- Add the O1 to O8 answers to note section 6 as PV24-Q10 to PV24-Q17 when the owner decides.
- Do not edit the code. The text above applies only when trigger B is built.
