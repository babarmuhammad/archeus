"""T-3252: `latest_route_decision` still reads every row of `route_decisions`.

Migration 0019 added the indexed `source_kind`/`source_id` columns to
`route_decisions` for one stated reason - its own header comment
(archeus/infra/db/migrations/0019_route_decision_source.sql:2-3) reads *"so `why`
and the latest-decision lookup reach a decision by its source without decoding
every row"* - and `rows._indexed` (archeus/infra/db/rows.py:97-102) keeps those
two columns current on every write. The reader never uses them:
`queries.latest_route_decision` (archeus/core/application/queries.py:328-337)
is still `SELECT * FROM route_decisions ORDER BY rowid DESC` with the source
test done in Python after the decode, so the one query that answers `why <id>`
and `latest=1` decodes every decision the table holds, newest first. Compare
the two "latest route for this task" readers that DO use their indexed column:
archeus/core/application/resources.py:560 and :594
(`WHERE task_id = ? ORDER BY rowid DESC LIMIT 1`, backed by
`route_decisions_by_task`, 0009_resources.sql:56).

These are the red tests the follow-up SQL-narrowing card is gated on; this card
edits no source file. Probes 1 and 2 carry `xfail(strict=True)` pending that
narrowing (the reason names queries.py:333): an unexpectedly-passing strict
xfail means the defect is already fixed and the marker comes off, never the
test. Probes 3 and 4 and the two controls are green today and must stay green
after that card - they are what an over-narrow `WHERE source_id = ?` shortcut,
or a "skip the row that will not decode" shortcut, would quietly break.

The rig (the `db` fixture over `Database.open()` under `archeus_home`, the
`put` writer, the mission/plan/task trio) is the one from
tests/v1/unit/test_outcomes_cache.py, reused as-is by
tests/v1/unit/test_gaps3_core_application_outcomes.py:48; the `RouteDecision`
field shapes come from tests/v1/unit/test_gaps_core_application_trace.py:386-387
(`subject=Ref('task', tid), source=Ref('mission', mid)`) and
tests/v1/unit/test_gaps_core_planning_worker.py:175-179. The database is a temp
file under `tmp_path`; no process, thread, sleep or network anywhere.
"""

import pytest

from archeus.core.application import queries
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

from .test_outcomes_cache import ACTOR, put

STAMP = '2026-10-30T00:00:00Z'


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


def trio(db, mid=None, tid=None):
    """A real mission/plan/task trio (the FK targets route_decisions' promoted
    columns must name): the same trio `test_outcomes_cache.task` builds, with
    caller-chosen ids so a probe can name the mission or task it asks about."""
    mid = mid or ids.new_id('mission')
    tid = tid or ids.new_id('task')
    pid = ids.new_id('plan')
    put(db, entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                             objective='o', state='EXECUTING'),
        entities.Plan(id=pid, mission_id=mid, plan_version=1, state='APPROVED'),
        entities.Task(id=tid, plan_id=pid, mission_id=mid, key=tid, title='T',
                      kind='code_change'))
    return mid, tid


def place(db, **fields):
    """One well-formed RouteDecision row, written the normal way (so
    rows._indexed keeps its 0019 columns current). Returns its id."""
    rid = ids.new_id('route_decision')
    put(db, entities.RouteDecision(id=rid, **fields))
    return rid


def place_raw(db, body, *, task_id=None, mission_id=None):
    """A route_decisions row straight through SQL: the eight NOT NULL/metadata
    columns of 0005_knowledge.sql:50-60 with a body no decoder can read, plus
    the nullable FK columns of 0009_resources.sql:54-55 when named. Returns its id."""
    rid = ids.new_id('route_decision')

    def run(tx, **_):
        tx.execute('INSERT INTO route_decisions (id, purpose, version, created_at, updated_at,'
                   ' created_by, updated_by, body, task_id, mission_id)'
                   ' VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?)',
                   (rid, None, STAMP, STAMP, ACTOR.id, ACTOR.id, body, task_id, mission_id))
    db.writer.execute(run, {})
    return rid


def latest(db, source_id, **kw):
    with db.read() as conn:
        return queries.latest_route_decision(conn, source_id, **kw)


@pytest.mark.xfail(strict=True, reason='Q206: queries.py:333 decodes every row, so an '
                                       'undecodable row anywhere raises for every source')
def test_a_corrupt_decision_for_another_source_does_not_break_a_lookup(db):
    """One good decision about t-target plus a NEWER junk row for another source
    whose body is not JSON: the good decision is the only correct answer, and an
    unrelated row cannot be allowed to raise for it: rows.decode (rows.py:117-120)
    lets the JSONDecodeError of that newer row escape the scan and the call
    raises."""
    m_own, t_target = trio(db)
    m_other, t_other = trio(db)                    # the good row's FK columns name others
    good = place(db, subject=Ref('task', t_target), mission_id=m_other, task_id=t_other,
                 source=Ref('mission', m_other))
    place_raw(db, 'not json')                      # newer, nobody's business but its own
    got = latest(db, t_target)
    assert got is not None
    assert got['id'] == good
    assert got['subject'] == {'kind': 'task', 'id': t_target}
    assert got['source'] == {'kind': 'mission', 'id': m_other}


