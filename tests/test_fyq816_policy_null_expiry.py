from types import SimpleNamespace

from archeus.core.policy import worker


def test_an_approval_without_an_expiry_is_never_due(monkeypatch):
    row = SimpleNamespace(entity=SimpleNamespace(expires_at=None, state='PENDING', kind='action'))
    monkeypatch.setattr(worker.rows, 'where_not', lambda conn, cls, col, val: [row])
    assert worker.Expiry(None, actor='policy')._due(None) == []
