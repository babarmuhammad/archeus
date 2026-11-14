"""T-1822: claude_sessions/omniroute.py branches no existing omniroute test pins:
URL joining and where the API key travels, malformed health and CLI payloads
(wrong types, null and junk rows), classify_failure precedence and digit
matching, dead-cache reads of corrupt rows, probe_models retry verdicts and key
leakage, ensure_running's spawn and poll loop, prepare_launch's error text,
and context_warning boundaries.

Source lines leaned on are named in each probe's docstring. Existing coverage
(tests/test_omniroute.py, tests/test_gaps8_omniroute_a/b.py,
tests/test_gaps12_omniroute_a.py, tests/test_gaps21_omniroute_a.py) is not
repeated here.

Strict xfails name the defect and file:line in their reason. Every fake is
installed at a seam the module reads at call time: urllib.request.urlopen,
proc.run, shutil.which, omniroute.time, omniroute.test_live, and the config
settings path. The autouse fixture makes any unfaked urlopen or proc.run raise
a BaseException, so it cannot be swallowed by the module's `except Exception`
and no socket or process is ever reached.
"""

import io
import json
import os
import socket
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

from claude_sessions import config as c
from claude_sessions import failover
from claude_sessions import gateway
from claude_sessions import omniroute
from claude_sessions import proc

KEY = 'sk-probe-SECRET-1822'


class _NoNetwork(BaseException):
    pass


class _NoProcess(BaseException):
    pass


