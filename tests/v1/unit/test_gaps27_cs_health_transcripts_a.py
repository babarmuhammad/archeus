"""Gap probes for claude_sessions/transcripts.py, health.py and netsafe.py (card T-1861).

Source lines leaned on:
  transcripts.py:21-62   iter_json: open, max_bytes, prefilter, BOM strip, json.loads, dict filter
  health.py:40-98        settings_hygiene and _check_settings_hygiene
  health.py:150-162      _check_dirs (add-dir and extra PATH messages)
  health.py:182-190      _check_mcp (error text formatted into the card)
  health.py:237-255      frequent_bash_commands
  health.py:258-291      propose_allowlist
  netsafe.py:24-50       _may_follow, SameOriginRedirect.redirect_request, install

Existing pins left alone: tests/test_gaps6_claude_sessions_transcripts.py,
tests/test_gaps5_health.py, tests/test_gaps14_health_a.py, tests/test_gaps14_health_b.py,
tests/test_health.py, tests/test_gaps9_netsafe_a.py, tests/test_netsafe.py.

Fakes: repos._git, sessions.load_add_dirs and load_extra_paths, diffview.confirm,
config.write_atomic, and a stand-in claude_sessions.mcp module. No subprocess, no socket,
no real home: every file lives under tmp_path.
"""

import json
import os
import sys
import tracemalloc
import types
import urllib.request

import pytest

import claude_sessions
from claude_sessions import config as _c
from claude_sessions import diffview, health, netsafe, repos, sessions, transcripts

CRED = {'Authorization': 'Bearer SYNTH'}


# ── transcripts.iter_json ────────────────────────────────────

def _jsonl(tmp_path, data):
    path = tmp_path / 'session.jsonl'
    path.write_bytes(data)
    return str(path)


def test_bom_crlf_blank_and_padded_lines_all_parse(tmp_path):
    """transcripts.py:48-50: the BOM is stripped, strip() removes CRLF and padding,
    and a line that is only whitespace is skipped."""
    path = _jsonl(tmp_path, b'\xef\xbb\xbf{"a": 1}\r\n\r\n   \t\r\n  {"b": 2}  \r\n')
    assert list(transcripts.iter_json(path)) == [{'a': 1}, {'b': 2}]


def test_truncated_and_invalid_utf8_lines_are_skipped_and_neighbours_survive(tmp_path):
    """transcripts.py:37 errors='replace' turns the bad bytes into U+FFFD, so a line
    that is not JSON after decoding is skipped (transcripts.py:51-54) while a valid
    line whose string holds a replaced byte is still yielded."""
    path = _jsonl(tmp_path, b'{"a": 1}\n{"b":\n\xff\xfe{"c": 3}\n{"d": "\xc3\x28"}\n{"e": 5}\n')
    assert list(transcripts.iter_json(path)) == [{'a': 1}, {'d': '�('}, {'e': 5}]


def test_non_object_json_values_are_skipped_and_do_not_use_up_offset(tmp_path):
    """transcripts.py:55-56 drops lists, strings, numbers, null and booleans before the
    offset counter (seen) at transcripts.py:57, so offset=1 skips the first object only."""
    path = _jsonl(tmp_path, b'[1, 2]\n"text"\n42\nnull\ntrue\n{"n": 1}\n{"n": 2}\n')
    assert list(transcripts.iter_json(path, offset=1, limit=1)) == [{'n': 2}]


def test_nesting_too_deep_for_the_parser_is_skipped_not_raised(tmp_path):
    """transcripts.py:51-54 catches Exception, so the RecursionError from a 100000-deep
    line is swallowed and the next line still comes through."""
    deep = b'{"a": ' + b'[' * 100000 + b']' * 100000 + b'}\n'
    path = _jsonl(tmp_path, deep + b'{"ok": true}\n')
    assert list(transcripts.iter_json(path)) == [{'ok': True}]


def test_a_directory_or_missing_path_yields_nothing(tmp_path):
    """transcripts.py:36-39: an OSError from open() returns instead of raising."""
    assert list(transcripts.iter_json(str(tmp_path))) == []
    assert list(transcripts.iter_json(str(tmp_path / 'absent.jsonl'))) == []


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: transcripts.py:41-45 reads a whole line before the max_bytes check, '
           'so one 16 MB line costs 16 MB whatever max_bytes says')
def test_one_enormous_line_does_not_cost_its_size_under_max_bytes(tmp_path):
    path = tmp_path / 'big.jsonl'
    path.write_bytes(b'{"d": "' + b'a' * (16 * 1024 * 1024) + b'"}\n{"ok": 1}\n')
    tracemalloc.start()
    try:
        got = list(transcripts.iter_json(str(path), max_bytes=1000))
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert got == []
    assert peak < 4 * 1024 * 1024


# ── netsafe ──────────────────────────────────────────────────

