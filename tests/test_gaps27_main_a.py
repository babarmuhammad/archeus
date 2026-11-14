"""T-1797 · claude_sessions/main.py CLI entry: argument parsing and subcommand
dispatch in run() (lines 279-449) and the recall CLI helper (lines 36-48).

Probes, by source line in claude_sessions/main.py at this worktree:
 1. 295-296  `recall --gui`: a flag-looking word is query text, not a UI mode
 2. 36-48    non-ASCII query words and non-ASCII cwd reach recall.retrieve
 3. 47       an empty recall result prints the placeholder, no project folder
 4. 295      bare `recall` with no query falls through to the TUI (xfail, strict)
 5. 310-312  `review` passes the tail verbatim and exits with its code
 6. 306-308  `sync-accounts` passes the tail verbatim and exits with its code
 7. 330-335  `--failover-stop` with no profiles prints the message, exit 0
 8. 330-335  `--failover-stop` joins each profile's message with '; '
 9. 321-329  daemon serve dispatch: default port/profile, non-ASCII profile kept
10. 431-435  `--gui --tui` resolves to GUI; `--tui` alone beats ui_mode gui

No UI starts, the real home and settings are never read, and no process is
spawned: every migration, background check, chcp call, GUI and TUI entry is
replaced. The startup fixture raises _Stop at render.screen_init (line 448) so a
probe that reaches the TUI stops there.
"""
import atexit
import os
import sys

import pytest

from claude_sessions import (config, failover, gateway, gui, main as main_mod,
                             migrate, models, provision, recall, render, review,
                             rotate, skills, versions)
from claude_sessions.paths import encode_component


class _Stop(Exception):
    pass


@pytest.fixture
def startup(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(atexit, 'register', lambda *a, **k: None)
    monkeypatch.setattr(os, 'system', lambda cmd: seen.append(('system', cmd)) or 0)
    monkeypatch.setattr(main_mod, 'load_settings', lambda: {'ui_mode': 'tui'})
    monkeypatch.setattr(main_mod, 'projects_dir', str(tmp_path / 'no-projects'))
    monkeypatch.setattr(migrate, 'pending', lambda: False)
    monkeypatch.setattr(migrate, 'repair_commands', lambda *a, **k: None)
    monkeypatch.setattr(migrate, 'sweep', lambda *a, **k: ([], []))
    monkeypatch.setattr(migrate, 'coinstalled_warning', lambda: None)
    monkeypatch.setattr(migrate, 'stale_env_warning', lambda: None)
    monkeypatch.setattr(migrate, 'stale_plugin_warning', lambda *a, **k: None)
    monkeypatch.setattr(rotate, 'ensure_hook', lambda: None)
    monkeypatch.setattr(config, 'migrate_settings', lambda s: (s, False))
    monkeypatch.setattr(skills, 'migrate_library', lambda *a, **k: None)
    monkeypatch.setattr(versions, 'start_background_check', lambda: None)
    monkeypatch.setattr(versions, 'update_on_quit', lambda: None)
    monkeypatch.setattr(models, 'refresh_in_background', lambda: None)
    monkeypatch.setattr(gui, 'run_gui', lambda *a, **k: seen.append(('gui',)))

    def tui():
        seen.append(('tui',))
        raise _Stop

    monkeypatch.setattr(render, 'screen_init', tui)
    return seen


def _argv(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['archeus', *args])


def _run_capturing_exit():
    with pytest.raises(SystemExit) as exc:
        main_mod.run()
    return exc.value.code


def test_recall_flag_like_word_is_query_text(monkeypatch, startup, capsys):
    calls = []
    monkeypatch.setattr(recall, 'retrieve',
                        lambda *a, **k: calls.append(a) or {'text': 'memo', 'empty': False})
    _argv(monkeypatch, 'recall', '--gui')
    main_mod.run()
    assert calls and calls[0][2] == '--gui'
    assert startup == []
    assert capsys.readouterr().out == 'memo\n'


def test_recall_non_ascii_query_and_cwd_reach_retrieve(monkeypatch, tmp_path, startup, capsys):
    cwd = tmp_path / 'café ñ'
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    real_cwd = os.path.abspath(os.getcwd())
    projects = tmp_path / 'projects'
    encoded = encode_component(real_cwd)
    os.makedirs(os.path.join(str(projects), encoded))
    monkeypatch.setattr(main_mod, 'projects_dir', str(projects))
    monkeypatch.setattr(main_mod, 'load_settings', lambda: {'memory_budget': 321})
    calls = []
    monkeypatch.setattr(recall, 'retrieve',
                        lambda *a, **k: calls.append(a) or {'text': 'ok', 'empty': False})
    _argv(monkeypatch, 'recall', 'ñandú', 'été')
    main_mod.run()
    assert calls == [(real_cwd, os.path.join(str(projects), encoded),
                      'ñandú été', 321)]
    assert startup == []


def test_recall_empty_result_prints_placeholder(monkeypatch, tmp_path, startup, capsys):
    monkeypatch.chdir(tmp_path)
    calls = []
    monkeypatch.setattr(recall, 'retrieve',
                        lambda *a, **k: calls.append(a) or {'text': '', 'empty': True})
    _argv(monkeypatch, 'recall', 'anything')
    main_mod.run()
    assert calls[0][1] is None
    assert capsys.readouterr().out == '(no relevant project memory)\n'


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/main.py:295 `len(sys.argv) >= 3` lets a bare '
           '`recall` fall through to the TUI (render.screen_init at main.py:448); '
           'main.py:293 says recall is scriptable, no TUI')
