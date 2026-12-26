"""The gaps in archeus/node/origin_windows.py: the attest branch table, the identity
and port keys, the valid() identity refusals, the exact-EXPIRED re-attestation gate,
the re-attestation identity match, a non-finite clock and release.

The attestor and the re-check are scripted: `_attest.attest_peer` and
`_attest.binding_valid` are monkeypatched to return what each test sets, and the
readers are a fake that only supplies the clock and the flag. No Win32 call, no
owner lookup, no socket, no subprocess, no real home.

Already pinned by name, not repeated here: the failed re-attestation staying refused
(test_origin_reattest.py: test_frames_after_a_failed_reattestation_stay_refused) and
the re-attestation interval (test_origin_reattest.py: test_attempts_are_spaced_by_the_interval).
"""

import types

import pytest

from archeus.api import origin
from archeus.api.origin import OriginClass, PathClass
from archeus.node import attest as _attest
from archeus.node import origin_windows as ow

PORT = 54321
CORE = ('127.0.0.1', 8731)
BOUND_AT = 1000.0


class Attestor:
    def __init__(self):
        self.result, self.calls, self.kwargs = None, 0, None

    def __call__(self, **kwargs):
        self.calls += 1
        self.kwargs = kwargs
        return self.result


class Recheck:
    def __init__(self):
        self.result = None

    def __call__(self, binding, **kwargs):
        return self.result


class Readers:
    def __init__(self, now=BOUND_AT, reattest=True):
        self.now, self.reattest = now, reattest

    def clock(self):
        return self.now

    def attest_kwargs(self, port):
        return {'remote_port': port, 'clock': self.clock}

    def recheck_kwargs(self):
        return {'clock': self.clock}


@pytest.fixture
def scripted(monkeypatch):
    attestor, recheck = Attestor(), Recheck()
    monkeypatch.setattr(_attest, 'attest_peer', attestor)
    monkeypatch.setattr(_attest, 'binding_valid', recheck)
    return types.SimpleNamespace(attest=attestor, recheck=recheck)


def context(remote=('127.0.0.1', PORT), gen='g1'):
    return origin.ConnectionContext(object(), CORE, remote, gen)


def binding(pid=10, creation=5.0, job=False, port=PORT):
    return _attest.ProcessBinding(port, pid, creation, BOUND_AT, job)


def connect(scripted, readers=None, **kw):
    backend = ow.WindowsOriginBackend(readers=readers or Readers(**kw))
    ctx = context()
    scripted.attest.result = _attest.AttestResult(True, binding(), ())
    return backend, ctx, backend.attest(ctx)


@pytest.mark.parametrize('case', ['failed', 'ok_no_binding', 'job', 'not_direct', 'user'])
def test_attest_branch_table(scripted, case):
    ok_user = _attest.AttestResult(True, binding(), ())
    rows = {
        'failed': (_attest.AttestResult(False, None, (_attest.DEAD, 'x')), context(),
                   (OriginClass.UNDETERMINED, PathClass.UNAPPROVED, _attest.DEAD, None)),
        'ok_no_binding': (_attest.AttestResult(True, None, ()), context(),
                          (OriginClass.UNDETERMINED, PathClass.UNAPPROVED, ow.NO_EVIDENCE,
                           None)),
        'job': (_attest.AttestResult(True, binding(job=True), ()), context(),
                (OriginClass.EXECUTION, PathClass.UNAPPROVED, ow.ATTESTED,
                 'process:10:5.0')),
        'not_direct': (ok_user, context(remote=('10.0.0.5', PORT)),
                       (OriginClass.UNDETERMINED, PathClass.UNAPPROVED, ow.NOT_DIRECT, None)),
        'user': (ok_user, context(),
                 (OriginClass.USER, PathClass.DIRECT_LOCAL, ow.ATTESTED, 'process:10:5.0')),
    }
    result, ctx, expected = rows[case]
    scripted.attest.result = result
    ev = ow.WindowsOriginBackend(readers=Readers()).attest(ctx)
    assert (ev.origin, ev.path, ev.reason, ev.identity) == expected
    assert ev.accept_generation == ctx.accept_generation


def test_attest_without_readers_is_undetermined_and_asks_nothing(scripted):
    ev = ow.WindowsOriginBackend().attest(context())
    assert (ev.origin, ev.path, ev.reason, ev.identity) == (
        OriginClass.UNDETERMINED, PathClass.UNAPPROVED, 'unavailable', None)
    assert scripted.attest.calls == 0


