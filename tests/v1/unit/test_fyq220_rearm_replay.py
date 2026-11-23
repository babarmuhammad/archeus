"""fyq220 probe for the e-stop sentinel after a re-arm (owner question 181).

The re-arm route submits its command, then removes the sentinel without checking
whether an e-stop engaged it meanwhile. An e-stop that lands while the re-arm's
command runs engages the sentinel again; the re-arm then removes that new sentinel,
so Core runs armed while the e-stop is the newest thing the operator did.

The plain tests pin what must stay: an uncontested re-arm still removes the
sentinel, and a replayed re-arm (T-107: nothing re-armed) never removes it.
"""

import contextlib
from types import SimpleNamespace

import pytest

from archeus.api import routes
from archeus.node.local import LocalNode


class _Db:
    def read(self):
        return contextlib.nullcontext(None)


def _req(replayed, during=None):
    def run(command, args):
        if during is not None:
            during()
        return {'armed': True}
    return SimpleNamespace(body={}, params={}, proven=False, replayed=replayed,
                           principal={'origin': 'local', 'device_id': 'd'},
                           api=SimpleNamespace(db=_Db(),
                                               executions=SimpleNamespace(rearm=None)),
                           run=run)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/api/routes.py rearm: the sentinel is removed after the re-arm's command even "
    "when an e-stop engaged it while that command ran, so Core runs armed after the e-stop"))
def test_a_rearm_keeps_a_sentinel_that_an_estop_engaged_while_it_committed(archeus_home):
    LocalNode.engage_estop()
    routes.rearm(_req(replayed=False, during=LocalNode.engage_estop))
    assert LocalNode.disarmed()


def test_an_uncontested_rearm_removes_the_sentinel(archeus_home):
    LocalNode.engage_estop()
    status, body = routes.rearm(_req(replayed=False))
    assert not LocalNode.disarmed()


def test_a_replayed_rearm_never_removes_the_sentinel(archeus_home):
    LocalNode.engage_estop()
    status, body = routes.rearm(_req(replayed=True))
    assert LocalNode.disarmed()
    assert body['armed'] is False