class _Resp:
    def __init__(self, body=b'', headers=None):
        self._body = body
        self.headers = headers or {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Done:
    def __init__(self, stdout):
        self.stdout = stdout


@pytest.fixture(autouse=True)
def _sealed(monkeypatch, tmp_path):
    def no_net(*a, **k):
        raise _NoNetwork('unfaked urlopen')

    def no_proc(*a, **k):
        raise _NoProcess('unfaked proc.run')

    monkeypatch.setattr(c, 'settings_file', str(tmp_path / 'home' / 'archeus.json'))
    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', no_net)
    monkeypatch.setattr(proc, 'run', no_proc)
    monkeypatch.setattr(omniroute.shutil, 'which', lambda name: None)


def _serve(monkeypatch, body=b'', headers=None, exc=None):
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append((req, timeout))
        if exc is not None:
            raise exc
        return _Resp(body, headers)

    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', fake_urlopen)
    return calls


def _cli(monkeypatch, stdout):
    calls = []
    monkeypatch.setattr(omniroute.shutil, 'which', lambda name: '/bin/omniroute')

    def fake_run(args, **k):
        calls.append((args, k))
        return _Done(stdout)

    monkeypatch.setattr(proc, 'run', fake_run)
    return calls


def _seams(monkeypatch, reachable=False):
    rec = {'list': 0}
    monkeypatch.setattr(omniroute, 'is_reachable', lambda *a, **k: reachable)
    monkeypatch.setattr(omniroute, 'ensure_running', lambda *a, **k: (True, 'running'))

    def fake_list(*a, **k):
        rec['list'] += 1
        return [('only/this', 'x')]

    monkeypatch.setattr(omniroute, 'list_models', fake_list)
    monkeypatch.setattr(c, 'provider_env', lambda prof, model=None: {'ANTHROPIC_BASE_URL': 'http://h'})
    monkeypatch.setattr(failover, 'enabled', lambda prof: False)
    monkeypatch.setattr(gateway, 'ensure_running', lambda prof: (True, 'up'))
    return rec


# ---------------------------------------------------------------- URL and transport

def test_base_url_trailing_slashes_are_stripped_and_prefix_kept(monkeypatch):
    """Lines 151 (rstrip + join) and 172 (list_models -> _get). A trailing run of
    slashes must not leave a double slash, and a path prefix such as /omni must
    survive in front of /v1/models."""
    calls = _serve(monkeypatch, b'{"data": []}')
    omniroute.list_models('http://127.0.0.1:1/omni///')
    assert calls[0][0].full_url == 'http://127.0.0.1:1/omni/v1/models'


def test_api_key_travels_in_header_never_in_the_url(monkeypatch):
    """Lines 151-153 (_get adds Bearer only as a header) and 161-164 (is_reachable
    passes the key through). The key must not appear in the URL, where proxies
    and access logs would record it."""
    calls = _serve(monkeypatch, b'{}')
    assert omniroute.is_reachable('http://127.0.0.1:1', KEY) is True
    req = calls[0][0]
    assert req.get_header('Authorization') == f'Bearer {KEY}'
    assert KEY not in req.full_url
    assert '?' not in req.full_url


def test_no_authorization_header_without_a_key(monkeypatch):
    """Line 152 (`if api_key:`). An empty key must send no Authorization header at
    all, not 'Bearer '."""
    calls = _serve(monkeypatch, b'{}')
    omniroute.is_reachable('http://127.0.0.1:1', '')
    assert calls[0][0].has_header('Authorization') is False


def test_timeouts_are_forwarded_per_caller(monkeypatch):
    """Lines 150 (_get default 5), 161 (is_reachable default 3), 169-172
    (list_models uses _get default) and 161 again with the explicit timeout=2 that
    ensure_running passes at line 501. Each budget must reach urlopen unchanged."""
    calls = _serve(monkeypatch, b'{}')
    omniroute.is_reachable('http://h:1')
    omniroute.list_models('http://h:1')
    omniroute.is_reachable('http://h:1', timeout=2)
    assert [t for _req, t in calls] == [3, 5, 2]


def test_test_live_posts_a_minimal_json_body(monkeypatch):
    """Lines 577-582 (model defaults to AUTO_MODEL, max_tokens 8, one 'hi' turn) and
    583-584 (no Authorization without a key). An empty model string must fall back
    to the auto router, not be sent as ''."""
    calls = _serve(monkeypatch, b'', {'x-omniroute-model': 'auto/coding'})
    assert omniroute.test_live('http://h:1', '', '', timeout=7)[0] is True
    req, timeout = calls[0]
    assert timeout == 7
    assert req.get_method() == 'POST'
    assert req.get_header('Content-type') == 'application/json'
    assert req.has_header('Authorization') is False
    body = json.loads(req.data.decode('utf-8'))
    assert body == {'model': omniroute.AUTO_MODEL, 'max_tokens': 8,
                    'messages': [{'role': 'user', 'content': 'hi'}]}


def test_test_live_names_provider_when_model_header_is_absent(monkeypatch):
    """Lines 587-589. With no x-omniroute-model header the requested model is the
    one reported, and the provider header is still appended."""
    _serve(monkeypatch, b'', {'x-omniroute-provider': 'groq'})
    assert omniroute.test_live('http://h:1', 'm/1', '') == (
        True, 'm/1', 'routed to m/1 via groq')


def test_test_live_timeout_is_classified_as_a_budget_not_a_verdict(monkeypatch):
    """Lines 592-593 (generic exception -> (False, '', str(e))) feeding
    classify_failure at 295-296. A socket timeout is our budget expiring, so it
    must classify as 'timeout', never 'error' or 'gone'."""
    _serve(monkeypatch, exc=socket.timeout('timed out'))
    ok, used, msg = omniroute.test_live('http://h:1', 'm', '')
    assert (ok, used) == (False, '')
    assert omniroute.classify_failure(msg) == 'timeout'


def test_crlf_bodies_parse_for_http_and_cli(monkeypatch):
    """Lines 155 (JSON whitespace incl. CRLF is valid) and 535-539 (the CLI parse
    starts at the first brace, so a BOM or CRLF before it is skipped)."""
    _serve(monkeypatch, b'{\r\n "data": [\r\n {"id": "a/b"}\r\n]\r\n}\r\n')
    assert omniroute.list_models('http://h:1') == [('a/b', 'a/b')]
    _cli(monkeypatch, '﻿\r\n{"providers": [{"id": "x"}]}\r\n')
    assert omniroute.cli_connections()[0]['id'] == 'x'


def test_bom_prefixed_http_body_degrades_to_empty_and_never_raises(monkeypatch):
    """Line 155 decodes with 'utf-8', so a BOM stays in the text and json.loads
    rejects it. list_models (line 172) must fail closed to [] rather than raise.
    Whether a BOM is a defect is left open: RFC 8259 lets a parser reject one."""
    _serve(monkeypatch, b'\xef\xbb\xbf{"data": []}')
    assert omniroute.list_models('http://h:1') == []
    assert omniroute.is_reachable('http://h:1') is False


def test_list_models_null_and_empty_names_fall_back_to_the_id(monkeypatch):
    """Lines 175 (`m.get('name') or m['id']`) and 178-180 (_entries filters to dicts
    with a truthy id). A null or empty name must not become the label."""
    body = json.dumps({'data': [{'id': 'a/x', 'name': None},
                                {'id': 'a/y', 'name': ''}]}).encode()
    _serve(monkeypatch, body)
    assert omniroute.list_models('http://h:1') == [('a/x', 'a/x'), ('a/y', 'a/y')]


def test_entries_with_a_non_list_data_field_are_empty(monkeypatch):
    """Lines 179-180: `data` that is an object, not a list, yields no entries, so
    catalog and list_models both return empty rather than iterating dict keys."""
    _serve(monkeypatch, json.dumps({'data': {'id': 'x'}}).encode())
    assert omniroute.catalog('http://h:1') == []
    _serve(monkeypatch, json.dumps({'data': {'id': 'x'}}).encode())
    assert omniroute.list_models('http://h:1') == []


# ---------------------------------------------------------------- health payloads

def test_health_null_provider_row_defaults_to_unknown(monkeypatch):
    """Lines 196-198: a provider whose value is null takes every default: state
    UNKNOWN, zero failures, empty last_failure. Null is the only non-dict value
    the `or {}` guards handle, so it is the one that must not raise."""
    _serve(monkeypatch, json.dumps({'providerHealth': {'p': None}}).encode())
    h = omniroute.health('http://h:1')
    assert h['providers'] == [{'name': 'p', 'state': 'UNKNOWN', 'failures': 0,
                               'last_failure': ''}]


def test_health_null_lockouts_and_summary_become_empty(monkeypatch):
    """Lines 203 and 205: null `lockouts` and null `providerSummary` both fall back
    to [] and {} instead of leaking None to the GUI."""
    _serve(monkeypatch, json.dumps({'lockouts': None, 'providerSummary': None}).encode())
    h = omniroute.health('http://h:1')
    assert h == {'providers': [], 'lockouts': [], 'summary': {}}


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: claude_sessions/omniroute.py:199 health() calls .items() on a '
           'non-dict providerHealth, outside its try block, so a list raises')
