"""Gap probes for archeus/core/application/knowledge.py (T-1779): feedback scope for
the subjects that carry no scope of their own (216), identity of entities written
twice in one pass (318-321, 330), the source kind of a lesson (387), a lesson
written twice in one result (384-397), a consolidation answer naming an item it
was not shown or keeping one (450-452), and a supersede of a source-less item
(459). The real writer and state machines over the test's own home; the brain
call's end is the autouse seam. Platform-neutral: no OS call, no network."""

import pytest

from archeus.core.application import knowledge as K
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

USER = Ref('user_device', ids.new_id('principal'))


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


@pytest.fixture(autouse=True)
def ends(monkeypatch):
    seen = []
    monkeypatch.setattr(K.C, 'end_call', lambda tx, **kw: (seen.append(kw), {'state': 'ok'})[1])
    return seen


def _seed(db, *ents):
    def work(tx, ents):
        for e in ents:
            tx.insert(e, actor=USER)
        tx.append(new_event('project.created', Ref('project', ids.new_id('project')), USER,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(work, {'ents': list(ents)})


def _run(db, command, **kw):
    return db.writer.execute(command, dict(kw, actor=USER))


def _all(db, cls):
    with db.read() as c:
        return [r.entity for r in rows.where(c, cls)]


def _project(db):
    p = entities.Project(id=ids.new_id('project'), workspace_id=ids.GLOBAL_WORKSPACE, name='repo')
    _seed(db, p)
    return p.id


def _mission(db, project_id):
    m = entities.Mission(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                         title='Ship it', objective='Ship it once', state='COMPLETED',
                         project_id=project_id)
    _seed(db, m)
    return m.id


def _item(db, *, type_, title, state, project_id, source_ref=None):
    k = entities.KnowledgeItem(id=ids.new_id('knowledge_item'),
                               workspace_id=ids.GLOBAL_WORKSPACE, type=type_, title=title,
                               origin='explicit', state=state, project_id=project_id,
                               source_kind='user', source_ref=source_ref)
    _seed(db, k)
    return k.id


def _called():
    return {'route_decision_id': ids.new_id('route_decision'),
            'context_package_id': ids.new_id('context_package'), 'attempts': 1,
            'account_ref': 'fake:pi', 'usage': None}


@pytest.mark.parametrize('kind', ['message', 'plan', 'route_decision'])
def test_feedback_about_a_subject_with_no_scope_of_its_own_is_global(db, kind):
    """knowledge.py:216 (the default scope): a message, plan or route decision
    carries no workspace or project, so its feedback is global and unscoped."""
    out = _run(db, K.record_feedback, subject={'kind': kind, 'id': 'x_1'}, signal='positive')
    fb = [r for r in _all(db, entities.Feedback) if r.id == out['feedback_id']][0]
    assert (fb.workspace_id, fb.project_id, fb.signal) == (
        ids.GLOBAL_WORKSPACE, None, 'positive')


def test_the_same_entity_named_twice_in_one_pass_is_one_item_and_its_self_relation_is_dropped(
        db, ends):
    """knowledge.py:318-321 (a name seen earlier in the same result is found as live and
    counted as a duplicate) and knowledge.py:330 (a relation whose two ends are the same
    entity is dropped and counted, never written)."""
    pid = _project(db)
    out = _run(db, K.record_knowledge_pass, called=_called(), project_id=pid,
               workspace_id=ids.GLOBAL_WORKSPACE, inspection_id=ids.new_id('repository_inspection'),
               result={'entities': [{'name': 'Core'}, {'name': ' core '}],
                       'relations': [{'from': 'Core', 'rel': 'depends_on', 'to': 'core'}],
                       'contradicts': []})
    assert out == {'items': 1, 'duplicates': 1, 'relations': 0, 'dropped': 1}
    items = _all(db, entities.KnowledgeItem)
    assert [(i.type, i.title) for i in items] == [('ENTITY', 'Core')]
    assert ends[0]['outcome']['duplicates'] == 1


def test_an_entity_name_equal_after_casefold_is_the_same_entity(db):
    """knowledge.py:318 the identity key casefolds: 'STRASSE' and 'Straße' are one
    entity already live, so a pass names it as a duplicate and writes nothing."""
    pid = _project(db)
    live = _item(db, type_='ENTITY', title='Straße', state='CONFIRMED', project_id=pid)
    out = _run(db, K.record_knowledge_pass, called=_called(), project_id=pid,
               workspace_id=ids.GLOBAL_WORKSPACE, inspection_id=ids.new_id('repository_inspection'),
               result={'entities': [{'name': 'STRASSE'}]})
    assert (out['items'], out['duplicates']) == (0, 1)
    assert [i.id for i in _all(db, entities.KnowledgeItem)] == [live]


@pytest.mark.parametrize('reviewed, from_review, source_kind', [
    (True, True, 'review'),
    (False, True, 'execution'),
    (True, False, 'execution'),
])
def test_a_lesson_is_review_sourced_only_when_the_call_was_shown_review_and_says_so(
        db, reviewed, from_review, source_kind):
    """knowledge.py:387: a lesson takes source 'review' only when the call was shown
    review findings (`reviewed`) AND the model marked it `from_review is True`; either
    alone leaves it 'execution'."""
    pid = _project(db)
    mid = _mission(db, pid)
    _run(db, K.record_lessons, called=_called(), mission_id=mid, reviewed=reviewed,
         result={'lessons': [{'title': 'Check the seam', 'from_review': from_review}]})
    item = _all(db, entities.KnowledgeItem)[0]
    assert item.source_kind == source_kind


def test_the_same_lesson_twice_in_one_result_is_one_item_and_no_corroboration(db, ends):
    """knowledge.py:384-397: the second copy finds the first (written earlier in this
    same transaction) as live, its learned_from already exists, and one mission is one
    distinct source, so nothing is corroborated or confirmed."""
    pid = _project(db)
    mid = _mission(db, pid)
    out = _run(db, K.record_lessons, called=_called(), mission_id=mid,
               result={'lessons': [{'title': 'Test the seam'}, {'title': ' TEST the seam'}]})
    assert (out['items'], out['corroborated'], out['confirmed']) == (1, 0, 0)
    assert [i.state for i in _all(db, entities.KnowledgeItem)] == ['CANDIDATE']
    assert ends[0]['outcome']['corroborated'] == 0


def test_a_consolidation_answer_for_an_item_not_shown_is_dropped_and_a_keep_is_counted(db):
    """knowledge.py:450-452 (an id the call was not shown is dropped and counted) and the
    'keep' verdict counted without a write (the item stays exactly as it was)."""
    pid = _project(db)
    shown_id = _item(db, type_='FACT', title='Prefer the seam', state='CONFIRMED',
                     project_id=pid, source_ref=Ref('repository_inspection', 'insp_1'))
    out = _run(db, K.record_consolidation, called=_called(), project_id=pid, shown=(shown_id,),
               sources={'insp_1': 'facts'},
               result={'items': [{'id': 'kno_not_shown', 'verdict': 'supersede',
                                  'title': 'New', 'quote': 'facts'},
                                 {'id': shown_id, 'verdict': 'keep'}]})
    assert out == {'items': 0, 'kept': 1, 'flagged': [], 'dropped': 1}
    assert [i.id for i in _all(db, entities.KnowledgeItem)] == [shown_id]


def test_a_supersede_of_a_shown_item_with_no_source_is_flagged_not_crashed(db):
    """knowledge.py:459: a supersede for a shown item that has no source has no facts
    to quote from, so it is flagged like any unsupported supersede."""
    pid = _project(db)
    item = _item(db, type_='FACT', title='Prefer the seam', state='CONFIRMED',
                 project_id=pid, source_ref=None)
    out = _run(db, K.record_consolidation, called=_called(), project_id=pid, shown=(item,),
               sources={}, result={'items': [{'id': item, 'verdict': 'supersede',
                                              'title': 'New', 'quote': 'anything'}]})
    assert out == {'items': 0, 'kept': 0, 'flagged': [item], 'dropped': 0}


def test_a_workers_lesson_is_not_swallowed_by_a_reviewers_twin(db):
    """knowledge.py record_lessons: `_live` ignores `source_kind`, the field that decides
    who may read the item, so an execution lesson matching a review item is never
    created and stays invisible to every worker."""
    pid = _project(db)
    _run(db, K.record_lessons, called=_called(), mission_id=_mission(db, pid), reviewed=True,
         result={'lessons': [{'title': 'Run the linter first', 'from_review': True}]})
    _run(db, K.record_lessons, called=_called(), mission_id=_mission(db, pid), reviewed=False,
         result={'lessons': [{'title': ' run the  LINTER First'}]})
    assert sorted(i.source_kind for i in _all(db, entities.KnowledgeItem)) == [
        'execution', 'review']


def test_the_same_execution_lesson_from_two_missions_is_still_one_item(db):
    """The audience split must not widen dedup within one audience."""
    pid = _project(db)
    for _ in range(2):
        _run(db, K.record_lessons, called=_called(), mission_id=_mission(db, pid),
             reviewed=False, result={'lessons': [{'title': 'Pin the formatter'}]})
    assert [i.source_kind for i in _all(db, entities.KnowledgeItem)] == ['execution']
