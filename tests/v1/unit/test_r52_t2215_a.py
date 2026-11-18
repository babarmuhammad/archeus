"""Probes for the two verification findings of QWEN-REVIEW-T-2215 (F1, F2).

F1 reads archeus/core/verification/worker.py: pass_once lets an unknown git status
of a task workspace escape, and the verify loop turns that into Core exit 3.
F2 reads archeus/core/verification/evidence.py: commands() falls back to the
project's first repository when no repository sits at the root.

Both are strict xfails: each states the behaviour the review asks for, and each
is an owner decision (the current behaviour is pinned on purpose by existing
tests), so nothing here changes the source. In memory and under tmp_path only.
"""

import pytest

from archeus.core.domain import entities, ids
from archeus.core.verification import evidence
from archeus.infra.db import Database

from . import test_gaps_core_verification_worker as W
from .test_gaps5_core_verification_worker import _Node
from .test_gaps_core_verification_evidence import _place, _read, _repo_rows
from .test_gaps_core_verification_worker import REV, _script

rig = W.rig


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


@pytest.mark.xfail(
    strict=True,
    reason="owner decision: verification/worker.py:199-200 raises OSError out of "
           "pass_once, and runtime.py:20-22 and 32-34 say any other exception fails "
           "Core (exit 3); pinned by test_gaps5_core_verification_worker.py:59-70")
def test_one_unreadable_task_workspace_does_not_escape_the_pass(rig):
    node = _Node(git_head=_script(REV), git_dirty=_script(None),
                 branch_exists=_script(False),
                 git_snapshot=lambda *_a: pytest.fail('snapshotted an unknown status'),
                 run_check=lambda *_a, **_k: pytest.fail('a command ran after an unknown'))
    r = rig(workdir='ws', branch='task', node=node)
    r.worker.pass_once()


@pytest.mark.xfail(
    strict=True,
    reason="owner decision: evidence.py:36 falls back to the project's first repository "
           "when none sits at root, so another repository's commands decide the verdict; "
           "pinned by test_gaps_core_verification_evidence.py:190-194")
def test_a_root_with_no_repository_of_its_own_gets_no_commands(db, tmp_path):
    proj = ids.new_id('project')
    root = str(tmp_path / 'myapp')
    _place(db, entities.Project(id=proj, workspace_id=ids.GLOBAL_WORKSPACE,
                                name='myapp', root_paths=(root,)),
           *_repo_rows(proj, str(tmp_path / 'myapp' / 'svc-a'),
                       [('COMPLETED', ('npm test',), ())]),
           *_repo_rows(proj, str(tmp_path / 'myapp' / 'svc-b'),
                       [('COMPLETED', ('cargo test',), ())]),
           project=proj)
    assert _read(db, lambda c: evidence.commands(c, proj, root)) == ((), ())
