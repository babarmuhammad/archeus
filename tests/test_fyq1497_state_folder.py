"""fyq1497: Q154a and Q154b. config._temp_dir makes the private state folder on POSIX.
Importing config never fails when that folder cannot be made (Q154a), and a folder we
own that is looser than 0o700 is tightened (Q154b). Only the exact state folder is touched."""

import os
import stat
import subprocess
import sys

import pytest

from claude_sessions import config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
posix_only = pytest.mark.skipif(os.name == 'nt', reason='POSIX folder mode bits; Windows has none')


def _home(monkeypatch, tmp_path):
    monkeypatch.setattr(config, '_USERPROFILE', str(tmp_path / 'home'))
    monkeypatch.delenv('XDG_STATE_HOME', raising=False)
    return tmp_path / 'home' / '.local' / 'state' / 'archeus'


def _refuse(*args, **kwargs):
    raise PermissionError(13, 'read-only file system')


def test_temp_dir_keeps_its_path_when_the_folder_cannot_be_made(tmp_path, monkeypatch):
    want = _home(monkeypatch, tmp_path)
    monkeypatch.setattr(os, 'makedirs', _refuse)
    assert config._temp_dir(os_name='posix') == str(want)


@posix_only
def test_importing_config_survives_an_unwritable_state_folder(tmp_path):
    code = (
        'import os\n'
        'def refuse(*a, **k):\n'
        '    raise PermissionError(13, "read-only file system")\n'
        'os.makedirs = refuse\n'
        'from claude_sessions import config\n'
        'print(config._TEMP)\n'
    )
    env = dict(os.environ, HOME=str(tmp_path), USERPROFILE=str(tmp_path),
               XDG_STATE_HOME=str(tmp_path / 'xdg'))
    out = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env,
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == str(tmp_path / 'xdg' / 'archeus')


@posix_only
def test_temp_dir_tightens_our_existing_state_folder(tmp_path, monkeypatch):
    want = _home(monkeypatch, tmp_path)
    want.mkdir(parents=True)
    os.chmod(want, 0o755)
    assert config._temp_dir(os_name='posix') == str(want)
    assert stat.S_IMODE(os.stat(want).st_mode) == 0o700


@posix_only
def test_temp_dir_leaves_the_parent_folder_alone(tmp_path, monkeypatch):
    xdg = tmp_path / 'xdg'
    xdg.mkdir()
    os.chmod(xdg, 0o755)
    monkeypatch.setattr(config, '_USERPROFILE', str(tmp_path / 'home'))
    monkeypatch.setenv('XDG_STATE_HOME', str(xdg))
    config._temp_dir(os_name='posix')
    assert stat.S_IMODE(os.stat(xdg).st_mode) == 0o755
    assert stat.S_IMODE(os.stat(xdg / 'archeus').st_mode) == 0o700


@posix_only
def test_temp_dir_leaves_a_linked_state_folder_alone(tmp_path, monkeypatch):
    want = _home(monkeypatch, tmp_path)
    want.parent.mkdir(parents=True)
    other = tmp_path / 'someone-elses'
    other.mkdir()
    os.chmod(other, 0o755)
    os.symlink(other, want)
    config._temp_dir(os_name='posix')
    assert stat.S_IMODE(os.stat(other).st_mode) == 0o755
