"""T-1997 · probes for the small Claude Code hooks not covered by the stdin probe (T-1895).

Source slice (worktree pv20-fye3): claude_sessions/status_hook.py (:28-31 _cfgdir,
:85-99 main), memdirty_hook.py (:57-70 record), agentnudge_hook.py (:65-90 _index and
suggest), worklog_hook.py (:30-98), logbash_hook.py --denied branch (:36-42, with the real
automode.record), recall_hook.py (:44-60).

Seams: sys.stdin is a UTF-8 or cp1252 TextIOWrapper over bytes; the hooks' main() is called in
process. HOME, USERPROFILE, ARCHEUS_HOME, CLAUDE_CONFIG_DIR and config.settings_file point under
tmp_path, so the real home and ~/.claude are never read or written.
"""

import io
import json
import os
import sys
import time

import pytest

from claude_sessions import (agentnudge_hook as nudge, config, logbash_hook, memdirty_hook,
                             memory, status_hook, store, worklog_hook)
from claude_sessions.paths import encode_component

BOM = b'\xef\xbb\xbf'


def _json(obj):
    return json.dumps(obj, ensure_ascii=False).encode('utf-8')


def _utf8(monkeypatch, data):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(data), encoding='utf-8'))


def _cp1252(monkeypatch, data):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(data), encoding='cp1252',
                                                       errors='surrogateescape'))


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'archeus.json'))


# ── status_hook ──────────────────────────────────────────────

def _status_payload(cfg, session):
    tp = cfg / 'projects' / 'proj' / 'session.jsonl'
    return {'hook_event_name': 'UserPromptSubmit', 'session_id': session,
            'transcript_path': str(tp)}


def test_status_writes_into_the_config_dir_its_transcript_lives_in(tmp_path, monkeypatch):
    cfg = tmp_path / 'other' / '.claude'
    _utf8(monkeypatch, _json(_status_payload(cfg, 's1')))
    assert status_hook.main() == 0
    state = json.loads((cfg / status_hook.DIRNAME / 's1.json').read_text(encoding='utf-8'))
    assert state['state'] == status_hook.WORKING


@pytest.mark.xfail(strict=True, reason=(
    "status_hook.py:30 _cfgdir takes the config dir from transcript_path, and a cp1252 stdin "
    "mojibakes a non-ASCII directory name (json.load on sys.stdin, :90, instead of "
    "hookrules.read_stdin_json); the state lands in a made-up directory"))
def test_status_state_dir_survives_a_non_ascii_config_dir_from_a_cp1252_stream(tmp_path,
                                                                             monkeypatch):
    cfg = tmp_path / 'Lavorò' / '.claude'
    _cp1252(monkeypatch, _json(_status_payload(cfg, 's1')))
    assert status_hook.main() == 0
    assert (cfg / status_hook.DIRNAME / 's1.json').exists()


def test_status_reaps_a_boolean_or_future_timestamp(tmp_path):
    d = tmp_path / 'claude' / status_hook.DIRNAME
    d.mkdir(parents=True)
    future = time.time() + 3600
    (d / 'flag.json').write_text(json.dumps({'state': 'working', 'ts': True}), encoding='utf-8')
    (d / 'ahead.json').write_text(json.dumps({'state': 'idle', 'ts': future}), encoding='utf-8')
    assert status_hook.read_all(str(tmp_path / 'claude')) == {}
    assert os.listdir(d) == []


# ── logbash_hook --denied ────────────────────────────────────

def test_logbash_denied_record_on_disk_redacts_a_token_in_a_url(tmp_path, monkeypatch):
    monkeypatch.setattr(store, 'workdir', lambda cwd: str(tmp_path))
    _utf8(monkeypatch, _json({'cwd': '/p', 'tool_name': 'WebFetch',
                              'tool_input': {'url': 'https://x.example/a?k=sk-abcdef1234567890abcdef'},
                              'permission_decision_reason': 'deny rule'}))
    assert logbash_hook.main(['--denied']) == 0
    text = (tmp_path / 'denied.jsonl').read_text(encoding='utf-8')
    assert 'sk-abcdef' not in text
    assert 'x.example' in text


# ── agentnudge_hook ──────────────────────────────────────────

