"""fyq1741 (owner Q445): a review bought again because the mission was edited while it ran is
bought at most 3 times in a row for one plan; then the person is asked."""

from types import SimpleNamespace

from archeus.core.application import attention
from archeus.core.application import verification as V
from archeus.core.domain import entities
from archeus.core.verification import worker
from test_fyq1712_rows import OBJECTIONS, _no, reviewed  # noqa: F401 (fixture)
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from v1.integration import test_verification as TV


def _edit(c, mid, n):
    TV._forge(c, mid, lambda tx, actor: tx.update(entities.Mission, mid,
                                                  {'objective': 'edit %d' % n}, actor=actor))


def _state(c, mid):
    with c._core().read() as conn:
        due = ('review', mid) in c._verify.plan(conn)
        items = [i['reason_code'] for i in attention.attention(conn)['items']
                 if i['kind'] == 'mission']
    return due, items


def test_three_discarded_reviews_in_a_row_stop_the_calls_and_ask_the_person(reviewed):
    edits = []

    def during(c, mid):                 # the objection check: its review is then discarded
        edits.append(1)
        _edit(c, mid, len(edits))
    check, verdict = {'parsed': {'objections': [_no(1), _no(2)]}}, {'parsed': OBJECTIONS}
    c, mid, calls = reviewed(check, verdict, check, verdict, check, during=during)
    for n in (2, 3):
        assert c.reviews(mid) == [] and _state(c, mid) == (True, [])
        del calls[:]                    # `during` fires on the second call of a round
        c._verify._review(mid)
    assert len(edits) == 3 and c.reviews(mid) == []
    assert _state(c, mid) == (False, ['review_stopped'])
    again = worker.VerifyWorker(c._verify.db, actor=c._verify.actor,
                                missions=c._verify.missions, calls=object())
    with c._core().read() as conn:      # counted from rows: a restart forgets nothing
        assert ('review', mid) not in again.plan(conn)
        plan = V.active_plan(conn, mid)
        other = SimpleNamespace(entity=SimpleNamespace(id='pln_next'), created_at=plan.created_at)
        assert V.review_stopped(conn, mid, other) is None      # a new plan starts again
    c.review(mid, 'accept')
    assert TV._state(c, mid) == 'COMPLETED' and _state(c, mid) == (False, [])

