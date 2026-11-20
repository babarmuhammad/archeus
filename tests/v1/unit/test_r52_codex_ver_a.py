"""R52 probes for the Codex finding on archeus/core/verification/worker.py:536-539
(integrated mission checks trust HEAD alone). The rig is the unit file's own `_Rig`
(real database, real rows, fake node); nothing here runs a process, git or Windows.
"""

import os

import pytest

from .test_gaps_core_verification_worker import AUTO, BASE, REV, _Node, _Rig, _result, _script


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


def _tree_dirtied_by_the_command(state):
    """A test command that edits a tracked file, exits 0 and commits nothing: HEAD
    stays where it was, the tree does not."""
    def run_check(ws, argv, **kw):
        state['dirty'] = True
        return _result()

    def git_dirty(ws, **kw):
        state.setdefault('asked', []).append(kw)
        return state['dirty']
    return run_check, git_dirty


@pytest.mark.xfail(strict=True, reason=(
    "fyq172 worker.py:536-539: an integrated mission's criterion passes though its command "
    "left tracked changes; only HEAD is read after the run, so the PASSED row is recorded"))
def test_r52_fyq172_mission_command_that_dirties_the_tree_is_no_pass(rig):
    state = {'dirty': False}
    run_check, git_dirty = _tree_dirtied_by_the_command(state)
    r = rig(mission_state='VERIFYING', base=BASE, head=REV, success=(AUTO,),
            task_state='SUCCEEDED',
            node=_Node(git_head=_script(REV), git_dirty=git_dirty, run_check=run_check))
    assert r.worker.pass_once() == {'changed': True, 'did': 'verify_mission'}
    (v,) = r.rows('mission')
    assert v.state == 'ERROR', 'a tracked change after the command is no pass: %r' % v.state
    assert [c['name'] for c in v.checks if c['result'] == 'error'] == ['workspace']
    assert {'tracked_only': True} in state['asked']


@pytest.mark.xfail(strict=True, reason=(
    "fyq172 worker.py:406-413: the retry of an integrated mission criterion repeats the "
    "HEAD-only read, so a command that dirties the tree again passes"))
def test_r52_fyq172_mission_retry_that_dirties_the_tree_is_no_pass(rig):
    state = {'dirty': False}
    run_check, git_dirty = _tree_dirtied_by_the_command(state)
    r = rig(mission_state='VERIFYING', base=BASE, head=REV, success=(AUTO,),
            task_state='SUCCEEDED',
            node=_Node(git_head=_script(REV), git_dirty=git_dirty, run_check=run_check))
    vid = r.vrow(subject='mission', criterion=0, state='ERROR', errors=1,
                 holds_mission=False, revision=REV, workspace='wt')
    assert r.worker.pass_once() == {'changed': True, 'did': 'verify_mission'}
    v = r.verification(vid)
    assert v.state == 'ERROR', 'the retry of a dirtied tree is no pass: %r' % v.state
    assert [c['name'] for c in v.checks if c['result'] == 'error'] == ['workspace']
