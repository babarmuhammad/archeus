"""T-2086 (P20): probes for claude_sessions context_inject.py, models.py, system_prompt.py
and guard_hook.py, plus the hooks.py deny templates the guard runs.

Strict xfails name the source line in the reason. Behaviour already pinned by a sibling
file is not repeated here: the BOM and non-UTF-8 base bytes (test_gaps21_system_prompt_a),
the CLAUDE.md cap (test_gaps21_system_prompt_a), the non-atomic merged write
(test_gaps27_cs_sysprompt_transcript_a), the BOM / locale codepage / non-object stdin
(test_gaps27_cs_guard_deny_a), the newline title (test_gaps27_context_inject_a), and the
non-list cache and non-numeric fetched stamp (test_gaps27_cs_llmcall_models_a).

Dangerous command samples are assembled from fragments and passed only as text to the
matcher; nothing here runs them. Every path is under tmp_path, and no process, socket or
real settings are touched.
"""

import io
import json
import re
import runpy
import sys
import time
from types import SimpleNamespace

import pytest

from claude_sessions import context_inject as ci
from claude_sessions import guard_hook, harnesses, hooks, stats, store, system_prompt
from claude_sessions import models as m
from claude_sessions import sessions as sessions_mod
from claude_sessions import transcript
from harness import Sandbox

SID = 'abcdef1234567890'
SECRET = 'sk-ant-' + 'oat01-' + 'Q' * 40
RM_RF = 'rm' + ' -rf ' + 'build/'
RM_FR = 'rm' + ' -fr ' + 'build/'
FORCE = 'git push ' + '--force origin main'
FORCE_SHORT = 'git push ' + '-f origin main'


# ── guard_hook and the deny templates ─────────────────────────────────────────

def _payload(command):
    return json.dumps({'tool_input': {'command': command}}).encode('utf-8')


def _template_pattern(name):
    command = hooks.TEMPLATES[name]['entry']['hooks'][0]['command']
    return re.search(r' command "([^"]*)"', command).group(1)


@pytest.fixture
def streams(monkeypatch):
    s = SimpleNamespace(argv=[], stdin=io.StringIO(''), stdout=io.StringIO(),
                        stderr=io.StringIO())
    monkeypatch.setattr(guard_hook, 'sys', s)
    return s


def _main(streams, raw, pattern, field='command'):
    streams.argv = ['guard_hook.py', field, pattern]
    streams.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8')
    return guard_hook.main()


def _run_as_script(monkeypatch, argv, raw):
    monkeypatch.setattr(sys, 'argv', ['guard_hook.py', *argv])
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8'))
    out, err = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, 'stdout', out)
    monkeypatch.setattr(sys, 'stderr', err)
    with pytest.raises(SystemExit) as ex:
        runpy.run_path(guard_hook.__file__, run_name='__main__')
    return ex.value.code, out.getvalue(), err.getvalue()


@pytest.mark.parametrize('raw', [
    b'',
    b'   ',
    b'not json',
    b'{"tool_input":',
    b'\xef\xbb\xbf',
    b'[]',
    b'{"tool_input": "' + RM_RF.encode('utf-8') + b'"}',
])
def test_bad_stdin_exits_zero_with_no_output(monkeypatch, raw):
    code, out, err = _run_as_script(monkeypatch, ['command', 'rm\\s+-rf'], raw)
    assert (code, out, err) == (0, '', '')


def test_block_exits_two_and_writes_only_the_message_to_stderr(monkeypatch):
    code, out, err = _run_as_script(monkeypatch, ['command', 'rm\\s+-rf', 'rm -rf blocked'],
                                    _payload(RM_RF))
    assert (code, out, err) == (2, '', 'archeus: rm -rf blocked\n')


def test_template_rules_block_their_plain_forms(streams):
    assert _main(streams, _payload(RM_RF), _template_pattern('block-rm-rf')) == 2
    assert _main(streams, _payload(FORCE), _template_pattern('block-force-push')) == 2


@pytest.mark.xfail(strict=True, reason=(
    "hooks.py:190 block-rm-rf pattern 'rm\\s+-rf' misses the -fr flag order, so "
    "'rm -fr build/' is allowed"))
def test_template_rm_rf_rule_blocks_the_flag_order_variant(streams):
    assert _main(streams, _payload(RM_FR), _template_pattern('block-rm-rf')) == 2


@pytest.mark.xfail(strict=True, reason=(
    "hooks.py:206 block-force-push pattern 'push.*--force' misses the short -f flag, "
    "so 'git push -f origin main' is allowed"))
def test_template_force_push_rule_blocks_the_short_flag(streams):
    assert _main(streams, _payload(FORCE_SHORT), _template_pattern('block-force-push')) == 2


# ── context_inject: what reaches the injected context file ────────────────────

