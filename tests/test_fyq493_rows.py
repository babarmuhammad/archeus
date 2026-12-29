"""fyq493 red tests: triage r59 groups G77 (memrules), G80 (quota), G81 (usage),
G83 (versions), G84 (repos), G85 (paths). Every test writes only under tmp_path
and sets a temp config dir / settings file before any config is read.
"""

import contextlib
import os
import subprocess
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import memrules, paths, proc, quota, repos, usage, versions


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-cfg'))
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(_c, 'config_dir', str(tmp_path / 'cfg'))
    os.makedirs(tmp_path / 'cfg', exist_ok=True)


# ── G77 memrules ─────────────────────────────────────────────

def test_rule_file_path_fits_max_path_on_nt(monkeypatch, tmp_path):
    monkeypatch.setattr(memrules.os, 'name', 'nt')
    project = tmp_path / ('p' * 30)
    ents = [{'name': 'a' * 150, 'type': 'module', 'repo': 'r' * 200,
             'module': 'm' * 150, 'summary': ''},
            {'name': 'b', 'type': 'module', 'repo': 'r' * 200,
             'module': 'm' * 150, 'summary': ''}]
    written = memrules.sync_rules(str(project), '',
                                  {'entities': ents, 'relations': [], 'summaries': {}})
    rules_dir = project / '.claude' / 'rules'
    assert written
    for name in written:
        assert len(str(rules_dir / name)) <= 259


def test_newline_in_entity_type_or_relation_cannot_open_a_bullet():
    body = memrules.render_rule(
        'repo', 'mod', 'summary',
        [{'name': 'a', 'type': 'x\n- injected', 'summary': ''},
         {'name': 'b', 'type': 'module', 'summary': ''}],
        [{'source': 'a', 'rel': 'uses\n- injected2', 'target': 'b'}])
    assert '\n- injected' not in body


# ── G80 quota ────────────────────────────────────────────────

def test_one_account_that_raises_does_not_hide_the_others(monkeypatch, tmp_path):
    b, c = str(tmp_path / 'b'), str(tmp_path / 'c')
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [('bad', b), ('good', c)])
    monkeypatch.setattr(quota, '_rotation_allows', lambda d: True)
    monkeypatch.setattr(quota, 'reason', lambda cfgdir=None: '')
    monkeypatch.setattr(usage, '_read_token', lambda d: 'tok')
    monkeypatch.setattr(usage, '_token_expired', lambda d: False)

    def window(d):
        if d == b:
            raise RuntimeError('unreadable poll')
        return (10.0, 'session', None)
    monkeypatch.setattr(quota, 'worst_window', window)
    assert [r[0] for r in quota.headroom()] == ['good']


def test_cached_switch_target_that_is_now_full_is_asked_again(monkeypatch, tmp_path):
    b, c = str(tmp_path / 'b'), str(tmp_path / 'c')
    monkeypatch.setattr(_c, 'load_settings', lambda: {'headless_quota': 'prompt'})
    monkeypatch.setattr(_c, 'account_env',
                        lambda cfgdir=None, harness=None: {'CLAUDE_CONFIG_DIR': cfgdir})
    monkeypatch.setattr(quota, '_interactive', lambda: False)
    monkeypatch.setattr(quota, '_job', lambda: None)
    monkeypatch.setattr(quota, 'headroom', lambda exclude=None: [])
    monkeypatch.setattr(quota, '_report', lambda why: None)
    monkeypatch.setattr(quota, 'reason',
                        lambda cfgdir=None: 'limit full' if cfgdir in (b, c) else '')
    asked = []
    monkeypatch.setattr(quota, '_ask', lambda why, alts, mode: (asked.append(why), None)[1])
    quota.reset()
    quota._decided[quota._key(b)] = (c, time.time() + 900)
    env = {'CLAUDE_CONFIG_DIR': b}
    assert quota.preflight(['claude', '-p', 'x'], env) == (env, 'limit full')
    quota.reset()
    assert asked == ['limit full']


