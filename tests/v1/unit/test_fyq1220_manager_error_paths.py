"""fyq1220: error paths of the execution manager. An unreadable stream must not answer a
pending hook request from a failed pre-read, must not stop the tick for other executions,
and must leave UNCONFIRMED with a log line. Fakes only: no process, file or native call."""

import time
from types import SimpleNamespace

from archeus.core.domain import ids
from archeus.core.execution import manager as M
from archeus.harnesses import base


class _Node:
    def __init__(self, *, pending=(), alive=True, kill_ok=True):
        self.pending, self.alive_flag, self.kill_ok = list(pending), alive, kill_ok
        self.responded, self.kills, self.identity_kills = [], [], []

    def pending_requests(self, execution_id):
        return self.pending

    def respond(self, execution_id, seq, request, decision, reason=''):
        self.responded.append((seq, decision))

    def command_context(self, *a):
        return None

    def git_remotes(self, *a):
        return {}

    def git_branch(self, *a):
        return None

    def precompacted(self, execution_id):
        return False

    def disarmed(self):
        return True

    def alive(self, handle):
        return self.alive_flag

    def kill(self, adapter, handle, reason):
        self.kills.append((handle, reason))
        return 'killed'

    def kill_identity(self, handle):
        self.identity_kills.append(handle)
        return self.kill_ok

    def files(self, execution_id):
        return (None, None, False)

    def _registry(self, line):
        pass


class _Unreadable:
    def inspect(self, handle, offset):
        raise OSError('stream gone')

    def status(self, handle):
        raise OSError('status gone')


class _Running:
    def status(self, handle):
        return SimpleNamespace(state='running', exit_code=None)


def _e(state='RUNNING'):
    return SimpleNamespace(id=ids.new_id('execution'), state=state, mission_id='mission-1',
                           harness_id='fake', process_seq=1, account_id=None, branch=None,
                           workdir=None, isolated=False, stream_offset=0, usage=None,
                           stop_reason=None)


def _proc(adapter, handle=None):
    return {'adapter': adapter, 'handle': handle, 'offset': 0, 'events': 0, 'lines': [],
            'usage': None, 'since': None, 'seq': 1, 'context': None, 'pressure': None,
            'served': None, 'reported': time.monotonic()}


def _mgr(node, registry_get=None):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node = node
    m.calls = []
    m.registry = SimpleNamespace(get=registry_get or (lambda hid: None))
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {
        'decision': 'allow', 'reason': '', 'refused': False, 'moved': False}
    m._tombstone = lambda e: None
    m._noted = set()
    m._procs = {}
    m._isolation_record = lambda eid: None
    m._isolated = lambda e, iso: False
    m._sweep_isolation = lambda live: None
    m.broker = None
    m.usage = None
    m.switches = {}
    m._clock = {'accounts': time.monotonic(), 'usage': 0.0, 'isolation': time.monotonic()}
    m._spend_caps = lambda missions: 0
    m._read = lambda: ([], {})
    return m


def test_an_unreadable_pre_read_answers_no_pending_request():
    node = _Node(pending=[(1, {'tool': 'Read', 'input': {}, 'cwd': None})])
    m = _mgr(node)
    e = _e()
    m._procs = {e.id: _proc(_Unreadable())}
    m._hooks(e, m._procs[e.id], False)
    assert node.responded == []


def test_an_unreadable_status_on_one_orphan_does_not_stop_the_tick_for_the_next():
    node = _Node()
    m = _mgr(node)
    broken, healthy = _e(state='ENDED'), _e(state='ENDED')
    m._procs = {broken.id: _proc(_Unreadable()), healthy.id: _proc(_Running(), handle='h')}
    m.tick()
    assert [reason for _h, reason in node.kills] == ['disarmed']
