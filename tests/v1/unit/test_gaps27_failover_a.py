"""Gap probes for claude_sessions/failover.py (T-1824).

Not yet pinned by tests/test_failover.py, tests/test_gaps6_claude_sessions_failover_a.py
(passthrough hop-by-hop, guard, Content-Length refusals), tests/test_gaps6_claude_sessions_failover_b.py
(budget, retry body, error draining, exhaustion) or tests/test_gaps10_failover_a.py
(serve_cli, candidates strip/dedupe, port_of fallback).

Probes, in file order:
- hop-by-hop names dropped in any case, and the Connection-listed header defect (failover.py:88-92, 252-254)
- duplicate header values: the dict comprehension keeps only the last (failover.py:253-254, defect)
- oversized header value is forwarded untruncated (failover.py:252-254)
- client credentials replaced, never duplicated; no key means none forwarded (failover.py:256-260)
- client Content-Length replaced by the real length (failover.py:255)
- upstream echoing the profile key lands in failover.log unredacted (failover.py:431-432, 442; defect)
- zero candidates passes through and opens nothing (failover.py:397-400)
- 302 is not an error and is relayed, not failed over (failover.py:420, 438-441)
- 429, 500 and 529 on a non-final candidate fail over (failover.py:420)
- null, zero and blank entries are dropped from candidates (failover.py:119-129)
- failover_models as a plain string is split into characters (failover.py:124, 133; defect)
- non-integer port in a profile makes ensure_running raise (failover.py:137-138, 158-166; defect)
- malformed providers setting and entries (config.py:614-617, 620-631)

Seams: object.__new__(_Handler) with _profile, _open, _relay, _passthrough, _learn and
_json replaced by recorders; scripted fake responses and connections; the settings
path is pinned under tmp_path. The one real-_note probe writes only to tmp_path.
Daemon.ensure is replaced where a probe would reach it. No socket, subprocess or home read.
"""

import email.message
import io
import json

import pytest

from claude_sessions import config as _c
from claude_sessions import failover


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))


class _Conn:
    def __init__(self):
        self.closed = 0

    def close(self):
        self.closed += 1


class _Resp:
    def __init__(self, status, body=b''):
        self.status = status
        self._body = body

    def read(self, n=-1):
        data, self._body = self._body, b''
        return data


def _handler(headers=None, note=False):
    h = object.__new__(failover._Handler)
    h.command = 'POST'
    h.path = '/v1/messages'
    h.headers = email.message.Message()
    for k, v in (headers or []):
        h.headers[k] = v
    h.rfile = io.BytesIO(b'')
    h.wfile = io.BytesIO()
    h.close_connection = False
    h.relayed = []
    h.jsons = []
    h.passed = []
    h.learned = []
    h._learn = lambda model, ok, detail: h.learned.append((model, ok, detail))
    h._relay = lambda resp, conn, extra: h.relayed.append((resp, conn, extra))
    h._json = lambda code, payload: h.jsons.append((code, payload))
    h._passthrough = lambda body: h.passed.append(body)
    if not note:
        h._note = lambda *a: None
    return h


def _script(h, steps, profile):
    h.opened = []
    h._profile = lambda: profile

    def _open(prof, body, timeout=None):
        model = json.loads(body)['model']
        h.opened.append(model)
        step = steps[model]
        if isinstance(step, BaseException):
            raise step
        return _Conn(), step

    h._open = _open
    return h


def _body(model):
    return json.dumps({'model': model, 'max_tokens': 4,
                       'messages': [{'role': 'user', 'content': 'hi'}]}).encode('utf-8')


def test_hop_by_hop_names_are_dropped_in_any_letter_case():
    """failover.py:88-92 (_HOP_BY_HOP) and :253-254 (lower-cased membership test)."""
    h = _handler([('KEEP-ALIVE', '5'), ('Proxy-Connection', 'x'), ('TE', 'trailers'),
                  ('Upgrade', 'h2c'), ('accept-ENCODING', 'gzip'), ('Transfer-Encoding', 'chunked'),
                  ('anthropic-version', '2023-06-01')])
    out = h._fwd_headers(3, {'api_key': ''})
    lower = {k.lower() for k in out}
    assert not lower & {'keep-alive', 'proxy-connection', 'te', 'upgrade',
                        'accept-encoding', 'transfer-encoding'}
    assert out['anthropic-version'] == '2023-06-01'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/failover.py:253-254 _fwd_headers ignores '
                          'header names listed in the Connection header (RFC 7230 6.1), so a '
                          'hop-by-hop header named there is forwarded upstream')
