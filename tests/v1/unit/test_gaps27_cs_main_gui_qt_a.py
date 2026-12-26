"""T-1976 (P20 probe): claude_sessions/main.py run() argv edges, the choice-file
line helpers, the port-taking daemon dispatch, and the pure helpers of
claude_sessions/gui_qt.py (_icon_path, _page_bg).

Not covered here because tests/test_gaps27_main_a.py already pins them: recall
flag-like words and non-ASCII query, review and sync-accounts exit codes,
--failover-stop messages, --gui beating --tui, daemon default args.

Not reachable without PySide6: gui_qt.run_desktop and gui_qt.run_v1 import PySide6
at call time and start a QApplication, so they are skipped.

Every seam that binds a port, starts a TUI or GUI, writes a settings file or
launches claude is replaced. Settings, choice file and projects folder live under
tmp_path; HOME and the config-dir variables point there too.
"""
import os
import sys

import pytest

from claude_sessions import config, failover, gateway, gui_qt, main as main_mod, render, recall
from claude_sessions import gui, models, migrate, rotate, skills, versions
from claude_sessions.themes import PALETTES, WORLDS


class _Stop(Exception):
    pass


OPTS = {'effort': 'high', 'model': 'opus', 'perm': '', 'name': '', 'worktree': '',
        'cfgdir': '', 'agent': '', 'agents_json': '', 'max_thinking': '',
        'subagent_model': '', 'provider': '', 'provider_model': ''}


@pytest.fixture
def home(monkeypatch, tmp_path):
    root = tmp_path / 'home'
    root.mkdir()
    for var in ('HOME', 'USERPROFILE', 'CLAUDE_CONFIG_DIR', 'LOCALAPPDATA', 'APPDATA',
                'ARCHEUS_HOME'):
        monkeypatch.setenv(var, str(root))
    monkeypatch.setattr(config, 'settings_file', str(root / 'archeus.json'))
    monkeypatch.setattr(main_mod, 'choice_file', str(root / 'choice.txt'))
    monkeypatch.setattr(main_mod, 'projects_dir', str(root / 'no-projects'))
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def startup(monkeypatch, home):
    seen = []
    monkeypatch.setattr(main_mod.atexit, 'register', lambda *a, **k: None)
    monkeypatch.setattr(os, 'system', lambda cmd: 0)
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
    monkeypatch.setattr(versions, 'restore_orphans', lambda: None)
    monkeypatch.setattr(versions, 'update_on_quit', lambda: None)
    monkeypatch.setattr(models, 'refresh_in_background', lambda: None)
    monkeypatch.setattr(gui, 'run_gui', lambda *a, **k: seen.append(('gui',)))

    def tui():
        seen.append(('tui',))
        raise _Stop

    monkeypatch.setattr(render, 'screen_init', tui)
    return seen


@pytest.fixture
def daemon(monkeypatch):
    bound = []

    def refuse_to_bind(port, *a, **k):
        bound.append(port)
        raise OSError('no socket in tests')

    monkeypatch.setattr(failover, 'make_server', refuse_to_bind)
    monkeypatch.setattr(gateway, 'make_server', refuse_to_bind)
    monkeypatch.setattr(failover, '_SERVING', None)
    monkeypatch.setattr(gateway, '_SERVING', None)
    return bound


def _argv(monkeypatch, *args):
    monkeypatch.setattr(sys, 'argv', ['archeus', *args])


def _exit_code():
    with pytest.raises(SystemExit) as exc:
        main_mod.run()
    return exc.value.code


def _profile(monkeypatch, prof):
    monkeypatch.setattr(config, 'active_provider', lambda s=None: prof)
    monkeypatch.setattr(config, 'provider_profile', lambda pid, s=None: prof)


def test_an_unknown_flag_alone_opens_the_tui(monkeypatch, startup):
    _argv(monkeypatch, '--foo')
    with pytest.raises(_Stop):
        main_mod.run()
    assert startup == [('tui',)]


def test_an_unknown_flag_does_not_hide_the_gui_flag(monkeypatch, startup):
    _argv(monkeypatch, '--foo', '--gui')
    main_mod.run()
    assert startup == [('gui',)]


def test_a_repeated_gui_flag_is_one_gui_start(monkeypatch, startup):
    _argv(monkeypatch, '--gui', '--gui')
    main_mod.run()
    assert startup == [('gui',)]


def test_bg_scan_without_a_project_path_falls_through_to_the_tui(monkeypatch, startup):
    calls = []
    monkeypatch.setattr(main_mod, '_bg_scan_cli', lambda *a: calls.append(a))
    _argv(monkeypatch, '--bg-scan')
    with pytest.raises(_Stop):
        main_mod.run()
    assert calls == []
    assert startup == [('tui',)]


