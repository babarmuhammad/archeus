"""N-c probe script: fakes only. No Win32 call is made by any test."""
import json
import sys
from pathlib import Path

import pytest

from archeus.node import attest
from archeus.node.appcontainer_spec import ENV_ALLOWLIST
from tools.pv20_appc import nc_probe as P
from tools.pv20_appc.nd0_probe import FAIL, INCONCLUSIVE, PASS, ProbeStepError, sha256_of

OWNER = 'a' * 40
SID = 'S-1-15-2-fake'
OTHER_SID = 'S-1-15-2-other'
CHILD_PID = 101
CREATED = 1000.5
LAUNCHER = Path(sys.executable).name
HELPER_BYTES = b'fake helper, never executed'


def boom(*_a, **_k):
    raise AssertionError('native binding table must not be built')


def info(**kw):
    base = dict(alive=True, creation_time=CREATED, ancestors=(LAUNCHER,), in_core_job=True,
                same_session=True, outside_core=True)
    base.update(kw)
    return attest.ProcessInfo(**base)


class FakeBindings:
    def __init__(self, *, cpid=CHILD_PID, proc_info=None, identity=(1, SID), active=True,
                 raise_at=None, error=None, loopback=('same', 'same')):
        self.cpid = cpid
        self.proc_info = proc_info or info()
        self.identity = identity
        self.active = active
        self.raise_at = raise_at
        self.error = error
        self.loopback = list(loopback)
        self.log = []
        self.argv = []
        self.env = []
        self.deleted = []

    def _step(self, name):
        self.log.append(name)
        if name == self.raise_at:
            raise self.error or RuntimeError(name)

    def snapshot(self):
        self._step('snapshot')
        n = self.log.count('snapshot') - 1
        return {'loopback': self.loopback[min(n, 1)], 'profiles': 'same'}

    def create_profile(self, name):
        self._step('create_profile')
        return SID, self.root

    def create_job(self):
        self._step('create_job')
        return 'job'

    def create_pipe(self, name, sid):
        self._step('create_pipe')
        return 'server'

    def create_suspended(self, argv, env, cwd, sid, stdout_path):
        self._step('create_suspended')
        self.argv.append(argv)
        self.env.append(env)
        return {'process': 'hproc', 'thread': 'hthread', 'pid': CHILD_PID}

    def creation_time(self, proc):
        self._step('creation_time')
        return CREATED

    def assign(self, job, proc):
        self._step('assign')

    def resume(self, proc):
        self._step('resume')

    def terminate(self, proc):
        self._step('terminate')

    def connect(self, server, timeout_s):
        self._step('connect')

    def client_pid(self, server):
        self._step('client_pid')
        return self.cpid

    def read_process(self, pid):
        self._step('read_process')
        return self.proc_info

    def identity_of(self, proc):
        self._step('identity')
        return self.identity

    def exit_code(self, proc):
        self._step('exit_code')
        return P.ALIVE if self.active else 1

    def close_process(self, proc):
        self._step('close_process')

    def close_job(self, job):
        self._step('close_job')

    def close_pipe(self, server):
        self._step('close_pipe')

    def delete_profile(self, name):
        self._step('delete_profile')
        self.deleted.append(name)
        return True

    def remove_root(self, root):
        self._step('remove_root')


@pytest.fixture
def helper(tmp_path):
    path = tmp_path / 'helper.exe'
    path.write_bytes(HELPER_BYTES)
    return path


@pytest.fixture
def root(tmp_path):
    r = tmp_path / 'probe-root'
    (r / 'tmp').mkdir(parents=True)
    return r


@pytest.fixture
def fake(root):
    def make(**kw):
        b = FakeBindings(**kw)
        b.root = root
        return b
    return make


def run(fake_b, tmp_path, helper, monkeypatch, nb=PASS):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    nb_path = tmp_path / 'nb.json'
    nb_path.write_text(json.dumps({'probe': 'N-b', 'verdict': nb}), encoding='utf-8')
    out = tmp_path / 'r.json'
    code = P.main(['--run', '--helper', str(helper), '--helper-sha256', sha256_of(helper),
                   '--nb-record', str(nb_path), '--out', str(out)],
                  bindings_factory=lambda: fake_b, owner=lambda: OWNER)
    return code, json.loads(out.read_text(encoding='utf-8'))


