import types

import pytest

from archeus.api import origin
from archeus.node import attest as _attest
from archeus.node import origin_windows as ow

PORT = 54321
CORE = ('127.0.0.1', 8731)


@pytest.mark.xfail(strict=True, reason='owner: test_fyq670_origin_pending pins that attest re-raises')
def test_an_attest_peer_exception_becomes_a_refusal_with_a_reason(monkeypatch):
    ctx = origin.ConnectionContext(object(), CORE, ('127.0.0.1', PORT), 'f687')

    def attest_peer(**kwargs):
        raise OSError('readers gone')

    monkeypatch.setattr(_attest, 'attest_peer', attest_peer)
    readers = types.SimpleNamespace(
        reattest=True,
        attest_kwargs=lambda port: {'remote_port': port, 'clock': lambda: 1000.0},
        recheck_kwargs=lambda: {'clock': lambda: 1000.0})
    backend = ow.WindowsOriginBackend(readers=readers)
    ev = backend.attest(ctx)
    assert isinstance(ev, origin.OriginEvidence)
    assert ev.reason == 'OSError: readers gone'
    assert ctx.accept_generation not in backend._rebound
