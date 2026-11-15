"""T-1943 (P20 probe card): edge probes for archeus/core/application/commands.py,
outcomes.py and work.py. Refusals that must write nothing, bool and non-int values
where an int is meant, numeric values the store cannot hold, unhashable and blank
plan labels, dependency cycles and self-dependencies, moves the state machine must
refuse, outcomes for an execution that is not there, and a PIN proof that cannot
be encoded.

Passing probes pin edge behaviour that is already right. Each strict xfail names a
source defect at file:line; the existing tests of these modules are listed where
they cover the same branch, and those are not repeated here.

Real database on the test's own ARCHEUS_HOME (autouse fixture of tests/v1/conftest.py),
real writer, real mission and task machines under the allow-all policy. No process,
no socket, no clock. outcomes is read through monkeypatched rows, as its siblings do.
"""

from types import SimpleNamespace

import pytest

from archeus.core import ports
from archeus.core.application import commands, lifecycle, outcomes
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows
from v1.unit.test_gaps_core_application_work import AUTO, Rig, task

ACTOR = Ref('system', ids.new_id('principal'))
MISSIONS = commands.Missions(policy=ports.AllowAllPolicy())


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


@pytest.fixture
def r(db):
    return Rig(db)


def _mission_in(db, state=None):
    m = entities.Mission(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                         title='M', objective='o', origin='api', state=state)

    def run(tx, **_):
        tx.insert(m, actor=ACTOR)
        tx.append(new_event('mission.created', Ref('mission', m.id), ACTOR,
                            payload={'title': 'M'}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return m.id


def _row(db, cls, entity_id):
    with db.read() as c:
        return rows.get(c, cls, entity_id)


def _all(db, cls):
    with db.read() as c:
        return [x.entity for x in rows.where(c, cls)]


def _running(r):
    """A mission EXECUTING with its one task dispatched and its process reported."""
    mid = r.mission()
    r.propose(mid, task('t1', 'read'))
    r.executing(mid)
    eid = r.do(r.work.dispatch_task, task_id=r.task(mid).id)['execution_id']
    r.do(r.work.record_spawn, execution_id=eid, pid=4242, create_time=1.0)
    return mid, eid


# ── commands: what a caller may create ──────────────────────────────────────

@pytest.mark.parametrize('title', [None, '', '   ', 7], ids=['none', 'empty', 'blank', 'int'])
def test_create_mission_refuses_a_title_that_is_not_text_and_stores_nothing(db, title):
    """entities.Mission `_TEXT`: a title is a non-empty str. Refused before the insert,
    so no mission row and no `mission.created` event exist afterwards."""
    with pytest.raises(ValueError, match='title'):
        db.writer.execute(commands.create_mission,
                          dict(actor=ACTOR, title=title, objective='o'))
    assert _all(db, entities.Mission) == []
    with db.read() as c:
        assert c.execute("SELECT COUNT(*) FROM events WHERE type = 'mission.created'").fetchone()[0] == 0


@pytest.mark.parametrize('bad', [True, -1, 2.0], ids=['bool', 'negative', 'float'])
def test_create_mission_refuses_a_replan_budget_that_is_not_a_non_negative_int(db, bad):
    """entities.Mission `_NONNEG`: the check excludes bool, so `max_replans=True` is
    refused, not read as one replan."""
    with pytest.raises(ValueError, match='max_replans'):
        db.writer.execute(commands.create_mission,
                          dict(actor=ACTOR, title='M', objective='o', max_replans=bad))
    assert _all(db, entities.Mission) == []


def test_create_mission_refuses_an_origin_outside_the_known_set(db):
    with pytest.raises(ValueError, match='origin'):
        db.writer.execute(commands.create_mission,
                          dict(actor=ACTOR, title='M', objective='o', origin='stolen'))
    assert _all(db, entities.Mission) == []


# ── commands: numbers the store cannot hold ─────────────────────────────────

def test_a_priority_too_big_for_a_machine_int_is_stored_exactly(db):
    """commands.py:459 passes any int through, and the row keeps it exactly: no float
    coercion, no truncation, so 10**400 reads back as itself and orders above 10**3."""
    mid = _mission_in(db)
    db.writer.execute(MISSIONS.reprioritise,
                      dict(actor=ACTOR, mission_id=mid, priority=10 ** 400))
    got = _row(db, entities.Mission, mid).entity.priority
    assert got == 10 ** 400 and isinstance(got, int) and got > 10 ** 3


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason="commands.py:533 `expected_version != row.version`: True == 1, so a bool "
                          "expected_version passes the stale-version check; advance then answers as "
                          "if the caller had sent version 1")
def test_advance_refuses_a_bool_expected_version(db):
    mid = _mission_in(db)
    with pytest.raises((lifecycle.VersionConflict, ValueError)):
        db.writer.execute(MISSIONS.advance,
                          dict(actor=ACTOR, mission_id=mid, expected_version=True))


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason="lifecycle.py:104 `expected_version != row.version`, reached from "
                          "commands.py:418-422 Missions.pause: True == 1, so a bool version passes "
                          "the check and the mission is paused")
