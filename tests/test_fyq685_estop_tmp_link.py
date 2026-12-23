"""engage_estop never writes through a link planted at its temp name."""

import os

import pytest

from archeus.infra.paths import stop_sentinel
from archeus.node.local import LocalNode


def test_engage_does_not_write_through_a_link_at_its_temp_name(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    os.makedirs(os.path.dirname(stop_sentinel()), exist_ok=True)
    monkeypatch.setattr(os, 'urandom', lambda n: b'\x01' * n)
    victim = tmp_path / 'victim.txt'
    victim.write_text('keep', encoding='utf-8')
    try:
        os.symlink(str(victim), stop_sentinel() + '.01010101')
    except (OSError, NotImplementedError):
        pytest.skip('creating symlinks needs a privilege this host lacks')

    with pytest.raises(OSError):        # the temp is created exclusively: a taken name fails the engage
        LocalNode.engage_estop()

    assert victim.read_text(encoding='utf-8') == 'keep'


def test_engage_never_overwrites_an_existing_temp_name(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    os.makedirs(os.path.dirname(stop_sentinel()), exist_ok=True)
    monkeypatch.setattr(os, 'urandom', lambda n: b'' * n)
    name = stop_sentinel() + '.01010101'
    with open(name, 'w', encoding='utf-8') as f:
        f.write('keep')

    with pytest.raises(OSError):
        LocalNode.engage_estop()

    with open(name, encoding='utf-8') as f:
        assert f.read() == 'keep'
