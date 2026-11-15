"""Probes for claude_sessions/codex.py and claude_sessions/pi.py: malformed
rollout and session files, wrong-type index and settings values, and the argv
values built from them.

Every home is a tmp_path directory. The codex and pi binaries are faked by
replacing `harnesses.exe` and `proc.run`; no process is spawned.

Strict xfails name the source line that disagrees with the premise in the
probe's docstring. Pins that already hold are left unmarked.
"""

import json
import os
import sqlite3
from types import SimpleNamespace

import pytest

from claude_sessions import codex, harnesses, paths, pi, proc, sessions

DB_COLS = ('id', 'rollout_path', 'cwd', 'preview', 'first_user_message',
           'model', 'tokens_used', 'git_branch', 'archived', 'updated_at_ms',
           'created_at_ms')
TS = '2026-09-14T22:14:01.100Z'


@pytest.fixture
def home(tmp_path):
    h = tmp_path / 'codex-home'
    h.mkdir()
    return str(h)


@pytest.fixture
def pihome(tmp_path, monkeypatch):
    h = tmp_path / 'pi-home'
    h.mkdir()
    monkeypatch.setattr(pi, '_CAT', {})
    return str(h)


def _stats():
    return json.loads(json.dumps(sessions._EMPTY_STATS))


def _db(home, rows):
    con = sqlite3.connect(os.path.join(home, 'state_5.sqlite'))
    con.execute('CREATE TABLE threads (%s)' % ', '.join(DB_COLS))
    for r in rows:
        con.execute('INSERT INTO threads VALUES (%s)' % ', '.join('?' * len(DB_COLS)), r)
    con.commit()
    con.close()


def _row(sid, rollout, cwd, *, preview='hello', first='hello', model='gpt-5.5'):
    return (sid, rollout, cwd, preview, first, model, 0, 'main', 0,
            1_700_000_000_000, None)


def _folder(home, cwd):
    return os.path.join(home, 'projects', paths.encode_component(codex.real_cwd(cwd)))


def _rollout(home, lines, name='r.jsonl'):
    d = os.path.join(home, 'sessions', '2026', '11')
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    with open(p, 'wb') as f:
        f.write(b'\n'.join(lines) + b'\n')
    return p


def _rate_line(window):
    return json.dumps({'type': 'event_msg', 'payload': {
        'type': 'token_count', 'rate_limits': {'primary': window}}}).encode('utf-8')


def _fake_codex(monkeypatch, stdout):
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: 'codex-fake')
    monkeypatch.setattr(proc, 'run', lambda args, **kw: SimpleNamespace(
        returncode=0, stdout=stdout, stderr=''))


# ── passing pins ─────────────────────────────────────────────────────────────

def test_non_finite_and_negative_token_fields_bank_nothing(home):
    """codex.py:259-263: _tok maps NaN, Infinity and negative counts to 0
    instead of raising or banking them, so a token_count made only of such
    values leaves usage_by_model empty."""
    s = _stats()
    codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
        'total_token_usage': {'input_tokens': 'nan', 'output_tokens': float('inf'),
                              'cached_input_tokens': -5}}}}, s)
    assert s['usage_by_model'] == {}


def test_invalid_utf8_inside_a_message_does_not_stop_the_turn_count(home):
    """transcripts.iter_json decodes with errors='replace', so a stray byte
    inside a user message leaves that line readable and every turn still counts."""
    lines = [
        json.dumps({'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 'a'}}).encode(),
        b'{"type": "event_msg", "payload": {"type": "user_message", "message": "b\xff"}}',
        json.dumps({'type': 'event_msg', 'payload': {'type': 'agent_message', 'message': 'c'}}).encode(),
    ]
    p = _rollout(home, lines)
    assert codex._count(p) == 3


# ── codex rollout and index ──────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="codex.py:466 int(mins) catches TypeError and ValueError only, so Infinity raises OverflowError out of rate_limits")
def test_rate_limits_infinite_window_length_does_not_raise(home):
    """codex.py:465-466: `int(mins)` catches TypeError and ValueError only, so a
    window_minutes of Infinity (which Python's json accepts) raises
    OverflowError out of rate_limits and the whole limits read fails."""
    _rollout(home, [_rate_line({'used_percent': 10, 'window_minutes': float('inf')})])
    out = codex.rate_limits(home)
    assert [w[1] for w in out] == [10.0]


@pytest.mark.xfail(strict=True, reason="codex.py:457-458 float(True) is 1.0, so a boolean used_percent reads as 1% used")
def test_rate_limits_boolean_percent_is_not_a_reading(home):
    """A JSON true is not a percentage. The window carries no number and must
    be dropped, not drawn as 1% used."""
    _rollout(home, [_rate_line({'used_percent': True, 'window_minutes': 300})])
    assert codex.rate_limits(home) == []


@pytest.mark.xfail(strict=True, reason="codex.py:259-263 _tok turns a bool token count into 1 via int(float(True))")
def test_boolean_token_count_is_not_a_token(home):
    s = _stats()
    codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
        'total_token_usage': {'input_tokens': True, 'output_tokens': True}}}}, s)
    assert s['usage_by_model'] == {}


