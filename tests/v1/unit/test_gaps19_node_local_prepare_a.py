"""T-1627: LocalNode.run_check and run_confined_check (with its prepare closure) of
archeus/node/local.py lines 1389-1476.

subprocess.Popen is faked in the subprocess module (run_check imports it locally), and
proc.kill_tree is faked on the claude_sessions.proc module that local.py holds. The
isolation object is a fake whose run_confined records its arguments and keeps prepare.
run_dir is redirected to tmp_path in both paths and local modules. Nothing starts a
process, opens a socket, or reads a real home.

Probe 6 and 7 use the fresh-only rule through prepare itself. The 'xb' files (probe 7)
can only meet an existing file after the attempt directory exists, so that case races
the attempt directory: os.mkdir is wrapped to create the file right after the real mkdir.
Probe 10 is a pin of the retry behaviour, not a defect claim.
"""

import os
import subprocess
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.infra import paths as paths_mod
from archeus.infra.paths import VerifyPaths
from archeus.node import isolation as isolation_mod
from archeus.node import local as L
from archeus.node import staging
from archeus.harnesses import base
from archeus.node.local import LocalNode

VID, ATTEMPT = ids.new_id('verification'), 1
REVISION = 'a' * 40
TOOLCHAIN = ('tc-one',)


class Child:
    def __init__(self, returncode=0, waits=(), write=b''):
        self.returncode, self.waits, self.write = returncode, list(waits), write
        self.waited = []

    def wait(self, timeout=None):
        self.waited.append(timeout)
        if self.waits:
            step = self.waits.pop(0)
            if step is not None:
                raise step
        return self.returncode


@pytest.fixture
def popen(monkeypatch):
    rec = SimpleNamespace(calls=[], child=Child(), error=None, killed=[])

    def fake(argv, **kw):
        rec.calls.append((argv, kw))
        if rec.error is not None:
            raise rec.error
        kw['stdout'].write(rec.child.write)
        return rec.child

    monkeypatch.setattr(subprocess, 'Popen', fake)
    monkeypatch.setattr(L.proc, 'kill_tree', lambda child: rec.killed.append(child))
    return rec


@pytest.fixture
def run(tmp_path, monkeypatch):
    root = tmp_path / 'run'
    monkeypatch.setattr(paths_mod, 'run_dir', lambda: str(root))
    monkeypatch.setattr(L, 'run_dir', lambda: str(root))
    return root


@pytest.fixture
def seams(monkeypatch):
    calls = []
    monkeypatch.setattr(L, '_export_tree',
                        lambda *args: calls.append(('export', args)))
    monkeypatch.setattr(staging, 'scan_grants',
                        lambda roots: calls.append(('scan', roots)))
    monkeypatch.setattr(base, '_verifier_env',
                        lambda toolchain, scratch: calls.append(('env', (toolchain, scratch)))
                        or 'ENV')
    return calls


class Isolation:
    def __init__(self):
        self.calls = []

    def run_confined(self, request, argv, **kw):
        self.calls.append((request, argv, kw))
        return 'confined'


@pytest.fixture
def node():
    fake = LocalNode.__new__(LocalNode)
    fake.isolation = Isolation()
    return fake


def confined(node, tmp_path, record=None):
    return node.run_confined_check(VID, ATTEMPT, ['cmd'], toolchain=TOOLCHAIN, timeout=5,
                                   record=record or (lambda *a: None), project_id='p',
                                   revision=REVISION, workdirs=(str(tmp_path),))


def prepare_of(node):
    return node.isolation.calls[-1][2]['prepare']


# probe 1: local.py:1395-1401
def test_run_check_env_strips_and_pins(tmp_path, popen, monkeypatch):
    monkeypatch.setenv('PYTEST_CURRENT_TEST', 'x')
    monkeypatch.setenv('ARCHEUS_HOME', 'h')
    monkeypatch.setenv('KEEP_ME_T1627', 'y')
    LocalNode.run_check(str(tmp_path), ['cmd'], timeout=5,
                        out_path=str(tmp_path / 'o' / 'out.log'))
    env = popen.calls[0][1]['env']
    assert 'PYTEST_CURRENT_TEST' not in env and 'ARCHEUS_HOME' not in env
    assert env['KEEP_ME_T1627'] == 'y'
    assert env['PYTHONDONTWRITEBYTECODE'] == '1' and env['GIT_TERMINAL_PROMPT'] == '0'


# probe 2: local.py:1402-1415
def test_run_check_could_not_run_shape(tmp_path, popen):
    popen.error = OSError('nope')
    out = str(tmp_path / 'out.log')
    result = LocalNode.run_check(str(tmp_path), ['cmd'], timeout=5, out_path=out)
    assert result == {'exit_code': None, 'duration_ms': 0, 'error': 'could not run: nope',
                      'output': b'', 'output_bytes': 0, 'truncated': False}
    assert os.path.exists(out)


# probe 3: local.py:1416-1424
@pytest.mark.parametrize('waits', [
    [subprocess.TimeoutExpired('cmd', 5), subprocess.TimeoutExpired('cmd', 30)],
    [subprocess.TimeoutExpired('cmd', 5)],
], ids=['second-wait-times-out', 'second-wait-returns'])
def test_run_check_timeout_kills_and_reports(tmp_path, popen, waits):
    popen.child = Child(returncode=9, waits=waits)
    result = LocalNode.run_check(str(tmp_path), ['cmd'], timeout=5,
                                 out_path=str(tmp_path / 'out.log'))
    assert result['error'] == 'timed out after 5s'
    assert result['exit_code'] is None
    assert popen.child.waited == [5, 30]
    assert popen.killed == [popen.child]


