"""fyq1736 (Codex designr105): what a restart of Core finds is stopped and read by the same rules
as live work."""
from types import SimpleNamespace

import pytest

from archeus.harnesses import base
from .test_pins_core_execution_manager import _e, _mgr, _names

FILES = ({'process_seq': 1}, {'pid': 4242, 'create_time': 7.5, 'process_seq': 1}, False)


@pytest.mark.parametrize('state', ['RUNNING', 'STOPPING', 'AWAITING_APPROVAL', 'INTENT'])
def test_a_process_the_emergency_stop_could_not_kill_stays_watched(state):
    # Q122: confirmed alive and not killed is never recorded as gone
    m = _mgr(alive=True)
    m.node.answers['files'] = FILES
    e = _e(state=state, pid=4242)
    assert m._reconcile_one(e, True) is True
    assert len(m.node.kills) == 1 and e.id in m._procs
    assert 'lost' not in _names(m) and 'record_end' not in _names(m)


def test_a_halted_process_is_killed_on_every_pass_of_the_emergency_stop():
    m = _mgr()
    p = {'adapter': 'a', 'handle': 'h', 'since': None, 'flagged': False}
    e = _e(state='AWAITING_APPROVAL')
    m._control(e, None, p, True)
    m._control(e, None, p, True)
    assert m.node.kills == [('a', 'h')] * 2
    m._control(e, SimpleNamespace(state='EXECUTING'), p, False)
    assert len(m.node.kills) == 2


@pytest.mark.parametrize('mission, killed', [('CANCELLED', 1), ('FAILED', 1), ('COMPLETED', 1),
                                             ('EXECUTING', 0), ('PAUSED', 0)])
def test_a_halted_process_goes_when_its_mission_has_ended(mission, killed):
    m = _mgr()
    p = {'adapter': 'a', 'handle': 'h', 'since': None, 'flagged': False}
    m._control(_e(state='AWAITING_APPROVAL'), SimpleNamespace(state=mission), p, False)
    assert len(m.node.kills) == killed


def test_a_large_unread_stream_is_read_one_budget_per_pass_after_a_restart():
    m = _mgr(alive=False)
    reads, ended = [], []

    def inspect(handle, offset):
        reads.append(offset)
        return base.Snapshot((), offset + (base.READ_BUDGET if offset < 3 * base.READ_BUDGET else 0))
    adapter = SimpleNamespace(status=lambda h: base.ProcStatus('exited', 0), inspect=inspect,
                              collect_result=lambda h: ended.append(h) or (_ for _ in ()).throw(
                                  OSError('stop here')))
    e = _e(state='RUNNING', stream_offset=0)
    m._collect_gone(e, adapter, SimpleNamespace(pid=4242, create_time=7.5, exec_dir='x'))
    assert len(reads) == 1 and not ended and e.id in m._procs