def test_bg_scan_passes_empty_and_dash_led_values_verbatim(monkeypatch, startup):
    calls = []
    monkeypatch.setattr(main_mod, '_bg_scan_cli', lambda *a: calls.append(a))
    _argv(monkeypatch, '--bg-scan', '-x', '')
    main_mod.run()
    assert calls == [('-x', '')]
    assert startup == []


def test_an_empty_recall_query_reaches_retrieve_as_empty_text(monkeypatch, startup, capsys):
    calls = []
    monkeypatch.setattr(recall, 'retrieve',
                        lambda *a, **k: calls.append(a) or {'text': '', 'empty': True})
    _argv(monkeypatch, 'recall', '')
    main_mod.run()
    assert calls[0][2] == ''
    assert capsys.readouterr().out == '(no relevant project memory)\n'


def test_a_nul_in_the_recall_query_reaches_retrieve_unchanged(monkeypatch, startup):
    calls = []
    monkeypatch.setattr(recall, 'retrieve',
                        lambda *a, **k: calls.append(a) or {'text': 'x', 'empty': False})
    _argv(monkeypatch, 'recall', 'a\x00b')
    main_mod.run()
    assert calls[0][2] == 'a\x00b'
    assert startup == []


@pytest.mark.parametrize('port', ['-5', '70000', ' 8123 '])
def test_failover_serve_hands_the_port_text_to_the_bind_as_an_int(
        monkeypatch, startup, daemon, capsys, port):
    _profile(monkeypatch, {'id': 'p1', 'name': 'Prof'})
    _argv(monkeypatch, '--failover-serve', port)
    assert _exit_code() == 1
    assert daemon == [int(port)]
    assert 'cannot bind port %d' % int(port) in capsys.readouterr().out


def test_failover_serve_unknown_profile_refuses_and_escapes_the_name(
        monkeypatch, startup, daemon, capsys):
    _profile(monkeypatch, None)
    _argv(monkeypatch, '--failover-serve', '0', '\x1b[2J')
    assert _exit_code() == 1
    out = capsys.readouterr().out
    assert "no such provider profile '\\x1b[2J'" in out
    assert '\x1b' not in out
    assert daemon == []


def test_gateway_serve_refuses_a_non_numeric_port_before_binding(
        monkeypatch, startup, daemon, capsys):
    _profile(monkeypatch, {'id': 'p1', 'name': 'Prof', 'gateway_target_base_url': 'https://example.org/v1'})
    _argv(monkeypatch, '--gateway-serve', 'abc')
    assert _exit_code() == 1
    assert "port 'abc' is not a number" in capsys.readouterr().out
    assert daemon == []


def test_gateway_serve_empty_port_text_uses_the_profile_port(monkeypatch, startup, daemon):
    prof = {'id': 'p1', 'name': 'Prof', 'gateway_target_base_url': 'https://example.org/v1'}
    _profile(monkeypatch, prof)
    _argv(monkeypatch, '--gateway-serve', '')
    assert _exit_code() == 1
    assert daemon == [config.gateway_port_of(prof)]


def test_gateway_refusal_for_an_anthropic_target_never_prints_the_credentials(
        monkeypatch, startup, daemon, capsys):
    prof = {'id': 'p1', 'name': 'Prof',
            'gateway_target_base_url': 'https://user:S3CRET-token@api.anthropic.com/v1'}
    _profile(monkeypatch, prof)
    _argv(monkeypatch, '--gateway-serve', '8123')
    assert _exit_code() == 1
    out = capsys.readouterr().out
    assert 'refusing to target api.anthropic.com' in out
    assert 'S3CRET' not in out
    assert daemon == []


def test_failover_serve_refuses_a_non_numeric_port_with_exit_one(
        monkeypatch, startup, daemon, capsys):
    _profile(monkeypatch, {'id': 'p1', 'name': 'Prof'})
    _argv(monkeypatch, '--failover-serve', 'abc')
    assert _exit_code() == 1
    assert 'not a number' in capsys.readouterr().out
    assert daemon == []


def test_a_settings_file_with_a_bom_is_read_and_its_gui_choice_honoured(
        monkeypatch, startup, home):
    (home / 'archeus.json').write_bytes(b'\xef\xbb\xbf{"ui_mode": "gui"}')
    _argv(monkeypatch, )
    main_mod.run()
    assert startup == [('gui',)]


@pytest.mark.parametrize('body', [b'["gui"]', b'', b'{"ui_mode": "gui"'])
def test_a_settings_file_that_is_not_one_object_or_is_empty_falls_back_to_the_tui(
        monkeypatch, startup, home, body):
    (home / 'archeus.json').write_bytes(body)
    _argv(monkeypatch)
    with pytest.raises(_Stop):
        main_mod.run()
    assert startup == [('tui',)]


