"""The checkpoint says "and N more" when the node cut its files_changed list.

The node keeps 500 entries and reports `files_changed_total` next to them; the
checkpoint keeps MAX_ITEMS (30). The last kept slot becomes '… and N more', where N
is the total minus the real entries shown, so the TUI, the rendering and the API
all show the count through the list they already read.
"""

import pytest

from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.execution import checkpoint
from archeus.infra.db import Database, rows

MARKER = '… and %d more'


def _derive_command(tx, *, actor, eid, facts):
    e = rows.get(tx.conn, entities.Execution, eid).entity
    return checkpoint.derive(tx, actor=actor, execution=e, facts=facts)


def _seed(tx, *, actor, rows_, events_):
    for r in rows_:
        tx.insert(r, actor=actor)
    for ev in events_:
        tx.append(ev)


@pytest.fixture
def world():
    """One ended execution (it ran, exit code 1) under a mission, a plan and a task."""
    opened = []

    def build():
        db = Database.open()
        opened.append(db)
        who = Ref('system', ids.new_id('principal'))
        prjid, mid, pid = ids.new_id('project'), ids.new_id('mission'), ids.new_id('plan')
        tid, eid = ids.new_id('task'), ids.new_id('execution')
        events = [new_event('mission.created', Ref('mission', mid), who, payload={'title': 'M'},
                            workspace=ids.GLOBAL_WORKSPACE, project=prjid)]
        db.writer.execute(_seed, {'actor': who, 'events_': events, 'rows_': [
            entities.Project(id=prjid, workspace_id=ids.GLOBAL_WORKSPACE, name='the project'),
            entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='the mission',
                             objective='o', state='EXECUTING', project_id=prjid),
            entities.Plan(id=pid, mission_id=mid, state='APPROVED', plan_version=1),
            entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t1', title='Task one',
                          kind='code_change', state='RUNNING', objective='the objective'),
            entities.Execution(id=eid, task_id=tid, mission_id=mid, plan_id=pid, attempt=1,
                               state='ENDED_ERROR', process_seq=1, exit_code=1),
        ]})
        return db, who, eid

    yield build
    for db in opened:
        db.close()


def _files_of(world, facts):
    db, who, eid = world
    db.writer.execute(_derive_command, {'actor': who, 'eid': eid, 'facts': facts})
    with db.read() as r:
        return checkpoint.of_execution(r, eid)


def _node_files(n):
    """What the node sends for n changed files: its first 500 entries, then the total."""
    names = ['A f%03d' % i for i in range(n)]
    return {'files_changed': names[:500], 'files_changed_total': n}


def test_a_501_file_import_keeps_29_entries_and_says_how_many_are_left(world):
    cp = _files_of(world(), _node_files(501))
    assert cp.files_changed == tuple(['A f%03d' % i for i in range(29)] + [MARKER % 472])
    assert len(cp.files_changed) == checkpoint.MAX_ITEMS
    assert '- ' + MARKER % 472 + '\n' in checkpoint.text_of(cp)


@pytest.mark.parametrize('n', [30, 1])
def test_thirty_or_fewer_files_give_no_marker(world, n):
    cp = _files_of(world(), _node_files(n))
    assert cp.files_changed == tuple('A f%03d' % i for i in range(n))
    assert not any(f.startswith('… and') for f in cp.files_changed)


def test_thirty_one_files_give_the_marker_for_the_two_left_out(world):
    cp = _files_of(world(), _node_files(31))
    assert cp.files_changed[-1] == MARKER % 2
    assert cp.files_changed[:-1] == tuple('A f%03d' % i for i in range(29))


def test_without_a_total_the_list_is_cut_as_before_and_has_no_marker(world):
    cp = _files_of(world(), {'files_changed': ['A f%03d' % i for i in range(500)]})
    assert cp.files_changed == tuple('A f%03d' % i for i in range(checkpoint.MAX_ITEMS))


def test_replay_reports_the_left_out_count_and_never_lists_the_marker_as_a_path():
    from archeus.core.application import replay
    cp = entities.Checkpoint(id=ids.new_id('checkpoint'), execution_id=ids.new_id('execution'),
                             mission_id=ids.new_id('mission'), task_id=ids.new_id('task'),
                             trigger='task_boundary', files_changed=('M a.py', MARKER % 471))
    out = replay._files(cp, None)
    assert (out['files_changed'], out['left_out']) == (['M a.py'], 471)
