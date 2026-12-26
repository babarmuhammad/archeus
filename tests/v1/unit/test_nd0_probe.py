"""N-d0 probe script: fakes only. No Win32 call is made by any test."""
import os
import hashlib
import json
import re
from pathlib import Path

import pytest

from tools.pv20_appc import nd0_probe as P

CLI = r'C:\Users\probe\claude.exe'
OWNER = 'a' * 40
CLI_BYTES = b'MZ fake cli'


def boom(*_a, **_k):
    raise AssertionError('native binding table must not be built')


def real_cli(tmp_path):
    cli = tmp_path / 'src' / 'claude.exe'
    cli.parent.mkdir(exist_ok=True)
    cli.write_bytes(CLI_BYTES)
    return cli


class FakeBindings:
    def __init__(self, root, codes=(0, 1), wait_raises=False, assign_raises=False,
                 write_print=True):
        self.root = root
        self.codes = list(codes)
        self.wait_raises = wait_raises
        self.assign_raises = assign_raises
        self.write_print = write_print
        self.log = []
        self.argv = []
        self.envs = []
        self.proc_n = 0

    def create_profile(self, name):
        self.log.append('create_profile')
        return 'S-1-15-2-fake', self.root

    def create_job(self):
        self.log.append('create_job')
        return 'job'

    def create_suspended(self, argv, env, cwd, sid, stdout_path):
        self.log.append('create_suspended:' + argv[1])
        self.argv.append(argv)
        self.envs.append(env)
        if argv[1] == '--version':
            stdout_path.write_text('2.1.198 (Claude Code)')
        elif self.write_print:
            (self.root / 'config' / 'session.json').write_text('{}')
        self.proc_n += 1
        return {'id': self.proc_n}

    def assign(self, job, proc):
        self.log.append('assign')
        if self.assign_raises:
            raise P.ProbeStepError('AssignProcessToJobObject', 5)

    def resume(self, proc):
        self.log.append('resume')

    def abandon(self, proc):
        self.log.append('abandon')

    def wait(self, proc, seconds):
        self.log.append('wait')
        if self.wait_raises:
            raise RuntimeError('boom')
        return self.codes.pop(0)

    def close_job(self, job):
        self.log.append('close_job')

    def delete_profile(self, name):
        self.log.append('delete_profile')
        return True


def test_default_mode_prints_plan_and_calls_no_win32(monkeypatch, capsys):
    monkeypatch.setattr(P, 'native_bindings', boom)
    assert P.main([], owner=boom) == 0
    out = capsys.readouterr().out
    assert P.PROFILE_PREFIX in out
    assert P.OWNER_ENV in out