def test_a_choice_line_round_trips_non_ascii_and_drops_pipes():
    opts = dict(OPTS, name='caf\u00e9|\u00f1')
    line = main_mod.build_choice_line('C:/proj\u00e9', 'enc', 'new', opts)
    path, enc, choice, got = main_mod.parse_choice_line(line + '\r\n')
    assert (path, enc, choice) == ('C:/proj\u00e9', 'enc', 'new')
    assert got['name'] == 'caf\u00e9\u00f1'
    assert got['effort'] == 'high' and got['perm'] == ''


def test_launch_from_choice_reads_a_utf8_choice_file_and_removes_it(monkeypatch, home):
    line = main_mod.build_choice_line('P', 'E', 'new', dict(OPTS, name='\u00f1'))
    (home / 'choice.txt').write_bytes(line.encode('utf-8'))
    got = []
    monkeypatch.setattr('claude_sessions.gui_api.known_repo_dir', lambda raw: raw)
    monkeypatch.setattr(main_mod, '_direct_launch', lambda *a: got.append(a))
    main_mod.launch_from_choice()
    assert got[0][0] == 'P' and got[0][3]['name'] == '\u00f1'
    assert not (home / 'choice.txt').exists()


def test_launch_from_choice_refuses_a_path_outside_known_projects(monkeypatch, home, tmp_path, capsys):
    outside = tmp_path / 'outside'
    outside.mkdir()
    line = main_mod.build_choice_line(str(outside), 'E', 'new', dict(OPTS))
    (home / 'choice.txt').write_bytes(line.encode('utf-8'))
    got, shown = [], []
    monkeypatch.setattr('claude_sessions.gui_api.known_repo_dir', lambda raw: '')
    monkeypatch.setattr(main_mod, '_direct_launch', lambda *a: got.append(a))
    monkeypatch.setattr(main_mod, 'pause', lambda *a, **k: shown.append(a))
    main_mod.launch_from_choice()
    assert got == []
    assert not (home / 'choice.txt').exists()
    assert 'not a known project' in capsys.readouterr().out
    assert shown


def test_launch_from_choice_with_no_file_launches_nothing(monkeypatch, home):
    got = []
    monkeypatch.setattr(main_mod, '_direct_launch', lambda *a: got.append(a))
    main_mod.launch_from_choice()
    assert got == []


def test_icon_path_is_whatever_config_names(monkeypatch):
    monkeypatch.setattr(config, 'app_icon_path', lambda: 'X:/icon.ico')
    assert gui_qt._icon_path() == 'X:/icon.ico'
    monkeypatch.setattr(config, 'app_icon_path', lambda: '')
    assert gui_qt._icon_path() == ''


def test_page_background_with_no_saved_settings_is_the_default_palette(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    assert gui_qt._page_bg() == PALETTES['default']['bg'] == gui_qt._FALLBACK_BG


def test_a_world_sets_the_page_background_over_the_saved_theme(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {'world': 'anime', 'theme': 'default'})
    assert gui_qt._page_bg() == PALETTES[WORLDS['anime']['palette']]['bg']


def test_a_theme_name_is_stripped_before_the_palette_lookup(monkeypatch):
    key = next(k for k in PALETTES if k != 'default')
    monkeypatch.setattr(config, 'load_settings', lambda: {'theme': '  %s  ' % key})
    assert gui_qt._page_bg() == PALETTES[key]['bg']


@pytest.mark.parametrize('theme', ['no-such-palette', None, ''])
def test_an_unknown_or_missing_theme_is_the_default_palette(monkeypatch, theme):
    monkeypatch.setattr(config, 'load_settings', lambda: {'theme': theme})
    assert gui_qt._page_bg() == PALETTES['default']['bg']


@pytest.mark.parametrize('settings', [
    ['gui'],
    None,
    {'theme': 7},
    {'world': 5},
    {'theme': ['default']},
])
def test_wrong_typed_settings_fall_back_to_the_fallback_background(monkeypatch, settings):
    monkeypatch.setattr(config, 'load_settings', lambda: settings)
    assert gui_qt._page_bg() == gui_qt._FALLBACK_BG


def test_an_unreadable_settings_load_falls_back_without_raising(monkeypatch):
    def unreadable():
        raise OSError('denied')

    monkeypatch.setattr(config, 'load_settings', unreadable)
    assert gui_qt._page_bg() == gui_qt._FALLBACK_BG


def test_a_nul_in_the_theme_name_is_an_unknown_palette(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {'theme': 'default\x00'})
    assert gui_qt._page_bg() == PALETTES['default']['bg']
