"""Hunt probes (r52, pv20-fyq64): path containment in archeus/infra/paths.py on Windows.

The legacy `.archeus` refusal in `archeus_home` compares path spellings, so a junction naming
the legacy directory passes. The worktree resolver checks only the leaf
directory it returns, so a junction in an intermediate folder redirects the worktree. Each
probe is a strict xfail: it must fail under --runxfail for the reason in its docstring.
"""

import os
import subprocess

import pytest

from archeus.infra import paths

WINDOWS_ONLY = pytest.mark.skipif(os.name != 'nt', reason='junctions and 8.3 names are Windows rules')
PROJECT = 'prj_' + '0' * 26
MISSION = 'msn_' + '0' * 26


def _junction(link, target):
    subprocess.run(['cmd', '/c', 'mklink', '/J', link, target], check=True, capture_output=True)


@WINDOWS_ONLY
@pytest.mark.xfail(strict=True, reason='archeus_home compares spellings: a junction that resolves '
                   'to the legacy .archeus directory is accepted as a V1 home')
def test_archeus_home_refuses_a_junction_that_resolves_to_the_legacy_dir(tmp_path):
    legacy = tmp_path / ('.arch' + 'eus')
    legacy.mkdir()
    link = tmp_path / 'front'
    _junction(str(link), str(legacy))
    with pytest.raises(ValueError):
        paths.archeus_home({'ARCHEUS_HOME': str(link / 'home')}, 'win32')


@WINDOWS_ONLY
@pytest.mark.parametrize('redirect', ['project', 'worktrees'])
@pytest.mark.xfail(strict=True, reason='_worktree checks only the leaf it returns: a junction '
                   'above it (the project folder or the worktrees folder) sends the worktree '
                   'outside ARCHEUS_HOME')
def test_worktree_resolver_refuses_a_junction_above_the_leaf(tmp_path, monkeypatch, redirect):
    home = tmp_path / 'home'
    outside = tmp_path / 'outside'
    (home / 'worktrees').mkdir(parents=True)
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    if redirect == 'project':
        (outside / PROJECT / MISSION / '_mission').mkdir(parents=True)
        _junction(str(home / 'worktrees' / PROJECT), str(outside / PROJECT))
    else:
        (outside / 'worktrees' / PROJECT / MISSION / '_mission').mkdir(parents=True)
        (home / 'worktrees').rmdir()
        _junction(str(home / 'worktrees'), str(outside / 'worktrees'))
    try:
        result = paths.mission_worktree_path(PROJECT, MISSION)
    except (ValueError, OSError):
        return
    assert os.path.realpath(result).startswith(os.path.realpath(home) + os.sep), result
