"""fyq550: two missions that report the same lesson title with opposite outcomes
must not corroborate each other into an automatic confirmation.

Drives `record_lessons` through the real writer and state machines, same
fixtures as tests/v1/unit/test_gaps_core_application_knowledge.py. The brain
call end is the monkeypatched seam used there (no RouteDecision in these tests).
"""

import pytest

from archeus.core.application import calls as CALLS
from archeus.core.application import knowledge as K
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

USER = Ref('user_device', ids.new_id('principal'))


@pytest.fixture
def archeus_home(tmp_path, monkeypatch):
    home = tmp_path / 'archeus-home'
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    return home


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


@pytest.fixture(autouse=True)
def _end_seam(monkeypatch):
    monkeypatch.setattr(K.C, 'end_call', lambda tx, **kw: {'state': 'ok'})


def _seed(db, *ents):
    def work(tx, ents):
        for e in ents:
            tx.insert(e, actor=USER)
        tx.append(new_event('project.created', Ref('project', ids.new_id('project')), USER,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(work, {'ents': list(ents)})


def _run(db, command, **kw):
    return db.writer.execute(command, dict(kw, actor=USER), idempotency_key=None)


def _all(db, cls, **eq):
    with db.read() as c:
        return [r.entity for r in rows.where(c, cls, **eq)]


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


def _called():
    return {'route_decision_id': ids.new_id('route_decision'),
            'context_package_id': ids.new_id('context_package'), 'attempts': 1,
            'account_ref': 'fake:pi', 'usage': None}


# OWNER: keeping the outcome needs a schema field (KnowledgeItem/Relation have none) and
# a title-plus-outcome identity, which contradicts p6-design-gate D4. Pinned until decided.
@pytest.mark.xfail(strict=True, reason='fyq550: opposite outcomes corroborate; OWNER decision')
def test_same_title_opposite_outcomes_is_not_auto_confirmed(db):
    """Mission 1 says 'Retry policy' worked; mission 2 says the same title failed.
    Two distinct missions normally confirm a lesson, but these two contradict each
    other, so the first body must stay a CANDIDATE awaiting a human decision."""
    pid = _project(db)
    m1, m2 = _mission(db, pid), _mission(db, pid)
    _run(db, K.record_lessons, called=_called(), mission_id=m1, result={'lessons': [
        {'title': 'Retry policy', 'text': 'Retry three times with backoff.',
         'outcome': 'worked'}]})
    out = _run(db, K.record_lessons, called=_called(), mission_id=m2, result={'lessons': [
        {'title': 'Retry policy', 'text': 'Retrying made it worse; never retry.',
         'outcome': 'failed'}]})
    assert out['confirmed'] == 0
    items = [i for i in _all(db, entities.KnowledgeItem) if i.title == 'Retry policy']
    assert [i.state for i in items] == ['CANDIDATE']
