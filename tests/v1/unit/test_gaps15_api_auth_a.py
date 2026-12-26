"""T-1508: uncovered branches of archeus/api/auth.py lines 58-146 (fetch metadata, the
attest stub, Origin/Host), ranked as the card asks: fetch refusals first, then the attest
stub, then boundaries. Pure functions only: plain dicts and email.message.Message
headers, no socket, no server, no user config.

Each test names the source branch whose removal or inversion it catches.
"""

import email.message

import pytest

from archeus.api import auth

PORT = 47123
HOST = '127.0.0.1:%d' % PORT
LOCAL = 'http://' + HOST
TUNNEL = 'pc.tailnet.ts.net'


def origin():
    return auth.Origin(PORT, remote_hosts=(TUNNEL,))


def test_fetch_refuses_cross_site_browser_request():
    # auth.py:130-131: an inverted site check would let a cross-site request through
    assert origin().fetch_ok({'Sec-Fetch-Site': 'cross-site', 'Host': HOST}) is False


def test_fetch_accepts_typed_navigation_and_same_origin():
    # auth.py:130: dropping 'none' from the accepted tuple refuses the address bar
    assert origin().fetch_ok({'Sec-Fetch-Site': 'none', 'Host': HOST}) is True
    assert origin().fetch_ok({'Sec-Fetch-Site': 'same-origin', 'Host': HOST,
                              'Origin': LOCAL}) is True


def test_fetch_refuses_same_site_sibling_subdomain():
    # auth.py:130: only same-origin and none pass; a sibling subdomain is same-site
    assert origin().fetch_ok({'Sec-Fetch-Site': 'same-site', 'Host': HOST}) is False


def test_fetch_site_value_is_matched_exactly():
    # auth.py:130: exact match is the contract; browsers send lowercase
    assert origin().fetch_ok({'Sec-Fetch-Site': 'Same-Origin', 'Host': HOST}) is False


def test_localhost_is_not_a_second_name_for_the_loopback_origin():
    # auth.py:132-133 (A41): Origin localhost with Host 127.0.0.1 is refused
    assert origin().fetch_ok({'Origin': 'http://localhost:%d' % PORT, 'Host': HOST}) is False


def test_tunnel_host_accepts_https_origin_only():
    # auth.py:133: origin_for() gives https for a remote host, so http is refused
    assert origin().fetch_ok({'Origin': 'https://' + TUNNEL, 'Host': TUNNEL}) is True
    assert origin().fetch_ok({'Origin': 'http://' + TUNNEL, 'Host': TUNNEL}) is False


def test_foreign_origin_and_absent_host_mean_the_local_origin():
    # auth.py:133: a foreign Origin is refused; with no Host origin_for(None) is local,
    # so an https Origin there is refused and the local http Origin is accepted
    assert origin().fetch_ok({'Origin': 'https://evil.example', 'Host': HOST}) is False
    assert origin().fetch_ok({'Origin': 'https://' + TUNNEL}) is False
    assert origin().fetch_ok({'Origin': LOCAL}) is True


def test_request_without_fetch_headers_is_not_a_browser_and_passes_here():
    # auth.py:129-133: neither header means the bearer check, not this one, gates it
    assert origin().fetch_ok({}) is True
    assert origin().fetch_ok({'Host': HOST}) is True


@pytest.mark.parametrize('peer', [('127.0.0.1', 5), ('203.0.113.9', 5), ('::1', 5), None, ''])
def test_attest_stub_says_user_for_every_peer(peer):
    # auth.py:93-96: the T-057 stub. This pins the stub, not R1-A: it must flip when R1-A
    # lands, so it is a plain pin and makes no defect claim
    assert auth.attest_user(peer) == auth.USER


@pytest.mark.parametrize('headers', [
    {'Sec-Fetch-Site': 'none', 'Host': HOST},
    {'Sec-Fetch-Site': 'cross-site', 'Host': HOST},
    {'Origin': LOCAL, 'Host': HOST},
    {'Origin': 'https://' + TUNNEL, 'Host': TUNNEL},
    {'Origin': 'https://evil.example', 'Host': HOST},
    {'Origin': 'http://localhost:%d' % PORT, 'Host': HOST},
    {},
])
def test_header_readers_agree_for_a_plain_dict_and_a_message(headers):
    # auth.py:125-133: server.py passes self.headers, an email.message whose get() ignores
    # case; the same header values must give the same answer through either reader
    msg = email.message.Message()
    for k, v in headers.items():
        msg[k] = v
    assert origin().fetch_ok(msg) == origin().fetch_ok(headers)