def test_health_provider_health_list_does_not_raise(monkeypatch):
    """Line 199 (`for k, v in ph.items()`). Strict xfail: a malformed providerHealth
    list makes health() raise AttributeError instead of degrading to empty, and
    that raise escapes fetch_both and usable_models."""
    _serve(monkeypatch, json.dumps({'providerHealth': [{'state': 'CLOSED'}]}).encode())
    assert omniroute.health('http://h:1')['providers'] == []


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: claude_sessions/omniroute.py:201 health() calls .get on each '
           'lockout row, and a non-dict row raises; _entries (line 178-180) drops '
           'non-dict rows and this parser does not')
def test_health_junk_lockout_row_is_skipped(monkeypatch):
    """Lines 201-203 (lockout comprehension). Strict xfail: one string row in
    `lockouts` should be skipped, the way _entries skips a non-dict catalog row,
    and the dict row kept."""
    good = {'provider': 'p', 'model': 'p/m', 'reason': 'quota', 'remainingMs': 5}
    _serve(monkeypatch, json.dumps({'lockouts': ['junk', good]}).encode())
    h = omniroute.health('http://h:1')
    assert h['lockouts'] == [{'provider': 'p', 'model': 'p/m', 'reason': 'quota',
                              'remaining_ms': 5}]


def test_classify_models_treats_absent_owner_as_unknown_provider(monkeypatch):
    """Lines 267 (`owned_by or ''`) and 273 (no health row -> state UNKNOWN). An
    entry with owned_by null is still a candidate, not a crash and not an OPEN."""
    entries = [{'id': 'x/m', 'owned_by': None, 'context_length': 8000,
                'capabilities': {'tool_calling': True}}]
    usable, autos, excluded = omniroute.classify_models(entries, {'providers': []})
    assert usable == [{'id': 'x/m', 'label': 'x/m', 'provider': '',
                       'state': 'UNKNOWN', 'context': 8000}]
    assert autos == [] and excluded == {}


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: claude_sessions/omniroute.py:280 classify_models calls .get on '
           'capabilities, and a string there raises; _entries (line 178-180) treats '
           'malformed rows as absent')
def test_classify_models_string_capabilities_excluded_not_raised(monkeypatch):
    """Lines 271-281. Strict xfail: a catalog entry whose capabilities is a string
    should land in the 'no tool support' bucket, not stop the whole classification."""
    entries = [{'id': 'p/m', 'owned_by': 'p', 'context_length': 8000,
                'capabilities': 'tools'}]
    usable, _autos, excluded = omniroute.classify_models(entries, {'providers': []})
    assert usable == []
    assert excluded == {'p — no tool support': ['p/m']}


