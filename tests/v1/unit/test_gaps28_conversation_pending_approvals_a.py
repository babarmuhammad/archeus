"""T-3182: `_pending_approvals` (conversation.py:165-167) decoded the WHOLE
approvals table on every conversation context:

    return [r.entity for r in tx.where(entities.Approval) if r.entity.state == 'PENDING'
            and (mission_id is None or r.entity.mission_id == mission_id)]

`tx.where(entities.Approval)` with no keyword filters asks SQLite for every row
of the table and JSON-decodes all of it — every approval ever decided stays in
that scan forever — while both filter columns are promoted SQL columns
(`state` is the entity's `_STATE` column, `mission_id` a promoted ref, and
rows._select already raises LookupError for non-column kwargs). It runs inside
the writer command that builds the conversation context (apply_control,
conversation.py:238), so a busy board pays a full approvals decode per posted
message.

The fix pushes both equalities into the query and keeps the Python predicate as
the final arbiter.

The fake tx records `where(cls, **eq)` as `(cls, eq)` and answers with EVERY
seeded row whatever the filter, so the predicate, not the fake, must do the
excluding. Probes:
  P1 test_the_mission_query_carries_both_equalities
     with mission_id='msn_1' the recorded Approval query carries a NON-EMPTY
     eq containing both state='PENDING' and mission_id='msn_1' — red today
     (eq == {}).
  P2 test_the_no_mission_query_still_filters_state
     with mission_id=None the query still carries state='PENDING' — red today.
  P3 test_the_python_predicate_is_the_final_arbiter
     the fake returned an unfiltered reply (a DECIDED approval of the asked
     mission, a PENDING approval of another mission); only the seeded PENDING
     approvals of the asked mission come back — green today and after.

Offline: the fake tx avoids the database entirely; no model, no process.
"""

from types import SimpleNamespace

from archeus.core.application import conversation as conv_mod
from archeus.core.domain import entities


class FakeTx:
    """The writer Tx's `where` seam: records `(cls, eq)` and returns every
    seeded row whatever the filter — an unfiltered reply, like a table scan."""

    def __init__(self, rows):
        self.rows = list(rows)
        self.queries = []

    def where(self, cls, **eq):
        self.queries.append((cls, eq))
        return list(self.rows)


def _row(id_, state, mission_id):
    return SimpleNamespace(entity=SimpleNamespace(id=id_, state=state,
                                                  mission_id=mission_id))


def _seeded():
    # two PENDING of msn_1 (the answer), one PENDING of another mission,
    # one already DECIDED of msn_1 — the last two must never come back
    return [_row('apr_1', 'PENDING', 'msn_1'),
            _row('apr_2', 'PENDING', 'msn_1'),
            _row('apr_3', 'PENDING', 'msn_2'),
            _row('apr_4', 'DECIDED', 'msn_1'),
            _row('apr_5', 'SUPERSEDED', 'msn_2')]


def _approval_queries(tx):
    return [eq for cls, eq in tx.queries if cls is entities.Approval]


def test_the_mission_query_carries_both_equalities():
    tx = FakeTx(_seeded())
    out = conv_mod._pending_approvals(tx, mission_id='msn_1')
    asks = _approval_queries(tx)
    assert asks, 'the approvals table must be read through a query, not a scan'
    assert all(eq for eq in asks), 'a no-filter Approval query decodes the whole table'
    assert all(eq.get('state') == 'PENDING' for eq in asks)
    assert any(eq.get('mission_id') == 'msn_1' for eq in asks)
    assert [e.id for e in out] == ['apr_1', 'apr_2']


def test_the_no_mission_query_still_filters_state():
    tx = FakeTx(_seeded())
    out = conv_mod._pending_approvals(tx)
    asks = _approval_queries(tx)
    assert asks, 'the approvals table must be read through a query, not a scan'
    assert all(eq for eq in asks), 'a no-filter Approval query decodes the whole table'
    assert all(eq.get('state') == 'PENDING' for eq in asks)
    assert [e.id for e in out] == ['apr_1', 'apr_2', 'apr_3']


def test_the_python_predicate_is_the_final_arbiter():
    # the fake ignored both filters and answered with the whole seed; the
    # predicate still excludes the DECIDED row of the asked mission and the
    # PENDING rows of every other mission
    tx = FakeTx(_seeded())
    out = conv_mod._pending_approvals(tx, mission_id='msn_1')
    assert [e.id for e in out] == ['apr_1', 'apr_2']
    assert all(e.state == 'PENDING' and e.mission_id == 'msn_1' for e in out)
