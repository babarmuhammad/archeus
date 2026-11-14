"""T-1885: probes for claude_sessions/ccsettings.py and claude_sessions/provision.py, worktree pv20-fxy5.

Source lines leaned on: ccsettings.py:204-225 (write), :212 (name lookup), :221-223
(clear path), :229+ (_coerce); provision.py:105-118 (_state, CLAUDE.md read),
:214-306 (apply: hooks 264-285, agents 287-296, skills 297-299, claude_md 302-307).

Real: ccsettings, provision, hooks._load/_save, jsonstore, config.write_atomic, skills
install, files under tmp_path. Faked: builtins.open for one path (to deny a read),
hooks.account_dirs, plugins.*, statusline.*, events.record. Nothing spawns a process
or opens a socket.

Strict xfails (each one a source defect, not a fixture fault): clearing a key on an
unreadable settings file reports success; a non-string name crashes instead of being
refused; a skill or agent that appears after the diff is overwritten by apply; an agents
path that is a file crashes apply; an unreadable CLAUDE.md aborts diff().
"""

import builtins
import errno
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from harness import Sandbox  # noqa: E402
from claude_sessions import ccsettings, events, hooks, jsonstore, plugins, statusline  # noqa: E402
from claude_sessions import provision as p  # noqa: E402


def _no_run(*a, **k):
    raise AssertionError('no process or network in this probe')


@pytest.fixture
def acct(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, 'last_corruption', {})
    d = tmp_path / 'cfg'
    d.mkdir()
    return d


@pytest.fixture
def accounts(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(events, 'record', lambda *a, **k: False)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, 'last_corruption', {})
    accts = []
    monkeypatch.setattr(hooks, 'account_dirs', lambda: list(accts))
    monkeypatch.setattr(plugins, 'known_marketplaces', lambda cfg_dir=None: [])
    monkeypatch.setattr(plugins, 'installed', lambda cfg_dir=None: [])
    monkeypatch.setattr(plugins, 'add_marketplace', _no_run)
    monkeypatch.setattr(plugins, 'install_plugin', _no_run)
    monkeypatch.setattr(statusline, 'is_installed', lambda cfgdir=None: False)
    monkeypatch.setattr(statusline, 'install', _no_run)
    return accts


def _path(acct):
    return os.path.join(str(acct), 'settings.json')


def _file(acct):
    with open(_path(acct), encoding='utf-8') as f:
        return json.load(f)


def _deny_reads_of(monkeypatch, path):
    real_open = builtins.open

    def deny(file, mode='r', *a, **k):
        if 'r' in mode and '+' not in mode and os.fspath(file) == path:
            raise PermissionError(errno.EACCES, 'synthetic lock', path)
        return real_open(file, mode, *a, **k)
    monkeypatch.setattr(builtins, 'open', deny)


def _hook(cmd):
    return {'hooks': [{'type': 'command', 'command': cmd}]}


def _account(accts, tmp_path, name):
    path = tmp_path / name
    path.mkdir(parents=True, exist_ok=True)
    accts.append((name, str(path)))
    return path


def _skill(root, name, body):
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / 'SKILL.md').write_text('---\nname: %s\ndescription: probe\n---\n%s\n' % (name, body),
                                encoding='utf-8')
    return d


def test_unknown_or_non_string_names_are_refused_without_io(acct):
    for key in (None, '', 0, ('effortLevel',)):
        assert ccsettings.write(key, 'high', str(acct)) == (False, 'unknown setting %r' % (key,))
    assert not (acct / 'settings.json').exists()


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="ccsettings.py:212 `key not in SCHEMA` on a list raises "
                          "TypeError (unhashable) instead of returning (False, msg)")
def test_list_name_is_refused_not_a_crash(acct):
    ok, _msg = ccsettings.write(['effortLevel'], 'high', str(acct))
    assert ok is False


def test_invalid_json_setting_error_does_not_echo_the_value(acct):
    secret = 'sk-probe-SECRETVALUE-123'
    ok, msg = ccsettings.write('env', '{"API_KEY": "%s"' % secret, str(acct))
    assert ok is False
    assert secret not in msg
    assert not (acct / 'settings.json').exists()


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="ccsettings.py:221-223 clearing a key when settings.json is unreadable: "
                      "_load returns {} so _del_path is False and write returns (True, "
                      "'already unset') while the key is still on disk; the unreadable "
                      "guard in hooks._save (hooks.py:687) is never reached")
def test_clearing_a_key_on_an_unreadable_file_is_not_reported_as_done(acct, monkeypatch):
    seed = {'effortLevel': 'high', 'theme': 'dark'}
    (acct / 'settings.json').write_text(json.dumps(seed), encoding='utf-8')
    _deny_reads_of(monkeypatch, _path(acct))
    ok, _msg = ccsettings.write('effortLevel', None, str(acct))
    monkeypatch.undo()
    assert ok is False
    assert _file(acct) == seed


def test_clearing_a_key_under_a_list_block_leaves_the_list_alone(acct):
    seed = {'permissions': ['Read'], 'theme': 'dark'}
    (acct / 'settings.json').write_text(json.dumps(seed), encoding='utf-8')
    assert ccsettings.write('permissions.defaultMode', None, str(acct)) == (True, 'already unset')
    assert _file(acct) == seed


