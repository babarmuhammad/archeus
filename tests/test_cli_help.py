"""`archeus --help` answers, and it answers about the whole CLI.

A pip install is most people's first contact with this tool, and `--help` is the
only thing they can type without reading the docs. Two hazards, both guarded
here: it used to fall through to `run()` and START THE TUI (a released package
that opens a full-screen UI when asked for help is broken), and a hand-written
help text drifts from the dispatch table below it — the same rot that produced a
`docs/gui-audit.md` listing seventeen routes which never existed.

So the subcommands are enumerated from the SOURCE of `run()`, not from a list
kept here.
"""

import ast
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import cli as cli_mod, main as main_mod

#: dispatches a user never types — archeus spawns these at itself. They stay
#: out of the help text on purpose; naming them here is what makes that a
#: decision instead of an omission.
INTERNAL = {'--bg-scan', '--failover-serve', '--gateway-serve', '--loop-run',
            '--self-update', 'statusline'}


def _is_argv(node):
    """`sys.argv[...]` or the `argv[...]` parameter of cli.dispatch: the only
    left-hand sides a dispatch can have."""
    if not isinstance(node, ast.Subscript):
        return False
    if isinstance(node.value, ast.Attribute):
        return node.value.attr == 'argv'
    return isinstance(node.value, ast.Name) and node.value.id == 'argv'


