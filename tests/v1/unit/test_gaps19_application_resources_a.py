"""T-1612 (resources.py 590-600): `record_call_route`, an own call's decision taken and
committed in one transaction. Covered here: the `now` it hands the ledger refresh,
that the decision is routed and recorded over the refreshed snapshot, and the
identity fields it forwards to `record_route`. A real database under the test's
ARCHEUS_HOME; `refresh_ledgers` and `record_route` are spied on through the module
and call through to the real functions. The snapshot has no accounts, so the router
decides on nothing and the test does not depend on any account's state.
"""

from archeus.core.application import resources
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

NOW = 1770000000.0
ACTOR = Ref('user_device', ids.new_id('principal'))
WS = ids.GLOBAL_WORKSPACE


def _snap(marker=None):
    snap = {'now': '2026-02-02T02:40:00Z', 'accounts': [], 'harnesses': [], 'terms': {}}
    if marker:
        snap['marker'] = marker
    return snap


def _requirements():
    return {'subject': 'archeus_call', 'purpose': 'brain', 'max_run_s': 0}


def _record(db, **kw):
    args = dict(actor=ACTOR, purpose='brain', source={'kind': 'mission', 'id': 'msn_1'},
                workspace_id=WS, project_id=None, requirements=_requirements(),
                snapshot=_snap(), now=NOW)
    args.update(kw)
    return db.writer.execute(resources.record_call_route, args)


def _route_row(db, rd_id):
    with db.read() as r:
        return rows.get(r, entities.RouteDecision, rd_id).entity


def test_record_call_route_hands_the_given_now_to_the_ledger_refresh(monkeypatch):
    db = Database.open()
    seen = []
    real = resources.refresh_ledgers
    monkeypatch.setattr(resources, 'refresh_ledgers',
                        lambda conn, snap, now: (seen.append(now), real(conn, snap, now))[1])
    try:
        _record(db)
        assert seen == [NOW]
    finally:
        db.close()


def test_the_decision_is_routed_and_recorded_over_the_refreshed_snapshot(monkeypatch):
    db = Database.open()
    real = resources.refresh_ledgers
    monkeypatch.setattr(resources, 'refresh_ledgers',
                        lambda conn, snap, now: real(conn, dict(snap, marker='fresh'), now))
    try:
        got = _record(db)
        assert got['snapshot']['marker'] == 'fresh'
        assert _route_row(db, got['route_decision_id']).input_snapshot['marker'] == 'fresh'
    finally:
        db.close()


def test_record_call_route_forwards_its_identity_fields_to_record_route(monkeypatch):
    db = Database.open()
    calls = []
    real = resources.record_route

    def spy(tx, **kw):
        calls.append(kw)
        return real(tx, **kw)
    monkeypatch.setattr(resources, 'record_route', spy)
    try:
        ctx = ids.new_id('context_package')
        got = _record(db, project_id=None, context_package_id=ctx)
        (kw,) = calls
        assert kw['purpose'] == 'brain' and kw['workspace_id'] == WS
        assert kw['project_id'] is None and kw['context_package_id'] == ctx
        assert kw['source'] == Ref('mission', 'msn_1')
        assert kw['subject'] == Ref('archeus_call', 'brain')
        assert kw['requirements'] == _requirements()
        assert _route_row(db, got['route_decision_id']).purpose == 'brain'
    finally:
        db.close()