def test_launch_order_is_profile_job_pipe_suspended_then_assign_before_resume(fake, tmp_path,
                                                                             helper, monkeypatch):
    b = fake()
    code, rec = run(b, tmp_path, helper, monkeypatch)
    order = b.log
    seq = ['create_profile', 'create_job', 'create_pipe', 'create_suspended', 'creation_time',
           'assign', 'resume', 'connect', 'client_pid']
    idx = [order.index(s) for s in seq]
    assert idx == sorted(idx)
    assert rec['verdict'] == PASS


def test_launch_argv_is_helper_and_pipe_and_env_is_allowlisted(fake, tmp_path, helper, monkeypatch):
    b = fake()
    run(b, tmp_path, helper, monkeypatch)
    assert b.argv[0][0] == str(helper)
    assert b.argv[0][1].startswith('\\\\.\\pipe\\' + P.PIPE_PREFIX)
    assert set(b.env[0]) <= set(ENV_ALLOWLIST)


def test_pass_when_client_is_the_launched_child_in_job_and_alive(fake, tmp_path, helper,
                                                                monkeypatch):
    b = fake()
    code, rec = run(b, tmp_path, helper, monkeypatch)
    assert code == 0
    assert rec['verdict'] == PASS
    assert rec['checks']['identity_ok'] is True
    assert rec['checks']['helper_alive'] is True
    assert rec['deleted'] is True
    assert rec['root_kept'] is False
    assert 'remove_root' in b.log


def test_client_pid_not_the_launched_child_is_fail(fake, tmp_path, helper, monkeypatch):
    b = fake(cpid=4242)
    _, rec = run(b, tmp_path, helper, monkeypatch)
    assert rec['verdict'] == FAIL
    assert attest.UNKNOWN_PID in rec['checks']['attest_failures']


def test_recycled_pid_with_other_creation_time_is_refused_not_pass(fake, tmp_path, helper,
                                                                   monkeypatch):
    b = fake(proc_info=info(creation_time=CREATED + 7))
    _, rec = run(b, tmp_path, helper, monkeypatch)
    assert attest.CREATION_TIME_MISMATCH in rec['checks']['attest_failures']
    assert rec['checks']['attest_ok'] is False
    assert rec['verdict'] == INCONCLUSIVE


def test_pid_outside_the_job_is_refused_and_fail(fake, tmp_path, helper, monkeypatch):
    b = fake(proc_info=info(in_core_job=False))
    _, rec = run(b, tmp_path, helper, monkeypatch)
    assert attest.OUTSIDE_CORE_JOB in rec['checks']['attest_failures']
    assert rec['verdict'] == FAIL


def test_launcher_missing_from_ancestors_is_inconclusive_never_pass(fake, tmp_path, helper,
                                                                    monkeypatch):
    b = fake(proc_info=info(ancestors=('explorer.exe',)))
    _, rec = run(b, tmp_path, helper, monkeypatch)
    assert attest.LAUNCHER_UNPROVEN in rec['checks']['attest_failures']
    assert rec['verdict'] == INCONCLUSIVE


def test_helper_gone_before_attestation_is_inconclusive(fake, tmp_path, helper, monkeypatch):
    b = fake(proc_info=info(alive=False), active=False)
    _, rec = run(b, tmp_path, helper, monkeypatch)
    assert attest.DEAD in rec['checks']['attest_failures']
    assert rec['verdict'] == INCONCLUSIVE


def test_identity_sid_other_than_granted_is_fail(fake, tmp_path, helper, monkeypatch):
    b = fake(identity=(1, OTHER_SID))
    _, rec = run(b, tmp_path, helper, monkeypatch)
    assert rec['checks']['identity_ok'] is False
    assert rec['verdict'] == FAIL


def test_unread_identity_is_inconclusive_not_fail(fake, tmp_path, helper, monkeypatch):
    b = fake(identity=None)
    _, rec = run(b, tmp_path, helper, monkeypatch)
    assert rec['checks']['identity_ok'] is None
    assert rec['verdict'] == INCONCLUSIVE


def test_cleanup_runs_after_a_plain_exception(fake, tmp_path, helper, monkeypatch):
    b = fake(raise_at='connect')
    code, rec = run(b, tmp_path, helper, monkeypatch)
    assert code == 0
    assert rec['verdict'] == INCONCLUSIVE
    assert rec['exception'] == 'RuntimeError'
    for step in ('close_process', 'close_job', 'close_pipe', 'delete_profile'):
        assert step in b.log
    assert b.deleted and b.deleted[0].startswith(P.PROFILE_PREFIX)


