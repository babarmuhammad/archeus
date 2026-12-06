from types import SimpleNamespace

from archeus.core.application import authorization
from archeus.core.policy import worker


def test_an_approval_without_an_expiry_is_never_due(monkeypatch):
    row = SimpleNamespace(entity=SimpleNamespace(expires_at=None, state='PENDING', kind='action'))
    monkeypatch.setattr(authorization, '_expirable', lambda conn: [row])
    assert worker.Expiry(None, actor='policy')._due(None) == []
