"""The restart helper: install the staged release offline, relaunch on both outcomes,
and give up on a running archeus after a bounded wait.

The runner, the pid probe, the clock and the spawner are faked: nothing here runs pip,
the network or a relaunch. The archeus home is a temp folder.
"""
import json
import os
import sys
from types import SimpleNamespace

import pytest

from claude_sessions import cli
from claude_sessions import config as config_mod
from claude_sessions import jsonstore
from claude_sessions import notify
from claude_sessions import proc
from claude_sessions import versions as v

LATEST = '1.7.0'


def _home(monkeypatch, tmp_path, mode='pip'):
    home = tmp_path / 'archeus-home'
    home.mkdir()
    monkeypatch.setattr(config_mod, 'config_dir', str(home))
    monkeypatch.setattr(v, 'self_install_mode', lambda: mode)
    monkeypatch.setattr(v, 'self_installed', lambda: '1.6.0')
    monkeypatch.setattr(v.proc, 'python_exe', lambda: 'PY')
    jsonstore.save(v._self_cache_path(), {'latest': LATEST, 'fetched': 0})
    return home


def _spawned(monkeypatch):
    seen = []
    monkeypatch.setattr(v.proc, 'spawn_detached',
                        lambda argv, **k: (seen.append(list(argv)) or (object(), '')))
    return seen


def _runner(monkeypatch, rc=0, stdout=''):
    calls = []

    def fake_run(argv, timeout=None):
        calls.append(list(argv))
        return SimpleNamespace(returncode=rc, stdout=stdout, stderr='')
    monkeypatch.setattr(proc, 'run', fake_run)
    return calls


def _starts(monkeypatch):
    started = []
    monkeypatch.setattr(proc, 'spawn_detached',
                        lambda cmd, **kw: started.append(cmd) or (None, ''))
    return started


# ── item 1: the restart installs from the staged folder, offline ──

def test_restart_installs_the_staged_folder_with_no_network_step(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path)
    staged = home / 'update-staging' / LATEST
    staged.mkdir(parents=True)
    (staged / 'archeus-1.7.0-py3-none-any.whl').write_text('wheel')
    seen = _spawned(monkeypatch)

    assert v.update_self(restart=True)[0]
    pip = seen[0][5:]                    # after: py -m claude_sessions --self-update <pid>
    assert pip == ['PY', '-m', 'pip', 'install', '--no-index', '--find-links',
                   str(staged), 'archeus==' + LATEST]
    assert 'download' not in seen[0]


def test_restart_with_nothing_staged_keeps_the_upgrade_argv(monkeypatch, tmp_path):
    _home(monkeypatch, tmp_path)
    seen = _spawned(monkeypatch)

    assert v.update_self(restart=True)[0]
    assert seen[0][5:] == ['PY', '-m', 'pip', 'install', '-U', 'archeus==' + LATEST]


def test_restart_under_pipx_keeps_the_upgrade_argv_even_with_a_folder(monkeypatch, tmp_path):
    home = _home(monkeypatch, tmp_path, mode='pipx')
    (home / 'update-staging' / LATEST).mkdir(parents=True)
    seen = _spawned(monkeypatch)

    assert v.update_self(restart=True)[0]
    assert seen[0][5:] == ['pipx', 'upgrade', 'archeus']


# ── item 2: relaunch on both outcomes, notify on success only, failure marker ──

def test_failed_install_still_relaunches_and_writes_the_failure_marker(monkeypatch, tmp_path):
    marker = tmp_path / 'archeus-update-failed.txt'
    monkeypatch.setattr(proc, 'pid_alive', lambda p: False)
    _runner(monkeypatch, rc=1, stdout='pip said no')
    started = _starts(monkeypatch)

    rc = proc.wait_and_run(0, ['pip', 'install'], after=[['notify']], always=[['archeus']],
                           failed_mark=str(marker), out=lambda m: None)
    assert rc == 1
    assert started == [['archeus']], 'a failed install must still bring archeus back, without the notice'
    assert marker.read_text(encoding='utf-8').startswith('update failed')


def test_successful_install_announces_then_relaunches_and_clears_the_marker(monkeypatch, tmp_path):
    marker = tmp_path / 'archeus-update-failed.txt'
    marker.write_text('update failed: earlier\n', encoding='utf-8')
    monkeypatch.setattr(proc, 'pid_alive', lambda p: False)
    _runner(monkeypatch, rc=0)
    started = _starts(monkeypatch)

    rc = proc.wait_and_run(0, ['pip', 'install'], after=[['notify']], always=[['archeus']],
                           failed_mark=str(marker), out=lambda m: None)
    assert rc == 0
    assert started == [['notify'], ['archeus']]
    assert not marker.exists()


# ── item 3: the restart wait gives up after the limit and installs nothing ──

def test_restart_wait_gives_up_after_the_limit_and_installs_nothing(monkeypatch, tmp_path):
    clock = [0.0]
    monkeypatch.setattr(proc.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(proc.time, 'sleep', lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(proc, 'pid_alive', lambda p: None)
    calls = _runner(monkeypatch, rc=0)
    started = _starts(monkeypatch)
    marker = tmp_path / 'archeus-update-failed.txt'
    said = []

    rc = proc.wait_and_run(1234, ['pip', 'install'], timeout=proc.RESTART_WAIT_LIMIT, poll=1,
                           out=said.append, unknown_is_alive=True, always=[['archeus']],
                           failed_mark=str(marker))
    assert rc == 1
    assert calls == [], 'the install ran over a live archeus'
    assert started == [], 'a second archeus would start beside the one still running'
    assert clock[0] >= proc.RESTART_WAIT_LIMIT
    assert said[-1].startswith('Gave up waiting for pid 1234')
    assert marker.exists()


def test_the_restart_limit_is_thirty_minutes():
    assert proc.RESTART_WAIT_LIMIT == 30 * 60


def test_the_restart_helper_passes_the_bounded_wait_and_the_relaunch(monkeypatch, tmp_path):
    seen = {}

    def fake_wait(pid, argv, **kw):
        seen.update(kw, pid=pid, argv=argv)
        return 0
    monkeypatch.setattr(proc, 'wait_and_run', fake_wait)
    monkeypatch.setattr(notify, 'enabled', lambda: False)
    relaunch = [sys.executable, '-m', 'claude_sessions', '--gui']
    monkeypatch.setenv('ARCHEUS_RELAUNCH', json.dumps(relaunch))
    monkeypatch.setenv('ARCHEUS_FREE', '[]')
    monkeypatch.setenv('ARCHEUS_UPDATE_FAILED', str(tmp_path / 'archeus-update-failed.txt'))
    monkeypatch.setenv('ARCHEUS_UPDATE_TO', LATEST)

    with pytest.raises(SystemExit):
        cli.self_update(['x', '--self-update', '1234', 'PY', '-m', 'pip'])
    assert seen['pid'] == '1234'
    assert seen['timeout'] == proc.RESTART_WAIT_LIMIT
    assert seen['unknown_is_alive'] is True
    assert seen['always'] == [relaunch]
    assert seen['failed_mark'] == str(tmp_path / 'archeus-update-failed.txt')