def test_pause_refuses_a_bool_expected_version(db):
    mid = _mission_in(db, state='EXECUTING')
    with pytest.raises((lifecycle.VersionConflict, ValueError)):
        db.writer.execute(MISSIONS.pause,
                          dict(actor=ACTOR, mission_id=mid, expected_version=True))
    assert _row(db, entities.Mission, mid).entity.state == 'EXECUTING'


# ── commands: the PIN proof ─────────────────────────────────────────────────

def test_a_pin_proof_is_matched_exactly_and_a_trailing_newline_is_another_pin():
    """pin_matches compares the whole proof: the same digits with a newline are a
    different PIN, and the right PIN still matches."""
    record = commands.hash_pin('1234')
    assert commands.pin_matches(record, '1234') is True
    assert commands.pin_matches(record, '1234\n') is False
    assert commands.pin_matches(record, '') is False


@pytest.mark.xfail(strict=True, raises=UnicodeEncodeError,
               reason="commands.py:113 `pin.encode('utf-8')`: a lone surrogate, which JSON "
                      "decodes into a str, raises UnicodeEncodeError where a non-matching proof "
                      "must answer False (the HTTP thread then fails instead of refusing)")
def test_a_pin_proof_with_a_lone_surrogate_does_not_match_and_does_not_raise():
    assert commands.pin_matches(commands.hash_pin('1234'), '\ud800') is False


# ── commands: moves the state machine must refuse ───────────────────────────

def test_cancel_of_a_completed_mission_is_refused_and_changes_nothing(db):
    mid = _mission_in(db, state='COMPLETED')
    before = _row(db, entities.Mission, mid).version
    with pytest.raises(lifecycle.IllegalTrigger):
        db.writer.execute(MISSIONS.cancel, dict(actor=ACTOR, mission_id=mid))
    row = _row(db, entities.Mission, mid)
    assert (row.entity.state, row.version) == ('COMPLETED', before)


def test_a_dispatch_outside_an_executing_mission_is_refused_and_writes_nothing(r):
    mid = r.mission()
    r.propose(mid, task('t1', 'read'))
    t = r.task(mid)
    head = r.head()
    assert r.m(mid).state != 'EXECUTING'
    with pytest.raises(lifecycle.IllegalTrigger, match='not EXECUTING'):
        r.do(r.work.dispatch_task, task_id=t.id)
    assert r.head() == head
    assert r.all(entities.Execution) == []
    assert r.row(entities.Task, t.id).entity.state == 'PENDING'


def test_a_spawn_reported_after_the_end_is_refused_and_changes_nothing(r):
    _mid, eid = _running(r)
    r.do(r.work.record_exit, execution_id=eid, exit_reason='ok', exit_code=0)
    before = r.row(entities.Execution, eid).version
    with pytest.raises(lifecycle.IllegalTrigger):
        r.do(r.work.record_spawn, execution_id=eid, pid=4243, create_time=2.0)
    e = r.row(entities.Execution, eid)
    assert (e.entity.state, e.version) == ('ENDED_OK', before)


# ── outcomes recorded for an execution that is not there ────────────────────

def test_an_end_for_an_execution_that_is_not_there_is_refused_and_writes_nothing(r):
    head = r.head()
    with pytest.raises(lifecycle.NotFound):
        r.do(r.work.record_exit, execution_id=ids.new_id('execution'), exit_reason='ok',
             exit_code=0)
    assert r.head() == head


def test_an_ok_end_is_a_clean_exit_whatever_exit_code_it_was_given(r):
    """work.py:400: `exit_reason='ok'` records exit 0 whatever `exit_code` says."""
    _mid, eid = _running(r)
    r.do(r.work.record_exit, execution_id=eid, exit_reason='ok', exit_code='boom')
    e = r.row(entities.Execution, eid).entity
    assert (e.state, e.exit_code) == ('ENDED_OK', 0)


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception,
                   reason="work.py:400 `code = ... exit_code if exit_code not in (0, None) else 1`: "
                          "an error end keeps any value it is given, so a str is stored as the "
                          "exit code; Execution.exit_code is `int` (entities.py:1012) and nothing "
                          "checks it")
