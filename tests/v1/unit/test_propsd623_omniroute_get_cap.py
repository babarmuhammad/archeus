"""T-3492: omniroute._get must cap how many bytes it takes from a peer it does
not trust, and must report a body it cannot parse as `_Answered` — not let a
parse-time crash escape and make a streaming host look dead.

Rig is the one this module is driven with elsewhere (test_fyq350_omniroute_retry):
`monkeypatch.setattr(omniroute.urllib.request, 'urlopen', fake)` restored by the
fixture, base_url is the discard port (a broken patch reaches nothing real),
api_key is 'SYNTHkey' — never a live token. The fake response is a context
manager holding a real io.BytesIO, so fp.tell() is the oracle for how many bytes
the module consumed. The cap constant is monkeypatched per test, never edited
in the source. No real network, no threads, no subprocess, no sleeps.
"""
import http.client
import io
import sys
import urllib.error

import pytest

from claude_sessions import omniroute

BASE = 'http://127.0.0.1:9'   # discard port: nothing real can be reached
KEY = 'SYNTHkey'


class _Body(io.BytesIO):
    """BytesIO that remembers its read position at close(): BytesIO.tell()
    raises once the file is closed, and the HTTPError arm closes its fp."""

    def __init__(self, data=b''):
        super().__init__(data)
        self.tell_at_close = None

    def close(self):
        self.tell_at_close = super().tell()
        super().close()


class _Ctx:
    """Fake urlopen result: a context manager around a real BytesIO."""

    def __init__(self, fp):
        self.fp = fp

    def __enter__(self):
        return self.fp

    def __exit__(self, *exc):
        return False


def _serve(monkeypatch, fp):
    """Patch urlopen to serve *fp*; returns the list that records every Request."""
    seen = []

    def fake(req, timeout=None):
        seen.append(req)
        return _Ctx(fp)

    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', fake)
    return seen


def _json_object_of(n):
    """A valid JSON object encoded to exactly *n* bytes."""
    prefix = '{"data": [], "pad": "'
    suffix = '"}'
    pad = n - len(prefix) - len(suffix)
    assert pad >= 0
    body = (prefix + 'a' * pad + suffix).encode('utf-8')
    assert len(body) == n
    return body


@pytest.fixture(autouse=True)
def _restore_recursion_limit():
    old = sys.getrecursionlimit()
    yield
    sys.setrecursionlimit(old)


def test_a_flooded_response_is_read_once_with_an_explicit_bound(monkeypatch):
    monkeypatch.setattr(omniroute, '_MAX_RESPONSE_BYTES', 4096, raising=False)
    fp = io.BytesIO(b'{"data":[' + b'x' * 200000)
    _serve(monkeypatch, fp)
    with pytest.raises(omniroute._Answered) as ei:
        omniroute._get(BASE, '/v1/models', KEY)
    # fp.tell() is the oracle: one bounded read, never a whole-flood drain.
    assert fp.tell() <= 4097
    msg = str(ei.value)
    assert '/v1/models' in msg       # the human sees *why* it was refused
    assert '4096' in msg             # and what the cap was


def test_a_body_of_exactly_the_cap_is_still_parsed(monkeypatch):
    monkeypatch.setattr(omniroute, '_MAX_RESPONSE_BYTES', 4096, raising=False)
    # exactly at the cap: a legitimate catalogue must NOT be truncated away
    _serve(monkeypatch, io.BytesIO(_json_object_of(4096)))
    d = omniroute._get(BASE, '/v1/models', KEY)
    assert isinstance(d, dict)
    assert d.get('data') == []
    # one byte over: refused as an answer, not silently truncated
    _serve(monkeypatch, io.BytesIO(_json_object_of(4097)))
    with pytest.raises(omniroute._Answered):
        omniroute._get(BASE, '/v1/models', KEY)


def test_a_body_that_recurses_while_parsing_is_an_answer_not_a_dead_host(monkeypatch):
    monkeypatch.setattr(omniroute, '_MAX_RESPONSE_BYTES', 1 << 20, raising=False)
    monkeypatch.setattr(sys, 'getrecursionlimit', lambda: 300)
    sys.setrecursionlimit(300)       # restored by the autouse fixture, this test only
    deep = b'[' * 50000 + b']' * 50000
    # json.loads raises RecursionError on this body on this host (verified);
    # it must become _Answered inside _get, not escape to is_reachable's
    # `except Exception: return False` and record a live host as dead.
    _serve(monkeypatch, io.BytesIO(deep))
    with pytest.raises(omniroute._Answered):
        omniroute._get(BASE, '/v1/models', KEY)
    _serve(monkeypatch, io.BytesIO(deep))
    assert omniroute.is_reachable(BASE, KEY) is True


def test_the_cap_refusal_is_still_an_answer_for_reachability(monkeypatch):
    monkeypatch.setattr(omniroute, '_MAX_RESPONSE_BYTES', 4096, raising=False)
    # probe 1's flooded response: a host that streams is a LIVE host.
    _serve(monkeypatch, io.BytesIO(b'{"data":[' + b'x' * 200000))
    assert omniroute.is_reachable(BASE, KEY) is True
    _serve(monkeypatch, io.BytesIO(b'{"data":[' + b'x' * 200000))
    assert omniroute.list_models(BASE, KEY) == []


def test_the_http_error_arm_still_reraises_without_reading_its_body(monkeypatch):
    # That arm is promoted PROPOSED-423-7's ground; this probe proves this
    # card did not wander into it: re-raise, body unread (tell() == 0), closed.
    body = _Body(b'y' * 100000)

    def fake(req, timeout=None):
        raise urllib.error.HTTPError(BASE + '/v1/models', 404, 'not found',
                                     http.client.HTTPMessage(), body)

    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', fake)
    with pytest.raises(urllib.error.HTTPError):
        omniroute._get(BASE, '/v1/models', KEY)
    assert body.tell_at_close == 0
    assert body.closed


def test_the_routed_200_is_untouched_and_the_key_stays_out_of_every_message(monkeypatch):
    monkeypatch.setattr(omniroute, '_MAX_RESPONSE_BYTES', 4096, raising=False)
    body = b'{"data": [{"id": "m1", "name": "Model One"}]}'
    seen = _serve(monkeypatch, io.BytesIO(body))
    d = omniroute._get(BASE, '/v1/models', KEY)
    assert d == {'data': [{'id': 'm1', 'name': 'Model One'}]}
    assert len(seen) == 1
    assert seen[0].get_header('Authorization') == f'Bearer {KEY}'
    assert KEY not in repr(d)
