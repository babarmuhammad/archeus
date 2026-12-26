"""fyq471: routes (G28) and broker stream and bridge (G35, G36) regressions, red first."""

from types import SimpleNamespace

import pytest

from archeus.api import auth, routes
from archeus.node import broker as B
from archeus.node.local import LocalNode
from v1.unit.test_provider_broker import BODY, Resp, broker, issued, request, serve


def _rearm_req(replayed):
    def run(command, args):
        return {'armed': True}
    return SimpleNamespace(body={}, params={}, proven=False, replayed=replayed,
                           principal={'origin': 'local', 'device_id': 'd'},
                           api=SimpleNamespace(db=SimpleNamespace(read=None),
                                               executions=SimpleNamespace(rearm=None)),
                           run=run)


# ── G28: routes ──

def test_a_rearm_keeps_an_estop_that_lands_between_the_compare_and_the_clear(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    LocalNode.engage_estop()
    clear = LocalNode.clear_estop

    def engage_then_clear(*args):
        LocalNode.engage_estop()
        return clear(*args)
    monkeypatch.setattr(LocalNode, 'clear_estop', staticmethod(engage_then_clear))
    monkeypatch.setattr(routes, '_with_step_up', lambda req, proof, call: call(None))
    routes.rearm(_rearm_req(replayed=False))
    assert LocalNode.disarmed()


def test_a_launch_code_survives_a_redeem_that_fails_before_commit(monkeypatch):
    monkeypatch.setattr(routes, '_loopback', lambda req: None)
    codes = auth.LaunchCodes()
    code = codes.mint('p1', 'd1', ('observe',), None)

    def busy(command, args, **kw):
        raise RuntimeError('writer busy')
    req = SimpleNamespace(body={'code': code, 'platform': 'web'},
                          api=SimpleNamespace(launch=codes), run=busy)
    with pytest.raises(RuntimeError):
        routes.launch_redeem(req)
    req.run = lambda command, args, **kw: {'device_id': 'dev_1'}
    status, body = routes.launch_redeem(req)
    assert (status, body['device_id']) == (200, 'dev_1')


def test_an_empty_pair_scope_list_is_refused_not_widened(monkeypatch):
    monkeypatch.setattr(routes, '_loopback', lambda req: None)
    minted = []
    req = SimpleNamespace(body={'scopes': []},
                          principal={'scopes': list(auth.SCOPES), 'principal_id': 'p',
                                     'device_id': 'd'},
                          api=SimpleNamespace(pairing=SimpleNamespace(
                              mint=lambda grant: minted.append(grant) or 'code')))
    with pytest.raises(routes.Invalid):
        routes.pair_start(req)
    assert minted == []


def test_register_account_is_local_only(monkeypatch):
    calls = []
    req = SimpleNamespace(peer=('203.0.113.7', 4000), headers={'Host': 'archeus.example'},
                          body={'harness_id': 'h', 'label': 'l', 'auth_kind': 'k'},
                          api=SimpleNamespace(origin=SimpleNamespace(local_host=lambda h: True),
                                              resources=SimpleNamespace(
                                                  probe=lambda *a: calls.append(a))),
                          run=lambda *a: calls.append(a))
    with pytest.raises(routes.Refused):
        routes.register_account(req)
    assert calls == []


# ── G35: the broker stream ──

def test_a_response_cut_at_the_cap_is_reset_not_closed_clean():
    aborted, out = [], []
    b, _ = broker(send=lambda *a: Resp(chunks=[b'12345', b'67890']))
    _, token, _ = issued(b, limits=B.BrokerLimits(max_requests=3, max_response=7))
    row = b.serve(request(token=token), out.append, 'archeus.x', abort=lambda: aborted.append(1))
    assert aborted == [1] and row['bytes_out'] == 5 and b'12345' in b''.join(out)


def test_a_revoked_grant_resolves_no_destination_and_fetches_no_credential():
    touched = []
    b, _ = broker()
    bd, token, d = issued(b)
    b.revoke(bd.execution_id)
    b._resolve = lambda *a: touched.append('resolve') or ['93.184.216.34']
    b._credentials = lambda *a: touched.append('credentials') or {'x-api-key': 'sk-ant-api03-x'}
    req = SimpleNamespace(method='POST', target='/v1/messages', headers=[], body=BODY)
    with pytest.raises(B.Refused):
        b._forward(req, bd, d, lambda data: None, b._clock())
    assert touched == []
