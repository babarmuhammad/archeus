"""fyq1375 (P24): the execution manager reads a whole backlog in one pass (collect and the
pre-answer read), the output window reports and returns what the capped read left, and an
INTENT execution with an invalid isolation record and no handle is judged as the owner set
(Q122). Real FakeHarness reads on temp streams; fake node and fake clock only."""

import os
import time
from types import SimpleNamespace

import pytest

from archeus.core.domain import entities, ids
from archeus.core.execution import manager as M
from archeus.core.execution import output
from archeus.harnesses import base
from archeus.harnesses.fake import FakeHarness
from archeus.infra.paths import ExecPaths


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))


def _write_stream(path, lines, pad=60):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for i in range(lines):
            f.write('{"type":"stderr","text":"%06d %s"}\n' % (i, 'x' * pad))
    return os.path.getsize(path)


class _Node:
    def __init__(self, pending=()):
        self.pending = list(pending)
        self.responses = []
        self.registry = []

    def pending_requests(self, execution_id):
        return self.pending

    def respond(self, execution_id, seq, req, decision, reason):
        self.responses.append((seq, decision))

    def ended(self, handle, exit_code, seq):
        pass

    def files(self, execution_id):
        return self._files(execution_id)

    def alive(self, handle):
        return False

    def _registry(self, line):
        self.registry.append(line)


class _Adapter(FakeHarness):
    def collect_result(self, handle):
        return SimpleNamespace(usage=None, usage_total=False, failure=None, halted=False,
                               exit_reason='exited')


class _Endless:
    calls = 0

    def inspect(self, handle, offset):
        self.calls += 1
        return base.Snapshot((), offset + base.READ_BUDGET)


class _Stingy:
    def inspect(self, handle, offset):
        return base.Snapshot((), offset + 1)


def _manager(node=None):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node, m._procs, m._noted, m._unconfirmed_since = (node or _Node()), {}, set(), {}
    m.calls = []
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {'refused': False}
    m._tombstone = lambda e: m.calls.append(('tombstone', {}))
    m._progress = lambda e, p: None
    m._release_isolation = lambda e: None
    return m


def _pstate(adapter, exec_dir):
    return {'adapter': adapter, 'handle': SimpleNamespace(exec_dir=exec_dir), 'offset': 0,
            'events': 0, 'lines': [], 'usage': {}, 'served': None, 'context': None,
            'pressure': None, 'window': 1, 'window_source': 'fake', 'reported': time.monotonic(),
            'seq': 1, 'since': None, 'flagged': False}


def _exe_state(state='RUNNING', **kw):
    return SimpleNamespace(id=ids.new_id('execution'), state=state, isolated=True,
                           process_seq=1, pid=None, usage=None, stream_offset=0, stop_reason=None,
                           context=None, harness_id='fake', account_id=None, **kw)


def test_collect_reads_a_backlog_past_one_budget_before_the_process_is_dropped(tmp_path):
    exec_dir = str(tmp_path / 'exec')
    lines = 13000                               # about 1 MiB, four budgets
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), lines)
    m = _manager()
    m._reload = lambda e: SimpleNamespace(id=e.id, state=sorted(M._ENDED)[0])
    p, e, passes = _pstate(_Adapter(), exec_dir), _exe_state(), 0
    m._procs[e.id] = p
    while e.id in m._procs:                     # one budget per pass, after a restart too
        m._collect(e, p, SimpleNamespace(exit_code=0))
        passes += 1
    assert passes > 1 and p['events'] == lines


def test_hooks_read_the_whole_backlog_before_answering_a_request(tmp_path, monkeypatch):
    # a request past its hold is answered behind the backlog (F4): the clock stands still here
    monkeypatch.setattr(M, 'time', SimpleNamespace(monotonic=lambda: 1000.0, time=time.time))
    exec_dir = str(tmp_path / 'exec')
    lines = 13000
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), lines)
    node = _Node(pending=[(1, None)])
    m = _manager(node)
    m._isolation_record = lambda execution_id: None
    m._isolated = lambda e, iso: False
    p = _pstate(_Adapter(), exec_dir)
    e = _exe_state()
    ticks = 1
    m._tail_budget(e, p)                    # the tick's own read, as _watch does first
    while not m._hooks(e, p, False):       # one budget per tick: no answer while a backlog remains
        assert node.responses == []
        ticks += 1
        m._tail_budget(e, p)
    assert ticks > 1 and p['events'] == lines and node.responses == [(1, 'halt')]


