"""fyq1509: the whole path, one check. A code shown by pair/start and withdrawn through
pair/withdraw can no longer be redeemed; a withdraw of an unknown code answers false."""
import pytest

from v1.judge.http import request


@pytest.mark.core
def test_a_code_withdrawn_through_the_route_cannot_be_redeemed(tc):
    code = tc.http('POST', '/v1/devices/pair/start', body={'scopes': ['observe']}).json()['code']
    r = tc.http('POST', '/v1/devices/pair/withdraw', body={'code': code})
    assert (r.status, r.json()) == (200, {'withdrawn': True})
    r = request(tc.base_url, 'POST', '/v1/devices/pair/redeem',
                body={'code': code, 'platform': 'web'})
    assert (r.status, r.json()['error']) == (401, 'invalid_pairing_code')


@pytest.mark.core
def test_a_withdraw_of_an_unknown_code_answers_false(tc):
    r = tc.http('POST', '/v1/devices/pair/withdraw', body={'code': 'no-such-code'})
    assert (r.status, r.json()) == (200, {'withdrawn': False})
