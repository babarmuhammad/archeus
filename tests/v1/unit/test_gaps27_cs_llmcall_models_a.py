"""Probes for claude_sessions/llmcall.py (headless argv, run_headless, output
parsing) and claude_sessions/models.py (catalogue fetch, cache, alias, roster,
retired pins).

Every seam is faked by an autouse guard: subprocess.Popen and socket.socket
raise, urlopen raises, events.record, quota.note_failure and proc.kill_tree
record instead of acting, the cache path is under tmp_path, and the OAuth token
and settings are empty. Each test then swaps in only the fake it needs.

Strict xfails name the defect in the reason. Each one is a premise taken from a
docstring or a sibling contract in the same module, not from the probe itself.
"""

import http.client
import io
import json
import socket
import subprocess
import urllib.error

import pytest

from archeus.core.redact import redact
from claude_sessions import events, llmcall, models as m, proc, quota
from claude_sessions.sessions import HEADLESS_MARK

FAKE_TOKEN = 'FAKE-TOKEN-NOT-REAL-0000'
FAKE_OAT = 'sk-ant-oat01-' + 'Q' * 40


class Rig:
    pass


@pytest.fixture(autouse=True)
def guard(monkeypatch, tmp_path):
    r = Rig()
    r.events, r.noted, r.killed = [], [], []
    r.cache = tmp_path / 'archeus-models.json'

    def no_spawn(*a, **k):
        raise AssertionError('a probe tried to start a process')

    def no_socket(*a, **k):
        raise AssertionError('a probe tried to open a socket')

    monkeypatch.setattr(subprocess, 'Popen', no_spawn)
    monkeypatch.setattr(socket, 'socket', no_socket)
    monkeypatch.setattr(events, 'record', lambda *a, **k: r.events.append((a, k)) or True)
    monkeypatch.setattr(quota, 'note_failure', lambda *a, **k: r.noted.append((a, k)))
    monkeypatch.setattr(proc, 'kill_tree', lambda p: r.killed.append(p))
    monkeypatch.setattr(m, '_cache_path', lambda: str(r.cache))
    monkeypatch.setattr(m, '_token', lambda: '')
    monkeypatch.setattr(m._c, 'load_settings', lambda: {})

    def no_urlopen(*a, **k):
        raise AssertionError('a probe tried to send a request')

    monkeypatch.setattr(m.urllib.request, 'urlopen', no_urlopen)
    return r


class FakeProc:
    def __init__(self, rc=0, stdout='', comm_exc=None):
        self.pid = 4242
        self.returncode = rc
        self._stdout = stdout
        self._comm_exc = comm_exc
        self.received = None

    def poll(self):
        return self.returncode

    def communicate(self, input=None, timeout=None):
        self.received = input
        if self._comm_exc is not None:
            raise self._comm_exc
        return (self._stdout, None)


def _spawn(monkeypatch, fp):
    seen = []

    def fake(cmd, **kw):
        seen.append((cmd, kw))
        return fp

    monkeypatch.setattr(subprocess, 'Popen', fake)
    return seen


class _Resp(io.BytesIO):
    def __init__(self, body, exc=None):
        super().__init__(body)
        self._exc = exc

    def read(self, *a):
        if self._exc is not None:
            raise self._exc
        return super().read(*a)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _answer(monkeypatch, body=b'{"data": []}', exc=None, err=None):
    calls = []

    def fake(req, timeout=0):
        calls.append(req)
        if err is not None:
            raise err
        return _Resp(body, exc)

    monkeypatch.setattr(m.urllib.request, 'urlopen', fake)
    return calls


def _row(mid, created='2025-06-01T00:00:00Z', **extra):
    d = {'id': mid, 'family': m.family(mid), 'created': created, 'label': mid}
    d.update(extra)
    return d


def _write_cache(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f)


# ── llmcall: argv and stdin for one headless call ─────────────────────────────

def test_option_shaped_model_stays_one_value_after_model_flag():
    argv, _ = llmcall.build_headless_args('claude', 'hi', model='--dangerously-skip-permissions')
    assert argv[argv.index('--model') + 1] == '--dangerously-skip-permissions'
    assert argv.count('--dangerously-skip-permissions') == 1


