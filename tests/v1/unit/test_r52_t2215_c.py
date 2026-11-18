"""R52 probes for the T-2215 Qwen review, findings F6 and F7, over
archeus/core/verification/worker.py. The rig is the unit file's own `_Rig` (real
database, real rows, fake node); nothing here runs a process, git or Windows.

F5 and F8 are not probed: F5's unbounded re-walk is the pinned intent of
UNCOUNTED (test_gaps27_core_world_a.py:183, test_world.py:297) with only the
pacing open, and F8's pending()=plan() is the documented design
(world/worker.py module docstring). Both are reported, not tested.
"""

import os
import sys

import pytest

from archeus.core.application import verification as V
from archeus.core.domain import entities
from archeus.infra.db import rows
from .test_gaps_core_verification_worker import (
    AUTO, IMP, REV, _Confined, _Node, _Rig, _result, _script)


@pytest.fixture
def rig(tmp_path):
    made = []

    def make(**kw):
        assert not made, 'one rig per test: two share the one database'
        made.append(_Rig(tmp_path, **kw))
        return made[0]
    yield make
    for r in made:
        r.close()


@pytest.fixture
def stage():
    exe = os.path.realpath(sys.executable)
    return os.path.dirname(exe), os.path.basename(exe)


@pytest.fixture(autouse=True)
def _tool_on_path(tmp_path, monkeypatch):
    # the commands name a bare `tool`, which Core resolves on PATH or not at all
    os.makedirs(str(tmp_path / 'bin'))
    name = 'tool.exe' if os.name == 'nt' else 'tool'
    with open(str(tmp_path / 'bin' / name), 'w'):
        pass
    os.chmod(str(tmp_path / 'bin' / name), 0o755)
    monkeypatch.setenv('PATH', str(tmp_path / 'bin') + os.pathsep + os.environ.get('PATH', ''))
    monkeypatch.setenv('PATHEXT', os.environ.get('PATHEXT', '') + ';.EXE')


# F6: verification/worker.py:294-299 decodes every Execution row for each confined attempt.

@pytest.mark.xfail(strict=True, reason=(
    "F6 verification/worker.py:294-299: the K1 workdir read decodes every Execution row "
    "(rows.where with no filter), so the count grows with all executions ever created"))
def test_r52_k1_read_decodes_only_executions_that_carry_a_workdir(rig, monkeypatch, stage):
    monkeypatch.setattr(V, 'CONFINED_VERIFICATION_ENABLED', True)
    fake = _Confined()
    decoded, marks = [], {}
    real_decode = rows.decode

    def counting(cls, record):
        if cls is entities.Execution:
            decoded.append(1)
        return real_decode(cls, record)
    monkeypatch.setattr(rows, 'decode', counting)

    def at_the_run(*a, **k):
        marks['end'] = len(decoded)
        return fake(*a, **k)
    r = rig(isolated=True, process_seq=1, imported=IMP, timeout_s=7, workdir='ws-one',
            tests=(stage[1] + ' --check',), node=_Node(run_confined_check=at_the_run))
    r.worker.toolchain = lambda: [stage[0]]
    for n in range(20):
        r.erow(state='ENDED_ERROR', isolated=True, workdir=None, process_seq=3, attempt=10 + n)
    real_confined = r.worker._run_confined

    def marked(*a):
        marks['start'] = len(decoded)
        return real_confined(*a)
    r.worker._run_confined = marked
    assert r.worker.pass_once() == {'changed': True, 'did': 'verify_task'}
    assert fake.inputs[0]['workdirs'] == ['ws-one']
    assert marks['end'] - marks['start'] <= 1          # only the one row that has a workdir


# F7: verification/worker.py:493-500,532: the criteria of a mission with no integration
# branch, unguarded, run their commands in the user's project root.

@pytest.mark.xfail(strict=True, reason=(
    "F7 verification/worker.py:493-500,532: with integration_base None and no guard, the "
    "automatic criteria run with cwd = the user's project root and nothing is checked "
    "before or after; owner decision pending (guard it, or send to a person)"))
def test_r52_criteria_of_an_unintegrated_mission_never_run_in_the_users_root(rig, monkeypatch):
    ran_in = []

    def run_check(workdir, argv, **kw):
        ran_in.append(workdir)
        return _result()
    r = rig(mission_state='VERIFYING', success=(AUTO,), base=None, head=None,
            task_state='SUCCEEDED', node=_Node(git_head=_script(REV), run_check=run_check))
    assert r.worker.pass_once() == {'changed': True, 'did': 'verify_mission'}
    assert ran_in and r.root not in ran_in
