"""A re-attestation that finishes after its connection was released must not write state back.

_reattest set self._rebound[key] and returned. When release() ran during the attest call (the
caller had already given up and the handler moved on), the late write resurrected one entry per
connection. The write now happens only while the connection is still registered.
"""

import threading
import types

from archeus.api import origin
from archeus.node import attest as _attest
from archeus.node import origin_windows as ow

PORT = 54321
CORE = ('127.0.0.1', 8731)
NOW = 1000.0


def _binding():
    return _attest.ProcessBinding(PORT, 10, 5.0, NOW, False)


def test_a_release_during_reattest_leaves_no_entry(monkeypatch):
    backend = None
    ctx = origin.ConnectionContext(object(), CORE, ('127.0.0.1', PORT), 'g1')
    calls = []

    def attest_peer(**kwargs):
        calls.append(kwargs)
        if len(calls) > 1:
            backend.release(ctx, ev)
        return _attest.AttestResult(True, _binding(), ())

    monkeypatch.setattr(_attest, 'attest_peer', attest_peer)
    monkeypatch.setattr(_attest, 'binding_valid',
                        lambda binding, **kw: _attest.AttestResult(
                            False, None, (_attest.EXPIRED,)))
    readers = types.SimpleNamespace(
        reattest=True,
        attest_kwargs=lambda port: {'remote_port': port, 'clock': lambda: NOW},
        recheck_kwargs=lambda: {'clock': lambda: NOW})
    backend = ow.WindowsOriginBackend(readers=readers)
    ev = backend.attest(ctx)
    assert backend.valid(ctx, ev) is False
    assert len(calls) == 2
    assert ctx.accept_generation not in backend._rebound


def test_an_attestation_finishing_after_release_leaves_no_entry(monkeypatch):
    # the handler gives up at the deadline and releases; the attest thread finishes later
    ctx = origin.ConnectionContext(object(), CORE, ('127.0.0.1', PORT), 'late')
    entered, go = threading.Event(), threading.Event()

    def attest_peer(**kwargs):
        entered.set()
        go.wait(3)
        return _attest.AttestResult(True, _binding(), ())

    monkeypatch.setattr(_attest, 'attest_peer', attest_peer)
    readers = types.SimpleNamespace(
        reattest=True,
        attest_kwargs=lambda port: {'remote_port': port, 'clock': lambda: NOW},
        recheck_kwargs=lambda: {'clock': lambda: NOW})
    backend = ow.WindowsOriginBackend(readers=readers)
    worker = threading.Thread(target=backend.attest, args=(ctx,))
    worker.start()
    assert entered.wait(3)
    backend.release(ctx, None)
    go.set()
    worker.join(3)
    assert 'late' not in backend._rebound
