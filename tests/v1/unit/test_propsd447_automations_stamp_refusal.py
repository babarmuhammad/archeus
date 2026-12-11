"""T-3348: what `automations` does with a stamp the domain refuses.

`instants.instant` answers None for anything it will not accept — an unparsable
string, or a value outside its 1970-to-3000 window — and that is the contract.
The two timestamp helpers of `archeus/core/application/automations.py` (`_ago`,
`_epoch`) and the `next_run_at` predicate of `due()` never looked at that None:
the worker died on `None.timestamp()`, `_ago` on `None - timedelta`, and a
schedule whose stored `next_run_at` the domain refuses was filtered out of the
due list in silence — no event, no `waiting` reason, no log.

Each test names the branch whose removal or inversion it catches:
1. `_epoch` on an out-of-window stamp: `ValueError` naming the stamp, not the
   `AttributeError: 'NoneType' object has no attribute 'timestamp'` the worker
   would die with.
2. `_epoch`/`_ago` on an unparsable stamp: the same refusal, not the
   `TypeError: unsupported operand type(s) for -: 'NoneType' and 'timedelta'`.
3. An ENABLED schedule whose `next_run_at` the domain refuses: `due()` skips it
   and the other schedule still fires, and the schedule view says why in
   `waiting` (the reason a held schedule already carries). Run for an
   out-of-window stamp and for one that is not a time at all.
4. GREEN control: a due schedule is still listed, a future one is not — the
   refusal must not become a way to raise on every schedule.
5. GREEN control: a SUSPENDED schedule with a valid past time stays not-due —
   the refusal must not make disabled work fire.
6. GREEN control: a valid stamp gets exactly the answer the helpers always gave
   (the assertions tests/test_fyq483_rows.py:47-49 already pins).

Seam: `Database.open()` on the test's own ARCHEUS_HOME plus rows written directly
with the writer, in the style of tests/v1/unit/test_gaps10_core_application_automations_a.py.
`due()` reads one snapshot and writes nothing: no command layer, no brain, no
worker thread, no sleep, no process, no network. `now` is always an explicit
string, never `datetime.now()`. The fixtures are copied into this file; no other
new test file is imported.
"""

import pytest

from archeus.core.application import automations as A, commands
from archeus.core.domain import entities, ids, instants
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database

NOW = '2026-11-14T12:00:00.000Z'
PAST = '2026-11-14T11:00:00.000Z'
FUTURE = '2026-11-14T13:00:00.000Z'
#: refused by instants.instant: a real grammar, an instant before instants._FIRST
OUT_OF_WINDOW = '1969-12-31T23:59:59Z'
#: refused by instants.instant: not a time at all
NOT_A_TIME = 'soon'
SCHEDULE = {'kind': 'schedule', 'every': '1h'}


# `archeus_home` is the autouse fixture of tests/v1/conftest.py (every V1 test gets its own
# ARCHEUS_HOME); pytest injects it by name, so it is requested here and imported nowhere.
@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


def _automation(**kw):
    """The sibling's seed: an ENABLED event automation, overridden per test."""
    base = dict(id=ids.new_id('automation'), workspace_id=ids.new_id('workspace'), name='a',
                trigger={'kind': 'event', 'type': 'x.y'}, armed_seq=10, state='ENABLED')
    base.update(kw)
    return entities.Automation(**base)


def _insert(db, *automations):
    """Rows written straight with the writer: `entities.Automation._TYPED` types
    `next_run_at` as `'str'` only, so a stamp the domain refuses is storable."""
    actor = Ref('system', db.writer.execute(commands.register_principal, {
        'kind': 'system', 'scopes': ['system']})['id'])

    def run(tx, actor):
        for a in automations:
            tx.insert(a, actor=actor)
            tx.append(new_event('automation.created', Ref('automation', a.id), actor))
    db.writer.execute(run, {'actor': actor})


