"""T-1501: the isolation helpers of archeus/core/execution/manager.py 1098-1214 that no
test names: `_isolated` (classification), `_registry_note`, `_reconcile_isolated` (restart
reconciliation by state), and `_release_isolation` (the end-path release).

The manager is built with `__new__` and only the attributes these helpers read. The node,
`_do` and `_tombstone` are recorders, so no process, run directory, subprocess or clock is
touched (`_registry_note` reads time.time for the note it writes to a fake registry).
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import ids
from archeus.core.execution.manager import ExecutionManager


class Node:
    def __init__(self, events, alive=False, registry_error=None, releaser=True):
        self.events = events
        self._alive = alive
        self.registry_error = registry_error
        self.lines = []
        self.release_error = None
        if releaser:
            self.end_isolation = self._end_isolation

    def _registry(self, line):
        if self.registry_error is not None:
            raise self.registry_error
        self.lines.append(line)

    def alive(self, handle):
        return self._alive

    def kill(self, adapter, handle, reason=None):
        self.events.append(('kill', reason))
        return 'killed'

    def _end_isolation(self, execution_id, reason=None):
        if self.release_error is not None:
            raise self.release_error
        self.events.append(('release', execution_id, reason))


def _mgr(node=None):
    events = []
    m = ExecutionManager.__new__(ExecutionManager)
    m._procs = {'exe_1': 'proc'}
    m._unconfirmed_since = {}
    m._noted = set()
    m._isolation_fault = None
    m.events = events
    m.node = node or Node(events)
    m.node.events = events
    m._do = lambda command, **kw: events.append(('do', command, kw))
    m._tombstone = lambda e: events.append(('tombstone', e.id))
    return m


def _e(state='RUNNING', isolated=None, process_seq=1, **extra):
    base = dict(id='exe_1', state=state, isolated=isolated, process_seq=process_seq,
                usage=None, stream_offset=0, stop_reason=None)
    base.update(extra)
    return SimpleNamespace(**base)


def _iso(state='ready', failure=None, reason=None):
    return SimpleNamespace(state=state, failure=failure, reason=reason)


def test_a_present_record_is_isolated_and_writes_no_note():
    # manager.py:1105-1106: iso not None returns True before the row is read
    m = _mgr()
    assert m._isolated(_e(isolated=None), _iso()) is True
    assert m._isolated(_e(isolated=True), _iso()) is True
    assert m.node.lines == [] and m._noted == set()


def test_a_missing_record_with_isolated_true_is_notes_once_then_silent():
    # manager.py:1107-1109: the row decided isolated and the record is gone; one note only
    m = _mgr()
    e = _e(isolated=True)
    assert m._isolated(e, None) is True
    assert m._isolated(e, None) is True
    assert [line['op'] for line in m.node.lines] == ['isolation_record_missing']


def test_an_unknown_decision_after_a_spawn_is_not_isolated_and_notes_it():
    # manager.py:1110-1112: isolated None with process_seq >= 1 is False plus a note;
    # process_seq 0 (never spawned) is False with no note
    m = _mgr()
    assert m._isolated(_e(isolated=None, process_seq=1), None) is False
    assert [line['op'] for line in m.node.lines] == ['isolation_decision_unknown']
    m2 = _mgr()
    assert m2._isolated(_e(isolated=None, process_seq=0), None) is False
    assert m2.node.lines == []


def test_a_failed_registry_note_is_logged_and_classification_still_returns(caplog):
    # manager.py:1124-1128: an OSError from node._registry is logged, not raised
    node = Node([], registry_error=OSError('disk full'))
    m = _mgr(node)
    m._registry_note('exe_1', 'isolation_record_missing')
    assert 'was not written' in caplog.text
    assert m._isolated(_e(isolated=True), None) is True


def test_a_failed_state_is_refused_as_spawn_after_a_kill_by_identity():
    # manager.py:1150-1156: a live handle is killed (reason 'orphaned') before the refuse;
    # the tombstone is written first; the reason carries iso.failure
    node = Node([], alive=True)
    m = _mgr(node)
    e = _e('STARTING')
    got = m._reconcile_isolated(e, 'adapter', _iso('failed', failure='no profile'), 'handle', False)
    assert got is True
    assert m.events[0] == ('kill', 'orphaned')
    assert m.events[1] == ('tombstone', 'exe_1')
    assert m.events[2] == ('do', X.refuse, {
        'execution_id': 'exe_1', 'stop_reason': 'spawn',
        'reason': 'isolation could not be established: no profile'})
    assert 'exe_1' not in m._procs


def test_a_failure_without_text_names_the_reason_or_unknown():
    # manager.py:1150-1155: the refuse text falls back to iso.reason, then to 'unknown'
    m = _mgr()
    assert m._reconcile_isolated(_e('RUNNING'), 'a', _iso('failed', reason='r'), None, False)
    assert m.events[-1][2]['reason'] == 'isolation could not be established: r'
    m2 = _mgr()
    assert m2._reconcile_isolated(_e('RUNNING'), 'a', _iso('running', failure='boom'), None, False)
    assert m2.events[-1][2]['reason'] == 'isolation could not be established: boom'


@pytest.mark.parametrize('state', ['PAUSED', 'AWAITING_APPROVAL'])
def test_a_paused_or_waiting_execution_is_left_to_the_pass(state):
    # manager.py:1157-1158: no process of ours; no refuse, record_end or lost; _procs popped
    m = _mgr()
    assert m._reconcile_isolated(_e(state), 'a', _iso(), None, False) is False
    assert m.events == []
    assert 'exe_1' not in m._procs


def test_a_pausing_execution_ends_as_a_core_halt_and_a_stop_as_killed():
    # manager.py:1159-1170: PAUSING -> record_end core_halt; STOPPING and HANDING_OFF -> killed
    m = _mgr()
    assert m._reconcile_isolated(_e('PAUSING', usage='u', stream_offset=7), 'a', _iso(), None, False)
    assert m.events[0] == ('tombstone', 'exe_1')
    (_, command, kw) = m.events[1]
    assert command is X.record_end and kw['core_halt'] is True and kw['isolated'] is True
    assert kw['usage'] == 'u' and kw['final_offset'] == 7 and kw['exit_code'] is None
    for state in ('STOPPING', 'HANDING_OFF'):
        m2 = _mgr()
        assert m2._reconcile_isolated(_e(state), 'a', _iso(), None, False) is True
        assert m2.events[0] == ('tombstone', 'exe_1')
        assert m2.events[1][1] is X.record_end and m2.events[1][2]['killed'] is True
        assert m2.events[1][2]['isolated'] is True


@pytest.mark.parametrize('disarmed,stop', [(True, 'disarmed'), (False, 'binding')])
def test_an_intent_with_no_handle_is_refused_by_the_disarm_state(disarmed, stop):
    # manager.py:1171-1174: stop_reason is 'disarmed' when disarmed, else 'binding'
    # a real execution id: with no marker on disk the refusal reads ExecPaths(e.id)
    m = _mgr()
    e = _e('INTENT', id=ids.new_id('execution'))
    assert m._reconcile_isolated(e, 'a', _iso(), None, disarmed) is True
    assert m.events == [('do', X.refuse, {
        'execution_id': e.id, 'reason': 'no process was started', 'stop_reason': stop})]


def test_any_other_state_is_lost_after_a_tombstone_with_the_restart_reason():
    # manager.py:1175-1178: RUNNING (and any state not above) -> tombstone, then X.lost
    m = _mgr()
    assert m._reconcile_isolated(_e('RUNNING'), 'a', _iso(), None, False) is True
    assert m.events[0] == ('tombstone', 'exe_1')
    assert m.events[1] == ('do', X.lost, {
        'execution_id': 'exe_1',
        'reason': 'Core restarted; the isolated process is gone and left no exit'})


def test_a_release_oserror_is_logged_and_another_error_propagates(caplog):
    # manager.py:1187-1193: OSError is logged and swallowed; a non-OSError propagates;
    # a node without end_isolation is a no-op
    node = Node([])
    node.release_error = OSError('record locked')
    m = _mgr(node)
    m._release_isolation(_e())
    assert 'isolation release did not complete' in caplog.text

    node2 = Node([])
    node2.release_error = ValueError('bad')
    with pytest.raises(ValueError):
        _mgr(node2)._release_isolation(_e())

    bare = SimpleNamespace(events=[], alive=lambda h: False)
    m3 = _mgr(bare)
    m3._release_isolation(_e())
    assert m3.events == []
