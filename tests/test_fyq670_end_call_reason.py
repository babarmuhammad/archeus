from types import SimpleNamespace

from archeus.core.application import calls
from archeus.core.domain import ids

RD = ids.new_id('route_decision')


class _Tx:
    def __init__(self):
        self.updated = []
        self.row = SimpleNamespace(entity=SimpleNamespace(
            outcome=None, subject=SimpleNamespace(kind='archeus_call'),
            account_id=ids.new_id('account'), account_ref=None,
            purpose='knowledge_extraction', workspace_id=None, project_id=None))

    def get(self, cls, entity_id):
        return self.row

    def update(self, cls, entity_id, fields, actor):
        self.updated.append(fields)

    def insert(self, entity, actor):
        pass

    def append(self, event):
        pass


def test_a_non_text_reason_is_stored_as_text_instead_of_failing_the_call(monkeypatch):
    monkeypatch.setattr(calls, 'new_event', lambda *a, **k: None)
    tx = _Tx()
    calls.end_call(tx, actor='actor-1', route_decision_id=RD,
                   outcome={'state': 'failed', 'reason': {'rc': 1}}, usage=None, spawned=False)
    (fields,) = tx.updated
    assert isinstance(fields['outcome']['reason'], str)
