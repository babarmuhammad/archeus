"""T-1947 probes for the V1 engine assembly, the Core runtime lifecycle and the PV-20
activation guard (archeus/core/engine.py, archeus/core/runtime.py, archeus/core/pv20.py).

Passing probes pin edge behaviour that is correct today: odd switch spellings fail
closed, wrong-typed and non-finite numbers are refused before any staging call, a
backend error never reaches the refusal text, a failing admission close still drains
the broker, one Job or rollback part that will not close does not keep the others
open, and a closed activation refuses start before the lock is taken.

Strict xfails are real source defects: a second Core.start on a running instance
tears the live instance down (runtime.py:423-427), and a deadline past float range is
accepted by the guard (pv20.py:119-120). No thread, server, process or socket is
started: the activation path stops at a staging fake, the Core fakes take the lock
and server seams, and the workers are never started.
"""

import errno
from contextlib import ExitStack
from types import SimpleNamespace

import pytest

from archeus.core import pv20, runtime
from archeus.infra import discovery


class StagingReached(Exception):
    pass


@pytest.fixture
def activate(tmp_path, monkeypatch):
    monkeypatch.setattr(pv20, 'sys', SimpleNamespace(platform='win32'))
    seen = []

    def pins():
        seen.append('pins')
        raise StagingReached('the guard let the call through')

    monkeypatch.setattr(pv20.staging, 'mxc_sdk_pins', pins)

    def call(**over):
        bindings = pv20.NativeBindings(
            identity_reader=lambda *a: None, terminate=lambda *a: None,
            engage_sentinel=lambda *a: None, start_host=lambda *a, **k: None,
            win32=lambda *a: None, origin_api=lambda *a: None)
        args = dict(ledger_dir=tmp_path / 'ledger', sdk_root=tmp_path / 'sdk',
                    authorize=lambda eid, adapter: True, plan=lambda spec: None,
                    bindings=bindings, broker_options={}, principal_of=lambda evidence: None,
                    core_port=7337, core_identity=(900, 9000), enabled=True)
        args.update(over)
        return pv20.activate_pv20(**args)

    call.seen = seen
    call.ledger = tmp_path / 'ledger'
    return call


@pytest.mark.parametrize('enabled', ['TRUE', 'True', '1', 'yes', ' 1', '', 1, b'1'])
def test_an_unrecognised_enabled_value_fails_closed_before_any_staging(activate, enabled):
    """pv20.py:107-108 compares `enabled is not True`, so no spelling of the switch
    other than the bool True opens activation. Odd strings, a truthy int and bytes all
    refuse as activation_closed before the platform, the bindings or staging is read."""
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate(enabled=enabled)
    assert caught.value.reason == 'activation_closed'
    assert activate.seen == [] and not activate.ledger.exists()


@pytest.mark.parametrize('over', [
    {'core_port': None}, {'core_port': 7337.0}, {'core_port': 10 ** 400},
    {'core_identity': (900, None)}, {'core_identity': (900, 9000.0)},
    {'deadline_s': None}, {'deadline_s': '30'}, {'deadline_s': float('nan')},
    {'poll_s': None}, {'poll_s': b'0.2'}, {'max_age_s': '2'}, {'max_age_s': float('nan')},
], ids=['port-none', 'port-float', 'port-huge', 'identity-none', 'identity-float',
        'deadline-none', 'deadline-str', 'deadline-nan', 'poll-none', 'poll-bytes',
        'max-age-str', 'max-age-nan'])
def test_a_missing_or_wrong_typed_or_non_finite_parameter_is_refused_before_staging(
        activate, over):
    """pv20.py:116-121: the type and range guard runs before any staging or ledger work.
    None, a float port, a str or bytes interval, NaN and an int port past 65535 are all
    refused as invalid_parameters. NaN fails `0 < n` and a huge int fails `n < 65536`,
    so neither reaches math.isfinite (which would raise OverflowError on 10**400)."""
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate(**over)
    assert caught.value.reason == 'invalid_parameters'
    assert activate.seen == [] and not activate.ledger.exists()


def test_a_backend_error_text_never_reaches_the_refusal(activate, monkeypatch):
    """pv20.py:144-148 wraps a binding failure as ActivationRefused('backend_unavailable')
    from the original error. The refusal carries only its fixed reason code, so a token or
    a home path inside the native error does not reach str() or repr() of the refusal
    (the cause stays on __cause__, not in the message)."""
    secret = 'tok-live-7f3a'

    def boom(*args):
        raise RuntimeError('token=%s C:\\Users\\someone\\.archeus\\token' % secret)

    monkeypatch.setattr(pv20.staging, 'mxc_sdk_pins', lambda: {})
    monkeypatch.setattr(pv20.staging, 'verify_mxc', lambda *a, **k: None)
    monkeypatch.setattr(pv20.staging, 'mxc_schema_validator', lambda root: None)
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate(bindings=pv20.NativeBindings(
            identity_reader=lambda *a: None, terminate=lambda *a: None,
            engage_sentinel=lambda *a: None, start_host=lambda *a, **k: None,
            win32=boom, origin_api=lambda *a: None))
    assert caught.value.reason == 'backend_unavailable'
    assert str(caught.value) == 'backend_unavailable'
    assert secret not in repr(caught.value)
    assert not activate.ledger.exists()


