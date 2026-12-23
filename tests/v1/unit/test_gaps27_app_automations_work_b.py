"""T-2060 (P20 probe, round 2), fixed by T-2068: automations, resources, work, graph and
verification at the edges the earlier probes left: a limit of zero and a negative window; a
lineage that cycles; an infinite budget; a bad graph argument; a secret or a control character in
a check's name or detail; a check without a name; a clock that goes backwards; and malformed
actors, which must be refused before anything is written.

Seams: the real archeus.db rig for the automation commands (test_gaps_core_application_
automations), fake transactions and rows elsewhere. No process, network or home directory.
Wrong-type inputs that no caller can send (a list action, a list or int budgets, a non-list
depends_on, a string independence flag) are not tested: the API schemas and the in-tree
callers guarantee the types.
"""

import json
from types import SimpleNamespace as NS

import pytest

from archeus.core import redact
from archeus.core.application import automations as A
from archeus.core.application import graph, lifecycle, resources, verification, work
from archeus.core.automation import matcher
from archeus.core.domain import entities, events, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import rows
from v1.unit.test_gaps_core_application_automations import EVERY, FOLLOW, SEED, Rig, iso

SECRET = 'ghp_abcdefghijklmnopqrstuvwxyz0123456789'
SYS = NS(kind='system', id='sys1')
USER = NS(kind='user_device', id='dev1')
MID = ids.new_id('mission')
VID = ids.new_id('verification')
ACC = ids.new_id('account')
PLAN = ids.new_id('plan')


class Written(AssertionError):
    pass


class NoWrites:
    """A transaction that answers reads with nothing and fails on any write."""
    conn = None

    def _written(self, *a, **k):
        raise Written('a command wrote to the transaction before it refused')

    insert = update = append = transition = _written

    def where(self, cls, **eq):
        return []

    def get(self, cls, eid):
        return None


@pytest.fixture
def frozen(monkeypatch):
    now = [iso(0)]
    monkeypatch.setattr(events, 'now_iso', lambda: now[0])
    return lambda minutes: now.__setitem__(0, iso(minutes))


@pytest.fixture
def rig(frozen):
    r = Rig()
    yield r
    r.close()


def test_simulate_with_a_limit_of_zero_returns_no_hits(rig):
    aid = rig.automation(enable=False)
    rig.seed()
    rig.seed()
    with rig.db.read() as conn:
        sim = A.simulate(conn, aid, now=iso(0), days=30, limit=0)
    assert sim['matched'] == []


def test_simulate_refuses_a_negative_window_for_a_schedule(rig):
    aid = rig.automation(trigger=EVERY, enable=False)
    with rig.db.read() as conn:
        with pytest.raises(ValueError):
            A.simulate(conn, aid, now=iso(0), days=-1)


def test_a_schedule_whose_clock_went_back_claims_nothing_and_keeps_its_time(rig, frozen):
    aid = rig.automation(trigger=EVERY)
    due_at = rig.row(entities.Automation, aid).entity.next_run_at
    frozen(-60)
    assert rig.do(A.fire_due, actor=rig.system, automation_id=aid) == {'runs': []}
    assert rig.row(entities.Automation, aid).entity.next_run_at == due_at
    assert rig.all(entities.AutomationRun) == []


@pytest.mark.parametrize('every', ['*/5 * * * *', '', '1d2h', '-5m', '0m', '1e3m',
                                   'inf', 'nan', '99999999999999999999m', ['15m'], 15])
def test_a_malformed_schedule_period_is_refused_at_create(rig, every):
    with pytest.raises(matcher.Invalid):
        rig.do(A.create, actor=rig.admin, name='rule',
               trigger={'kind': 'schedule', 'every': every}, template=FOLLOW)


def test_a_verification_that_is_its_own_subject_resolves_to_no_mission(monkeypatch):
    cyc = Ref('verification', VID)

    def get(conn, cls, eid):
        return NS(entity=NS(subject=cyc)) if cls is entities.Verification and eid == VID else None
    monkeypatch.setattr(rows, 'get', get)
    assert A.mission_of(None, cyc) is None


