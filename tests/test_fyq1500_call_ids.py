"""fyq1500 (Q155 follow-up, Codex delta43): the hook request carries the tool-use id, so Core's
deny closes exactly the call it denies (the (tool, input) match stays for a request without
one); a tool id that is not a non-empty string is ignored instead of crashing the replay and
the live tail; a stream the tail cannot read holds the idle clock like an unreadable size.

Same style as fyq1493: a manager built with __new__ and a fake monotonic clock.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from archeus.harnesses import base, hook

IDLE = 1200.0
EXEC_ID = 'exe_0' + '0' * 25


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(manager_mod, 'time', SimpleNamespace(monotonic=c.monotonic))
    return c


class _Stream:
    """A tail source: each inspect() returns the next chunk of events."""

    def __init__(self, *chunks):
        self.chunks = list(chunks)

    def inspect(self, handle, offset=0):
        events, new = self.chunks.pop(0)
        return base.Snapshot(tuple(events), new)

    def status(self, handle):
        return base.ProcStatus('running')


class _Unreadable(_Stream):
    def inspect(self, handle, offset=0):
        raise OSError('stream locked by the writer')


def _rig(clock, size=100):
    m = ExecutionManager.__new__(ExecutionManager)
    m.node = SimpleNamespace(precompacted=lambda eid: False, git_branch=lambda wd: None,
                             git_remotes=lambda wd: {}, command_context=None,
                             respond=lambda eid, seq, req, decision, reason='': None,
                             pending_requests=lambda eid: [])
    m.start_timeout, m.lost_after, m.grace_s = 60.0, 90.0, 10.0
    m.calls, m.state_now, m.policy = [], 'RUNNING', None
    m._tail_budget = lambda e, p: False
    m._hooks = lambda e, p, d: False
    m._control = lambda e, mm, p, d: False
    m._progress = lambda e, p: None
    m._isolation_record = lambda eid: None
    m._isolated = lambda e, record: False
    m._reload = lambda e: SimpleNamespace(id=e.id, state=m.state_now)
    m._offset = lambda e: size
    m._do = lambda command, **kw: m.calls.append((command, kw))
    p = ExecutionManager._fresh(_Stream(), base.ProcessHandle('exe_1', 4242, 7.0, '.'),
                                1, 0, None)
    m._procs = {'exe_1': p}
    e = SimpleNamespace(id='exe_1', state='RUNNING', account_id=None, workdir='.',
                        branch=None)
    return m, e, p


def _stops(m):
    return [kw for command, kw in m.calls if command is X.stop]


def _read(path):
    return {'file_path': path}


def _tool(id_, path='a.txt'):
    return {'type': 'tool', 'name': 'Read', 'input': _read(path), 'id': id_}


# ── Core's deny names the call by its tool-use id ───────────────────────────

def test_a_deny_closes_the_call_named_by_its_tool_use_id(clock):
    m, e, p = _rig(clock)
    p['adapter'] = _Stream(([_tool('tu_1'), _tool('tu_2')], 10))   # same tool and input
    m._tail(e, p)
    assert p['tools_open'] == {'tu_1', 'tu_2'}
    req = {'tool': 'Read', 'input': _read('a.txt'), 'cwd': None, 'nonce': 'n1', 'seq': 1,
           'tool_use_id': 'tu_1'}
    m._close_denied(p, req)                         # Core denies the first call
    assert p['tools_open'] == {'tu_2'}


def test_a_deny_without_a_tool_use_id_closes_the_latest_matching_call(clock):
    m, e, p = _rig(clock)
    p['adapter'] = _Stream(([_tool('tu_1'), _tool('tu_2')], 10))
    m._tail(e, p)
    req = {'tool': 'Read', 'input': _read('a.txt'), 'cwd': None, 'nonce': 'n1', 'seq': 1}
    m._close_denied(p, req)                         # an older request: the (tool, input) match
    assert p['tools_open'] == {'tu_1'}


def test_the_hook_request_body_carries_the_tool_use_id(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    environ = {'ARCHEUS_HOME': str(home), 'ARCHEUS_EXECUTION_ID': EXEC_ID,
               'ARCHEUS_HOOK_TOKEN': 'x' * 8}
    sent = []

    def capture(box, body):
        sent.append(body)
        raise OSError('stop after the body is built')

    monkeypatch.setattr(hook, '_reserve', capture)
    hook.run({'hook_event_name': 'PreToolUse', 'tool_name': 'Read',
              'tool_input': _read('a.txt'), 'cwd': str(tmp_path), 'tool_use_id': 'tu_1'}, environ)
    assert sent and sent[0]['tool'] == 'Read'
    assert sent[0]['tool_use_id'] == 'tu_1'


# ── a tool id that is not a non-empty string does not crash the tail or the replay ──

def test_a_non_string_tool_id_does_not_stop_the_live_tail(clock):
    m, e, p = _rig(clock)
    p['adapter'] = _Stream(([_tool([]), _tool('tu_ok', 'b.txt'),
                             {'type': 'tool_result', 'tool_use_id': {}}, _tool('tu_3', 'c.txt')],
                            10))
    assert m._tail(e, p) is True
    assert p['offset'] == 10
    assert p['tools_open'] == {'tu_ok', 'tu_3'}


def test_a_non_string_tool_id_does_not_stop_the_replay(clock):
    m, e, p = _rig(clock)
    p['adapter'] = _Stream(([_tool([]), _tool('tu_2'),
                             {'type': 'tool_result', 'tool_use_id': {}}], 10))
    m._replaying(p, 10)
    m._replay_tools(p)
    assert p['tools_ready'] is True
    assert p['tools_open'] == {'tu_2'}


# ── a stream the tail cannot read holds the idle clock ──────────────────────

def test_a_stream_the_tail_cannot_read_halts_once_its_request_is_due(clock):
    # fyq1532 (Q265 option 1): the old pin held the clock forever; a due request now halts the run
    m, e, p = _rig(clock)
    p['adapter'] = _Unreadable()
    m._tail_budget = lambda e, p: ExecutionManager._tail_budget(m, e, p)
    m._hooks = lambda e, p, d: ExecutionManager._hooks(m, e, p, d)
    m.node.pending_requests = lambda eid: [
        (1, {'tool': 'Read', 'input': _read('a.txt'), 'cwd': None, 'nonce': 'n1', 'seq': 1})]
    m._watch(e, None, False)                        # baseline: the size is readable
    for _ in range(5):                              # 1500 s with the reads failing
        clock.t += 300
        m._watch(e, None, False)
    assert [kw['stop_reason'] for kw in _stops(m)] == ['stream_unreadable']
