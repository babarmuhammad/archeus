"""fyq695 (T-2512 #2): clear_estop must not raise when the moved-aside sentinel cannot be read."""

import builtins
import os

from archeus.infra.paths import stop_sentinel
from archeus.node.local import LocalNode


def test_clear_on_an_unreadable_sentinel_restores_it_and_keeps_the_stop(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    path = stop_sentinel()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('held-token')
    real_open = builtins.open

    def unreadable_aside(file, *a, **k):
        if str(file) != path and str(file).startswith(path):
            raise FileNotFoundError(2, 'No such file', str(file))
        return real_open(file, *a, **k)

    monkeypatch.setattr(builtins, 'open', unreadable_aside)
    LocalNode.clear_estop('expected-token')
    assert os.path.isfile(path)