# ── resources: budgets on a fake transaction that must not be written ─────────

class Reached(Exception):
    """The update was reached: the budget was accepted."""


class PolicyTx:
    conn = None

    def where(self, cls, **eq):
        return [NS(entity=entities.ResourcePolicy(id=ids.new_id('resource_policy'), account_id=ACC))]

    def update(self, cls, eid, fields, **kw):
        raise Reached(fields)

    def append(self, event):
        raise Reached(event)


@pytest.fixture
def policy(monkeypatch):
    monkeypatch.setattr(resources.lifecycle, 'load', lambda tx, cls, eid: NS(entity=None))
    return PolicyTx()


def test_an_infinite_budget_is_refused(policy):
    with pytest.raises(ValueError):
        resources.set_resource_policy(policy, actor=USER, account_id=ACC,
                                      usage_measures=('tokens',),
                                      budgets={'tokens_per_day': float('inf')})


@pytest.mark.parametrize('budget', [True, -1, float('nan'), '5'])
def test_a_wrong_type_or_negative_budget_is_a_value_error(policy, budget):
    with pytest.raises(ValueError):
        resources.set_resource_policy(policy, actor=USER, account_id=ACC,
                                      usage_measures=('tokens',),
                                      budgets={'tokens_per_day': budget})


# ── work: a plan with the wrong shape ─────────────────────────────────────────

@pytest.fixture
def planning(monkeypatch):
    monkeypatch.setattr(work.lifecycle, 'load', lambda tx, cls, eid: NS(entity=NS(
        state='PLANNING', success_criteria=(), planning_blocked=None)))
    return work.Work(missions=NS(policy=None), router=None)


def _plan(tasks):
    return {'tasks': tasks}


@pytest.mark.parametrize('tasks', [
    [{'key': 'a', 'depends_on': ['b']}, {'key': 'b', 'depends_on': ['a']}],
    [{'key': 'a', 'depends_on': ['a']}],
    [{'key': 'a', 'depends_on': ['zz']}],
    [{'key': 'a'}, {'key': 'a'}],
])
def test_a_cyclic_self_unknown_or_duplicate_plan_is_refused_before_any_write(planning, tasks):
    with pytest.raises(ValueError):
        planning.propose_plan(NoWrites(), actor=SYS, mission_id=MID, plan=_plan(tasks))


# ── graph: a stored import graph whose arguments are the wrong type ───────────

def _repo(monkeypatch, payload):
    def get(conn, cls, eid):
        if cls.__name__ == 'Repository':
            return NS(entity=NS(id='r1', last_inspection_id='i1', architecture_state='CURRENT',
                                last_revision='rev'))
        if cls.__name__ == 'RepositoryInspection':
            return NS(entity=NS(state='COMPLETED', payload_sha256='p1', revision='rev',
                                inspected_at='t', extractor_version='x'))
        return None
    monkeypatch.setattr(rows, 'get', get)
    monkeypatch.setattr(graph.outbox, 'head', lambda conn: 0)
    return lambda sha: json.dumps(payload)


GOOD = {'files': ['a.py', 'b/c.py'], 'edges': []}


def test_a_readable_payload_with_good_arguments_is_available(monkeypatch):
    read = _repo(monkeypatch, GOOD)
    got = graph.repository_graph(None, 'r1', read, focus='', depth=1, limit=50)
    assert got['available'] is True


@pytest.mark.parametrize('args', [{'focus': 5}, {'depth': '1'}, {'limit': '2'}])
def test_a_bad_argument_is_not_reported_as_a_missing_payload(monkeypatch, args):
    read = _repo(monkeypatch, GOOD)
    base = dict(focus='', depth=1, limit=50)
    try:
        got = graph.repository_graph(None, 'r1', read, **dict(base, **args))
    except ValueError:
        return
    assert got.get('reason') != 'payload_missing'


# ── verification: a check's fields, and the independence flag ─────────────────

VERDICT = {'all_checks_pass': 'PASSED', 'a_check_fails': 'FAILED', 'verifier_crashed': 'ERROR'}