def test_attest_passes_only_the_peer_port_to_the_owner_lookup(scripted):
    scripted.attest.result = _attest.AttestResult(False, None, ())
    ow.WindowsOriginBackend(readers=Readers()).attest(context(remote=('127.0.0.1', 4444)))
    assert scripted.attest.kwargs['remote_port'] == 4444


def test_reason_empty_failures_is_no_evidence():
    assert ow._reason(_attest.AttestResult(False, None, ())) == ow.NO_EVIDENCE
    assert ow._reason(_attest.AttestResult(False, None, (_attest.DEAD, 'x'))) == _attest.DEAD


def test_remote_port_is_the_peer_port_only():
    assert ow._remote_port(context(remote=('10.9.8.7', 4444))) == 4444


def test_evidence_identity_string(scripted):
    ev = ow.WindowsOriginBackend._evidence(context(), OriginClass.USER,
                                           PathClass.DIRECT_LOCAL, binding(pid=77, creation=12.5))
    assert ev.identity == 'process:77:12.5'
    assert ev.process_binding == binding(pid=77, creation=12.5)
    assert ev.reason == ow.ATTESTED


def test_valid_refuses_on_port_or_binding_mismatch(scripted):
    backend, ctx, ev = connect(scripted)
    scripted.recheck.result = _attest.AttestResult(True, None, ())
    assert backend.valid(ctx, ev) is True
    wrong_port = backend._evidence(ctx, OriginClass.USER, PathClass.DIRECT_LOCAL,
                                   binding(port=PORT + 1))
    assert backend.valid(ctx, wrong_port) is False
    # the first binding is only stored by a re-attestation; after one, any other binding
    # on the same connection is refused
    scripted.recheck.result = _attest.AttestResult(False, None, (_attest.EXPIRED,))
    scripted.attest.result = _attest.AttestResult(True, binding(), ())
    assert backend.valid(ctx, ev) is True
    scripted.recheck.result = _attest.AttestResult(True, None, ())
    other = backend._evidence(ctx, OriginClass.USER, PathClass.DIRECT_LOCAL, binding(pid=11))
    assert backend.valid(ctx, other) is False


def test_valid_without_readers_is_refused(scripted):
    ev = ow.WindowsOriginBackend()._evidence(context(), OriginClass.USER,
                                             PathClass.DIRECT_LOCAL, binding())
    assert ow.WindowsOriginBackend().valid(context(), ev) is False


@pytest.mark.parametrize('failures, reattest, expected_attests', [
    ((_attest.EXPIRED, _attest.DEAD), True, 1),
    ((_attest.DEAD,), True, 1),
    ((_attest.EXPIRED,), False, 1),
    ((_attest.EXPIRED,), True, 2),
])
def test_reattest_only_on_exact_expired_failure(scripted, failures, reattest,
                                                expected_attests):
    backend, ctx, ev = connect(scripted, reattest=reattest)
    scripted.recheck.result = _attest.AttestResult(False, None, failures)
    scripted.attest.result = _attest.AttestResult(True, binding(), ())
    assert backend.valid(ctx, ev) is (expected_attests == 2)
    assert scripted.attest.calls == expected_attests


@pytest.mark.parametrize('changed, kept', [
    ({'pid': 11}, False),
    ({'creation': 6.0}, False),
    ({'job': True}, False),
    ({}, True),
])
def test_reattest_must_match_the_first_binding(scripted, changed, kept):
    backend, ctx, ev = connect(scripted)
    scripted.recheck.result = _attest.AttestResult(False, None, (_attest.EXPIRED,))
    scripted.attest.result = _attest.AttestResult(True, binding(**changed), ())
    assert backend.valid(ctx, ev) is kept
    assert scripted.attest.calls == 2


def test_reattest_refuses_a_non_finite_clock(scripted):
    readers = Readers()
    backend, ctx, ev = connect(scripted, readers=readers)
    scripted.recheck.result = _attest.AttestResult(False, None, (_attest.EXPIRED,))
    readers.now = float('nan')
    assert backend.valid(ctx, ev) is False
    assert scripted.attest.calls == 1


def test_release_is_idempotent(scripted):
    scripted.recheck.result = _attest.AttestResult(False, None, (_attest.EXPIRED,))
    backend, ctx, ev = connect(scripted)
    scripted.attest.result = _attest.AttestResult(True, binding(), ())
    assert backend.valid(ctx, ev) is True
    assert ctx.accept_generation in backend._rebound
    backend.release(ctx, ev)
    backend.release(ctx, ev)
    assert ctx.accept_generation not in backend._rebound
