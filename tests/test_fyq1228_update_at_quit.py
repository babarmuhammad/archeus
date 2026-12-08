"""fyq1228 (design C4, C5): the TUI downloads a release, and it installs at quit.

Owner Q87: the TUI says the update is downloaded and installs when archeus quits.
Nothing here runs pip, the network or a real process: download_update, the spawner
and the pid probe are faked, and the archeus home is a temp folder.
"""
import json
import os
import time

import pytest

from harness import ENTER, ESC, Sandbox, run_flow

from claude_sessions import config as config_mod
from claude_sessions import jsonstore
from claude_sessions import versions as v

LATEST = '1.7.0'


def _setup(monkeypatch, tmp_path, mode='pip', staged=False, auto='notify'):
    sb = Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(v, 'self_installed', lambda: '1.6.0')
    monkeypatch.setattr(v, 'self_install_mode', lambda: mode)
    monkeypatch.setattr(v.proc, 'python_exe', lambda: 'PY')
    monkeypatch.setattr(v, '_staged_this_run', False, raising=False)
    monkeypatch.setattr(v, '_failure', None, raising=False)
    jsonstore.save(v._self_cache_path(), {'latest': LATEST, 'fetched': time.time()})
    s = config_mod.load_settings()
    s['auto_update'] = auto
    config_mod.save_settings(s)
    if staged:
        folder = v._staged_folder(LATEST)
        os.makedirs(folder)
        with open(os.path.join(folder, 'archeus-1.7.0-py3-none-any.whl'), 'w') as f:
            f.write('wheel')
    return sb


def _no_download(monkeypatch):
    def boom(*a, **k):
        raise AssertionError('a download ran where none may')
    monkeypatch.setattr(v, 'download_update', boom)


def _spawned(monkeypatch):
    seen = []
    monkeypatch.setattr(v.proc, 'spawn_detached',
                        lambda argv, **k: (seen.append(list(argv)) or (object(), '')))
    return seen


# ── C4: the TUI item downloads, never installs now (pip) ──

_SST = {'installed': '1.6.0', 'mode': 'pip', 'latest': LATEST,
        'update': True, 'current': False, 'error': '', 'fetched': 0}
_ST = {'installed': '2.1.239', 'mode': 'native', 'channel': 'latest',
       'latest': '2.1.239', 'stable': '2.1.231', 'behind': 0, 'current': True,
       'target': '', 'versions': ['2.1.239'], 'local': ['2.1.239'], 'error': '',
       'fetched': 0}


def _menu(monkeypatch, tmp_path, mode, download, self_upd):
    _setup(monkeypatch, tmp_path, mode=mode)
    monkeypatch.setattr(v, 'status', lambda refresh=False: dict(_ST))
    monkeypatch.setattr(v, 'self_status', lambda refresh=False: dict(_SST))
    monkeypatch.setattr(v, 'plugin_rows', lambda cfg_dir=None: [])
    monkeypatch.setattr(v, 'download_update', download)
    monkeypatch.setattr(v, 'update_self', self_upd)
    # the first selectable row is the archeus update when one exists
    return run_flow(monkeypatch, [*ENTER, *ESC], v.updates_menu)


def test_the_tui_item_downloads_under_pip_and_installs_nothing(monkeypatch, tmp_path):
    calls = []
    _r, cap, _ = _menu(monkeypatch, tmp_path, 'pip',
                       download=lambda: calls.append(1) or '/staged/1.7.0',
                       self_upd=lambda *a, **k: pytest.fail('menu installed now'))
    assert calls == [1]
    assert 'installs when archeus quits' in cap.text
    assert v._staged_this_run is True


def test_the_tui_item_under_pipx_keeps_installing_now(monkeypatch, tmp_path):
    seen = []
    _r, _cap, _ = _menu(monkeypatch, tmp_path, 'pipx',
                        download=lambda: pytest.fail('pipx menu downloaded'),
                        self_upd=lambda *a, **k: (seen.append(1) or (True, 'ok')))
    assert seen == [1]


def test_a_failed_download_in_the_tui_says_so_and_stages_nothing(monkeypatch, tmp_path):
    _r, cap, _ = _menu(monkeypatch, tmp_path, 'pip', download=lambda: None,
                       self_upd=lambda *a, **k: pytest.fail('menu installed now'))
    assert 'download failed' in cap.text
    assert v._staged_this_run is False


# ── C4: the banner says downloaded, and the failed-install note ──

def test_the_banner_says_a_staged_release_installs_at_quit_in_auto(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, staged=True, auto='auto')
    text = v.update_notice()
    assert 'downloaded' in text and 'installs when you quit' in text


def test_the_banner_in_notify_does_not_promise_a_quit_install(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, staged=True, auto='notify')
    text = v.update_notice()
    assert 'downloaded' in text and 'installs when you quit' not in text


def test_the_banner_after_a_tui_download_says_it_installs_at_quit(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, staged=True, auto='notify')
    monkeypatch.setattr(v, '_staged_this_run', True)
    assert 'installs when you quit' in v.update_notice()


def test_a_failed_install_is_named_once_and_its_marker_removed(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    marker = v._update_failed_path()
    with open(marker, 'w', encoding='utf-8') as f:
        f.write('the install failed (exit 1)\n')
    text = v.update_notice()
    assert 'last archeus update failed' in text
    assert v._update_log_path() in text
    assert not os.path.exists(marker)
    # read once at start: a marker written later in this run is not picked up
    with open(marker, 'w', encoding='utf-8') as f:
        f.write('again\n')
    assert os.path.exists(marker)
    v.update_notice()
    assert os.path.exists(marker), 'the banner read the marker again'


# ── C5: the quit path installs the staged release only ──

def test_quit_with_nothing_staged_does_nothing_and_never_downloads(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, auto='auto', staged=False)
    _no_download(monkeypatch)
    seen = _spawned(monkeypatch)
    assert v.update_on_quit() == (False, '')
    assert seen == []


def test_quit_in_auto_installs_the_staged_release_offline_after_our_pid(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, auto='auto', staged=True)
    _no_download(monkeypatch)
    seen = _spawned(monkeypatch)
    ok, _msg = v.update_on_quit()
    assert ok
    argv = seen[0]
    assert argv[4] == str(os.getpid())
    assert '--no-index' in argv and '--find-links' in argv
    assert argv[argv.index('--find-links') + 1] == v._staged_folder(LATEST)
    assert argv[-1] == 'archeus==' + LATEST


def test_quit_in_notify_installs_only_what_the_tui_staged_this_run(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, auto='notify', staged=True)
    _no_download(monkeypatch)
    seen = _spawned(monkeypatch)
    assert v.update_on_quit() == (False, '')
    assert seen == []
    monkeypatch.setattr(v, '_staged_this_run', True)
    assert v.update_on_quit()[0]
    assert len(seen) == 1


def test_quit_never_runs_the_tui_download_even_when_it_staged_nothing(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, auto='notify', staged=False)
    monkeypatch.setattr(v, '_staged_this_run', True)
    _no_download(monkeypatch)
    seen = _spawned(monkeypatch)
    assert v.update_on_quit() == (False, '')
    assert seen == []


def test_quit_in_auto_under_pipx_still_upgrades_with_nothing_staged(monkeypatch, tmp_path):
    """pipx downloads nothing ahead, so its auto upgrade at quit is kept as it was."""
    _setup(monkeypatch, tmp_path, mode='pipx', auto='auto', staged=False)
    _no_download(monkeypatch)
    seen = _spawned(monkeypatch)
    assert v.update_on_quit()[0]
    assert seen and 'pipx' in seen[0] and 'upgrade' in seen[0]
