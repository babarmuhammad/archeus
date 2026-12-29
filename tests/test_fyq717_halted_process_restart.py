"""fyq717: a non-isolated execution halted for approval (AWAITING_APPROVAL, after hook_asked)
or paused, whose process is still alive when Core restarts, is adopted by the boot pass
before anything can resume it (design p11 §15.3: a live process is watched, never spawned
over). Before the fix the state branch refused to adopt when the row still held the
original pid, the orphan sweep skipped the id as live, and the approval spawned a second
process that nothing supervised.
"""

from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.core.execution.manager import ExecutionManager


class Node:
    def __init__(self, files, alive):
        self._files = files
        self._alive = alive
        self.spawns = []

    def files(self, execution_id):
        return self._files

    def alive(self, handle):
        return self._alive

    def isolation_record(self, execution_id):
        return None

    def disarmed(self):
        return False

    def spawn(self, *args, **kw):
        self.spawns.append(args)
        raise AssertionError('a second process was spawned over a live one')


def _mgr(files, alive=True):
    m = ExecutionManager.__new__(ExecutionManager)
    m._procs = {}
    m._noted = set()
    m._unconfirmed_since = {}
    m._isolation_fault = None
    m.node = Node(files, alive)
    m.calls = []
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {'refused': False}
    m._adapter = lambda e, handle=None: 'the-adapter'
    m._reload = lambda e: e
    m._tombstone = lambda e: m.calls.append(('tombstone', {}))
    m._fresh = lambda *a: ExecutionManager._fresh(*a)
    return m


def _e(state, process_seq=1, pid=4242):
    return SimpleNamespace(id=ids.new_id('execution'), state=state, isolated=False,
                           process_seq=process_seq, pid=pid, usage=None, stream_offset=0,
                           stop_reason=None, context=None)


def test_the_original_live_process_is_adopted_and_never_resumed_over():
    e = _e('AWAITING_APPROVAL')
    m = _mgr(files=({'process_seq': 1}, {'pid': 4242, 'create_time': 7.0, 'process_seq': 1},
                    False))
    assert m._reconcile_one(e, False) is True
    assert e.id in m._procs, 'the live process is watched by this Core'
    assert [name for name, _ in m.calls] == ['adopted']
    m._watch = lambda e, mm, d: 'watched'
    m._awaiting = lambda *a: pytest.fail('the approval would resume over a live process')
    assert m._step(e, None, False) == 'watched'


def test_a_resume_spawned_before_the_restart_is_recorded_and_adopted():
    e = _e('AWAITING_APPROVAL', process_seq=2, pid=4242)
    m = _mgr(files=({'process_seq': 2}, {'pid': 5151, 'create_time': 9.0, 'process_seq': 2},
                    False))
    assert m._reconcile_one(e, False) is True
    assert e.id in m._procs
    assert [name for name, _ in m.calls] == ['record_process', 'adopted']
    assert m.calls[0][1]['pid'] == 5151
