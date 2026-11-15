"""Card T-2192 (P20 probe, gaps27 b): the API's auth, origin and presence gates called
directly with fake headers, no socket. Pins only what test_gaps27_api_auth_origin_a.py
and the api origin/auth suites do not already hold.

Strict xfails name two defects in the remote (tunnel) host handling:
auth.py:151-159 keeps an explicit :443 that a browser never sends, and auth.py:154-156
folds a non-ASCII name to ASCII before its check.

- test_a_tunnel_host_given_with_the_https_default_port_admits_its_browser - auth.py:151-159 xfail
- test_a_non_ascii_tunnel_host_is_refused_not_folded_to_ascii - auth.py:154-156 xfail
- test_a_bearer_token_prefix_is_case_sensitive - auth.py:59-65
- test_a_bearer_separator_may_be_several_spaces - auth.py:59-65
- test_a_lookalike_of_the_remote_host_is_not_it - auth.py:113-114
- test_a_lookalike_of_the_remote_origin_is_refused - auth.py:126-136
- test_two_origin_headers_are_refused_even_when_both_name_the_host - auth.py:133-134
- test_two_sec_fetch_site_headers_are_refused - auth.py:130-131
- test_a_credential_expiring_at_this_very_instant_is_not_live - auth.py:76-85
"""

from http.client import HTTPMessage

import pytest

from archeus.api import auth

PORT = 8777
HOST = '127.0.0.1:%d' % PORT
ORIGIN = 'http://' + HOST
REMOTE = 'pc.tailnet.ts.net'
GOOD = 'dev_' + 'A' * 43


def _message(pairs):
    msg = HTTPMessage()
    for key, value in pairs:
        msg[key] = value
    return msg


def _refused(host):
    try:
        auth.remote_host(host)
    except ValueError:
        return True
    return False


def _cred(**over):
    c = dict(token_hash=auth.token_hash(GOOD), principal_id='prn_x', device_id='dvc_x',
             device_state='ACTIVE', scopes=('observe',), expires_at=None, revoked_at=None)
    c.update(over)
    return c, auth.token_hash(GOOD)


# ── the tunnel host, as configured (auth.py:151-159) ──

@pytest.mark.xfail(strict=True, reason=(
    'auth.py:151-159 remote_host keeps an explicit :443, but a browser omits the https '
    'default port from its Host header, so host_ok refuses every browser request '
    'through that tunnel'))
def test_a_tunnel_host_given_with_the_https_default_port_admits_its_browser():
    assert auth.Origin(PORT, remote_hosts=(REMOTE + ':443',)).host_ok(REMOTE) is True


@pytest.mark.xfail(strict=True, reason=(
    'auth.py:154-156 remote_host lowercases before its ASCII-only fullmatch, so U+212A '
    'KELVIN SIGN folds to k and a non-ASCII name is accepted as a different ASCII host'))
def test_a_non_ascii_tunnel_host_is_refused_not_folded_to_ascii():
    assert _refused('pc.Keep.ts.net') is True


# ── bearer: the scheme is loose, the token prefix is exact (auth.py:59-65) ──

def test_a_bearer_token_prefix_is_case_sensitive():
    assert auth.bearer('Bearer DEV_' + 'A' * 43) is None


def test_a_bearer_separator_may_be_several_spaces():
    assert auth.bearer('Bearer   ' + GOOD) == GOOD


# ── Host and Origin lookalikes of a configured tunnel host ──

@pytest.mark.parametrize('host', [
    REMOTE + '.', 'PC.tailnet.ts.net', REMOTE + ':443', REMOTE + '.evil.example',
    'evil-pc.tailnet.ts.net', 'x@' + REMOTE, 'tailnet.ts.net', '[::1]',
])
def test_a_lookalike_of_the_remote_host_is_not_it(host):
    assert auth.Origin(PORT, remote_hosts=(REMOTE,)).host_ok(host) is False


@pytest.mark.parametrize('origin_value', [
    'https://PC.tailnet.ts.net', 'https://pc.tailnet.ts.net.', 'https://x@pc.tailnet.ts.net',
    'http://pc.tailnet.ts.net', 'https://pc.tailnet.ts.net.evil.example',
])
def test_a_lookalike_of_the_remote_origin_is_refused(origin_value):
    origin = auth.Origin(PORT, remote_hosts=(REMOTE,))
    assert origin.fetch_ok({'Host': REMOTE, 'Origin': origin_value}) is False


# ── repeated headers from a real client (auth.py:130-134) ──

def test_two_origin_headers_are_refused_even_when_both_name_the_host():
    origin = auth.Origin(PORT)
    assert origin.fetch_ok(_message([('Host', HOST), ('Origin', ORIGIN)])) is True
    assert origin.fetch_ok(_message([('Host', HOST), ('Origin', ORIGIN),
                                     ('Origin', ORIGIN)])) is False


def test_two_sec_fetch_site_headers_are_refused():
    origin = auth.Origin(PORT)
    assert origin.fetch_ok(_message([('Host', HOST), ('Sec-Fetch-Site', 'none'),
                                     ('Sec-Fetch-Site', 'none')])) is False


# ── the credential's expiry boundary (auth.py:85) ──

def test_a_credential_expiring_at_this_very_instant_is_not_live():
    c, h = _cred(expires_at='2026-06-01T00:00:00.000Z')
    assert auth.live(c, h, now='2026-06-01T00:00:00.000Z') is False
    assert auth.live(c, h, now='2026-05-31T23:59:59.999Z') is True
