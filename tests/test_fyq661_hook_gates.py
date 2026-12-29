"""fyq661 hook failure paths must leave a trace and exit 0.

1. recall_hook._enabled_for: a failed project gate fell through to the global default
   with no event (T-2441 F10), so a settings fault could switch memory injection on or off.
2. minimalcode_hook: the hookrules import ran at module level, outside any try, so a broken
   import died with exit 1 and a traceback while its sibling concise_hook exits 0 (T-2440 F8).
"""
import io
import pathlib
import runpy
import sys

import pytest


@pytest.fixture
def isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    return tmp_path


def test_recall_gate_failure_is_recorded(isolated_home, monkeypatch):
    from claude_sessions import events, paths, recall_hook
    recorded = []
    monkeypatch.setattr(events, 'record', lambda *a, **k: recorded.append((a, k)))

    def boom(_p):
        raise OSError('cannot encode the project path')
    monkeypatch.setattr(paths, 'encode_component', boom)
    settings = {'memory_prompt_hook': True}

    assert recall_hook._enabled_for(str(isolated_home), settings) is True   # global default
    assert recorded, 'the gate failure must be recorded, not silently replaced by the default'
    assert recorded[0][0][0] == 'recall'


def test_minimalcode_hook_exits_zero_when_rule_import_fails(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, 'claude_sessions.hookrules', None)
    monkeypatch.setattr(sys, 'stdin', io.StringIO('{}'))
    path = (pathlib.Path(__file__).resolve().parents[1]
            / 'claude_sessions' / 'minimalcode_hook.py')
    with pytest.raises(SystemExit) as e:
        runpy.run_path(str(path), run_name='__main__')
    captured = capsys.readouterr()
    assert e.value.code == 0
    assert captured.out == ''
    assert 'minimalcode_hook' in captured.err