def test_option_shaped_prompt_never_reaches_argv():
    argv, stdin = llmcall.build_headless_args('claude', '--help --dangerously-skip-permissions')
    assert not any(a.startswith('--help') for a in argv)
    assert stdin.startswith('--help --dangerously-skip-permissions')


@pytest.mark.parametrize('model', [None, ''])
def test_absent_model_adds_no_model_flag(model):
    argv, _ = llmcall.build_headless_args('claude', 'p', model=model)
    assert '--model' not in argv


def test_none_prompt_is_empty_text_plus_mark():
    _, stdin = llmcall.build_headless_args('claude', None)
    assert stdin == '\n\n' + HEADLESS_MARK


def test_prompt_nul_crlf_and_size_pass_through_unchanged():
    prompt = 'a\x00b\r\nc' + ('x' * 2_000_000)
    _, stdin = llmcall.build_headless_args('claude', prompt)
    assert stdin == prompt + '\n\n' + HEADLESS_MARK


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/llmcall.py:56 build_headless_args appends a non-str model "
    "(list) straight into argv; subprocess cannot take it, so the failure moves "
    "to Popen and run_headless reports a misleading 'could not start claude'"))
def test_non_str_model_is_rejected_before_argv():
    argv, _ = llmcall.build_headless_args('claude', 'p', model=['opus'])
    assert all(isinstance(a, str) for a in argv)


# ── llmcall: run_headless with a faked Popen ──────────────────────────────────

def test_clean_exit_returns_empty_result_and_records_nothing(monkeypatch, guard):
    fp = FakeProc(rc=0, stdout='')
    _spawn(monkeypatch, fp)
    res = llmcall.run_headless(['claude', '-p'], 'hi')
    assert res == llmcall.Result(0, '', '', '', False)
    assert guard.events == [] and guard.noted == []


def test_stdin_text_reaches_communicate_unaltered(monkeypatch):
    fp = FakeProc(rc=0, stdout='ok')
    _spawn(monkeypatch, fp)
    llmcall.run_headless(['claude'], 'a\r\nb\x00c')
    assert fp.received == 'a\r\nb\x00c'


def test_timeout_kills_tree_and_reports_timed_out(monkeypatch, guard):
    fp = FakeProc(comm_exc=subprocess.TimeoutExpired(['claude'], 5))
    _spawn(monkeypatch, fp)
    res = llmcall.run_headless(['claude'], 'hi', timeout=5)
    assert res.timed_out is True and res.returncode is None
    assert guard.killed == [fp]
    assert len(guard.events) == 1


def test_huge_failing_stdout_is_cut_to_300_characters(monkeypatch, guard):
    fp = FakeProc(rc=1, stdout='no json here ' + 'z' * 50_000)
    _spawn(monkeypatch, fp)
    res = llmcall.run_headless(['claude'], 'hi')
    assert res.returncode == 1
    assert res.error.startswith('claude exited 1: no json here')
    assert len(res.error) <= len('claude exited 1: ') + 300
    assert len(guard.noted) == 1


def test_spawn_failure_with_str_argv0_returns_result(monkeypatch):
    def boom(cmd, **kw):
        raise OSError('no such file')

    monkeypatch.setattr(subprocess, 'Popen', boom)
    res = llmcall.run_headless(['no-such-exe-fx1', '-p'], 'hi')
    assert res.returncode is None
    assert res.error.startswith('could not start no-such-exe-fx1: ')


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/llmcall.py:119 ''.join(cmd[:1]) raises TypeError when argv0 "
    "is a pathlib.Path (Popen accepts PathLike), so a spawn failure escapes "
    "run_headless instead of returning Result(None, ..., 'could not start ...')"))