# probe 4: local.py:1426-1431
def test_run_check_tail_and_truncated_flag(tmp_path, popen):
    popen.child = Child(returncode=3, write=b'0123456789ABCDEFGHIJ')
    out = str(tmp_path / 'out.log')
    result = LocalNode.run_check(str(tmp_path), ['cmd'], timeout=5, out_path=out, keep=8)
    assert (result['output'], result['output_bytes'], result['truncated'],
            result['exit_code'], result['error']) == (b'CDEFGHIJ', 20, True, 3, None)
    result = LocalNode.run_check(str(tmp_path), ['cmd'], timeout=5, out_path=out, keep=64)
    assert (result['output'], result['truncated']) == (b'0123456789ABCDEFGHIJ', False)


# probe 5: local.py:1397-1398
def test_run_check_opens_output_and_stdin_devnull(tmp_path, popen):
    out = str(tmp_path / 'new' / 'deeper' / 'out.log')
    LocalNode.run_check(str(tmp_path), ['cmd'], timeout=5, out_path=out)
    assert os.path.isdir(os.path.dirname(out))
    kw = popen.calls[0][1]
    assert kw['stdout'].name == out
    assert kw['stderr'] == subprocess.STDOUT and kw['stdin'] == subprocess.DEVNULL


# probe 6: local.py:1446-1452
def test_prepare_refuses_existing_attempt_dir(tmp_path, node, run, seams):
    confined(node, tmp_path)
    prepare = prepare_of(node)
    p = VerifyPaths(VID, ATTEMPT)
    os.makedirs(p.dir)
    with pytest.raises(FileExistsError):
        prepare()
    assert os.listdir(p.dir) == []
    assert seams == []


# probe 7: local.py:1453-1456. The target appears just after its parent is made, so the
# refusal comes from the target itself and not from the attempt directory.
@pytest.mark.parametrize('target', ['scratch', 'checkout', 'home', 'tmp', 'config',
                                    'stdin', 'out'])
def test_prepare_fresh_only_dirs_and_files(tmp_path, node, run, seams, monkeypatch, target):
    confined(node, tmp_path)
    prepare = prepare_of(node)
    p = VerifyPaths(VID, ATTEMPT)
    scratch = os.path.dirname(p.checkout)
    where = {'scratch': scratch, 'checkout': p.checkout, 'home': p.home, 'tmp': p.tmp,
             'config': p.config, 'stdin': os.path.join(p.dir, 'stdin'), 'out': p.out}[target]
    trigger = p.dir if target in ('scratch', 'stdin', 'out') else scratch
    real_mkdir = os.mkdir

    def mkdir_then_race(path, *args, **kw):
        real_mkdir(path, *args, **kw)
        if path == trigger:
            if target in ('stdin', 'out'):
                open(where, 'wb').close()
            else:
                os.makedirs(where, exist_ok=True)

    monkeypatch.setattr(os, 'mkdir', mkdir_then_race)
    with pytest.raises(FileExistsError) as err:
        prepare()
    assert os.path.normcase(str(err.value.filename)) == os.path.normcase(where)
    assert seams == []


# probe 8: local.py:1457-1462
def test_prepare_order_export_scan_env(tmp_path, node, run, seams):
    confined(node, tmp_path)
    result = prepare_of(node)()
    p = VerifyPaths(VID, ATTEMPT)
    scratch = os.path.dirname(p.checkout)
    assert [name for name, _ in seams] == ['export', 'scan', 'env']
    assert seams[1] == ('scan', (scratch,) + TOOLCHAIN)
    assert seams[2] == ('env', (TOOLCHAIN, scratch))
    assert result == 'ENV'


# probe 9: local.py:1463-1474
def test_confined_request_shape(tmp_path, node, run, seams):
    record = lambda *a: None
    assert confined(node, tmp_path, record=record) == 'confined'
    request, argv, kw = node.isolation.calls[-1]
    p = VerifyPaths(VID, ATTEMPT)
    scratch = os.path.dirname(p.checkout)
    assert request.execution_id == isolation_mod.Principal('verify', VID, ATTEMPT).key
    assert request.workspace == p.checkout
    assert request.grants == (isolation_mod.Grant(p.checkout, 'rw', 'checkout'),
                              isolation_mod.Grant(scratch, 'rw', 'scratch'),
                              isolation_mod.Grant(TOOLCHAIN[0], 'rx', 'toolchain'))
    assert request.core_state == str(run)
    assert argv == ['cmd']
    assert kw['out_path'] == p.out
    assert kw['stdin_path'] == os.path.join(p.dir, 'stdin')
    assert kw['record'] is record and kw['keep'] == L.CHECK_OUTPUT_KEEP
    assert kw['env'] is None and kw['timeout'] == 5 and callable(kw['prepare'])


# probe 10: local.py:1446-1462 (pin of the fresh-only retry, not a defect claim)
def test_prepare_failure_leaves_attempt_dir_fresh_only(tmp_path, node, run, monkeypatch):
    def export_fails(*args):
        raise RuntimeError('boom')

    monkeypatch.setattr(L, '_export_tree', export_fails)
    monkeypatch.setattr(staging, 'scan_grants', lambda roots: None)
    monkeypatch.setattr(base, '_verifier_env', lambda toolchain, scratch: 'ENV')
    confined(node, tmp_path)
    prepare = prepare_of(node)
    p = VerifyPaths(VID, ATTEMPT)
    with pytest.raises(RuntimeError, match='boom'):
        prepare()
    assert os.path.isdir(p.dir)
    with pytest.raises(FileExistsError):
        prepare()