def _nudge_project(tmp_path, index_text):
    d = tmp_path / '.claude'
    d.mkdir(parents=True, exist_ok=True)
    (d / nudge.INDEX_NAME).write_text(index_text, encoding='utf-8')
    return str(tmp_path)


def test_nudge_is_quiet_when_the_index_file_is_corrupt(tmp_path, monkeypatch, capsys):
    cwd = _nudge_project(tmp_path, '{not json')
    _utf8(monkeypatch, _json({'prompt': 'security audit please', 'cwd': cwd}))
    assert nudge.main() == 0
    assert capsys.readouterr().out == ''


@pytest.mark.xfail(strict=True, reason=(
    "agentnudge_hook.py:84 a.get('keywords') raises on one non-dict index entry, so main() "
    "dies before printing and every valid agent in the same index is dropped"))
def test_nudge_keeps_the_good_agents_when_one_index_entry_is_malformed(tmp_path, monkeypatch,
                                                                      capsys):
    index = {'agents': ['junk', {'name': 'sec-reviewer',
                                 'keywords': ['security', 'audit', 'review']}]}
    cwd = _nudge_project(tmp_path, json.dumps(index))
    _utf8(monkeypatch, _json({'prompt': 'security audit please', 'cwd': cwd}))
    assert nudge.main() == 0
    assert 'sec-reviewer' in capsys.readouterr().out


# ── memdirty_hook ────────────────────────────────────────────

@pytest.fixture
def dirty_log(tmp_path, monkeypatch):
    log = tmp_path / 'dirty.log'
    monkeypatch.setattr(memory, 'dirty_log_path', lambda cwd: str(log))
    return log


@pytest.mark.xfail(strict=True, reason=(
    "memdirty_hook.py:67 os.path.abspath(path) resolves a relative file_path against the hook "
    "process cwd, not the payload cwd it was given (low: Edit and Write send absolute paths)"))
def test_memdirty_resolves_a_relative_path_against_the_payload_cwd(tmp_path, monkeypatch,
                                                                  dirty_log):
    project = tmp_path / 'project'
    elsewhere = tmp_path / 'elsewhere'
    project.mkdir()
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    _utf8(monkeypatch, _json({'hook_event_name': 'PostToolUse', 'cwd': str(project),
                              'tool_input': {'file_path': 'src/a.py'}}))
    assert memdirty_hook.main() == 0
    assert dirty_log.read_text(encoding='utf-8').splitlines() == [
        os.path.abspath(str(project / 'src' / 'a.py'))]


@pytest.mark.xfail(strict=True, reason=(
    "memdirty_hook.py:67 writes the path verbatim, so a newline inside it turns one edit into "
    "two log lines; drain_dirty reads the second as an edited path of its own (low: it only "
    "reorders work, the hash gate still decides)"))
def test_memdirty_does_not_turn_a_newline_in_a_path_into_a_second_entry(tmp_path, monkeypatch,
                                                                       dirty_log):
    victim = os.path.abspath(str(tmp_path / 'victim.py'))
    edited = str(tmp_path / 'a.py') + '\n' + victim
    _utf8(monkeypatch, _json({'hook_event_name': 'PostToolUse', 'cwd': str(tmp_path),
                              'tool_input': {'file_path': edited}}))
    assert memdirty_hook.main() == 0
    assert victim not in dirty_log.read_text(encoding='utf-8').splitlines()


# ── worklog_hook ─────────────────────────────────────────────

def test_worklog_session_start_is_quiet_on_a_corrupt_worklog(tmp_path, monkeypatch, capsys):
    cwd = tmp_path / 'proj'
    (cwd / '.archeus' / 'memory').mkdir(parents=True)
    (cwd / '.archeus' / 'memory' / 'worklog.json').write_text('{', encoding='utf-8')
    monkeypatch.setattr(config, 'load_settings', lambda: {'project_defaults': {
        encode_component(os.path.abspath(str(cwd))): {'worklog': True}}})
    _utf8(monkeypatch, _json({'hook_event_name': 'SessionStart', 'cwd': str(cwd)}))
    assert worklog_hook.main() == 0
    assert capsys.readouterr().out == ''
