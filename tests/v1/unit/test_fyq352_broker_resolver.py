"""check_destination runs at most RESOLVER_SLOTS lookups at once: a resolver that never
answers must not add a thread per request (triage r54 T-9050 #1)."""
import threading

import pytest

from archeus.node import broker as B


def test_a_resolver_that_never_answers_does_not_add_a_thread_per_request(monkeypatch):
    monkeypatch.setattr(B, 'RESOLVE_TIMEOUT_S', 0.01)
    release = threading.Event()
    started = []

    def stuck(host, port):
        started.append(host)
        release.wait(5)
        return ['93.184.216.34']

    try:
        for _ in range(50):
            with pytest.raises(B.Refused) as refused:
                B.check_destination(B.Upstream('https://api.example.com'), stuck)
            assert refused.value.status == 502
    finally:
        release.set()
    assert len(started) <= 2