@pytest.mark.xfail(strict=True, reason="codex.py:235-239 admits a non-string model; codex.py:304 setdefault then raises TypeError unhashable dict")
def test_turn_context_model_that_is_not_text_does_not_crash_the_fold(home):
    s = _stats()
    codex.fold({'type': 'turn_context', 'payload': {'model': {'name': 'x'}}}, s)
    codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
        'total_token_usage': {'input_tokens': 5, 'output_tokens': 1}}}}, s)


@pytest.mark.xfail(strict=True, reason="codex.py:95 real_cwd calls .strip() on an int cwd from the index, so projects() raises AttributeError")
def test_index_cwd_that_is_not_text_does_not_hide_the_other_projects(home):
    _db(home, [_row('s1', '', 5), _row('s2', '', 'C:\\work\\proj')])
    got = codex.projects(home)
    assert any(p == 'C:\\work\\proj' for _m, p, _e in got)


@pytest.mark.xfail(strict=True, reason="codex.py:164 the index preview is stripped with .strip() unchecked, so an int preview raises AttributeError in scan")
def test_index_preview_that_is_not_text_does_not_raise_in_scan(home):
    _db(home, [_row('s1', '', 'C:\\work\\proj', preview=9, first='hello')])
    codex.scan(_folder(home, 'C:\\work\\proj'))


@pytest.mark.xfail(strict=True, reason="codex.py:161 the first user message goes to is_headless_text unchecked, so an int raises AttributeError in scan")
def test_index_first_message_that_is_not_text_does_not_raise_in_scan(home):
    _db(home, [_row('s1', '', 'C:\\work\\proj', preview='x', first=9)])
    codex.scan(_folder(home, 'C:\\work\\proj'))


@pytest.mark.xfail(strict=True, reason="codex.py:398 (r['model'] or '').strip() on an int model in the index raises AttributeError in models()")
def test_index_model_that_is_not_text_does_not_raise_in_models(home):
    _db(home, [_row('s1', '', 'C:\\work\\proj', model=7)])
    assert isinstance(codex.models(home), list)


# ── codex argv ───────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="codex.py:327-328 a resume id starting with '-' is passed as a bare argument; the -m path at codex.py:334-335 refuses a dash via launch._value")
def test_codex_resume_id_starting_with_a_dash_is_not_an_argument(home):
    try:
        args = codex.launch_argv('codex', 'resume:-x', {}, None)
    except RuntimeError:
        return
    assert '-x' not in args


@pytest.mark.xfail(strict=True, reason="codex.py:354-355 the sandbox value is appended unchecked, so a non-string reaches argv and fails at spawn")
def test_codex_sandbox_that_is_not_text_is_refused_before_argv(home):
    try:
        args = codex.launch_argv('codex', 'new', {'sandbox': 5}, None)
    except RuntimeError:
        return
    assert all(isinstance(a, str) for a in args)


# ── codex MCP listing ────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="codex.py:641 list(a) on an int args value raises TypeError and drops every server in the listing")
def test_mcp_list_args_that_are_not_a_list_keep_the_other_servers(monkeypatch, home):
    _fake_codex(monkeypatch, json.dumps([
        {'name': 'bad', 'transport': {'type': 'stdio', 'command': 'c', 'args': 5}},
        {'name': 'ok', 'transport': {'type': 'stdio', 'command': 'c'}},
    ]))
    assert [r['name'] for r in codex.mcp_list(home)] == ['bad', 'ok']