@pytest.mark.xfail(strict=True, reason='Q206: queries.py:333 has no source WHERE clause, so '
                                       'the newest-first scan decodes the four unrelated rows '
                                       'before the one it answers (5 decodes, not 1)')
def test_the_lookup_does_not_decode_decisions_it_cannot_answer(db, monkeypatch):
    """The number the SQL narrowing must bring to 1: decodes of RouteDecision
    during one lookup. The match is inserted FIRST so the newest-first scan
    meets the four rows that match nothing under any column (task_id,
    mission_id, source_id all distinct from the asked id and from each other)
    before it. Plan-independent: this counts calls to rows.decode, not an
    EXPLAIN string."""
    m_own, t_target = trio(db)
    own = place(db, subject=Ref('task', t_target), mission_id=m_own, task_id=t_target,
                source=Ref('mission', m_own))
    for _ in range(4):
        mid, tid = trio(db)
        place(db, subject=Ref('task', tid), mission_id=mid, task_id=tid,
              source=Ref('mission', mid))
    real, calls = rows.decode, []

    def counted(cls, record):
        if cls is entities.RouteDecision:
            calls.append(record['id'])
        return real(cls, record)

    with db.read() as conn:
        # warm the (rowid, id) cache resources._decision_homes keeps, on a call
        # that reaches its match (so the homes were built): the count below then
        # measures the lookup's own decode loop, which is the defect, not the
        # separate full-listing that homes building does behind it
        queries.latest_route_decision(conn, m_own)
        monkeypatch.setattr(rows, 'decode', counted)
        got = queries.latest_route_decision(conn, t_target)
    assert got is not None and got['id'] == own
    assert calls == [own]                          # today: the four junk rows first, then own


def test_a_decision_is_found_by_its_subject_as_well_as_its_source(db):
    """The guard against an over-narrow fix: a mission-routing decision
    (subject=task, source=mission, the shape at
    test_gaps_core_planning_worker.py:175-179) is the latest answer for BOTH
    its subject id and its source id, and a decision with no source at all is
    still found for its subject. A `WHERE source_id = ?` shortcut fails here."""
    m_own, t_target = trio(db)
    by_task = place(db, subject=Ref('task', t_target), mission_id=m_own, task_id=t_target,
                    source=Ref('mission', m_own))
    got = latest(db, t_target)                     # by its subject
    assert got is not None and got['id'] == by_task
    assert got['subject'] == {'kind': 'task', 'id': t_target}
    assert got['source'] == {'kind': 'mission', 'id': m_own}
    got = latest(db, m_own)                        # the SAME decision, by its source
    assert got is not None and got['id'] == by_task
    by_mission = place(db, subject=Ref('mission', m_own), mission_id=m_own)   # source=None
    got = latest(db, m_own)
    assert got is not None and got['id'] == by_mission
    assert got['subject'] == {'kind': 'mission', 'id': m_own}
    assert got['source'] is None
    assert latest(db, t_target)['id'] == by_task   # the newer row is not about the task


def test_the_strict_read_still_raises_for_the_decision_it_was_asked_for(db):
    """queries.py:330-331 is a contract: "a 'latest' lookup reads strictly: an
    unreadable decision raises rather than an older one standing in for it".
    The undecodable row IS the decision for t-target (its 0009 task_id column
    names the task), so the call raises ValueError (rows.decode's json.loads)
    instead of returning None or an older row: a fix may not quietly drop this
    by skipping rows it cannot decode."""
    m_own, t_target = trio(db)
    place_raw(db, 'not json', task_id=t_target, mission_id=m_own)
    with pytest.raises(ValueError):
        latest(db, t_target)


def test_the_purpose_filter_still_narrows_the_latest_read(db):
    """Green control: `WHERE purpose = ? ` (queries.py:332) stays part of the
    lookup. The newest decision overall is the review one; asked for the
    planner purpose the lookup must still answer the older planner row, never
    the newer row of another purpose. (What the HTTP layer does with purpose is
    owned by tests/v1/integration/test_routing_http.py:256-272; not repeated here.)"""
    m_own, t_target = trio(db)
    about = {'mission_id': m_own, 'task_id': t_target, 'source': Ref('mission', m_own)}
    planned = place(db, subject=Ref('task', t_target), purpose='planner', **about)
    reviewed = place(db, subject=Ref('task', t_target), purpose='review', **about)
    assert latest(db, t_target)['id'] == reviewed            # newest, unfiltered
    assert latest(db, t_target, purpose='planner')['id'] == planned
    assert latest(db, m_own, purpose='review')['id'] == reviewed


def test_an_unknown_source_id_returns_none_rather_than_raising(db):
    """Green control: with every row decodable and none about the asked id, the
    lookup answers None - it does not invent a row and does not raise."""
    m_own, t_target = trio(db)
    place(db, subject=Ref('task', t_target), mission_id=m_own, task_id=t_target,
          source=Ref('mission', m_own))
    assert latest(db, ids.new_id('task')) is None
