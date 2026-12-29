"""fyq557: an expired pending approval reports refuse_eligible, so Reject and request_changes stay open."""
from types import SimpleNamespace

from archeus.core.application import authorization, queries


def _row():
    entity = SimpleNamespace(state='PENDING', kind='plan', to_dict=lambda: {
        'id': 'ap1', 'kind': 'plan', 'state': 'PENDING', 'action_hash': 'h', 'mission_id': 'm',
        'plan_id': 'p', 'presented': {}, 'expires_at': '2000-01-01T00:00:00Z'})
    return SimpleNamespace(entity=entity, version=1, created_at='c', updated_at='u')


def test_expired_pending_approval_is_refusable_but_not_approvable(monkeypatch):
    def fake(conn, a, *, now, approve=True):
        return ('expired', 'expired at 2000') if approve else None
    monkeypatch.setattr(authorization, 'ineligible', fake)
    monkeypatch.setattr(queries, '_public_approval', lambda body, homes: body)
    out = queries.approval_view(None, _row(), now='2026-12-03T00:00:00Z', homes={})
    assert out['eligible'] is False and out['eligible_why'] == 'expired'
    assert out['refuse_eligible'] is True
