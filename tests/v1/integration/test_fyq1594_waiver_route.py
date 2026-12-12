"""fyq1594 (owner Q321): the waiver route for an incomplete hand-back.

POST /v1/executions/{id}/handback/waive is scope `approve` (the review that accepts a
mission is `approve` too, so the waiver is never weaker than the accept it unlocks). Pinned
here: refused without a token, refused to an observe device with nothing written, refused
with an empty reason, and that a recorded waiver clears the accept guard's open hand-back.
"""

import pytest

from archeus.core.application import commands, executions
from archeus.core.domain import entities, guards, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database

ROUTE = '/v1/executions/%s/handback/waive'


def _head(tc):
    return tc.http('GET', '/v1/events?after=0&limit=1000').json()['events'][-1]['seq']


def _observe_token(tc):
    code = tc.http('POST', '/v1/devices/launch/code', body={}, token=tc.token).json()['code']
    r = tc.http('POST', '/v1/devices/launch/redeem', body={'code': code, 'platform': 'web'})
    assert r.status == 200, r.body
    return r.json()['token']


def test_the_waiver_is_refused_without_a_token_and_writes_nothing(tc):
    before = _head(tc)
    r = tc.http('POST', ROUTE % 'exe_x', token='not-a-token',
                body={'reason': 'checked by hand', 'idempotency_key': 'k1'})
    assert r.status == 401
    assert _head(tc) == before


def test_the_waiver_is_refused_to_an_observe_device_and_writes_nothing(tc):
    token = _observe_token(tc)
    before = _head(tc)
    r = tc.http('POST', ROUTE % 'exe_x', token=token,
                body={'reason': 'checked by hand', 'idempotency_key': 'k2'})
    assert (r.status, r.json()) == (403, {'error': 'scope_required', 'detail': {'scope': 'approve'}})
    assert _head(tc) == before


def test_the_waiver_is_refused_with_an_empty_reason(tc):
    before = _head(tc)
    r = tc.http('POST', ROUTE % 'exe_x', body={'reason': '', 'idempotency_key': 'k3'})
    assert r.status == 400
    assert _head(tc) == before


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


def test_a_recorded_waiver_clears_the_accept_guard_and_the_accept_passes(db):
    user = Ref('user_device', ids.new_id('principal'))
    mid, pid, tid, eid = (ids.new_id(k) for k in ('mission', 'plan', 'task', 'execution'))

    def seed(tx, **_):
        for row in (
                entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                 objective='o', state='REVIEWING'),
                entities.Plan(id=pid, mission_id=mid, state='APPROVED'),
                entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                              kind='code_change', state='SUCCEEDED', max_attempts=2),
                entities.Execution(id=eid, task_id=tid, mission_id=mid, plan_id=pid,
                                   attempt=1, state='ENDED_OK', report_status='report_missing'),
                entities.Review(id=ids.new_id('review'), mission_id=mid, reviewer='u',
                                verdict='accept', plan_id=pid, state='ACCEPTED')):
            tx.insert(row, actor=user)
        tx.append(new_event('mission.updated', Ref('mission', mid), user, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(seed, {})

    def facts():
        got = []

        def read(tx, **_):
            from archeus.infra.db import rows
            got.append(commands.persisted_facts(
                tx, rows.get(tx.conn, entities.Mission, mid)))
        db.writer.execute(read, {})
        return got[0]

    before = facts()
    assert before.handback_open == ((eid, 'report_missing'),)
    assert guards.accepted(None, before).passed is False

    db.writer.execute(executions.waive_handback, {
        'actor': user, 'execution_id': eid, 'reason': 'checked the diff by hand'})

    after = facts()
    assert after.handback_open == ()
    assert guards.accepted(None, after).passed is True
