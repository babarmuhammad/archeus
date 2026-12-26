from types import SimpleNamespace

import pytest

from archeus.core.application import automations as A
from archeus.core.automation import worker as W
from archeus.infra.db.writer import WriterBusy
from archeus.infra.eventlog import consumers


class _Conn:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Writer:
    def __init__(self, exc):
        self.exc, self.calls = exc, 0

    def execute(self, command, kwargs=None, **_):
        self.calls += 1
        raise self.exc


def _db(writer):
    return SimpleNamespace(read=lambda: _Conn(), writer=writer)


def _event(seq=1):
    return SimpleNamespace(seq=seq)


def test_writer_busy_is_held_and_charges_no_attempt(monkeypatch):
    monkeypatch.setattr(A, 'settles', lambda e: True)
    writer = _Writer(WriterBusy('1024 commands already queued'))
    auto = W.Automations(_db(writer), actor='x', retry_s=1.0)
    for _ in range(W.MAX_ATTEMPTS + 2):
        with pytest.raises(consumers.Hold):
            auto._handle(_event())
    assert auto.retrying == {}
    assert writer.calls == W.MAX_ATTEMPTS + 2


def test_irrelevant_event_drops_its_stale_retry_entry(monkeypatch):
    monkeypatch.setattr(A, 'settles', lambda e: False)
    monkeypatch.setattr(A, 'enabled', lambda conn: [])
    auto = W.Automations(_db(_Writer(RuntimeError('x'))), actor='x')
    auto.retrying[7] = (1, 0.0)
    assert auto._handle(_event(7)) == ''
    assert auto.retrying == {}


def test_writer_busy_on_a_claim_is_retried_not_quarantined(monkeypatch):
    monkeypatch.setattr(A, 'due', lambda conn, now: [SimpleNamespace(id='a1')])
    monkeypatch.setattr(A, 'refused_schedules', lambda conn: [])  # fyq1512b: the tick's re-arm read
    writer = _Writer(WriterBusy('full'))
    auto = W.Automations(_db(writer), actor='x')
    for _ in range(W.MAX_ATTEMPTS + 2):
        assert auto._fire_due() is False
    assert auto.schedules_held == {} and auto.schedule_faults == {}
    assert writer.calls == W.MAX_ATTEMPTS + 2
