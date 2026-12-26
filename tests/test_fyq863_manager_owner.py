from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.core.execution.manager import ExecutionManager


class _Node:
    def files(self, execution_id):
        return ({'process_seq': 1}, {'pid': 4242, 'create_time': 7.0, 'process_seq': 1}, False)

    def alive(self, handle):
        return True

    def isolation_record(self, execution_id):
        return None

    def disarmed(self):
        return False


@pytest.mark.xfail(strict=True, reason='OWNER: an adopted AWAITING_APPROVAL process that is parked '
                   'never reaches _awaiting, so a granted approval cannot resume it and no stop '
                   'reaches it (test_fyq717 pins the adopt). Recommendation: when _watch reports no '
                   'work, fall through to _awaiting in _step.')
def test_a_parked_adopted_halted_process_still_reaches_the_approval_answer():
    m = ExecutionManager.__new__(ExecutionManager)
    m._procs, m._noted, m._isolation_fault = {}, set(), None
    m.node = _Node()
    m.calls = []
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {'refused': False}
    m._adapter = lambda e, handle=None: 'the-adapter'
    m._reload = lambda e: e
    m._tombstone = lambda e: m.calls.append(('tombstone', {}))
    m._fresh = lambda *a: ExecutionManager._fresh(*a)
    e = SimpleNamespace(id=ids.new_id('execution'), state='AWAITING_APPROVAL', isolated=False,
                        process_seq=1, pid=4242, usage=None, stream_offset=0, stop_reason=None,
                        context=None)
    assert m._reconcile_one(e, False) is True
    m._watch = lambda e, mm, d: False
    m._awaiting = lambda *a: 'awaited'
    assert m._step(e, None, False) == 'awaited'
