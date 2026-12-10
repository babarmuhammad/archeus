"""T-1580: the own-call snapshot and the authorisation and affinity readers of
archeus/core/application/resources.py, lines 389-470 (call_snapshot, current_authorization,
_affinity). Callers are fakes with the attributes harness_view reads; the preference is a
fake with model_for and harness. The registry, the offers and the terms are faked where a
probe needs them isolated, so no database, clock or network is read (now= is passed).
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import resources
from archeus.core.domain import entities


class Caller:
    def __init__(self, id_, *, installed=True, caps=('headless',), ref=None, default_exc=None,
                 why=None, why_exc=None):
        self.id = id_
        self._installed, self._caps = installed, list(caps)
        self._ref, self._default_exc = ref, default_exc
        self._why, self._why_exc = why, why_exc

    def discover(self):
        return SimpleNamespace(installed=self._installed, version='1.0')

    def capabilities(self, account):
        return SimpleNamespace(capabilities=self._caps, enforcement=None, structured_output=None,
                               efforts=[], models=[], usage_measures=[], models_note=None)

    def default_account(self):
        if self._default_exc:
            raise self._default_exc
        return self._ref

    def why_not(self, ref):
        if self._why_exc:
            raise self._why_exc
        return self._why


def pref(models=None, harness=None):
    models = models or {}
    return SimpleNamespace(model_for=lambda h: models.get(h), harness=harness)


ACCOUNT_REF = SimpleNamespace(account_id='acc_default', home_ref='home-fake')


@pytest.fixture
def isolated(monkeypatch):
    monkeypatch.setattr(resources, '_terms', lambda conn: {})
    monkeypatch.setattr(resources, '_registered', lambda conn, ids, feed, now: ([], {}))
    monkeypatch.setattr(resources, '_account_offers', lambda accounts, callers, hs, conn=None: None)


def snap(callers, preference=None, schema=None, **kw):
    return resources.call_snapshot(None, callers=callers, feed=None,
                                   preference=preference or pref(), purpose='brain',
                                   schema=schema, project_id='p1', min_tier=None,
                                   now=1_700_000_000.0, **kw)


def test_call_snapshot_default_offer_only_without_registered_account(isolated, monkeypatch):
    req, s, _ = snap([Caller('h1', ref=ACCOUNT_REF)])
    assert s['accounts'] == [{
        'id': None, 'ref': 'acc_default', 'home_ref': 'home-fake', 'harness': 'h1',
        'label': 'h1', 'auth_kind': None, 'registered': False, 'health': None, 'why_not': None,
        'policy': None, 'usage': None, 'ledger': None}]

    assert snap([Caller('h1', installed=False, ref=ACCOUNT_REF)])[1]['accounts'] == []
    assert snap([Caller('h1', caps=(), ref=ACCOUNT_REF)])[1]['accounts'] == []

    registered = [{'id': 'acc_r', 'harness': 'h1', 'registered': True}]
    monkeypatch.setattr(resources, '_registered', lambda conn, ids, feed, now: (registered, {}))
    assert snap([Caller('h1', ref=ACCOUNT_REF)])[1]['accounts'] == registered


def test_call_snapshot_adapter_bug_becomes_unusable_account(isolated):
    _, s, _ = snap([Caller('h1', default_exc=RuntimeError('boom'))])
    assert s['accounts'] == [{
        'id': None, 'ref': None, 'home_ref': None, 'harness': 'h1', 'label': 'h1',
        'auth_kind': None, 'registered': False, 'health': None,
        'why_not': 'RuntimeError: boom', 'policy': None, 'usage': None, 'ledger': None}]

    _, s, _ = snap([Caller('h2', ref=ACCOUNT_REF, why_exc=ValueError('bad'))])
    assert s['accounts'][0]['ref'] is None
    assert s['accounts'][0]['why_not'] == 'ValueError: bad'
    assert s['accounts'][0]['registered'] is False


def test_call_snapshot_request_shape(isolated):
    callers = [Caller('h1'), Caller('h2')]
    req, s, _ = snap(callers, pref({'h1': 'm1', 'h2': None}, harness='h1'),
                     forbidden={'h1': {'b', 'a'}, 'h2': set()})
    assert req['models'] == {'h1': 'm1'}
    assert req['preferred'] == {'harnesses': ['h1'], 'accounts': []}
    assert req['forbidden'] == {'h1': ['a', 'b']}
    assert [h['id'] for h in s['harnesses']] == ['h1', 'h2']

    req, _, _ = snap(callers, pref(harness=None))
    assert req['preferred']['harnesses'] == []
    assert req['forbidden'] == {}


def test_call_snapshot_no_tools_and_structured_output(isolated):
    req, _, _ = snap([Caller('h1')], no_tools=True, max_run_s=42)
    assert req['capabilities'] == ['headless', 'no_tools']
    assert req['max_run_s'] == 42
    assert req['structured_output'] is False

    req, _, _ = snap([Caller('h1')])
    assert req['capabilities'] == ['headless']
    assert req['max_run_s'] is None
    req, _, _ = snap([Caller('h1')], schema={'type': 'object'})
    assert req['structured_output'] is True


def test_call_snapshot_source_labels(isolated):
    req, _, _ = snap([Caller('h1')], pref({'h1': 'm1'}, harness='h1'), forbidden={'h1': {'a'}})
    assert set(req['_source']) == set(req) - set(resources.REQ_IDENTITY) - {'_source'}
    assert req['_source']['models'] == 'user_preference'
    assert req['_source']['preferred'] == 'user_preference'
    assert req['_source']['forbidden'] == 'caller'
    assert req['_source']['capabilities'] == 'core'
    assert req['_source']['max_run_s'] == 'core'
    assert not set(req['_source']) & set(resources.REQ_IDENTITY)


def _dec(**kw):
    base = dict(id='pd_1', stage='dispatch', outcome='covered', task_id='t1', plan_id='p1',
                plan_digest='dg', decision='ALLOW', items=[])
    base.update(kw)
    return SimpleNamespace(**base)


@pytest.fixture
def decisions(monkeypatch):
    store = {'get': {}, 'where': []}

    def get(conn, kind, id_):
        d = store['get'].get(id_)
        return None if d is None else SimpleNamespace(entity=d)

    def where(conn, kind, **kw):
        if kind is entities.PolicyDecision:
            return [SimpleNamespace(entity=d) for d in store['where']]
        return []
    monkeypatch.setattr(resources.rows, 'get', get)
    monkeypatch.setattr(resources.rows, 'where', where)
    return store


TASK = SimpleNamespace(id='t1', key='T-1')
PLAN = SimpleNamespace(id='p1', digest='dg')


def test_current_authorization_each_refusal(decisions):
    d = _dec()
    decisions['get'][d.id] = d
    decisions['where'] = [d]
    assert resources.current_authorization(None, TASK, PLAN, 'pd_1') is d

    def refused(policy_id='pd_1', **dec):
        decisions['get'] = {'pd_1': _dec(**dec)} if dec else {'pd_1': d}
        decisions['where'] = [decisions['get']['pd_1']]
        with pytest.raises(resources.NotAuthorised) as err:
            resources.current_authorization(None, TASK, PLAN, policy_id)
        return str(err.value)

    assert refused(policy_id=None) == 'task T-1 has no authorisation to route'
    decisions['get'] = {}
    with pytest.raises(resources.NotAuthorised, match='task T-1 has no authorisation'):
        resources.current_authorization(None, TASK, PLAN, 'pd_missing')
    assert refused(stage='route') == (
        'decision pd_1 does not authorise task T-1 to dispatch (route covered)')
    assert refused(outcome='denied') == (
        'decision pd_1 does not authorise task T-1 to dispatch (dispatch denied)')
    assert refused(task_id='t2') == (
        'decision pd_1 does not authorise task T-1 to dispatch (dispatch covered)')
    assert refused(plan_id='p2') == 'decision pd_1 is for another plan version'
    assert refused(plan_digest='other') == 'decision pd_1 is for another plan version'
    assert refused(decision='DENY') == 'decision pd_1 denies an item of task T-1'
    assert refused(items=[{'decision': 'DENY'}]) == 'decision pd_1 denies an item of task T-1'

    later = _dec(id='pd_2')
    decisions['get'] = {'pd_1': d}
    decisions['where'] = [d, later]
    with pytest.raises(resources.NotAuthorised) as err:
        resources.current_authorization(None, TASK, PLAN, 'pd_1')
    assert str(err.value) == 'decision pd_1 was superseded by pd_2'

    route = _dec(id='pd_3', stage='route')
    decisions['where'] = [d, route]
    assert resources.current_authorization(None, TASK, PLAN, 'pd_1') is d


def _route(id_, created, result='selected', harness='h1', account='acc1', kind='task'):
    return SimpleNamespace(
        entity=SimpleNamespace(id=id_, result=result, harness_id=harness, account_id=account,
                               account_ref=None, subject=SimpleNamespace(kind=kind)),
        created_at=created)


@pytest.fixture
def affinity(monkeypatch):
    store = {'routes': [], 'executions': []}

    def where(conn, kind, **kw):
        if kind is entities.Execution:
            return [SimpleNamespace(entity=e) for e in store['executions']]
        if kind is entities.RouteDecision:
            return store['routes']
        return []
    monkeypatch.setattr(resources.rows, 'where', where)
    return store


def _mission(since=''):
    return SimpleNamespace(id='m1', resource_preferences={'since': since} if since else None)


def test_affinity_dropped_by_since_result_and_stop_reason(affinity):
    affinity['routes'] = [_route('rdA', '2026-03-01T00:00:00Z', harness='h1', account='acc1')]
    assert resources._affinity(None, _mission()) == {'harness': 'h1', 'account': 'acc1'}
    assert resources._affinity(None, _mission('2026-03-05T00:00:00Z')) is None
    assert resources._affinity(None, _mission('2026-02-01T00:00:00Z')) == {
        'harness': 'h1', 'account': 'acc1'}

    affinity['routes'] = [_route('rdA', '2026-03-01T00:00:00Z', result='refused')]
    assert resources._affinity(None, _mission()) is None
    affinity['routes'] = [_route('rdA', '2026-03-01T00:00:00Z', result='fallback',
                                 account=None)]
    affinity['routes'][0].entity.account_ref = 'refX'
    assert resources._affinity(None, _mission()) == {'harness': 'h1', 'account': 'refX'}

    affinity['routes'] = [_route('rdA', '2026-03-01T00:00:00Z', kind='mission')]
    assert resources._affinity(None, _mission()) is None

    affinity['routes'] = [_route('rdA', '2026-03-01T00:00:00Z', harness='h1'),
                          _route('rdB', '2026-03-02T00:00:00Z', harness='h2', result='fallback')]
    assert resources._affinity(None, _mission())['harness'] == 'h2'
    for stop in ('ceiling', 'limit', 'breaker'):
        affinity['executions'] = [SimpleNamespace(route_decision_id='rdB', stop_reason=stop)]
        assert resources._affinity(None, _mission())['harness'] == 'h1'
    affinity['executions'] = [SimpleNamespace(route_decision_id='rdB', stop_reason='done')]
    assert resources._affinity(None, _mission())['harness'] == 'h2'