def test_a_failing_admission_close_still_drains_the_broker_and_re_raises():
    """engine.py:58-61: quiesce closes isolation admission in a try, and the broker close
    sits in its finally. An admission close that raises still drains the broker with the
    same deadline, and the error reaches the caller."""
    calls = []

    def refuse(deadline=None):
        calls.append(('admission', deadline))
        raise RuntimeError('admission stuck')

    broker = SimpleNamespace(close=lambda deadline=None: calls.append(('broker', deadline)))
    node = SimpleNamespace(isolation=SimpleNamespace(close_admission=refuse))
    act = pv20.Activation(switches=None, node=node, broker=broker, host=None, backend=None,
                          registry=None, resources=ExitStack())
    with pytest.raises(RuntimeError, match='admission stuck'):
        act.quiesce(deadline=5.0)
    assert calls == [('admission', 5.0), ('broker', 5.0)]


def test_close_marks_the_activation_closed_and_closes_its_parts_once():
    """engine.py:63-65: a second close is a no-op on the parts; resources.close() runs
    each registered part exactly once however many times close is called."""
    log = []
    stack = ExitStack()
    stack.callback(log.append, 'part')
    act = pv20.Activation(switches=None, node=None, broker=None, host=None, backend=None,
                          registry=None, resources=stack)
    act.close()
    act.close()
    assert act.closed is True and log == ['part']


def test_one_job_that_will_not_close_does_not_keep_the_others_open():
    """pv20.py:77-84 (`_dispose`): every held Job is fenced even when an earlier one
    raises; the first error is raised after the loop, so the rest are still closed."""
    fenced = []

    def fence(execution_id, wait):
        fenced.append(execution_id)
        if execution_id == 'a':
            raise RuntimeError('job a stuck')

    node = SimpleNamespace(isolation=SimpleNamespace(
        held_jobs=lambda: {'a': 1, 'b': 2, 'c': 3}, fence=fence))
    with pytest.raises(RuntimeError, match='job a stuck'):
        pv20._dispose(node)
    assert fenced == ['a', 'b', 'c']


def test_rollback_runs_every_part_in_reverse_even_when_one_fails():
    """pv20.py:87-91: rollback closes the ExitStack LIFO. A part that raises is logged and
    the parts registered before it still run; rollback itself never raises."""
    log = []

    def broken():
        raise RuntimeError('part broke')

    stack = ExitStack()
    stack.callback(log.append, 'first')
    stack.callback(broken)
    stack.callback(log.append, 'last')
    pv20._rollback(stack)
    assert log == ['last', 'first']


def test_remove_empty_keeps_a_populated_directory_and_re_raises_other_errors(
        tmp_path, monkeypatch):
    """pv20.py:94-99: a directory that still has content is left alone (ENOTEMPTY is
    swallowed on every platform), while any other OSError, here EACCES, is re-raised so
    rollback logs it instead of hiding it."""
    root = tmp_path / 'ledger'
    root.mkdir()
    (root / 'entry').write_text('keep', encoding='utf-8')
    pv20._remove_empty(str(root))
    assert root.exists() and (root / 'entry').exists()

    def denied(path):
        raise OSError(errno.EACCES, 'denied')

    monkeypatch.setattr(pv20.os, 'rmdir', denied)
    with pytest.raises(OSError):
        pv20._remove_empty(str(root))


def test_a_closed_activation_refuses_start_before_the_lock_is_taken(monkeypatch):
    """runtime.py:419-421: a Core whose PV-20 activation is closed refuses to start
    before discovery.acquire, so it never takes core.lock for a Core it cannot run."""
    taken = []
    monkeypatch.setattr(discovery, 'acquire', lambda *a, **k: taken.append(1))
    core = runtime.Core(port=7337, ports=object(), pv20=SimpleNamespace(closed=True))
    with pytest.raises(runtime.RefuseStart, match='PV-20 activation is closed'):
        core.start()
    assert taken == []


class _FakeDb:
    def __init__(self):
        self.closed = []
        self.writer = SimpleNamespace(commit_count=0, wake=lambda: None)

    def close(self, *, drain):
        self.closed.append(drain)


class _FakeLock:
    def __init__(self):
        self.releases = 0

    def release(self):
        self.releases += 1


class _FakeServer:
    def __init__(self):
        self.shutdowns = 0

    def shutdown(self):
        self.shutdowns += 1

    def server_close(self):
        pass


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/runtime.py:423-427 a second Core.start() on a running instance cannot "
    "take core.lock, and its except BaseException calls self.stop(), which closes the live "
    "database, shuts the HTTP server and releases a lock this call never acquired"))
def test_a_second_start_on_a_running_core_leaves_the_live_core_running(monkeypatch):
    def held(retry_s=2.0):
        raise discovery.LockHeld('core.lock held by this Core')

    monkeypatch.setattr(discovery, 'acquire', held)
    monkeypatch.setattr(discovery, 'remove_core_json', lambda: None)
    core = runtime.Core(port=7337, ports=object(), lock_retry_s=0)
    db, lock, server = _FakeDb(), _FakeLock(), _FakeServer()
    core.db, core.lock, core.server = db, lock, server
    with pytest.raises(discovery.LockHeld):
        core.start()
    assert db.closed == [] and server.shutdowns == 0 and lock.releases == 0
    assert core.db is db and core.server is server and core.lock is lock


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/pv20.py:119-120 the numeric guard passes an int past float range "
    "(10**400 satisfies `0 < n < inf` exactly), so the guard admits a deadline that "
    "WatchdogHost then rejects later as build_failed rather than invalid_parameters"))
def test_a_deadline_past_float_range_is_refused_by_the_guard(activate):
    with pytest.raises(pv20.ActivationRefused) as caught:
        activate(deadline_s=10 ** 400)
    assert activate.seen == [], 'the guard let 10**400 through to staging'
    assert caught.value.reason == 'invalid_parameters'
