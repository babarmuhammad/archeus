"""fyq1652 (owner answers Q370 and Q372, final): three security rows from the
qwen T-9548..9622 tail (9550-4, 9550-3). Q373 (launch-code scopes) is an owner item:
the browser tab calls admin routes, so no narrower set is derivable from the code.

A. Q370: a failed pairing redemption counts per peer. A stranger's failures lock only
   the stranger and never clear another device's live code.
B. Q372: a session with no project is admin-only, and a '/' root bounds nothing.

Fakes only: no socket, no Core, no home folder (one POSIX test uses a real tmp dir).
"""
import contextlib
import os
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes
from archeus.core.sessions import service

GRANT = {'starter': 'p1', 'device_id': 'dev-a', 'scopes': ['observe'], 'name': None,
         'host_label': None}
OWNER_PEER = ('10.0.0.7', 6000)
STRANGER = ('10.0.0.9', 5555)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def pairing(clock=None):
    return auth.PairingCodes(clock=clock or Clock())


def pair_req(api_, code, peer):
    return SimpleNamespace(api=SimpleNamespace(pairing=api_), body={'code': code, 'platform': 'web'},
                           peer=peer, headers={}, runs=[])


def fail_from(api_, peer, times):
    for _ in range(times):
        with pytest.raises((routes.Refused, auth.PairingLocked)):
            routes.pair_redeem(pair_req(api_, 'x' * 22, peer))


# ── A (Q370): the breaker is per peer ──

def test_a_stranger_failures_never_clear_another_devices_code():
    api_ = pairing()
    owner = api_.mint(dict(GRANT))
    fail_from(api_, STRANGER, auth.PairingCodes.FAIL_LIMIT + 1)
    assert api_.take(owner) is not None


def test_a_stranger_failures_leave_the_owner_redeemable_through_the_route():
    api_ = pairing()
    owner = api_.mint(dict(GRANT))
    fail_from(api_, STRANGER, auth.PairingCodes.FAIL_LIMIT + 1)
    assert api_.redeem(owner, peer=OWNER_PEER) == GRANT


def test_a_failing_peer_is_locked_out_for_the_window_and_then_reopens():
    clock = Clock()
    api_ = pairing(clock)
    owner = api_.mint(dict(GRANT))
    fail_from(api_, STRANGER, auth.PairingCodes.FAIL_LIMIT + 1)
    with pytest.raises(routes.Refused) as got:
        routes.pair_redeem(pair_req(api_, owner, STRANGER))
    assert (got.value.status, got.value.code) == (429, 'pairing_locked')
    clock.now += auth.PairingCodes.FAIL_WINDOW_S + 1
    assert api_.redeem(owner, peer=STRANGER) == GRANT


# ── B (Q372): a project-less session is admin-only; a '/' root bounds nothing ──

class _FakeDB:
    def read(self):
        return contextlib.nullcontext(None)


def _create_req(scopes, cwd):
    return SimpleNamespace(body={'idempotency_key': 'k', 'harness_id': 'h', 'cwd': cwd},
                           principal={'principal_id': 'p1', 'device_id': 'dev-a', 'scopes': scopes,
                                      'paired': False},
                           peer='127.0.0.1', headers={},
                           api=SimpleNamespace(sessions=_Sessions(), origin=SimpleNamespace(
                               local_host=lambda host: True)))


class _Sessions:
    def __init__(self):
        self.registered = []

    def register(self, actor, key=None, **kw):
        self.registered.append(kw)
        return {'id': 's1'}


def test_b_a_session_without_a_project_is_refused_for_a_non_admin(tmp_path):
    req = _create_req(['control'], str(tmp_path))
    with pytest.raises(routes.Refused) as got:
        routes.create_session(req)
    assert (got.value.status, got.value.code) == (403, 'scope_required')
    assert req.api.sessions.registered == []


def test_b_an_admin_may_register_a_session_without_a_project(tmp_path):
    req = _create_req(['control', 'admin'], str(tmp_path))
    assert routes.create_session(req) == (200, {'id': 's1'})
    assert req.api.sessions.registered[0]['cwd'] == str(tmp_path)


def test_b_a_posix_root_bounds_nothing():
    assert not service._within(os.sep.join(('', 'tmp', 'x')), [os.sep])
    assert not service._within(os.sep, [os.sep])
    assert service._within(os.sep.join(('', 'tmp', 'x')), [os.sep.join(('', 'tmp'))])
    assert service._within('/tmp', ['/tmp'])


@pytest.mark.skipif(os.name != 'nt', reason='drive letters')
def test_b_a_drive_root_still_bounds_its_drive():
    assert service._within('C:\\x\\y', ['C:\\'])
    assert service._within('C:\\', ['C:\\'])
    assert not service._within('D:\\x', ['C:\\'])


@pytest.mark.skipif(os.name == 'nt', reason='a POSIX "/" root')
def test_b_a_project_whose_only_root_is_slash_refuses_every_cwd(tmp_path, monkeypatch):
    svc = service.SessionService.__new__(service.SessionService)
    svc.db = _FakeDB()
    proj = SimpleNamespace(entity=SimpleNamespace(root_paths=['/']))
    monkeypatch.setattr(service.rows, 'get', lambda r, cls, pid: proj)
    with pytest.raises(ValueError, match='outside the project'):
        svc._checked_cwd(str(tmp_path), 'proj-1')