def test_read_ignores_a_nested_key_whose_block_is_a_list(acct):
    (acct / 'settings.json').write_text(json.dumps({'permissions': ['Read'], 'theme': 'dark'}),
                                        encoding='utf-8')
    assert ccsettings.read(str(acct)) == {'theme': 'dark'}


def test_write_keeps_a_hooks_value_of_the_wrong_type(acct):
    (acct / 'settings.json').write_text(json.dumps({'hooks': 'echo hi', 'theme': 'dark'}),
                                        encoding='utf-8')
    assert ccsettings.write('effortLevel', 'high', str(acct)) == (True, 'set effortLevel')
    assert _file(acct) == {'hooks': 'echo hi', 'theme': 'dark', 'effortLevel': 'high'}


def test_report_never_prints_a_settings_env_value(accounts, tmp_path):
    a = _account(accounts, tmp_path, 'a')
    _account(accounts, tmp_path, 'b')
    (a / 'settings.json').write_text(json.dumps({
        'env': {'ANTHROPIC_API_KEY': 'sk-probe-SECRETVALUE'},
        'hooks': {'Stop': [_hook('echo ok')]}}), encoding='utf-8')
    lines = p.report(p.diff())
    assert any('Stop' in line for line in lines)
    assert 'sk-probe-SECRETVALUE' not in '\n'.join(lines)


def test_apply_copies_hooks_and_nothing_else_from_another_account(accounts, tmp_path):
    a = _account(accounts, tmp_path, 'a')
    b = _account(accounts, tmp_path, 'b')
    (a / 'settings.json').write_text(json.dumps({
        'env': {'K': 'SECRET'}, 'theme': 'dark',
        'hooks': {'Stop': [_hook('echo ok')]}}), encoding='utf-8')
    (b / 'settings.json').write_text(json.dumps({'theme': 'light'}), encoding='utf-8')
    done = p.apply(p.diff())
    assert [ok for (_n, kind, _d, ok) in done if kind == 'hooks'] == [True]
    assert json.loads((b / 'settings.json').read_text(encoding='utf-8')) == {
        'theme': 'light', 'hooks': {'Stop': [_hook('echo ok')]}}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="provision.py:298-299 apply() installs a skill from the diff with "
                          "skills.install_skill, which rmtree's an existing destination "
                          "(skills.py:412-413): a skill the user wrote after the diff is replaced, "
                          "though apply is documented to only ADD")
def test_apply_does_not_replace_a_skill_that_appeared_after_the_diff(accounts, tmp_path):
    a = _account(accounts, tmp_path, 'a')
    b = _account(accounts, tmp_path, 'b')
    c = _account(accounts, tmp_path, 'c')
    _skill(a / 'skills', 'deep', 'SOURCE-A')
    _skill(c / 'skills', 'deep', 'SOURCE-C')
    d = p.diff()
    mine = _skill(b / 'skills', 'deep', 'MINE')
    p.apply(d)
    assert 'MINE' in (mine / 'SKILL.md').read_text(encoding='utf-8')


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="provision.py:291 apply() copies an agent over the destination with "
                          "shutil.copyfile and no existence check: an agent the user wrote after "
                          "the diff is overwritten, though apply is documented to only ADD")
def test_apply_does_not_overwrite_an_agent_that_appeared_after_the_diff(accounts, tmp_path):
    a = _account(accounts, tmp_path, 'a')
    b = _account(accounts, tmp_path, 'b')
    c = _account(accounts, tmp_path, 'c')
    (a / 'agents').mkdir()
    (a / 'agents' / 'helper.md').write_text('SOURCE-A\n', encoding='utf-8')
    (c / 'agents').mkdir()
    (c / 'agents' / 'helper.md').write_text('SOURCE-C\n', encoding='utf-8')
    d = p.diff()
    (b / 'agents').mkdir()
    (b / 'agents' / 'helper.md').write_text('MINE\n', encoding='utf-8')
    p.apply(d)
    assert (b / 'agents' / 'helper.md').read_text(encoding='utf-8') == 'MINE\n'


@pytest.mark.xfail(strict=True, raises=OSError,
                   reason="provision.py:289 os.makedirs(dest_dir) sits outside the per-item "
                          "try at :290-294, so an agents path that is a regular file raises "
                          "out of apply() instead of being one failed step")
def test_an_agents_path_that_is_a_file_is_a_reported_step_not_a_crash(accounts, tmp_path):
    a = _account(accounts, tmp_path, 'a')
    b = _account(accounts, tmp_path, 'b')
    (a / 'agents').mkdir()
    (a / 'agents' / 'helper.md').write_text('SOURCE\n', encoding='utf-8')
    (b / 'agents').write_text('not a directory', encoding='utf-8')
    done = p.apply(p.diff())
    assert any(kind == 'agents' and ok is False for (_n, kind, _d, ok) in done)


@pytest.mark.xfail(strict=True, raises=PermissionError,
                   reason="provision.py:118 _state opens each account's CLAUDE.md with no OSError "
                          "guard, so one unreadable file aborts diff() for every account")
def test_an_unreadable_claude_md_is_a_row_not_a_crash(accounts, tmp_path, monkeypatch):
    a = _account(accounts, tmp_path, 'a')
    _account(accounts, tmp_path, 'b')
    (a / 'CLAUDE.md').write_text('rules\n', encoding='utf-8')
    _deny_reads_of(monkeypatch, str(a / 'CLAUDE.md'))
    d = p.diff()
    monkeypatch.undo()
    assert {r['name'] for r in d['accounts']} == {'a', 'b'}
