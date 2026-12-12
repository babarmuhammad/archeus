"""fyq1591 (P24; owner Q270 and Q277): the context cut is recorded on execution.started,
and an incomplete hand-back is flagged, never blocked.

Real database throughout. Q270: memory_text reports bytes in, bytes kept and the dropped
item ids; record_process writes them as `context_cut` on execution.started. Q277 (Q186):
record_end marks an ok end whose hand-back lacks a labelled field `report_invalid`, or has
no hand-back `report_missing`, and emits execution.handback_incomplete. The execution still
ends ENDED_OK and the accept guard is untouched.
"""

import pytest

from archeus.core.application import executions as X, queries
from archeus.core.context import assemble as A
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.infra.db import Database

USER = Ref('user_device', ids.new_id('principal'))
SYSTEM = Ref('system', ids.new_id('principal'))
COMPLETE = 'Goal: ship it\nDecisions taken: none\nNext steps: review'


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


def _store_package(db, texts, budget_limit):
    """A project with one CONFIRMED decision per text, all in one package whose budget
    is *budget_limit* tokens, so memory_text has to trim. Returns (package id, item ids)."""
    pid = ids.new_id('project')
    item_ids = []

    def work(tx):
        tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='repo'),
                  actor=USER)
        tx.append(new_event('project.created', Ref('project', pid), USER, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
        for n, text in enumerate(texts):
            k = entities.KnowledgeItem(
                id=ids.new_id('knowledge_item'), workspace_id=ids.GLOBAL_WORKSPACE,
                type='DECISION', title='Layout %d' % n, origin='explicit',
                project_id=pid, state='CONFIRMED', text=text)
            item_ids.append(k.id)
            tx.insert(k, actor=USER)
    db.writer.execute(lambda tx: work(tx), {})

    def record(tx):
        body = A.assemble(tx.conn, 'project', pid, limit_tokens=10000, homes=Homes([], []))
        body['budget'] = dict(body['budget'], limit_tokens=budget_limit)
        pkg = entities.ContextPackage(id=ids.new_id('context_package'), **body)
        tx.insert(pkg, actor=USER)
        tx.append(new_event('context_package.created', Ref('context_package', pkg.id), USER,
                            payload={}, workspace=pkg.workspace_id, project=pid))
        return pkg.id
    return db.writer.execute(record, {}), item_ids


def _world(state, *, process_seq=0, exit_summary=None):
    """One execution in *state* under a RUNNING task (the shape of the unit tests'
    seeded world in tests/v1/unit/test_gaps_core_application_executions.py)."""
    user = USER
    mid, pid, tid, eid = (ids.new_id(k) for k in ('mission', 'plan', 'task', 'execution'))

    def run(tx, **_):
        for row in (
                entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                 objective='o', state='EXECUTING'),
                entities.Plan(id=pid, mission_id=mid, state='APPROVED'),
                entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                              kind='code_change', state='RUNNING', max_attempts=2),
                entities.Execution(id=eid, task_id=tid, mission_id=mid, plan_id=pid,
                                   attempt=1, state=state, process_seq=process_seq)):
            tx.insert(row, actor=user)
        tx.append(new_event('mission.updated', Ref('mission', mid), user, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    return run, eid


def _row(db, eid):
    from archeus.infra.db import rows
    with db.read() as r:
        return rows.get(r, entities.Execution, eid).entity


def _events(db, type_, subject_id):
    with db.read() as r:
        return [ev for ev in queries.events(r)
                if ev['type'] == type_ and ev['subject']['id'] == subject_id]


# ── Q270: the memory cut ──────────────────────────────────────────────────────────

def test_memory_text_reports_what_the_trim_dropped(db):
    texts = ['decision text number %d ' % n * 8 for n in range(6)]
    pkg, items = _store_package(db, texts, budget_limit=120)
    cut = {}
    with db.read() as c:
        kept = A.memory_text(c, pkg, Homes([], []), cut=cut)
    kept_items = [line for line in kept.split('\n') if line.startswith('- ')]
    assert 0 < len(kept_items) < len(items)
    assert cut['bytes_kept'] == len(kept.encode('utf-8'))
    assert cut['bytes_in'] > cut['bytes_kept']
    assert cut['dropped'] == items[len(kept_items):]


def test_memory_text_cut_is_empty_when_nothing_is_dropped(db):
    pkg, items = _store_package(db, ['short decision'], budget_limit=10000)
    cut = {}
    with db.read() as c:
        kept = A.memory_text(c, pkg, Homes([], []), cut=cut)
    assert kept
    assert cut == {'bytes_in': cut['bytes_kept'], 'bytes_kept': len(kept.encode('utf-8')),
                   'dropped': []}


# ── Q270: execution.started carries it ─────────────────────────────────────────

def test_execution_started_carries_context_cut(db):
    run, eid = _world('INTENT', process_seq=1)
    db.writer.execute(lambda tx: run(tx), {})
    cut = {'bytes_in': 900, 'bytes_kept': 400, 'dropped': ['knowledge_item:x']}
    db.writer.execute(X.record_process, {
        'actor': SYSTEM, 'execution_id': eid, 'pid': 4242, 'create_time': 111,
        'process_seq': 1, 'context_cut': cut})
    (ev,) = _events(db, 'execution.started', eid)
    assert ev['payload']['context_cut'] == cut


# ── Q277: the hand-back is flagged, never blocked ──────────────────────────────

def test_an_ok_end_with_a_missing_field_is_report_invalid_and_still_ends_ok(db):
    run, eid = _world('RUNNING')
    db.writer.execute(lambda tx: run(tx), {})
    db.writer.execute(X.record_end, {
        'actor': SYSTEM, 'execution_id': eid, 'exit_code': 0,
        'summary': 'Goal: ship it\nDecisions taken: none'})
    e = _row(db, eid)
    assert (e.state, e.report_status) == ('ENDED_OK', 'report_invalid')
    (ev,) = _events(db, 'execution.handback_incomplete', eid)
    assert ev['payload'] == {'report_status': 'report_invalid', 'missing': ['Next steps:']}


def test_an_ok_end_with_no_hand_back_is_report_missing(db):
    run, eid = _world('RUNNING')
    db.writer.execute(lambda tx: run(tx), {})
    db.writer.execute(X.record_end, {'actor': SYSTEM, 'execution_id': eid, 'exit_code': 0,
                                     'summary': ''})
    e = _row(db, eid)
    assert (e.state, e.report_status) == ('ENDED_OK', 'report_missing')
    (ev,) = _events(db, 'execution.handback_incomplete', eid)
    assert ev['payload']['report_status'] == 'report_missing'


def test_a_complete_hand_back_is_not_flagged(db):
    run, eid = _world('RUNNING')
    db.writer.execute(lambda tx: run(tx), {})
    db.writer.execute(X.record_end, {'actor': SYSTEM, 'execution_id': eid, 'exit_code': 0,
                                     'summary': COMPLETE})
    e = _row(db, eid)
    assert (e.state, e.report_status) == ('ENDED_OK', None)
    assert _events(db, 'execution.handback_incomplete', eid) == []
