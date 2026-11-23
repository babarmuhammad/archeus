"""fyq226 probes for three owner decisions (round 52): Q229 (mxc_cancel read-back and recorder),
Q271 (registry SPAWN lines with a non-id execution_id) and Q270 (constraint retraction moves
assessed repositories to STALE). Strict xfail: each states the behaviour the owner chose and
fails on the code before its fix commit. Fakes only: no process, no filesystem outside tmp_path."""

import json
from types import SimpleNamespace

import pytest

from archeus.core.application import knowledge as K, lifecycle
from archeus.node import local as local_mod
from archeus.node import mxc_cancel as cancel
from archeus.node.local import LocalNode

from .test_gaps6_core_application_world_a import (PRJ, REPO_A, SYS, FakeTx, _id, _item,  # noqa: F401
                                                  _project, _repo, _rig)


def _cancel(read, record, clock_values):
    clock = iter(clock_values)
    return cancel.cancel('e1', lambda e: None, lambda e: None, lambda e, d: True, read, record,
                         clock=lambda: next(clock), wait_s=5)


@pytest.mark.xfail(strict=True, reason='Q229: the read-back is skipped when the clock says the '
                   'bound already elapsed')
def test_fyq226_a_read_back_runs_whatever_the_clock_says():
    calls = []

    def read(execution):
        calls.append(execution)
        return True

    _cancel(read, lambda e, v, f: v, clock_values=[0.0, 9.0, 9.0])
    assert calls == ['e1']


@pytest.mark.xfail(strict=True, reason='Q229: a recorder that answers nothing known keeps the '
                   'computed verdict instead of quarantining')
def test_fyq226_a_recorder_answering_nothing_known_quarantines():
    def record(execution, verdict, facts):
        return None if verdict is None else 'not-a-verdict'

    verdict = _cancel(lambda e: True, record, clock_values=[0.0, 1.0, 2.0])
    assert verdict == cancel.QUARANTINE_UNVERIFIED


@pytest.mark.xfail(strict=True, reason='Q271: a SPAWN line whose execution_id is a list is '
                   'listed as unended, so the e-stop kills its pid')
def test_fyq226_a_spawn_line_with_a_non_id_execution_id_is_not_listed(tmp_path, monkeypatch):
    path = tmp_path / 'processes.jsonl'
    bad = {'op': 'spawn', 'execution_id': ['x'], 'process_seq': 1, 'pid': 5, 'create_time': 6}
    good = {'op': 'spawn', 'execution_id': 'e2', 'process_seq': 1, 'pid': 7, 'create_time': 8}
    path.write_text(json.dumps(bad, sort_keys=True) + '\n' + json.dumps(good, sort_keys=True)
                    + '\n', encoding='utf-8')
    monkeypatch.setattr(local_mod, 'processes_registry', lambda: str(path))
    assert [x['execution_id'] for x in LocalNode.unended()] == ['e2']


@pytest.fixture
def _with_events(_rig, monkeypatch):
    real = lifecycle.fire

    def fire(*args, **kwargs):
        row, _ = real(*args, **kwargs)
        return row, SimpleNamespace(seq=1)

    monkeypatch.setattr(lifecycle, 'fire', fire)


@pytest.mark.xfail(strict=True, reason='Q270: retracting a constraint does not move the CONSISTENT '
                   'repositories of the project to STALE, as declare_constraint does')
@pytest.mark.usefixtures('_with_events')
def test_fyq226_a_retracting_a_constraint_marks_the_assessed_repository_stale():
    item = _id('knowledge_item', 'A')
    tx = FakeTx(_project(), _item(item),
                _repo(REPO_A, path='/src/a', state='CONSISTENT', revision='r1'))
    K.retract(tx, actor=SYS, knowledge_item_id=item)
    assert ('fire', 'Repository', REPO_A, 'constraints_changed') in tx.log
