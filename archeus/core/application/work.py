"""The work a mission is made of (P3.5): plan, task, execution, verification,
review — as writer commands over the P3 transition.

Each method runs inside ONE writer transaction and moves entities only through
`lifecycle.fire` (so every move is an edge of the P1 table, audited by its
`<machine>.state_changed` event) or `commands.Missions` (so a mission moves
only through its P3 actions and guards). What belongs together commits
together: an execution's end and its task's response; a verification and the
move it decides; a review verdict and the mission's response to it.

Nothing here has a side effect outside the database. Calling the brain,
starting a process, waiting for it, running a verifier or a reviewer is the
engine's (archeus/core/engine.py), done between commands and recorded by them
— a process is never spawned inside a transaction (execution-architecture §1).

Policy is consulted through the Policy port, never by actor kind. ASK and DENY
are different answers and never share a path:

- DENY: the action is not permitted. `propose_plan` and `dispatch_task` refuse
  with `PolicyDenied` before writing anything — no plan, task or execution row,
  no approval request, and the mission's state is left where it was. (Only in
  EXECUTING does an existing edge stand for a denial: `advance` takes
  `unrecoverable` to FAILED.) No approval overrides a DENY.
- ASK: the plan gate (`Missions.snapshot`, P3) refuses `plan_auto_approved` and
  the mission waits in APPROVAL_REQUIRED for a human `approve`.

P9 (p9-design-gate §11, §12): a refusal still writes nothing, and the denial
is recorded by the command that responds to it (`authorization.
record_plan_denial` for the plan gate; `unrecoverable` for a dispatch).
`dispatch_task` asks `authorization.check_dispatch` whether this task of this
exact version may run under the CURRENT policy: an ASK nothing covers blocks
the mission and asks for the task, so a policy that turns to ASK after an
automatic approval is asked again.
"""

import time
from dataclasses import replace

from ..domain import entities, guards, ids
from ..domain.actions import Action
from ..domain.events import new_event
from ..domain.values import Ref
from ..planning import planner, validate
from . import authorization, lifecycle, resources
from .commands import active_plan, cancelled_tasks, open_handbacks, record_context_package
from .verification import settle_task, verified_execution

#: the task fields a plan spec may carry (its dispatch contract, P8 §7.1)
_TASK_CONTRACT = frozenset(entities.Task.frozen_fields()) - {'plan_id', 'mission_id'}
#: the plan's own lists, copied as proposed (never derived by Core)
_PLAN_LISTS = ('inputs', 'coverage', 'assumptions', 'questions', 'risks', 'refs')

#: Task states after which its dependants may start.
DONE = ('SUCCEEDED', 'SKIPPED')
ENDED_MISSION = ('COMPLETED', 'CANCELLED', 'FAILED')
#: why a task's state has no `cancel` edge (Q444), for the person
_UNCANCELLABLE = {
    'RUNNING': 'the task is running: stop its execution first',
    'ROUTING': 'the task is being dispatched: try again in a moment',
    'AWAITING_APPROVAL': 'the task waits for your approval: decide that first',
    'VERIFYING': 'the task is being verified: wait for the verdict',
    'SUCCEEDED': 'the task has already succeeded',
    'FAILED': 'the task has already failed',
    'SKIPPED': 'the task was already skipped',
    'CANCELLED': 'the task is already cancelled',
}
#: What an end of an execution means for its process record.
_VERDICT = {'PASSED': 'all_checks_pass', 'FAILED': 'a_check_fails'}
_REVIEW = {'accept': 'verdict_accept', 'changes_requested': 'verdict_changes',
           'reject': 'verdict_reject'}


class PolicyDenied(PermissionError):
    """The Policy port DENIED an action class a task needs (`423 policy_denied`).
    Raised before anything is written, so the transaction commits nothing."""

    def __init__(self, decision, task_key, specs=None):
        super().__init__('policy denies %s on task %s: %s'
                         % (decision.action.action_class, task_key, decision.reason))
        # the validated task specs of a refused plan, for the command that
        # records the denial (P9 D12); None for a refused dispatch
        self.decision, self.task_key, self.specs = decision, task_key, specs


