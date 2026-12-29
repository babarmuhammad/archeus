"""T-1694: zero-denominator, empty-day, boundary and even-median probes for metrics.

Covered, not repeated here: the no-event and nothing-due worker paths, backlog order,
the once-only record, missing mission rows, plan bands, token guards and daily's
newest-first read (test_gaps_core_metrics.py). NaN and infinite costs are not probed:
UsageLedger refuses non-finite cost_usd (archeus/core/domain/entities.py:1674), so the
metrics pass never reads one from a real row.
"""

import datetime as dt
import json

import pytest

from archeus.core import metrics
from archeus.infra.db import Database

DAY = '2026-10-17'
T = DAY + 'T10:00:00.000Z'
META = {'version': 1, 'created_at': T, 'updated_at': T, 'created_by': 'p', 'updated_by': 'p'}
_SEQ = iter(range(1, 10 ** 6))


def _put(tx, *, rows):
    for table, cols in rows:
        tx.execute('INSERT INTO %s (%s) VALUES (%s)' % (table, ','.join(cols),
                                                        ','.join('?' * len(cols))),
                   list(cols.values()))


def put(db, *rows):
    db.writer.execute(_put, {'rows': list(rows)})


def mission(mid, created, state='RUNNING'):
    return 'missions', dict(META, id=mid, workspace_id='wsp', state=state, body='{}',
                            created_at=created)


def event(etype, kind, sid, to, at=T):
    return 'events', {'id': 'evt%d' % next(_SEQ), 'type': etype, 'at': at, 'actor_kind': 'system',
                      'actor_id': 'p', 'cause_chain': '[]', 'subject_kind': kind,
                      'subject_id': sid, 'workspace_id': 'wsp', 'visibility': 'user',
                      'payload': json.dumps({'to': to})}


@pytest.fixture
def db(archeus_home):                     # as in tests/v1/unit/test_gaps_core_metrics.py
    d = Database.open()
    yield d
    d.close()


def figures(db, day=DAY):
    with db.read() as conn:
        return metrics.compute(conn, day)


def test_rate_is_none_for_an_empty_denominator_and_exact_otherwise():
    assert metrics._rate(0, 0) is None
    assert metrics._rate(3, 0) is None
    assert metrics._rate(0, 4) == 0.0
    assert metrics._rate(1, 3) == 0.3333


def test_a_day_with_no_activity_has_only_none_and_empty_maps(db):
    assert figures(db) == {
        'missions_completed': 0, 'missions_failed': 0, 'median_time_to_complete_s': None,
        'approvals_per_mission': None, 'fallback_rate': None,
        'verification_failure_rate': None, 'cost_per_mission_band': {},
        'context_tokens_per_task_kind': {}}


def test_daily_with_zero_days_reads_nothing(db):
    db.writer.execute(metrics.record, {'day': DAY, 'metrics': {'missions_completed': 1}})
    with db.read() as conn:
        assert metrics.daily(conn, 0) == {'days': []}
        assert len(metrics.daily(conn, 1)['days']) == 1


def test_the_last_second_of_a_day_makes_that_day_due_only_after_midnight(db):
    put(db, event('mission.state_changed', 'mission', 'm1', 'RUNNING', at=DAY + 'T23:59:59.000Z'))
    day = dt.date.fromisoformat(DAY)
    with db.read() as conn:
        assert metrics.missing_days(conn, day) == []
        assert metrics.missing_days(conn, day + dt.timedelta(days=1)) == [DAY]


def test_verification_rate_is_zero_not_none_when_every_verdict_passed(db):
    put(db, event('verification.state_changed', 'verification', 'v1', 'PASSED'),
        event('verification.state_changed', 'verification', 'v2', 'PASSED'))
    assert figures(db)['verification_failure_rate'] == 0.0


def test_median_time_to_complete_averages_the_two_middle_missions(db):
    put(db, mission('m1', T), mission('m2', T),
        event('mission.state_changed', 'mission', 'm1', 'COMPLETED', at=DAY + 'T10:01:00.000Z'),
        event('mission.state_changed', 'mission', 'm2', 'COMPLETED', at=DAY + 'T10:03:00.000Z'))
    got = figures(db)
    assert got['missions_completed'] == 2
    assert got['median_time_to_complete_s'] == 120.0
