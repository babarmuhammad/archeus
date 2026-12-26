"""fyq660 (QWEN-REVIEW-T-2441 F7, T-2440 F7): two hook failure paths must leave a trace.

1. worklog_hook._enabled_for: the gate failure event echoed str(e) unscrubbed into the
   machine-wide event log, so a home path from a settings error landed there verbatim.
2. concise_hook.main: when hookrules cannot be imported the hook exits 0 with empty
   stdout and nothing on stderr, so the lost rule is invisible. Exit code stays 0.
"""
import runpy
import sys

import pytest


@pytest.fixture
def isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    return tmp_path


def test_gate_failure_event_scrubs_home_path(isolated_home, monkeypatch):
    from claude_sessions import config, events
    from claude_sessions import worklog_hook
    recorded = []
    monkeypatch.setattr(events, 'record', lambda *a, **k: recorded.append((a, k)))

    def boom():
        raise OSError(r'cannot read C:\Users\alicex\.claude\settings.json')
    monkeypatch.setattr(config, 'load_settings', boom)

    assert worklog_hook._enabled_for(str(isolated_home)) is False
    assert recorded, 'the gate failure must be recorded'
    detail = ' '.join(str(v) for a, k in recorded for v in list(a) + list(k.values()))
    assert 'alicex' not in detail


def test_concise_hook_says_on_stderr_when_rule_import_fails(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, 'claude_sessions.hookrules', None)
    monkeypatch.setattr(sys, 'stdin', __import__('io').StringIO('{}'))
    with pytest.raises(SystemExit) as e:
        runpy.run_path(
            str(__import__('pathlib').Path(__file__).resolve().parents[1]
                / 'claude_sessions' / 'concise_hook.py'),
            run_name='__main__')
    captured = capsys.readouterr()
    assert e.value.code == 0
    assert captured.out == ''
    assert captured.err.strip(), 'a lost concise rule must leave a line on stderr'
