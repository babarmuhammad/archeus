"""P24 F8/F9: the self-update installs the version the banner names, and renames only this install's console script."""
import json
import os
import sys

import pytest

from claude_sessions import jsonstore
from claude_sessions import proc
from claude_sessions import versions as v

PY = 'C:/Py/python.exe'


@pytest.fixture
def spawned(monkeypatch, tmp_path):
    monkeypatch.setattr(v._c, 'config_dir', str(tmp_path))
    monkeypatch.setattr(v, 'self_install_mode', lambda: 'pip')
    monkeypatch.setattr(proc, 'python_exe', lambda: PY)
    monkeypatch.setattr(v, 'console_scripts', lambda: [])
    monkeypatch.setattr(v, 'self_installed', lambda: '1.0.0')
    monkeypatch.delenv('ARCHEUS_UPDATE_TO', raising=False)
    calls = []

    def spawn(argv, **kw):
        calls.append((list(argv), kw['env']))
        return object(), ''

    monkeypatch.setattr(proc, 'spawn_detached', spawn)
    return calls


def _cache(monkeypatch, latest):
    monkeypatch.setattr(jsonstore, 'load', lambda path, default=None: {'latest': latest})


def test_the_pip_install_is_pinned_to_the_checked_latest(spawned, monkeypatch):
    _cache(monkeypatch, '9.9.9')
    assert v.update_self()[0]
    argv, env = spawned[-1]
    assert argv[5:] == [PY, '-m', 'pip', 'install', '-U', 'archeus==9.9.9']
    assert env['ARCHEUS_UPDATE_TO'] == '9.9.9'


@pytest.mark.parametrize('latest', ['1.0.0', '0.9.0'])
def test_a_latest_not_newer_than_the_install_is_never_pinned(spawned, monkeypatch, latest):
    _cache(monkeypatch, latest)
    assert v.update_self()[0]
    argv, env = spawned[-1]
    assert argv[5:] == [PY, '-m', 'pip', 'install', '-U', 'archeus']


@pytest.mark.parametrize('latest', ['', 'junk', '9.9.9 --index-url evil', '1.2'])
def test_an_unusable_latest_keeps_the_unpinned_install_and_announces_nothing(spawned, monkeypatch, latest):
    _cache(monkeypatch, latest)
    assert v.update_self()[0]
    argv, env = spawned[-1]
    assert argv[5:] == [PY, '-m', 'pip', 'install', '-U', 'archeus']
    assert env['ARCHEUS_UPDATE_TO'] == ''


@pytest.mark.skipif(os.name != 'nt', reason='the Scripts folder is the Windows layout')
def test_console_scripts_keeps_only_this_installs_scripts_folder(monkeypatch, tmp_path):
    prefix = tmp_path / 'Py'
    own = prefix / 'Scripts' / 'archeus.exe'
    other = tmp_path / 'pipx' / 'venvs' / 'archeus' / 'Scripts' / 'archeus.exe'
    for exe in (own, other):
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'x')
    monkeypatch.setattr(sys, 'executable', str(prefix / 'python.exe'))
    monkeypatch.setattr(sys, 'argv', ['x'])
    import shutil
    monkeypatch.setattr(shutil, 'which', lambda name: str(other))
    assert v.console_scripts() == [os.path.abspath(str(own))]
