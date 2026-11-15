"""T-2038: round-2 probes for claude_sessions/ccsettings.py, provision.py, automode.py,
outputstyles.py, tour.py, ctxaudit.py, context_inject.py and guard_hook.py.

Earlier probes (test_gaps27_ccsettings_a, _cs_provision_ccsettings_a, _provision_a,
_automode_a, _cs_automode_outputstyles_a, _cs_ctxaudit_tour_misc_a, _context_inject_a,
_cs_guard_deny_a) already pin the BOM, CRLF, non-UTF-8, corrupt-file, name-slug and
stdin cases, so none of those is repeated here.

Passing pins (correct behaviour today):
 1. ccsettings.py:216-222   a non-finite number is refused for an int key and no file is made
 2. ccsettings.py:212       a non-string key is refused before any I/O
 3. ccsettings.py:259-260   a JSON string for a json key is parsed into the object

Strict xfails, each one a source defect (read end to end, fake seam checked against the
real call, no existing test pins the current behaviour):
 4. ccsettings.py:262-263   a dict holding NaN is saved as bare NaN, which Claude Code rejects
 5. ccsettings.py:272       a str key stringifies any value, so a dict lands as a Python repr
 6. ccsettings.py:254-260   a list key keeps non-string items, e.g. None and ints
 7. ccsettings.py:228       a json value that cannot be serialised raises TypeError from write()
 8. provision.py:53-55 with hooks.py:734   one hook entry with a non-list "hooks" raises out of diff
 9. provision.py:323, :109  the CLAUDE.md copy drops undecodable bytes and reports success
10. automode.py:116         set_environment() on a non-iterable raises instead of refusing
11. outputstyles.py:233     select(None) writes "outputStyle": null into settings.json
12. ctxaudit.py:48          protecting a section rewrites every CRLF line of CLAUDE.md as LF
13. context_inject.py:69    the injected context file carries a token that the house redactor catches

Pinned, reporting only (not xfailed; the module docstring states the intent):
 - guard_hook.py:36-61: any error, malformed stdin or a non-dict payload exits 0 (allow).
   A non-dict tool_input (for example a string) also raises inside main and is allowed by
   the __main__ wrapper. The docstring says "never wrongly block", and
   test_gaps27_cs_guard_deny_a pins the stdin side. Fail-open where it guards is a design
   question, not a fixture-verified defect.

Seams: Sandbox repoints the config root; builtins and the plugin/statusline readers are
faked where a probe needs them; every file is under tmp_path. No process, socket or real
home is touched.
"""

import json
import os

import pytest

from harness import Sandbox
from archeus.core.redact import redact
from claude_sessions import (automode, ccsettings, context_inject as ci, ctxaudit, events,
                             hooks, jsonstore, outputstyles, plugins, provision as p,
                             statusline, stats, transcript, sessions)
from claude_sessions import config as _c


@pytest.fixture
def acct(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    d = tmp_path / 'cfg'
    d.mkdir()
    return d


def _strict_load(path):
    def refuse(token):
        raise ValueError('non-standard JSON constant %s' % token)
    with open(path, encoding='utf-8') as f:
        return json.loads(f.read(), parse_constant=refuse)


# ── passing pins ───────────────────────────────────────────────

@pytest.mark.parametrize('value', [float('nan'), float('inf')])
def test_non_finite_number_is_refused_for_an_int_key(acct, value):
    ok, _msg = ccsettings.write('autoCompactWindow', value, str(acct))
    assert ok is False
    assert not (acct / 'settings.json').exists()


def test_non_string_key_is_refused_before_any_io(acct):
    ok, msg = ccsettings.write(['theme'], 'dark', str(acct))
    assert ok is False
    assert 'unknown setting' in msg
    assert not (acct / 'settings.json').exists()


def test_a_json_string_for_a_json_key_is_parsed_into_the_object(acct):
    ok, _msg = ccsettings.write('env', '{"FOO": "bar"}', str(acct))
    assert ok is True
    assert _strict_load(acct / 'settings.json')['env'] == {'FOO': 'bar'}


# ── strict xfails ──────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "ccsettings.py:262-263 a dict/list value is accepted as is, so NaN inside it is "
    "written by json.dumps as a bare NaN token; Claude Code's JSON parser rejects it, "
    "so the session fails to start"))
def test_a_nan_inside_a_json_value_is_refused_not_written(acct):
    ok, _msg = ccsettings.write('env', {'FOO': float('nan')}, str(acct))
    assert ok is False


@pytest.mark.xfail(strict=True, reason=(
    "ccsettings.py:272 the str kind falls through to str(value), so a dict is stored as "
    "its Python repr, not refused"))
def test_a_wrong_typed_value_for_a_str_key_is_refused(acct):
    ok, _msg = ccsettings.write('theme', {'name': 'dark'}, str(acct))
    assert ok is False


@pytest.mark.xfail(strict=True, reason=(
    "ccsettings.py:254-260 the list kind accepts a list of any items, so None and ints "
    "reach settings.json for fallbackModel; Claude Code expects model-id strings"))
def test_a_list_key_refuses_non_string_items(acct):
    ok, _msg = ccsettings.write('fallbackModel', [1, None], str(acct))
    assert ok is False


@pytest.mark.xfail(strict=True, reason=(
    "ccsettings.py:228 json.dumps inside config.py:852 raises TypeError for a set inside "
    "a json value, so write() raises instead of returning (False, message)"))