def test_an_error_end_refuses_an_exit_code_that_is_a_str(r):
    _mid, eid = _running(r)
    with pytest.raises(ValueError):
        r.do(r.work.record_exit, execution_id=eid, exit_reason='error', exit_code='boom')
    assert r.row(entities.Execution, eid).entity.state == 'STARTING'


@pytest.mark.parametrize('bad', [float('nan'), float('inf')], ids=['nan', 'inf'])
def test_an_error_end_refuses_a_non_finite_exit_code_and_stays_running(r, bad):
    """The store encodes the record as JSON, which refuses NaN and infinity: the end is
    refused with ValueError and the execution is still STARTING."""
    _mid, eid = _running(r)
    with pytest.raises(ValueError):
        r.do(r.work.record_exit, execution_id=eid, exit_reason='error', exit_code=bad)
    assert r.row(entities.Execution, eid).entity.state == 'STARTING'


# ── work items: cycles, self-dependencies, labels, numbers ──────────────────

PLAN_REFUSALS = {
    'self': [task('t1', 'read', depends_on=['t1'])],
    'unknown': [task('t1', 'read', depends_on=['t9'])],
    'cycle3': [task('t1', 'read', depends_on=['t3']), task('t2', 'read', depends_on=['t1']),
               task('t3', 'read', depends_on=['t2'])],
    'repeat': [task('t1', 'read'), task('t1', 'read')],
    'blank': [task('  ', 'read')],
    'string-dep': [task('t1', 'read'), task('t2', 'read', depends_on='t1')],
}


@pytest.mark.parametrize('case', sorted(PLAN_REFUSALS))
def test_a_plan_with_a_self_or_cyclic_or_unknown_dependency_writes_nothing(r, case):
    """work.py:169-171 refuses it through validate.problems before any row exists.
    A string dependency is split into characters and refused as unknown labels."""
    mid = r.mission()
    with pytest.raises(ValueError, match='not valid'):
        r.propose(mid, plan={'summary': 's', 'tasks': PLAN_REFUSALS[case],
                             'success_criteria': [AUTO]})
    assert r.all(entities.Plan) == [] and r.all(entities.Task) == []
    assert r.m(mid).state == 'REASONING'


@pytest.mark.parametrize('bad', [10 ** 400, float('nan'), float('inf'), True],
                         ids=['huge', 'nan', 'inf', 'bool'])
def test_a_task_estimate_outside_one_to_five_is_refused_whatever_its_type(r, bad):
    """validate.py estimate check: a bool, NaN, infinity or a 400-digit int is refused by
    comparison and type, never by math that could overflow."""
    mid = r.mission()
    with pytest.raises(ValueError, match='not valid'):
        r.propose(mid, task('t1', 'read', estimate=bad))
    assert r.all(entities.Plan) == [] and r.all(entities.Task) == []


@pytest.mark.xfail(strict=True, raises=TypeError,
               reason="validate.py:192 `known = set(keys)`: a list label (planner output) is "
                      "unhashable and raises TypeError out of work.py:169 instead of the 'not "
                      "valid' refusal")
def test_a_plan_whose_label_is_a_list_is_refused_as_not_valid(r):
    mid = r.mission()
    with pytest.raises(ValueError, match='not valid'):
        r.propose(mid, plan={'summary': 's', 'tasks': [task(['t1'], 'read')],
                             'success_criteria': [AUTO]})
    assert r.all(entities.Plan) == []


# ── outcomes: a finding means the same thing however it is broken into lines ─

def _fake_rows(monkeypatch, **tables):
    def where(conn, cls, **eq):
        return [SimpleNamespace(entity=e) for e in tables.get(cls.__name__, ())
                if all(getattr(e, k) == v for k, v in eq.items())]

    monkeypatch.setattr(outcomes.rows, 'where', where)
    monkeypatch.setattr(outcomes.rows, 'get', lambda conn, cls, id_: None)


def _review(mission_id, risks):
    return SimpleNamespace(mission_id=mission_id, risks=risks, requirements_missing=(),
                           regressions=())


def test_a_finding_split_by_newlines_or_tabs_is_the_same_finding(monkeypatch):
    """outcomes._finding_key collapses every run of whitespace, so a newline inside a
    finding cannot start a second finding or split the count across two keys."""
    missions = [SimpleNamespace(id=m, project_id='p') for m in ('m1', 'm2', 'm3')]
    _fake_rows(monkeypatch, Mission=missions, Review=[
        _review('m1', ('Risk one\n\nRisk two',)),
        _review('m2', ('risk one\trisk two\r\n',)),
        _review('m3', ('RISK ONE  risk two',)),
    ])
    assert outcomes.recurring_findings(None, 'p') == [{
        'finding': 'Risk one\n\nRisk two', 'key': 'risk one risk two',
        'missions': ['m1', 'm2', 'm3']}]
