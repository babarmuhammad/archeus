import os
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq607_f6_')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = _HOME

import pytest  # noqa: E402

from archeus.core.domain import ids  # noqa: E402
from archeus.infra import paths  # noqa: E402


def test_a_denied_worktree_parent_still_gets_the_junction_check(tmp_path, monkeypatch):
    # os.path.lexists is False on any OSError, so a denied parent skipped the junction check
    home = tmp_path / 'home'
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    root = home / 'worktrees'
    root.mkdir(parents=True)
    project, mission = ids.new_id('project'), ids.new_id('mission')
    denied = os.path.abspath(os.path.join(str(root), project))

    real_lstat = os.lstat

    def lstat(p, *a, **k):
        if os.path.abspath(p) == denied:
            raise PermissionError(13, 'Access is denied', p)
        return real_lstat(p, *a, **k)

    checked = []
    real_plain_dir = paths._plain_dir

    def plain_dir(p):
        checked.append(os.path.abspath(p))
        return real_plain_dir(p)

    monkeypatch.setattr(os, 'lstat', lstat)
    monkeypatch.setattr(paths, '_plain_dir', plain_dir)
    with pytest.raises(PermissionError):
        paths.mission_worktree_path(project, mission)
    assert denied in checked
