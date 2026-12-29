"""T-2122 · probes for the small Claude Code hooks, round 3 (P20, worktree pv20-fyl4).

Source slice: claude_sessions/agentnudge_hook.py (:85-92 suggest, :65-72 _index, :95-116 main),
status_hook.py (:29 _SID, :53-65 handle, :76-89 read_all), memdirty_hook.py (:57-72 record),
worklog_hook.py (:51 _capture reaching worklog.add_entry via capture_session),
worklog.py (:55-63 add_entry, :47-52 save_worklog), limit_hook.py (:52-73 handle, :76-89 main),
hookrules.py (:50-54 read_stdin_json), config.py (:791-830 write_atomic).

Probes, each docstring names the lines it leans on:
 1. agentnudge_hook.py:95-116      a megabyte prompt still gets its suggestion (pass)
 2. agentnudge_hook.py:65-72       a NUL byte in the payload cwd is quiet, exit 0 (pass)
 3. agentnudge_hook.py:87, 84-90   one entry with non-iterable keywords silences every agent (XFAIL)
 4. agentnudge_hook.py:87          a bare string for keywords matches nothing, crashes nothing (pass)
 5. memdirty_hook.py:63, memory.py:853-868  a vertical tab or U+2028 in a path is one dirty-log entry (pass)
 6. status_hook.py:62-65           a torn state write leaves the previous state file whole (pass)
 7. status_hook.py:29, 62-63       a Windows device name as session id reaches open() (XFAIL)
 8. status_hook.py:29, 53          an oversized session id writes no file, exit 0 (pass)
 9. worklog.py:58-62, worklog_hook.py:51  two interleaved episode writes lose one (XFAIL)
10. worklog.py:62, config.py:791-830      a failed worklog replace keeps the old file (pass)
11. limit_hook.py:52-73, hookrules.py:50-54  NaN and Infinity in the payload: exit 0, one bell line (pass)

Seams: sys.stdin is a UTF-8 TextIOWrapper over BytesIO and each hook's main() runs in process.
HOME, USERPROFILE, CLAUDE_CONFIG_DIR, ARCHEUS_HOME and config.settings_file point under tmp_path.
memory.dirty_log_path and worklog.worklog_path are redirected under tmp_path. quota.note_limit
and rotate.offer are replaced in probe 11. No subprocess, no socket, no real home, no network.
"""

import io
import json
import os
import sys
import time
from pathlib import Path

import pytest

from claude_sessions import (agentnudge_hook as nudge, config, events, limit_hook, memdirty_hook,
                             memory, quota, rotate, status_hook, worklog)

RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | {f'COM{i}' for i in range(1, 10)} | {f'LPT{i}' for i in range(1, 10)}


@pytest.fixture(autouse=True)
def _isolated_roots(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg' / '.claude'))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'archeus' / 'settings.json'))


def _json(obj):
    return json.dumps(obj, ensure_ascii=False).encode('utf-8')


def _utf8(monkeypatch, data):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(data), encoding='utf-8'))


def _nudge_project(tmp_path, index_obj):
    cwd = tmp_path / 'proj'
    (cwd / '.claude').mkdir(parents=True, exist_ok=True)
    (cwd / '.claude' / nudge.INDEX_NAME).write_text(json.dumps(index_obj), encoding='utf-8')
    return str(cwd)


# ── agentnudge_hook ──────────────────────────────────────────

def test_nudge_still_suggests_for_a_megabyte_prompt(tmp_path, monkeypatch, capsys):
    cwd = _nudge_project(tmp_path, {'agents': [
        {'name': 'sec-reviewer', 'keywords': ['security', 'audit']}]})
    prompt = 'security audit please ' + 'filler ' * 150_000
    _utf8(monkeypatch, _json({'prompt': prompt, 'cwd': cwd}))
    assert nudge.main() == 0
    assert 'sec-reviewer' in capsys.readouterr().out


def test_nudge_is_quiet_when_the_payload_cwd_holds_a_nul_byte(tmp_path, monkeypatch, capsys):
    _utf8(monkeypatch, _json({'prompt': 'security audit please', 'cwd': 'x\x00y'}))
    assert nudge.main() == 0
    assert capsys.readouterr().out == ''


def test_one_entry_with_non_iterable_keywords_does_not_silence_the_others(tmp_path, monkeypatch,
                                                                          capsys):
    cwd = _nudge_project(tmp_path, {'agents': [
        {'name': 'sec-reviewer', 'keywords': ['security', 'audit']},
        {'name': 'broken', 'keywords': 5}]})
    _utf8(monkeypatch, _json({'prompt': 'security audit please', 'cwd': cwd}))
    try:
        rc = nudge.main()
    except TypeError as exc:
        raise AssertionError('agentnudge_hook.py:87 TypeError escapes main: %s' % exc) from None
    assert rc == 0
    assert 'sec-reviewer' in capsys.readouterr().out


def test_a_bare_string_for_keywords_matches_nothing_and_crashes_nothing(tmp_path, monkeypatch,
                                                                        capsys):
    cwd = _nudge_project(tmp_path, {'agents': [
        {'name': 'sec-reviewer', 'keywords': 'security audit'}]})
    _utf8(monkeypatch, _json({'prompt': 'security audit please', 'cwd': cwd}))
    assert nudge.main() == 0
    assert capsys.readouterr().out == ''


# ── memdirty_hook ────────────────────────────────────────────

