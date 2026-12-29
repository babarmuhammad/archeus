"""fyq1601 (owner Q139, option 2, 2026-12-14): confirming a cancel card through the
message post needs the step-up PIN from a paired client, as an approval decision
does. Stop, pause and resume confirmations stay at the route's `control` scope."""
import time

import pytest

from archeus.api import auth
from archeus.core import engine, ports, runtime
from archeus.core.application import authorization, errors
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import rows
from archeus.harnesses.fake import FakeHarness
from archeus.node.local import LocalNode
from claude_sessions import proc
from v1.judge.http import TempCore, request

REMOTE = 'pc.tailnet.ts.net'
PIN = '482913'
SLOW = {'work': [{'emit': {'type': 'working'}}, {'sleep': 30}]}


@pytest.fixture
def core(archeus_home):
    tc = TempCore(archeus_home, remote_hosts=(REMOTE,), ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), scenarios=dict(SLOW),
        executors=[FakeHarness()])).start()
    yield tc
    for p in list(tc.core.manager._procs.values()):
        proc.kill_pid_tree(p['handle'].pid, p['handle'].create_time)
    tc.stop(kill=True)
    LocalNode.clear_estop()


def _key():
    return ids.new_ulid()


def _wait(fn, what, timeout=30):
    deadline = time.monotonic() + timeout
    while True:
        got = fn()
        if got:
            return got
        assert time.monotonic() < deadline, 'timed out: %s' % what
        time.sleep(0.05)


def pair(tc, pin=PIN):
    s = tc.http('POST', '/v1/devices/pair/start', body={'name': 'phone', 'host_label': None})
    assert s.status == 200, s.body
    r = request(tc.base_url, 'POST', '/v1/devices/pair/redeem',
                body={'code': s.json()['code'], 'platform': 'android', 'pin': pin})
    assert r.status == 200, r.body
    return r.json()['token']


def _messages(tc):
    return tc.http('GET', '/v1/conversations/primary/messages').json()['messages']


def _events(tc, mid):
    return tc.http('GET', '/v1/missions/%s/timeline' % mid).json()['events']


def _mission(tc, mid):
    return tc.http('GET', '/v1/missions/' + mid).json()


def _say(tc, text):
    r = tc.http('POST', '/v1/conversations/primary/messages',
                body={'text': text, 'idempotency_key': _key()})
    assert r.status == 200, r.body
    mid = r.json()['message_id']
    return _wait(lambda: next((m for m in _messages(tc)
                               if m.get('in_reply_to') == mid), None), 'a reply to %r' % text)


def _confirm(tc, token, card, text, step_up=None):
    body = {'text': text, 'confirm': {'message_id': card}, 'idempotency_key': _key()}
    if step_up is not None:
        body['step_up'] = step_up
    return tc.http('POST', '/v1/conversations/primary/messages', body=body, token=token,
                   headers={'Host': REMOTE})


def _cancel_card(tc, title):
    assert tc.http('POST', '/v1/policies/profile', body={
        'scope': 'user', 'profile': 'careful', 'idempotency_key': _key()}).status == 200
    mid = tc.http('POST', '/v1/missions', body={'title': title, 'objective': 'o',
                                                'idempotency_key': _key()}).json()['id']
    _wait(lambda: _mission(tc, mid)['state'] == 'CREATED', '%s created' % title)
    reply = _say(tc, 'stop ' + title)
    assert [c['type'] for c in reply['cards']] == ['cancel'], reply
    return mid, reply['id']


def _executing(tc, title):
    mid = tc.http('POST', '/v1/missions', body={'title': title, 'objective': 'o',
                                                'idempotency_key': _key()}).json()['id']
    _wait(lambda: _mission(tc, mid)['state'] == 'EXECUTING', '%s executing' % title)
    return mid


def _untouched(tc, mid, before):
    m = _mission(tc, mid)
    assert (m['state'], m['version']) == (before['state'], before['version'])
    assert len(_events(tc, mid)) == before['events']
    assert len(_messages(tc)) == before['messages']


