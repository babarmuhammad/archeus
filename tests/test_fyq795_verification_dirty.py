from v1.unit.test_gaps_core_verification_worker import (  # noqa: F401
    REV, _Node, _result, _script, _tool_on_path, rig, stage)


def test_a_workspace_that_only_gained_tracked_changes_is_not_called_moved(rig):
    r = rig(workdir='ws', node=_Node(git_head=_script(REV), git_dirty=_script(True),
                                     branch_exists=_script(False),
                                     run_check=_script(_result())))
    assert r.worker.pass_once() == {'changed': True, 'did': 'verify_task'}
    check = r.one().checks[-1]
    assert check['name'] == 'workspace' and check['result'] == 'error'
    assert 'moved' not in check['detail']