def test_spawn_failure_with_path_argv0_still_returns_result(monkeypatch):
    from pathlib import Path

    def boom(cmd, **kw):
        raise OSError('no such file')

    monkeypatch.setattr(subprocess, 'Popen', boom)
    res = llmcall.run_headless([Path('no-such-exe-fx1'), '-p'], 'hi')
    assert res.returncode is None
    assert res.error.startswith('could not start ')


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/llmcall.py:143-149 a non-zero exit puts the raw refusal, "
    "token and all, into Result.error, which gui_api shows to the user; only the "
    "event log is redacted (events.record). The redactor is not applied here"))
def test_failure_error_text_does_not_carry_an_oauth_token(monkeypatch):
    envelope = json.dumps({'result': 'auth failed for ' + FAKE_OAT, 'is_error': True})
    fp = FakeProc(rc=1, stdout=envelope)
    _spawn(monkeypatch, fp)
    res = llmcall.run_headless(['claude'], 'hi')
    assert FAKE_OAT not in res.error


def test_the_log_redactor_masks_an_oauth_token():
    assert FAKE_OAT not in redact('probe ' + FAKE_OAT)


# ── llmcall: output parsing ───────────────────────────────────────────────────

@pytest.mark.parametrize('text', [None, '', '   ', 'no json at all', '{"a": ', '[1, 2'])
def test_parse_json_empty_prose_and_truncated_give_none(text):
    assert llmcall.parse_json(text) is None


def test_parse_json_recovers_object_from_prose_and_fence():
    assert llmcall.parse_json('Sure. ```json\n{"a": 1}\n``` done') == {'a': 1}


def test_failure_reason_returns_non_object_envelopes_raw():
    raw = '[{"result": "x"}]'
    assert llmcall.failure_reason(raw) == raw
    assert llmcall.failure_reason('{"result": "x"') == '{"result": "x"'


def test_unwrap_structured_empty_and_non_object_envelopes():
    assert llmcall.unwrap_structured('') == (None, None)
    assert llmcall.unwrap_structured(None) == (None, None)
    assert llmcall.unwrap_structured('[1, 2]') == ([1, 2], None)


def test_unwrap_structured_ignores_boolean_cost_and_recovers_result_prose():
    raw = json.dumps({'total_cost_usd': True, 'result': 'here {"a": 1}'})
    assert llmcall.unwrap_structured(raw) == ({'a': 1}, None)


def test_unwrap_structured_prefers_structured_output_and_keeps_cost():
    raw = json.dumps({'total_cost_usd': 0.25, 'structured_output': {'k': 'v'}, 'result': 'x'})
    assert llmcall.unwrap_structured(raw) == ({'k': 'v'}, 0.25)


# ── models: alias, family, roster ─────────────────────────────────────────────

def test_alias_strips_only_an_eight_digit_suffix():
    assert m.alias('claude-haiku-4-5-20251001') == 'claude-haiku-4-5'
    assert m.alias('claude-haiku-4-5-2025') == 'claude-haiku-4-5-2025'
    assert m.alias('claude-sonnet-5') == 'claude-sonnet-5'
    assert m.alias(None) == ''


@pytest.mark.parametrize('mid, fam', [
    ('claude-3-5-sonnet-20241022', 'sonnet'),
    ('claude-opus-4-5', 'opus'),
    ('claude-3-haiku-20240307', 'haiku'),
    ('', ''),
])
def test_family_reads_the_name_between_numbers(mid, fam):
    assert m.family(mid) == fam


def test_roster_keeps_newest_per_family_and_sorts_known_families_first(monkeypatch):
    rows = [
        _row('claude-opus-4-5', '2025-11-01'),
        _row('claude-zeta-1', '2025-12-01'),
        _row('claude-haiku-4-5', '2025-10-01'),
        _row('claude-haiku-3', '2024-01-01'),
        _row('claude-sonnet-5', '2026-01-01'),
    ]
    monkeypatch.setattr(m, 'all_models', lambda: sorted(rows, key=lambda r: r['created'], reverse=True))
    assert [r['id'] for r in m.roster()] == [
        'claude-haiku-4-5', 'claude-sonnet-5', 'claude-opus-4-5', 'claude-zeta-1']


# ── models: cache, fetch, status ──────────────────────────────────────────────

