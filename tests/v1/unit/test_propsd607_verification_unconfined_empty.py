"""T-3478: `verification.unconfined()` must not answer True for a mission with no
prepared execution at all (T-9602 finding 5, verification.py:115-117).

`return all(... for r in _where(conn, entities.Execution, mission_id=mission_id)
if r.entity.process_seq >= 1)` is `all([])` when the mission has no Execution
row, so "no provenance ever recorded" reads as "provably safe to run a command
check unconfined": the consumer `start` (verification.py:209-215,
`guarded = not unconfined(tx.conn, m.id)`) would let a non-`generic_human`
verifier escape the A6 confined path on a mission whose executions were never
prepared. The docstring promises the fail-closed reading ("True and unknown
(None) are guarded"); the empty set is the third unknown and is not guarded.

Fixtures follow tests/v1/unit/test_gaps_core_application_verification.py:40-45,
199-207: Database.open() on the test's own ARCHEUS_HOME (the `archeus_home`
autouse fixture of tests/v1/conftest.py), rows through db.writer, reads through
db.read() the way the queries-side tests take their conn. Nothing spawns a
process, touches git or reads the network.
"""

import pytest

from archeus.core.application import verification as V
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database

HEAD = 'c' * 40  # the mission branch head, as recorded


def who(kind='user_device'):
    """A principal of *kind*: the only thing a caller may claim to be."""
    return Ref(kind, ids.new_id('principal'))


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


# ── seeding: one transaction per row, no command and no process ─────────────


def _mission(db, actor):
    """A VERIFYING mission of its own, in the shape `start`'s mission-subject
    branch accepts (mission_open, criterion bound, revision == integration_head),
    with the plan and one task its rows must point at — and, unlike the seeded
    missions of test_gaps_core_application_verification, carrying NO Execution
    row at all: its provenance was never established."""
    mid, pid, tid = (ids.new_id(k) for k in ('mission', 'plan', 'task'))
    m = entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                         objective='o', state='VERIFYING', integration_head=HEAD,
                         success_criteria=({'text': 'it works', 'check': 'automatic'},))
    p = entities.Plan(id=pid, mission_id=mid, state='APPROVED', plan_version=1)
    t = entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t1', title='T',
                      kind='code_change', state='VERIFYING',
                      acceptance=({'text': 'it works', 'check': 'automatic'},))

    def run(tx, **_):
        for row in (m, p, t):
            tx.insert(row, actor=actor)
        tx.append(new_event('mission.created', Ref('mission', mid), actor,
                           payload={'fields': []}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return {'mid': mid, 'pid': pid, 'tid': tid}


def _prepared(db, actor, w, *, isolated, process_seq):
    """One Execution row of the mission, with the field set of
    test_gaps_core_execution_output.py's `_exe()` plus the two fields
    `unconfined` reads: the isolation decision and the process generation."""
    eid = ids.new_id('execution')
    e = entities.Execution(id=eid, task_id=w['tid'], mission_id=w['mid'],
                           plan_id=w['pid'], harness_id='fake', pid=4242,
                           create_time=1.0, isolated=isolated, process_seq=process_seq)

    def run(tx, **_):
        tx.insert(e, actor=actor)
        tx.append(new_event('execution.prepared', Ref('execution', eid), actor,
                           payload={'process_seq': process_seq, 'workdir': None,
                                    'branch': None}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return eid


def _answer(db, mid):
    """What `start` consults, on the same plain read conn the queries-side
    tests take (verification.py:209: `guarded = not unconfined(tx.conn, m.id)`)."""
    with db.read() as conn:
        return V.unconfined(conn, mid)


# ── the pin: no prepared execution is not a proven-safe mission ─────────────


def test_an_undecided_provenance_guards_instead_of_passing(db):
    """verification.py:115-117 against a database holding NO Execution row for
    the mission: the fail-closed reading the function's own docstring promises
    ("True and unknown (None) are guarded") answers False. Today all([]) answers
    True, so this row is red on the old code."""
    actor = who()
    w = _mission(db, actor)
    assert _answer(db, w['mid']) is False


# ── the controls: what must NOT change when the empty case is fixed ─────────


def test_exactly_ordinary_prepares_the_unconfined_answer(db):
    """One prepared execution recorded exactly not isolated (isolated=False,
    process_seq=1): the A6 answer is True — integration/test_verification.py:666
    pins the same reading end-to-end, and an honest fix of the empty case keeps
    this green."""
    actor = who()
    w = _mission(db, actor)
    _prepared(db, actor, w, isolated=False, process_seq=1)
    assert _answer(db, w['mid']) is True


def test_an_isolated_or_undecided_attempt_guards(db):
    """The same row known isolated (True) or unknown (None), both prepared
    (process_seq=1): False for both, today and after the fix — the guarded
    reading integration/test_verification.py:672,675 and :687-698 already pin."""
    # Deliberately NOT pinned: a mission whose only rows carry process_seq=0 —
    # that case today answers True (never-prepared rows are filtered out) and an
    # honest fix answers False, so pinning it here would bake in the fail-open.
    actor = who()
    known = _mission(db, actor)
    _prepared(db, actor, known, isolated=True, process_seq=1)
    assert _answer(db, known['mid']) is False
    unknown = _mission(db, actor)
    _prepared(db, actor, unknown, isolated=None, process_seq=1)
    assert _answer(db, unknown['mid']) is False