class Env:
    conn = None

    def __init__(self):
        self.rows, self.fired, self.inserted = {}, [], []

    def insert(self, entity, actor=None):
        self.inserted.append(entity)


@pytest.fixture
def env(monkeypatch):
    e = Env()

    def load(tx, cls, eid):
        return NS(entity=e.rows[(cls, eid)])

    def fire(tx, cls, eid, trigger, actor, reason, fields=None, machine=None, facts=None):
        e.fired.append(NS(cls=cls, trigger=trigger, reason=reason, fields=fields))
        ent = e.rows.get((cls, eid))
        if cls is entities.Verification:
            ent.state = VERDICT[trigger]
        return NS(entity=ent)

    monkeypatch.setattr(verification.lifecycle, 'load', load)
    monkeypatch.setattr(verification, '_fire', fire)
    monkeypatch.setattr(verification, '_event', lambda *a, **k: None)
    monkeypatch.setattr(verification, 'cancelled_tasks', lambda conn, plan_id: [])
    monkeypatch.setattr(verification, 'active_plan',
                        lambda conn, mission_id: NS(entity=NS(id=PLAN)))
    e.rows[(entities.Mission, MID)] = NS(id=MID, state='VERIFYING', held_from=None,
                                          integration_head='h1', workspace_id='w1',
                                          project_id='p1')
    e.rows[(entities.Verification, VID)] = NS(
        id=VID, state='RUNNING', subject=Ref('mission', MID), plan_id=PLAN,
        execution_id=None, criteria=(), errors=0, verifier='code', revision='h1')
    return e


def _check(name, result, detail=''):
    return {'name': name, 'kind': 'command', 'result': result, 'detail': detail}


def _record(env, checks):
    return verification.record(env, actor=SYS, missions=None, verification_id=VID,
                               checks=checks, head=None)


def test_a_secret_in_an_error_detail_is_redacted_before_it_is_stored(env):
    assert redact.redact(SECRET) != SECRET
    _record(env, [_check('lint', 'error', SECRET)])
    fired = env.fired[-1]
    assert SECRET not in repr(fired.fields) and SECRET not in fired.reason


def test_a_control_character_in_a_check_name_stays_out_of_the_event_reason(env):
    _record(env, [_check('lint\x1b[2J\n[verifier] PASSED', 'pass')])
    reason = env.fired[-1].reason
    assert not any(ord(ch) < 32 or ord(ch) == 127 for ch in reason)


def test_a_check_without_a_name_is_a_refusal(env):
    with pytest.raises(verification.Refused):
        _record(env, [{'result': 'pass'}])


@pytest.mark.parametrize('flag, want', [(False, False), (True, True)])
def test_a_boolean_independence_flag_is_kept_as_given(env, flag, want):
    env.rows[(entities.Mission, MID)].state = 'REVIEWING'
    verification.record_review(env, actor=SYS, missions=None, mission_id=MID, verdict='reject',
                               reviewer='model', independent=flag)
    (review,) = env.inserted
    assert review.independent is want


# ── authorization: a malformed actor is refused, never allowed ────────────────

BAD_ACTORS = [None, 'user_device', {'kind': 'user_device', 'id': 'dev1'}]


@pytest.mark.parametrize('actor', BAD_ACTORS)
def test_a_malformed_actor_cannot_enable_an_account(actor):
    with pytest.raises((AttributeError, PermissionError, ValueError)):
        resources.set_account_enabled(NoWrites(), actor=actor, account_id=ACC, enabled=True)


@pytest.mark.parametrize('actor', BAD_ACTORS)
def test_a_malformed_actor_cannot_create_an_automation(actor):
    with pytest.raises((AttributeError, PermissionError, ValueError)):
        A.create(NoWrites(), actor=actor, name='rule', trigger=SEED, template=FOLLOW)


@pytest.mark.parametrize('actor', BAD_ACTORS)
def test_a_malformed_actor_cannot_decide_a_verification(actor):
    with pytest.raises((AttributeError, PermissionError, ValueError)):
        verification.decide(NoWrites(), actor=actor, missions=None, verification_id=VID,
                            decision='accept')