def _hop(headers, url, new):
    req = urllib.request.Request(url, headers=headers)
    return req, netsafe.SameOriginRedirect().redirect_request(req, None, 302, 'Found', {}, new)


def test_credential_redirect_to_a_userinfo_host_is_refused():
    """netsafe.py:19-21 takes the hostname after the userinfo, so the redirect target
    is evil.example and not a.example; netsafe.py:37-39 refuses it."""
    _req, new = _hop(CRED, 'https://a.example/x', 'https://a.example@evil.example/y')
    assert new is None


def test_credential_redirect_with_userinfo_on_the_same_host_is_followed_with_the_key():
    """netsafe.py:19-21 and :32: the userinfo does not change the origin, so the same
    host is followed and Authorization is kept (urllib copies req.headers)."""
    req, new = _hop(CRED, 'https://a.example/x', 'https://user@a.example/y')
    assert new is not None
    assert new.get_header('Authorization') == 'Bearer SYNTH'


def test_credential_redirect_from_an_explicit_http_port_to_https_is_refused():
    """netsafe.py:32 allows only the exact (80 -> 443) upgrade on the same host, so an
    http origin on port 8080 moving to https on 443 is refused."""
    _req, new = _hop(CRED, 'http://a.example:8080/x', 'https://a.example/y')
    assert new is None


# ── health: settings hygiene ─────────────────────────────────

@pytest.fixture
def nogit(monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda *a, **k: '')


def _settings(tmp_path, data, name='settings.json'):
    claude = tmp_path / '.claude'
    claude.mkdir(exist_ok=True)
    (claude / name).write_bytes(data)
    return str(tmp_path)


def test_settings_file_that_is_a_json_list_still_reports_its_secret_lines(tmp_path, nogit):
    """health.py:65-71: a non-object top level makes .get() raise AttributeError, which
    is swallowed, and the line scan at health.py:73-77 still runs."""
    root = _settings(tmp_path, b'["token=abcdef123456789012"]\n')
    found = [f for f in health.settings_hygiene(root) if f['line']]
    assert [(f['line'], f['rule']) for f in found] == [(1, 'setting')]


def test_settings_with_a_string_permissions_value_still_reports_its_secret_lines(tmp_path, nogit):
    """health.py:67: permissions as a string makes .items() raise AttributeError, which is
    caught at health.py:70, so the secret line is still reported with the default label."""
    root = _settings(tmp_path, b'{"permissions": "token=abcdef123456789012"}\n')
    found = [f for f in health.settings_hygiene(root) if f['line']]
    assert [(f['line'], f['rule']) for f in found] == [(1, 'setting')]


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: health.py:59 reads settings with utf-8, not utf-8-sig, so a BOM breaks '
           'json.loads at health.py:67 and the permissions label is lost; propose_allowlist '
           'at health.py:270 uses utf-8-sig')
def test_bom_settings_keep_the_permissions_rule_label(tmp_path, nogit):
    body = {'permissions': {'allow': ['Bash(PGPASSWORD=abcdef123456789012 psql)']}}
    root = _settings(tmp_path, b'\xef\xbb\xbf' + json.dumps(body, indent=2).encode())
    found = [f for f in health.settings_hygiene(root) if f['line']]
    assert found
    assert found[0]['rule'] == 'permissions.allow'


# ── health: project check messages ───────────────────────────

def test_add_dir_and_path_messages_name_the_missing_directory(monkeypatch, tmp_path):
    """health.py:150-162: a plain missing path is reported once per list with its text,
    the baseline the control-character probe below depends on."""
    gone = os.path.join(str(tmp_path), 'gone')
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda folder: [gone])
    monkeypatch.setattr(sessions, 'load_extra_paths', lambda folder: [])
    assert health._check_dirs(str(tmp_path)) == [
        ('warn', '--add-dir path missing: ' + gone, 'x to edit add-dirs')]


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: health.py:156 and :159 put the raw path into the card without clean() '
           'or redact(), so an escape or control character in a configured path reaches the output')
def test_add_dir_and_path_messages_carry_no_control_characters(monkeypatch, tmp_path):
    bad = os.path.join(str(tmp_path), 'gone\x1b[31m\x07dir')
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda folder: [bad])
    monkeypatch.setattr(sessions, 'load_extra_paths', lambda folder: [bad])
    out = health._check_dirs(str(tmp_path))
    assert len(out) == 2
    assert all('\x1b' not in msg and '\x07' not in msg for _s, msg, _h in out)


def _fake_mcp(monkeypatch, error):
    fake = types.SimpleNamespace(_mcp_ready=True, _mcp_error=error, mcp_servers=[])
    monkeypatch.setattr(claude_sessions, 'mcp', fake, raising=False)
    monkeypatch.setitem(sys.modules, 'claude_sessions.mcp', fake)


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: health.py:186 formats the flag mcp.py:141 sets (a bool True) as the '
           'error text, so the card reads "MCP check failed: True"')
