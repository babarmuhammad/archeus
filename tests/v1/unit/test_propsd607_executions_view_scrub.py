"""T-3480 (MEDIUM, F2 of `.collab/QWEN-REVIEW-T-9601-qwen.md`): the read of one
execution — `executions.view`, the body of `GET /v1/executions/{id}` (`routes.py:680`)
— pops the two token hashes and then hands back every other adapter-authored field.
`summary`, `adapter_state`, `workdir` already reach `system_value` through the file's
own `_project_harness_text` (executions.py:1897), but `branch` never passes through any
projection at all, and the whole-payload rule that holds everywhere else in this file
(the checkpoint read at :1866 is the sibling) does not hold here: today the read shape
depends on each adapter's good behaviour, and an adapter that started echoing a command
line would leak the read home through this door unnoticed.

The same seams and style as the module's closest tests
(`tests/v1/unit/test_gaps18_application_executions_a.py` for the rows,
`tests/v1/unit/test_gaps_core_application_attention.py:52-58` for the homes fake,
`tests/test_fyq371_rows.py:24` for driving the module function directly): the real
SQLite database on the test's own `ARCHEUS_HOME`, the rows a phase would have written
through the real writer, the `Homes` seam faked with one windows-flavoured home and no
probing (`shorts` finds nothing) so the same string behaves the same on Linux and on
Windows, no process, no network, no sleep, nothing written outside `tmp_path`.

Two facts about this snapshot, found while writing the tests, are pinned below rather
than papered over: `Execution.failure` is a choice field (`entities.py:1119`
`FAILURES = ('resource', 'task', 'auth', 'limit')`, validated in `__post_init__`), so
it cannot carry a home shape at all and is placed with a legal value; and the
raw-without-homes control (row 2) is the contract
`tests/v1/integration/test_t144_cut_and_consumption.py:229-236` already asserts, which
is why the projection must stay guarded on `homes is not None`. Fixing the `homes=None`
default itself is T-9601 F3's own decision, not this card's.
"""

import json
import os

import pytest

from archeus.core.application import executions as X
from archeus.core.application.live import explain, handoff_of
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.execution import pressure
from archeus.core.homes import Homes, REPLACEMENT
from archeus.infra.db import Database, rows

WS = ids.GLOBAL_WORKSPACE
ACTOR = Ref('user_device', ids.new_id('principal'))
#: an account home, screened through the `Homes` seam below rather than the OS, so the
#: same string behaves the same on the Linux container and on Windows
HOME = 'C:/T607/Work-Claude'
MARKER = 'T607/Work-Claude'
#: the fields the harness writes (`executions.py:687` `record_end`, fed by
#: `manager.py:1217,1224` and the adapters' own `adapter_state`) plus the one field
#: the card names that no lane projects today; `failure` is a choice field and is
#: carried only to pin that a legal value survives the projection untouched
AUTHORED = ('summary', 'failure', 'adapter_state', 'workdir', 'branch')
#: the fields the read derives for itself: the projection must not rewrite them
DERIVED = ('handoff', 'why', 'context', 'inventory', 'artifacts')
#: ids, states and timestamps: they carry no home shape, so the scrub leaves them
#: byte for byte (a projection, not a rewrite)
STABLE = ('id', 'task_id', 'mission_id', 'plan_id', 'state', 'attempt', 'version',
          'created_at', 'updated_at', 'process_seq', 'stream_offset', 'hook_seq')


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def homes():
    """One registered home, no probing: what `routes.py` hands the read in production."""
    return Homes([HOME], [('fake', 'fake:' + HOME.lower(), HOME)], shorts=lambda _: None,
                 path_flavour='windows')


# ── the rows a phase would have written ─────────────────────────────────────

def _exe(**over):
    """The `entities.Execution` field set of `test_gaps_core_execution_output.py`'s
    `_exe()`, with its harness-authored fields carrying the marker."""
    f = dict(id=ids.new_id('execution'), task_id=ids.new_id('task'),
             mission_id=ids.new_id('mission'), harness_id='fake',
             pid=os.getpid(), create_time=1.0, state='RUNNING',
             summary='read %s/.ssh/id first' % HOME,
             failure='resource',
             adapter_state={'session': 's1', 'note': 'cwd ' + HOME},
             workdir=HOME,
             # the shape the review fears: an adapter that echoes a command line into a
             # field the read hands back (a home followed by `-x` is the matcher's
             # documented sibling-directory ceiling, homes.py:9-13, not this read's)
             branch='git -C %s push origin main' % HOME)
    f.update(over)
    return entities.Execution(**f)


