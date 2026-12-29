"""fyq1569 (Q302 A, triage T-2763 row 2): a failed start whose stamp the clock wrote out of
window is placed at the transaction time (tx.now), not at its creation, so it counts as
"just failed" in the 600 s spawn-breaker window. Q200 A (count and log) still holds.
"""

import logging
import time

from archeus.core.application import executions as X, resources
from archeus.core.domain import entities
from v1.integration.test_policy import task
from test_fyq1511_breaker_stamps import BAD, _no_popen, db, x  # noqa: F401  (fixtures)

#: an old creation stamp, far outside the 600 s window
OLD = '2000-01-01T00:00:00.000Z'


def test_an_unreadable_failure_stamp_counts_as_now_and_trips_the_breaker(x, monkeypatch, caplog):
    _no_popen(monkeypatch)
    mid = x.ready(*(task('t%d' % i, 'write_repo') for i in range(1, 3)))
    x.drive(mid, lambda: len(x.all(entities.Execution)) == 2)
    monkeypatch.setattr(X, '_now_iso', lambda: BAD)           # the third failure's stamp is refused
    mid3 = x.ready(task('t3', 'write_repo'))
    x.drive(mid3, lambda: len(x.all(entities.Execution)) == 3)
    (bad,) = [r for r in x.all(entities.Execution) if r.ended_at == BAD]
    # its creation is two hours before the three failures: the old back-dating would drop it
    def back_date(tx, actor):
        tx.conn.execute('UPDATE executions SET created_at = ? WHERE id = ?', (OLD, bad.id))
    x.do(back_date)
    with caplog.at_level(logging.WARNING, logger='archeus.core'), x.db.read() as r:
        b = resources.breaker(r, 'fake', time.time())
    assert b and b['state'] == 'open', b
    assert bad.id in caplog.text
