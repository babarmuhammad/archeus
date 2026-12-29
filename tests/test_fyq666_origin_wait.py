"""fyq666 F1: a re-attest loser waits less than the caller's origin deadline, red first."""

import time
from types import SimpleNamespace

import pytest

from archeus.api import origin
from archeus.node import origin_windows as ow


@pytest.mark.xfail(strict=True, reason=(
    'OWNER Q-17: WAIT_S (1.0 s) is longer than the 0.5 s backend deadline, so a parked loser holds a '
    'hung-call slot past the caller. Pinned by test_fyq516_rows (waiter must outlast a 0.1 s wait). '
    'Recommendation: cap WAIT_S below BACKEND_DEADLINE_S and move that pin to the new cap.'))
def test_a_loser_on_a_busy_key_returns_inside_the_backend_deadline():
    backend = ow.WindowsOriginBackend(readers=SimpleNamespace())
    context = SimpleNamespace(accept_generation='gen-1', remote_endpoint=('127.0.0.1', 5000))
    binding = SimpleNamespace(remote_port=5000, pid=1, creation_time=1)
    evidence = SimpleNamespace(process_binding=binding)
    backend._rebound['gen-1'] = ow._BUSY           # a winner's re-attestation never settles
    started = time.monotonic()
    ok = backend.valid(context, evidence)
    elapsed = time.monotonic() - started
    # the caller gives up at BACKEND_DEADLINE_S; a longer wait parks a hung-call slot for nothing
    assert elapsed < origin.BACKEND_DEADLINE_S
    assert ok is False
