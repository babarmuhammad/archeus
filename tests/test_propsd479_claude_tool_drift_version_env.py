"""T-9469 #1: the `--version` probe in tools/claude_tool_drift.py `check` must not
bypass the module's own ENV_KEEP sandbox or inherit the locale decoder.

Slice under test: claude_tool_drift.py:124-137 (the `check` version probe: the
`subprocess.run([exe, '--version'], ...)` call and its `except` tuple).

The invariant is the comment and allowlist at :38-49 — "the child gets these and
nothing else: no API keys, cloud credentials or tokens. The home variables are not
kept: they come only from --home, in _env" — which every other spawn in the file
honours: `_init` builds `env = _env(home, port)` and hands it to `Popen(..., env=env,
...)` (:54-59), and `_init` decodes the CLI's own output with
`decode('utf-8', 'replace')` (:96-98) instead of trusting the locale. The version
probe did neither: it passed no `env=` (so the child inherited the whole ambient
environment — the operator's real HOME/USERPROFILE/CLAUDE_CONFIG_DIR and every
secret in the shell) and no `encoding=`/`errors=` (so a `--version` line with one
non-decodable byte raised UnicodeDecodeError past the
`except (OSError, subprocess.TimeoutExpired)` handler and crashed the tool with a
traceback instead of returning its `{'version': '', 'error': ...}` shape).

Fixtures (module loader, snapshot, FakeSocket/no_socket, the installed-style fake
spawns) are copied from tests/test_gaps18_tool_drift.py, never imported.

Probes 1, 2 and 3 are RED before the fix and green after it; probe 4 is a GREEN
control pinning what must not change. Every spawn in every probe is a patched
`subprocess.run`: the real claude binary never runs, no socket is opened, no real
config dir is read (`HOME`/`CLAUDE_CONFIG_DIR` are asserted to be the *named*
sandbox home, never the ambient one).
"""

import importlib.util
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
    monkeypatch.setattr(mod.subprocess, 'run',
                        lambda args, **kw: SimpleNamespace(stdout='2.1.0 (Claude Code)\n'))

    def fake_init(exe, home, extra, port, refusals=None):
        if '--tools' in extra:
            return {'tools': ['A', 'Skill', 'mcp__s__t']}
        return {'tools': ['A', 'mcp__s__t']}

    monkeypatch.setattr(mod, '_init', fake_init)
    return mod


@pytest.fixture
def recorder(mod, monkeypatch, no_socket, snapshot):
    """Like test_gaps18_tool_drift.py's `installed` (copied, never imported), but the
    fake `subprocess.run` keeps its call in the returned dict so probes can read it."""
    seen = {}
    monkeypatch.setattr(mod.config, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(mod.config, 'resolve_config_dir', lambda cfgdir=None: 'home')
    monkeypatch.setattr(mod.subprocess, 'run',
                        lambda args, **kw: seen.update(args=args, **kw)
                        or SimpleNamespace(stdout='2.1.0 (Claude Code)\n'))

    def fake_init(exe, home, extra, port, refusals=None):
        if '--tools' in extra:
            return {'tools': ['A', 'Skill', 'mcp__s__t']}
        return {'tools': ['A', 'mcp__s__t']}

    monkeypatch.setattr(mod, '_init', fake_init)
    return seen


def test_the_version_probe_gets_the_sandboxed_environment_not_the_ambient_one(
        mod, recorder, monkeypatch, tmp_path):
    """RED before the fix (probe 1): the probe passed no `env=`, so `subprocess.run`
    inherited `os.environ` wholesale — the real HOME/USERPROFILE/CLAUDE_CONFIG_DIR
    and every secret in the shell — the exact leak the allowlist comment at :38-39
    promises cannot happen, while `_init` (:54-59) already passes `_env(home, port)`
    to every other spawn of the same executable."""
    sandbox_home = str(tmp_path / 'sandbox-home')
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'sk-secret')
    monkeypatch.setenv('AWS_ACCESS_KEY_ID', 'AKIA-decoy')
    monkeypatch.setenv('GITHUB_TOKEN', 'gh-decoy')
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'real-config'))
    monkeypatch.setenv('HOME', '/real/home')
    monkeypatch.setenv('USERPROFILE', 'C:\\real')
    monkeypatch.setenv('PATH', '/sandbox/path')
    mod.check(sandbox_home, exe='claude')
    assert recorder.get('env') is not None  # today the keyword is absent -> None
    for leaked in ('ANTHROPIC_API_KEY', 'AWS_ACCESS_KEY_ID', 'GITHUB_TOKEN'):
        assert leaked not in recorder['env']
    assert recorder['env']['HOME'] == sandbox_home
    assert recorder['env']['CLAUDE_CONFIG_DIR'] == sandbox_home
    assert recorder['env']['PATH'] == '/sandbox/path'  # the allowlist still lets PATH through
    assert recorder['env']['DISABLE_AUTOUPDATER'] == '1'


