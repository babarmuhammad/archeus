"""fyq695 (T-2512 #1): a failing fsync must not stop the emergency stop from engaging."""

import os

from archeus.infra.paths import stop_sentinel
from archeus.node.local import LocalNode


def test_engage_still_writes_the_sentinel_when_fsync_fails(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    os.makedirs(os.path.dirname(stop_sentinel()), exist_ok=True)

    def no_fsync(fd):
        raise OSError(28, 'No space left on device')

    monkeypatch.setattr(os, 'fsync', no_fsync)
    LocalNode.engage_estop()
    assert os.path.isfile(stop_sentinel())
    assert LocalNode.disarmed()
