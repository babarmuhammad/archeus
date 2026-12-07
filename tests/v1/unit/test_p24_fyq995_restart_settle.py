"""P24 fyq995: a restart whose harness is not served settles an execution only once its
recorded process identity is confirmed gone. Until then nothing is tombstoned, the
execution stays live and the kill is tried again on the next pass (design gate §15.2:
an end is recorded on exit). Real database, fake node, as test_gaps_core_execution_manager.py
builds them."""

from types import SimpleNamespace

from archeus.core.domain import entities
from v1.unit.test_gaps_core_execution_manager import _row, _seed

_PID = {'pid': 4242, 'create_time': 7.5, 'process_seq': 1}


def _rig(kill_lands):
    rig = _seed('RUNNING', process_seq=1)
    m, node = rig.manager, rig.manager.node
    lands = {'value': kill_lands}
    gone = {'value': False}
    tombstoned = []

    def get(hid):
        raise KeyError(hid)

    def kill_identity(handle):
        node.kills.append(('identity', handle))
        gone['value'] = lands['value']
        return lands['value']

    m.registry = SimpleNamespace(get=get)
    m._tombstone = lambda e: tombstoned.append(e.id)
    node.files = lambda xid: ({'process_seq': 1}, _PID, False)
    node.alive = lambda handle: not gone['value']
    node.kill_identity = kill_identity
    return rig, lands, tombstoned


def _reconcile(rig):
    return rig.manager._reconcile_one(_row(rig, entities.Execution, rig.eid), False)


def test_an_unserved_harness_whose_process_survives_the_kill_is_not_settled():
    rig, _lands, tombstoned = _rig(kill_lands=False)
    try:
        assert _reconcile(rig) is False
        assert _row(rig, entities.Execution, rig.eid).state == 'RUNNING'
        assert tombstoned == [] and rig.manager.node.ended_calls == []
        assert [k[0] for k in rig.manager.node.kills] == ['identity']
    finally:
        rig.db.close()


def test_the_next_pass_settles_once_the_kill_has_landed():
    rig, lands, tombstoned = _rig(kill_lands=False)
    try:
        assert _reconcile(rig) is False
        lands['value'] = True
        assert _reconcile(rig) is True
        got = _row(rig, entities.Execution, rig.eid)
        assert (got.state, got.charged) == ('ENDED_KILLED', True)
        assert tombstoned == [rig.eid]
    finally:
        rig.db.close()


def test_a_kill_that_is_confirmed_at_once_settles_in_the_same_pass():
    rig, _lands, tombstoned = _rig(kill_lands=True)
    try:
        assert _reconcile(rig) is True
        assert _row(rig, entities.Execution, rig.eid).state == 'ENDED_KILLED'
        assert tombstoned == [rig.eid]
    finally:
        rig.db.close()
