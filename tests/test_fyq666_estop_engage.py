"""fyq666 F5: engage_estop replaces a planted sentinel link and never writes through it, red first."""

import os

import pytest

from archeus.infra.paths import stop_sentinel
from archeus.node.local import LocalNode


def _link(target, name):
    try:
        os.symlink(str(target), name)
    except (OSError, NotImplementedError):
        pytest.skip('creating symlinks needs a privilege this host lacks')


def test_engage_replaces_a_dangling_sentinel_link(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    os.makedirs(os.path.dirname(stop_sentinel()), exist_ok=True)
    _link(tmp_path / 'missing' / 'elsewhere.txt', stop_sentinel())
    LocalNode.engage_estop()        # must not raise: the emergency stop cannot be refused by a stray link
    assert not os.path.islink(stop_sentinel())
    assert LocalNode.disarmed()


def test_engage_never_opens_the_sentinel_name_for_writing(tmp_path, monkeypatch):
    # host-independent form of the dangling-link case: the sentinel name fails to open for write
    from archeus.node import local
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    os.makedirs(os.path.dirname(stop_sentinel()), exist_ok=True)
    real_open = open
    name = stop_sentinel()

    def dangling_open(path, mode='r', *args, **kwargs):
        if os.path.abspath(str(path)) == os.path.abspath(name) and 'w' in mode:
            raise FileNotFoundError(path)           # what a link to a missing target does
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(local, 'open', dangling_open, raising=False)
    LocalNode.engage_estop()
    assert LocalNode.disarmed()


def test_engage_does_not_write_through_a_sentinel_link(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    os.makedirs(os.path.dirname(stop_sentinel()), exist_ok=True)
    victim = tmp_path / 'victim.txt'
    victim.write_text('keep', encoding='utf-8')
    _link(victim, stop_sentinel())
    LocalNode.engage_estop()
    assert victim.read_text(encoding='utf-8') == 'keep'
    assert LocalNode.disarmed()
