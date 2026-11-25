"""T-1609 — claude_sessions/cli.py console dispatch, version fallback and help
rendering (lines 18-138: HELP, _version, _utf8_stdout, print_help,
print_version, V1_VERBS, run).

The lazy targets (statusline.main, archeus.cli.main.main, main.run) and
versions.self_installed are replaced with recorders. No UI starts, no port is
opened, nothing reads ~/.claude or ARCHEUS_HOME, and no subprocess is spawned.
"""
import importlib
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import cli as cli_mod, main as main_mod, statusline, versions

v1_main = importlib.import_module('archeus.cli.main')


@pytest.fixture
def targets(monkeypatch):
    """Recorders on every lazy target; returns the list of (target, argv) calls."""
    calls = []

    def record(name, ret=None):
        def fn(*args, **kwargs):
            calls.append((name, args[0] if args else None))
            return ret
        return fn

    monkeypatch.setattr(statusline, 'main', record('statusline', 0))
    monkeypatch.setattr(v1_main, 'main', record('v1', 0))
    monkeypatch.setattr(main_mod, 'run', record('run'))
    monkeypatch.setattr(cli_mod, 'print_help', lambda: calls.append(('help', None)))
    monkeypatch.setattr(cli_mod, 'print_version', lambda: calls.append(('version', None)))
    return calls


def _argv(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['archeus', *args])


@pytest.mark.parametrize('args, target', [
    (['statusline', 'x'], 'statusline'),
    (['core'], 'v1'),
    (['status'], 'v1'),
    (['gui'], 'v1'),
    (['--gui'], 'run'),
    (['--tui'], 'run'),
    ([], 'run'),
    (['workspace', '--help'], 'run'),
    (['--help'], 'help'),
    (['-V'], 'version'),
])
def test_each_argv_reaches_exactly_one_target(monkeypatch, targets, args, target):
    _argv(monkeypatch, *args)
    try:
        cli_mod.run()
    except SystemExit:
        pass
    assert [name for name, _ in targets] == [target]


def test_v1_verbs_equal_v1_dispatcher():
    assert tuple(v1_main.VERBS) == cli_mod.V1_VERBS


def test_statusline_argv_is_the_tail(monkeypatch, targets):
    _argv(monkeypatch, 'statusline', 'a', 'b')
    monkeypatch.setattr(statusline, 'main', lambda argv: (targets.append(('statusline', list(argv))), 3)[1])
    with pytest.raises(SystemExit) as exc:
        cli_mod.run()
    assert exc.value.code == 3
    assert targets == [('statusline', ['a', 'b'])]


def test_v1_verb_keeps_verb_in_argv(monkeypatch, targets):
    _argv(monkeypatch, 'status', '--json')
    with pytest.raises(SystemExit):
        cli_mod.run()
    assert targets == [('v1', ['status', '--json'])]


def test_help_flag_only_as_first_argument(monkeypatch, targets):
    _argv(monkeypatch, 'workspace', '--help')
    cli_mod.run()
    assert targets == [('run', None)]


@pytest.mark.parametrize('args', [['core'], ['status', '--json'], ['--gui'], ['statusline', 'x'], ['-V']])
def test_python_m_claude_sessions_dispatches_like_the_console_script(monkeypatch, targets, args):
    """`python -m claude_sessions` and the `archeus` script share cli.dispatch: a
    V1 verb reaches the V1 CLI from both, not only from the console script."""
    import runpy
    _argv(monkeypatch, *args)
    try:
        cli_mod.run()
    except SystemExit:
        pass
    via_script = list(targets)
    targets.clear()
    _argv(monkeypatch, *args)
    try:
        runpy.run_module('claude_sessions.__main__', run_name='__main__', alter_sys=True)
    except SystemExit:
        pass
    assert targets == via_script and via_script


def test_version_failure_degrades_to_unknown(monkeypatch, capsys):
    def boom():
        raise RuntimeError('no install record')
    monkeypatch.setattr(versions, 'self_installed', boom)
    cli_mod.print_version()
    assert capsys.readouterr().out.strip() == 'unknown'
    cli_mod.print_help()
    first = capsys.readouterr().out.splitlines()[0]
    assert first.startswith('archeus —')


def test_help_template_formats_with_and_without_version(monkeypatch, capsys):
    monkeypatch.setattr(cli_mod, '_version', lambda: '0.0.0')
    cli_mod.print_help()
    assert capsys.readouterr().out.splitlines()[0] == 'archeus 0.0.0 — The memory and workspace layer for AI coding agents.'
    monkeypatch.setattr(cli_mod, '_version', lambda: '')
    cli_mod.print_help()
    assert capsys.readouterr().out.splitlines()[0] == 'archeus — The memory and workspace layer for AI coding agents.'


def test_help_survives_a_cp1252_pipe(monkeypatch):
    monkeypatch.setattr(cli_mod, '_version', lambda: '')
    buf = io.BytesIO()
    pipe = io.TextIOWrapper(buf, encoding='cp1252', errors='strict')
    monkeypatch.setattr(sys, 'stdout', pipe)
    cli_mod.print_help()
    pipe.flush()
    assert '—' in buf.getvalue().decode('utf-8')


def test_print_version_unknown_when_empty(monkeypatch, capsys):
    monkeypatch.setattr(versions, 'self_installed', lambda: '')
    cli_mod.print_version()
    assert capsys.readouterr().out.strip() == 'unknown'


def test_fallthrough_keeps_gui_flag(monkeypatch):
    _argv(monkeypatch, '--gui')
    seen = {}

    def fake_run():
        seen['argv'] = list(sys.argv)
    monkeypatch.setattr(main_mod, 'run', fake_run)
    cli_mod.run()
    assert seen['argv'] == ['archeus', '--gui']


def test_unknown_verb_exits_2_and_names_it(monkeypatch, targets, capsys):
    """Owner decision 288 (c): a first argument that is neither a flag nor a known
    verb is an error, not a fall-through into the TUI."""
    _argv(monkeypatch, 'frobnicate')
    with pytest.raises(SystemExit) as exc:
        cli_mod.run()
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert 'frobnicate' in err and '--help' in err
    assert '\n' not in err.strip()
    assert targets == []


@pytest.mark.parametrize('verb, target', (
    [(v, 'v1') for v in cli_mod.V1_VERBS]
    + [('workspace status', 'run'), ('recall', 'run'), ('review', 'run'),
       ('sync-accounts', 'run'), ('statusline', 'statusline'), ('help', 'help')]))
def test_every_known_verb_reaches_its_target(monkeypatch, targets, verb, target):
    _argv(monkeypatch, *(verb.split() if ' ' in verb else [verb, 'x']))
    try:
        cli_mod.run()
    except SystemExit:
        pass
    assert [name for name, _ in targets] == [target]


def test_unknown_flag_still_opens_the_tui(monkeypatch, targets):
    """Only verbs are checked: an unknown flag keeps today's behaviour."""
    _argv(monkeypatch, '--bogus')
    cli_mod.run()
    assert [name for name, _ in targets] == ['run']
