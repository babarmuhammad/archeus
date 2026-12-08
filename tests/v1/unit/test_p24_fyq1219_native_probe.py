"""Triage fyq1219 (T-2574 #7, T-2577 F1, T-2576 #7): the native launch and probe error paths.

mxc: the attribute list is released again when its release fails. nd0 probe: a non-Exception
error in start() still abandons the child, and the first error is the one reported; redirect
dirs are compared by name, and a failed listdir is a recorded step, not a crash."""
import json
import shutil

import pytest

from archeus.node import mxc_native as native
from tools.pv20_appc import nd0_probe as P
from v1.unit.test_mxc_native import FakeWin32, setup
from v1.unit.test_nd0_probe import OWNER, FakeBindings, real_cli


class FlakyRelease(FakeWin32):
    def __init__(self):
        super().__init__()
        self.releases = []

    def delete_attribute_list(self, handle):
        self.releases.append(handle)
        if len(self.releases) == 1:
            raise OSError('release')
        self.close_handle(handle)


@pytest.mark.xfail(strict=True, reason='OWNER: a failed DeleteProcThreadAttributeList is not retried; '
                   'test_attribute_list_release_failure_never_loses_the_suspended_child pins the '
                   'no-retry path (its fake closes the handle before raising); owner decides')
def test_failed_attribute_release_is_retried_in_finally():
    api = FlakyRelease()
    transport, policy, path = setup(api)
    with pytest.raises(OSError, match='release'):
        transport.create_suspended(['C:\\launcher.exe', '--debug', path], policy=policy)
    assert len(api.releases) == 2 and api.releases[0] == api.releases[1]
    assert api.handles == {}


class KeyboardStop:
    def __init__(self, abandon_error=None):
        self.abandoned = []
        self.abandon_error = abandon_error

    def assign(self, job, proc):
        raise KeyboardInterrupt()

    def resume(self, proc):
        raise AssertionError('resumed after a failed assign')

    def abandon(self, proc):
        self.abandoned.append(proc)
        if self.abandon_error is not None:
            raise self.abandon_error


def test_keyboard_interrupt_in_assign_still_abandons_the_child():
    b = KeyboardStop()
    with pytest.raises(KeyboardInterrupt):
        P.start(b, 'job', {'id': 1})
    assert b.abandoned == [{'id': 1}]


def test_failed_abandon_does_not_replace_the_first_error():
    b = KeyboardStop(abandon_error=OSError('abandon'))
    with pytest.raises(KeyboardInterrupt):
        P.start(b, 'job', {'id': 1})
    assert b.abandoned == [{'id': 1}]


class PrintWritesHome(FakeBindings):
    def create_suspended(self, argv, env, cwd, sid, stdout_path):
        if argv[1] == '-p':
            (self.root / 'home' / 'state.json').write_text('{}')
        return super().create_suspended(argv, env, cwd, sid, stdout_path)


def test_print_write_into_home_dir_counts_as_started(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    fb = PrintWritesHome(root, codes=(0, 0), write_print=False)
    out = tmp_path / 'rec.json'
    P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(out)],
           bindings_factory=lambda: fb, owner=lambda: OWNER)
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['print']['config_dir_written'] is True
    assert rec['print']['verdict'] == 'PASS'


class PrintRemovesConfig(FakeBindings):
    def create_suspended(self, argv, env, cwd, sid, stdout_path):
        if argv[1] == '-p':
            shutil.rmtree(str(self.root / 'config'))
        return super().create_suspended(argv, env, cwd, sid, stdout_path)


def test_failed_redirect_listdir_is_a_recorded_probe_step(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    fb = PrintRemovesConfig(root, codes=(0, 0), write_print=False)
    out = tmp_path / 'rec.json'
    P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(out)],
           bindings_factory=lambda: fb, owner=lambda: OWNER)
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert 'exception' not in rec
    assert rec['error']['step'] == 'listdir'
    assert rec['verdict'] == 'INCONCLUSIVE'


class PrintWritesConfigSubdir(FakeBindings):
    def create_suspended(self, argv, env, cwd, sid, stdout_path):
        if argv[1] == '--version':
            (self.root / 'config' / 'sub').mkdir()
        elif argv[1] == '-p':
            (self.root / 'config' / 'sub' / 'x.json').write_text('{}')
        return super().create_suspended(argv, env, cwd, sid, stdout_path)


@pytest.mark.xfail(strict=True, reason='OWNER: name sets of the top-level redirect dirs miss a '
                   'write into an existing subdir; recommend a tree walk comparing mtimes')
def test_print_write_into_existing_config_subdir_counts(tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    fb = PrintWritesConfigSubdir(root, codes=(0, 0), write_print=False)
    out = tmp_path / 'rec.json'
    P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(out)],
           bindings_factory=lambda: fb, owner=lambda: OWNER)
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['print']['config_dir_written'] is True


@pytest.mark.xfail(strict=True, reason='OWNER: Z336 (named gate dropped in canonicalise_hook) is '
                   'not listed: MUTATIONS is pinned at 245 + 106 + 42 + 15 + 2 in '
                   'test_p21_proof_tools.py; owner bumps that pin and lists Z336 beside Z331')
def test_named_gate_mutant_is_listed():
    from tools.mutate_p21 import MUTATIONS
    assert 'Z336' in {entry[0] for entry in MUTATIONS}