def test_mcp_flag_is_not_printed_as_the_error_text(monkeypatch):
    _fake_mcp(monkeypatch, True)
    out = health._check_mcp()
    assert out
    assert 'True' not in out[0][1]


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: health.py:186 puts the MCP error text into the card without redact() or '
           'clean(), so a token or an escape in it reaches the output')
def test_mcp_error_text_is_redacted_and_cleaned(monkeypatch):
    _fake_mcp(monkeypatch, 'auth failed token=abcdef123456789012 \x1b[31m')
    out = health._check_mcp()
    assert out
    msg = out[0][1]
    assert 'abcdef123456789012' not in msg
    assert '\x1b' not in msg


# ── health: Bash history and allowlist ───────────────────────

def _folder(tmp_path, records):
    folder = tmp_path / 'folder'
    folder.mkdir(exist_ok=True)
    (folder / 's.jsonl').write_text(
        ''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
    return str(folder)


def _bash(command):
    return {'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'name': 'Bash', 'input': {'command': command}}]}}


def test_a_secret_shaped_first_word_is_never_an_allowlist_candidate(tmp_path):
    """health.py:253: a token that redact() changes is excluded even when it repeats."""
    folder = _folder(tmp_path, [_bash('sk-abcdefghijklmnopqrstuvwxyz0123456789 x')] * 3)
    assert health.frequent_bash_commands(folder) == []


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: health.py:247 calls .get on a non-dict "message" that transcripts.py:55 '
           'lets through (the prefilter matches the word Bash), so the scan raises')
def test_a_string_message_field_does_not_break_the_allowlist_scan(tmp_path):
    folder = _folder(tmp_path, [{'message': 'Bash'}] + [_bash('git status')] * 3)
    assert health.frequent_bash_commands(folder) == [('git', 3)]


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: health.py:250 str(None) is the word "none", so a null command becomes '
           'an allowlist candidate Bash(none:*) after three occurrences')
def test_a_null_command_is_not_an_allowlist_candidate(tmp_path):
    folder = _folder(tmp_path, [_bash(None)] * 3)
    assert health.frequent_bash_commands(folder) == []


def test_propose_allowlist_accepts_a_bom_settings_file_and_adds_the_new_rule(
        monkeypatch, tmp_path):
    """health.py:270 reads with utf-8-sig, so a BOM does not block the merge; the new
    rule is appended once and the write goes through the fake."""
    project = tmp_path / 'repo'
    (project / '.claude').mkdir(parents=True)
    (project / '.claude' / 'settings.json').write_bytes(
        b'\xef\xbb\xbf' + json.dumps({'permissions': {'allow': ['Bash(ls:*)']}}).encode())
    folder = _folder(tmp_path, [_bash('git status')] * 3)
    written = []
    monkeypatch.setattr(diffview, 'confirm', lambda old, new, title: True)
    monkeypatch.setattr(_c, 'write_atomic', lambda path, text: written.append(text) or True)
    assert health.propose_allowlist(str(project), folder) == (1, '')
    allow = json.loads(written[0])['permissions']['allow']
    assert allow == ['Bash(ls:*)', 'Bash(git:*)']


def test_a_rejected_allowlist_diff_writes_nothing(monkeypatch, tmp_path):
    project = tmp_path / 'repo'
    (project / '.claude').mkdir(parents=True)
    settings = project / '.claude' / 'settings.json'
    settings.write_text('{"permissions": {"allow": []}}', encoding='utf-8')
    folder = _folder(tmp_path, [_bash('git status')] * 3)
    writes = []
    monkeypatch.setattr(diffview, 'confirm', lambda old, new, title: False)
    monkeypatch.setattr(_c, 'write_atomic', lambda path, text: writes.append(path) or True)
    assert health.propose_allowlist(str(project), folder) == (0, 'rejected')
    assert writes == []
    assert settings.read_text(encoding='utf-8') == '{"permissions": {"allow": []}}'


@pytest.mark.parametrize('payload', ['[]', '{"permissions": {"allow": "Bash(x)"}}'])
def test_a_settings_file_of_the_wrong_shape_is_refused_before_the_diff(
        monkeypatch, tmp_path, payload):
    """health.py:274-276: a top-level list or a non-list allow is refused, and the diff
    dialog is never shown, so nothing can replace the user's settings."""
    project = tmp_path / 'repo'
    (project / '.claude').mkdir(parents=True)
    (project / '.claude' / 'settings.json').write_text(payload, encoding='utf-8')
    folder = _folder(tmp_path, [_bash('git status')] * 3)
    asked = []
    monkeypatch.setattr(diffview, 'confirm', lambda *a: asked.append(a) or True)
    count, err = health.propose_allowlist(str(project), folder)
    assert count == 0
    assert 'is not a settings object' in err
    assert asked == []
