"""fyq1279 (triage-qwen-r62-a T-2636 #1): an UNCONFIRMED PAUSING, STOPPING or HANDING_OFF
execution is ended through record_end, because the lifecycle refuses `lost` from those
states. The timer is dropped only once that end is recorded. Fake clock, fake node and
recording _do only: no process, no database."""

from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.execution import manager as M


class _Node:
    def alive(self, handle):
        return False

    def _registry(self, line):
        pass


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(M.time, 'monotonic', lambda: now[0])
    return now


def _mgr(refuse=False):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node, m.calls, m._procs, m._noted, m._unconfirmed_since = _Node(), [], {}, set(), {}

    def _do(command, **kw):
        if refuse and command is X.record_end:
            raise RuntimeError('record_end refused')
        m.calls.append((command.__name__, kw))
        return {'refused': False}
    m._do = _do
    m._tombstone = lambda e: m.calls.append(('tombstone', {}))
    return m


def _e(state):
    return SimpleNamespace(id='exe_%s' % state.lower(), state=state, isolated=False,
                           process_seq=1, pid=None, usage=None, stream_offset=0,
                           stop_reason=None, context=None, harness_id='fake')


@pytest.mark.parametrize('state', ['PAUSING', 'STOPPING', 'HANDING_OFF'])
def test_an_unconfirmed_ending_execution_is_ended_by_record_end_not_lost(clock, state):
    m, e = _mgr(), _e(state)
    assert m._unconfirmed(e) is False
    clock[0] += M.UNCONFIRMED_LOST_S
    assert m._unconfirmed(e) is True
    names = [name for name, _ in m.calls]
    assert 'lost' not in names
    assert names[-1] == 'record_end'
    assert m.calls[-1][1]['exit_code'] is None and m.calls[-1][1]['killed'] is True
    assert e.id not in m._unconfirmed_since


@pytest.mark.parametrize('state', ['PAUSING', 'STOPPING', 'HANDING_OFF'])
def test_the_unconfirmed_clock_is_kept_when_the_end_is_refused(clock, state):
    m, e = _mgr(refuse=True), _e(state)
    m._unconfirmed(e)
    clock[0] += M.UNCONFIRMED_LOST_S
    with pytest.raises(RuntimeError):
        m._unconfirmed(e)
    assert e.id in m._unconfirmed_since
