"""T-2218 (Qwen defect hunt on archeus/api), HTTP-level probes.

F1: the two admin routes that reach the disk (meetings import, projects) skip the
loopback gate their sibling local-only routes use. Strict xfail: red until a fix or an
owner decision.

F2: a negative Content-Length must not leave the body in the socket as a second request.
Pinned (passing): the handler speaks HTTP/1.0, so the connection closes after one answer.

F5: the writer's idempotency key is global, so a key chosen by one device collides with
another device's command (poisoning). Strict xfail until the key is scoped per principal.
Replay half pinned (passing): the request hash carries the actor, so no replay crosses devices.
"""

import socket
from urllib.parse import urlsplit

import pytest

from v1.judge.http import TempCore, request

REMOTE = 'pc.tailnet.ts.net'
TUNNEL = {'Host': REMOTE, 'Origin': 'https://' + REMOTE, 'Sec-Fetch-Site': 'same-origin'}
ADMIN_SCOPES = ['observe', 'control', 'approve', 'admin']


@pytest.fixture
def remote(archeus_home, clock):
    tc = TempCore(archeus_home, launch_clock=clock, remote_hosts=(REMOTE,)).start()
    yield tc
    tc.stop()


def _pair(tc, scopes):
    s = tc.http('POST', '/v1/devices/pair/start',
                body={'name': 'phone', 'host_label': 'phone', 'scopes': list(scopes)})
    assert s.status == 200, s.body
    r = request(tc.base_url, 'POST', '/v1/devices/pair/redeem',
                body={'code': s.json()['code'], 'platform': 'android'})
    assert r.status == 200, r.body
    return r.json()['token']


def _mission_id(r):
    body = r.json()
    return (body.get('mission') or body)['id']


@pytest.mark.xfail(strict=True, reason='F1: /v1/meetings/import reads a caller-named path '
                   'from the tunnel host; the loopback gate (_loopback) is not applied')
def test_a_paired_admin_on_the_tunnel_host_cannot_import_a_file_from_disk(remote, tmp_path):
    token = _pair(remote, ADMIN_SCOPES)
    notes = tmp_path / 'notes.md'
    notes.write_text('# Standup\n', encoding='utf-8')
    r = remote.http('POST', '/v1/meetings/import', token=token, headers=TUNNEL,
                    body={'path': str(notes), 'allow_undated': True, 'idempotency_key': 'imp-1'})
    assert (r.status, r.json().get('error')) == (403, 'host_not_allowed')


@pytest.mark.xfail(strict=True, reason='F1: /v1/projects takes caller-named root_paths from '
                   'the tunnel host; the loopback gate (_loopback) is not applied')
def test_a_paired_admin_on_the_tunnel_host_cannot_add_a_project_root(remote, tmp_path):
    token = _pair(remote, ADMIN_SCOPES)
    r = remote.http('POST', '/v1/projects', token=token, headers=TUNNEL,
                    body={'name': 'Probe', 'root_paths': [str(tmp_path)],
                          'idempotency_key': 'prj-1'})
    assert (r.status, r.json().get('error')) == (403, 'host_not_allowed')


def test_a_negative_content_length_leaves_no_second_request_on_the_socket(tc):
    parts = urlsplit(tc.base_url)
    head = 'Host: %s\r\n' % parts.netloc
    smuggled = ('POST /v1/digest/ack HTTP/1.1\r\n' + head + 'Content-Length: -1\r\n\r\n'
                + 'GET /v1/health HTTP/1.1\r\n' + head + '\r\n').encode('ascii')
    received = b''
    with socket.create_connection((parts.hostname, parts.port), timeout=5) as s:
        s.sendall(smuggled)
        try:
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                received += chunk
        except (socket.timeout, ConnectionResetError):
            pass
    assert received.count(b'HTTP/1.0 ') + received.count(b'HTTP/1.1 ') == 1, received[:300]


def test_a_key_chosen_by_another_device_never_returns_the_owners_response(remote):
    phone = _pair(remote, ['observe', 'control'])
    body = {'title': 'Shared key', 'objective': 'o', 'idempotency_key': 'same-key-f5'}
    first = remote.http('POST', '/v1/missions', body=body)
    assert first.status == 200, first.body
    second = remote.http('POST', '/v1/missions', body=body, token=phone, headers=TUNNEL)
    assert not (second.status == 200 and _mission_id(second) == _mission_id(first))


def test_a_key_chosen_by_another_device_does_not_refuse_a_different_command(remote):
    phone = _pair(remote, ['observe', 'control'])
    first = remote.http('POST', '/v1/missions', body={
        'title': 'Owner', 'objective': 'o', 'idempotency_key': 'poison-f5'})
    assert first.status == 200, first.body
    second = remote.http('POST', '/v1/missions', token=phone, headers=TUNNEL, body={
        'title': 'Phone', 'objective': 'p', 'idempotency_key': 'poison-f5'})
    assert second.status == 200, second.body


@pytest.mark.xfail(strict=True, reason='Q180 owner decision: a pairing grant never carries admin. '
                   'Pinned by test_api_audit_fixes.py::test_f2_a_device_cannot_pair_a_client_with_'
                   'scopes_it_lacks (asserts admin is granted); owner to confirm the pin change')
def test_a_pairing_grant_never_carries_the_admin_scope(tc):
    r = tc.http('POST', '/v1/devices/pair/start', body={'scopes': ['observe', 'admin']})
    assert r.status != 200 or 'admin' not in r.json()['scopes'], r.json()