# ---------------------------------------------------------------- failure classes

def test_classify_failure_is_case_blind_and_ordered(monkeypatch):
    """Lines 295-304. Matching is lowercased, and the order is timeout, then 410,
    then limit/429/quota, then 403/401/permission. A 410 that also says quota is
    'gone' (permanent), not 'limited' (temporary)."""
    cf = omniroute.classify_failure
    assert cf('TIMED OUT after 20s') == 'timeout'
    assert cf('HTTP 410 Gone: Quota exceeded') == 'gone'
    assert cf('QUOTA exhausted') == 'limited'
    assert cf('HTTP 401: Unauthorized') == 'auth'
    assert cf('Permission denied') == 'auth'
    assert cf('') == 'error'
    assert cf(None) == 'error'


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/omniroute.py:298 classify_failure matches the bare '
           'digits 410 anywhere in the text, so an unrelated 4103 turns a 500 into a '
           'permanent gone, which record_result then stores for 7 days')
def test_classify_failure_digits_inside_other_numbers_do_not_decide(monkeypatch):
    """Lines 297-304. Strict xfail: a 500 whose body happens to contain 4103 should
    classify as 'error' (a transient, no verdict), not as 'gone'. Because save_dead
    persists gone/auth for 7 days (lines 386-387, _DEAD_TTL line 307), the wrong
    class suppresses a working model for a week."""
    assert omniroute.classify_failure('HTTP 500: upstream request 4103 failed') == 'error'


# ---------------------------------------------------------------- dead / alive cache

def _write_cache(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding='utf-8')


def _read_cache(path):
    return json.loads(path.read_text(encoding='utf-8'))


def test_corrupt_cache_file_reads_as_empty_for_both_readers(monkeypatch, tmp_path):
    """Lines 319-321 (_load_cache via jsonstore.load, which treats a corrupt file as
    the default) feeding load_dead (324-332) and load_alive (335-342). A cache that
    is not JSON must give no verdicts and no alive ids, not an exception."""
    path = tmp_path / 'home' / 'omniroute-dead.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{not json', encoding='utf-8')
    assert omniroute.load_dead() == {}
    assert omniroute.load_alive() == []


@pytest.mark.xfail(
    strict=True, raises=TypeError,
    reason='defect: claude_sessions/omniroute.py:332 load_dead subtracts a string ts, '
           'and one such row raises TypeError out of probe_models; load_alive (line 342) '
           'has the same expression')
def test_load_dead_one_bad_timestamp_does_not_break_the_others(monkeypatch, tmp_path):
    """Lines 330-332. Strict xfail: a row with a string timestamp should be skipped
    like the existing non-dict rows are, not stop load_dead. probe_models calls it
    at line 447, so the raise would abort a whole verify run."""
    path = tmp_path / 'home' / 'omniroute-dead.json'
    now = omniroute.time.time()
    _write_cache(path, {'bad': {'status': 'gone', 'ts': 'yesterday'},
                        'ok': {'status': 'gone', 'ts': now}})
    monkeypatch.setattr(omniroute, 'dead_path', lambda: str(path))
    assert omniroute.load_dead() == {'ok': 'gone'}


def test_save_dead_clear_discards_rows_not_in_the_new_results(monkeypatch, tmp_path):
    """Lines 370-382: clear=True starts from an empty dict, so an earlier 'works' row
    is dropped. gui_api.py:3885 passes clear=full, so a full verify must replace the
    cache rather than merge into it."""
    path = tmp_path / 'home' / 'omniroute-dead.json'
    monkeypatch.setattr(omniroute, 'dead_path', lambda: str(path))
    _write_cache(path, {'old': {'status': 'works', 'ts': 1}})
    omniroute.save_dead([{'id': 'new', 'ok': True}], clear=True)
    assert set(_read_cache(path)) == {'new'}


