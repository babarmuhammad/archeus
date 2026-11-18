"""T-2215 (Qwen review F3, F4): probes for archeus/core/planning/worker.py and
archeus/core/world/worker.py.

F3: the planner's world context lines (planning/planner.py describe) are read from
the rows and sent to the provider unscrubbed, while the reviewer and the brain
scrub the same kind of text with the live homes.

F4: an exception that escapes world/worker.py after begin_inspection leaves the
inspection RUNNING, and plan() then skips that repository. Core exits 3 on the
escape (runtime.py), and the stranded row is pinned by design in
test_gaps_core_world_worker.py, so the probe is an owner question, not a fix.

Both use the real rigs of their worker test modules, with the model call and the
walk faked. No OS call, no network, no platform-specific assertion.
"""

import pytest

from archeus.core.application import resources
from archeus.core.domain import entities
from archeus.core.domain.ids import GLOBAL_WORKSPACE as WS, new_id
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.infra.artifacts import store as artifacts
from v1.unit.test_gaps_core_planning_worker import Rig as PlanRig, task_answer
from v1.unit.test_gaps_core_world_worker import Rig as WorldRig


@pytest.fixture
def plan_rig():
    r = PlanRig()
    try:
        yield r
    finally:
        r.close()


@pytest.fixture
def world_rig(tmp_path, monkeypatch):
    r = WorldRig(tmp_path, monkeypatch)
    try:
        yield r
    finally:
        r.close()


@pytest.mark.xfail(strict=True, reason=(
    "F3: planning/planner.py:120-155 (describe) puts knowledge text and project and "
    "repository paths into the prompt unscrubbed; planning/worker.py:133-136 builds the "
    "scrubbed package and never uses it for those lines. brain/intent.py:129 and "
    "verification/reviewer.py:57 scrub the same kind of text with the live homes."))
def test_the_planner_prompt_carries_no_registered_home_from_a_world_item(plan_rig, tmp_path,
                                                                        monkeypatch):
    home = str(tmp_path / 'Work-Claude')
    monkeypatch.setattr(resources, 'bound_homes',
                        lambda conn, live: Homes(registered_homes=[home]))
    kid = new_id('knowledge_item')
    plan_rig.place(entities.KnowledgeItem(id=kid, workspace_id=WS, type='DECISION',
                                          title='Ship it', text='the build reads ' + home + '/notes',
                                          state='CONFIRMED'))
    mid = plan_rig.mission_row(state='PLANNING')
    pkg = plan_rig.package_row(as_of_seq=plan_rig.head() + 1,
                               items=({'ref': {'kind': 'knowledge_item', 'id': kid},
                                       'level': 'L3', 'store': 'knowledge', 'type': 'x',
                                       'reason': 'cited'},))
    plan_rig.set_package(pkg)
    seq = plan_rig.fire('mission.state_changed', Ref('mission', mid),
                        payload={'to': 'PLANNING', 'reason': 'started'})
    plan_rig.answer_with(task_answer())
    assert plan_rig.worker.plan(mid, seq, 'the mission started') == 'plan:1'
    assert plan_rig.calls.seen[0]['context_package_id'] == pkg
    assert home not in plan_rig.calls.seen[0]['prompt']


@pytest.mark.xfail(strict=True, reason=(
    "F4 (owner decision): world/worker.py:168 (artifacts.put) and :172, :175 are unguarded "
    "after begin_inspection; the escape leaves the row RUNNING and plan() skips it at "
    "worker.py:97. Core exits 3 on the escape (runtime.py:384-392), and the stranded row "
    "is pinned by design in test_gaps_core_world_worker.py:290 and :344."))
def test_a_repository_whose_inspection_escaped_is_offered_again_by_plan(world_rig, monkeypatch):
    r = world_rig.register('escaped')

    def disk_full(data):
        raise OSError('disk full')
    monkeypatch.setattr(artifacts, 'put', disk_full)
    with pytest.raises(OSError):
        world_rig.worker.pass_once()
    assert [i.state for i in world_rig.inspections(r.id)] == ['RUNNING']
    assert any(repo.id == r.id for _action, repo, _detail in world_rig.plan())