def _require(machine, row, states, verb):
    if row.entity.state not in states:
        raise lifecycle.IllegalTrigger(machine, row.entity.state, verb,
                                       '%s needs %s' % (verb, ' or '.join(states)))


def new_execution(tx, actor, m, plan, t, route, auth, rd, handoff_from=None):
    """An Execution in INTENT for a routed, authorised task: the one place one
    is created — by dispatch, and by a checkpoint hand-off's continuation
    (p12-design-gate §10.1), which is why the attempt is counted from the rows
    (a hand-off's attempt is uncharged, P11 D9)."""
    e = entities.Execution(id=ids.new_id('execution'), task_id=t.id, mission_id=m.id,
                           attempt=len(tx.where(entities.Execution, task_id=t.id)) + 1,
                           harness_id=route.harness_id or route.selected,
                           route_decision_id=rd, account_id=route.account_id,
                           model=route.model, effort=route.effort,
                           # what is known of the model so far: only that it was asked for
                           served_model=route.model,
                           served_level='REQUESTED' if route.model else None,
                           # the binding it may run under (P11, p11-design-gate §7)
                           plan_id=plan.id, plan_digest=plan.digest,
                           policy_decision_id=auth.get('policy_decision_id'),
                           handoff_from=handoff_from)
    tx.insert(e, actor=actor)
    ev = tx.append(new_event('execution.intent', Ref('execution', e.id), actor,
                             payload={'task_id': t.id, 'attempt': e.attempt,
                                      'harness_id': e.harness_id, 'account_id': e.account_id,
                                      'route_decision_id': rd, 'handoff_from': handoff_from},
                             workspace=m.workspace_id, project=m.project_id))
    return {'task_id': t.id, 'execution_id': e.id, 'attempt': e.attempt,
            'harness_id': e.harness_id, 'account_id': e.account_id, 'model': e.model,
            'effort': e.effort, 'route_decision_id': rd, 'seq': ev.seq}


