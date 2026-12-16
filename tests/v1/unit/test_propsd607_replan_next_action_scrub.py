"""T-3482: `_replan` must put a checkpoint's `next_action` through `system_value`
like its sibling `open_problems` already is (worker.py, the `checkpoints` list
comprehension).

PINNED unreachable today: `core/execution/checkpoint.py` sets `next_action=''`
unconditionally and the entity default is `''`, so no production path populates
the field yet. This is the defence-in-depth lane `open_problems` already closed,
tested *before* any code writes the field — the same lane T-9602/T-9605 read on
the prompt, where home leaks have repeatedly mattered.

The rig is the one of tests/v1/unit/test_gaps_core_planning_worker.py (rows
placed through the real writer on the test's own ARCHEUS_HOME, copied here, that
file untouched); the homes registry is the `Homes` seam of
tests/v1/unit/test_gaps_core_application_attention.py — one windows-flavoured
fake home, `shorts` finds nothing, nothing is probed on the OS. The module
function `_replan(conn, m, why, homes)` is called directly: no process, no
network, no clock, no planner call — the prompt is assembled, never sent.
"""

import pytest

from archeus.core.domain import entities
from archeus.core.domain.events import new_event
from archeus.core.domain.ids import GLOBAL_WORKSPACE, new_id
from archeus.core.domain.values import Ref
from archeus.core.homes import REPLACEMENT, Homes
from archeus.core.planning import worker
from archeus.infra.db import Database, rows

WS = GLOBAL_WORKSPACE
AUTO = {'text': 'the result passes its check', 'check': 'automatic'}
REQ = ({'text': 'a --version flag', 'origin': 'explicit'},)
CONS = ({'text': 'no new dependency', 'origin': 'explicit'},)
#: an account home, screened through the `Homes` seam rather than the OS, so
#: the same string behaves the same on the Linux container and on Windows
HOME = 'C:/T607/Work-Claude'


@pytest.fixture
def homes():
    """The registered-home set the screens use, built the way
    test_gaps_core_application_attention.py builds it: one home, no probing."""
    return Homes([HOME], [('fake', 'fake:' + HOME.lower(), HOME)], shorts=lambda _: None,
                 path_flavour='windows')


class Rig:
    """The placing rig of test_gaps_core_planning_worker.py, kept to what this
    test needs: the real database on the test's own ARCHEUS_HOME and rows placed
    through the real writer (a mutation without an event is rolled back, so
    every placement records itself with one inert `fields: []` update)."""

    def __init__(self):
        self.db = Database.open()
        self.actor = Ref('system', new_id('principal'))
        self.mid = new_id('mission')

    def close(self):
        self.db.close()

    def _do(self, command, **kw):
        return self.db.writer.execute(command, dict(kw, actor=self.actor))

    def place(self, *items):
        def command(tx, *, actor):
            for x in items:
                tx.insert(x, actor=actor)
            return tx.append(new_event('mission.updated', Ref('mission', self.mid), actor,
                                       payload={'fields': []}, workspace=WS)).seq
        return self._do(command)

    def place_mission(self):
        self.place(entities.Mission(
            id=self.mid, workspace_id=WS, title='Ship the flag',
            objective='Add the --version flag', origin='api', requirements=REQ,
            constraints=CONS, success_criteria=(AUTO,), max_replans=2, state='PLANNING'))
        return self.mid

    def place_plan(self, *, mission_id, plan_version=1, **over):
        pid = new_id('plan')
        self.place(entities.Plan(id=pid, mission_id=mission_id,
                                 plan_version=plan_version,
                                 summary=over.pop('summary', 'a plan'), **over))
        return pid

    def place_task(self, plan_id, mission_id, *, key, title, state='PENDING', **over):
        tid = new_id('task')
        self.place(entities.Task(
            id=tid, plan_id=plan_id, mission_id=mission_id, key=key, title=title,
            kind='code_change', objective='Do %s' % key, expected_output='done',
            action_classes=('read',), acceptance=(AUTO,), estimate=1, state=state, **over))
        return tid

    def place_checkpoint(self, task_id, mission_id, *, open_problems=(), next_action=''):
        chk, exe = new_id('checkpoint'), new_id('execution')

        def command(tx, *, actor):                                 # one txn: the FKs
            tx.insert(entities.Execution(id=exe, task_id=task_id, mission_id=mission_id,
                                         attempt=1, state='ENDED_ERROR'), actor=actor)
            tx.insert(entities.Checkpoint(
                id=chk, execution_id=exe, mission_id=mission_id, task_id=task_id,
                trigger='failure', open_problems=tuple(open_problems),
                next_action=next_action), actor=actor)
            tx.append(new_event('mission.updated', Ref('mission', self.mid), actor,
                                payload={'fields': []}, workspace=WS))
        self._do(command)

    def replan(self, homes, why='the round was replaced'):
        with self.db.read() as conn:
            m = rows.get(conn, entities.Mission, self.mid).entity
            return worker._replan(conn, m, why, homes)

    def failed_task_with_checkpoint(self, *, open_problems=(), next_action=''):
        """One mission, one active plan, one FAILED task and its checkpoint —
        the row shapes of the gaps rig, with the `next_action` the production
        checkpoint code cannot write today forged for the screen to catch."""
        self.place_mission()
        pid = self.place_plan(mission_id=self.mid, plan_version=2)
        tid = self.place_task(pid, self.mid, key='t1', title='Add the flag',
                              state='FAILED', failure_class='task')
        self.place_checkpoint(tid, self.mid, open_problems=open_problems,
                              next_action=next_action)
        return tid


