"""fyq1712: a reviewer's objections are checked before they send work back (owner Q433), and a
cancelled task counts as closed but the person accepts the result without it (owner Q438)."""

import time

import pytest

from archeus.cli.tui import screens as SC
from archeus.cli._api import endpoints
from archeus.core import engine
from archeus.core.application import attention, queries, resources
from archeus.core.domain import entities, guards
from archeus.core.verification import worker
from archeus.harnesses import base
from archeus.harnesses.fake import FakeCaller
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from v1.integration import test_verification as TV
from v1.integration.test_skeleton import Core
from v1.judge import support
from v1.judge.client import InProcessClient
from v1.judge.conftest import recorded_brain
from v1.judge.support import Rig
from v1.unit.test_gaps_cli_tui_screens import make_app, mission_row, render, said

RESULT = {'emit': {'type': 'result',
                   'summary': 'Goal: done\nDecisions taken: none\nNext steps: none'}}
OBJECTIONS = {'verdict': 'changes_requested', 'summary': 'not enough',
              'requirements_missing': ['no tests'], 'regressions': ['add is broken'],
              'risks': ['slow']}


def _no(n, why='the change shows otherwise'):
    return {'n': n, 'confirmed': False, 'reason': why}


def _yes(n):
    return {'n': n, 'confirmed': True, 'file': 'calc.py', 'line': 2, 'reason': 'there'}


def _attention(db):
    with db.read() as conn:
        return attention.attention(conn)['items']


# ── A: the objections are checked (Q433) ──

@pytest.fixture
def reviewed(archeus_home, monkeypatch):
    """A real Core whose `review` calls answer from a list; returns a function that
    drives one mission through its review."""
    cores = []

    def run(*replies, verdict=OBJECTIONS, during=None):
        brain = recorded_brain()
        brain._replies['review'] = [{'parsed': verdict}, *replies]
        calls = []
        real = brain.call

        def call(spec):
            if spec.purpose == 'review':
                calls.append(spec)
                if during and len(calls) == 2:
                    during(c, mid)
            return real(spec)
        monkeypatch.setattr(brain, 'call', call)
        # Q449: the check needs a model other than the reviewer's
        other = FakeCaller('other', models=(base.ModelInfo('fake-2', 'large', 200_000),))
        other.call = call
        c = InProcessClient(archeus_home, callers=[brain, other], real_verification=True)
        cores.append(c)
        monkeypatch.setattr(support, 'idle', c._idle)
        _repo, mid = TV._mission(c, Rig(c), steps=[TV._write(TV.FIX), RESULT])
        TV.pump(c, lambda: TV._state(c, mid) == 'REVIEWING')
        c._verify._review(mid)
        return c, mid, calls
    assert type(recorded_brain()) is FakeCaller
    yield run
    for c in cores:
        c.close()


def test_an_unconfirmed_objection_is_dropped_and_a_confirmed_one_kept(reviewed):
    c, mid, calls = reviewed({'parsed': {'objections': [_no(1, 'tests are there'), _yes(2)]}})
    (r,) = c.reviews(mid)
    assert len(calls) == 2
    assert '| +    return a + b' in calls[1].prompt and '"no tests"' in calls[1].prompt
    assert calls[1].no_tools is True
    assert (r['verdict'], r['requirements_missing'], r['regressions']) == (
        'changes_requested', (), ('add is broken',))
    assert r['dropped'] == ({'list': 'requirements_missing', 'objection': 'no tests',
                             'reason': 'tests are there'},)
    assert r['risks'] == ('slow',)
    assert TV._state(c, mid) == 'REPLANNING'


def test_with_no_objection_confirmed_the_person_decides(reviewed):
    c, mid, _calls = reviewed({'parsed': {'objections': [_no(1), _no(2)]}})
    (r,) = c.reviews(mid)
    assert TV._state(c, mid) == 'REVIEWING'
    assert (r['state'], r['requirements_missing'], r['regressions'], len(r['dropped'])) == (
        'CHANGES_REQUESTED', (), (), 2)
    with c._core().read() as conn:
        assert ('review', mid) not in c._verify.plan(conn)
        assert ('accept', mid) not in c._verify.plan(conn)
        (item,) = [i for i in attention.attention(conn)['items'] if i['kind'] == 'mission']
    assert item['reason_code'] == 'objections_unconfirmed'
    c.review(mid, 'accept')
    assert TV._state(c, mid) == 'COMPLETED'


