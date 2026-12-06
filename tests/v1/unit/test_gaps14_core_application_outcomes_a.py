"""T-1478: uncovered branches of `archeus/core/application/outcomes.py` (`graph_size`,
`_finding_key`, `recurring_findings`) that test_gaps3_application_outcomes.py leaves
open. Its latest-inspection, empty-key, three-field, tie-break and commit-order probes
are not repeated; this file adds the live-state filter, the UTF-8 byte count, the
exact-window boundary and the normalisation table.

Fake rows (monkeypatched rows.where / rows.get) except the window test, which runs on a real
database: no clock, no subprocess.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import commands, outcomes
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)
from v1.integration.test_policy import Rig, task


def _put(tx, *, actor, entity, event, subject):
    tx.insert(entity, actor=actor)
    tx.append(new_event(event, subject, actor))


def _fake_rows(monkeypatch, **tables):
    def where(conn, cls, **eq):
        return [SimpleNamespace(entity=e) for e in tables.get(cls.__name__, ())
                if all(getattr(e, k) == v for k, v in eq.items())]

    monkeypatch.setattr(outcomes.rows, 'where', where)
    monkeypatch.setattr(outcomes.rows, 'get', lambda conn, cls, id_: None)


def _knowledge(project_id, state, title='t', text=''):
    return SimpleNamespace(project_id=project_id, state=state, title=title, text=text)


def _mission(mid, project_id='p'):
    return SimpleNamespace(id=mid, project_id=project_id)


def _review(mission_id, risks=(), requirements_missing=(), regressions=()):
    return SimpleNamespace(mission_id=mission_id, risks=risks,
                           requirements_missing=requirements_missing, regressions=regressions)


def test_graph_size_counts_only_live_knowledge_of_a_project_in_utf8_bytes(monkeypatch):
    """outcomes.py:244-247 (`k.project_id is not None and k.state in ('CANDIDATE',
    'CONFIRMED')`, then `len((title + text).encode('utf-8'))`). Drafts, superseded,
    retracted and expired items, and a live item with no project, are not graph; a
    project that holds only dead knowledge is absent. 'café' is five bytes, not four.
    Widen the state test to every state, or count characters, and this breaks."""
    _fake_rows(monkeypatch, KnowledgeItem=[
        _knowledge('p1', 'CONFIRMED', title='café'),
        _knowledge('p1', 'CANDIDATE', title='é', text='ab'),
        _knowledge('p1', 'DRAFT', title='x' * 100),
        _knowledge('p1', 'SUPERSEDED', title='x' * 100),
        _knowledge('p1', 'RETRACTED', title='x' * 100),
        _knowledge('p1', 'EXPIRED', title='x' * 100),
        _knowledge(None, 'CONFIRMED', title='orphan'),
        _knowledge('p2', 'DRAFT', title='only dead'),
    ])
    assert outcomes.graph_size(None) == [
        {'project_id': 'p1', 'items': 2, 'graph_bytes': 5 + 4, 'source_bytes': None,
         'ratio': None}]


def test_the_recurrence_window_is_exactly_ten_reviews(db):
    """outcomes.py:277 (`[-RECUR_WINDOW:]`): with exactly RECUR_WINDOW (10) reviews every
    one counts, so a finding in the oldest of them still reaches three missions. An
    eleventh review pushes the oldest out and the finding drops to two missions. Change
    the slice to `[-RECUR_WINDOW + 1:]` and the first assertion fails; drop the slice and
    the second does."""
    r = Rig(db)
    pid = ids.new_id('project')
    r.do(_put, entity=entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='p'),
         event='project.created', subject=Ref('project', pid))
    plans, names = {}, {}
    for name in ('m1', 'm2', 'm3', 'm4'):
        mid = r.do(commands.create_mission, who=r.user, title=name, objective='o',
                   project_id=pid)['id']
        for trig in ('start', 'understood'):
            r.do(r.missions.fire, mission_id=mid, trigger=trig, reason='test')
        r.do(r.missions.context_ready, mission_id=mid)
        r.propose(mid, task('t1', 'deploy'))
        plans[name] = (mid, r.all(entities.Plan, mission_id=mid)[0].id)
        names[mid] = name

    def review(name, *risks):
        mid, plan = plans[name]
        rv = entities.Review(id=ids.new_id('review'), mission_id=mid, plan_id=plan,
                             reviewer='model', risks=tuple(risks))
        r.do(_put, entity=rv, event='review.requested', subject=Ref('review', rv.id))

    review('m1', 'Edge finding')
    review('m2', 'Edge finding')
    review('m3', 'Edge finding')
    for i in range(7):
        review('m4', 'filler %d' % i)
    with db.read() as conn:
        got = outcomes.recurring_findings(conn, pid)
    assert [(g['key'], sorted(names[m] for m in g['missions'])) for g in got] == [
        ('edge finding', ['m1', 'm2', 'm3'])]

    review('m4', 'new')
    with db.read() as conn:
        assert outcomes.recurring_findings(conn, pid) == []


@pytest.mark.parametrize('text, key', [
    ('Missing 3/4 TESTS', 'missing tests'),
    ('12/34', ''),
    ('a\\b', 'a b'),
    ('  Foo \t Bar  ', 'foo bar'),
    ('x/2 y\\3', 'x y'),
], ids=['digits-and-slash-in-words', 'only-noise', 'backslash-separator',
        'case-and-whitespace', 'mixed-separators'])
def test_finding_key_drops_digits_and_separators_then_folds_case(text, key):
    """outcomes.py:263-265 (`_NOISE.sub(' ', text).casefold().split()`): the noise
    class is digits plus '/' and '\\', each replaced by a space so words on either side
    stay apart; the result is casefolded and whitespace-collapsed. A key that loses its
    separator rule would split recurrence between 'missing 3/4 tests' and 'missing tests'."""
    assert outcomes._finding_key(text) == key