def test_save_dead_limited_and_skipped_results_leave_existing_rows(monkeypatch, tmp_path):
    """Lines 386-389: only works, gone, auth and timeout write or pop. A 'limited' or
    'skipped' result must neither overwrite a row nor add one, because a quota
    window resets on a timer and is not a verdict."""
    path = tmp_path / 'home' / 'omniroute-dead.json'
    monkeypatch.setattr(omniroute, 'dead_path', lambda: str(path))
    _write_cache(path, {'x': {'status': 'works', 'ts': 1}})
    omniroute.save_dead([{'id': 'x', 'ok': False, 'status': 'limited'},
                         {'id': 'y', 'ok': False, 'status': 'skipped'}])
    assert _read_cache(path) == {'x': {'status': 'works', 'ts': 1}}


def test_record_result_limited_failure_is_never_persisted(monkeypatch, tmp_path):
    """Lines 410-416. A 429-style failure classifies as 'limited', which save_dead
    ignores, so record_result writes no verdict for the model. The file may be
    created, but it must hold no row for the id."""
    path = tmp_path / 'home' / 'omniroute-dead.json'
    monkeypatch.setattr(omniroute, 'dead_path', lambda: str(path))
    omniroute.record_result('p/m', False, 'HTTP 429: rate limit')
    stored = _read_cache(path) if path.exists() else {}
    assert 'p/m' not in stored


def test_dead_path_sits_beside_the_settings_file(monkeypatch, tmp_path):
    """Lines 310-313: the dead-model cache lives in the settings directory, and the
    settings path is read at call time, so a monkeypatched settings path moves it."""
    home = tmp_path / 'elsewhere' / 'archeus.json'
    monkeypatch.setattr(c, 'settings_file', str(home))
    assert omniroute.dead_path() == os.path.join(str(home.parent), 'omniroute-dead.json')


# ---------------------------------------------------------------- probe_models

def test_probe_drops_falsy_and_duplicate_ids_before_probing(monkeypatch):
    """Lines 444-446: duplicates are removed (dict.fromkeys), and None and '' are
    dropped, so each real id is tested exactly once and the result list has one
    entry for it."""
    seen = []

    def fake_live(base, mid, key='', timeout=0):
        seen.append(mid)
        return True, mid, 'ok'

    monkeypatch.setattr(omniroute, 'test_live', fake_live)
    out = omniroute.probe_models('http://h:1', ['a/1', '', None, 'a/1'], skip={}, workers=1)
    assert seen == ['a/1']
    assert [r['id'] for r in out] == ['a/1']


def test_probe_retry_reports_its_own_verdict(monkeypatch):
    """Lines 477-484. A first-round timeout is retried at double budget, and the
    retry's own verdict replaces it: here a 401 becomes 'auth', tagged '(on retry)'.
    The retry must not keep the stale 'timeout' status."""
    answers = iter([(False, '', 'timed out'), (False, '', 'HTTP 401: no')])
    budgets = []

    def fake_live(base, mid, key='', timeout=0):
        budgets.append(timeout)
        return next(answers)

    monkeypatch.setattr(omniroute, 'test_live', fake_live)
    out = omniroute.probe_models('http://h:1', ['a/1'], skip={}, workers=1, timeout=4)
    assert budgets == [4, 8]
    assert out[0]['status'] == 'auth'
    assert out[0]['detail'].endswith('(on retry)')


def test_probe_never_leaks_the_key_into_results(monkeypatch):
    """Lines 438-442 (result dict carries detail text from test_live) and 591-593
    (HTTPError body and str(e) become detail). The key is sent in a header only;
    no failure path may copy it into a detail string."""
    cases = [
        urllib.error.URLError('connection refused'),
        urllib.error.HTTPError('http://h:1/v1/messages', 401, 'Unauthorized', {},
                               io.BytesIO(b'bad credentials')),
        socket.timeout('timed out'),
    ]
    for exc in cases:
        _serve(monkeypatch, exc=exc)
        out = omniroute.probe_models('http://h:1', ['a/1'], api_key=KEY,
                                     skip={}, workers=1, timeout=1)
        assert out and all(KEY not in r['detail'] for r in out), repr(exc)


# ---------------------------------------------------------------- ensure_running

def test_ensure_running_reports_a_spawn_that_could_not_start(monkeypatch):
    """Lines 503-508: the binary exists but proc.run returns None (it could not be
    run at all). The message must say so, and no poll loop or sleep may follow."""
    monkeypatch.setattr(omniroute, 'is_reachable', lambda *a, **k: False)
    monkeypatch.setattr(omniroute.shutil, 'which', lambda name: '/bin/omniroute')
    monkeypatch.setattr(proc, 'run', lambda *a, **k: None)
    assert omniroute.ensure_running('http://h:1') == (False, 'could not start OmniRoute')