def test_connection_listed_header_is_not_forwarded():
    """failover.py:253-254: only the fixed _HOP_BY_HOP set is filtered, not the
    names a Connection header lists."""
    h = _handler([('Connection', 'X-Trace-Hop'), ('X-Trace-Hop', 'abc'),
                  ('anthropic-version', '2023-06-01')])
    out = h._fwd_headers(0, {'api_key': ''})
    assert 'X-Trace-Hop' not in out and 'x-trace-hop' not in {k.lower() for k in out}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/failover.py:253-254 dict comprehension over '
                          'headers.items() keeps only the last of two same-name headers, so '
                          'the first anthropic-beta value is silently dropped')
def test_duplicate_header_values_are_not_silently_dropped():
    """failover.py:253-254: headers.items() yields both occurrences and the dict
    keeps one of them."""
    h = _handler([('anthropic-beta', 'feature-a'), ('anthropic-beta', 'feature-b')])
    out = h._fwd_headers(0, {'api_key': ''})
    value = [v for k, v in out.items() if k.lower() == 'anthropic-beta']
    assert len(value) == 1 and 'feature-a' in value[0] and 'feature-b' in value[0]


def test_oversized_header_value_is_forwarded_untruncated():
    """failover.py:252-254: nothing caps a header value on the way up."""
    big = 'v' * 65536
    h = _handler([('x-big', big)])
    out = h._fwd_headers(0, {'api_key': ''})
    assert out['x-big'] == big


def test_client_credentials_are_replaced_not_duplicated():
    """failover.py:256-260: the client's x-api-key and Authorization are dropped by
    the hop-by-hop filter, then the profile key is set once in each slot."""
    h = _handler([('x-api-key', 'client-old'), ('Authorization', 'Bearer client-old')])
    out = h._fwd_headers(0, {'api_key': 'profile-new'})
    assert out['Authorization'] == 'Bearer profile-new'
    assert out['x-api-key'] == 'profile-new'
    assert [k for k in out if k.lower() == 'authorization'] == ['Authorization']
    assert [k for k in out if k.lower() == 'x-api-key'] == ['x-api-key']
    assert 'client-old' not in ''.join(out.values())


def test_no_profile_key_forwards_no_client_credentials():
    """failover.py:256-260: with no key on the profile, the client's own credential
    headers are still stripped (hop-by-hop) and nothing replaces them."""
    h = _handler([('x-api-key', 'client-old'), ('Authorization', 'Bearer client-old')])
    out = h._fwd_headers(0, {'api_key': ''})
    assert not {k.lower() for k in out} & {'authorization', 'x-api-key'}


def test_client_content_length_is_replaced_by_the_real_length():
    """failover.py:255: the client's Content-Length is dropped and the length of the
    body actually sent is written instead."""
    h = _handler([('Content-Length', '999')])
    out = h._fwd_headers(5, {'api_key': ''})
    assert out['Content-Length'] == '5'
    assert [k for k in out if k.lower() == 'content-length'] == ['Content-Length']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/failover.py:431-432 and :442 write the upstream '
                          'error text to failover.log through _brief and _note without redact(), '
                          'so a key echoed in an upstream 401 is logged in clear (passthrough at '
                          ':327 does redact)')
def test_profile_key_echoed_by_upstream_is_not_written_to_failover_log(monkeypatch, tmp_path):
    """failover.py:428-435: a non-final 401 whose body echoes the profile key goes
    into the routing log line. Real _note is used so the log file is written."""
    key = 'sk-probe0123456789abcdef'
    profile = {'id': 'p', 'api_key': key, 'failover_models': ['fallback']}
    h = _handler(note=True)
    _script(h, {'primary': _Resp(401, json.dumps(
                {'error': {'message': 'invalid key %s' % key}}).encode('utf-8')),
                'fallback': _Resp(200)}, profile)
    h._failover(_body('primary'))
    log = (tmp_path / 'failover.log').read_text(encoding='utf-8')
    assert key not in log


