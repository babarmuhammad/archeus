"""PV26-Q7: what a model reviewer objects to is not lesson input, and a lesson once
drawn from it reaches neither the next reviewer nor a worker. REVIEW.md, which a
person commits, still reaches the reviewer. No model, no network."""

import types

import pytest

from archeus.core.application import knowledge as K
from archeus.core.context import assemble
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.core.knowledge import passes
from archeus.core.verification import reviewer
from archeus.infra.db import Database, rows

from v1.unit.test_gaps_core_knowledge_passes import (_insert, actor, answer,  # noqa: F401
                                                     mission_source, open_call)

WS = ids.GLOBAL_WORKSPACE


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-home'))
    d = Database.open()
    yield d
    d.close()


def test_review_findings_absent_from_lesson_input(db, actor):  # noqa: F811
    s = mission_source(db, actor)
    plan = _insert(db, actor, entities.Plan(id=ids.new_id('plan'), mission_id=s['mission_id'],
                                            plan_version=2, summary='p'), 'plan.created')
    _insert(db, actor, entities.Review(
        id=ids.new_id('review'), mission_id=s['mission_id'], reviewer='model', plan_id=plan,
        verdict='changes_requested', requirements_missing=('objection-missing',),
        regressions=('objection-regression',), risks=('objection-risk',)), 'review.requested')
    rd = open_call(db, actor, 'lesson', Ref('mission', s['mission_id']))
    asked = []

    def run(**kw):
        asked.append(kw)
        return answer(rd=rd, parsed={'lessons': [
            {'title': 'Pin it', 'text': 't', 'outcome': 'failed', 'from_review': True}]})

    p = passes.Passes(db, actor=actor, calls=types.SimpleNamespace(run=run))
    assert p.lessons(s['mission_id']) == 'ok'
    (call,) = asked
    assert 'objection-' not in call['prompt'] and 'Review finding' not in call['prompt']
    assert 'Review: PENDING' in call['prompt']          # an outcome, not a finding
    assert 'from_review' not in str(call['schema'])
    with db.read() as conn:
        (k,) = [r.entity for r in rows.where(conn, entities.KnowledgeItem, type='LESSON')]
    assert k.source_kind == 'execution'


def test_a_stored_review_lesson_reaches_neither_reviewer_nor_worker(db, actor):  # noqa: F811
    pid = _insert(db, actor, entities.Project(id=ids.new_id('project'), workspace_id=WS,
                                              name='p'), 'project.created')
    kid = _insert(db, actor, entities.KnowledgeItem(
        id=ids.new_id('knowledge_item'), workspace_id=WS, project_id=pid, type='LESSON',
        title='stored objection', state='CONFIRMED', source_kind='review'),
        'knowledge_item.created')
    m = types.SimpleNamespace(project_id=pid, integration_base='a' * 40)
    with db.read() as conn:
        assert reviewer.rules(conn, m, None, Homes([], [])) == []
        pkg = assemble.assemble(conn, 'project', pid)
        assert rows.get(conn, entities.KnowledgeItem, kid) is not None
    assert kid not in {i['ref']['id'] for i in pkg['items']}
    assert kid in {x['ref']['id'] for x in pkg['excluded']}


def test_review_md_still_reaches_the_reviewer(db):
    m = types.SimpleNamespace(project_id=ids.new_id('project'), integration_base='a' * 40)
    with db.read() as conn:
        got = reviewer.rules(conn, m, '- every new branch has a test\n', Homes([], []))
    assert got == [reviewer.RULES_HEADER, 'REVIEW.md at aaaaaaaaaaaa:',
                   '- every new branch has a test\n']