# ── the helpers: a refused stamp is refused, by name ─────────────────────────

def test_a_stamp_outside_the_window_is_refused_by_name_and_not_by_an_attribute_error():
    # automations.py _epoch/_instant: instants.instant('1969-12-31T23:59:59Z') is
    # None (before instants._FIRST); the helper must name the stamp, not die on
    # None.timestamp() the way the worker does today.
    with pytest.raises(ValueError) as e:
        A._epoch(OUT_OF_WINDOW)
    assert OUT_OF_WINDOW in str(e.value)


def test_an_unparsable_stamp_is_refused_by_name_and_not_by_a_type_error():
    # automations.py _epoch/_ago/_instant: 'soon' is refused too. Today _epoch
    # raises AttributeError and _ago TypeError:unsupported operand type(s) for -:
    # 'NoneType' and 'datetime.timedelta'. Both must name the stamp instead.
    with pytest.raises(ValueError) as e:
        A._epoch(NOT_A_TIME)
    assert NOT_A_TIME in str(e.value)
    with pytest.raises(ValueError) as e:
        A._ago(NOT_A_TIME, 60)
    assert NOT_A_TIME in str(e.value)


# ── due(): a refused next_run_at must not leave the schedule silently never-due ──

@pytest.mark.parametrize('stamp', [OUT_OF_WINDOW, NOT_A_TIME])
def test_a_schedule_with_an_unparsable_next_run_at_is_skipped_and_says_why(db, stamp):
    # decided (coordinator, T-3348): one bad row must not halt the others, so due()
    # skips it, and the schedule view carries the reason in its `waiting` field, as
    # it does for a held schedule. Today the row is filtered out with no reason.
    bad = _automation(trigger=SCHEDULE, next_run_at=stamp)
    good = _automation(trigger=SCHEDULE, next_run_at=PAST)
    _insert(db, bad, good)
    with db.read() as conn:
        assert [a.id for a in A.due(conn, NOW)] == [good.id]
        view = {v['id']: v for v in A.list_automations(conn)['automations']}
    assert stamp in view[bad.id]['waiting']
    assert view[good.id]['waiting'] is None


# ── GREEN controls: the fix must not change an answer that was already right ────

def test_a_due_schedule_is_still_listed_and_a_future_one_is_not(db):
    # automations.py due(): `at <= now_at` — the comparison for a stamp the domain
    # accepts is untouched by the refusal, and a refusal on another row must not
    # raise on the schedules that are fine.
    late = _automation(trigger=SCHEDULE, next_run_at=PAST)
    early = _automation(trigger=SCHEDULE, next_run_at=FUTURE)
    _insert(db, late, early)
    with db.read() as conn:
        assert [a.id for a in A.due(conn, NOW)] == [late.id]


def test_a_disabled_schedule_is_not_due_whatever_its_time_says(db):
    # automations.py due(): enabled(conn) (state='ENABLED' in SQL) and
    # `a.trigger.get('kind') == 'schedule'` — a SUSPENDED schedule with a valid
    # past time never reaches the predicate, so the new refusal cannot make held
    # or disabled work fire.
    held = _automation(trigger=SCHEDULE, next_run_at=PAST, state='SUSPENDED')
    event = _automation(trigger={'kind': 'event', 'type': 'x.y'}, next_run_at=PAST)
    _insert(db, held, event)
    with db.read() as conn:
        assert A.due(conn, NOW) == []


def test_the_two_helpers_still_answer_for_a_valid_stamp():
    # automations.py _epoch/_ago for the one stamp tests/test_fyq483_rows.py:47-49
    # already pins: the shared helper cannot change a legal answer.
    assert A._epoch('2026-01-01T00:00:00.5Z') == \
        instants.instant('2026-01-01T00:00:00.5Z').timestamp()
    assert A._ago('2026-01-01T00:00:00.5Z', 1) == '2025-12-31T23:59:59.500Z'
