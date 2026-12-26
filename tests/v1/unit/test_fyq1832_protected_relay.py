"""A protected run from the manager's broker grant to the relay (fyq1832). Every Windows call is
a fake; the relay's side of the pipe is `test_pipe_channel.Relay`."""
import threading

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities
from archeus.harnesses import base
from archeus.node import appcontainer_run, mxc_ledger, mxc_native

from .test_appcontainer_boundary import (Machine, Sink, environment, granted,
                                         no_process_lookup)  # noqa: F401
from .test_gaps_core_application_executions import _row, _world
from .test_pins_core_execution_manager import _collect_rig, _kw


def brokered_run(tmp_path, program):
    host = Machine(program)
    authority, boundary, req, rig = granted(tmp_path, host)
    launched = boundary.launch(['C:\\a.exe'], cwd=req.workspace,
                               env=environment(tmp_path, req.state_dir),
                               profile=authority.record(req.execution_id).profile, job='j',
                               stdin=None, stdout=None, timeout_ms=20000)
    launched.process.attach(Sink(), lambda size: b'')
    return launched, rig


@pytest.fixture
def short_drain(monkeypatch):
    monkeypatch.setitem(appcontainer_run.AppContainerRun.__init__.__kwdefaults__, 'drain_s', 0.3)


def test_a_pipe_that_ends_while_the_run_goes_on_ends_the_run(tmp_path, short_drain):
    def program(ends, killed):
        killed.wait(20)
        return 1
    run, rig = brokered_run(tmp_path, program)
    before = set(threading.enumerate())
    try:
        rig.pairs[0].server.close()         # the far side is gone; nobody revoked anything
        with pytest.raises(mxc_native.MxcUnavailable, match='pipe'):
            run.wait()
        assert 'pipe' in run.launch.end_state['reason']
    finally:
        rig.broker.close()
    for t in set(threading.enumerate()) - before:
        t.join(10)


def test_a_pipe_that_ends_because_the_relay_exits_is_no_failure(tmp_path, short_drain):
    holder, ready = {}, threading.Event()

    def program(ends, killed):
        ready.wait(10)
        holder['rig'].pairs[0].server.close()
        threading.Event().wait(0.1)
        return 0
    run, holder['rig'] = brokered_run(tmp_path, program)
    ready.set()
    try:
        assert run.wait() == 0
        assert run.launch.end_state['state'] == mxc_ledger.DEAD_CLEAN
    finally:
        holder['rig'].broker.close()


@pytest.mark.parametrize('exit_code, isolated, digest, failed', [
    (250, True, 'd' * 64, True), (1, True, 'd' * 64, False), (250, True, None, False),
    (250, False, 'd' * 64, False)])
def test_the_relay_that_could_not_run_the_cli_is_a_start_that_failed(exit_code, isolated,
                                                                     digest, failed):
    m, e, p = _collect_rig(isolated=isolated, exit_code=exit_code)
    e.broker_token_hash = digest
    m._collect(e, p, base.ProcStatus('exited', exit_code))
    assert _kw(m, 'record_end')[0].get('start_failed', False) is failed


def test_a_start_that_failed_at_its_exit_spends_no_attempt():
    db, user, system, k = _world('STARTING', process_seq=1, isolated=True)
    try:
        db.writer.execute(X.record_end, {'actor': system, 'execution_id': k['eid'],
                                         'exit_code': 250, 'isolated': True,
                                         'start_failed': True})
        e = _row(db, entities.Execution, k['eid']).entity
        assert (e.state, e.stop_reason, e.charged) == ('ENDED_ERROR', 'spawn', False)
        assert 'relay' in e.summary
        assert _row(db, entities.Task, k['tid']).entity.state == 'READY'
    finally:
        db.close()
