"""fyq1509 (owner answer Q168, option B): a shown pairing code is withdrawn on the server.

The route takes {code} from the calling device. Only the device that started the code
can withdraw it; another device's, an unknown or an expired code answers withdrawn false
and stays live. A withdraw is not a failed redemption, so it never moves the breaker.

Fakes only: no socket, no Core, no home folder.
"""
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes

LOCAL = {'Host': 'localhost:8000'}
GRANT = {'starter': 'p1', 'device_id': 'dev-a', 'scopes': ['observe'], 'name': None,
         'host_label': None}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def codes(clock=None):
    return auth.PairingCodes(clock=clock or Clock())


def req(api_, body, device='dev-a', peer='127.0.0.1'):
    origin = SimpleNamespace(local_host=lambda host: host == LOCAL['Host'])
    return SimpleNamespace(api=SimpleNamespace(pairing=api_, origin=origin), body=body,
                           headers=LOCAL, peer=peer,
                           principal={'principal_id': 'p1', 'device_id': device,
                                      'scopes': ['observe', 'admin']})


def test_a_withdrawn_code_cannot_be_redeemed():
    c = codes()
    code = c.mint(dict(GRANT))
    assert c.withdraw(code, 'dev-a') is True
    assert c.redeem(code) is None


def test_another_devices_withdraw_leaves_the_code_redeemable():
    c = codes()
    code = c.mint(dict(GRANT))
    assert c.withdraw(code, 'dev-b') is False
    assert c.redeem(code)['starter'] == 'p1'


def test_withdraw_of_an_unknown_or_expired_code_answers_false():
    clock = Clock()
    c = auth.PairingCodes(clock=clock)
    assert c.withdraw('no-such-code', 'dev-a') is False
    expired = c.mint(dict(GRANT))
    clock.now += auth.PAIR_TTL_S + 1
    assert c.withdraw(expired, 'dev-a') is False


def test_withdraws_never_move_the_breaker():
    c = codes()
    for _ in range(auth.PairingCodes.FAIL_LIMIT + 5):
        assert c.withdraw('no-such-code', 'dev-a') is False
        assert c.withdraw(c.mint(dict(GRANT)), 'dev-a') is True
    assert c.redeem(c.mint(dict(GRANT))) is not None


def test_the_route_withdraws_the_callers_own_code():
    api_ = codes()
    code = api_.mint(dict(GRANT))
    assert routes.pair_withdraw(req(api_, {'code': code})) == (200, {'withdrawn': True})
    assert api_.redeem(code) is None


def test_the_route_answers_false_and_keeps_another_devices_code():
    api_ = codes()
    code = api_.mint(dict(GRANT))
    assert routes.pair_withdraw(req(api_, {'code': code}, device='dev-b')) == (
        200, {'withdrawn': False})
    assert api_.redeem(code) is not None


def test_the_route_refuses_a_remote_peer_before_it_touches_the_store():
    api_ = codes()
    code = api_.mint(dict(GRANT))
    with pytest.raises(routes.Refused) as e:
        routes.pair_withdraw(req(api_, {'code': code}, peer='10.0.0.5'))
    assert e.value.status == 403
    assert api_.redeem(code) is not None
