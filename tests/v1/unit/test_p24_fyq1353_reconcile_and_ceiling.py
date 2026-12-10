"""fyq1353 (P24): the execution manager's reconcile and ceiling pass. An alive pass does not arm
the Q91 clock; a bad isolation pid never builds a handle; an invalid isolation record stays
watched under the Q91 limit (Q122); one isolation read per pass; a stale usage reading never
stops work. Fake node, fake clock and fake usage feed only: no process, no native call."""

import contextlib
import time
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.core.execution import manager as M


class _Node:
    def __init__(self, files):
        self._files = files
        self.lines = []

    def files(self, execution_id):
        return self._files(execution_id)

    def alive(self, handle):
        return False

    def _registry(self, line):
        self.lines.append(line)


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(M.time, 'monotonic', lambda: now[0])
    return now


def _e(isolated=False, state='RUNNING'):
    return SimpleNamespace(id=ids.new_id('execution'), state=state, isolated=isolated,
                           process_seq=1, pid=None, usage=None, stream_offset=0,
                           stop_reason=None, context=None, harness_id='fake')


def _mgr(files, iso=None, adapter=lambda e, handle=None: M.UNCONFIRMED, isolation_reads=None):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node, m._procs, m._noted, m._unconfirmed_since = _Node(files), {}, set(), {}
    m.calls, m.adapter_calls = [], []
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {'refused': False}
    m._tombstone = lambda e: m.calls.append(('tombstone', {}))
    m._reload = lambda e: e

    def _isolation_record(execution_id):
        if isolation_reads is not None:
            isolation_reads.append(execution_id)
        return iso
    m._isolation_record = _isolation_record

    def _adapter(e, handle=None):
        m.adapter_calls.append(handle)
        return adapter(e, handle)
    m._adapter = _adapter
    m._reconcile_isolated = lambda e, adapter, iso, handle, disarmed: (
        m.calls.append(('isolated', handle)) or True)
    return m


def _names(m):
    return [name for name, _ in m.calls]


def _torn(execution_id):
    raise ValueError('torn')


def test_an_alive_pass_does_not_arm_the_unconfirmed_clock(clock):
    torn = [False]

    def files(execution_id):
        if torn[0]:
            raise ValueError('torn')
        return (None, {'pid': 4242, 'create_time': 7.0, 'process_seq': 1}, False)
    m = _mgr(files)
    e = _e()
    assert m._reconcile_one(e, False) is False       # confirmed alive by identity
    clock[0] += M.UNCONFIRMED_LOST_S + 1
    torn[0] = True
    assert m._reconcile_one(e, False) is False       # a new grace starts here, no end
    assert not {'lost', 'record_end'} & set(_names(m))


BAD_ISO = [
    SimpleNamespace(pid='4242', create_time=7.0),
    SimpleNamespace(pid=0, create_time=7.0),
    SimpleNamespace(pid=-1, create_time=7.0),
    SimpleNamespace(pid=True, create_time=7.0),
    SimpleNamespace(pid=4242, create_time='7'),
    SimpleNamespace(pid=4242, create_time=None),
]


@pytest.mark.parametrize('iso', BAD_ISO, ids=['str-pid', 'zero-pid', 'neg-pid', 'bool-pid',
                                              'str-create', 'no-create'])
def test_an_isolated_record_with_a_bad_pid_never_builds_a_handle(iso):
    m = _mgr(_torn, iso=iso, adapter=lambda e, handle=None: object())
    assert m._reconcile_one(_e(True), False) is True
    assert m.adapter_calls == [None] and _names(m) == ['isolated']


@pytest.mark.parametrize('files', [lambda eid: (None, None, False), _torn],
                         ids=['null-pid', 'torn-pid'])
def test_an_invalid_isolation_record_with_no_process_keeps_the_execution_watched(clock, files):
    iso = SimpleNamespace(state='invalid', pid=None, create_time=None, failure='',
                          reason='unreadable')
    m = _mgr(files, iso=iso, adapter=lambda e, handle=None: object())
    e = _e(True)
    assert m._reconcile_one(e, False) is False
    assert not {'lost', 'tombstone', 'isolated'} & set(_names(m))
    clock[0] += M.UNCONFIRMED_LOST_S + 1
    assert m._reconcile_one(e, False) is True        # the Q91 limit still applies
    assert _names(m) == ['tombstone', 'lost']


def test_an_unreadable_record_reads_the_isolation_record_once_per_pass(clock):
    reads = []
    m = _mgr(_torn, isolation_reads=reads)
    e = _e(False, state='PAUSING')
    assert m._reconcile_one(e, False) is False       # arms the clock
    reads.clear()
    clock[0] += M.UNCONFIRMED_LOST_S + 1
    assert m._reconcile_one(e, False) is True        # the Q91 end
    assert len(reads) == 1 and _names(m)[-1] == 'record_end'


ACCOUNT = SimpleNamespace(id='acc', harness_id='fake', home_ref=None)


def _ceiling(monkeypatch, reading):
    monkeypatch.setattr(M.rows, 'get', lambda r, kind, id_: SimpleNamespace(entity=ACCOUNT))
    monkeypatch.setattr(M.rows, 'where', lambda r, kind, **kw: [
        SimpleNamespace(entity=SimpleNamespace(allocation_pct=80))])
    stops = []
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.db = SimpleNamespace(read=contextlib.nullcontext)
    m._do = lambda command, **kw: None
    m.usage = SimpleNamespace(read=lambda a: reading)
    m._stop_account = lambda aid, reason, why: stops.append((aid, reason))
    m._ceilings([SimpleNamespace(account_id='acc', state='RUNNING')])
    return stops


def test_a_reading_with_an_expired_window_never_stops_work(monkeypatch):
    stale = {'windows': {'5h': 99.0}, 'observed_at': time.time() - 19000, 'source': 'feed'}
    assert _ceiling(monkeypatch, stale) == []


def test_a_fresh_reading_still_stops_work(monkeypatch):
    fresh = {'windows': {'5h': 99.0}, 'observed_at': time.time() - 60, 'source': 'feed'}
    assert _ceiling(monkeypatch, fresh) == [('acc', 'ceiling')]


def test_a_reading_with_a_malformed_observed_at_never_stops_work(monkeypatch):
    bad = {'windows': {'5h': 99.0}, 'observed_at': 'soon', 'source': 'feed'}
    assert _ceiling(monkeypatch, bad) == []


@pytest.mark.xfail(strict=True, reason='OWNER: a reading with no observed_at has no age to '
                   'check and still stops work (pinned by test_gaps27 and test_fyq418). '
                   'Recommendation: a reading without observed_at never stops work.')
def test_a_reading_without_observed_at_does_not_stop_work(monkeypatch):
    assert _ceiling(monkeypatch, {'windows': {'5h': 99.0}}) == []
