"""fyq1659: three Qwen implementation rows (T-3501, T-3503, T-3514), checked against the source.

T-3501: a dirty tree was recorded as "the workspace moved" (worker.py, `if moved or dirty`).
T-3503: ExecLoop's crash-while-stopping arm logged nothing (runtime.py).
T-3514: `_replaying` kept the previous pass's tools_open, open_calls, size and advanced.
"""

import logging
import time
from types import SimpleNamespace

import pytest

from archeus.core import runtime
from archeus.core.execution.manager import ExecutionManager as EM
from archeus.core.verification.worker import VerifyWorker
from archeus.infra.db import Database

REV = 'b' * 40
REV2 = 'c' * 40


def _node(head=lambda ws: REV, dirty=lambda ws, tracked_only=False: False):
    return SimpleNamespace(git_head=head, git_dirty=dirty)


def _workspace_checks(node):
    recorded = []
    me = SimpleNamespace(node=node, timeout_s=1, missions=None,
                         _do=lambda fn, **kw: recorded.append(kw['checks']),
                         _with_base=lambda *a: a[6], _judging=lambda *a: None)
    task = SimpleNamespace(kind='scratch', plan_id='p')
    VerifyWorker._run_and_record(me, 'vid', None, task, 'root', 'ws', REV, None, [], 'v1')
    return [c for c in recorded[0] if c['name'] == 'workspace']


def test_t3501_a_dirty_tree_with_unchanged_head_is_not_a_move():
    [c] = _workspace_checks(_node(dirty=lambda ws, tracked_only=False: True))
    assert c['kind'] == 'git' and c['result'] == 'error'
    assert 'moved' not in c['detail'], c['detail']
    assert 'dirty' in c['detail'], c['detail']


def test_t3501_a_dirty_tree_with_refused_head_is_dirty_not_moved():
    [c] = _workspace_checks(_node(head=lambda ws: None,
                                  dirty=lambda ws, tracked_only=False: True))
    assert 'moved' not in c['detail'], c['detail']
    assert 'dirty' in c['detail'], c['detail']


def test_t3501_a_genuine_move_still_shows_both_revisions_short():
    [c] = _workspace_checks(_node(head=lambda ws: REV2))
    assert c['detail'] == 'the workspace moved during verification (%s -> %s)' % (
        REV[:12], REV2[:12])


def test_t3501_a_clean_workspace_records_no_check():
    assert _workspace_checks(_node()) == []


class _FakeManager:
    booted = True

    def __init__(self, on_tick):
        self._procs, self.ticks, self._on_tick = {}, 0, on_tick

    def tick(self):
        self.ticks += 1
        self._on_tick()
        raise RuntimeError('boom')


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    d = Database.open()
    yield d
    d.close()


def test_t3503_exec_loop_logs_a_crash_that_arrives_while_stopping(db, caplog):
    box = {}
    mgr = _FakeManager(on_tick=lambda: box['loop']._stop.set())
    fails = []
    loop = runtime.ExecLoop(mgr, db, on_fail=lambda: fails.append(1))
    box['loop'] = loop
    with caplog.at_level(logging.ERROR, logger='archeus.core'):
        loop._run()
    assert mgr.ticks == 1
    assert loop.state == 'stopped'
    assert fails == []
    assert 'the execution thread crashed while Core was stopping' in caplog.text


def _stale_pass():
    return {'tools_open': {'tu_old'},
            'open_calls': {'tu_old': (0.0, ('Read', '{}'))},
            'size': 4096,
            'advanced': 1.0}


def test_t3514_the_adoption_reset_keeps_the_resume_contract():
    p = {}
    EM._replaying(p, 12)
    assert p['tools_ready'] is False
    assert p['replay'] == 0
    assert p['replay_to'] == 12
    assert p['closed'] == set()


def test_t3514_the_adoption_reset_clears_the_previous_passs_tools_and_clock():
    p = _stale_pass()
    before = time.monotonic()
    EM._replaying(p, 12)
    after = time.monotonic()
    assert p['tools_open'] == set()
    assert p['open_calls'] == {}
    assert p['size'] is None
    assert before <= p['advanced'] <= after
    assert p['tools_ready'] is False and p['replay_to'] == 12


def test_t3514_a_reopened_call_after_the_reset_is_tracked_with_the_given_now():
    p = _stale_pass()
    EM._replaying(p, 12)
    EM._open_call(p, {'type': 'tool', 'id': 'tu_2', 'name': 'Read',
                      'input': {'file_path': 'b.txt'}}, 1234.5)
    assert p['tools_open'] == {'tu_2'}
    assert p['open_calls']['tu_2'][0] == 1234.5