@pytest.fixture
def cw(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = tmp_path / 'proj'
    proj.mkdir()
    folder = tmp_path / 'cfg' / 'projects' / 'enc-name'
    folder.mkdir(parents=True)
    ctx_file = tmp_path / 'ctx' / 'injected-context.md'
    monkeypatch.setattr(ci, 'CTX_FILE', str(ctx_file))
    monkeypatch.setattr(store, 'transcript_path', lambda f, s: str(tmp_path / 'x.jsonl'))
    monkeypatch.setattr(sessions_mod, 'load_name', lambda f, s: None)
    monkeypatch.setattr(sessions_mod, 'get_session_title', lambda p: None)
    return SimpleNamespace(proj=str(proj), folder=str(folder), monkeypatch=monkeypatch)


def _write_ctx(cw, msgs, name=None):
    cw.monkeypatch.setattr(transcript, 'iter_transcript', lambda p, **k: list(msgs))
    cw.monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    cw.monkeypatch.setattr(sessions_mod, 'load_name', lambda f, s: name)
    path, _title = ci._write_context_file(cw.proj, cw.folder, SID, 'src')
    with open(path, encoding='utf-8', newline='') as f:
        return f.read()


def test_secret_in_a_transcript_message_is_redacted_in_the_context_file(cw):
    text = _write_ctx(cw, [{'role': 'user', 'text': 'key is ' + SECRET}], name='T')
    assert SECRET not in text


@pytest.mark.xfail(strict=True, reason=(
    "context_inject.py:63-66 the session title (a user name or the AI title read from "
    "disk) is written to the context header unredacted, while message text is redacted "
    "at :70; the same title also reaches the system-prompt pointer at :176-178"))
def test_secret_in_a_session_title_is_redacted_in_the_context_header(cw):
    text = _write_ctx(cw, [{'role': 'user', 'text': 'hi'}], name='Deploy with ' + SECRET)
    assert SECRET not in text


# ── system_prompt: a UTF-16 base file ─────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "system_prompt.py:18 reads the base as utf-8-sig with errors='ignore'; a UTF-16 file "
    "(Notepad's 'Unicode' save) loses its BOM and keeps every NUL, so the merged prompt "
    "Claude reads is NUL-interleaved text"))
def test_utf16_base_prompt_is_not_merged_as_nul_interleaved_text(tmp_path):
    base = tmp_path / 'base.txt'
    base.write_bytes(b'\xff\xfe' + 'Rule one\n'.encode('utf-16-le'))
    out = tmp_path / 'merged.txt'
    system_prompt.merged_system_prompt(str(base), 'POINTER', str(out))
    text = out.read_bytes().decode('utf-8')
    assert '\x00' not in text
    assert 'Rule one' in text


# ── models: catalogue values read from disk or the API ────────────────────────

FAKE_TOKEN = 'FAKE-TOKEN-NOT-REAL-0000'


class _Resp:
    def __init__(self, body):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._body


@pytest.fixture
def cat(monkeypatch, tmp_path):
    path = tmp_path / 'archeus-models.json'
    monkeypatch.setattr(m, '_cache_path', lambda: str(path))
    monkeypatch.setattr(m, '_token', lambda: '')
    monkeypatch.setattr(m._c, 'load_settings', lambda: {})

    def no_urlopen(*a, **k):
        raise AssertionError('no network in this probe')
    monkeypatch.setattr(m.urllib.request, 'urlopen', no_urlopen)
    return path


def _write_cache(path, obj):
    path.write_text(json.dumps(obj), encoding='utf-8')


def test_non_finite_and_boolean_size_fields_from_the_api_read_as_zero(monkeypatch, cat):
    monkeypatch.setattr(m, '_token', lambda: FAKE_TOKEN)
    body = (b'{"data":[{"id":"claude-haiku-4-5-20251001","created_at":"2025-10-01",'
            b'"max_input_tokens":NaN,"max_tokens":Infinity},'
            b'{"id":"claude-opus-5","created_at":"2025-11-01",'
            b'"max_input_tokens":true,"max_tokens":-Infinity}]}')
    monkeypatch.setattr(m.urllib.request, 'urlopen', lambda req, timeout=None: _Resp(body))
    out = m.fetch(refresh=True)
    assert out['error'] == ''
    assert [(r['context'], r['max_out']) for r in out['models']] == [(0, 0), (0, 0)]


def test_status_reads_a_boolean_fetched_stamp_as_never_fetched(cat):
    _write_cache(cat, {'models': [{'id': 'claude-haiku-4-5', 'family': 'haiku'}],
                       'fetched': True})
    s = m.status()
    assert (s['live'], s['age']) == (True, 0.0)


@pytest.mark.xfail(strict=True, reason=(
    "models.py:212 roster() reads r['family'] on every catalogue row, and catalogue() "
    "at :197 keeps dict rows without it; one malformed row raises KeyError and the "
    "whole live roster is dropped by config.models (config.py:1270-1272)"))
def test_one_catalogue_row_without_a_family_keeps_the_good_rows(cat):
    _write_cache(cat, {'models': [{'id': 'claude-haiku-4-5', 'family': 'haiku',
                                   'created': '2025-10-01'},
                                  {'id': 'claude-broken-1'}],
                       'fetched': 0})
    assert [r['id'] for r in m.roster()] == ['claude-haiku-4-5']


@pytest.mark.xfail(strict=True, reason=(
    "models.py:247 retired_pins() reads r['id'] from every catalogue row, so a row without "
    "an id raises KeyError; gui.py:330 and versions.py:789 (notices) call it unguarded"))
def test_one_catalogue_row_without_an_id_does_not_break_retired_pins(monkeypatch, cat):
    _write_cache(cat, {'models': [{'family': 'opus', 'created': '2025-11-01'},
                                  {'id': 'claude-haiku-4-5', 'family': 'haiku',
                                   'created': '2025-10-01'}],
                       'fetched': 0})
    monkeypatch.setattr(m._c, 'load_settings', lambda: {'default_model': 'claude-gone-1'})
    assert m.retired_pins() == ['claude-gone-1']


@pytest.mark.xfail(strict=True, reason=(
    "models.py:317 status() puts r.get('family') into a set, so a cache row whose family "
    "is a list raises TypeError on the cache-only path the Updates screen renders "
    "(versions.py:788)"))
def test_status_survives_a_catalogue_row_with_a_list_family(cat):
    _write_cache(cat, {'models': [{'id': 'claude-haiku-4-5', 'family': ['haiku']}],
                       'fetched': time.time()})
    assert m.status()['count'] == 1
