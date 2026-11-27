"""Triage r55 rows fixed on fyq366, one section per row. Seams: the process layer's
Popen, the cap watcher's stat and the thread start are replaced by fakes; every
ledger lives under tmp_path.
"""

import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core.application import executions
from archeus.core.execution.manager import ExecutionManager
from archeus.node import broker as B
from archeus.node import local as L
from archeus.node import mxc_ledger
from claude_sessions import proc


# ── 2301-4, 2301-5, 2301-6: run_check ──

def _unmeasurable(monkeypatch, out):
    real = os.path.getsize

    def getsize(path):
        if os.path.abspath(path) == os.path.abspath(str(out)):
            raise OSError('no stat')
        return real(path)
    monkeypatch.setattr(os.path, 'getsize', getsize)


def test_2301_4_an_unmeasurable_output_is_reported_as_unmeasurable_not_as_the_cap(tmp_path, monkeypatch):
    out = tmp_path / 'check.out'
    _unmeasurable(monkeypatch, out)
    r = L.LocalNode.run_check(str(tmp_path), [sys.executable, '-c', 'print("ok")'],
                              timeout=20, out_path=str(out))
    assert r['error'] and 'unmeasurable' in r['error']
    assert 'passed' not in r['error']


def test_2301_5_a_failed_stat_on_the_return_path_returns_the_result_with_an_error(tmp_path, monkeypatch):
    out = tmp_path / 'check.out'
    _unmeasurable(monkeypatch, out)
    r = L.LocalNode.run_check(str(tmp_path), [sys.executable, '-c', 'print("ok")'],
                              timeout=20, out_path=str(out))
    assert isinstance(r, dict) and r['error']
    assert r['output'] == b''


class _GoneWithGrandchild:
    """A direct child that has already exited; its grandchild is not visible here."""
    pid = 4242
    returncode = 0

    def __init__(self):
        self.waits = 0

    def poll(self):
        return 0

    def wait(self, timeout=None):
        self.waits += 1
        if self.waits == 1:
            raise KeyboardInterrupt
        return 0


def test_2301_6_a_base_exception_kills_the_group_even_when_the_child_exited(tmp_path, monkeypatch):
    child = _GoneWithGrandchild()
    killed = []
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: child)
    monkeypatch.setattr(proc, 'kill_group', lambda p, sig=15, group=None: killed.append(p))
    with pytest.raises(KeyboardInterrupt):
        L.LocalNode.run_check(str(tmp_path), ['unused'], timeout=20,
                              out_path=str(tmp_path / 'o.out'))
    assert killed == [child]


# ── 2301-2, 2301-3, 2307-4, 2307-8: the process layer ──

def test_2301_2_a_capped_git_read_that_fails_after_the_cut_is_a_failure(monkeypatch, tmp_path):
    class Cut:
        returncode = 1
        cut = True
        stdout = b'partial'
    monkeypatch.setattr(proc, 'run_capped', lambda *a, **k: Cut())
    assert proc.git(['diff'], str(tmp_path), max_bytes=10) is None


@pytest.mark.parametrize('bad', [0, -1, 1.5, None])
def test_2301_3_max_bytes_must_be_a_positive_int(tmp_path, bad):
    with pytest.raises(ValueError):
        proc.run_capped([sys.executable, '-c', 'pass'], cwd=str(tmp_path), max_bytes=bad)


def test_2301_3_git_with_zero_max_bytes_does_not_return_an_empty_success(tmp_path):
    with pytest.raises(ValueError):
        proc.git(['status'], str(tmp_path), max_bytes=0)


def test_2307_4_kill_tree_escalates_to_kill_when_the_leader_ignores_term(monkeypatch):
    sent = []

    class Stubborn:
        pid = 4321

        def poll(self):
            return None

        def wait(self, timeout=None):
            raise subprocess.TimeoutExpired('stubborn', timeout)
    monkeypatch.setattr(proc, 'kill_group', lambda p, sig=15, group=None: sent.append(sig))
    proc.kill_tree(Stubborn())
    assert sent == [15, 9]


def test_2307_8_kill_group_doc_says_what_a_non_leader_gets():
    assert 'whatever sig' in proc.kill_group.__doc__


# ── 2310-F3: broker resolver slot ──

def test_2310_3_a_resolver_thread_that_cannot_start_gives_its_slot_back(monkeypatch):
    def no_start(self):
        raise RuntimeError('cannot start a thread')
    monkeypatch.setattr(threading.Thread, 'start', no_start)
    before = B.RESOLVE_SLOTS._value
    with pytest.raises(RuntimeError):
        B.check_destination(B.Upstream('https://api.example.com'), lambda h, p: ['93.184.216.34'])
    assert B.RESOLVE_SLOTS._value == before


# ── 2311-F6: journal names that differ only by case ──

def test_2311_6_a_journal_read_refuses_a_name_that_differs_only_by_case(tmp_path):
    ledger = mxc_ledger.Ledger(tmp_path / 'journals')
    intent = dict(requested_policy_digest='0' * 64, planned=[], applied=[], observed={})
    ledger.append('e1', 'intent', **intent)
    with pytest.raises(ValueError):
        ledger.append('E1', 'intent', **intent)
    with pytest.raises(ValueError):
        ledger.journal('E1')


# ── 2312-F9: sweep reads journals outside the claims lock ──

def test_2312_9_the_sweep_reads_journals_without_holding_the_claims_lock(tmp_path):
    entered, release = threading.Event(), threading.Event()

    class SlowLedger:
        root = str(tmp_path)

        def journal_names(self):
            return ['e1']

        def journals(self, names=None):
            entered.set()
            release.wait(5)
            return {}

        def reconcile(self, process_reader, resource_reader, *, skip=(), deadline=None,
                      journals=None):
            if journals is None:
                journals = self.journals()
            return {}
    t = threading.Thread(target=L.mxc_reconcile, args=(SlowLedger(), None, None), daemon=True)
    t.start()
    try:
        assert entered.wait(5)
        got = L._MXC_CLAIMS_LOCK.acquire(timeout=2)
        if got:
            L._MXC_CLAIMS_LOCK.release()
        assert got, 'a slow journal read blocked the claims lock'
    finally:
        release.set()
        t.join(5)


# ── 2312-F3, 2312-F4: model provenance ──

def _snap(events, offset):
    return SimpleNamespace(events=events, offset=offset)


def test_2312_3_a_nameless_model_report_keeps_the_billed_model():
    mgr = ExecutionManager.__new__(ExecutionManager)

    class Adapter:
        def inspect(self, handle, offset):
            return _snap([{'type': 'model'}], offset + 1)
    p = {'adapter': Adapter(), 'handle': None, 'offset': 0, 'reported': time.monotonic(),
         'served': {'level': 'BILLED', 'model': 'm-billed'}}
    mgr._tail(SimpleNamespace(), p)
    assert p['served'] == {'level': 'BILLED', 'model': 'm-billed'}


def test_2312_4_a_non_string_model_is_not_stored_as_a_revision():
    e = SimpleNamespace(served_level=None, served_model=None)
    for level in ('SERVED', 'BILLED'):
        got = executions._served(e, {'level': level, 'model': {'name': 'x'}})
        assert 'model_revision' not in got and 'served_model' not in got

