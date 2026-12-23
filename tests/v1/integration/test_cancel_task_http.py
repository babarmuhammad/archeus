"""Owner Q444 over HTTP: `POST /v1/tasks/{id}/cancel` — `control`, keyed, versioned,
and the step-up PIN from a paired client, as the mission's cancel (Q139)."""
from v1.integration.test_fyq1601_cancel_step_up import (PIN, REMOTE, _executing, _key, _wait,
                                                         core, pair)

__all__ = ['core']


def _plan(tc, mid):
    return tc.http('GET', '/v1/missions/%s/plan' % mid).json()['plan']


def _ready_task(tc):
    """A mission paused before its task is released: the task is PENDING or READY."""
    tc.core.manager.tick = lambda: False                 # nothing is ever spawned
    mid = _executing(tc, 'one')
    t = _wait(lambda: next((t for t in _plan(tc, mid)['tasks'] if t['state'] == 'RUNNING'),
                           None), 'a running task')
    x = tc.http('GET', '/v1/tasks/%s/executions' % t['id']).json()['executions'][-1]
    assert tc.http('POST', '/v1/executions/%s/stop' % x['id'],
                   body={'idempotency_key': _key()}).status == 200
    return next(u for u in _plan(tc, mid)['tasks'] if u['id'] == t['id'])


def _post(tc, task_id, token=None, **body):
    return tc.http('POST', '/v1/tasks/%s/cancel' % task_id,
                   body=dict({'idempotency_key': _key()}, **body),
                   **({'token': token, 'headers': {'Host': REMOTE}} if token else {}))


def test_a_local_client_cancels_one_task_with_its_key_and_version(core):
    t = _ready_task(core)
    assert core.http('POST', '/v1/tasks/%s/cancel' % t['id'], body={}).status == 400
    assert _post(core, t['id'], expected_version=t['version'] + 7).status == 409
    key = _key()
    r = _post(core, t['id'], idempotency_key=key, expected_version=t['version'], reason='no')
    assert (r.status, r.json()) == (200, {'task_id': t['id'], 'state': 'CANCELLED'}), r.body
    again = _post(core, t['id'], idempotency_key=key, expected_version=t['version'], reason='no')
    assert (again.status, again.json()) == (200, r.json())
    said = _post(core, t['id'])
    assert said.status == 422 and said.json()['detail']['reason'] == 'the task is already cancelled'


def test_a_paired_client_needs_its_pin_and_a_wrong_one_is_counted(core):
    token = pair(core)
    t = _ready_task(core)
    r = _post(core, t['id'], token=token)
    assert r.status == 422 and 'step-up' in r.body.decode('utf-8', 'replace'), r.body
    for _ in range(5):
        assert _post(core, t['id'], token=token, step_up='000000').status == 422
    assert _post(core, t['id'], token=token, step_up=PIN).status == 429
    assert next(u for u in _plan(core, t['mission_id'])['tasks']
                if u['id'] == t['id'])['state'] != 'CANCELLED'


def test_a_paired_client_with_its_pin_cancels(core):
    token = pair(core)
    t = _ready_task(core)
    r = _post(core, t['id'], token=token, step_up=PIN)
    assert r.status == 200 and r.json()['state'] == 'CANCELLED', r.body
