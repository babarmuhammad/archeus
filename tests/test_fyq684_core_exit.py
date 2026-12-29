"""fyq684: a tombstone with no spawn marker is not taken as this process's exit."""
import json
import os
from types import SimpleNamespace

from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from archeus.core.domain import ids
from archeus.infra.paths import ExecPaths


def test_a_tombstone_without_a_spawn_marker_is_not_collected(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    e = SimpleNamespace(id=ids.new_id('execution'), process_seq=1)
    paths = ExecPaths(e.id)
    os.makedirs(paths.dir, exist_ok=True)
    with open(paths.ended, 'w', encoding='utf-8') as f:
        json.dump({'exit_code': 0, 'at': 1.0}, f)
    m = ExecutionManager.__new__(ExecutionManager)
    assert m._core_exit(e, object()) is False