def _snapshot(tc, mid):
    m = _mission(tc, mid)
    return {'state': m['state'], 'version': m['version'], 'events': len(_events(tc, mid)),
            'messages': len(_messages(tc))}


def test_a_cancel_card_confirmed_without_the_pin_is_refused_as_an_approval_is(core):
    token = pair(core)
    mid, card = _cancel_card(core, 'Idle one')
    before = _snapshot(core, mid)
    r = _confirm(core, token, card, 'cancel')
    assert (r.status, r.json().get('error')) == (422, 'guard_failed'), r.body
    assert r.json()['detail']['guard'] == 'step_up'
    _untouched(core, mid, before)


def test_a_cancel_card_confirmed_with_the_pin_cancels_the_mission(core):
    token = pair(core)
    mid, card = _cancel_card(core, 'Idle two')
    r = _confirm(core, token, card, 'cancel', step_up=PIN)
    assert r.status == 200, r.body
    assert _mission(core, mid)['state'] == 'CANCELLED'


def test_wrong_pins_on_a_cancel_card_count_to_the_lockout_as_approvals_do(core):
    token = pair(core)
    mid, card = _cancel_card(core, 'Idle three')
    before = _snapshot(core, mid)
    for _ in range(auth.StepUpFailures.LIMIT):
        r = _confirm(core, token, card, 'cancel', step_up='000000')
        assert (r.status, r.json().get('error')) == (422, 'guard_failed'), r.body
        _untouched(core, mid, before)
    r = _confirm(core, token, card, 'cancel', step_up=PIN)
    assert (r.status, r.json().get('error')) == (429, 'step_up_locked'), r.body
    _untouched(core, mid, before)


def test_stop_pause_and_resume_confirmations_need_no_pin(core):
    token = pair(core)
    mid = _executing(core, 'Run me')
    reply = _say(core, 'pause Run me')
    assert [c['type'] for c in reply['cards']] == ['pause'], reply
    r = _confirm(core, token, reply['id'], 'pause')
    assert r.status == 200, r.body
    _wait(lambda: _mission(core, mid)['state'] == 'PAUSED', 'paused')
    reply = _say(core, 'resume Run me')
    assert [c['type'] for c in reply['cards']] == ['resume'], reply
    r = _confirm(core, token, reply['id'], 'resume')
    assert r.status == 200, r.body
    _wait(lambda: _mission(core, mid)['state'] == 'EXECUTING', 'resumed')
    reply = _say(core, 'stop Run me')
    assert [c['type'] for c in reply['cards']] == ['stop'], reply
    r = _confirm(core, token, reply['id'], 'stop')
    assert r.status == 200, r.body
    assert _mission(core, mid)['state'] == 'PAUSED'   # FYQ1605 (Q332): a stop keeps the work
    reply = _say(core, 'resume Run me')
    assert [c['type'] for c in reply['cards']] == ['resume'], reply
    r = _confirm(core, token, reply['id'], 'resume')
    assert r.status == 200, r.body
    _wait(lambda: _mission(core, mid)['state'] == 'EXECUTING', 'resumed after the stop')


def test_the_cancel_step_up_is_weighed_inside_the_write_itself(core):
    """fyq1700: the command refuses by itself, so a pairing that lands between
    the route and the writer cannot slip a cancel through."""
    pair(core)
    mid, card = _cancel_card(core, 'Idle four')
    before = _snapshot(core, mid)
    with core.core.db.read() as conn:
        phone = next(r.entity for r in rows.where(conn, entities.Device)
                     if authorization.is_paired(r.entity))
    with pytest.raises(errors.GuardFailed):
        core.core.db.writer.execute(core.core.api.conversations.confirm_by_message, {
            'actor': Ref('user_device', phone.principal_id), 'text': 'cancel',
            'conversation_id': 'primary', 'message_id': card}, timeout=30)
    _untouched(core, mid, before)
