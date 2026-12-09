"""fyq1275 (triage-fyq1270 F4, F10), two LOW items.

F4: an adapter whose default_account() raises was scrubbed with the bound homes inside the
except handler. A DB error in that homes read then escaped the snapshot; the account must
still come back with its why, scrubbed by shape only.
F10: an unconfirmed execution that ends by another route kept its _unconfirmed_since key.
"""

from types import SimpleNamespace

import pytest

from archeus.core import ports
from archeus.core.application import resources
from archeus.core.execution import manager as M
from archeus.harnesses.fake import FakeCaller
from v1.integration.test_routing import Rig


class Broken(FakeCaller):
    def __init__(self):
        super().__init__('broken')

    def default_account(self):
        raise ValueError('login failed')


def _homes_read_fails(monkeypatch):
    def fail(*_args, **_kw):
        raise RuntimeError('homes read failed')
    monkeypatch.setattr(resources, 'bound_homes', fail)


def test_call_snapshot_returns_the_account_when_the_homes_read_fails(db, monkeypatch):
    r = Rig(db)
    _homes_read_fails(monkeypatch)
    with db.read() as conn:
        _req, snap, _ = resources.call_snapshot(
            conn, callers=[Broken()], feed=r.feed, preference=ports.OwnCallPreference(),
            purpose='brain', schema=None, project_id=None, min_tier=None)
    acc = [a for a in snap['accounts'] if a['harness'] == 'broken']
    assert acc and 'ValueError' in acc[0]['why_not']


def test_task_snapshot_returns_the_account_when_the_homes_read_fails(db, monkeypatch):
    r = Rig(db)
    _homes_read_fails(monkeypatch)
    mission = SimpleNamespace(id='m1', project_id=None, resource_preferences={})
    task = SimpleNamespace(id='t1', key='t', capabilities_required=[], min_model_tier=None,
                           effort=None, estimate=1)
    decision = SimpleNamespace(id='d1', outcome='route', items=[])
    with db.read() as conn:
        _req, snap, _ = resources.task_snapshot(
            conn, adapters=[Broken()], feed=r.feed, mission=mission, plan=None, task=task,
            decision=decision, now=0.0)
    acc = [a for a in snap['accounts'] if a['harness'] == 'broken']
    assert acc and 'ValueError' in acc[0]['why_not']


class _Node:
    def __init__(self):
        self.lines = []

    def alive(self, handle):
        return False

    def _registry(self, line):
        self.lines.append(line)


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: popping _unconfirmed_since where _procs is popped (manager.py _collect, '
    '_collect_gone, _reconcile_isolated) makes the hand-built ExecutionManager fakes in '
    'tests fyq559/fyq656/fyq690/fyq695 raise AttributeError; their fakes may not be changed '
    'here. Recommend: a separate card that sets _unconfirmed_since in those fakes, then pops '
    'it at those three sites.'))
def test_an_unconfirmed_execution_ended_by_isolation_drops_its_clock():
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node, m._procs, m._noted, m._unconfirmed_since = _Node(), {}, set(), {}
    m._do = lambda command, **kw: {'refused': False}
    m._tombstone = lambda e: None
    e = SimpleNamespace(id='x1', state='RUNNING', process_seq=1, stream_offset=0, usage=None)
    m._unconfirmed(e)
    assert 'x1' in m._unconfirmed_since
    iso = SimpleNamespace(state='failed', failure='no profile', reason=None)
    assert m._reconcile_isolated(e, None, iso, None, False) is True
    assert 'x1' not in m._unconfirmed_since
