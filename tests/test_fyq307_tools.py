"""Security review fixes in the dev tools (triage T-9029, F1 F2 F5 F6 F7 F8).

Every process, socket and real config dir is faked or redirected into tmp_path.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import zipfile
from types import SimpleNamespace

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- F5: wheel member names -------------------------------------------------

S = 'archeus/api/static/'
INDEX = ('<!doctype html><script type="module" src="/assets/app-1.js"></script>')
GOOD = {S + 'index.html': INDEX, S + 'assets/app-1.js': 'x', S + 'sw.js': '',
        S + 'manifest.webmanifest': '{"icons": []}', 'archeus/__init__.py': ''}


@pytest.mark.parametrize('member', [
    S + 'assets/../x.js',
    '../escape.py',
    '/abs/escape.py',
])
def test_check_wheel_refuses_parent_and_absolute_member_names(tmp_path, member):
    wheel = _load('check_wheel_fyq307', ('tools', 'check_wheel.py'))
    files = dict(GOOD, **{member: 'y'})
    p = tmp_path / 'archeus-0-py3-none-any.whl'
    with zipfile.ZipFile(p, 'w') as z:
        for name, body in files.items():
            z.writestr(name, body)
    with pytest.raises(AssertionError, match='unsafe member'):
        wheel.check_archive(str(p))


# --- F1, F2, F6: _e2e_migration (copy seam, JSON verdict) ----------------------

def _e2e(monkeypatch, real):
    mod = _load('e2e_migration_fyq307', ('tools', '_e2e_migration.py'))
    monkeypatch.setattr(mod, 'REAL', str(real))
    return mod


def _real_profile(root):
    root.mkdir(parents=True)
    (root / 'claudectl.json').write_text(json.dumps({'accounts': [], 'theme': 'dark'}))
    (root / 'claudectl-tokens').write_text('TOKEN-BYTES')
    creds = root / 'claudectl-account-creds'
    creds.mkdir()
    (creds / 'secret.json').write_text('SECRET-BYTES')
    (root / 'projects').mkdir()
    return root


def _ok(**over):
    verdict = dict(pending=True, moved=3, failed=[], leftovers=[], pending_after=False)
    verdict.update(over)
    return SimpleNamespace(returncode=0, stderr='', stdout=json.dumps(verdict) + '\n')


def test_every_claudectl_entry_but_settings_is_a_stand_in(tmp_path, monkeypatch):
    mod = _e2e(monkeypatch, _real_profile(tmp_path / 'real'))
    seen = {}

    def fake_run(args, **kw):
        home = os.path.join(kw['env']['USERPROFILE'], '.claude')
        seen['tokens'] = open(os.path.join(home, 'claudectl-tokens')).read()
        seen['creds'] = sorted(os.listdir(os.path.join(home, 'claudectl-account-creds')))
        seen['settings'] = open(os.path.join(home, 'claudectl.json')).read()
        seen['projects'] = os.path.isdir(os.path.join(home, 'projects'))
        seen['home'] = home
        return _ok()

    monkeypatch.setattr(mod.subprocess, 'run', fake_run)
    assert mod.main() == 0
    assert seen['tokens'] == 'not the real thing'
    assert 'SECRET' not in seen['tokens'] and seen['creds'] == ['placeholder']
    assert 'theme' in seen['settings'] and seen['projects']
    assert not os.path.exists(seen['home'])


def test_missing_real_profile_exits_non_zero(tmp_path, monkeypatch):
    mod = _e2e(monkeypatch, tmp_path / 'nowhere')
    assert mod.main() != 0


@pytest.mark.parametrize('verdict', [
    dict(moved=0, pending=True),
    dict(leftovers=['claudectl-x']),
    dict(failed=[['d', 'boom']]),
])
def test_verdict_failures_exit_non_zero(tmp_path, monkeypatch, verdict):
    mod = _e2e(monkeypatch, _real_profile(tmp_path / 'real'))
    monkeypatch.setattr(mod.subprocess, 'run', lambda args, **kw: _ok(**verdict))
    assert mod.main() != 0


def test_probe_stubs_old_dirs_to_the_copy(tmp_path, monkeypatch):
    mod = _e2e(monkeypatch, _real_profile(tmp_path / 'real'))
    seen = {}
    monkeypatch.setattr(mod.subprocess, 'run',
                        lambda args, **kw: seen.setdefault('probe', args[-1]) and _ok())
    mod.main()
    assert 'migrate._old_config_dirs = ' in seen['probe']


def test_real_profile_account_dir_is_never_touched(tmp_path, monkeypatch):
    real = _real_profile(tmp_path / 'real')
    outside = tmp_path / 'outside' / 'acct'
    outside.mkdir(parents=True)
    (outside / 'claudectl-keep').write_text('KEEP')
    (real / 'claudectl.json').write_text(json.dumps(
        {'accounts': [{'dir': str(outside)}], 'theme': 'dark'}))
    mod = _e2e(monkeypatch, real)
    mod.main()
    assert (outside / 'claudectl-keep').read_text() == 'KEEP'


# --- F7: audit_site starts npx without a shell ---------------------------------

class _Stop(Exception):
    pass


def test_npx_is_started_by_absolute_path_without_shell(tmp_path, monkeypatch):
    audit = _load('audit_site_fyq307', ('tools', 'audit_site.py'))
    (tmp_path / '.next').mkdir()
    monkeypatch.setattr(audit, 'WWW', str(tmp_path))
    monkeypatch.setattr(shutil, 'which', lambda name: os.path.join('/opt', name))
    calls = []

    def fake_popen(args, **kw):
        calls.append((args, kw))
        raise _Stop()

    monkeypatch.setattr(subprocess, 'Popen', fake_popen)
    with pytest.raises(_Stop):
        audit._serve_www()
    args, kw = calls[0]
    assert os.path.isabs(args[0]) and os.path.basename(args[0]) == 'npx'
    assert not kw.get('shell')


# --- F8: drift tool child env and stderr ----------------------------------------

class _Stdin:
    def write(self, b):
        pass

    def close(self):
        pass


class _Pipe(list):
    def close(self):
        pass


def test_drift_child_env_is_an_allowlist_and_stderr_is_piped(monkeypatch):
    mod = _load('drift_fyq307', ('tools', 'claude_tool_drift.py'))
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY', 'AKIA' + 'x' * 16)
    monkeypatch.setenv('OPENAI_API_KEY', 'sk-' + 'x' * 20)
    seen = {}

    def fake_popen(args, **kw):
        seen.update(kw)
        return SimpleNamespace(stdin=_Stdin(), stdout=_Pipe([b'{"subtype":"init","tools":[]}\n']),
                               stderr=_Pipe())

    monkeypatch.setattr(mod.subprocess, 'Popen', fake_popen)
    monkeypatch.setattr(mod.proc, 'kill_tree', lambda p: None)
    assert mod._init('claude', 'home', [], 1) == {'subtype': 'init', 'tools': []}
    env = seen['env']
    assert 'AWS_SECRET_ACCESS_KEY' not in env and 'OPENAI_API_KEY' not in env
    assert 'PATH' in env or 'Path' in env
    assert seen['stderr'] == mod.subprocess.PIPE


def test_drift_network_looking_stderr_fails_the_run(monkeypatch, capsys):
    mod = _load('drift_fyq307b', ('tools', 'claude_tool_drift.py'))

    class Lines(list):
        def close(self):
            pass

    def fake_popen(args, **kw):
        return SimpleNamespace(stdin=_Stdin(), stdout=Lines([b'{"subtype":"init"}\n']),
                               stderr=Lines([b'getaddrinfo ENOTFOUND api.invalid\n']))

    monkeypatch.setattr(mod.subprocess, 'Popen', fake_popen)
    monkeypatch.setattr(mod.proc, 'kill_tree', lambda p: None)
    assert mod._init('claude', 'home', [], 1) is None
    assert 'ENOTFOUND' in capsys.readouterr().err