def test_bom_prefixed_cache_is_read(guard):
    body = json.dumps({'models': [_row('claude-haiku-4-5')], 'fetched': 1}).encode('utf-8')
    guard.cache.write_bytes(b'\xef\xbb\xbf' + body)
    assert [r['id'] for r in m.all_models()] == ['claude-haiku-4-5']


def test_corrupt_cache_is_moved_aside_not_overwritten_in_place(guard):
    guard.cache.write_bytes(b'{"models": [ truncated')
    out = m.fetch(refresh=True)
    assert out['models'] == [] and 'not logged in' in out['error']
    assert not guard.cache.exists()
    moved = [p for p in guard.cache.parent.iterdir() if '.corrupt-' in p.name]
    assert len(moved) == 1 and moved[0].read_bytes() == b'{"models": [ truncated'


def test_no_token_means_no_request_and_cache_is_kept(guard):
    _write_cache(guard.cache, {'models': [_row('claude-haiku-4-5')], 'fetched': 0})
    out = m.fetch(refresh=True)
    assert out['models'][0]['id'] == 'claude-haiku-4-5'
    assert 'not logged in' in out['error']


def test_auto_update_off_sends_nothing(monkeypatch, guard):
    monkeypatch.setattr(m, '_token', lambda: FAKE_TOKEN)
    monkeypatch.setattr(m._c, 'load_settings', lambda: {'auto_update': 'off'})
    out = m.fetch(refresh=True)
    assert out['error'] == '' and out['models'] == []


def test_fresh_cache_is_served_without_a_request(monkeypatch, guard):
    import time
    monkeypatch.setattr(m, '_token', lambda: FAKE_TOKEN)
    _write_cache(guard.cache, {'models': [_row('claude-haiku-4-5')], 'fetched': time.time()})
    out = m.fetch()
    assert out['models'][0]['id'] == 'claude-haiku-4-5' and out['error'] == ''


def test_request_failure_keeps_cache_and_error_text_has_no_token(monkeypatch, guard):
    monkeypatch.setattr(m, '_token', lambda: FAKE_TOKEN)
    _write_cache(guard.cache, {'models': [_row('claude-haiku-4-5')], 'fetched': 0})
    _answer(monkeypatch, err=urllib.error.URLError('connection refused'))
    out = m.fetch(refresh=True)
    assert out['models'][0]['id'] == 'claude-haiku-4-5'
    assert 'connection refused' in out['error']
    assert FAKE_TOKEN not in out['error']


def test_success_saves_rows_newest_first_and_sends_the_token_in_the_header(monkeypatch, guard):
    monkeypatch.setattr(m, '_token', lambda: FAKE_TOKEN)
    body = json.dumps({'data': [
        {'id': 'claude-haiku-4-5-20251001', 'created_at': '2025-10-01'},
        {'id': 'claude-opus-4-5-20251101', 'created_at': '2025-11-01'},
    ]}).encode()
    calls = _answer(monkeypatch, body=body)
    out = m.fetch(refresh=True)
    assert [r['id'] for r in out['models']] == ['claude-opus-4-5', 'claude-haiku-4-5']
    assert calls[0].get_header('Authorization') == 'Bearer ' + FAKE_TOKEN
    assert json.loads(guard.cache.read_text(encoding='utf-8'))['models'][0]['id'] == 'claude-opus-4-5'


def test_status_on_an_empty_cache_reports_not_live(guard):
    s = m.status()
    assert s['live'] is False and s['count'] == 0 and s['age'] == 0.0


# ── models: retired pins ──────────────────────────────────────────────────────

def test_dateless_pin_missing_from_catalogue_is_reported_once(monkeypatch, guard):
    _write_cache(guard.cache, {'models': [_row('claude-haiku-4-5')], 'fetched': 0})
    monkeypatch.setattr(m._c, 'load_settings', lambda: {
        'default_model': 'claude-opus-4-1', 'extract_model': 'claude-opus-4-1',
        'review_model': 'claude-haiku-4-5'})
    assert m.retired_pins() == ['claude-opus-4-1']
    notes = m.notices()
    assert len(notes) == 1 and 'claude-opus-4-1' in notes[0]


