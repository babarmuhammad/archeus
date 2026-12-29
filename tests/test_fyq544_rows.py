from types import SimpleNamespace

from archeus.core.application import authorization as auth


def test_route_reask_with_missing_route_decision_does_not_crash(monkeypatch):
    # the re-ask looks up the RouteDecision the approval was made against; when that row
    # is gone it must come back as a superseded answer with no replacement, not a 500
    row = SimpleNamespace(entity=SimpleNamespace(
        id='ap_1', kind='route', presented={'against': {'route_decision': 'rd_gone'}}))
    tx = SimpleNamespace(conn=object(), cause=None, now=None)
    monkeypatch.setattr(auth, 'policy_version', lambda rules: 'v1')
    monkeypatch.setattr(auth, 'user_rules', lambda conn: [])
    monkeypatch.setattr(auth, '_stale', lambda a, pv, step_up: True)
    monkeypatch.setattr(auth.lifecycle, 'fire', lambda *a, **k: (row, SimpleNamespace()))
    monkeypatch.setattr(auth, 'caused_by', lambda e: None)
    monkeypatch.setattr(auth, '_answer', lambda tx, row, **k: {'state': 'superseded'})
    monkeypatch.setattr(auth.rows, 'get', lambda conn, cls, eid: None)

    out = auth._approve(tx, 'actor', None, None, row, None, None, None, None, None, None)

    assert out == {'state': 'superseded', 'replacement': None}
