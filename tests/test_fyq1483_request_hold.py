"""fyq1483 (P24, Q140 part b): a pending tool request is answered within 2 s of becoming due even
while the stream still holds an unread backlog, and each tick still reads at most one budget.
Real temp streams through FakeHarness; fake node and fake clock only."""

import os
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.core.execution import manager as M
from archeus.harnesses import base
from archeus.harnesses.fake import FakeHarness


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(M.time, 'monotonic', lambda: now[0])
    return now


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

    def pending_requests(self, execution_id):
        return self.pending

    def respond(self, execution_id, seq, req, decision, reason):
        self.responses.append((seq, decision))


def _manager(node):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node, m._procs, m._noted, m._unconfirmed_since = node, {}, set(), {}
    m.policy = None
    m.calls = []
    m._do = lambda command, **kw: {'decision': 'allow', 'reason': ''}
    m._isolation_record = lambda execution_id: None
    m._isolated = lambda e, iso: False
    return m


def _pstate(exec_dir):
    return {'adapter': FakeHarness(), 'handle': SimpleNamespace(exec_dir=exec_dir), 'offset': 0,
            'events': 0, 'lines': [], 'usage': {}, 'served': None, 'context': None,
            'pressure': None, 'window': 1, 'window_source': 'fake', 'reported': M.time.monotonic(),
            'seq': 1, 'since': None, 'flagged': False}


def _exe_state(workdir):
    return SimpleNamespace(id=ids.new_id('execution'), state='RUNNING', isolated=True,
                           process_seq=1, pid=None, usage=None, stream_offset=0, stop_reason=None,
                           context=None, harness_id='fake', account_id=None, branch=None,
                           workdir=workdir)


REQ = {'tool': 'Read', 'input': {'file_path': 'notes.txt'}, 'cwd': None, 'nonce': 'n1'}


def test_a_request_behind_a_backlog_is_answered_within_two_seconds(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    size = _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 30000)   # about 3 MiB, 12 reads
    assert size > 2 * base.READ_BUDGET
    node = _Node(pending=[(1, REQ)])
    m = _manager(node)
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)
    due, tick = clock[0], 0.25
    answered_at = None
    for _ in range(40):
        m._tail_budget(e, p)                # the tick's own read, as _watch does first
        if m._hooks(e, p, False):
            answered_at = clock[0]
            break
        clock[0] += tick
    assert answered_at is not None, 'the request was never answered'
    assert answered_at - due <= 2.0 + tick, 'answered only after the backlog drained'
    assert node.responses == [(1, 'allow')]
    assert p['offset'] < size, 'the request must be answered while the backlog is still unread'


def test_no_backlog_answers_at_once(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 5)
    node = _Node(pending=[(1, REQ)])
    m = _manager(node)
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)
    m._tail_budget(e, p)
    assert m._hooks(e, p, False) is True and node.responses == [(1, 'allow')]


def test_a_backlog_is_held_before_two_seconds(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 30000)
    node = _Node(pending=[(1, REQ)])
    m = _manager(node)
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)
    m._tail_budget(e, p)
    assert m._hooks(e, p, False) is False and node.responses == []
    clock[0] += 1.5
    m._tail_budget(e, p)
    assert m._hooks(e, p, False) is False and node.responses == []


def test_one_tick_reads_at_most_one_budget_past_the_stored_offset(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 30000)
    m = _manager(_Node())
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)
    m._tail_budget(e, p)
    assert 0 < p['offset'] <= base.READ_BUDGET + 4096
