"""A mission's own limit of workers at once (owner Q431): the default is 3."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from archeus.api import routes, schemas  # noqa: E402
from archeus.core.domain import entities  # noqa: E402
from v1.unit.test_gaps_core_engine import Rig, _iso  # noqa: E402


@pytest.mark.parametrize('limit,live,starts', [
    (1, 1, False), (5, 3, True), (5, 5, False), (None, 2, True), (None, 3, False)])
def test_the_engine_starts_work_up_to_the_missions_own_limit(limit, live, starts):
    rig = Rig()
    try:
        mid = rig.mission(resource_preferences={'max_parallel': limit})
        keys = ['w%d' % i for i in range(live + 1)]
        _pid, tid = rig.plan_with_tasks(mid, *keys, **{
            k: {'touches': ('src/%s/**' % k,)} for k in keys})
        for k in keys[:live]:
            rig.execution(mid, tid[k], state='RUNNING', started_at=_iso(-30))
        assert (rig.engine.step(mid)['did'] == 'dispatch_task') is starts
    finally:
        rig.close()


def _mission(limit):
    return entities.Mission(id='msn_' + '0' * 26, workspace_id=entities.ids.GLOBAL_WORKSPACE,
                            title='t', objective='o', resource_preferences={'max_parallel': limit})


@pytest.mark.parametrize('bad', [0, 11, -1, True, 2.0, '3'])
def test_a_limit_outside_one_to_ten_is_refused(bad):
    with pytest.raises(ValueError, match='max_parallel'):
        _mission(bad)


def test_the_route_passes_the_limit_on():
    class Req:
        params = {'id': 'm'}
        body = {'max_parallel': 5, 'idempotency_key': 'k'}

        def run(self, _command, kw):
            return kw

    assert routes.set_mission_resources(Req())[1]['preferences'] == {'max_parallel': 5}
    assert schemas.MISSION_RESOURCES['properties']['max_parallel']['maximum'] == entities.PARALLEL_MAX
