"""fyq1815 (Q505): the pairing form on this computer may give a new device `admin`, off by
default. Every `admin` route is either reachable by that device (`routes.PAIRED_ADMIN`) or
refused to it, so a new route has to choose."""
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes
from archeus.core import engine, ports, runtime
from archeus.core.domain import ids
from archeus.harnesses.fake import FakeHarness
from v1.integration.test_sessions_http import _register
from v1.judge.http import SSEClient, request
from v1.judge.support import session_adapters

TUNNEL = 'pc.tailnet.ts.net'
ALL = list(auth.SCOPES)

#: what a paired admin reaches (p15-design-gate §6.5)
MAY = {
    'POST /v1/devices/{id}/revoke', 'POST /v1/projects/{id}/folders',
    'POST /v1/projects/{id}/folders/remove', 'POST /v1/projects/{id}/folders/first',
    'GET /v1/repositories/{id}/worktrees/merge', 'POST /v1/repositories/{id}/worktrees/merge',
    'POST /v1/projects/{id}/defaults', 'POST /v1/projects/{id}/private',
    'POST /v1/resource-policies/{id}', 'POST /v1/missions/{id}/resources',
    'POST /v1/policies/rules', 'POST /v1/policies/rules/{id}/retire',
    'POST /v1/policies/rules/retire-unused', 'POST /v1/policies/profile',
    'POST /v1/automations', 'POST /v1/automations/{id}/state',
}
#: `control` routes that ask for `admin` inside, for one choice a paired admin may make (§6.5)
INSIDE = {'POST /v1/missions'}
#: decided as this computer only, or one of the reasons to stop in §6.5
REFUSED = {
    'POST /v1/devices/launch/code', 'POST /v1/devices/pair/start', 'POST /v1/devices/pair/withdraw',
    'POST /v1/projects', 'GET /v1/folders', 'POST /v1/meetings/import', 'POST /v1/updates/{id}/run',
    'POST /v1/accounts', 'POST /v1/accounts/{id}/sign-in', 'GET /v1/accounts/{id}/claude-md',
    'POST /v1/accounts/{id}/claude-md', 'POST /v1/accounts/{id}/claude-md/restore',
    'GET /v1/projects/{id}/claude-md', 'GET /v1/projects/{id}/claude-md/loaded',
    'POST /v1/projects/{id}/claude-md', 'POST /v1/projects/{id}/claude-md/restore',
    'GET /v1/opt-ins/hooks', 'POST /v1/disk-cleanup/apply', 'POST /v1/sessions/{id}/delete',
    'POST /v1/opt-ins', 'POST /v1/accounts/{id}/state', 'POST /v1/provider-terms/{id}',
    'POST /v1/migrations', 'GET /v1/migrations/{id}',
}
ADMIN = {'%s %s' % (r.method, r.path): r for r in routes.ROUTES if r.scope == 'admin'}

pytestmark = [pytest.mark.core(remote_hosts=(TUNNEL,)), pytest.mark.usefixtures('tool_homes')]


def _start(tc, body, **kw):
    return tc.http('POST', '/v1/devices/pair/start', body=body, **kw)


def _redeem(tc, code, **extra):
    return request(tc.base_url, 'POST', '/v1/devices/pair/redeem',
                   body=dict({'code': code, 'platform': 'web', 'pin': '482913'}, **extra))


def _paired(tc, scopes=ALL):
    r = _start(tc, {'scopes': list(scopes)} if scopes else {})
    assert r.status == 200, r.body
    out = _redeem(tc, r.json()['code'])
    assert out.status == 200, out.body
    return out.json()


def _as(tc, device, method, path, body=None, *, host=TUNNEL):
    return request(tc.base_url, method, path, token=device['token'], body=body,
                   headers={'Host': host} if host else None)


def _key(**kw):
    return dict(kw, idempotency_key=ids.new_ulid())


def test_the_two_lists_are_every_admin_route():
    assert not MAY & REFUSED
    assert MAY | REFUSED == set(ADMIN), 'a new admin route has to be put in one of the two lists'
    assert {'%s %s' % k for k in routes.PAIRED_ADMIN} == MAY | INSIDE
    assert not INSIDE & set(ADMIN) and all(
        tuple(k.split(' ')) in routes.PRIVILEGED for k in INSIDE)
    # on the loopback Host a paired credential reaches no privileged route at all
    assert all((r.method, r.path) in routes.PRIVILEGED for r in ADMIN.values())


