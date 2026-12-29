"""fyq1558 (T-2753 rows 11b, 12 and the relative-XDG note): config._temp_dir on POSIX.

A chmod failure is logged as a warning. A link on the way down from XDG_STATE_HOME
stops the chmod, and so does a folder another user owns. A relative XDG_STATE_HOME
is ignored (XDG says relative values are invalid). The Windows path is unchanged.

The POSIX rules are simulated with monkeypatch, so they run on Windows too."""

import logging
import os
import types

from claude_sessions import config


def _home(monkeypatch, tmp_path):
    monkeypatch.setattr(config, '_USERPROFILE', str(tmp_path / 'home'))
    monkeypatch.delenv('XDG_STATE_HOME', raising=False)
    return tmp_path / 'home' / '.local' / 'state' / 'archeus'


def _fake_stat(monkeypatch, target, uid):
    """os.stat that reports `uid` for `target` and the real stat for every other path."""
    real = os.stat
    want = os.path.abspath(str(target))

    def fake(path, *a, **k):
        st = real(path, *a, **k)
        if os.path.abspath(str(path)) != want:
            return st
        return types.SimpleNamespace(st_mode=st.st_mode, st_uid=uid)
    monkeypatch.setattr(os, 'stat', fake)


def test_failed_chmod_logs_a_warning(tmp_path, monkeypatch, caplog):
    want = _home(monkeypatch, tmp_path)
    want.mkdir(parents=True)
    monkeypatch.setattr(os, 'getuid', lambda: os.stat(want).st_uid, raising=False)

    def refuse(*a, **k):
        raise PermissionError(13, 'chmod refused')
    monkeypatch.setattr(os, 'chmod', refuse)

    with caplog.at_level(logging.WARNING):
        assert config._temp_dir(os_name='posix') == str(want)
    assert any('state folder' in r.getMessage() and r.levelno == logging.WARNING
               for r in caplog.records), caplog.text


def test_relative_xdg_state_home_is_ignored(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    monkeypatch.setattr(config, '_USERPROFILE', str(home))
    monkeypatch.setenv('XDG_STATE_HOME', 'rel/state')
    monkeypatch.chdir(tmp_path)
    got = config._temp_dir(os_name='posix')
    assert got == os.path.join(str(home), '.local', 'state', 'archeus')
    assert not (tmp_path / 'rel').exists()


def test_linked_ancestor_of_the_state_folder_is_not_chmodded(tmp_path, monkeypatch):
    base = tmp_path / 'xdg'
    d = base / 'archeus'
    d.mkdir(parents=True)
    monkeypatch.setenv('XDG_STATE_HOME', str(base))
    monkeypatch.setattr(config, '_USERPROFILE', str(tmp_path / 'home'))
    monkeypatch.setattr(os, 'getuid', lambda: os.stat(d).st_uid, raising=False)
    real_islink = os.path.islink
    monkeypatch.setattr(os.path, 'islink',
                        lambda p: os.path.abspath(str(p)) == os.path.abspath(str(base))
                        or real_islink(p))
    calls = []
    monkeypatch.setattr(os, 'chmod', lambda p, mode, *a, **k: calls.append(p))
    config._temp_dir(os_name='posix')
    assert calls == [], 'a link above the state folder must stop the chmod'


def test_folder_owned_by_another_user_is_not_chmodded(tmp_path, monkeypatch):
    want = _home(monkeypatch, tmp_path)
    want.mkdir(parents=True)
    monkeypatch.setattr(os, 'getuid', lambda: 1000, raising=False)
    _fake_stat(monkeypatch, want, uid=2000)
    calls = []
    monkeypatch.setattr(os, 'chmod', lambda p, mode, *a, **k: calls.append(p))
    config._temp_dir(os_name='posix')
    assert calls == [], 'a folder another user owns must not be chmodded'


def test_folder_owned_by_us_is_still_tightened(tmp_path, monkeypatch):
    want = _home(monkeypatch, tmp_path)
    want.mkdir(parents=True)
    monkeypatch.setattr(os, 'getuid', lambda: 1000, raising=False)
    _fake_stat(monkeypatch, want, uid=1000)
    calls = []
    monkeypatch.setattr(os, 'chmod', lambda p, mode, *a, **k: calls.append((p, mode)))
    config._temp_dir(os_name='posix')
    assert calls and calls[-1][1] == 0o700