def test_memdirty_keeps_a_vertical_tab_or_line_separator_inside_one_entry(tmp_path, monkeypatch):
    log = tmp_path / 'dirty.log'
    monkeypatch.setattr(memory, 'dirty_log_path', lambda cwd: str(log))
    cwd = str(tmp_path / 'proj')
    os.makedirs(cwd)
    for name in ('a' + '\x0b' + 'b.py', 'c' + ' ' + 'd.py'):
        _utf8(monkeypatch, _json({'hook_event_name': 'PostToolUse', 'cwd': cwd,
                                  'tool_input': {'file_path': name}}))
        assert memdirty_hook.main() == 0
    assert len(memory.drain_dirty(cwd)) == 2


# ── status_hook ──────────────────────────────────────────────

def _status_payload(sid, event='UserPromptSubmit'):
    return {'hook_event_name': event, 'session_id': sid, 'cwd': os.getcwd()}


def test_a_torn_state_write_leaves_the_previous_state_file_whole(tmp_path, monkeypatch):
    d = Path(os.environ['CLAUDE_CONFIG_DIR']) / status_hook.DIRNAME
    d.mkdir(parents=True)
    (d / 's1.json').write_text(json.dumps({'state': 'idle', 'ts': time.time()}), encoding='utf-8')

    real_open = open

    def torn_open(path, *a, **kw):
        # the hook stages its body in `<sid>.<pid>.tmp` and only then replaces the state file
        if str(path).endswith('.tmp'):
            with real_open(path, 'w', encoding='utf-8') as f:
                f.write('{"sta')
            raise OSError('disk full')
        return real_open(path, *a, **kw)

    monkeypatch.setattr(status_hook, 'open', torn_open, raising=False)
    _utf8(monkeypatch, _json(_status_payload('s1')))
    assert status_hook.main() == 0
    assert json.loads((d / 's1.json').read_text(encoding='utf-8'))['state'] == 'idle'


@pytest.mark.parametrize('sid', ['COM1', 'NUL', 'CON'])
def test_status_refuses_a_windows_device_name_as_session_id(tmp_path, monkeypatch, sid):
    opened = []

    def recording_open(path, *a, **kw):
        opened.append(os.path.basename(str(path)))
        raise OSError('refused by probe')

    monkeypatch.setattr(status_hook, 'open', recording_open, raising=False)
    _utf8(monkeypatch, _json(_status_payload(sid)))
    assert status_hook.main() == 0
    stems = [n.split('.')[0].upper() for n in opened]
    assert not [s for s in stems if s in RESERVED], opened


def test_an_oversized_session_id_writes_no_state_file_and_exits_zero(tmp_path, monkeypatch):
    d = Path(os.environ['CLAUDE_CONFIG_DIR']) / status_hook.DIRNAME
    _utf8(monkeypatch, _json(_status_payload('a' * 5000)))
    assert status_hook.main() == 0
    assert not d.exists() or not list(d.glob('*.json'))


# ── worklog ──────────────────────────────────────────────────

def _episode(sid):
    return {'session_id': sid, 'ended_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'summary': 'work ' + sid, 'files': []}


@pytest.fixture
def worklog_file(tmp_path, monkeypatch):
    path = tmp_path / 'worklog.json'
    monkeypatch.setattr(worklog, 'worklog_path', lambda p: str(path))
    return path


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'worklog.py:58-62 add_entry loads, edits and saves with no lock, so an episode that a second '
    'Stop (worklog_hook.py:51 via capture_session) saves between the load and the save is lost. '
    'Owner question: claude_sessions has no cross-process lock helper (jsonstore, memory and '
    'proxy_base only O_EXCL claims; archeus/infra/discovery.py CoreLock is the per-home Core '
    'singleton on run/core.lock, not reusable here), so no lock was added'))
def test_two_stops_that_interleave_both_keep_their_episode(worklog_file, monkeypatch):
    real_load = worklog.load_worklog
    raced = []

    def racing_load(project_path):
        entries = real_load(project_path)
        if not raced:
            raced.append(True)
            worklog.add_entry('proj', _episode('s-b'))
        return entries

    monkeypatch.setattr(worklog, 'load_worklog', racing_load)
    worklog.add_entry('proj', _episode('s-a'))
    monkeypatch.setattr(worklog, 'load_worklog', real_load)
    saved = {e['session_id'] for e in real_load('proj')}
    assert saved == {'s-a', 's-b'}


def test_a_failed_worklog_replace_keeps_the_previous_file_whole(worklog_file, monkeypatch):
    prior = [_episode('s-a')]
    worklog_file.write_text(json.dumps(prior), encoding='utf-8')

    def no_replace(src, dst):
        raise OSError('locked')

    monkeypatch.setattr(os, 'replace', no_replace)
    monkeypatch.setattr(events, 'record', lambda *a, **k: False)
    worklog.add_entry('proj', _episode('s-b'))
    monkeypatch.undo()
    assert json.loads(worklog_file.read_text(encoding='utf-8')) == prior


# ── limit_hook ───────────────────────────────────────────────

def test_limit_hook_survives_non_finite_numbers_in_its_payload(monkeypatch, capsys):
    monkeypatch.setattr(quota, 'note_limit', lambda *a, **k: None)
    monkeypatch.setattr(rotate, 'offer', lambda *a, **k: (False, ''))
    raw = (b'{"hook_event_name": "StopFailure", "cwd": NaN, "session_id": Infinity, '
           b'"transcript_path": -Infinity}')
    _utf8(monkeypatch, raw)
    assert limit_hook.main() == 0
    out = capsys.readouterr().out.strip()
    assert out in ('', json.dumps({'terminalSequence': '\a'}))
