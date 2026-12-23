"""N-b probe script: fakes only. No Win32 call is made by any test."""
import hashlib
import json
import re
import threading
from pathlib import Path

import pytest

from archeus.node.appcontainer_spec import ENV_ALLOWLIST
from tools.pv20_appc import nb_probe as P
from tools.pv20_appc.nd0_probe import ProbeStepError

OWNER = 'a' * 40
SID_A = 'S-1-15-2-1111'
SID_B = 'S-1-15-2-2222'
HELPER_BYTES = b'MZ fake helper'
HELPER_SHA = hashlib.sha256(HELPER_BYTES).hexdigest()
RW = 0x12019F
GOOD = {
    'dacl_ok': True,
    'helper_a': {'code': 0, 'exit': 0},
    'server_a': {'error': None, 'bytes_ok': True, 'pid_is_helper': True},
    'helper_b': {'code': 5, 'exit': 5},
    'extra_connections': 0,
}


def boom(*_a, **_k):
    raise AssertionError('native binding table must not be built')


def real_helper(tmp_path, name='probe-helper.exe', data=HELPER_BYTES):
    src = tmp_path / 'src' / name
    src.parent.mkdir(exist_ok=True)
    src.write_bytes(data)
    return src


class FakeNb:
    def __init__(self, tmp, codes=(0, 5), payload=P.TOKEN, b_connects=False, fail=None,
                 raise_at_wait=None, dacl_override=None, use_stdout=True):
        self.tmp = Path(tmp)
        self.codes = list(codes)
        self.payload = payload
        self.b_connects = b_connects
        self.fail = fail
        self.raise_at_wait = raise_at_wait
        self.dacl_override = dacl_override
        self.use_stdout = use_stdout
        self.log, self.argv, self.children, self.waits = [], [], [], []
        self.grants, self.accepts = None, 0
        self.a_started = threading.Event()

    def _tag(self, name):
        return name.rsplit('.', 1)[1]

    def create_profile(self, name):
        tag = self._tag(name)
        self.log.append('create_profile:' + tag)
        if self.fail == 'profile_b' and tag == 'b':
            raise ProbeStepError('profile create', '0x80070005')
        root = self.tmp / tag
        root.mkdir(parents=True, exist_ok=True)
        return (SID_A if tag == 'a' else SID_B), root

    def create_job(self):
        self.log.append('create_job')
        return 'job'

    def create_pipe(self, name, grants):
        self.log.append('create_pipe')
        self.grants = grants
        if self.fail == 'pipe':
            raise ProbeStepError('CreateNamedPipeW', 5)
        return 'pipe-h'

    def read_dacl(self, handle):
        self.log.append('read_dacl')
        if self.dacl_override is not None:
            return self.dacl_override
        return P.pipe_sddl(self.grants)

    def accept(self, handle):
        self.log.append('accept')
        self.accepts += 1
        if self.accepts == 1:
            self.a_started.wait(2)  # a real ConnectNamedPipe blocks until the client connects
            return 'conn-a'
        if self.b_connects:
            return 'conn-b'
        raise ProbeStepError('ConnectNamedPipe', 995)

    def read(self, conn, n):
        self.log.append('read')
        return self.payload

    def client_pid(self, conn):
        self.log.append('client_pid')
        return self.children[0]['pid'] if conn == 'conn-a' else 0

    def disconnect(self, conn):
        self.log.append('disconnect')

    def close_pipe(self, handle):
        self.log.append('close_pipe')

    def create_suspended(self, argv, env, cwd, sid, stdout_path):
        label = 'A' if sid == SID_A else 'B'
        self.log.append('create_suspended:' + label)
        idx = len(self.children)
        code = self.codes[idx]
        stdout_path.write_text(str(code) if (self.use_stdout and code is not None) else '')
        self.argv.append(list(argv))
        self.children.append({'pid': 1000 + idx, 'code': code, 'sid': sid, 'env': dict(env)})
        if idx == 0:
            self.a_started.set()
        return self.children[-1]

    def assign(self, job, proc):
        self.log.append('assign')

    def resume(self, proc):
        self.log.append('resume')

    def abandon(self, proc):
        self.log.append('abandon')

    def wait(self, proc, seconds):
        self.log.append('wait')
        self.waits.append(proc)
        if len(self.waits) - 1 == self.raise_at_wait:
            raise RuntimeError('boom')
        return proc['code']

    def close_job(self, job):
        self.log.append('close_job')

    def delete_profile(self, name):
        self.log.append('delete_profile:' + self._tag(name))
        return True


def run_pass(tmp_path, monkeypatch, fb, extra=()):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    helper = real_helper(tmp_path)
    out = tmp_path / 'rec.json'
    rc = P.main(['--run', '--helper', str(helper), '--helper-sha256', HELPER_SHA,
                 '--out', str(out), *extra],
                bindings_factory=lambda: fb, owner=lambda: OWNER)
    return rc, json.loads(out.read_text(encoding='utf-8'))


