"""fyq1606 (owner Q321; Codex delta55 finding 2): the worker's prompt carries the hand-back contract,
naming each label of executions.HANDBACK_LABELS exactly, for a first start and for a hand-off
continuation. The prompt is read from the file the manager writes for the execution.

Rig and PRESSURE scenario from tests/v1/integration/test_execution.py (a hand-off comes from the
usage pressure there)."""

from archeus.core.application import executions as X
from archeus.core.domain import entities
from archeus.core.execution import manager as M
from archeus.infra.paths import ExecPaths
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from v1.integration.conftest import db  # noqa: F401 (fixture)
from v1.integration.test_execution import PRESSURE, ended, x  # noqa: F401 (fixture)
from v1.integration.test_policy import task


def _prompt(eid):
    with open(ExecPaths(eid).prompt, encoding='utf-8') as f:
        return f.read()


def test_the_contract_names_each_label_of_the_hand_back_check_exactly():
    for lab in X.HANDBACK_LABELS:
        assert lab in M.HANDBACK_CONTRACT
    assert len(M.HANDBACK_CONTRACT.split()) < 60
    assert 'start of a line' in M.HANDBACK_CONTRACT


def test_a_first_start_prompt_carries_the_hand_back_contract(x):  # noqa: F811
    mid = x.ready(task('t1', 'write_repo'))
    e = x.drive(mid, lambda: x.exe(mission_id=mid))
    text = _prompt(e.id)
    for lab in X.HANDBACK_LABELS:
        assert lab in text
    assert M.HANDBACK_CONTRACT in text


def test_a_continuation_prompt_carries_the_hand_back_contract(x):  # noqa: F811
    x.scenarios['t1'] = PRESSURE
    mid = x.ready(task('t1', 'write_repo', 'read'))
    first = x.drive(mid, lambda: [e for e in x.all(entities.Execution, mission_id=mid)
                                  if e.state == 'ENDED_HANDOFF'])[0]
    nxt = x.drive(mid, lambda: x.exe(task_id=first.task_id).handoff_from == first.id
                  and x.exe(task_id=first.task_id))
    x.drive(mid, ended(x, nxt.id))
    text = _prompt(nxt.id)
    for lab in X.HANDBACK_LABELS:
        assert lab in text
    assert M.HANDBACK_CONTRACT in text
