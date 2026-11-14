"""Gap tests for claude_sessions/worklog_hook.py: the opt-in gate, capture and SessionStart injection."""

import io
import json
import os
import runpy
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

import claude_sessions
from claude_sessions import config, worklog, worklog_hook as wh
from claude_sessions.paths import encode_component

HOOK = wh.__file__


@pytest.fixture(autouse=True)
def _no_real_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)


def _opt_in(monkeypatch, tmp_path, value=True):
    enc = encode_component(os.path.abspath(str(tmp_path)))
    settings = {'project_defaults': {enc: {'worklog': value}}}
    monkeypatch.setattr(config, 'load_settings', lambda: settings)


def _stdin(monkeypatch, payload):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(sys, 'stdin', io.StringIO(text))


def _transcript(tmp_path):
    tp = tmp_path / 't.jsonl'
    tp.write_text('', encoding='utf-8')
    return str(tp)


def test_enabled_only_when_project_opted_in(tmp_path, monkeypatch):
    cwd = str(tmp_path)
    enc = encode_component(os.path.abspath(cwd))
    monkeypatch.setattr(config, 'load_settings', lambda: {'project_defaults': {enc: {}}})
    assert wh._enabled_for(cwd) is False
    monkeypatch.setattr(config, 'load_settings', lambda: {'project_defaults': ['junk']})
    assert wh._enabled_for(cwd) is False
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    assert wh._enabled_for(cwd) is False
    monkeypatch.setattr(config, 'load_settings', lambda: 1 / 0)
    assert wh._enabled_for(cwd) is False
    _opt_in(monkeypatch, tmp_path)
    assert wh._enabled_for(cwd) is True


def test_execution_env_stands_down(tmp_path, monkeypatch):
    _opt_in(monkeypatch, tmp_path)
    monkeypatch.setenv('ARCHEUS_EXECUTION_ID', 'exe_TEST')
    calls = []
    monkeypatch.setattr(worklog, 'capture_session', lambda *a: calls.append(a))
    _stdin(monkeypatch, {'hook_event_name': 'Stop', 'cwd': str(tmp_path),
                         'session_id': 's1', 'transcript_path': _transcript(tmp_path)})
    assert wh.main() == 0
    assert calls == []
    assert not (tmp_path / '.archeus' / 'memory' / 'worklog.json').exists()


def test_opted_out_project_captures_nothing(tmp_path, monkeypatch):
    _opt_in(monkeypatch, tmp_path, value=False)
    calls = []
    monkeypatch.setattr(worklog, 'capture_session', lambda *a: calls.append(a))
    monkeypatch.setattr(worklog, 'render_digest', lambda *a: calls.append(a) or 'x')
    _stdin(monkeypatch, {'hook_event_name': 'Stop', 'cwd': str(tmp_path),
                         'session_id': 's1', 'transcript_path': _transcript(tmp_path)})
    assert wh.main() == 0
    _stdin(monkeypatch, {'hook_event_name': 'SessionStart', 'cwd': str(tmp_path)})
    assert wh.main() == 0
    assert calls == []


def test_capture_skips_missing_transcript(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(worklog, 'capture_session', lambda *a: seen.append(a))
    assert wh._capture(str(tmp_path), {'transcript_path': ''}) == 0
    assert wh._capture(str(tmp_path), {'transcript_path': str(tmp_path / 'gone.jsonl')}) == 0
    assert seen == []


def test_missing_session_id_is_passed_through(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(worklog, 'capture_session', lambda *a: seen.append(a))
    tp = _transcript(tmp_path)
    assert wh._capture(str(tmp_path), {'transcript_path': tp}) == 0
    assert seen == [(str(tmp_path), '', tp)]


def test_inject_is_silent_without_worklog_file(tmp_path, monkeypatch, capsys):
    def forbidden(*a):
        raise AssertionError('render_digest must not run without a worklog file')
    monkeypatch.setattr(worklog, 'render_digest', forbidden)
    monkeypatch.setitem(sys.modules, 'claude_sessions.worklog', None)
    monkeypatch.delattr(claude_sessions, 'worklog')
    assert wh._inject(str(tmp_path)) == 0
    assert capsys.readouterr().out == ''


def test_session_start_payload_shape(tmp_path, monkeypatch, capsys):
    d = tmp_path / '.archeus' / 'memory'
    d.mkdir(parents=True)
    (d / 'worklog.json').write_text('{}', encoding='utf-8')
    digests = iter(['Recent work: fixed the parser', ''])
    monkeypatch.setattr(worklog, 'render_digest', lambda cwd: next(digests))
    assert wh._inject(str(tmp_path)) == 0
    out = json.loads(capsys.readouterr().out)['hookSpecificOutput']
    assert out == {'hookEventName': 'SessionStart', 'additionalContext': 'Recent work: fixed the parser'}
    assert wh._inject(str(tmp_path)) == 0
    assert capsys.readouterr().out == ''


def test_event_routing(tmp_path, monkeypatch):
    _opt_in(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(wh, '_capture', lambda cwd, data: calls.append(('capture', cwd)) or 0)
    monkeypatch.setattr(wh, '_inject', lambda cwd: calls.append(('inject', cwd)) or 0)
    for event in ('Stop', 'SessionEnd', 'SessionStart', 'PreToolUse'):
        _stdin(monkeypatch, {'hook_event_name': event, 'cwd': str(tmp_path)})
        assert wh.main() == 0
    assert calls == [('capture', str(tmp_path)), ('capture', str(tmp_path)), ('inject', str(tmp_path))]


@pytest.mark.parametrize('text', ['[1]', '"Stop"', 'not json'])
def test_non_dict_payload_is_ignored(tmp_path, monkeypatch, text):
    _opt_in(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(wh, '_capture', lambda *a: calls.append(a) or 0)
    _stdin(monkeypatch, text)
    assert wh.main() == 0
    assert calls == []


def test_capture_failure_never_fails_the_hook(tmp_path, monkeypatch, capsys):
    _opt_in(monkeypatch, tmp_path)

    def broken(*a):
        raise RuntimeError('capture failed')
    monkeypatch.setattr(worklog, 'capture_session', broken)
    _stdin(monkeypatch, {'hook_event_name': 'Stop', 'cwd': str(tmp_path),
                         'session_id': 's1', 'transcript_path': _transcript(tmp_path)})
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(HOOK, run_name='__main__')
    assert exc.value.code == 0
    assert capsys.readouterr().out == ''
