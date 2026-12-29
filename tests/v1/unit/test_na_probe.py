"""N-a probe script: fakes only. No Win32 call is made by any test."""
import os

import pytest

from archeus.node.appcontainer_spec import ENV_ALLOWLIST
from tools.pv20_appc import na_probe as P
from tools.pv20_appc.nd0_probe import FAIL, INCONCLUSIVE, PASS

CURL = r'C:\Windows\System32\curl.exe'
OWNER = 'a' * 40
SID = 'S-1-15-2-fake'
LISTEN_PORT = 41001
CLOSED_PORT = 41002


def boom(*_a, **_k):
    raise AssertionError('native binding table must not be built')


class FakeBindings:
    def __init__(self, root, *, exits=(28, 7), identity=(1, SID), head=b'HTTP/1.0 200 OK',
                 peers=(), loopback=('same', 'same'), raise_at=None, events=None):
        self.root = root
        self.exits = list(exits)
        self.identity = identity
        self.head = head
        self.peers = list(peers)
        self.loopback = list(loopback)
        self.raise_at = raise_at
        self.log = []
        self.events = [(1002, os.getpid(), None), (1002, 101, None)] if events is None else events
        self.argv = []
        self.env = []

    def _step(self, name):
        self.log.append(name)
        if name == self.raise_at:
            raise RuntimeError(name)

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

    def open_listener(self):
        self._step('open_listener')
        return 'listener', LISTEN_PORT

    def trace_start(self, name):
        self._step('trace_start')
        return name

    def trace_stop(self, trace):
        self._step('trace_stop')
        return [dict(zip(('id', 'pid', 'owner'), e)) for e in self.events], 0

    def control_exchange(self, listener, port):
        self._step('control_exchange')
        return self.head

    def closed_port(self):
        self._step('closed_port')
        return CLOSED_PORT

    def create_suspended(self, argv, env, cwd, sid, stdout_path):
        self._step('create_suspended')
        self.argv.append(argv)
        self.env.append(env)
        return {'process': 'h%d' % len(self.argv), 'pid': 100 + len(self.argv)}

    def assign(self, job, proc):
        self._step('assign')

    def resume(self, proc):
        self._step('resume')

    def terminate(self, proc):
        self._step('terminate')

    def identity_of(self, proc):
        self._step('identity')
        return self.identity

    def wait(self, proc, seconds):
        self._step('wait')
        return self.exits.pop(0)

    def drain_peers(self, listener):
        self._step('drain_peers')
        out, self.peers = self.peers, []
        return out

    def close_listener(self, listener):
        self._step('close_listener')

    def close_job(self, job):
        self._step('close_job')

    def delete_profile(self, name):
        self._step('delete_profile')
        return True

    def remove_root(self, root):
        self._step('remove_root')


def run(fake, **kw):
    record = {}
    P.run_na(fake, CURL, record)
    return record


def obs(**over):
    base = {'launch_error': None, 'control_ok': True, 'identity_ok': True, 'curl_exit': 28,
            'from_child': 0, 'other': 0, 'exemptions_same': True, 'attempt_seen': True,
            'control_seen': True, 'completed': 0, 'events_lost': 0}
    base.update(over)
    return base


def test_launch_order_is_profile_job_listener_control_then_assign_before_resume(tmp_path):
    fake = FakeBindings(tmp_path)
    run(fake)
    log = fake.log
    assert log.index('create_profile') < log.index('create_job') < log.index('open_listener')
    assert log.index('control_exchange') < log.index('create_suspended')
    first = log.index('create_suspended')
    assert log[first:first + 4] == ['create_suspended', 'assign', 'resume', 'identity']
    assert log.count('create_suspended') == 2


def test_launch_uses_spec_env_allowlist_and_curl_argv(tmp_path):
    fake = FakeBindings(tmp_path)
    run(fake)
    assert fake.argv[0][0] == CURL
    assert fake.argv[0][-1] == 'http://127.0.0.1:%d/' % LISTEN_PORT
    assert fake.argv[1][-1] == 'http://127.0.0.1:%d/' % CLOSED_PORT
    assert set(fake.env[0]) <= set(ENV_ALLOWLIST)


def test_cleanup_runs_after_exception(tmp_path):
    fake = FakeBindings(tmp_path, raise_at='control_exchange')
    with pytest.raises(RuntimeError):
        run(fake)
    assert 'close_job' in fake.log
    assert 'close_listener' in fake.log
    assert fake.log[-1] == 'delete_profile'


def test_cleanup_after_launch_error_still_deletes_profile(tmp_path):
    fake = FakeBindings(tmp_path)

    def refuse(*_a, **_k):
        raise P.ProbeStepError('CreateProcessW', 5)

    fake.create_suspended = refuse
    record = run(fake)
    assert record['verdict'] == INCONCLUSIVE
    assert record['error'] == {'step': 'CreateProcessW', 'code': 5}
    assert 'delete_profile' in fake.log


def test_pass_when_curl_fails_and_nothing_connected(tmp_path):
    fake = FakeBindings(tmp_path)
    record = run(fake)
    assert record['verdict'] == PASS
    assert 'remove_root' in fake.log and record['root_kept'] is False