@pytest.mark.parametrize('reply', [
    {'error': 'failed', 'detail': 'boom'},
    {'text': 'I could not tell'},
    {'parsed': {'objections': []}},
    {'parsed': {'objections': [_yes(1), _no(1), _no(7)]}},
])
def test_a_check_that_fails_or_judges_nothing_drops_no_objection(reviewed, reply):
    c, mid, _calls = reviewed(reply)
    (r,) = c.reviews(mid)
    assert (r['requirements_missing'], r['regressions'], r['dropped']) == (
        ('no tests',), ('add is broken',), ())
    assert TV._state(c, mid) == 'REPLANNING'


def test_the_review_frees_its_slot_before_the_check(reviewed):
    live = []

    def during(c, mid):
        now = time.time()
        with c._core().read() as conn:
            live.extend(r for r in resources.own_calls(conn, now)
                        if resources.own_call_live(r, now))
    reviewed({'parsed': {'objections': [_no(1), _no(2)]}}, during=during)
    assert len(live) == 1               # the check itself: an account with one slot can run it


def test_an_accepting_review_is_not_checked(reviewed):
    c, mid, calls = reviewed(verdict={'verdict': 'accept', 'summary': 'fine'})
    assert len(calls) == 1 and TV._state(c, mid) == 'COMPLETED'


def test_an_unreadable_change_is_not_checked(reviewed, monkeypatch):
    from archeus.node.local import LocalNode
    monkeypatch.setattr(LocalNode, 'git_diff', lambda *a, **k: None)
    c, mid, calls = reviewed()
    (r,) = c.reviews(mid)
    assert len(calls) == 1 and r['requirements_missing'] == ('no tests',)


def test_a_mission_changed_during_the_check_supersedes_the_whole_review(reviewed):
    def during(c, mid):
        TV._forge(c, mid, lambda tx, actor: tx.update(entities.Mission, mid,
                                                      {'objective': 'other'}, actor=actor))
    c, mid, _calls = reviewed({'parsed': {'objections': [_no(1), _no(2)]}}, during=during)
    assert c.reviews(mid) == [] and TV._state(c, mid) == 'REVIEWING'
    with c._core().read() as conn:
        ends = [r.entity.outcome for r in worker.rows.where(conn, entities.RouteDecision,
                                                            purpose='review')]
    assert len(ends) == 2 and all(o['state'] == 'ok' for o in ends)


def test_the_terminal_shows_what_was_dropped():
    review = {'id': 'r1', 'state': 'CHANGES_REQUESTED', 'reviewer': 'model',
              'verdict': 'changes_requested', 'independent': True, 'requirements_missing': [],
              'regressions': [], 'dropped': [{'list': 'regressions', 'objection': 'add is broken',
                                              'reason': 'it adds'}]}
    app, _core = make_app({endpoints.list_verifications('m1'): {'verifications': []},
                           endpoints.list_reviews('m1'): {'reviews': [review]}})
    text = said(render(app, SC.evidence, mission_row('m1', state='REVIEWING'), None))
    assert 'Dropped, not confirmed: add is broken (it adds)' in text
    assert 'No objection was confirmed. The decision is yours.' in text
    # a review of a plan that was replaced asks nothing any more
    plan = {'id': 'p2', 'tasks': []}
    review['plan_id'] = 'p1'
    app, _core = make_app({endpoints.list_verifications('m1'): {'verifications': []},
                           endpoints.list_reviews('m1'): {'reviews': [review]}})
    text = said(render(app, SC.evidence, mission_row('m1', state='REVIEWING'), {'plan': plan}))
    assert 'Dropped, not confirmed' in text and 'The decision is yours' not in text


# ── B: a cancelled task counts as closed (Q438) ──

def _facts(*states):
    return guards.MissionFacts(plan_version=1, tasks=tuple(
        guards.TaskFact('t%d' % i, 'code_change', s) for i, s in enumerate(states, 1)))


