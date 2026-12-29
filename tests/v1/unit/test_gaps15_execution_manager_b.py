"""T-1502: boot's orphan adoption in archeus/core/execution/manager.py 947-1012
(`_adopt_orphans`, `_adopt_orphan`). Covered already by test_pins_core_execution_manager.py
(1454-1495: kill by identity, not-alive, one odd line, the returned boom) and by
test_settings_sources.py (the 'no row for it' and 'could not be killed' log lines); this
file pins what those leave open.

Everything is a fake at the seams: the node (unended, alive, kill_identity, ended), the
database read (nullcontext), rows.get, the registry, `_fresh`, ProcessHandle and ExecPaths.
No process, no run directory, no subprocess, no clock.
"""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from archeus.core.execution import manager as M
from archeus.harnesses.registry import PolicyStubError


class Node:
    def __init__(self, unended=None, alive=True, killed=True):
        self._unended = unended or []
        self._alive = alive
        self._killed = killed
        self.kills = []
        self.ended_calls = []

    def unended(self):
        return list(self._unended)

    def alive(self, handle):
        return self._alive

    def kill_identity(self, handle):
        self.kills.append(handle)
        return self._killed

    def ended(self, handle, exit_code, process_seq):
        self.ended_calls.append((handle, exit_code, process_seq))


class Handle:
    def __init__(self, xid, pid, create_time, directory):
        self.xid = xid
        self.pid = int(pid)
        self.create_time = float(create_time)
        self.dir = directory


def _line(xid='exe_x', **over):
    d = {'execution_id': xid, 'pid': 4242, 'create_time': 7.5, 'process_seq': 1}
    d.update(over)
    return d


def _mgr(node, adapter='the-adapter', registry_error=None):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node = node
    m._procs = {}
    m.db = SimpleNamespace(read=nullcontext)
    m.adopted = []

    def get(harness_id):
        if registry_error is not None:
            raise registry_error
        return adapter
    m.registry = SimpleNamespace(get=get)

    def fresh(adapter_, handle, seq, offset, usage):
        m.adopted.append((adapter_, handle.pid, seq, offset, usage))
        return {'fresh': 'entry'}
    m._fresh = fresh
    return m


@pytest.fixture
def rig(monkeypatch):
    monkeypatch.setattr(M.base, 'ProcessHandle', Handle)
    monkeypatch.setattr(M, 'ExecPaths', lambda xid: SimpleNamespace(dir='dir-' + xid))
    row = SimpleNamespace(entity=SimpleNamespace(harness_id='fake', stream_offset=11, usage='u'))
    state = {'row': row}

    def get(r, kind, xid):
        return state['row']
    monkeypatch.setattr(M.rows, 'get', get)
    return state


def test_a_node_without_unended_returns_none_and_touches_nothing(rig):
    # manager.py:957-959: no unended attribute -> None, nothing read or adopted
    m = _mgr(SimpleNamespace(alive=lambda h: True))
    assert m._adopt_orphans([]) is None
    assert m._procs == {} and m.adopted == []


def test_a_line_already_live_or_held_is_skipped_and_never_adopted(rig):
    # manager.py:963-964: an id in `live` or already in _procs is skipped; _adopt_orphan not called
    node = Node(unended=[_line('exe_live'), _line('exe_held')])
    m = _mgr(node)
    calls = []
    m._adopt_orphan = lambda line: calls.append(line['execution_id'])
    m._procs['exe_held'] = 'entry'
    live = [SimpleNamespace(id='exe_live')]
    assert m._adopt_orphans(live) is None
    assert calls == [] and node.kills == []


def test_a_failing_line_does_not_stop_the_next_and_the_first_error_is_returned(rig):
    # manager.py:965-970: each line is taken on its own; the first failure is the one returned
    first, second = OSError('first'), ValueError('second')
    node = Node(unended=[_line('exe_a'), _line('exe_b'), _line('exe_c')])
    m = _mgr(node)
    seen = []

    def adopt(line):
        seen.append(line['execution_id'])
        if line['execution_id'] == 'exe_a':
            raise first
        if line['execution_id'] == 'exe_b':
            raise second
        return False
    m._adopt_orphan = adopt
    assert m._adopt_orphans([]) is first
    assert seen == ['exe_a', 'exe_b', 'exe_c']


def test_a_line_without_pid_or_create_time_or_with_a_bad_value_is_logged_and_skipped(rig, caplog):
    # manager.py:981-987: KeyError (missing field) and ValueError (bad value) both log a
    # warning and return False; the registry line is not killed
    node = Node(unended=[{'execution_id': 'exe_nokey', 'process_seq': 1},
                         _line('exe_bad', pid='not-a-pid')])
    m = _mgr(node)
    assert m._adopt_orphans([]) is None
    assert node.kills == [] and node.ended_calls == []
    assert caplog.text.count('cannot be read') == 2
    assert m._procs == {}


@pytest.mark.parametrize('error', [KeyError('harness'), PolicyStubError('no harness')])
def test_an_unknown_harness_is_killed_by_identity_with_a_no_harness_note(rig, caplog, error):
    # manager.py:993-1008: a registry that does not know the row's harness takes the
    # kill-by-identity branch, and the log names the harness
    rig['row'] = SimpleNamespace(entity=SimpleNamespace(harness_id='ghost', stream_offset=0,
                                                        usage=None))
    node = Node(unended=[_line('exe_k')])
    m = _mgr(node, registry_error=error)
    assert m._adopt_orphans([]) is None
    assert len(node.kills) == 1 and node.kills[0].pid == 4242
    assert "no harness 'ghost'" in caplog.text
    assert m._procs == {}


def test_a_known_harness_is_adopted_with_the_stored_offset_and_usage(rig):
    # manager.py:1009-1011: a known adapter makes _procs[xid] via _fresh with the row's
    # stream_offset and usage, and the line is kept (the return is True inside the loop)
    node = Node(unended=[_line('exe_ok', process_seq=3)])
    m = _mgr(node)
    assert m._adopt_orphan(_line('exe_ok', process_seq=3)) is True
    assert m._procs['exe_ok']['fresh'] == 'entry'
    assert m.adopted == [('the-adapter', 4242, 3, 11, 'u')]
    assert node.kills == [] and node.ended_calls == []


@pytest.mark.parametrize('killed,text', [
    (True, 'killed by its recorded identity'),
    (False, 'it could not be killed'),
])
def test_the_warning_names_the_kill_outcome_and_only_a_kill_writes_an_end(rig, caplog, killed, text):
    # manager.py:1000-1007: the warning reports the kill result; the end line is written
    # only when kill_identity returned True
    rig['row'] = None
    node = Node(unended=[_line('exe_w')], killed=killed)
    m = _mgr(node)
    assert m._adopt_orphans([]) is None
    assert text in caplog.text
    assert ('killed by its recorded identity' in caplog.text) is killed
    assert len(node.ended_calls) == (1 if killed else 0)
    if killed:
        assert node.ended_calls[0][1] is None and node.ended_calls[0][2] == 1