@pytest.mark.xfail(strict=True, reason="codex.py:642 (t.get('env') or {}).keys() on a list env raises AttributeError and drops every server")
def test_mcp_list_env_that_is_not_a_mapping_keeps_the_other_servers(monkeypatch, home):
    _fake_codex(monkeypatch, json.dumps([
        {'name': 'bad', 'transport': {'type': 'stdio', 'command': 'c', 'env': ['A']}},
        {'name': 'ok', 'transport': {'type': 'stdio', 'command': 'c'}},
    ]))
    assert [r['name'] for r in codex.mcp_list(home)] == ['bad', 'ok']


@pytest.mark.xfail(strict=True, reason="codex.py:640 the url is passed through with its user:password userinfo, while codex.py:606-609 drops env values for the same reason")
def test_mcp_list_url_userinfo_is_not_passed_through(monkeypatch, home):
    _fake_codex(monkeypatch, json.dumps([
        {'name': 'x', 'transport': {'type': 'http',
                                    'url': 'https://user:hunter2@host.example/mcp'}},
    ]))
    assert 'hunter2' not in json.dumps(codex.mcp_list(home))


# ── pi session files ─────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="pi.py:244-248 admits a non-string modelId; pi.py:274 uses it as a dict key and raises TypeError")
def test_pi_model_change_id_that_is_not_text_does_not_crash_the_fold(pihome):
    s = _stats()
    pi.fold({'type': 'model_change', 'modelId': {'a': 1}}, s)
    pi.fold({'type': 'message', 'message': {'role': 'assistant', 'content': 'x', 'usage': {
        'input': 3, 'output': 1, 'cacheRead': 0, 'cacheWrite': 0}}}, s)


@pytest.mark.xfail(strict=True, reason="pi.py:237-238 stores a session cwd of any type unchecked, where codex.py:227 requires a string")
def test_pi_session_cwd_that_is_not_text_is_not_kept(pihome):
    s = _stats()
    pi.fold({'type': 'session', 'cwd': ['C:\\work\\proj']}, s)
    assert isinstance(s['cwd'], str)


@pytest.mark.xfail(strict=True, reason="pi.py:639 sorts on (provider, label) and a non-string provider raises TypeError, so one bad catalogue entry breaks the whole catalogue")
def test_pi_catalogue_provider_that_is_not_text_keeps_the_other_models(monkeypatch, tmp_path):
    data = tmp_path / 'data'
    data.mkdir()
    (data / 'mix.json').write_text(json.dumps({'x': {
        'a': {'provider': 5, 'name': 'A'},
        'b': {'provider': 'q', 'name': 'B'},
    }}), encoding='utf-8')
    monkeypatch.setattr(pi, '_data_dir', lambda: str(data))
    assert [r['id'] for r in pi.catalogue()] == ['q/b']


@pytest.mark.xfail(strict=True, reason="pi.py:633 takes the catalogue name unchecked, so a dict name reaches the picker as its label")
def test_pi_catalogue_name_that_is_not_text_is_not_a_label(monkeypatch, tmp_path):
    data = tmp_path / 'data'
    data.mkdir()
    (data / 'mix.json').write_text(json.dumps({'x': {'a': {'name': {'x': 1}}}}),
                                   encoding='utf-8')
    monkeypatch.setattr(pi, '_data_dir', lambda: str(data))
    assert all(isinstance(r['label'], str) for r in pi.catalogue())


@pytest.mark.xfail(strict=True, reason="pi.py:670-673 catches OSError, ValueError and AttributeError but not RecursionError, so a deeply nested models.json raises out of auth_state")
def test_pi_auth_state_with_a_deeply_nested_models_json_is_missing(pihome):
    with open(os.path.join(pihome, 'models.json'), 'w', encoding='utf-8') as f:
        f.write('[' * 100000 + ']' * 100000)
    assert pi.auth_state(pihome) == 'missing'


# ── pi argv ──────────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="pi.py:300-301 the model is appended unchecked, so a non-string reaches argv and fails at spawn where codex.py:335 refuses it in _value")
def test_pi_model_that_is_not_text_is_refused_before_argv(pihome):
    try:
        args = pi.launch_argv('pi', 'new', {'model': 5}, None)
    except RuntimeError:
        return
    assert all(isinstance(a, str) for a in args)
