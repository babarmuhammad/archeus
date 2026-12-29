"""fyq1518 (Qwen T-2738 F1): an `ended` tombstone that cannot be read, or is not an object, must
not make a restart REFUSE an execution as "no process was started". A spawn was begun, so a
process may have run: it is LOST and charged, as a reconciled tombstone is (p11 15.3).

Same rig as tests/test_fyq1455_restart_crash_window.py: a real temp database, no process started,
no pid record, only the spawning marker and the unreadable `ended` file.
"""

import pytest

from archeus.core.domain import entities
from archeus.infra.paths import ExecPaths
from test_fyq1455_restart_crash_window import _intent_with_marker, db, home, x  # noqa: F401
from v1.integration.test_execution import Rig


@pytest.mark.parametrize('ended_text', ['{"exit_code": 0,', '[]'])
def test_an_unreadable_ended_tombstone_with_no_pid_is_lost_and_charged(x, db, ended_text):
    eid = _intent_with_marker(x)
    with open(ExecPaths(eid).ended, 'w', encoding='utf-8') as f:
        f.write(ended_text)
    second = Rig(db)

    second.manager.boot()

    e = second.state(eid)
    assert (e.state, e.exit_reason, e.charged) == ('ENDED_KILLED', 'lost', True)
    assert len(second.all(entities.UsageLedger, execution_id=eid)) == 1
