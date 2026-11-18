"""R52 probe for the T-2215 F3 planner scrub (archeus/core/planning/worker.py plan()).

The planner's world context line is cut to 400 characters by describe
(archeus/core/planning/planner.py, the truncation in the knowledge branch) and
only then scrubbed with the live homes by the worker. A registered home that
straddles the cut is therefore scrubbed as a whole only if it ends before the
cut; its readable prefix survives. The probe puts a registered home across the
400th character and asserts that no readable part of it reaches the prompt.
Fake model call, real planner rig, no OS call, no network.
"""

import pytest

from archeus.core.application import resources
from archeus.core.domain import entities
from archeus.core.domain.ids import GLOBAL_WORKSPACE as WS, new_id
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from v1.unit.test_gaps_core_planning_worker import Rig as PlanRig, task_answer


@pytest.fixture
def plan_rig():
    r = PlanRig()
    try:
        yield r
    finally:
        r.close()


@pytest.mark.xfail(strict=True, reason=(
    "planning/planner.py describe cuts the world line to 400 characters before "
    "planning/worker.py:139 scrubs it with the live homes, so a registered home that "
    "straddles the cut keeps its readable prefix in the planner prompt"))
def test_a_registered_home_straddling_the_400_character_cut_leaks_no_prefix(plan_rig, tmp_path,
                                                                             monkeypatch):
    home = str(tmp_path / 'Work-Claude')
    monkeypatch.setattr(resources, 'bound_homes',
                        lambda conn, live: Homes(registered_homes=[home]))
    # 'Ship it. ' is 9 characters and 'w ' * 190 is 380: the home starts at character 389,
    # so the cut at 400 leaves its first 11 characters in the line
    body = 'w ' * 190 + home
    kid = new_id('knowledge_item')
    plan_rig.place(entities.KnowledgeItem(id=kid, workspace_id=WS, type='DECISION',
                                          title='Ship it', text=body, state='CONFIRMED'))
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
    prompt = plan_rig.calls.seen[0]['prompt']
    assert home[:11] not in prompt