def test_no_catalogue_means_no_retired_pins(monkeypatch, guard):
    monkeypatch.setattr(m._c, 'load_settings', lambda: {'default_model': 'claude-opus-4-1'})
    assert m.retired_pins() == [] and m.notices() == []


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:216 retired_pins compares the raw pin to catalogue "
    "ids, which are alias()ed; a dated snapshot pin of an offered model "
    "(claude-haiku-4-5-20251001 for claude-haiku-4-5) is reported as retired"))
def test_dated_snapshot_pin_of_an_offered_model_is_not_retired(monkeypatch, guard):
    _write_cache(guard.cache, {'models': [_row('claude-haiku-4-5')], 'fetched': 0})
    monkeypatch.setattr(m._c, 'load_settings', lambda: {'default_model': 'claude-haiku-4-5-20251001'})
    assert m.retired_pins() == []


# ── models: malformed cache and API bodies that escape fetch ──────────────────

@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:147 a truncated response body raises "
    "http.client.IncompleteRead, which fetch's except (URLError, OSError, ValueError) "
    "does not catch; the error escapes instead of riding beside the cache"))
def test_truncated_body_is_reported_not_raised(monkeypatch, guard):
    monkeypatch.setattr(m, '_token', lambda: FAKE_TOKEN)
    _answer(monkeypatch, exc=http.client.IncompleteRead(b'{"data"', 100))
    out = m.fetch(refresh=True)
    assert out['error'] != ''


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:150 a JSON body that is not an object (a list) "
    "reaches doc.get and raises AttributeError; fetch only guards the json.loads "
    "call, so the error is not reported beside the cache"))
def test_non_object_body_is_reported_not_raised(monkeypatch, guard):
    monkeypatch.setattr(m, '_token', lambda: FAKE_TOKEN)
    _answer(monkeypatch, body=b'[]')
    out = m.fetch(refresh=True)
    assert out['error'] != ''


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:112 _row calls int() on max_input_tokens and that "
    "ValueError escapes fetch (the row loop at line 150 is outside its try), so one "
    "malformed row blanks the Updates screen instead of the picker keeping its cache"))
def test_non_numeric_context_size_does_not_raise(monkeypatch, guard):
    monkeypatch.setattr(m, '_token', lambda: FAKE_TOKEN)
    body = json.dumps({'data': [{'id': 'claude-haiku-4-5', 'max_input_tokens': 'lots'}]}).encode()
    _answer(monkeypatch, body=body)
    out = m.fetch(refresh=True)
    assert isinstance(out, dict)


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:163 catalogue() accepts any truthy 'models' value; a "
    "cache holding a string makes all_models() iterate its characters, and roster() "
    "then raises TypeError at models.py:177 instead of falling back to the bundled table"))
def test_cache_with_non_list_models_does_not_break_the_roster(guard):
    _write_cache(guard.cache, {'models': 'claude-haiku-4-5', 'fetched': 0})
    assert m.roster() == []


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:278 status() calls float() on the cache's 'fetched' "
    "value; a non-numeric string raises ValueError on a path the docstring calls "
    "safe from render (fetch at models.py:129 has the same call)"))
def test_status_with_non_numeric_fetched_does_not_raise(guard):
    _write_cache(guard.cache, {'models': [_row('claude-haiku-4-5')], 'fetched': 'soon'})
    s = m.status()
    assert s['live'] is True


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/models.py:189 _pins calls .strip() on each settings value; a "
    "hand-edited non-string pin (default_model: 5) raises AttributeError from "
    "retired_pins and notices, which the Updates screen calls"))
def test_non_string_pin_in_settings_does_not_raise(monkeypatch, guard):
    _write_cache(guard.cache, {'models': [_row('claude-haiku-4-5')], 'fetched': 0})
    monkeypatch.setattr(m._c, 'load_settings', lambda: {'default_model': 5})
    assert m.retired_pins() == []
