import pytest

from archeus.node.local import LocalNode
from v1.integration.test_long_paths import _git, _plain_repo, git_env  # noqa: F401

# planner.resolve numbers tasks t1..tN per plan version and propose_plan writes new Task rows,
# so a replacement's t1 maps to the failed t1's worktree (manager.py:557-558). add_worktree
# returns an existing directory before the base check. OWNER: the fix needs a workspace key
# that is Task.id, not the plan-local key, which changes the branch name pinned by
# test_pins_core_execution_manager.py and documented in p13 §6; test_gaps25_node_local_a.py:287
# pins the existing-directory return too.
OWNER = ('OWNER: replacement task reusing a plan-local key gets the failed worktree; '
         'fix needs a Task.id-keyed workspace (branch name contract, p13 §6)')


@pytest.mark.xfail(strict=True, reason=OWNER)
def test_a_replacement_task_with_a_reused_key_starts_from_the_mission_branch(git_env, tmp_path):
    repo = _plain_repo(tmp_path)
    failed = str(tmp_path / 'failed-t1')
    LocalNode.add_worktree(repo, failed, 'archeus/m.t1', base='main')
    _git(failed, 'commit', '-q', '--allow-empty', '-m', 'failed attempt')

    _git(repo, 'branch', 'archeus/m', 'main')
    mission = str(tmp_path / 'mission')
    _git(repo, 'worktree', 'add', '-q', mission, 'archeus/m')
    _git(mission, 'commit', '-q', '--allow-empty', '-m', 'merged dependency')
    merged = _git(mission, 'rev-parse', 'HEAD')

    got = LocalNode.add_worktree(repo, failed, 'archeus/m.t1', base='archeus/m')

    assert _git(got, 'rev-parse', 'HEAD') == merged
