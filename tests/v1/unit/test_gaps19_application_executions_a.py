"""T-1612: the resume gate of `resume_checked` (executions.py, the binding, P9's
dispatch coverage, P10's same-harness-and-account check and the refusal each one
ends in), `adopted` on a live and on a LOST execution, and the `Executions`
delegates that bind the missions. A real database under the test's ARCHEUS_HOME;
the policy and the router are scripted, `authorization.check_dispatch` and the
binding are faked in place, and `refuse` is spied on while it runs for real.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.application.work import PolicyDenied
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

NOW = 1770000000.0
SYSTEM = ids.new_id('principal')
POLICY, MISSIONS = 'POLICY', 'MISSIONS'
ACC, ACC2 = ids.new_id('account'), ids.new_id('account')
PD_OLD, PD_NEW = ids.new_id('policy_decision'), ids.new_id('policy_decision')


def _db(*, state='INTENT', harness='fake', account=ACC):
    db = Database.open()
    who = Ref('user_device', ids.new_id('principal'))
    mid, pid, tid, eid = (ids.new_id(k) for k in ('mission', 'plan', 'task', 'execution'))

    def run(tx, **_):
        tx.insert(entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                   objective='o', state='EXECUTING'), actor=who)
        tx.insert(entities.Plan(id=pid, mission_id=mid, state='APPROVED'), actor=who)
        tx.insert(entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                                kind='code_change', state='RUNNING', max_attempts=9),
                  actor=who)
        tx.insert(entities.Execution(id=eid, task_id=tid, mission_id=mid, plan_id=pid,
                                     attempt=1, state=state, harness_id=harness,
                                     account_id=account, policy_decision_id=PD_OLD),
                  actor=who)
        tx.append(new_event('mission.updated', Ref('mission', mid), who, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))

    db.writer.execute(run, {})
    return db, who, {'tid': tid, 'eid': eid}


def _get(db, eid):
    with db.read() as r:
        return rows.get(r, entities.Execution, eid).entity


class Router:
    def __init__(self, result='selected', harness_id='fake', account_id=ACC):
        self.result, self.harness_id, self.account_id = result, harness_id, account_id
        self.calls = []

    def route(self, subject, now, **ctx):
        ctx['tx'].append(new_event('route.decided', Ref('route_decision', ids.new_id('route_decision')),
                                   ctx['actor'],
                                   payload={'result': self.result},
                                   workspace=ids.GLOBAL_WORKSPACE))
        self.calls.append((subject, now, ctx))
        return SimpleNamespace(result=self.result, harness_id=self.harness_id,
                               account_id=self.account_id)


@pytest.fixture
def world(monkeypatch):
    """The gate's seams: a binding that holds unless a test says otherwise, a
    dispatch check that records its calls, refuse spied on through the real one,
    and the side effects a refusal hands on, logged rather than run."""
    st = SimpleNamespace(auth_calls=[], refusals=[], events=[], fires=[])
    st.auth = None

    def check_dispatch(tx, **kw):
        st.auth_calls.append(kw)
        if isinstance(st.auth, Exception):
            raise st.auth
        return st.auth

    real_refuse = X.refuse

    def refuse(tx, **kw):
        st.refusals.append(kw)
        return real_refuse(tx, **kw)

    real_event, real_fire = X._event, X._fire

    def event(tx, type_, e, actor, payload, mission=None):
        st.events.append((type_, payload))
        return real_event(tx, type_, e, actor, payload, mission)

    def fire(tx, e_id, trigger, actor, reason, fields=None):
        st.fires.append((trigger, reason))
        return real_fire(tx, e_id, trigger, actor, reason, fields)

    monkeypatch.setattr(X.authorization, 'check_dispatch', check_dispatch)
    monkeypatch.setattr(X, 'binding', lambda conn, e: None)
    monkeypatch.setattr(X, 'refuse', refuse)
    monkeypatch.setattr(X, '_event', event)
    monkeypatch.setattr(X, '_fire', fire)
    monkeypatch.setattr(X, '_respond', lambda tx, actor, e, why, *a, **kw: {'state': e.state})
    monkeypatch.setattr(X, '_finish', lambda tx, actor, e, facts, session_actor=None: e)
    monkeypatch.setattr(X, '_ledger', lambda *a, **kw: None)
    monkeypatch.setattr(X, '_block', lambda *a, **kw: None)
    monkeypatch.setattr(X, '_spawn_failed', lambda *a, **kw: None)
    from archeus.core.application import queries
    monkeypatch.setattr(queries, 'system_principal', lambda conn: SYSTEM)
    return st


def _resume(db, who, eid, router):
    def run(tx, **_):
        return X.resume_checked(tx, actor=who, policy=POLICY, missions=MISSIONS,
                                router=router, execution_id=eid, now=NOW)
    return db.writer.execute(run, {})


def _covered(pd=PD_NEW):
    return {'outcome': 'covered', 'policy_decision_id': pd}


@pytest.mark.parametrize('outcome', ['stale', 'denied', 'asked'])
def test_resume_refuses_non_covered_outcome(world, outcome):
    db, who, k = _db()
    try:
        world.auth = {'outcome': outcome}
        router = Router()
        out = _resume(db, who, k['eid'], router)
        assert out['refused'] == 'its authorisation no longer covers it (%s)' % outcome
        assert router.calls == []
        assert [r['stop_reason'] for r in world.refusals] == ['binding']
        assert _get(db, k['eid']).state == 'ABANDONED'
    finally:
        db.close()


def test_resume_policy_denied_reason_text(world):
    db, who, k = _db()
    try:
        decision = SimpleNamespace(action=SimpleNamespace(action_class='read'),
                                   reason='no grant')
        world.auth = PolicyDenied(decision, 't')
        router = Router()
        out = _resume(db, who, k['eid'], router)
        assert out['refused'] == ('its authorisation no longer covers it '
                                  '(denied (policy denies read on task t: no grant))')
        assert router.calls == [] and world.refusals[0]['stop_reason'] == 'binding'
    finally:
        db.close()


@pytest.mark.parametrize('result,harness,account,refused', [
    ('blocked', 'fake', ACC, True),
    ('selected', 'fake', ACC2, True),
    ('selected', 'other', ACC, True),
    ('fallback', 'fake', ACC, False),
    ('selected', 'fake', ACC, False),
], ids=['blocked', 'other-account', 'other-harness', 'fallback-same', 'selected-same'])
def test_resume_router_pair_must_match(world, result, harness, account, refused):
    db, who, k = _db()
    try:
        world.auth = _covered()
        out = _resume(db, who, k['eid'], Router(result, harness, account))
        if refused:
            assert out['refused'] == 'the resource router no longer chooses %s' % ACC
            assert world.refusals[0]['stop_reason'] == 'binding'
        else:
            assert out == {'ok': True, 'refused': None}
            assert world.refusals == []
    finally:
        db.close()


def test_resume_binding_failure_skips_gate_and_router(world, monkeypatch):
    db, who, k = _db()
    try:
        monkeypatch.setattr(X, 'binding', lambda conn, e: 'task is not running under this plan')
        router = Router()
        out = _resume(db, who, k['eid'], router)
        assert out['refused'] == 'task is not running under this plan'
        assert world.auth_calls == [] and router.calls == []
        assert world.refusals[0]['reason'] == 'cannot resume: task is not running under this plan'
        assert world.refusals[0]['stop_reason'] == 'binding'
    finally:
        db.close()


def test_covered_resume_records_the_new_decision_and_routes_over_it(world):
    db, who, k = _db()
    try:
        auth = _covered(PD_NEW)
        world.auth = auth
        router = Router()
        out = _resume(db, who, k['eid'], router)
        assert out == {'ok': True, 'refused': None}
        assert _get(db, k['eid']).policy_decision_id == PD_NEW
        ((subject, now, ctx),) = router.calls
        assert subject == Ref('task', k['tid']) and now == NOW
        assert ctx['authorization'] == auth and ctx['actor'] == who
        assert world.refusals == []
    finally:
        db.close()


def test_adopted_running_emits_event_only(world):
    db, who, k = _db(state='RUNNING')
    try:
        def run(tx, **_):
            return X.adopted(tx, actor=who, execution_id=k['eid'], pid=42, offset=7)
        out = db.writer.execute(run, {})
        assert out == {'execution_id': k['eid'], 'state': 'RUNNING'}
        assert world.fires == []
        ((etype, payload),) = world.events
        assert etype == 'execution.adopted'
        assert payload['pid'] == 42 and payload['offset'] == 7
    finally:
        db.close()


def test_adopted_lost_fires_with_pid_reason(world):
    db, who, k = _db(state='LOST')
    try:
        def run(tx, **_):
            return X.adopted(tx, actor=who, execution_id=k['eid'], pid=42, offset=0)
        out = db.writer.execute(run, {})
        assert out['state'] == 'RUNNING'
        assert world.fires == [('adopted', 'the process is alive (pid 42)')]
        assert [t for t, _p in world.events] == ['execution.adopted']
    finally:
        db.close()


def test_executions_delegates_bind_the_missions(monkeypatch):
    seen = {}
    for name in ('stop_execution', 'stop_mission', 'estop'):
        monkeypatch.setattr(X, name, lambda tx, _n=name, **kw: seen.setdefault(_n, kw))
    ex = X.Executions(missions='MISSIONS')
    ex.stop_execution('TX', execution_id='e1')
    ex.stop_mission('TX', mission_id='m1')
    ex.estop('TX')
    assert seen == {'stop_execution': {'execution_id': 'e1', 'missions': 'MISSIONS'},
                    'stop_mission': {'mission_id': 'm1', 'missions': 'MISSIONS'},
                    'estop': {'missions': 'MISSIONS'}}
    with pytest.raises(TypeError):
        ex.stop_execution('TX', execution_id='e1', missions='other')