def test_a_version_line_that_is_not_decodable_returns_the_error_shape_instead_of_a_traceback(
        mod, installed, monkeypatch, tmp_path):
    """RED before the fix (probe 2): the fake raises exactly what a strict decode of a
    non-decodable `--version` line raises today — `text=True` with no `encoding=`/
    `errors=` decodes with `locale.getpreferredencoding(False)` and `errors='strict'`,
    so one non-ASCII byte in the version line raises this UnicodeDecodeError (a
    ValueError). The handler at :133 caught only OSError and TimeoutExpired, so the
    tool died with a traceback instead of its promised error shape. This probe pins
    the *handler* (the except tuple); probe 3 pins the keyword that avoids the raise."""
    def boom(args, **kw):
        raise UnicodeDecodeError('utf-8', b'\xff\xfex', 0, 1, 'invalid start byte')

    monkeypatch.setattr(mod.subprocess, 'run', boom)
    got = mod.check(str(tmp_path / 'h'), exe='claude')
    assert 'error' in got and got['version'] == ''
    assert 'did not run' in got['error']


def test_the_probe_declares_its_decoding_instead_of_inheriting_the_locale(
        mod, recorder, monkeypatch, tmp_path):
    """RED before the fix (probe 3): `text=True` with no `encoding=`/`errors=` decodes
    with locale.getpreferredencoding(False) and errors='strict' — ANSI_X3.4-1968 in a
    container with LANG unset. Run under a hostile LANG=C so the test cannot succeed
    by accidentally inheriting a UTF-8 locale."""
    monkeypatch.setenv('LANG', 'C')
    mod.check(str(tmp_path / 'h'), exe='claude')
    assert recorder.get('encoding') == 'utf-8'
    assert recorder.get('errors') in ('replace', 'backslashreplace')


def test_the_probe_still_asks_for_exactly_what_it_asked_for_before(
        mod, recorder, monkeypatch, tmp_path):
    """GREEN control before and after the fix: the command, capture_output and
    timeout=60 stay; the two unchanged error returns keep their shape; with no
    executable found nothing is spawned."""
    home = str(tmp_path / 'h')

    monkeypatch.setattr(mod.config, 'get_claude_exe', lambda: None)
    assert mod.check(home) == {'version': '', 'error': 'no Claude Code executable found'}
    assert recorder == {}  # nothing was spawned
    monkeypatch.setattr(mod.config, 'get_claude_exe', lambda: 'claude')

    got = mod.check(home, exe='claude')
    assert recorder['args'] == ['claude', '--version']
    assert recorder['capture_output'] is True
    assert recorder['timeout'] == 60
    assert got['version'] == '2.1.0'

    def raise_oserror(args, **kw):
        raise OSError('no such file')

    monkeypatch.setattr(mod.subprocess, 'run', raise_oserror)
    got = mod.check(home, exe='claude')
    assert got['version'] == ''
    assert got['error'].startswith('claude did not run:')

    monkeypatch.setattr(mod.subprocess, 'run', lambda args, **kw: SimpleNamespace(stdout='   \n'))
    got = mod.check(home, exe='claude')
    assert got['version'] == ''
    assert got['error'].endswith('printed no version')