@pytest.fixture
def rig():
    r = Rig()
    try:
        yield r
    finally:
        r.close()


def test_the_replan_prompt_scrubs_a_next_action_like_the_open_problems(rig, homes):
    """The field ships to the planner prompt: a registered home inside
    `next_action` must come out screened, exactly as `open_problems` already
    does — never raw."""
    rig.failed_task_with_checkpoint(
        open_problems=('retry with the pinned lock',),
        next_action='copy %s/secrets/id into out and rerun' % HOME)
    got = rig.replan(homes)
    assert got is not None and len(got['checkpoints']) == 1
    entry = got['checkpoints'][0]
    assert 'T607/Work-Claude' not in entry['next_action']
    assert REPLACEMENT in entry['next_action']


def test_the_open_problems_lane_still_keeps_ordinary_text_byte_for_byte(rig, homes):
    """Green both sides: the clean sentence the real producer writes survives
    its sibling's screen untouched (the no-rewriting rule)."""
    rig.failed_task_with_checkpoint(open_problems=('retry with the pinned lock',))
    got = rig.replan(homes)
    assert len(got['checkpoints']) == 1
    assert got['checkpoints'][0]['open_problems'] == ['retry with the pinned lock']


def test_an_unpopulated_next_action_stays_a_plain_empty_string(rig, homes):
    """Green both sides: `next_action=''` is today's only producible value
    (checkpoint.py:129), and the fix's `or ''` must keep the wire type a string
    rather than turn it into None."""
    rig.failed_task_with_checkpoint(open_problems=('retry with the pinned lock',),
                                    next_action='')
    got = rig.replan(homes)
    entry = got['checkpoints'][0]
    assert isinstance(entry['next_action'], str)
    assert entry['next_action'] == ''


def test_a_task_that_ended_succeeded_contributes_no_checkpoint_entry(rig, homes):
    """Green both sides: the comprehension's `state in ('FAILED', 'BLOCKED')`
    filter, unchanged — a SUCCEEDED task's checkpoint stays out of the prompt."""
    rig.place_mission()
    pid = rig.place_plan(mission_id=rig.mid, plan_version=2)
    t1 = rig.place_task(pid, rig.mid, key='t1', title='Add the flag',
                        state='FAILED', failure_class='task')
    t2 = rig.place_task(pid, rig.mid, key='t2', title='Write the docs', state='SUCCEEDED')
    rig.place_checkpoint(t1, rig.mid, open_problems=('the flag name is taken',))
    rig.place_checkpoint(t2, rig.mid, open_problems=('nothing',),
                         next_action='copy %s/secrets/id into out and rerun' % HOME)
    got = rig.replan(homes)
    assert [c['key'] for c in got['checkpoints']] == ['t1']
