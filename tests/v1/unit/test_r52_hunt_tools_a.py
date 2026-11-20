"""R52 hunt fyq187: strict xfail probes for defects in the maintained tools/ generators.

Each probe states the correct behaviour and fails for the reason in its xfail
reason. Everything runs in tmp_path; subprocess and network are faked, and no
account home is read.
"""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / 'tools'


def _load(name):
    spec = importlib.util.spec_from_file_location('hunt_fyq187_' + name, TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.xfail(strict=True, reason='gen_metrics --offline rewrites docs/dashboard.md with '
                   'em-dashes over the committed remote numbers and "not yet published"')
def test_offline_run_keeps_the_committed_remote_numbers(tmp_path, monkeypatch):
    mod = _load('gen_metrics')
    out = tmp_path / 'dashboard.md'
    out.write_text('# Project dashboard\n\n| Stars | 9 |\n| Published on PyPI | 2.8.1 |\n',
                   encoding='utf-8')
    monkeypatch.setattr(mod, 'OUT', str(out))
    monkeypatch.setattr(mod, 'write_badge', lambda tests: None)
    monkeypatch.setattr(mod, 'repo_facts', lambda: {
        'version': '2.8.1', 'py_files': 3, 'loc': 100, 'tests': 10, 'docs_pages': 2,
        'commits': 5, 'commits_30d': 1, 'last_commit': '2026-11-01'})
    mod.main(['--offline'])
    text = out.read_text(encoding='utf-8')
    assert '| Stars | 9 |' in text, text


@pytest.mark.xfail(strict=True, reason="gen_api_docs types the sessions and ideas `state` "
                   "filter as Mission['state'], which is not their state set")
def test_sessions_and_ideas_state_filters_use_their_own_states():
    mod = _load('gen_api_docs')
    text = mod.render_v1_client()
    for route in ('listSessions', 'listIdeas'):
        lines = [ln for ln in text.splitlines()
                 if ln.lstrip().startswith(route + ':') and 'state?:' in ln]
        assert lines, route
        assert all("Mission['state']" not in ln for ln in lines), lines


@pytest.mark.xfail(strict=True, reason="claude_tool_drift lets an OSError from the CLI's "
                   "--version run escape main, so the process exits 1 (the drift code) "
                   "instead of the documented 2")
def test_unrunnable_claude_cli_exits_2_not_1(tmp_path, monkeypatch):
    mod = _load('claude_tool_drift')
    monkeypatch.setattr(mod.config, 'get_claude_exe', lambda: 'claude-broken')
    monkeypatch.setattr(mod.config, 'resolve_config_dir', lambda _: str(tmp_path))

    def unrunnable(*args, **kwargs):
        raise OSError('exec format error')
    monkeypatch.setattr(mod.subprocess, 'run', unrunnable)
    assert mod.main([]) == 2