def test_probe_step_error_is_recorded_with_code_and_cleans_up(fake, tmp_path, helper,
                                                              monkeypatch):
    b = fake(raise_at='connect', error=ProbeStepError('ConnectNamedPipe', 232))
    _, rec = run(b, tmp_path, helper, monkeypatch)
    assert rec['checks']['error'] == {'step': 'ConnectNamedPipe', 'code': 232}
    assert rec['verdict'] == INCONCLUSIVE
    assert 'close_job' in b.log and 'close_pipe' in b.log


def test_snapshot_change_is_recorded_for_the_owner_stop(fake, tmp_path, helper, monkeypatch):
    b = fake(loopback=('same', 'changed'))
    _, rec = run(b, tmp_path, helper, monkeypatch)
    assert rec['snapshot_same'] is False
    assert rec['verdict'] == PASS  # section 8: a snapshot change stops the session, it is not a verdict


@pytest.mark.parametrize('case, over, expect', [
    ('all good', {}, PASS),
    ('unknown pid', {'attest_failures': [attest.UNKNOWN_PID]}, FAIL),
    ('outside job', {'attest_failures': [attest.OUTSIDE_CORE_JOB]}, FAIL),
    ('sid differs', {'identity_ok': False}, FAIL),
    ('pid reuse', {'attest_failures': [attest.CREATION_TIME_MISMATCH]}, INCONCLUSIVE),
    ('launcher unproven', {'attest_failures': [attest.LAUNCHER_UNPROVEN]}, INCONCLUSIVE),
    ('dead helper', {'attest_failures': [attest.DEAD], 'helper_alive': False}, INCONCLUSIVE),
    ('reader error', {'attest_failures': [attest.READER_ERROR]}, INCONCLUSIVE),
    ('step error', {'error': {'step': 'x', 'code': 5}}, INCONCLUSIVE),
    ('identity unread', {'identity_ok': None}, INCONCLUSIVE),
    ('nb not pass', {'nb_verdict': FAIL}, INCONCLUSIVE),
])
def test_verdict_table(case, over, expect):
    obs = {'attest_ok': True, 'attest_failures': [], 'identity_ok': True, 'helper_alive': True,
           'error': None, 'nb_verdict': PASS}
    obs.update(over)
    assert P.verdict(obs) == expect, case


def test_fail_beats_inconclusive():
    obs = {'attest_ok': False, 'attest_failures': [attest.LAUNCHER_UNPROVEN, attest.UNKNOWN_PID],
           'identity_ok': True, 'helper_alive': True, 'error': None, 'nb_verdict': PASS}
    assert P.verdict(obs) == FAIL


def test_default_mode_prints_plan_and_calls_no_binding(capsys):
    assert P.main([], bindings_factory=boom) == 0
    out = capsys.readouterr().out
    assert P.OWNER_ENV in out


def test_run_without_owner_env_refuses(monkeypatch, tmp_path, helper):
    monkeypatch.delenv(P.OWNER_ENV, raising=False)
    assert P.main(['--run', '--helper', str(helper), '--helper-sha256', 'x'],
                  bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_with_wrong_owner_hash_refuses(monkeypatch, tmp_path, helper):
    monkeypatch.setenv(P.OWNER_ENV, 'b' * 40)
    assert P.main(['--run', '--helper', str(helper), '--helper-sha256', 'x'],
                  bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_without_helper_or_with_wrong_sha_refuses(monkeypatch, tmp_path, helper):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    assert P.main(['--run'], bindings_factory=boom, owner=lambda: OWNER) == 2
    assert P.main(['--run', '--helper', str(helper), '--helper-sha256', '0' * 64],
                  bindings_factory=boom, owner=lambda: OWNER) == 2


def test_nb_not_pass_writes_inconclusive_and_calls_no_binding(monkeypatch, tmp_path, helper):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    out = tmp_path / 'r.json'
    code = P.main(['--run', '--helper', str(helper), '--helper-sha256', sha256_of(helper),
                   '--out', str(out)], bindings_factory=boom, owner=lambda: OWNER)
    assert code == 0
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['verdict'] == INCONCLUSIVE
    assert rec['reason'] == 'nb_not_pass'


def test_record_holds_codes_and_verdicts_only(fake, tmp_path, helper, monkeypatch):
    b = fake()
    _, rec = run(b, tmp_path, helper, monkeypatch)
    text = json.dumps(rec)
    assert SID not in text
    assert str(helper) not in text
    assert rec['sid'] == P.SID_REDACTED
    assert rec['helper_sha256'] == sha256_of(helper)
    assert rec['checks']['helper_exit_code'] == P.ALIVE