def test_bare_recall_does_not_open_the_tui(monkeypatch, startup):
    _argv(monkeypatch, 'recall')
    try:
        main_mod.run()
    except _Stop:
        pass
    assert startup == []


def test_review_passes_tail_verbatim_and_exits_with_its_code(monkeypatch, startup):
    got = []
    monkeypatch.setattr(review, 'review_cli',
                        lambda argv: got.append(list(argv)) or 3)
    _argv(monkeypatch, 'review', '--branch', 'main', 'src/ñ.py')
    assert _run_capturing_exit() == 3
    assert got == [['--branch', 'main', 'src/ñ.py']]
    assert startup == []


def test_sync_accounts_passes_tail_and_exits_with_its_code(monkeypatch, startup):
    got = []
    monkeypatch.setattr(provision, 'main', lambda argv=None: got.append(list(argv)) or 2)
    _argv(monkeypatch, 'sync-accounts', '--dry-run')
    assert _run_capturing_exit() == 2
    assert got == [['--dry-run']]
    assert startup == []


def test_failover_stop_without_profiles_says_so(monkeypatch, startup, capsys):
    stopped = []
    monkeypatch.setattr(config, 'provider_profiles', lambda s=None: [])
    monkeypatch.setattr(failover, 'stop_running', lambda p: stopped.append(p) or (True, 'x'))
    _argv(monkeypatch, '--failover-stop')
    assert _run_capturing_exit() == 0
    assert stopped == []
    assert capsys.readouterr().out == 'no provider profiles configured\n'


def test_failover_stop_joins_each_profile_message(monkeypatch, startup, capsys):
    monkeypatch.setattr(config, 'provider_profiles', lambda s=None: ['a', 'b'])
    monkeypatch.setattr(failover, 'stop_running', lambda p: (True, 'stopped ' + p))
    _argv(monkeypatch, '--failover-stop')
    assert _run_capturing_exit() == 0
    assert capsys.readouterr().out == 'stopped a; stopped b\n'


def test_serve_daemons_default_args_and_keep_non_ascii_profile(monkeypatch, startup):
    got = []
    monkeypatch.setattr(failover, 'serve_cli', lambda port, pid='': got.append((port, pid)) or 5)
    monkeypatch.setattr(gateway, 'serve_cli', lambda port, pid='': got.append((port, pid)) or 0)
    _argv(monkeypatch, '--failover-serve')
    assert _run_capturing_exit() == 5
    _argv(monkeypatch, '--gateway-serve', '8123', 'perfil-ñ')
    assert _run_capturing_exit() == 0
    assert got == [(0, ''), ('8123', 'perfil-ñ')]
    assert startup == []


def test_gui_flag_beats_tui_flag_and_ui_mode(monkeypatch, startup):
    _argv(monkeypatch, '--gui', '--tui')
    main_mod.run()
    assert startup == [('gui',)]

    startup.clear()
    monkeypatch.setattr(main_mod, 'load_settings', lambda: {'ui_mode': 'gui'})
    _argv(monkeypatch, '--tui')
    with pytest.raises(_Stop):
        main_mod.run()
    assert ('gui',) not in startup
    assert startup[-1] == ('tui',)
