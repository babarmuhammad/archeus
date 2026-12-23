"""fyq1709: a planning round that failed for good is not bought again by a terms answer, a
failed read of the waiting list leaves its note, and a caller without the hook token learns no
execution state."""

from types import SimpleNamespace

import pytest

from archeus.core.domain.ids import new_id
from archeus.core.domain.values import Ref
from archeus.core.planning import worker as W
from archeus.infra.db import rows

from v1.unit.test_gaps17_application_executions_a import _serve, ladder  # noqa: F401  (fixture)
from v1.unit.test_gaps_core_planning_worker import Rig, task_answer


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))   # one database per test
    r = Rig()
    yield r
    r.close()


def settle(rig):
    for _ in range(W.MAX_ATTEMPTS + 2):     # a held event counts as no change, so no early stop
        rig.worker.pass_once()


def _terms(rig):
    seq = rig.fire('provider_terms.decided', Ref('provider_terms', 'harness-fake'),
                   payload={'harness_id': 'fake', 'headless': True})
    settle(rig)
    return seq


def test_a_terms_answer_does_not_buy_a_failed_round_again_but_an_edit_does(rig):
    mid = rig.mission_row(state='PLANNING')
    rig.calls.script(RuntimeError('rig: the planner broke'))
    rig.fire('mission.updated', Ref('mission', mid), payload={'fields': ['requirements']})
    settle(rig)
    assert len(rig.calls.seen) == W.MAX_ATTEMPTS
    assert rig.mission().planning_blocked['outcome'] == 'failed'

    seq = _terms(rig)
    assert len(rig.calls.seen) == W.MAX_ATTEMPTS
    assert rig.effect(seq) == 'no round waits on the terms'

    rig.answer_with(task_answer())
    rig.fire('mission.updated', Ref('mission', mid), payload={'fields': ['constraints']})
    settle(rig)
    assert len(rig.calls.seen) == W.MAX_ATTEMPTS + 1
    assert rig.mission().planning_blocked is None


@pytest.mark.parametrize('kind, type_, subject', [
    ('call', 'provider_terms.decided', Ref('provider_terms', 'harness-fake')),
    ('policy', 'policy_rule.created', Ref('policy_rule', new_id('policy_rule'))),
])
def test_an_unreadable_waiting_list_leaves_each_waiting_mission_a_note(
        rig, monkeypatch, kind, type_, subject):
    rig.mission_row(state='PLANNING')
    rig.set_block({'kind': kind, 'outcome': 'gated', 'round_seq': 1})
    settle(rig)
    reads = []

    def where(*a, **kw):
        if a[1] is W.entities.Mission:
            reads.append(1)
            if len(reads) <= W.MAX_ATTEMPTS + 1:     # a read error gets one more (Q446)
                raise OSError('rig: unreadable')
        return rows.where(*a, **kw)

    monkeypatch.setattr(W, 'rows', SimpleNamespace(where=where, get=rows.get))
    seq = rig.fire(type_, subject, payload={})
    settle(rig)
    assert rig.effect(seq).startswith('quarantined:')
    blocked = rig.mission().planning_blocked
    assert (blocked['kind'], blocked['outcome'], blocked['round_seq']) == (kind, 'gated', 1)
    assert 'unreadable' in blocked['detail']

    def never(*a, **kw):
        raise OSError('rig: unreadable')

    monkeypatch.setattr(W, 'rows', SimpleNamespace(where=never, get=rows.get))
    assert rig.effect(_terms(rig)).startswith('quarantined:')    # no list, so no note; no loop

    monkeypatch.setattr(W, 'rows', rows)
    rig.answer_with(task_answer())
    rig.fire(type_, subject, payload={})                    # its round never ran: it still waits
    settle(rig)
    assert len(rig.calls.seen) == 1


@pytest.mark.parametrize('state', ['ENDED_OK', 'PAUSING'])
def test_a_caller_without_the_hook_token_learns_no_execution_state(ladder, state):  # noqa: F811
    ladder.e.state = state
    got = _serve(ladder, request={'token': 'not the token', 'tool': 'Read'})
    assert (got['decision'], got['reason']) == ('halt', 'the request is not this execution\'s')