def test_asked_by_name_on_this_computer_admin_is_granted(tc):
    r = _start(tc, {'scopes': ALL})
    assert r.status == 200 and r.json()['scopes'] == ALL, r.body
    got = _redeem(tc, r.json()['code']).json()
    assert got['scopes'] == ALL
    listed = tc.http('GET', '/v1/devices').json()['devices']
    assert [d['scopes'] for d in listed if d['id'] == got['device_id']] == [ALL]


def test_the_default_pairing_has_no_admin_and_redeeming_cannot_add_it(tc):
    assert _paired(tc, None)['scopes'] == list(auth.PAIR_SCOPES)
    code = _start(tc, {}).json()['code']
    r = _redeem(tc, code, scopes=ALL)
    assert r.status == 400 or r.json()['scopes'] == list(auth.PAIR_SCOPES), r.body


def test_the_start_is_refused_from_a_remote_host(tc):
    r = _start(tc, {'scopes': ALL}, headers={'Host': TUNNEL})
    assert (r.status, r.json()['error']) == (403, 'host_not_allowed'), r.body


def test_the_start_itself_is_local_whoever_asks():
    """The handler's own check, under the credential rules the server applies first."""
    req = SimpleNamespace(peer='127.0.0.1', headers={'Host': TUNNEL},
                          api=SimpleNamespace(origin=auth.Origin(8000, (TUNNEL,))))
    with pytest.raises(routes.Refused) as e:
        routes.pair_start(req)
    assert e.value.code == 'host_not_allowed'


def test_a_device_without_admin_cannot_start_it(tc):
    code = tc.http('POST', '/v1/devices/launch/code',
                   body={'scopes': ['observe', 'control', 'approve']}).json()['code']
    token = request(tc.base_url, 'POST', '/v1/devices/launch/redeem',
                    body={'code': code, 'platform': 'web'}).json()['token']
    r = request(tc.base_url, 'POST', '/v1/devices/pair/start', token=token, body={'scopes': ALL})
    assert (r.status, r.json()['error']) == (403, 'scope_required'), r.body


@pytest.mark.parametrize('name', sorted(REFUSED))
def test_a_paired_admin_is_refused(tc, name):
    device = _paired(tc)
    method, path = name.replace('{id}', 'x').split(' ')
    for host in (TUNNEL, None):
        r = _as(tc, device, method, path, {} if method == 'POST' else None, host=host)
        # through the tunnel as a local-only route answers; on loopback the paired rule first
        want = 'host_not_allowed' if host else 'remote_host_required'
        assert (r.status, r.json()['error']) == (403, want), (host, r.body)


@pytest.mark.parametrize('name', sorted(MAY))
def test_a_paired_admin_reaches(tc, name):
    device = _paired(tc)
    method, path = name.replace('{id}', 'x').split(' ')
    r = _as(tc, device, method, path, {})
    assert r.status != 403, r.body


def test_it_works_on_the_folder_route_and_on_a_rule_the_command_checks(tc, tmp_path):
    for n in ('a', 'b'):
        (tmp_path / n / '.git').mkdir(parents=True)
    project = tc.http('POST', '/v1/projects', body=_key(
        name='one', root_paths=[str(tmp_path / 'a')])).json()['project']
    device = _paired(tc)
    r = _as(tc, device, 'POST', '/v1/projects/%s/folders' % project['id'], _key(
        path=str(tmp_path / 'b'), expected_version=project['version']))
    assert r.status == 200 and len(r.json()['project']['root_paths']) == 2, r.body
    r = _as(tc, device, 'POST', '/v1/policies/profile', _key(scope='user', profile=None))
    assert r.status == 400, r.body      # the value, not the right: the command checked admin
    r = _as(tc, device, 'POST', '/v1/policies/rules/retire-unused', _key(rule_ids=[]))
    assert r.status == 200, r.body
    plain = _paired(tc, None)
    r = _as(tc, plain, 'POST', '/v1/policies/rules/retire-unused', _key(rule_ids=[]))
    assert (r.status, r.json()['detail']) == (403, {'scope': 'admin'}), r.body


@pytest.mark.core(remote_hosts=(TUNNEL,), ports=runtime.Ports(
    brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()],
    sessions=session_adapters()))