def test_release_never_removes_a_lock_taken_over_before_the_remove(monkeypatch, tmp_path):
    lock = quota.latch_file() + '.lock'
    foreign = 'foreign-token'
    real_remove = os.remove

    def remove(p, *a, **k):
        # another process takes the lock between our token check and our remove
        with open(lock, 'w') as f:
            f.write(foreign)
        real_remove(p, *a, **k)
    with quota._latch_lock():
        monkeypatch.setattr(quota.os, 'remove', remove)
    monkeypatch.undo()
    with open(lock) as f:
        assert f.read() == foreign


# ── G81 usage ────────────────────────────────────────────────

def test_account_files_are_read_outside_the_usage_state_lock(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(usage, '_acct_state', {})
    monkeypatch.setattr(usage, 'fetch_usage', lambda cfgdir=None: ('error', None, 0))

    def meta(cfgdir=None):
        seen.append(usage._lock.locked())
        return {}

    def email(cfgdir=None):
        seen.append(usage._lock.locked())
        return ''
    monkeypatch.setattr(usage, 'account_meta', meta)
    monkeypatch.setattr(usage, '_account_email', email)
    usage._poll_account('x', str(tmp_path / 'acct'), 'active')
    assert seen == [False, False]


# ── G83 versions ─────────────────────────────────────────────

def test_installed_version_runs_claude_once_per_binary(monkeypatch, tmp_path):
    exe = tmp_path / 'claude.exe'
    exe.write_bytes(b'x')
    monkeypatch.setattr(versions, '_installed', None, raising=False)
    monkeypatch.setattr(_c, 'get_claude_exe', lambda: str(exe))
    calls = []

    class R:
        stdout = '2.1.241 (Claude Code)\n'
    monkeypatch.setattr(proc, 'run', lambda *a, **k: (calls.append(a), R)[1])
    assert versions.installed_version() == '2.1.241'
    assert versions.installed_version() == '2.1.241'
    assert len(calls) == 1


# ── G84 repos ────────────────────────────────────────────────

def test_cache_save_runs_under_the_cross_process_file_lock(monkeypatch, tmp_path):
    held = []

    @contextlib.contextmanager
    def fake_lock(path, wait=10.0, stale=30.0):
        held.append(path)
        try:
            yield
        finally:
            held.pop()
    monkeypatch.setattr(proc, 'file_lock', fake_lock)
    seen = []
    real_write = _c.write_json_atomic

    def write(path, c, **k):
        seen.append(bool(held))          # the merged file is written inside the lock
        real_write(path, c, **k)
    monkeypatch.setattr(_c, 'write_json_atomic', write)
    repos.remember({str(tmp_path / 'r'): {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': 'h'}})
    assert seen == [True]


@pytest.mark.skipif(os.name != 'nt', reason='junctions are Windows reparse points')
def test_repo_walk_does_not_descend_into_a_junction(tmp_path):
    root = tmp_path / 'root'
    target = tmp_path / 'elsewhere' / 'repo'
    (target / '.git').mkdir(parents=True)
    root.mkdir()
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(root / 'link'), str(target)],
                   check=True, capture_output=True)
    assert repos.find_git_repos(str(root)) == []


# ── G85 paths ────────────────────────────────────────────────

def test_directory_walk_stops_at_its_budget(monkeypatch, tmp_path):
    seen = []

    def listdir(p='.'):
        seen.append(p)
        return ['a'] * 3       # every level matches the next segment and branches
    monkeypatch.setattr(paths.os, 'listdir', listdir)
    monkeypatch.setattr(paths.os.path, 'isdir', lambda p: True)
    encoded = ('C--' if os.name == 'nt' else '-') + '-'.join(['a'] * 20)
    assert paths._walk_for(encoded, 8) is None
    assert len(seen) <= 2000
