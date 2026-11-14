"""T-1881: claude_sessions/cli.py argv edges (run dispatch, HELP, print_help,
print_version, V1_VERBS). test_gaps19_cli_a.py already pins the routing table; this
file pins argv shape, exit codes, output shape and exception propagation.

Every lazy target (statusline.main, archeus.cli.main.main, main.run) is a recorder and
versions.self_installed is replaced, so no UI starts, no socket opens, no process runs
and nothing reads ~/.claude.

Strict xfails (source defects):
  claude_sessions/cli.py:50  status help says 'Exit 0 yes, 1 no'; status() also returns 2 and 3.
  claude_sessions/cli.py:46  core help omits --remote-host H, which core accepts.
"""
import importlib
import io
import re
import sys

import pytest

from claude_sessions import cli as cli_mod, main as main_mod, statusline, versions

v1_main = importlib.import_module('archeus.cli.main')

HELP_LINES = cli_mod.HELP.splitlines()


@pytest.fixture(autouse=True)
def no_install_record(monkeypatch):
    monkeypatch.setattr(versions, 'self_installed', lambda: '0.0.0')


@pytest.fixture
def seen(monkeypatch):
    calls = []
    rets = {'statusline': 0, 'v1': 0}

    def statusline_main(argv=None):
        calls.append(('statusline', list(argv or [])))
        return rets['statusline']

    def v1(argv):
        calls.append(('v1', list(argv)))
        return rets['v1']

    def ui_run():
        calls.append(('run', list(sys.argv[1:])))

    monkeypatch.setattr(statusline, 'main', statusline_main)
    monkeypatch.setattr(v1_main, 'main', v1)
    monkeypatch.setattr(main_mod, 'run', ui_run)
    return calls, rets


def invoke(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['archeus', *args])
    try:
        cli_mod.run()
    except SystemExit as e:
        return ('exit', e.code)
    return ('return', None)


def test_no_arguments_opens_the_ui(monkeypatch, seen):
    calls, _ = seen
    assert invoke(monkeypatch) == ('return', None)
    assert calls == [('run', [])]


@pytest.mark.parametrize('word', ['', 'frobnicate', 'CORE', 'Help', '--HELP',
                                  'Statusline', '--Version', 'core ', ' core'])
def test_unknown_or_miscased_words_fall_through_to_the_ui_with_argv_intact(monkeypatch, seen, word):
    calls, _ = seen
    invoke(monkeypatch, word, 'x')
    assert calls == [('run', [word, 'x'])]


@pytest.mark.parametrize('args', [['recall', '--help'], ['workspace', '--help'],
                                  ['review', '-h'], ['sync-accounts', '--yes']])
def test_option_shaped_second_word_never_triggers_help_or_version(monkeypatch, seen, args):
    calls, _ = seen
    assert invoke(monkeypatch, *args) == ('return', None)
    assert calls == [('run', args)]


@pytest.mark.parametrize('flag', ['--help', '-h', 'help'])
def test_help_returns_normally_and_writes_plain_text(monkeypatch, seen, capsys, flag):
    calls, _ = seen
    assert invoke(monkeypatch, flag) == ('return', None)
    out = capsys.readouterr().out
    assert out.startswith('archeus 0.0.0 — ')
    assert '\x1b' not in out
    assert calls == []


@pytest.mark.parametrize('flag', ['--version', '-V'])
def test_version_prints_one_line_and_returns(monkeypatch, seen, capsys, flag):
    calls, _ = seen
    assert invoke(monkeypatch, flag) == ('return', None)
    assert capsys.readouterr().out == '0.0.0\n'
    assert calls == []


def test_help_wins_over_later_words(monkeypatch, seen, capsys):
    calls, _ = seen
    assert invoke(monkeypatch, '--help', '--version') == ('return', None)
    assert capsys.readouterr().out.startswith('archeus 0.0.0 — ')
    assert calls == []


def test_statusline_wins_over_help_and_keeps_its_tail_verbatim(monkeypatch, seen):
    calls, _ = seen
    tail = ['--help', 'C:\\My Projects\\..\\x y', 'a\x1b[0m\tb', '']
    assert invoke(monkeypatch, 'statusline', *tail) == ('exit', 0)
    assert calls == [('statusline', tail)]


def test_surrogate_escaped_argv_passes_through_without_crashing(monkeypatch, seen):
    calls, _ = seen
    raw = 'caf\udce9'
    assert invoke(monkeypatch, 'statusline', raw) == ('exit', 0)
    assert calls == [('statusline', [raw])]
    assert invoke(monkeypatch, raw) == ('return', None)
    assert calls[-1] == ('run', [raw])


@pytest.mark.parametrize('code', [0, 1, 2, 3])
def test_v1_verb_exit_code_is_the_process_exit_code(monkeypatch, seen, code):
    calls, rets = seen
    rets['v1'] = code
    assert invoke(monkeypatch, 'status') == ('exit', code)
    assert calls == [('v1', ['status'])]


@pytest.mark.parametrize('code', [0, 3])
def test_statusline_exit_code_is_the_process_exit_code(monkeypatch, seen, code):
    _, rets = seen
    rets['statusline'] = code
    assert invoke(monkeypatch, 'statusline') == ('exit', code)


def test_statusline_none_result_exits_zero(monkeypatch, seen):
    _, rets = seen
    rets['statusline'] = None
    assert invoke(monkeypatch, 'statusline') == ('exit', None)


def test_failover_stop_is_listed_and_reaches_the_legacy_dispatcher(monkeypatch, seen):
    calls, _ = seen
    assert invoke(monkeypatch, '--failover-stop') == ('return', None)
    assert calls == [('run', ['--failover-stop'])]


def test_exception_from_the_ui_escapes_unchanged(monkeypatch):
    def boom():
        raise RuntimeError('ui failed')
    monkeypatch.setattr(main_mod, 'run', boom)
    monkeypatch.setattr(sys, 'argv', ['archeus'])
    with pytest.raises(RuntimeError, match='ui failed'):
        cli_mod.run()


def test_print_help_tolerates_a_stdout_without_reconfigure(monkeypatch):
    buf = io.StringIO()
    monkeypatch.setattr(sys, 'stdout', buf)
    cli_mod.print_help()
    assert buf.getvalue().startswith('archeus 0.0.0 — ')


def test_v1_verb_table_has_no_duplicates_and_is_lowercase_identifiers():
    verbs = cli_mod.V1_VERBS
    assert len(set(verbs)) == len(verbs)
    assert all(v.isidentifier() and v == v.lower() for v in verbs)


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/cli.py:50 status help says 'Exit 0 yes, 1 no'; "
    "archeus/cli/main.py:871-916 status() also returns 2 (discovery failed) and 3 (engine failed)"))
def test_help_status_line_lists_every_exit_code():
    line = next(l for l in HELP_LINES if l.startswith('  status '))
    assert re.search(r'\b2\b', line) and re.search(r'\b3\b', line), line


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/cli.py:46-47 core help omits --remote-host H; "
    "archeus/cli/main.py:224-229 (_core_args) accepts it for core"))
def test_help_documents_core_remote_host():
    assert '--remote-host' in cli_mod.HELP
