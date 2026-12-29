"""T-1507: gap probes for archeus/core/application/resources.py's request_route and the
adapter lookup behind probe, with every seam faked.

Probes already pinned by test_gaps_core_application_resources.py (probe's skip of an
adapter with no authenticate, its exception and empty-detail answers) and the task-
lifetime approval tests are not repeated. request_route is reached by an integration
leak sweep only, so its branches are not covered at unit level.
"""

import hashlib
from types import SimpleNamespace

from archeus.core.application import authorization as A
from archeus.core.application import resources as R
from archeus.core.domain import actions, ids
from archeus.core.domain.values import Ref


NOW = '2026-11-14T12:00:00Z'
ACTOR = Ref('user_device', ids.new_id('principal'))
TASK = ids.new_id('task')
PLAN = ids.new_id('plan')
MISSION = ids.new_id('mission')
PD = ids.new_id('policy_decision')
WS = ids.new_id('workspace')
PJ = ids.new_id('project')


class _Tx:
    def __init__(self):
        self.conn = None
        self.now = NOW
        self.inserted = []
        self.events = []

    def insert(self, entity, actor=None):
        self.inserted.append((entity, actor))

    def append(self, event):
        self.events.append(event)


def _world(account_id='acc-1', account_ref=None):
    plan = SimpleNamespace(id=PLAN, plan_version=3, digest='DIG')
    task = SimpleNamespace(id=TASK, key='T-9', title='Ship it')
    mission = SimpleNamespace(id=MISSION, title='Mission', workspace_id=WS, project_id=PJ)
    route = SimpleNamespace(id='RD1', harness_id='claude', account_id=account_id,
                            account_ref=account_ref, explanation='the fallback',
                            policy_decision_id=PD)
    return plan, task, mission, route


def _seams(monkeypatch, live=None):
    monkeypatch.setattr(A, 'bind', lambda plan, task: 'BIND-%s' % task.id)
    monkeypatch.setattr(A, 'user_rules', lambda conn: [])
    monkeypatch.setattr(A, 'live_approval', lambda conn, h: live)
    hashed = []

    def action_hash(kind, bind, items):
        hashed.append((kind, bind, items))
        return hashlib.sha256(repr((kind, bind, items)).encode()).hexdigest()
    monkeypatch.setattr(actions, 'action_hash', action_hash)
    return hashed


def test_a_live_approval_with_the_same_action_hash_is_returned_and_nothing_is_written(
        monkeypatch):
    """resources.py:681-683: a live approval for the same action hash, asked under the
    current policy version, is returned as (entity, False), with no insert and no event.
    The fake row carries the policy version and step-up a current ask writes (fyq310)."""
    existing = SimpleNamespace(policy_version=A.policy_version([]), step_up=False)
    _seams(monkeypatch, live=SimpleNamespace(entity=existing))
    plan, task, mission, route = _world()
    tx = _Tx()
    assert R.request_route(tx, actor=ACTOR, mission=mission, plan=plan, task=task,
                           route=route) == (existing, False)
    assert tx.inserted == [] and tx.events == []


def test_the_action_hash_binds_the_route_kind_the_task_and_the_account(monkeypatch):
    """resources.py:678-680: the hash is over the 'route' kind, A.bind(plan, task) and one
    item naming the task key, the harness and the account; another account gives another
    hash."""
    hashed = _seams(monkeypatch)
    plan, task, mission, route = _world(account_id='acc-1')
    R.request_route(_Tx(), actor=ACTOR, mission=mission, plan=plan, task=task, route=route)
    other = SimpleNamespace(**dict(vars(route), account_id='acc-2'))
    R.request_route(_Tx(), actor=ACTOR, mission=mission, plan=plan, task=task, route=other)
    assert hashed[0] == ('route', 'BIND-%s' % TASK, [{'task': 'T-9',
                                                'resource': {'harness': 'claude',
                                                             'account': 'acc-1'}}])
    assert hashed[0][0:2] == hashed[1][0:2] and hashed[0][2] != hashed[1][2]