def test_ensure_running_spawns_once_then_polls_until_reachable(monkeypatch):
    """Lines 501-514. Unreachable at first, the daemon is spawned with
    `serve --daemon` and timeout 15, then polled once per second until it answers.
    Clock and sleep are faked, so there is no real wait."""
    probes = iter([False, False, True])
    spawned = []
    now = [0.0]
    sleeps = []

    def fake_sleep(s):
        sleeps.append(s)
        now[0] += s

    monkeypatch.setattr(omniroute, 'is_reachable', lambda *a, **k: next(probes))
    monkeypatch.setattr(omniroute, 'time', SimpleNamespace(time=lambda: now[0], sleep=fake_sleep))
    monkeypatch.setattr(omniroute.shutil, 'which', lambda name: '/bin/omniroute')

    def fake_run(args, **k):
        spawned.append((args, k.get('timeout')))
        return _Done('')

    monkeypatch.setattr(proc, 'run', fake_run)
    assert omniroute.ensure_running('http://h:1') == (True, 'started')
    assert spawned == [(['/bin/omniroute', 'serve', '--daemon'], 15)]
    assert sleeps == [1]


def test_ensure_running_gives_up_at_the_deadline(monkeypatch):
    """Lines 509-514. Never reachable: the loop runs until its deadline and returns
    the 'check it manually' message. The clock advances only through the fake sleep,
    so the number of polls is fixed by the timeout."""
    now = [0.0]
    sleeps = []

    def fake_sleep(s):
        sleeps.append(s)
        now[0] += s

    monkeypatch.setattr(omniroute, 'is_reachable', lambda *a, **k: False)
    monkeypatch.setattr(omniroute, 'time', SimpleNamespace(time=lambda: now[0], sleep=fake_sleep))
    monkeypatch.setattr(omniroute.shutil, 'which', lambda name: '/bin/omniroute')
    monkeypatch.setattr(proc, 'run', lambda *a, **k: _Done(''))
    ok, msg = omniroute.ensure_running('http://h:1', timeout=3)
    assert ok is False
    assert msg == 'OmniRoute did not come up in time — check it manually'
    assert len(sleeps) == 3


# ---------------------------------------------------------------- CLI payloads

def test_cli_truncated_json_returns_none_for_both_callers(monkeypatch):
    """Lines 535-541: a cut-off object fails json.loads, _cli returns None, and
    cli_connections gives [] while cli_test_connection reports the CLI as
    unavailable. Neither may raise."""
    _cli(monkeypatch, '{"providers": [')
    assert omniroute.cli_connections() == []
    ok, msg = omniroute.cli_test_connection('openai')
    assert ok is False and msg == 'omniroute CLI not available'


def test_cli_missing_providers_key_is_an_empty_list(monkeypatch):
    """Line 550: `providers` absent (not null) defaults to [] through the get default."""
    _cli(monkeypatch, '{}')
    assert omniroute.cli_connections() == []


@pytest.mark.xfail(
    strict=True, raises=TypeError,
    reason='defect: claude_sessions/omniroute.py:550 iterates the providers value, and '
           'a null there (key present, value null) is None, which the get default does not catch')
def test_cli_null_providers_is_an_empty_list(monkeypatch):
    """Line 550. Strict xfail: `{"providers": null}` should give [], as an absent key
    does, instead of raising TypeError from iterating None."""
    _cli(monkeypatch, '{"providers": null}')
    assert omniroute.cli_connections() == []


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: claude_sessions/omniroute.py:551 calls .get on each provider row, and a '
           'non-dict row raises; _entries (line 178-180) skips non-dict rows and this does not')
def test_cli_non_object_provider_row_is_skipped(monkeypatch):
    """Lines 549-553. Strict xfail: a string row among provider rows should be skipped,
    keeping the object row, the way _entries treats a junk catalog row."""
    _cli(monkeypatch, '{"providers": ["junk", {"id": "x", "testStatus": "PASS"}]}')
    assert [p['id'] for p in omniroute.cli_connections()] == ['x']


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/omniroute.py:567 returns (False, "ok") when valid is '
           'false and no error text is given, so a failed check reads as ok')