def test_it_starts_a_mission_from_a_session_and_a_plain_device_does_not(tc, tmp_path):
    body = {'title': 'M', 'objective': 'o', 'from_session': _register(tc, tmp_path)['id']}
    r = _as(tc, _paired(tc), 'POST', '/v1/missions', _key(**body))
    assert r.status == 200, r.body
    prefs = tc.http('GET', '/v1/missions/%s' % r.json()['id']).json()['resource_preferences']
    assert prefs['from_session'] == body['from_session']
    plain = _paired(tc, None)
    r = _as(tc, plain, 'POST', '/v1/missions', _key(**body))
    assert (r.status, r.json()['detail']) == (403, {'scope': 'admin'}), r.body
    assert _as(tc, plain, 'POST', '/v1/missions', _key(title='M', objective='o')).status == 200


def test_it_revokes_other_paired_devices_and_never_this_computers(tc):
    device, other = _paired(tc), _paired(tc, None)
    r = _as(tc, device, 'POST', '/v1/devices/%s/revoke' % tc.core.local['device_id'], _key())
    assert (r.status, r.json()['error']) == (403, 'not_permitted'), r.body
    assert tc.http('GET', '/v1/devices').status == 200
    r = _as(tc, device, 'POST', '/v1/devices/%s/revoke' % other['device_id'], _key())
    assert r.status == 200, r.body


def test_revoking_ends_the_rights_and_the_open_stream_at_once(tc):
    device = _paired(tc)
    stream = SSEClient(tc.base_url, device['token'], headers={'Host': TUNNEL})
    assert stream.status == 200
    r = tc.http('POST', '/v1/devices/%s/revoke' % device['device_id'], body=_key())
    assert r.status == 200, r.body
    while stream.next(timeout=5.0) is not None:
        pass
    assert stream.eof
    stream.conn.close()
    r = _as(tc, device, 'POST', '/v1/policies/rules/retire-unused', _key(rule_ids=[]))
    assert (r.status, r.json()['error']) == (401, 'unauthenticated'), r.body


def test_a_withdrawn_or_expired_code_gives_nothing(tc, clock):
    withdrawn = _start(tc, {'scopes': ALL}).json()['code']
    assert tc.http('POST', '/v1/devices/pair/withdraw', body={'code': withdrawn}).json()['withdrawn']
    expired = _start(tc, {'scopes': ALL}).json()['code']
    clock.advance(auth.PAIR_TTL_S + 1)
    for code in (withdrawn, expired):
        r = _redeem(tc, code)
        assert (r.status, r.json()['error']) == (401, 'invalid_pairing_code'), r.body


# ── the three `admin` checks inside `control` routes ──

@pytest.mark.parametrize('launch', [True, None])
def test_no_session_outside_a_project(tc, tmp_path, launch):
    device = _paired(tc)
    body = _key(harness_id='claude_code', cwd=str(tmp_path))
    if launch:
        body['launch'] = True
    r = _as(tc, device, 'POST', '/v1/sessions', body)
    assert (r.status, r.json()['error']) == (403, 'scope_required'), r.body


def test_no_hand_off_outside_a_project(tc, monkeypatch):
    device = _paired(tc)
    monkeypatch.setattr(routes, 'get_session', lambda req: (200, {'project_id': None}))
    r = _as(tc, device, 'POST', '/v1/sessions/x/handoff',
            _key(request_id=ids.new_ulid(), harness_id='claude_code'))
    assert (r.status, r.json()['error']) == (403, 'scope_required'), r.body


def test_no_review_reads_the_projects_rules_for_it(tc, monkeypatch):
    seen = []

    def asked(tx, *, actor, repository_id, tree, of, rules):
        seen.append(rules)
        return {}

    monkeypatch.setattr(routes.reviews, 'request_review', asked)
    monkeypatch.setattr(routes.worktrees, 'recorded', lambda conn, i: ('p', [], []))
    monkeypatch.setattr(routes.worktrees, 'diff', lambda *a: {})
    monkeypatch.setattr(routes.reviews, 'view',
                        lambda conn, i, tree, of, got, shown, admin: seen.append(admin))
    device = _paired(tc)
    assert _as(tc, device, 'POST', '/v1/repositories/x/worktrees/review',
               _key(tree='t', of='working')).status == 200
    assert _as(tc, device, 'GET',
               '/v1/repositories/x/worktrees/diff?tree=t&of=working').status == 200
    assert seen == [False, False]
