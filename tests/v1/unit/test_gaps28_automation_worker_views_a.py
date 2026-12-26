"""T-3181: `Automations.detail()` copies `retrying` before it iterates it.

The worker thread writes `retrying` in place (`_handle`, worker.py:124-143) while the
status build reads it on another thread. Iterating the live dict in Python can raise
`RuntimeError: dictionary changed size during iteration`; copying it with `dict(...)`
does not (a plain dict copy runs in C under the GIL). `LiveOnly` stands for a map the
worker writes: any Python-level iteration over it is the race, a copy of it is not.
"""

import contextlib
from types import SimpleNamespace

from archeus.core.automation.worker import Automations


class FakeDb:
    def read(self):
        return contextlib.nullcontext(SimpleNamespace())


class LiveOnly(dict):
    def items(self):
        raise AssertionError('the status build iterates the worker map live')


def _worker(monkeypatch):
    from archeus.core.application import automations as A
    monkeypatch.setattr(A, 'quarantined', lambda conn: [])
    return Automations(FakeDb(), actor=('user', 'u'))


def test_detail_reads_a_copy_of_the_retrying_map(monkeypatch):
    w = _worker(monkeypatch)
    w.retrying = LiveOnly({'7': (1, 0.0), '9': (2, 5.0)})
    out = w.detail()
    assert out == {'retrying': {'7': 1, '9': 2}, 'quarantined': 0}


def test_quarantined_schedules_returns_a_copy_not_the_workers_map(monkeypatch):
    w = _worker(monkeypatch)
    w.schedule_faults = {'a1': 'quarantined after 3 failures: boom'}
    out = w.quarantined_schedules()
    out['a2'] = 'written through the API'
    assert 'a2' not in w.schedule_faults