def test_collect_waits_for_the_next_tick_while_a_live_backlog_remains(tmp_path):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 13000)
    m = _manager()
    e = _exe_state()
    p = _pstate(_Adapter(), exec_dir)
    m._procs[e.id] = p
    m._collect(e, p, SimpleNamespace(exit_code=0))
    assert m._procs.get(e.id) is p and 0 < p['events'] < 13000


def test_one_small_batch_is_one_inspect_call(tmp_path):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 5)
    calls = []

    class _Spy(FakeHarness):
        def inspect(self, handle, offset):
            calls.append(offset)
            return FakeHarness.inspect(self, handle, offset)

    m = _manager()
    p = _pstate(_Spy(), exec_dir)
    m._tail_budget(_exe_state(), p)
    assert len(calls) == 1 and p['events'] == 5 and p['backlog'] is False


def test_a_read_that_never_ends_takes_one_budget_per_call(tmp_path):
    adapter = _Endless()
    m = _manager()
    p = _pstate(adapter, str(tmp_path / 'exec'))
    m._tail_budget(_exe_state(), p)
    assert adapter.calls == 1 and p['backlog'] is True


def _output_exe():
    return entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                              mission_id=ids.new_id('mission'), harness_id='fake',
                              pid=os.getpid(), create_time=1.0)


def test_output_returns_the_newest_window_past_one_budget_and_reports_it_whole():
    exe = _output_exe()
    stream = ExecPaths(exe.id).stream
    size = _write_stream(stream, 300, pad=4000)  # about 1.2 MiB, under the 4 MiB window
    got = output.read(exe, FakeHarness())
    texts = [e['text'].split()[0] for e in got['events']]
    assert len(texts) == 300 and texts[-1] == '000299'
    assert got['next_offset'] == size and got['truncated'] is False


def test_output_reports_truncated_when_the_read_leaves_bytes_behind():
    exe = _output_exe()
    size = _write_stream(ExecPaths(exe.id).stream, 300, pad=4000)
    got = output.read(exe, _Stingy())
    assert got['next_offset'] < size and got['truncated'] is True


def test_output_window_cut_is_reported_truncated(monkeypatch):
    exe = _output_exe()
    _write_stream(ExecPaths(exe.id).stream, 300, pad=4000)
    monkeypatch.setattr(output, 'MAX_BYTES', 64 << 10)
    got = output.read(exe, FakeHarness())
    assert got['truncated'] is True


def _reconcile_invalid_intent(clock_now=None):
    marker = {'process_seq': 1}
    node = _Node()
    node._files = lambda execution_id: (marker, None, False)
    m = _manager(node)
    iso = SimpleNamespace(state='invalid', pid=None, create_time=None, failure='',
                          reason='unreadable')
    m._isolation_record = lambda execution_id: iso
    m._adapter = lambda e, handle=None: object()
    return m, _exe_state('INTENT')


@pytest.mark.xfail(strict=True, reason='OWNER: an invalid isolation record with no process keeps '
                   'the Q91 limit (Q122, pinned by test_p24_fyq1353 and the INTENT pin below); '
                   'the spawn marker is a file in the execution directory, not authority (PV-20 '
                   '3.3). Recommendation: keep the Q91 limit; refuse uncharged only if the owner '
                   'trusts the spawn marker.')
def test_an_invalid_record_on_an_intent_with_no_process_is_refused_uncharged():
    m, e = _reconcile_invalid_intent()
    assert m._reconcile_one(e, False) is True
    assert [name for name, _ in m.calls] == ['refuse']


def test_an_invalid_record_on_an_intent_with_no_process_ends_lost_after_the_limit(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(M.time, 'monotonic', lambda: now[0])
    m, e = _reconcile_invalid_intent()
    assert m._reconcile_one(e, False) is False
    now[0] += M.UNCONFIRMED_LOST_S + 1
    assert m._reconcile_one(e, False) is True
    assert [name for name, _ in m.calls] == ['tombstone', 'lost']


def test_tail_full_reports_whether_more_is_waiting():
    # Codex delta32: a hook is not answered while a backlog is still unread
    class Fake:
        def __init__(self, step):
            self.step = step

        def _tail(self, e, p):
            p['offset'] = p.get('offset', 0) + self.step
            return True

    e = SimpleNamespace(id='x')
    full, short = {}, {}
    M.ExecutionManager._tail_budget(Fake(base.READ_BUDGET), e, full)
    M.ExecutionManager._tail_budget(Fake(1), e, short)
    assert full['backlog'] is True and short['backlog'] is False