def test_the_guard_counts_a_cancelled_task_as_closed_but_not_an_all_cancelled_plan():
    assert guards.all_tasks_done(None, _facts('SUCCEEDED', 'CANCELLED')).passed
    got = guards.all_tasks_done(None, _facts('CANCELLED', 'CANCELLED'))
    assert not got.passed and got.reason == 'every task was cancelled'


def test_the_accept_guard_needs_the_person_when_a_task_was_cancelled():
    f = _facts('SUCCEEDED', 'CANCELLED')
    model = guards.MissionFacts(plan_version=1, tasks=f.tasks, review='ACCEPTED')
    got = guards.accepted(None, model)
    assert not got.passed and 't2' in got.reason
    assert guards.accepted(None, guards.MissionFacts(
        plan_version=1, tasks=f.tasks, review='ACCEPTED', review_by_user=True)).passed


@pytest.fixture
def two(archeus_home):
    """A skeleton Core with a plan of two tasks, the second after the first."""
    c = Core()
    first = engine.SKELETON_PLAN['tasks'][0]
    c.brain.plan = dict(engine.SKELETON_PLAN, tasks=[
        first, dict(first, key='more', title='Do more', depends_on=['work'])])
    yield c
    c.close()


def _cancel(core, mid, key):
    core.until(mid, lambda m: m.state == 'EXECUTING')
    (t,) = [t for t in core.all(entities.Task, mission_id=mid) if t.key == key]
    core.do(lambda tx, *, actor: core.work._fire(tx, entities.Task, t.id, 'cancel', actor, 'no'))


def _tasks(core, mid):
    return {t.key: t.state for t in core.all(entities.Task, mission_id=mid)}


def test_a_mission_with_a_cancelled_task_waits_for_the_person_to_accept(two):
    mid = two.mission()
    _cancel(two, mid, 'more')
    out = two.engine.run(mid)
    assert out['state'] == 'REVIEWING', out
    assert [r.state for r in two.all(entities.Review)] == ['ACCEPTED']
    w = worker.VerifyWorker(two.db, actor=two.system, missions=two.missions, calls=object(),
                            verify=False)
    with two.db.read() as conn:
        assert ('accept', mid) not in w.plan(conn)
        assert queries.list_reviews(conn, mid)['reviews']
    (item,) = [i for i in _attention(two.db) if i['kind'] == 'mission']
    assert item['reason_code'] == 'cancelled_tasks' and 'Do more (more)' in item['reason']
    two.do(two.work.record_review, mission_id=mid, verdict='accept', reviewer='user',
           independent=True, actor=two.user)
    assert two.row(entities.Mission, mid).entity.state == 'COMPLETED'


def test_a_task_after_a_cancelled_one_is_cancelled_and_an_all_cancelled_plan_blocks(two):
    mid = two.mission()
    _cancel(two, mid, 'work')
    out = two.engine.run(mid)
    assert _tasks(two, mid) == {'work': 'CANCELLED', 'more': 'CANCELLED'}
    assert out['state'] == 'BLOCKED', out
    assert two.all(entities.Execution, mission_id=mid) == []
    assert two.all(entities.Review) == []
    (item,) = [i for i in _attention(two.db) if i['kind'] == 'mission']
    assert item['reason_code'] == 'all_cancelled'
    two.do(two.missions.cancel, mission_id=mid, reason='enough')
    assert two.row(entities.Mission, mid).entity.state == 'CANCELLED'


def test_the_terminal_names_the_cancelled_tasks_in_review():
    plan = {'plan': {'tasks': [{'key': 't1', 'title': 'Do the work', 'state': 'SUCCEEDED'},
                               {'key': 't2', 'title': 'Do more', 'state': 'CANCELLED'}]}}
    app, _core = make_app({endpoints.list_verifications('m1'): {'verifications': []},
                           endpoints.list_reviews('m1'): {'reviews': []}})
    text = said(render(app, SC.evidence, mission_row('m1', state='REVIEWING'), plan))
    assert 'Cancelled and not done: t2 · Do more.' in text


def test_a_model_asking_for_changes_with_a_task_cancelled_also_waits(two):
    mid = two.mission()
    two.reviewer.verdicts[mid] = 'changes_requested'
    _cancel(two, mid, 'more')
    assert two.engine.run(mid)['state'] == 'REVIEWING'
    assert [r.state for r in two.all(entities.Review)] == ['CHANGES_REQUESTED']
