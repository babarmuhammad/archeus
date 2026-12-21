"""fyq1667 (owner Q403, Q404; triage-qwen-T-2814-2817 rows T-2816 F4 and T-2814 F6).

Q403: an UNREADABLE repository counts toward its cap only for a corrupt payload (ValueError),
never for a transient read error (OSError), and a constraint change releases it for a new
assessment. Q404: the shared Glob walk budget of a tick pass goes to a different execution
first on each pass, so one Glob-heavy execution cannot starve the others pass after pass.
"""

import time
from types import SimpleNamespace

from archeus.core.application import world
from archeus.core.execution import canonical
from archeus.core.execution import manager as M
from archeus.infra.artifacts import store as artifacts
from v1.unit.test_gaps_core_world_worker import rig  # noqa: F401 (rig fixture)


def test_a_transient_payload_read_error_does_not_count_toward_the_cap(rig, monkeypatch, caplog):
    r = rig.register('transient')
    rig.worker.pass_once()
    rig.run(world.declare_constraint, project_id=r.project_id, statement='ghost module',
            kind='module_exists', spec={'path': 'app/ghost.py'})

    def unreadable_now(sha, home=None):
        raise OSError('disk busy')
    monkeypatch.setattr(artifacts, 'get', unreadable_now)
    with caplog.at_level('WARNING'):
        for _ in range(world.MAX_ATTEMPTS + 2):
            assert rig.worker.pass_once() == {'changed': False, 'done': 1}
    repo = rig.repo(r.id)
    assert repo.architecture_state == 'STALE'
    assert (repo.unreadable_attempts or 0, repo.unreadable_inspection_id) == (0, None)


def test_a_constraint_change_releases_an_unreadable_repository_for_one_new_assessment(
        rig, caplog):
    r = rig.register('released')
    rig.worker.pass_once()
    (first,) = rig.inspections(r.id)
    rig.run(world.declare_constraint, project_id=r.project_id, statement='ghost module',
            kind='module_exists', spec={'path': 'app/ghost.py'})
    original = rig.corrupt(first.payload_sha256)
    with caplog.at_level('WARNING'):
        for _ in range(world.MAX_ATTEMPTS):
            rig.worker.pass_once()
    assert rig.repo(r.id).architecture_state == 'UNREADABLE'
    assert rig.plan() == []

    rig.run(world.declare_constraint, project_id=r.project_id, statement='second ghost',
            kind='module_exists', spec={'path': 'app/second.py'})
    assert [a for a, _r, _d in rig.plan()] == ['assess']
    with caplog.at_level('WARNING'):
        assert rig.worker.pass_once() == {'changed': False, 'done': 1}
    repo = rig.repo(r.id)
    assert repo.architecture_state == 'UNREADABLE'
    assert rig.plan() == []

    rig.restore(first.payload_sha256, original)
    rig.run(world.declare_constraint, project_id=r.project_id, statement='third ghost',
            kind='module_exists', spec={'path': 'app/third.py'})
    assert [a for a, _r, _d in rig.plan()] == ['assess']
    assert rig.worker.pass_once()['changed'] is True
    assert rig.repo(r.id).architecture_state in ('CONSISTENT', 'DRIFTED')


def _rotating_manager(tmp_path, monkeypatch):
    for i in range(10):
        (tmp_path / ('f%d.txt' % i)).write_text('x')
    monkeypatch.setattr(canonical, '_GLOB_CAP', 15)
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    now = time.monotonic()
    m.node = SimpleNamespace(disarmed=lambda: False)
    m.broker = None
    m.usage = None
    m._clock = {'accounts': now, 'usage': now, 'isolation': now}
    m._prune_noted = lambda live: None
    m._spend_caps = lambda missions: 0
    m._orphans = lambda live, disarmed: 0
    m._sweep_isolation = lambda live: None
    waited, served = [], []

    def step(e, mission, disarmed):
        try:
            canonical.canonicalise('Glob', {'pattern': '*'},
                                   {'workdir': str(tmp_path), 'walk': m._walk})
            served.append(e.id)
        except canonical.WalkWaits:
            waited.append(e.id)
        return 0
    m._step = step
    return m, waited, served


def test_the_glob_heavy_execution_that_went_first_waits_and_the_other_goes_first_next_tick(
        tmp_path, monkeypatch):
    m, waited, served = _rotating_manager(tmp_path, monkeypatch)
    live = [SimpleNamespace(id='a', mission_id=None), SimpleNamespace(id='b', mission_id=None)]
    m._read = lambda: (live, {})

    m.tick()
    assert (served, waited) == (['a'], ['b'])

    served.clear()
    waited.clear()
    m.tick()
    assert (served, waited) == (['b'], ['a'])