class Work:
    """Commands for the work under a mission. `missions` is the P3 `Missions`
    (its Policy port is the plan gate's); `router` picks the harness."""

    def __init__(self, *, missions, router):
        self.missions, self.policy, self.router = missions, missions.policy, router

    def _event(self, tx, type_, subject, actor, mission, payload):
        return tx.append(new_event(type_, subject, actor, payload=payload,
                                   workspace=mission.workspace_id, project=mission.project_id))

    def _fire(self, tx, cls, entity_id, trigger, actor, reason, fields=None):
        return lifecycle.fire(tx, cls, entity_id, trigger, actor=actor, reason=reason,
                              fields=fields)[0]

    def _refuse_denied(self, tx, mission, actor, specs):
        """Raise PolicyDenied if the policy DENIES any item (declared or
        implied, P9 §3.3) of any task of a proposed plan."""
        items, _ctx = authorization.first_denial(self.policy, tx.conn, mission, specs,
                                                 now=tx.now, actor=actor)
        for r in items:
            if r['decision'] == 'DENY':
                raise PolicyDenied(entities.PolicyDecision(
                    id=ids.new_id('policy_decision'), decision='DENY', reason=r['reason'],
                    action=Action(action_class=r['class'], target='task:%s' % r['task'])),
                    r['task'], specs=[dict(s) for s in specs])

    # ── plan ──

    def propose_plan(self, tx, *, actor, mission_id, plan, round_seq=None,
                     route_decision_id=None, context_package_id=None, explicit=(), asked=(),
                     edited_by=None):
        """Record a proposed plan as the next PlanVersion with its tasks, then
        take the mission's decision on it — all in one transaction, so a plan is
        never left undecided. From REASONING the mission first moves to PLANNING
        (`reasoned`); a mission that has no success criteria takes the plan's,
        marked `inferred`.

        From REPLANNING the replan budget is judged FIRST, on the plan still in
        force (the one being replaced): `max_replans` counts replans after the
        initial plan, so the guard's `plan_version - 1` is the replans already
        used. Over budget, the mission goes BLOCKED and no plan is recorded.
        A plan the policy DENIES is refused before anything is written.

        P8 (p8-design-gate §5-§7, §11): Core's validator judges the tasks first
        (a plan that fails it is refused, nothing written); Core computes the
        cost band and adds the serialisation edges (recorded in `serialised`);
        the version is inserted DRAFT and takes the guarded `ready` edge to
        PROPOSED — ready for the POLICY stage, never approved here — and the
        version it replaces is SUPERSEDED in the same transaction. The decision
        that follows is the P3 plan gate's, over the Policy port, unchanged.
        `explicit`/`asked` are the requirement handles the planner's coverage
        is judged on (D16); the planner's provenance comes with it."""
        m = lifecycle.load(tx, entities.Mission, mission_id)
        _require('mission', m, ('REASONING', 'PLANNING', 'REPLANNING'), 'propose_plan')
        if m.entity.state == 'REPLANNING':
            spent = self.replan_budget_spent(tx, actor=actor, mission_id=mission_id)
            if spent is not None:
                return {'plan_id': None, 'plan_version': None, 'mission': spent}
        if 'estimated_cost' in plan:
            raise ValueError('a plan does not state its cost band: Core computes it (D9)')
        specs = [dict(s, depends_on=tuple(s.get('depends_on', ()))) for s in plan.get('tasks') or ()]
        criteria = m.entity.success_criteria or tuple(plan.get('success_criteria') or ())
        if not criteria:
            raise ValueError('the plan is not valid: %s' % validate.NO_CRITERIA)
        found = validate.problems(specs, criteria=criteria, explicit=explicit, asked=asked)
        if found:
            raise ValueError('the plan is not valid: %s' % '; '.join(found))
        specs, serialised = validate.serialise(validate.order(specs))
        self._refuse_denied(tx, m.entity, actor, specs)
        prev = active_plan(tx.conn, mission_id)
        pid = ids.new_id('plan')
        tasks = [entities.Task(
            id=ids.new_id('task'), plan_id=pid, mission_id=mission_id,
            **{k: v for k, v in spec.items() if k in _TASK_CONTRACT}) for spec in specs]
        p = entities.Plan(
            id=pid, mission_id=mission_id,
            plan_version=1 if prev is None else prev.entity.plan_version + 1,
            summary=plan.get('summary', ''), estimated_cost=validate.cost_band(specs),
            supersedes_plan_id=None if prev is None else prev.entity.id, round_seq=round_seq,
            route_decision_id=route_decision_id, context_package_id=context_package_id,
            serialised=tuple(serialised), edited_by=edited_by,
            **{k: tuple(plan.get(k) or ()) for k in _PLAN_LISTS},
            rollback=plan.get('rollback'))
        p = replace(p, digest=validate.digest(p, tasks))
        tx.insert(p, actor=actor)
        self._event(tx, 'plan.created', Ref('plan', p.id), actor, m.entity, {
            'mission_id': mission_id, 'plan_version': p.plan_version,
            'supersedes_plan_id': p.supersedes_plan_id, 'round_seq': round_seq,
            'digest': p.digest, 'route_decision_id': route_decision_id,
            'context_package_id': context_package_id, 'tasks': len(tasks),
            'serialised': len(serialised)})
        for t in tasks:
            tx.insert(t, actor=actor)
            self._event(tx, 'task.created', Ref('task', t.id), actor, m.entity,
                        {'plan_id': p.id, 'key': t.key})

        def judged(row):            # re-read and re-judged from the rows just written
            stored = [r.entity for r in tx.where(entities.Task, plan_id=row.entity.id)]
            again = validate.problems([t.to_dict() for t in stored], criteria=criteria,
                                      explicit=explicit, asked=asked)
            return guards.PlanFacts(problems=tuple(again),
                                    digest=validate.digest(row.entity, stored))
        lifecycle.fire(tx, entities.Plan, p.id, 'ready', actor=actor, facts=judged,
                       reason='plan v%d validated by Core: ready for the policy stage'
                       % p.plan_version)
        if prev is not None and prev.entity.state in ('PROPOSED', 'APPROVED'):
            lifecycle.fire(tx, entities.Plan, prev.entity.id, 'superseded', actor=actor,
                           reason='replaced by plan v%d' % p.plan_version)
        if prev is not None:
            # P9 D14: nothing an approval covers carries to the next version
            authorization.supersede_for(tx, actor=actor, plan_id=prev.entity.id,
                                        replaced_by=p.plan_version)
        if m.entity.planning_blocked is not None:
            tx.update(entities.Mission, mission_id, {'planning_blocked': None}, actor=actor)
            self._event(tx, 'mission.updated', Ref('mission', mission_id), actor, m.entity,
                        {'fields': ['planning_blocked'], 'cleared': True, 'plan_id': p.id})
        inferred = None
        if not m.entity.success_criteria:
            inferred = tuple(dict(c, origin='inferred') for c in criteria)
        if inferred and m.entity.state != 'REASONING':
            tx.update(entities.Mission, mission_id, {'success_criteria': inferred}, actor=actor)
            self._event(tx, 'mission.updated', Ref('mission', mission_id), actor, m.entity,
                        {'fields': ['success_criteria']})
        if m.entity.state == 'REASONING':
            self.missions.reasoned(tx, actor=actor, mission_id=mission_id,
                                   reason='plan v%d proposed' % p.plan_version,
                                   success_criteria=inferred)
        # the decision on THIS plan: auto-approved, or asked (the budget was
        # judged above, on the plan it replaces — never again on this one)
        try:
            decided = self.missions.fire(tx, actor=actor, mission_id=mission_id,
                                         trigger='plan_auto_approved',
                                         reason='plan v%d approved within policy' % p.plan_version)
        except lifecycle.GuardFailed as e:
            decided = self.missions.fire(tx, actor=actor, mission_id=mission_id,
                                         trigger='plan_needs_approval', reason=e.result.reason)
        return {'plan_id': p.id, 'plan_version': p.plan_version, 'digest': p.digest,
                'mission': decided}

    def edit_plan(self, tx, *, actor, plan_id, tasks, expected_version=None):
        """A person's edit of the plan awaiting them (P19 S2, p19-design-gate
        B4): only the mission's plan in force, only while the mission is
        APPROVAL_REQUIRED. *tasks* is the whole list in the planner's task
        shape, labelled by the editor; Core keys them t1…tN in that order, as
        it keys a planner's. The mission is sent back (`request_changes`) and
        the edit proposed as the next version in this one transaction, so the
        validator, the supersession of approvals (P9 D14) and the plan gate run
        as for the planner's — an edit that needs approval asks again — with the
        person as its author and no planner provenance. The version keeps the
        lists of the one it replaces; its coverage is its own tasks'."""
        who = authorization._principal(tx, actor, 'approve')
        row = lifecycle.load(tx, entities.Plan, plan_id)
        lifecycle.check_expected(plan_id, expected_version, row.version)
        prev = row.entity
        m = lifecycle.load(tx, entities.Mission, prev.mission_id)
        _require('mission', m, ('APPROVAL_REQUIRED',), 'edit_plan')
        if prev.state != 'PROPOSED' or active_plan(tx.conn, prev.mission_id).entity.id != prev.id:
            raise lifecycle.IllegalTrigger('plan', prev.state, 'edit_plan',
                                           'only the plan in force is edited')
        # Core's serialisation edges are derived again, never kept as the person's
        added = {(s['task'], s['after']) for s in prev.serialised}
        specs = [dict(t, depends_on=[d for d in t.get('depends_on') or ()
                                     if (t.get('key'), d) not in added]) for t in tasks]
        explicit = planner.explicit_handles(prev.inputs)
        labels = {t.get('key') for t in specs}
        # an input is a dependency too: the order and the cycle check read both
        specs = [dict(t, depends_on=list(dict.fromkeys(list(t['depends_on']) + [
                      x for x in (i.get('from_task') for i in t.get('inputs') or ())
                      if x in labels and x != t.get('key')]))) for t in specs]
        found = validate.problems(specs, criteria=m.entity.success_criteria, explicit=explicit)
        found += ['task %s takes an input from %s, which is not in the plan' % (t['key'], x)
                  for t in specs for x in (i.get('from_task') for i in t.get('inputs') or ())
                  if x is not None and x not in labels]
        found += ['task %s takes an input from itself' % t.get('key') for t in specs
                  for x in (i.get('from_task') for i in t.get('inputs') or ())
                  if x is not None and x == t.get('key')]
        if found:                   # what the version's `ready` guard would refuse
            raise lifecycle.GuardFailed('plan', 'DRAFT', 'PROPOSED', 'ready', guards.GuardResult(
                'ready', False, 'the plan is not valid: %s' % '; '.join(found)))
        specs = validate.order(specs)
        key = {t['key']: 't%d' % i for i, t in enumerate(specs, 1)}
        specs = [dict(t, key=key[t['key']], depends_on=[key[d] for d in t['depends_on']],
                      inputs=[dict(x, from_task=key[x['from_task']])
                              if x.get('from_task') is not None else x
                              for x in t.get('inputs') or ()]) for t in specs]
        self.missions.request_changes(tx, actor=actor, mission_id=prev.mission_id,
                                      reason='plan v%d edited by %s' % (prev.plan_version, who.id))
        fresh = record_context_package(tx, actor=actor, subject_kind='mission',
                                       subject_id=prev.mission_id)
        out = self.propose_plan(
            tx, actor=actor, mission_id=prev.mission_id, explicit=explicit, edited_by=who.id,
            context_package_id=fresh.id,
            plan=dict({k: getattr(prev, k) for k in _PLAN_LISTS + ('summary', 'rollback')},
                      tasks=specs, coverage=planner.coverage(prev.inputs, specs)))
        return dict(out, changed=True)

    def replan_budget_spent(self, tx, *, actor, mission_id):
        """REPLANNING -> BLOCKED if the replan budget is spent (judged on the plan
        in force); None, writing nothing, while replans remain."""
        try:
            return self.missions.fire(tx, actor=actor, mission_id=mission_id,
                                      trigger='replan_budget_exhausted',
                                      reason='no replan left for this mission')
        except lifecycle.GuardFailed:
            return None

    # ── tasks ──

    def ready_tasks(self, tx, *, actor, mission_id):
        """PENDING tasks of the plan in force whose dependencies are done -> READY. A
        dependency that ran in a worktree is done once its result is on the mission branch
        (or was given up): the task forks from there and must see it (p13-design-gate §12.1)."""
        m = lifecycle.load(tx, entities.Mission, mission_id)
        _require('mission', m, ('EXECUTING',), 'ready_tasks')
        tasks = tx.where(entities.Task, plan_id=active_plan(tx.conn, mission_id).entity.id)
        done = {r.entity.key for r in tasks if r.entity.state in DONE
                and r.entity.integration_state in (None, 'MERGED', 'ABANDONED')}
        # Q438: what follows a cancelled task never runs, so it is cancelled too and named
        # to the person with it; left PENDING it would hold the mission silently
        gone, cancelled = {r.entity.key for r in tasks if r.entity.state == 'CANCELLED'}, []
        while True:
            more = [r.entity for r in tasks if r.entity.state == 'PENDING'
                    and r.entity.key not in gone and gone.intersection(r.entity.depends_on)]
            if not more:
                break
            for t in more:
                self._fire(tx, entities.Task, t.id, 'cancel', actor,
                           'a task it depends on was cancelled')
                gone.add(t.key)
                cancelled.append(t.id)
        ready = [r.entity.id for r in tasks if r.entity.state == 'PENDING'
                 and r.entity.key not in gone and set(r.entity.depends_on) <= done]
        for tid in ready:
            self._fire(tx, entities.Task, tid, 'deps_satisfied', actor, 'dependencies done')
        # a task routing blocked blocked its mission too (P10): the mission is
        # EXECUTING again only because it was resumed, so the task routes again
        blocked = [r.entity.id for r in tasks if r.entity.state == 'BLOCKED']
        for tid in blocked:
            self._fire(tx, entities.Task, tid, 'unblock', actor,
                       'the mission was resumed: routing again')
        return {'ready': ready + blocked, 'cancelled': cancelled}

    def cancel_task(self, tx, *, actor, task_id, reason=None, expected_version=None,
                    step_up=None):
        """Q444: the person drops one task of the plan in force. No process is ended
        here, so a running task is refused. What depends on it is `ready_tasks`'s (Q438);
        the result without it is theirs to accept. As the mission's cancel (Q139),
        nothing brings the work back, so a paired client proves its PIN."""
        if actor.kind != 'user_device':
            raise authorization.NotPermitted('only a user device cancels a task')
        t = lifecycle.load(tx, entities.Task, task_id).entity
        m = lifecycle.load(tx, entities.Mission, t.mission_id).entity
        plan = active_plan(tx.conn, m.id).entity
        why = ('the mission has ended' if m.state in ENDED_MISSION else
               'its plan is not in force' if t.plan_id != plan.id
               or plan.state in ('REJECTED', 'SUPERSEDED') else
               _UNCANCELLABLE.get(t.state))
        if why is not None:
            # a guard, not IllegalTrigger: only a guard's reason reaches a client
            raise lifecycle.GuardFailed('task', t.state, 'CANCELLED', 'cancel',
                                        guards.GuardResult('cancellable', False, why))
        if not authorization._step_up_valid(tx, actor, step_up):
            raise lifecycle.GuardFailed('task', t.state, 'CANCELLED', 'cancel', guards.GuardResult(
                'step_up', False, 'cancelling a task needs a valid step-up proof'))
        said = 'cancelled by the user' + (': %s' % reason if reason else '')
        row, _e = lifecycle.fire(tx, entities.Task, task_id, 'cancel', actor=actor,
                                 reason=said, expected_version=expected_version)
        authorization.withdraw(tx, actor=actor, mission_id=m.id, task_id=task_id,
                               reason='its task was %s' % said)
        return {'task_id': task_id, 'state': row.entity.state}

    def dispatch_task(self, tx, *, actor, task_id, now=None):
        """READY -> ROUTING -> RUNNING and a new Execution in INTENT, committed
        before any process exists (state-machines §4). Refused with
        PolicyDenied, writing nothing, when the policy DENIES an action class
        of the task. No eligible resource -> the task is BLOCKED, unless a
        harness it could run on only cannot start now (O7's breaker, T-106): then
        it stays READY, and the engine routes it again at the decision's
        `unblock_at`."""
        t = lifecycle.load(tx, entities.Task, task_id).entity
        m = lifecycle.load(tx, entities.Mission, t.mission_id).entity
        if m.state != 'EXECUTING':
            raise lifecycle.IllegalTrigger('task', t.state, 'dispatch',
                                           'the mission is %s, not EXECUTING' % m.state)
        plan = active_plan(tx.conn, m.id).entity
        if t.plan_id != plan.id:
            raise lifecycle.IllegalTrigger('task', t.state, 'dispatch',
                                           'the task belongs to a superseded plan')
        auth = authorization.check_dispatch(tx, actor=actor, policy=self.policy,
                                            missions=self.missions, mission=m, plan=plan, task=t)
        if auth['outcome'] != 'covered':
            return {'task_id': task_id, 'execution_id': None, 'state': t.state,
                    'authorization': auth}
        # P10: only an authorised task reaches the router, which checks that
        # authorisation again and records its decision in this transaction
        route = self.router.route(Ref('task', task_id), time.time() if now is None else now,
                                  tx=tx, actor=actor, authorization=auth, mission=m,
                                  plan=plan, task=t)
        result = route.result or ('selected' if route.selected else 'blocked')
        rd = route.id if route.decided_by == 'router' else None
        if result == 'blocked' and route.unblock_at and any(
                c.get('eliminated_at_step') == 'breaker' for c in route.candidates):
            return {'task_id': task_id, 'execution_id': None, 'state': t.state,
                    'route_decision_id': rd, 'unblock_at': route.unblock_at}
        self._fire(tx, entities.Task, task_id, 'dispatch', actor, 'dispatched')
        if result == 'ask':
            self._fire(tx, entities.Task, task_id, 'route_needs_approval', actor,
                       route.explanation)
            a, _new = resources.request_route(tx, actor=actor, mission=m, plan=plan,
                                              task=t, route=route)
            self.missions._fire(tx, m.id, 'block', actor=actor,
                                reason='waiting for your approval to run task %s on %s '
                                '(approval %s)' % (t.key, route.account_id or route.account_ref,
                                                   a.id))
            return {'task_id': task_id, 'execution_id': None, 'state': 'AWAITING_APPROVAL',
                    'route_decision_id': rd, 'approval_id': a.id}
        if result == 'blocked':
            why = route.explanation or 'no eligible resource'
            self._fire(tx, entities.Task, task_id, 'no_eligible_resource', actor, why)
            self.missions._fire(tx, m.id, 'block', actor=actor, reason=why)
            return {'task_id': task_id, 'execution_id': None, 'state': 'BLOCKED',
                    'route_decision_id': rd}
        self._fire(tx, entities.Task, task_id, 'routed', actor,
                   route.explanation or 'routed to %s' % route.selected)
        return new_execution(tx, actor, m, plan, t, route, auth, rd)

    # ── executions: the P3.5 entry points, over P11's one implementation ──

    def record_spawn(self, tx, *, actor, execution_id, pid, create_time):
        """INTENT -> STARTING: the process exists. The P3.5 call, for a caller
        that spawned without `executions.prepare_process` (a test that reports
        the process itself): it is process 1 of the execution."""
        from . import executions
        e = lifecycle.load(tx, entities.Execution, execution_id).entity
        if e.process_seq == 0:
            tx.update(entities.Execution, e.id, {'process_seq': 1}, actor=actor)
        return executions.record_process(tx, actor=actor, execution_id=execution_id, pid=pid,
                                         create_time=create_time, process_seq=1)

    def record_exit(self, tx, *, actor, execution_id, exit_reason, exit_code, summary='',
                    output=True, usage=None, usage_total=False):
        """The process exited (`executions.record_end`): ENDED_OK sends the task
        to VERIFYING — never to SUCCEEDED. A second report of the same end is an
        invalid transition: nothing changes."""
        from . import executions
        if exit_reason not in ('ok', 'error'):
            raise ValueError('exit_reason is ok or error, not %r' % (exit_reason,))
        if exit_reason == 'error' and not (exit_code is None or type(exit_code) is int):
            raise ValueError('an error exit code is an integer, not %r' % (exit_code,))
        code = 0 if exit_reason == 'ok' else (exit_code if exit_code not in (0, None) else 1)
        return executions.record_end(tx, actor=actor, execution_id=execution_id,
                                     exit_code=code, summary=summary, usage=usage,
                                     output=output, usage_total=usage_total)

    # ── verification and review ──

    def _verify(self, tx, actor, mission, v, verdict):
        if verdict not in _VERDICT:
            raise ValueError('a verdict is PASSED or FAILED, not %r' % (verdict,))
        tx.insert(v, actor=actor)
        self._event(tx, 'verification.created', Ref('verification', v.id), actor, mission,
                    {'subject': {'kind': v.subject.kind, 'id': v.subject.id},
                     'criterion': v.criterion, 'plan_id': v.plan_id})
        self._fire(tx, entities.Verification, v.id, 'start', actor, 'verifier %s' % v.verifier)
        return self._fire(tx, entities.Verification, v.id, _VERDICT[verdict], actor,
                          'verifier %s: %s' % (v.verifier, verdict)).entity

    def record_task_verification(self, tx, *, actor, task_id, verdict, verifier,
                                 independent=False, criteria=()):
        """A VERIFYING task's checks, recorded with its move and settled by
        verification.settle_task: SUCCEEDED when they pass and `criteria`
        (`[{index, result}]`) covers every acceptance criterion (answer 214);
        otherwise a retry (a new execution) or FAILED."""
        t = lifecycle.load(tx, entities.Task, task_id)
        _require('task', t, ('VERIFYING',), 'record_task_verification')
        t = t.entity
        m = lifecycle.load(tx, entities.Mission, t.mission_id).entity
        e = verified_execution(tx.conn, t)
        v = self._verify(tx, actor, m, entities.Verification(
            id=ids.new_id('verification'), subject=Ref('task', task_id), verifier=verifier,
            independent=independent, plan_id=t.plan_id, criteria=tuple(criteria),
            execution_id=e.id if e else None), verdict)
        state = settle_task(tx, actor=actor, task_id=task_id)['state']
        return {'task_id': task_id, 'state': state, 'verification_id': v.id}

    def verify_mission(self, tx, *, actor, mission_id, verdicts):
        """A VERIFYING mission's automatic criteria — `verdicts` is
        `[{criterion, verdict, verifier}]`, one per automatic criterion — each
        recorded as a Verification of the plan in force, then the mission's P3
        `advance` in the same transaction: `verification_failed`,
        `awaiting_human_acceptance` or `verified`, judged on exactly these rows."""
        m = lifecycle.load(tx, entities.Mission, mission_id)
        _require('mission', m, ('VERIFYING',), 'verify_mission')
        m = m.entity
        auto = {i for i, c in enumerate(m.success_criteria) if c['check'] == 'automatic'}
        if sorted(v['criterion'] for v in verdicts) != sorted(auto):
            raise ValueError('verdicts must cover each automatic criterion once: %s'
                             % sorted(auto))
        plan_id = active_plan(tx.conn, mission_id).entity.id
        made = [self._verify(tx, actor, m, entities.Verification(
            id=ids.new_id('verification'), subject=Ref('mission', mission_id),
            verifier=v['verifier'], plan_id=plan_id, criterion=v['criterion']),
            v['verdict']).id for v in verdicts]
        return {'verifications': made,
                'mission': self.missions.advance(tx, actor=actor, mission_id=mission_id)}

    def record_review(self, tx, *, actor, mission_id, verdict, reviewer, independent=False):
        """A REVIEWING mission's review, recorded with the mission's response:
        `accept` -> COMPLETED through the P3 `accept`; `changes_requested` ->
        REPLANNING; `reject` leaves the mission in REVIEWING (the mission
        machine has no edge for it) for a human to decide. Review is not
        verification: REVIEWING is reachable only through `verified`."""
        m = lifecycle.load(tx, entities.Mission, mission_id)
        _require('mission', m, ('REVIEWING',), 'record_review')
        if verdict not in _REVIEW:
            raise ValueError('a review verdict is accept, changes_requested or reject')
        r = entities.Review(id=ids.new_id('review'), mission_id=mission_id, reviewer=reviewer,
                            independent=independent,
                            principal_id=actor.id if actor.kind == 'user_device' else None,
                            plan_id=active_plan(tx.conn, mission_id).entity.id)
        tx.insert(r, actor=actor)
        self._event(tx, 'review.requested', Ref('review', r.id), actor, m.entity,
                    {'mission_id': mission_id, 'plan_id': r.plan_id})
        self._fire(tx, entities.Review, r.id, 'start', actor, 'reviewer %s' % reviewer)
        self._fire(tx, entities.Review, r.id, _REVIEW[verdict], actor,
                   'reviewer %s: %s' % (reviewer, verdict), {'verdict': verdict})
        reason = 'review %s: %s' % (r.id, verdict)
        out, held = None, []
        # as verification.record_review: with a task cancelled the person decides (Q438)
        waits = actor.kind != 'user_device' and bool(cancelled_tasks(tx.conn, r.plan_id))
        if verdict == 'accept':
            # fyq1617 (as verification.record_review, Q321): the accept guard refuses while a
            # hand-back is open, and that refusal would roll the review back; the review stands
            # and the verification worker's `_accept_due` makes the accept after the waiver
            held = [{'execution_id': x, 'report_status': s}
                    for x, s in open_handbacks(tx.conn, r.plan_id)]
            if not held and not waits:
                out = self.missions.accept(tx, actor=actor, mission_id=mission_id, reason=reason)
        elif verdict == 'changes_requested' and not waits:
            out = self.missions.request_changes(tx, actor=actor, mission_id=mission_id,
                                                reason=reason)
        return {'review_id': r.id, 'verdict': verdict, 'mission': out, 'held': held}