def test_cli_test_connection_failure_without_error_text_is_not_ok(monkeypatch):
    """Line 567 (`data.get('error') or 'ok'`). Strict xfail: a failed test with no
    error field must not report the message 'ok'. The check's own result is (False),
    but its text contradicts it."""
    _cli(monkeypatch, '{"valid": false}')
    ok, msg = omniroute.cli_test_connection('openai')
    assert ok is False
    assert msg != 'ok'


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/omniroute.py:567 applies bool() to valid, so the '
           'string "false" is truthy and a failed connection reads as a success')
def test_cli_test_connection_string_valid_is_not_success(monkeypatch):
    """Line 567 (`bool(data.get('valid'))`). Strict xfail: the CLI contract is a JSON
    boolean, but a string "false" must still fail closed, since bool() of any non-empty
    string is True and the check would report success."""
    _cli(monkeypatch, '{"valid": "false", "error": "bad key"}')
    ok, _msg = omniroute.cli_test_connection('openai')
    assert ok is False


# ---------------------------------------------------------------- prepare_launch

def _generic(**over):
    return c.new_profile(**{'id': 'p', 'kind': 'generic', 'base_url': 'http://h:1', **over})


def test_unset_base_url_is_named_in_the_refusal(monkeypatch):
    """Lines 99-103. A generic profile with base_url None, unreachable, must be
    refused with the '(unset)' placeholder, not 'None' and not a crash."""
    _seams(monkeypatch, reachable=False)
    with pytest.raises(RuntimeError, match=r'Provider not reachable at \(unset\)'):
        omniroute.prepare_launch('m', _generic(base_url=None))


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/omniroute.py:103 echoes base_url into the RuntimeError, '
           'and a base_url carrying user:password userinfo puts that password in the message')
def test_userinfo_password_in_base_url_is_not_echoed(monkeypatch):
    """Line 103. Strict xfail: a refusal message is shown in the GUI and logs, so a
    password embedded in the base_url must be masked or left out. The reachability
    seam is faked, so no request is made."""
    _seams(monkeypatch, reachable=False)
    with pytest.raises(RuntimeError) as info:
        omniroute.prepare_launch('m', _generic(base_url='http://user:hunter2@127.0.0.1:1'))
    assert 'hunter2' not in str(info.value)


def test_omniroute_profile_with_no_model_skips_catalogue_validation(monkeypatch):
    """Lines 118-122. With model None the validation branch is skipped, so no catalogue
    fetch happens and the launch proceeds even though the catalogue lists other ids."""
    rec = _seams(monkeypatch)
    prof = c.new_profile(id='p', kind='omniroute', model='', base_url='http://h:1', api_key='')
    env, warn = omniroute.prepare_launch(None, prof)
    assert env == {'ANTHROPIC_BASE_URL': 'http://h'}
    assert warn == ''
    assert rec['list'] == 0


# ---------------------------------------------------------------- context_warning

def test_context_warning_threshold_is_strict_at_sixty_percent(monkeypatch):
    """Lines 140-143. With window 20000 the limit is 12000. An estimate of exactly
    12000 is allowed (strict `>`), and one token more warns. ctx_bytes 8000 gives
    10000 + 2000 = 12000."""
    assert omniroute.context_warning({'context_tokens': 20000}, 8000) == ''
    assert 'may degrade' in omniroute.context_warning({'context_tokens': 20000}, 8004)


def test_context_warning_without_window_fires_only_above_18000(monkeypatch):
    """Lines 144-146. No window set: the floor is 18000. An estimate of exactly 18000
    is quiet, and 18001 gets the num_ctx advice."""
    prof = {'context_tokens': 0}
    assert omniroute.context_warning(prof, 32000) == ''
    assert 'num_ctx' in omniroute.context_warning(prof, 32004)


def test_context_warning_float_string_window_falls_back_to_the_floor(monkeypatch):
    """Lines 136-139. A window of '8000.5' fails int() and is treated as unset, so the
    18000 floor applies. A small payload must then be quiet, not judged against 8000."""
    assert omniroute.context_warning({'context_tokens': '8000.5'}, 100) == ''


# ---------------------------------------------------------------- order_fairly

def test_order_fairly_empty_input_and_alive_only_ids(monkeypatch):
    """Lines 354-367. Empty input gives []. An alive id that is not in the input is
    never added, so ordering can only reorder what the caller asked for."""
    assert omniroute.order_fairly([], alive=['x/1']) == []
    assert omniroute.order_fairly(['a/1'], alive=['z/9']) == ['a/1']