def test_an_unserialisable_json_value_is_refused_not_raised(acct):
    ok, _msg = ccsettings.write('env', {'FOO': {1, 2}}, str(acct))
    assert ok is False


@pytest.fixture
def two_accounts(monkeypatch, tmp_path):
    e = {'accounts': []}
    monkeypatch.setattr(hooks, 'account_dirs', lambda: list(e['accounts']))
    monkeypatch.setattr(_c, 'config_dir', str(tmp_path / 'default-home'))
    monkeypatch.setattr(_c, 'global_claude_md', str(tmp_path / 'default-home' / 'CLAUDE.md'))
    monkeypatch.setattr(events, 'record', lambda *a, **k: False)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, 'last_corruption', {})
    monkeypatch.setattr(plugins, 'known_marketplaces', lambda cfg_dir=None: [])
    monkeypatch.setattr(plugins, 'installed', lambda cfg_dir=None: [])
    monkeypatch.setattr(statusline, 'is_installed', lambda cfgdir=None: True)
    monkeypatch.setattr(statusline, 'install', lambda cfgdir=None: (True, 'ok'))
    return e


@pytest.mark.xfail(strict=True, reason=(
    "provision.py:53-55 calls hooks.py:734 _entry_commands, which iterates entry['hooks'] "
    "unguarded; a hook entry with \"hooks\": 5 raises TypeError and aborts diff() for "
    "every account, although :67 says a hand-edited settings.json can hold anything"))
def test_a_hook_entry_with_a_non_list_hooks_field_does_not_abort_the_diff(tmp_path):
    cfg = tmp_path / 'acct'
    cfg.mkdir()
    settings = {'hooks': {'PreToolUse': [{'matcher': '', 'hooks': 5}]}}
    (cfg / 'settings.json').write_text(json.dumps(settings), encoding='utf-8')
    result = p._hooks_of(str(cfg))
    assert isinstance(result, dict)


@pytest.mark.xfail(strict=True, reason=(
    "provision.py:323 reads the source CLAUDE.md with errors='ignore' (:109) and writes "
    "the text back; undecodable bytes are dropped silently and the step reports ok=True"))
def test_a_claude_md_copy_keeps_its_bytes_or_is_not_reported_as_copied(two_accounts, tmp_path):
    src_dir = tmp_path / 'home-a'
    dst_dir = tmp_path / 'home-b'
    src_dir.mkdir()
    dst_dir.mkdir()
    src_bytes = b'# Rules\n\xe9t\xe9 ok\n'
    (src_dir / 'CLAUDE.md').write_bytes(src_bytes)
    two_accounts['accounts'] = [('a', str(src_dir)), ('b', str(dst_dir))]
    p.apply()
    dest = dst_dir / 'CLAUDE.md'
    if dest.exists():
        assert dest.read_bytes() == src_bytes


@pytest.mark.xfail(strict=True, reason=(
    "automode.py:116 iterates the argument directly, so a non-iterable such as 5 raises "
    "TypeError instead of returning (False, message)"))
def test_set_environment_refuses_a_non_iterable_instead_of_raising(acct):
    ok, _msg = automode.set_environment(5, str(acct))
    assert ok is False


@pytest.mark.xfail(strict=True, reason=(
    "outputstyles.py:233 stores the name unchecked, so select(None) writes "
    "\"outputStyle\": null into settings.json instead of refusing a non-string"))
def test_select_refuses_a_non_string_style_name(acct):
    ok, _msg = outputstyles.select(None, None, str(acct))
    assert ok is False
    if (acct / 'settings.json').exists():
        assert 'outputStyle' not in _strict_load(acct / 'settings.json')


@pytest.mark.xfail(strict=True, reason=(
    "ctxaudit.py:48 reads CLAUDE.md in text mode, so every CRLF becomes LF, and "
    "config.write_atomic writes that back: protecting one section rewrites the line "
    "endings of the whole user file"))
def test_protecting_a_section_keeps_the_crlf_endings_of_the_rest(tmp_path):
    md = tmp_path / 'CLAUDE.md'
    md.write_bytes(b'# Notes\r\nintro\r\n\r\n## Deploy\r\ndeploy script here\r\n')
    assert ctxaudit.protect_section(str(md), 'deploy script') is True
    assert md.read_bytes().count(b'\r\n') == 5


@pytest.mark.xfail(strict=True, reason=(
    "context_inject.py:69 writes the transcript text unredacted into injected-context.md, "
    "while transcript.py:224 redacts the same text for display, so a token pasted in a "
    "prior session is copied into a new file and handed to the new session"))
def test_the_injected_context_file_does_not_carry_a_redactable_token(tmp_path, monkeypatch):
    Sandbox(monkeypatch, tmp_path)
    secret = 'ghp_' + 'A' * 36
    assert redact(secret) != secret
    monkeypatch.setattr(ci, 'CTX_FILE', os.path.join('workdir', 'injected-context.md'))
    monkeypatch.setattr(transcript, 'iter_transcript',
                        lambda path, **k: [{'role': 'assistant', 'text': 'token ' + secret,
                                            'ts': ''}])
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda path: {})
    monkeypatch.setattr(sessions, 'load_name', lambda folder, sid: None)
    project = tmp_path / 'proj'
    project.mkdir()
    ctx_path, _title = ci._write_context_file(str(project), str(tmp_path / 'folder'),
                                              'abcdef1234567890', 'acct')
    with open(ctx_path, encoding='utf-8') as f:
        assert secret not in f.read()