def _place(db, exe, *more):
    """One writer command: the mission/plan/task the execution keys to, the row, and
    the mutation event the writer requires."""
    mid, pid = exe.mission_id, ids.new_id('plan')

    def run(tx, **_):
        tx.insert(entities.Mission(id=mid, workspace_id=WS, title='M', objective='o',
                                   state='EXECUTING'), actor=ACTOR)
        tx.insert(entities.Plan(id=pid, mission_id=mid, state='APPROVED'), actor=ACTOR)
        tx.insert(entities.Task(id=exe.task_id, plan_id=pid, mission_id=mid, key='t',
                                title='T', kind='code_change', state='RUNNING',
                                max_attempts=9), actor=ACTOR)
        tx.insert(exe, actor=ACTOR)
        for r in more:
            tx.insert(r, actor=ACTOR)
        tx.append(new_event('mission.updated', Ref('mission', mid), ACTOR, payload={},
                            workspace=WS))
    db.writer.execute(run, {})
    return exe.id


def _checkpoint(exe):
    return entities.Checkpoint(id=ids.new_id('checkpoint'), execution_id=exe.id,
                               mission_id=exe.mission_id, task_id=exe.task_id,
                               trigger='pressure',
                               next_action='open %s/x' % HOME)


# ── 1. the read projects what the harness authored ─────────────────────────

def test_the_read_projects_the_adapter_authored_fields(db, homes):
    exe = _exe()
    eid = _place(db, exe)
    with db.read() as conn:
        got = X.view(conn, eid, homes=homes)
    dumped = json.dumps({k: got[k] for k in AUTHORED})
    assert MARKER not in dumped, dumped
    assert REPLACEMENT in dumped, dumped
    # and not one field the read owns, either: no lane of the public read may keep a
    # home it was handed (the projection, not the adapter, is the answer here)
    assert MARKER not in json.dumps(got), json.dumps(got)


# ── 2. the pinned control: no homes, no projection (T-9601 F3's own decision) ─

def test_no_homes_means_no_projection_today(db):
    exe = _exe()
    eid = _place(db, exe)
    with db.read() as conn:
        got = X.view(conn, eid)
    assert got['summary'] == exe.summary
    assert got['workdir'] == exe.workdir
    assert got['branch'] == exe.branch
    assert got['adapter_state'] == exe.adapter_state
    assert got['failure'] == exe.failure
    assert MARKER in json.dumps({k: got[k] for k in AUTHORED})


# ── 3. the derived lanes are the module's own answer, untouched ─────────────

def test_the_derived_lanes_are_untouched(db, homes):
    exe = _exe()                             # no event for this row: every lane is empty
    eid = _place(db, exe)
    with db.read() as conn:
        row = rows.get(conn, entities.Execution, eid)
        e = row.entity
        shown = X.view(conn, eid, homes=homes)
        raw = X.view(conn, eid)
        created_at = row.created_at
        before = {'handoff': handoff_of(conn, e, homes), 'why': explain(conn, e, homes),
                  'context': pressure.view(e), 'inventory': X.inventory(e.inventory_sha256),
                  'artifacts': X.artifacts_of(conn, e)}
    assert {k: shown[k] for k in DERIVED} == before, json.dumps(shown)
    # a read with no registry agrees too: the projection projects, it does not rewrite
    assert {k: raw[k] for k in DERIVED} == before
    assert {k: shown[k] for k in STABLE} == {k: raw[k] for k in STABLE}
    assert shown['id'] == eid and shown['state'] == 'RUNNING' and shown['attempt'] == 1
    assert shown['created_at'] == created_at == raw['created_at']


# ── 4. the sibling projection still anchors the fix ─────────────────────────

def test_the_sibling_projection_still_anchors_the_fix(db, homes):
    exe = _exe()
    cp = _checkpoint(exe)
    eid = _place(db, exe, cp)
    with db.read() as conn:
        (got,) = X.checkpoints(conn, eid, homes=homes)      # the :1866 lane, unedited
    assert got['next_action'] == 'open %s/x' % REPLACEMENT
    assert MARKER not in json.dumps(got)