def _dispatched():
    """Every command the dispatch handles: `argv[1] == 'x'`, `argv[1] in ('a','b')`
    and the `argv[1:3] == ['workspace','status']` pair. Read off the source of
    cli.dispatch (the shared entry point) and of main.run (the verbs it answers
    itself), so the help text cannot fall behind either."""
    found = set()
    for module, name in ((cli_mod, 'dispatch'), (main_mod, 'run')):
        src = io.open(module.__file__, encoding='utf-8').read()
        fn = next(n for n in ast.walk(ast.parse(src))
                  if isinstance(n, ast.FunctionDef) and n.name == name)
        for node in ast.walk(fn):
            if not isinstance(node, ast.Compare) or not _is_argv(node.left):
                continue
            right = node.comparators[0]
            if isinstance(right, ast.Constant) and isinstance(right.value, str):
                found.add(right.value)
            elif isinstance(right, (ast.List, ast.Tuple, ast.Set)):
                parts = [e.value for e in right.elts
                         if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                if not parts:
                    continue
                # `== ['workspace','status']` is ONE command spelled in two words;
                # `in ('--help','-h')` is several spellings of one.
                if isinstance(node.ops[0], ast.In):
                    found.update(parts)
                else:
                    found.add(' '.join(parts))
    return found


def _run(monkeypatch, capsys, argv):
    monkeypatch.setattr(sys, 'argv', ['archeus'] + argv)
    main_mod.run()
    return capsys.readouterr().out


@pytest.mark.parametrize('flag', ['--help', '-h', 'help'])
def test_help_prints_without_starting_a_ui(monkeypatch, capsys, flag):
    """render.screen_init() is what would take over the terminal — it is below
    the dispatch, so reaching it at all is the failure."""
    from claude_sessions import render
    monkeypatch.setattr(render, 'screen_init',
                        lambda *a, **k: pytest.fail('--help started the TUI'))
    out = _run(monkeypatch, capsys, [flag])
    assert 'archeus' in out and 'USAGE' in out
    assert 'COMMANDS' in out


def test_every_user_facing_subcommand_is_in_the_help(monkeypatch, capsys):
    missing = [c for c in _dispatched() - INTERNAL if c not in cli_mod.HELP]
    assert not missing, 'dispatches run() handles but --help never mentions: %s' % missing


def test_the_enumeration_still_finds_the_dispatch(monkeypatch):
    """The gate above is worthless if the walk stops matching the source shape."""
    found = _dispatched()
    assert {'workspace status', 'recall', 'review', '--help', '--loop-run'} <= found, found


def test_main_verbs_are_exactly_the_non_flag_commands_the_walk_finds():
    """cli.MAIN_VERBS is what dispatch lets through to main.run. If run() gains or
    loses a verb without the list changing, an unknown-verb error or a silent
    fall-through would follow, so the two must stay equal."""
    walked = {c.split()[0] for c in _dispatched() if not c.startswith('-')}
    assert set(cli_mod.MAIN_VERBS) == walked, (cli_mod.MAIN_VERBS, walked)


def test_version_prints_a_version(monkeypatch, capsys):
    out = _run(monkeypatch, capsys, ['--version'])
    assert out.strip(), 'no version printed'


def test_the_help_says_where_the_state_lives(monkeypatch, capsys):
    """The three questions support answers most often: which settings file, which
    config dir, where a project's memory is."""
    out = _run(monkeypatch, capsys, ['--help'])
    for expected in ('archeus.json', 'CLAUDE_CONFIG_DIR', '.archeus/memory'):
        assert expected in out, expected


def _probe(argv, stdin=''):
    import subprocess
    code = ('import sys\n'
            'sys.argv = %r\n'
            'from claude_sessions import cli\n'
            'try:\n'
            '    cli.run()\n'
            'except SystemExit as e:\n'
            '    rc = e.code\n'
            'print(sorted(m for m in sys.modules if m == "archeus" or m.startswith("archeus.")),'
            ' file=sys.stderr)\n'
            'sys.exit(rc)\n' % (argv,))
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return subprocess.run([sys.executable, '-c', code], input=stdin, capture_output=True,
                          text=True, encoding='utf-8', errors='ignore', timeout=60, cwd=root)


def test_the_statusline_path_never_imports_the_v1_package():
    """J2 (p3.5b design gate §8): the V1 dispatch sits AFTER the statusline
    branch and imports lazily, so a conversation turn never pays for it. A
    structural check, not a timing one, so it is deterministic on CI."""
    import ast
    r = _probe(['archeus', 'statusline'], stdin='{}')
    loaded = set(ast.literal_eval(r.stderr.strip().splitlines()[-1]))
    # Q401: statusline.py keeps its instants import (stdlib-only module, no I/O).
    allowed = {'archeus', 'archeus.core', 'archeus.core.domain', 'archeus.core.domain.instants'}
    assert loaded <= allowed, r.stderr


def test_a_locally_refused_v1_verb_imports_only_its_dispatcher():
    """J3: `archeus approve x allow` (no --hash) is refused before Core is asked, and
    imports nothing beyond the standard library and the V1 CLI module itself — no Core,
    no database, no HTTP client. `_api` is the CLI's generated route-path builder and
    imports only `urllib.parse`."""
    r = _probe(['archeus', 'approve', 'x', 'allow'])
    assert r.returncode == 2
    assert 'archeus approve <approval-id> allow|deny --hash H' in r.stderr
    assert r.stderr.strip().splitlines()[-1] == (
        "['archeus', 'archeus.cli', 'archeus.cli._api', 'archeus.cli.main']")


def test_workspace_help_prints_help_and_does_not_start_the_ui(monkeypatch):
    started, printed = [], []
    monkeypatch.setattr(main_mod, 'run', lambda: started.append(1))
    monkeypatch.setattr(cli_mod, 'print_help', lambda: printed.append(1))
    for flag in ('--help', '-h'):
        cli_mod.dispatch(['archeus', 'workspace', flag])
    assert printed == [1, 1] and started == []


def test_refuse_survives_a_stderr_codec_it_does_not_know(monkeypatch):
    class Stderr(io.StringIO):
        encoding = 'no-such-codec'
    monkeypatch.setattr(sys, 'stderr', Stderr())
    with pytest.raises(SystemExit) as exit_info:
        cli_mod._refuse("archeus: unknown command 'x'")
    assert exit_info.value.code == 2