def test_a_route_without_an_account_id_is_keyed_by_its_account_ref(monkeypatch):
    """resources.py:678: the key is route.account_id, else route.account_ref; the ref names
    the account in the items and in what is presented."""
    _seams(monkeypatch)
    plan, task, mission, route = _world(account_id=None, account_ref='ref-7')
    tx = _Tx()
    approval, new = R.request_route(tx, actor=ACTOR, mission=mission, plan=plan, task=task,
                                    route=route)
    assert new is True
    assert approval.items[0]['resource']['account'] == 'ref-7'
    assert approval.presented['what'][0]['account'] == 'ref-7'
    assert approval.presented['consequences']['approve'] == 'the task runs on ref-7'


def test_a_new_route_approval_is_bound_to_the_task_plan_version_and_its_ttl(monkeypatch):
    """resources.py:684-700: the new Approval is kind 'route' on the task, copies the plan
    version and digest, expires at tx.now plus ROUTE_TTL, and carries the route's policy
    decision."""
    _seams(monkeypatch)
    plan, task, mission, route = _world()
    tx = _Tx()
    approval, new = R.request_route(tx, actor=ACTOR, mission=mission, plan=plan, task=task,
                                    route=route)
    assert new is True
    assert (approval.kind, approval.subject.kind, approval.subject.id) == ('route', 'task', TASK)
    assert (approval.plan_version, approval.plan_digest, approval.task_id) == (3, 'DIG', TASK)
    assert approval.expires_at == A._plus(NOW, R.ROUTE_TTL) == '2026-11-15T12:00:00.000Z'
    assert approval.policy_decision_id == PD


def test_the_presented_scope_and_consequences_name_this_task_and_account(monkeypatch):
    """resources.py:688-698: the scope is this task of this plan version on this account;
    approve names the account, reject leaves the task blocked; reusable is task-lifetime."""
    _seams(monkeypatch)
    plan, task, mission, route = _world()
    approval, _ = R.request_route(_Tx(), actor=ACTOR, mission=mission, plan=plan, task=task,
                                  route=route)
    assert approval.presented['scope'] == 'this task of this plan version, on this account'
    assert approval.presented['consequences'] == {
        'approve': 'the task runs on acc-1',
        'reject': 'the task stays blocked for you to resume or cancel'}
    assert approval.presented['reusable'] == 'task-lifetime'


def test_the_request_is_inserted_by_the_actor_and_announced_as_approval_requested(monkeypatch):
    """resources.py:701-705: the row is inserted for the actor and an approval.requested
    event follows with step_up False, the expiry and the mission's workspace and project."""
    _seams(monkeypatch)
    plan, task, mission, route = _world()
    tx = _Tx()
    approval, _ = R.request_route(tx, actor=ACTOR, mission=mission, plan=plan, task=task,
                                  route=route)
    assert tx.inserted == [(approval, ACTOR)]
    (ev,) = tx.events
    assert ev.type == 'approval.requested'
    assert ev.payload['step_up'] is False
    assert ev.payload['expires_at'] == approval.expires_at
    assert ev.payload['action_hash'] == approval.action_hash
    assert (ev.workspace, ev.project) == (WS, PJ)


def test_the_adapters_for_a_harness_are_the_registry_entry_then_the_matching_callers(
        monkeypatch):
    """resources.py:716-721: _adapters returns the registry adapter whose id is the harness,
    followed by every caller whose id matches, in that order and no others."""
    reg_claude = SimpleNamespace(id='claude')
    caller_claude = SimpleNamespace(id='claude')
    caller_other = SimpleNamespace(id='codex')
    registry = SimpleNamespace(
        ids=lambda: ['claude', 'codex'],
        get=lambda i: reg_claude if i == 'claude' else SimpleNamespace(id=i))
    service = R.Resources(registry=registry, callers=[caller_other, caller_claude])
    assert service._adapters('claude') == [reg_claude, caller_claude]
    assert service._adapters('nobody') == []
