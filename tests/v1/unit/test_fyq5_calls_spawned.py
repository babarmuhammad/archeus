"""Qwen F10 (round 52 review): `end_call(spawned=False)` must say only that the adapter
never spawned. Figures the adapter reported still get their usage row, so no consumption
hides behind the flag. Probed with a fake transaction: the route decision is the only row
the function reads, and the ledger insert is what it writes."""

from types import SimpleNamespace

import pytest

from archeus.core.application import calls
from archeus.core.domain import entities, ids

RD = ids.new_id('route_decision')


class _Tx:
    def __init__(self):
        self.inserted = []
        self.row = SimpleNamespace(entity=SimpleNamespace(
            outcome=None, subject=SimpleNamespace(kind='archeus_call'),
            account_id=ids.new_id('account'),
            account_ref=None, purpose='knowledge_extraction', workspace_id=None,
            project_id=None))

    def get(self, cls, entity_id):
        return self.row

    def update(self, cls, entity_id, fields, actor):
        pass

    def insert(self, entity, actor):
        self.inserted.append(entity)

    def append(self, event):
        pass


@pytest.fixture(autouse=True)
def _no_event(monkeypatch):
    monkeypatch.setattr(calls, 'new_event', lambda *a, **k: None)


def test_a_call_that_never_spawned_still_records_the_figures_it_was_given():
    tx = _Tx()
    calls.end_call(tx, actor='actor-1', route_decision_id=RD,
                   outcome={'state': 'failed'}, usage={'tokens_in': 5}, spawned=False)
    (led,) = tx.inserted
    assert isinstance(led, entities.UsageLedger)
    assert (led.tokens_in, led.basis) == (5, 'partial')


def test_a_call_that_never_spawned_with_no_figures_counts_as_no_call():
    tx = _Tx()
    calls.end_call(tx, actor='actor-1', route_decision_id=RD,
                   outcome={'state': 'failed'}, usage=None, spawned=False)
    assert tx.inserted == []


def test_a_call_that_never_spawned_with_an_empty_usage_block_is_still_no_call():
    tx = _Tx()
    calls.end_call(tx, actor='actor-1', route_decision_id=RD,
                   outcome={'state': 'gated'}, usage={}, spawned=False)
    calls.end_call(tx, actor='actor-1', route_decision_id=RD,
                   outcome={'state': 'unavailable'},
                   usage={'tokens_in': None, 'tokens_out': None}, spawned=False)
    assert tx.inserted == []
