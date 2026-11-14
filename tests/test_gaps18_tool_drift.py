"""Exit contract and error paths of tools/claude_tool_drift.py.

Every process, socket and config lookup is faked: no claude binary runs, no
socket is opened, no real config dir is read.
"""

import importlib.util
import json
import os
import queue
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / 'tools' / 'claude_tool_drift.py'


@pytest.fixture(scope='module')
def mod():
    spec = importlib.util.spec_from_file_location('claude_tool_drift_under_test', TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def snapshot(mod, monkeypatch):
    snap = {
        'version': '2.1.0',
        'models': ['m1'],
        'tools': ['A'],
        'model_only': {},
        'with_slash_commands': [],
        'mapped_not_offered': [],
    }
    monkeypatch.setattr(mod.tools, 'SNAPSHOT', snap)
    monkeypatch.setattr(mod.tools, 'TOOLS', {'read': ('A',)})
    return snap


class FakeSocket:
    def __init__(self, *a, **kw):
        pass

    def bind(self, addr):
        pass

    def getsockname(self):
        return ('127.0.0.1', 9)

    def close(self):
        pass


@pytest.fixture
def no_socket(mod, monkeypatch):
    monkeypatch.setattr(mod, 'socket', SimpleNamespace(socket=FakeSocket))


@pytest.fixture
def installed(mod, monkeypatch, no_socket, snapshot):
    monkeypatch.setattr(mod.config, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(mod.config, 'resolve_config_dir', lambda cfgdir=None: 'home')
    monkeypatch.setattr(mod.subprocess, 'run', lambda args, **kw: SimpleNamespace(stdout='2.1.0 (Claude Code)\n'))

    def fake_init(exe, home, extra, port):
        if '--tools' in extra:
            return {'tools': ['A', 'Skill', 'mcp__s__t']}
        return {'tools': ['A', 'mcp__s__t']}

    monkeypatch.setattr(mod, '_init', fake_init)


def test_norm_drops_mcp_and_maps_alias(mod, monkeypatch):
    monkeypatch.setattr(mod.tools, 'ALIASES', {'Old': 'New'})
    assert mod._norm(['Old', 'mcp__x__y', 'Bash']) == {'New', 'Bash'}


def test_expected_model_only_and_slash(mod, monkeypatch):
    monkeypatch.setattr(mod.tools, 'SNAPSHOT', {
        'tools': ['A', 'B'],
        'model_only': {'B': ['m2']},
        'with_slash_commands': ['C'],
    })
    assert mod.expected('m1') == {'A'}
    assert mod.expected('m2') == {'A', 'B'}
    assert mod.expected('m1', slash=True) == {'A', 'C'}


def test_main_exit_codes(mod, monkeypatch, capsys):
    results = [
        ({'version': '2.1.0', 'drift': []}, 0, 'Claude Code 2.1.0: no drift'),
        ({'version': '2.1.0', 'drift': ['a', 'b']}, 1, 'Claude Code 2.1.0: a; b'),
        ({'version': '2.1.0', 'error': 'boom'}, 2, 'boom'),
    ]
    for out, code, line in results:
        monkeypatch.setattr(mod, 'check', lambda home=None, out=out: out)
        assert mod.main([]) == code
        assert capsys.readouterr().out.strip() == line


def test_main_json_output(mod, monkeypatch, capsys):
    out = {'version': '2.1.0', 'drift': [], 'observed': {'m1': ['A']}}
    monkeypatch.setattr(mod, 'check', lambda home=None: out)
    assert mod.main(['--json']) == 0
    assert json.loads(capsys.readouterr().out) == out


def test_check_observed_drops_mcp(mod, installed):
    out = mod.check()
    assert out['drift'] == []
    assert out['observed'] == {'m1': ['A'], 'm1+slash': ['A'], 'mapped': ['A', 'Skill']}


def test_version_drift_line(mod, installed, monkeypatch):
    monkeypatch.setattr(mod.subprocess, 'run', lambda args, **kw: SimpleNamespace(stdout='2.2.0 (Claude Code)\n'))
    assert mod.check()['drift'] == ['version 2.2.0, snapshot 2.1.0']


def test_missing_init_is_error_exit_2(mod, installed, monkeypatch):
    def fake_init(exe, home, extra, port):
        if '--disable-slash-commands' in extra and extra[extra.index('--model') + 1] == 'm1':
            return None
        return {'tools': ['A']}

    monkeypatch.setattr(mod, '_init', fake_init)
    out = mod.check()
    assert out == {'version': '2.1.0', 'error': "no init event from claude for ['m1']"}
    assert mod.main([]) == 2


@pytest.mark.xfail(
    strict=True,
    reason=(
        "tools/claude_tool_drift.py:78-79 runs subprocess.run([None, '--version']) when "
        "config.get_claude_exe() is None (harnesses.exe returns None with no binary, "
        "claude_sessions/harnesses.py:749); the TypeError is not caught, so main exits "
        "1 with a traceback, not the documented exit 2 (module docstring line 15)"
    ),
)
def test_defect_missing_exe_exit_2(mod, installed, monkeypatch):
    def run_like_popen(args, **kw):
        os.fspath(args[0])
        return SimpleNamespace(stdout='2.1.0 (Claude Code)\n')

    monkeypatch.setattr(mod.config, 'get_claude_exe', lambda: None)
    monkeypatch.setattr(mod.subprocess, 'run', run_like_popen)
    assert mod.main([]) == 2


@pytest.mark.xfail(
    strict=True,
    reason=(
        "tools/claude_tool_drift.py:78-79 indexes stdout.split()[0] and raises IndexError "
        "when --version prints nothing; not caught, so main exits 1 with a traceback, "
        "not the documented exit 2 (docstring line 15); reachable only with an odd binary"
    ),
)
def test_defect_empty_version_output_exit_2(mod, installed, monkeypatch):
    monkeypatch.setattr(mod.subprocess, 'run', lambda args, **kw: SimpleNamespace(stdout=''))
    assert mod.main([]) == 2


def test_init_timeout_returns_none(mod, monkeypatch):
    class EmptyQueue:
        def __init__(self):
            pass

        def put(self, x):
            pass

        def get(self, timeout=None):
            raise queue.Empty

    class FakeStdin:
        def write(self, b):
            pass

        def close(self):
            pass

    killed = []
    fake_proc = SimpleNamespace(stdin=FakeStdin(), stdout=[])
    monkeypatch.setattr(mod, 'queue', SimpleNamespace(Queue=EmptyQueue, Empty=queue.Empty))
    monkeypatch.setattr(mod.subprocess, 'Popen', lambda *a, **kw: fake_proc)
    monkeypatch.setattr(mod.proc, 'kill_tree', lambda p: killed.append(p))
    assert mod._init('claude', 'home', [], 1) is None
    assert killed == [fake_proc]
