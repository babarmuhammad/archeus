"""fyq645 (pv20 card): an HTTP error whose body outlives the request deadline is
a controlled CoreError at the GET transport, never a bare TimeoutError (the CLI
catches only CoreError; p17-design-gate section 2.1: errors carry status/code/detail).
"""

import io
import urllib.error

import pytest

from archeus.cli.tui import client as C


class _SlowBody(io.BytesIO):
    def __init__(self, clock):
        super().__init__(b'{"error": "busy"}')
        self.clock = clock

    def read(self, *_a):
        self.clock[0] = 5.0           # the body arrives after the 0.5 s deadline
        return super().read(*_a)


class _Opener:
    def __init__(self, clock):
        self.clock = clock

    def open(self, req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 500, 'busy', {}, _SlowBody(self.clock))


def test_an_error_body_past_the_deadline_is_a_core_error(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(C, '_DEADLINE_OPENER', _Opener(clock))
    core = C.Core(9001, 'tok')
    with pytest.raises(C.CoreError) as e:
        core.get('/v1/x', timeout=0.5, clock=lambda: clock[0])
    assert (e.value.status, e.value.code) == (500, 'network')
    assert e.value.detail == {'why': 'TimeoutError'}