def test_run_without_owner_variable_refuses(monkeypatch):
    monkeypatch.delenv(P.OWNER_ENV, raising=False)
    assert P.main(['--run', '--cli', CLI], bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_with_mismatched_owner_commit_refuses(monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, 'b' * 40)
    assert P.main(['--run', '--cli', CLI], bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_refuses_a_cmd_shim(monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    shim = r'C:\Users\probe\AppData\Roaming\npm\claude.cmd'
    assert P.main(['--run', '--cli', shim], bindings_factory=boom, owner=lambda: OWNER) == 2


def test_run_order_is_create_suspend_assign_resume_then_cleanup(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    (tmp_path / 'AC').mkdir()
    fb = FakeBindings(tmp_path / 'AC', codes=(0, 1))
    out = tmp_path / 'rec.json'
    rc = P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(out)],
                bindings_factory=lambda: fb, owner=lambda: OWNER)
    assert rc == 0
    assert fb.log == [
        'create_profile', 'create_job',
        'create_suspended:--version', 'assign', 'resume', 'wait',
        'create_suspended:-p', 'assign', 'resume', 'wait',
        'close_job', 'delete_profile',
    ]
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['verdict'] == 'PASS'
    assert rec['version']['exit'] == 0 and rec['print']['config_dir_written'] is True


def test_cleanup_runs_after_exception(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    (tmp_path / 'AC').mkdir()
    fb = FakeBindings(tmp_path / 'AC', wait_raises=True)
    out = tmp_path / 'rec.json'
    rc = P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(out)],
                bindings_factory=lambda: fb, owner=lambda: OWNER)
    assert rc == 0
    assert fb.log[-2:] == ['close_job', 'delete_profile']
    assert json.loads(out.read_text(encoding='utf-8'))['verdict'] == 'INCONCLUSIVE'


@pytest.mark.parametrize('code, text, expected', [
    (None, '', 'INCONCLUSIVE'),
    (0xC0000135, '', 'FAIL'),
    (0, '2.1.198', 'PASS'),
    (0, '', 'FAIL'),
])
def test_classify_version(code, text, expected):
    assert P.classify_version(code, text) == expected


@pytest.mark.parametrize('code, written, expected', [
    (None, False, 'INCONCLUSIVE'),
    (0xC0000022, True, 'FAIL'),
    (1, False, 'INCONCLUSIVE'),
    (1, True, 'PASS'),
])
def test_classify_print(code, written, expected):
    assert P.classify_print(code, written) == expected


def test_cli_runs_from_a_staged_copy_recorded_by_hash(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    cli = real_cli(tmp_path)
    fb = FakeBindings(root, codes=(0, 1))
    out = tmp_path / 'rec.json'
    rc = P.main(['--run', '--cli', str(cli), '--out', str(out)],
                bindings_factory=lambda: fb, owner=lambda: OWNER)
    assert rc == 0
    staged = root / 'bin' / 'claude.exe'
    assert [a[0] for a in fb.argv] == [str(staged), str(staged)]
    rec = json.loads(out.read_text(encoding='utf-8'))
    stage = {k: rec['stage'][k] for k in ('source', 'path', 'size', 'sha256')}
    assert stage == {'source': str(cli), 'path': str(staged), 'size': len(CLI_BYTES),
                     'sha256': hashlib.sha256(CLI_BYTES).hexdigest()}


def test_failed_cli_copy_is_inconclusive_and_profile_is_removed(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    fb = FakeBindings(root)
    out = tmp_path / 'rec.json'
    rc = P.main(['--run', '--cli', str(tmp_path / 'gone.exe'), '--out', str(out)],
                bindings_factory=lambda: fb, owner=lambda: OWNER)
    assert rc == 0
    assert fb.log == ['create_profile', 'delete_profile']
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['verdict'] == 'INCONCLUSIVE'
    assert rec['error']['step'] == 'stage copy'


def test_child_env_is_confined_to_the_probe_root(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    monkeypatch.setenv('SystemRoot', r'C:\Windows')
    root = tmp_path / 'AC'
    root.mkdir()
    fb = FakeBindings(root, codes=(0, 1))
    P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(tmp_path / 'rec.json')],
           bindings_factory=lambda: fb, owner=lambda: OWNER)
    env = fb.envs[0]
    for key in ('USERPROFILE', 'HOME', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP',
                'CLAUDE_CONFIG_DIR'):
        assert env[key].startswith(str(root)), key
    assert env['PATH'] == os.pathsep.join(
        [str(root / 'bin'), os.path.join(r'C:\Windows', 'System32')])
    assert env['SystemRoot'] == r'C:\Windows'


def test_assign_failure_abandons_the_child_and_still_cleans_up(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    fb = FakeBindings(root, assign_raises=True)
    out = tmp_path / 'rec.json'
    rc = P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(out)],
                bindings_factory=lambda: fb, owner=lambda: OWNER)
    assert rc == 0
    assert fb.log == ['create_profile', 'create_job', 'create_suspended:--version',
                      'assign', 'abandon', 'close_job', 'delete_profile']
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['verdict'] == 'INCONCLUSIVE'
    assert rec['error']['step'] == 'AssignProcessToJobObject'


def test_timed_out_print_child_that_wrote_config_has_started(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    fb = FakeBindings(root, codes=(0, None))
    out = tmp_path / 'rec.json'
    P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(out)],
           bindings_factory=lambda: fb, owner=lambda: OWNER)
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['print']['timeout'] is True
    assert rec['print']['verdict'] == 'PASS'
    assert rec['verdict'] == 'PASS'


