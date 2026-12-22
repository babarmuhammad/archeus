"""T-1647: gap probes for archeus/core/verification/worker.py human verification and the
confined retry (363-427). The worker is built without its constructor, as the
test_gaps17 review fixture does: the database reads are scripted by entity kind, every
write goes through a recording _do, and V.uncovered, V.retry, V.start and V.hold are the
real functions reached through the worker's own calls. No database, git, node, network
or subprocess.

Probes not repeated (no test in tests/ names _verify_human, _retry, _retry_confined or
_hold on the worker): all four are new here. The test_gaps17 fixture covers the review
call, not these methods.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import verification as V
from archeus.core.domain import entities
from archeus.core.domain.values import Ref
from archeus.core.verification import worker as W


TASK = SimpleNamespace(id='t1', mission_id='M1', plan_id='P1',
                       acceptance=({'text': 'a0'}, {'text': 'a1'}, {'text': 'a2'}))
MISSION = SimpleNamespace(id='M1', project_id='PR1')
EXECUTION = SimpleNamespace(id='X')


def _ver(vid='v1', *, subject=None, execution_id='X', **kw):
    base = dict(id=vid, subject=subject or Ref('task', 't1'), execution_id=execution_id,
                revision='r1', base_revision='b1', workspace='ws', provenance='pv',
                verifier_version='v', errors=('e1',), verifier='code', checks=())
    base.update(kw)
    return SimpleNamespace(**base)


@pytest.fixture
def w(monkeypatch):
    s = SimpleNamespace(log=[], returns={}, verifications=[], route=None, runs=[])
    objects = {entities.Task: TASK, entities.Mission: MISSION, entities.Execution: EXECUTION}

    def rows_get(conn, kind, id_):
        if kind is entities.Verification:
            return SimpleNamespace(entity=s.current)
        return SimpleNamespace(entity=objects[kind])

    s.current = _ver()

    def rows_list(conn, cls, **eq):
        return [SimpleNamespace(**vars(v)) for v in s.verifications]

    class _Read:
        def __enter__(self):
            return 'CONN'

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(W.rows, 'get', rows_get)
    monkeypatch.setattr(W, '_rows', rows_list)
    monkeypatch.setattr(V, 'uncovered', lambda t, vs: (s.log.append(('uncovered', t, list(vs))),
                                                        {1})[1])

    w = W.VerifyWorker.__new__(W.VerifyWorker)
    w.db = SimpleNamespace(read=lambda: _Read())
    w.missions = 'MISSIONS'
    w.switches = None
    w._do = lambda fn, **kw: (s.log.append((fn, kw)), s.returns.get(fn))[1]
    w._confined_route = lambda m, t, e: s.route
    w._run_confined = lambda vid, errors, *route: s.runs.append((vid, errors, route))
    s.w = w
    return s


def _calls(s, fn):
    return [e[1] for e in s.log if e[0] is fn]


def test_verify_human_starts_only_uncovered_criteria_for_the_first_row(w):
    first = _ver('v1', revision='r1', base_revision='b1', workspace='ws', provenance='pv')
    other_execution = _ver('v2', execution_id='Y')
    other_task = _ver('v3', subject=Ref('task', 'other'))
    w.verifications = [first, other_execution, other_task]
    assert w.w._verify_human('t1', 'X') is True
    unc = [e for e in w.log if e[0] == 'uncovered']
    assert unc and all(e[1] is TASK and [v.id for v in e[2]] == ['v1'] for e in unc)
    kws = _calls(w, V.start)
    assert len(kws) == 1
    kw = kws[0]
    assert kw['subject'] == Ref('task', 't1')
    assert kw['verifier'] == W._HUMAN
    assert kw['execution_id'] == 'X'
    assert (kw['revision'], kw['base_revision'], kw['workspace'], kw['provenance']) == (
        'r1', 'b1', 'ws', 'pv')
    assert kw['criteria'] == [{'text': 'a1', 'index': 1, 'result': 'unknown'}]


def test_retry_not_running_runs_nothing(w):
    w.returns[V.retry] = {'state': 'FAILED'}
    assert w.w._retry('v1') is True
    assert _calls(w, V.retry) == [{'verification_id': 'v1'}]
    assert w.runs == []
    assert [f for f, _ in w.log] == [V.retry]


def test_retry_delegates_confined_rows_before_retry(w):
    w.current = _ver('v1', verifier_version=V.CONFINED_VERIFIER)
    seen = []
    w.w._retry_confined = lambda v: (seen.append(v.id), 'DELEGATED')[1]
    assert w.w._retry('v1') == 'DELEGATED'
    assert seen == ['v1']
    assert _calls(w, V.retry) == []


def test_retry_confined_holds_without_route_and_skips_when_not_running(w):
    w.current = _ver('v1', verifier_version=V.CONFINED_VERIFIER, errors=('e1', 'e2'))

    w.route = None
    assert w.w._retry_confined(w.current) is True
    assert _calls(w, V.hold) == [{'missions': 'MISSIONS', 'verification_id': 'v1'}]
    assert _calls(w, V.retry) == [] and w.runs == []

    w.log.clear()
    w.route = ('harness', 'account')
    w.returns[V.retry] = {'state': 'FAILED'}
    assert w.w._retry_confined(w.current) is True
    assert _calls(w, V.retry) == [{'verification_id': 'v1'}]
    assert w.runs == []

    w.log.clear()
    w.returns[V.retry] = {'state': 'RUNNING'}
    assert w.w._retry_confined(w.current) is True
    assert w.runs == [('v1', ('e1', 'e2'), ('harness', 'account'))]
    assert _calls(w, V.hold) == []
