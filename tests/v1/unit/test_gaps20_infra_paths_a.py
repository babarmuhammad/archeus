"""T-1655: exec_paths (archeus/infra/paths.py) refuses every malformed execution id before
any path is built, and the per-execution child names it returns stay the contract names.
The run directory is faked; the rest is pure."""

import os

import pytest

from archeus.core.domain import ids
from archeus.infra import paths

WELL_FORMED = ids.new_id('execution')
MALFORMED = [
    '',
    '..',
    'a/b',
    'a\\b',
    os.path.join('..', WELL_FORMED),
    WELL_FORMED + 'x' * 5000,
    ids.new_id('mission'),
]


@pytest.mark.parametrize('bad', MALFORMED)
def test_exec_paths_refuses_malformed_ids(bad, monkeypatch):
    assert not ids.is_id(bad, 'execution')
    reached = []
    monkeypatch.setattr(paths, 'run_dir', lambda: reached.append('run') or 'unused')
    with pytest.raises(ValueError, match='not an execution id'):
        paths.exec_paths(bad)
    assert reached == []


def test_exec_paths_accepts_a_well_formed_id(archeus_home):
    assert ids.is_id(WELL_FORMED, 'execution')
    assert paths.exec_paths(WELL_FORMED).execution_id == WELL_FORMED


def test_exec_paths_child_names_match_contract(archeus_home):
    p = paths.exec_paths(ids.new_id('execution'))
    state = os.path.join(p.dir, paths.PRIVATE_DIR, 'state')
    assert p.config == os.path.join(state, 'config')
    assert p.tmp == os.path.join(state, 'tmp')
    assert p.home == os.path.join(state, 'home')
    assert p.mcp == os.path.join(p.res, paths.MCP_CONFIG)
    assert os.path.basename(p.mcp) == 'mcp.json'