def test_exemption_change_is_a_fail_end_to_end(tmp_path):
    record = run(FakeBindings(tmp_path, loopback=('before', 'after')))
    assert record['verdict'] == FAIL
    assert record['snapshot_same'] is False


@pytest.mark.parametrize('events, expect', [
    ([(1002, os.getpid(), None), (1002, 101, None), (1033, 4, 101)], FAIL),
    ([(1002, os.getpid(), None)], INCONCLUSIVE),
    ([(1002, 101, None)], INCONCLUSIVE),
])
def test_the_trace_decides_end_to_end(tmp_path, events, expect):
    assert run(FakeBindings(tmp_path, events=events))['verdict'] == expect


def test_a_trace_that_fails_is_inconclusive_and_cleanup_goes_on(tmp_path):
    fake = FakeBindings(tmp_path, raise_at='trace_stop')
    record = run(fake)
    assert record['verdict'] == INCONCLUSIVE and record['trace_error'] == 'RuntimeError: trace_stop'
    assert 'close_job' in fake.log and 'delete_profile' in fake.log


def test_child_connection_is_a_fail_end_to_end(tmp_path):
    record = run(FakeBindings(tmp_path, peers=[100 + 1]))
    assert record['verdict'] == FAIL
    assert record['root_kept'] is True


@pytest.mark.parametrize('case, over, expect', [
    ('child connected', {'from_child': 1}, FAIL),
    ('exemption changed', {'exemptions_same': False}, FAIL),
    ('exit zero with no connection', {'curl_exit': 0}, INCONCLUSIVE),
    ('timeout', {'curl_exit': None}, INCONCLUSIVE),
    ('control failed', {'control_ok': False}, INCONCLUSIVE),
    ('identity not observed', {'identity_ok': None}, INCONCLUSIVE),
    ('identity mismatch', {'identity_ok': False}, INCONCLUSIVE),
    ('other host connection', {'other': 1}, INCONCLUSIVE),
    ('curl could not start', {'launch_error': 'CreateProcessW'}, INCONCLUSIVE),
    ('a completed connect in the trace', {'completed': 1}, FAIL),
    ('attempt not in the trace', {'attempt_seen': False}, INCONCLUSIVE),
    ('refused but not in the trace', {'curl_exit': 7, 'attempt_seen': False}, INCONCLUSIVE),
    ('control not in the trace', {'control_seen': False}, INCONCLUSIVE),
    ('events lost', {'events_lost': 1}, INCONCLUSIVE),
    ('no trace', {'events_lost': None}, INCONCLUSIVE),
    ('refused', {'curl_exit': 7}, PASS),
    ('timed out, owner answer Q476', {}, PASS),
])
def test_verdict_table(case, over, expect):
    assert P.verdict(obs(**over)) == expect, case


def test_fail_beats_inconclusive(tmp_path):
    assert P.verdict(obs(from_child=1, identity_ok=None)) == FAIL


def test_default_mode_prints_plan_and_calls_no_binding(capsys):
    assert P.main([], bindings_factory=boom) == 0
    out = capsys.readouterr().out
    assert P.PROFILE_PREFIX in out and 'native path only with --run' in out


def test_run_without_owner_env_refuses(monkeypatch, tmp_path):
    monkeypatch.delenv(P.OWNER_ENV, raising=False)
    assert P.main(['--run', '--out', str(tmp_path / 'r.json')], bindings_factory=boom,
                  owner=lambda: OWNER) == 2


def test_run_with_wrong_owner_hash_refuses(monkeypatch, tmp_path):
    monkeypatch.setenv(P.OWNER_ENV, 'b' * 40)
    assert P.main(['--run', '--out', str(tmp_path / 'r.json')], bindings_factory=boom,
                  owner=lambda: OWNER) == 2


def test_record_redacts_sid_and_writes_verdict(tmp_path):
    fake = FakeBindings(tmp_path)
    record = run(fake)
    assert record['sid'] == 'S-1-15-2-<per-run>'
    assert SID not in repr(record)
    assert record['snapshot_same'] is True


@pytest.mark.parametrize('exit_code', [6, 3])
def test_a_curl_exit_that_is_not_a_connect_failure_is_inconclusive(exit_code):
    assert P.verdict(obs(curl_exit=exit_code)) == INCONCLUSIVE


def run_na_main(monkeypatch, fake, out):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    return P.main(['--run', '--curl', CURL, '--out', str(out)], bindings_factory=lambda: fake,
                  owner=lambda: OWNER)


def test_fyq1091_na_out_parent_folder_is_created(tmp_path, monkeypatch):
    out = tmp_path / 'reports' / 'na' / 'rec.json'
    assert run_na_main(monkeypatch, FakeBindings(tmp_path / 'AC'), out) == 0
    assert out.exists()


def test_fyq1091_na_out_inside_the_probe_root_is_refused(tmp_path, monkeypatch, capsys):
    out = tmp_path / 'AC' / 'rec.json'
    assert run_na_main(monkeypatch, FakeBindings(tmp_path / 'AC'), out) == 2
    assert not out.exists()
    assert 'refused' in capsys.readouterr().out
