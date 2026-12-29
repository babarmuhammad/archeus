"""PROPSD-551: `launch_redeem` registers its device with no `expires_at`, so a
browser left open at a launch URL keeps a live credential forever (finding #5
of .collab/QWEN-REVIEW-T-9550-qwen.md). `pair_redeem` stamps
`auth.PAIRED_TOKEN_DAYS`; `launch_redeem` runs the same command with that one
member missing, and `auth.live` treats a null expiry as never-expiring.

Probes 1-2 are RED until launch_redeem writes the expiry; probes 3-5 are the
controls green both sides: the paired sibling already carries one, the redeem
answer is not widened, and the fresh token still authenticates.

The rig (`_launch`, `_pair`) is copied from tests/v1/integration/
test_r52_t2218_a.py, never imported. `tc` is the conftest TempCore fixture.
"""

from datetime import datetime, timedelta, timezone

from v1.judge.http import request

LAUNCH_PLATFORM = 'web'


def _launch(tc, scopes):
    code = tc.http('POST', '/v1/devices/launch/code', body={'scopes': list(scopes)}).json()['code']
    r = request(tc.base_url, 'POST', '/v1/devices/launch/redeem',
                body={'code': code, 'platform': LAUNCH_PLATFORM})
    assert r.status == 200, r.body
    return r.json()


def _pair(tc, scopes):
    s = tc.http('POST', '/v1/devices/pair/start',
                body={'name': 'phone', 'host_label': 'phone', 'scopes': list(scopes)})
    assert s.status == 200, s.body
    r = request(tc.base_url, 'POST', '/v1/devices/pair/redeem',
                body={'code': s.json()['code'], 'platform': 'android'})
    assert r.status == 200, r.body
    return r.json()['token']


def _device_row(tc, token, device_id):
    r = tc.http('GET', '/v1/devices', token=token)
    assert r.status == 200, r.body
    row = [d for d in r.json()['devices'] if d['id'] == device_id]
    assert len(row) == 1, r.json()
    return row[0]


def test_a_launch_redeemed_device_carries_an_expiry(tc):
    # RED today: launch_redeem's register_device payload has no expires_at,
    # so queries.credential/devices report None and auth.live never expires it
    got = _launch(tc, ['observe', 'control'])
    row = _device_row(tc, got['token'], got['device_id'])
    assert isinstance(row['expires_at'], str) and row['expires_at'], row


def test_the_expiry_is_the_paired_window(tc):
    # RED today for the same reason; and when it goes green the window must
    # be auth.PAIRED_TOKEN_DAYS (180 d), not an invented one
    got = _launch(tc, ['observe', 'control'])
    row = _device_row(tc, got['token'], got['device_id'])
    at = datetime.fromisoformat(row['expires_at'].replace('Z', '+00:00'))
    now = datetime.now(timezone.utc)
    assert now + timedelta(days=179) <= at <= now + timedelta(days=181), row['expires_at']


def test_a_paired_device_still_carries_one_too(tc):
    # the control: the rig reads the right field, the gap is launch-specific
    _pair(tc, ['observe', 'control'])
    r = tc.http('GET', '/v1/devices')
    assert r.status == 200, r.body
    paired = [d for d in r.json()['devices'] if d['platform'] == 'android']
    assert len(paired) == 1, r.json()
    assert isinstance(paired[0]['expires_at'], str) and paired[0]['expires_at'], paired[0]


def test_the_redeem_answer_is_unchanged(tc):
    # the no-widen pin: routes.py answers exactly these three keys
    got = _launch(tc, ['observe', 'control'])
    assert set(got) == {'device_id', 'token', 'scopes'}


def test_the_fresh_token_still_works(tc):
    # the fix cannot make the device dead on arrival
    got = _launch(tc, ['observe', 'control'])
    r = tc.http('GET', '/v1/devices', token=got['token'])
    assert r.status == 200, r.body