def test_zero_candidates_pass_through_and_open_nothing():
    """failover.py:397-400: a primary of '' with no fallbacks gives zero candidates,
    which takes the single-shot passthrough rather than a failover loop."""
    h = _handler()
    _script(h, {}, {'id': 'p', 'failover_models': []})
    h._failover(_body(''))
    assert h.passed == [_body('')]
    assert h.opened == [] and h.relayed == [] and h.jsons == []


def test_302_is_not_an_error_and_is_relayed_without_failover():
    """failover.py:420 tests >= 400 only; a redirect on the first candidate is
    committed and relayed, and the second candidate is never opened."""
    h = _handler()
    first = _Resp(302)
    _script(h, {'a': first, 'b': _Resp(200)}, {'id': 'p', 'failover_models': ['b']})
    h._failover(_body('a'))
    assert h.opened == ['a']
    assert h.relayed[0][0] is first
    assert h.relayed[0][2]['X-Archeus-Attempts'] == '1'


@pytest.mark.parametrize('status', [429, 500, 529])
def test_error_on_non_final_candidate_fails_over(status):
    """failover.py:420-441: any status >= 400 on a non-final candidate moves on, and
    the served candidate's name and attempt count are stamped on the response."""
    h = _handler()
    _script(h, {'a': _Resp(status, b'{}'), 'b': _Resp(200)},
            {'id': 'p', 'failover_models': ['b']})
    h._failover(_body('a'))
    assert h.opened == ['a', 'b']
    assert h.relayed[0][2] == {'X-Archeus-Model': 'b', 'X-Archeus-Attempts': '2'}


def test_null_zero_and_blank_entries_are_dropped_from_candidates():
    """failover.py:119-129: str(m or '') turns None and 0 into blank, and the blank
    entries are skipped, so only real model names remain."""
    assert failover.candidates(None, {'failover_models': [None, 0, '', '   ', 'm']}) == ['m']
    assert failover.candidates('', {'failover_models': []}) == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason='defect: claude_sessions/failover.py:124 list(...failover_models) splits a '
                      'plain string into single characters, so a hand-edited "fallback" becomes '
                      'f, a, l, l, b, a, c, k candidates; enabled() at :133 iterates it the same way')
def test_failover_models_as_a_string_is_not_split_into_characters():
    """failover.py:124: a string value must not be read as a list of one-character models."""
    out = failover.candidates('main', {'failover_models': 'fallback'})
    assert out == ['main', 'fallback']


@pytest.mark.xfail(strict=True, raises=ValueError,
               reason='defect: claude_sessions/failover.py:137-138 port_of calls int() on the raw '
                      'profile port, and ensure_running:158-166 calls it outside any try, so a '
                      'hand-edited non-integer port raises instead of returning (False, message) '
                      'as its docstring says')
def test_non_integer_port_in_profile_makes_ensure_running_raise(monkeypatch):
    """failover.py:158-166 promises (ok, message) and never raises; port_of at
    :137-138 is evaluated before ensure is entered."""
    calls = []
    monkeypatch.setattr(failover._proxy.Daemon, 'ensure',
                        lambda self, *a, **k: calls.append(a) or (True, 'x'))
    result = failover.ensure_running({'id': 'p', 'port': 'abc'})
    assert result[0] is False and calls == []


def test_malformed_providers_setting_reads_as_no_profiles():
    """config.py:614-617: a providers value that is not a list reads as no profiles,
    and provider_profile('') is None without a lookup."""
    s = {'providers': 'oops'}
    assert _c.provider_profiles(s) == []
    assert _c.provider_profile('anything', s) is None
    assert _c.provider_profile('', {'providers': []}) is None


def test_providers_entries_without_an_id_or_not_a_dict_are_skipped():
    """config.py:617: junk entries and entries with no id are dropped; the good one
    keeps its id and gets every field filled in."""
    s = {'providers': ['junk', {'name': 'no id'}, {'id': 'ok', 'name': 'good'}]}
    got = _c.provider_profiles(s)
    assert [p['id'] for p in got] == ['ok']
    assert got[0]['name'] == 'good'
