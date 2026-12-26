"""P20 fyq844: an execution spawned for a plan injects the context package that plan
recorded, not the mission's package (which a replan leaves stale). Fake adapters only."""

from archeus.core.application import commands
from archeus.core.context import assemble
from archeus.core.domain import entities
from archeus.infra.db import rows
from v1.integration.test_consolidation_and_injection import remembered
from v1.integration.test_policy import AUTO, task
from v1.integration.test_settings_sources import opt, run_one, x  # noqa: F401 (fixture)


def test_an_execution_injects_its_plans_package_not_the_missions(x, monkeypatch):  # noqa: F811
    remembered(x, 'Layering rule', 'api above core')
    opt(x, x.prj, 'context', 'injection')
    mid = x.do(commands.create_mission, who=x.user, title='M', objective='o',
               project_id=x.prj, success_criteria=[AUTO])['id']
    for trig in ('start', 'understood'):
        x.do(x.missions.fire, mission_id=mid, trigger=trig, reason='test')
    x.do(x.missions.context_ready, mission_id=mid)
    with x.db.read() as r:
        mission_pkg = rows.get(r, entities.Mission, mid).entity.context_package_id
    plan_pkg = x.do(commands.record_context_package, who=x.user, subject_kind='mission',
                    subject_id=mid)['id']
    assert plan_pkg != mission_pkg
    out = x.do(x.work.propose_plan, mission_id=mid, context_package_id=plan_pkg, plan={
        'summary': 'test plan', 'tasks': [task('t1', 'write_repo')], 'success_criteria': [AUTO]})
    assert out['mission']['state'] == 'APPROVED', out
    x.do(x.missions.fire, mission_id=mid, trigger='dispatch', reason='go')
    x.do(x.work.ready_tasks, mission_id=mid)

    seen = []
    real = assemble.memory_text

    def spy(conn, package_id, homes, cut=None):
        seen.append(package_id)
        return real(conn, package_id, homes, cut=cut)

    monkeypatch.setattr(assemble, 'memory_text', spy)
    run_one(x, mid)
    assert seen and set(seen) == {plan_pkg}, (seen, mission_pkg, plan_pkg)