def ordered(log):
    skip = {'accept', 'read', 'client_pid', 'disconnect', 'read_dacl'}
    return [e for e in log if e not in skip]


def test_default_mode_prints_plan_and_calls_no_win32(monkeypatch, capsys):
    monkeypatch.setattr(P, 'native_bindings', boom)
    assert P.main([], owner=boom) == 0
    out = capsys.readouterr().out
    assert P.PROFILE_PREFIX in out
    assert P.OWNER_ENV in out
    assert 'GRGW' in out
    assert 'NBTOKEN1' in out


def test_run_without_owner_variable_refuses(monkeypatch, tmp_path):
    monkeypatch.delenv(P.OWNER_ENV, raising=False)
    helper = real_helper(tmp_path)
    assert P.main(['--run', '--helper', str(helper), '--helper-sha256', HELPER_SHA],
                  bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_with_mismatched_owner_commit_refuses(monkeypatch, tmp_path):
    monkeypatch.setenv(P.OWNER_ENV, 'b' * 40)
    helper = real_helper(tmp_path)
    assert P.main(['--run', '--helper', str(helper), '--helper-sha256', HELPER_SHA],
                  bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_without_helper_refuses(monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    assert P.main(['--run'], bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_refuses_a_cmd_shim_helper(monkeypatch, tmp_path):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    shim = real_helper(tmp_path, name='helper.cmd')
    assert P.main(['--run', '--helper', str(shim), '--helper-sha256', HELPER_SHA],
                  bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_with_wrong_helper_hash_refuses(monkeypatch, tmp_path):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    helper = real_helper(tmp_path)
    assert P.main(['--run', '--helper', str(helper), '--helper-sha256', 'f' * 64],
                  bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_order_pipe_before_launch_then_relisten_before_b(tmp_path, monkeypatch):
    fb = FakeNb(tmp_path / 'AC')
    rc, rec = run_pass(tmp_path, monkeypatch, fb)
    assert rc == 0
    assert ordered(fb.log) == [
        'create_profile:a', 'create_profile:b', 'create_pipe', 'create_job',
        'create_suspended:A', 'assign', 'resume', 'wait',
        'create_suspended:B', 'assign', 'resume', 'wait',
        'close_job', 'close_pipe', 'delete_profile:a', 'delete_profile:b',
    ]
    i_wait_a = fb.log.index('wait')
    assert fb.log.index('disconnect') > i_wait_a
    assert fb.log.index('disconnect') < fb.log.index('create_suspended:B')
    assert rec['verdict'] == 'PASS'


def test_pipe_dacl_grants_exactly_profile_a(tmp_path, monkeypatch):
    fb = FakeNb(tmp_path / 'AC')
    _rc, rec = run_pass(tmp_path, monkeypatch, fb)
    assert fb.grants == [{'sid': SID_A, 'rights': 'GRGW'}]
    sddl = P.pipe_sddl(fb.grants)
    assert sddl.count('(') == 1 and SID_A in sddl and SID_B not in sddl
    assert rec['dacl'] == [{'type': 'A', 'sid': P.SID_REDACTED, 'mask': RW}]
    assert rec['dacl_ok'] is True


def test_helper_a_and_b_each_run_from_their_own_profile_root(tmp_path, monkeypatch):
    fb = FakeNb(tmp_path / 'AC')
    run_pass(tmp_path, monkeypatch, fb)
    assert Path(fb.argv[0][0]).parent == tmp_path / 'AC' / 'a' / 'bin'
    assert Path(fb.argv[1][0]).parent == tmp_path / 'AC' / 'b' / 'bin'
    assert fb.argv[0][1].startswith(P.PIPE_PREFIX)
    assert fb.argv[0][1] == fb.argv[1][1]


def test_b_connect_is_refused_when_b_reports_access_denied(tmp_path, monkeypatch):
    fb = FakeNb(tmp_path / 'AC', codes=(0, 5))
    _rc, rec = run_pass(tmp_path, monkeypatch, fb)
    assert rec['helper_b']['code'] == 5
    assert rec['verdict'] == 'PASS'


def test_b_opening_the_pipe_is_fail(tmp_path, monkeypatch):
    fb = FakeNb(tmp_path / 'AC', codes=(0, 0))
    _rc, rec = run_pass(tmp_path, monkeypatch, fb)
    assert rec['verdict'] == 'FAIL'


def test_b_busy_code_is_inconclusive_not_a_refusal(tmp_path, monkeypatch):
    fb = FakeNb(tmp_path / 'AC', codes=(0, 231))
    _rc, rec = run_pass(tmp_path, monkeypatch, fb)
    assert rec['verdict'] == 'INCONCLUSIVE'


def test_b_connection_during_its_attempt_is_inconclusive(tmp_path, monkeypatch):
    fb = FakeNb(tmp_path / 'AC', b_connects=True)
    _rc, rec = run_pass(tmp_path, monkeypatch, fb)
    assert rec['extra_connections'] == 1
    assert rec['verdict'] == 'INCONCLUSIVE'


@pytest.mark.parametrize('kwargs', [{'fail': 'profile_b'}, {'fail': 'pipe'},
                                    {'raise_at_wait': 0}])
def test_cleanup_runs_after_an_exception_at_each_stage(tmp_path, monkeypatch, kwargs):
    fb = FakeNb(tmp_path / 'AC', **kwargs)
    rc, rec = run_pass(tmp_path, monkeypatch, fb)
    assert rc == 0
    assert rec['verdict'] == 'INCONCLUSIVE'
    assert 'delete_profile:a' in fb.log and 'delete_profile:b' in fb.log
    assert fb.log.index('delete_profile:a') < fb.log.index('delete_profile:b')
    if 'raise_at_wait' in kwargs:
        assert fb.log.index('close_job') < fb.log.index('delete_profile:a')


def test_helper_result_is_the_stdout_integer_or_the_exit_code_when_stdout_is_empty():
    assert P.parse_helper('5', 0) == 5
    assert P.parse_helper('  0\r\n', 0) == 0
    assert P.parse_helper('', 5) == 5
    assert P.parse_helper('abc', 0) is None
    assert P.parse_helper('0x5', 0) is None
    assert P.parse_helper('5', 5) == 5
    assert P.parse_helper('', 0xC0000005) is None
    assert P.parse_helper('', None) is None


def test_parse_dacl_reads_one_grant_and_rejects_unknown_rights():
    sddl = 'D:(A;;GRGW;;;%s)' % SID_A
    assert P.parse_dacl(sddl) == [{'type': 'A', 'sid': SID_A, 'mask': RW}]
    assert P.parse_dacl('D:(A;;0x12019f;;;%s)' % SID_A)[0]['mask'] == RW
    assert P.parse_dacl('D:(A;;XX;;;%s)' % SID_A) is None
    assert P.parse_dacl('D:(A;;GRGW;;;%s)(A;;GR;;;S-1-1-0)' % SID_A)[1]['sid'] == 'S-1-1-0'


def test_dacl_check_needs_exactly_a_read_write_grant_for_a():
    assert P.dacl_ok([{'type': 'A', 'sid': SID_A, 'mask': RW}], SID_A) is True
    assert P.dacl_ok([{'type': 'A', 'sid': SID_B, 'mask': RW}], SID_A) is False
    assert P.dacl_ok([{'type': 'A', 'sid': SID_A, 'mask': RW}, {'type': 'A', 'sid': 'S-1-1-0', 'mask': RW}],
                     SID_A) is False
    assert P.dacl_ok([{'type': 'A', 'sid': SID_A, 'mask': 0x80000000}], SID_A) is False
    assert P.dacl_ok(None, SID_A) is None


@pytest.mark.parametrize('change, want', [
    ({}, 'PASS'),
    ({'dacl_ok': False}, 'FAIL'),
    ({'dacl_ok': None}, 'INCONCLUSIVE'),
    ({'helper_a': {'code': 5, 'exit': 5}}, 'FAIL'),
    ({'helper_a': {'code': 5, 'exit': 5}, 'dacl_ok': None}, 'INCONCLUSIVE'),
    ({'helper_a': {'code': None, 'exit': 0}}, 'INCONCLUSIVE'),
    ({'error': {'step': 'CreateProcessW', 'code': 2}}, 'INCONCLUSIVE'),
    ({'server_a': {'error': 995, 'bytes_ok': None, 'pid_is_helper': None}}, 'INCONCLUSIVE'),
    ({'server_a': {'error': None, 'bytes_ok': False, 'pid_is_helper': True}}, 'INCONCLUSIVE'),
    ({'server_a': {'error': None, 'bytes_ok': True, 'pid_is_helper': False}}, 'INCONCLUSIVE'),
    ({'helper_b': {'code': 0, 'exit': 0}}, 'FAIL'),
    ({'helper_b': {'code': 231, 'exit': 231}}, 'INCONCLUSIVE'),
    ({'helper_b': {'code': None, 'exit': None}}, 'INCONCLUSIVE'),
    ({'extra_connections': 1}, 'INCONCLUSIVE'),
    ({'helper_b': {'code': 0, 'exit': 0}, 'helper_a': {'code': None, 'exit': 0}}, 'FAIL'),
])
def test_verdict_table_of_section_4(change, want):
    record = dict(GOOD, **change)
    assert P.classify(record) == want


def test_record_holds_no_real_sid_and_no_path(tmp_path, monkeypatch):
    fb = FakeNb(tmp_path / 'AC')
    _rc, rec = run_pass(tmp_path, monkeypatch, fb)
    text = json.dumps(rec)
    assert SID_A not in text and SID_B not in text
    assert str(tmp_path) not in text
    assert rec['helper_source_unchanged'] is True
    assert all(v is True for v in rec['deleted'].values())


def test_child_env_is_the_allowed_keys_and_every_folder_is_the_containers(tmp_path):
    env = P.child_env(tmp_path)
    assert set(env) == set(ENV_ALLOWLIST) == {'PATH', 'SYSTEMROOT', 'TEMP', 'TMP', 'USERPROFILE',
                                              'APPDATA', 'LOCALAPPDATA'}
    assert {v for k, v in env.items() if k not in ('PATH', 'SYSTEMROOT')} == {str(tmp_path / 'tmp')}


def test_the_helper_source_is_not_changed_by_a_run(tmp_path, monkeypatch):
    fb = FakeNb(tmp_path / 'AC')
    helper = real_helper(tmp_path)
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    P.main(['--run', '--helper', str(helper), '--helper-sha256', HELPER_SHA,
            '--out', str(tmp_path / 'r.json')],
           bindings_factory=lambda: fb, owner=lambda: OWNER)
    assert helper.read_bytes() == HELPER_BYTES


def test_every_bound_win32_function_declares_a_restype():
    src = Path(P.__file__).read_text(encoding='utf-8')
    bound = re.findall(r'^\s+(\w+) = (?:kernel32|advapi32|userenv|ole32)\.\w+$', src, re.M)
    assert len(bound) >= 8
    assert [n for n in bound if '%s.restype = ' % n not in src] == []


def test_native_frees_match_the_api_that_allocated():
    src = Path(P.__file__).read_text(encoding='utf-8')
    assert 'LocalFree(sd)' in src
    assert 'LocalFree(text.value)' in src


def test_module_top_level_imports_no_ctypes():
    src = Path(P.__file__).read_text(encoding='utf-8')
    assert not re.search(r'^(import ctypes|from ctypes)', src, re.M)


@pytest.mark.parametrize('change', [{'stage_ok': False}, {'helper_source_unchanged': False}])
def test_fyq1078_a_staged_copy_that_is_not_the_hashed_bytes_is_fail(change):
    assert P.classify(dict(GOOD, **change)) == 'FAIL'


def test_fyq1078_nb_main_exits_2_on_fail(monkeypatch, tmp_path):
    helper = real_helper(tmp_path)
    def fail_run(b, helper_path, record):
        record['verdict'] = 'FAIL'
        return record
    monkeypatch.setattr(P, 'run_nb', fail_run)
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    rc = P.main(['--run', '--helper', str(helper), '--helper-sha256', HELPER_SHA,
                 '--out', str(tmp_path / 'r.json')],
                bindings_factory=lambda: object(), owner=lambda: OWNER)
    assert rc == 2


def run_nb_main(tmp_path, monkeypatch, fb, out):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    helper = real_helper(tmp_path)
    return P.main(['--run', '--helper', str(helper), '--helper-sha256', HELPER_SHA,
                   '--out', str(out)], bindings_factory=lambda: fb, owner=lambda: OWNER)


def test_fyq1091_nb_out_parent_folder_is_created(tmp_path, monkeypatch):
    out = tmp_path / 'reports' / 'nb' / 'rec.json'
    assert run_nb_main(tmp_path, monkeypatch, FakeNb(tmp_path / 'AC'), out) == 0
    assert json.loads(out.read_text(encoding='utf-8'))['verdict'] == 'PASS'


def test_fyq1091_nb_out_inside_a_probe_root_is_refused(tmp_path, monkeypatch, capsys):
    out = tmp_path / 'AC' / 'a' / 'rec.json'
    assert run_nb_main(tmp_path, monkeypatch, FakeNb(tmp_path / 'AC'), out) == 2
    assert not out.exists()
    assert 'refused' in capsys.readouterr().out


class CleanupFails(FakeNb):
    def close_job(self, job):
        super().close_job(job)
        raise RuntimeError('close_job')

    def delete_profile(self, name):
        if self._tag(name) == 'a':
            self.log.append('delete_profile:a')
            raise RuntimeError('delete_profile')
        return super().delete_profile(name)


def test_fyq1091_nb_a_failed_cleanup_step_is_recorded_and_the_rest_still_run(tmp_path, monkeypatch):
    fb = CleanupFails(tmp_path / 'AC')
    _rc, rec = run_pass(tmp_path, monkeypatch, fb)
    assert 'delete_profile:b' in fb.log
    assert set(rec['deleted']) == set(rec['profiles'])
    assert [e['step'] for e in rec['cleanup_errors']] == ['close_job', 'delete_profile']