def test_timed_out_print_child_without_a_write_stays_inconclusive(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    fb = FakeBindings(root, codes=(0, None), write_print=False)
    out = tmp_path / 'rec.json'
    P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(out)],
           bindings_factory=lambda: fb, owner=lambda: OWNER)
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['print']['verdict'] == 'INCONCLUSIVE'
    assert rec['verdict'] == 'INCONCLUSIVE'


def test_every_bound_win32_function_declares_a_restype():
    src = Path(P.__file__).read_text(encoding='utf-8')
    bound = re.findall(r'^\s+(\w+) = (?:kernel32|userenv|advapi32|ole32)\.\w+$', src, re.M)
    assert len(bound) >= 20
    assert [n for n in bound if '%s.restype = ' % n not in src] == []


def test_native_frees_match_the_api_that_allocated():
    src = Path(P.__file__).read_text(encoding='utf-8')
    assert 'FreeSid(psid)' in src
    assert 'LocalFree(psid)' not in src
    assert 'take_string(folder, CoTaskMemFree)' in src


@pytest.mark.parametrize('kwargs', [{'codes': (0, 1)}, {'wait_raises': True}])
def test_source_exe_is_untouched_after_a_normal_run_and_after_an_exception(tmp_path,
                                                                          monkeypatch, kwargs):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    cli = real_cli(tmp_path)
    fb = FakeBindings(root, **kwargs)
    out = tmp_path / 'rec.json'
    P.main(['--run', '--cli', str(cli), '--out', str(out)],
           bindings_factory=lambda: fb, owner=lambda: OWNER)
    assert cli.read_bytes() == CLI_BYTES
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['stage']['source_unchanged'] is True
    assert rec['stage']['source_sha256'] == hashlib.sha256(CLI_BYTES).hexdigest()


class RaiseOnSecondWait(FakeBindings):
    def wait(self, proc, seconds):
        self.log.append('wait')
        if self.log.count('wait') == 2:
            raise RuntimeError('boom')
        return self.codes.pop(0)


class AssignFailsOnSecondChild(FakeBindings):
    def assign(self, job, proc):
        self.log.append('assign')
        if self.log.count('assign') == 2:
            raise P.ProbeStepError('AssignProcessToJobObject', 5)


@pytest.mark.parametrize('bindings_cls', [RaiseOnSecondWait, AssignFailsOnSecondChild])
def test_a_fail_from_the_version_child_survives_a_later_error(tmp_path, monkeypatch,
                                                              bindings_cls):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    fb = bindings_cls(root, codes=(0xC0000135, 1))
    out = tmp_path / 'rec.json'
    rc = P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(out)],
                bindings_factory=lambda: fb, owner=lambda: OWNER)
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['version']['verdict'] == 'FAIL'
    assert rec['verdict'] == 'FAIL'
    assert rc == 2
    assert fb.log[-2:] == ['close_job', 'delete_profile']


def test_the_child_stderr_has_its_own_handle_not_the_stdout_one():
    src = Path(P.__file__).read_text(encoding='utf-8')
    assert 'si.StartupInfo.hStdError = herr' in src
    assert 'hStdError = hout' not in src


@pytest.mark.xfail(strict=True, reason='OWNER: plan() is the owner approval text and omits the '
                   'PATH and USERPROFILE changes child_env() makes; recommendation: derive the '
                   'plan lines from child_env() so the approval shows what the child gets')
def test_the_printed_plan_names_the_path_and_profile_changes():
    text = '\n'.join(P.plan(CLI))
    assert 'PATH' in text and 'USERPROFILE' in text
