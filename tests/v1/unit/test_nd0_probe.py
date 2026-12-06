"""N-d0 probe script: fakes only. No Win32 call is made by any test."""
import json

import pytest

from tools.pv20_appc import nd0_probe as P

CLI = r'C:\Users\probe\claude.exe'
OWNER = 'a' * 40


def boom(*_a, **_k):
    raise AssertionError('native binding table must not be built')


class FakeBindings:
    def __init__(self, root, codes=(0, 1), wait_raises=False):
        self.root = root
        self.codes = list(codes)
        self.wait_raises = wait_raises
        self.log = []
        self.proc_n = 0

    def create_profile(self, name):
        self.log.append('create_profile')
        return 'S-1-15-2-fake', self.root

    def create_job(self):
        self.log.append('create_job')
        return 'job'

    def create_suspended(self, argv, env, cwd, sid, stdout_path):
        self.log.append('create_suspended:' + argv[1])
        if argv[1] == '--version':
            stdout_path.write_text('2.1.198 (Claude Code)')
        else:
            (self.root / 'config' / 'session.json').write_text('{}')
        self.proc_n += 1
        return {'id': self.proc_n}

    def assign(self, job, proc):
        self.log.append('assign')

    def resume(self, proc):
        self.log.append('resume')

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
    rc = P.main(['--run', '--cli', CLI, '--out', str(out)],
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
    rc = P.main(['--run', '--cli', CLI, '--out', str(out)],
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
