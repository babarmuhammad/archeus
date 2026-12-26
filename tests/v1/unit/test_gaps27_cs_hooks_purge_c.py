"""T-2063: hooks purge and agent copies on hand-edited input, worktree pv20-fyh8.

_purge_legacy (hooks.py) and gui_api.api_hooks_purge read the top-level hooks value, each
event value and each entry without a shape check. A non-object block, a non-list event
value or a non-object entry crashed the purge, and the gui route rewrote a string event
value as a list of its characters. The purge now skips what it cannot read and writes it
back unchanged. install_from_git writes the agent copies through config.write_atomic.
"""

import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from harness import Sandbox  # noqa: E402
from claude_sessions import config as _c, events, harnesses, jsonstore, proc, skillscan, skills, hooks  # noqa: E402


BROKEN_ENTRY = {'matcher': 'Bash', 'hooks': [{'type': 'command', 'command': 'prettier --write .'}]}
VALID = {'matcher': 'Bash', 'hooks': [{'type': 'command', 'command': 'echo ok-hook'}]}


@pytest.fixture
def acct(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(hooks, 'confirm', lambda *a, **k: True)
    monkeypatch.setattr(hooks, 'flash', lambda *a, **k: None)
    d = tmp_path / 'acct'
    d.mkdir()
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [('acct', str(d))])
    return str(d)


def _seed(d, obj):
    with open(os.path.join(d, 'settings.json'), 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2)


def _json(d):
    with open(os.path.join(d, 'settings.json'), 'rb') as f:
        return json.loads(f.read().decode('utf-8-sig'))


@pytest.mark.parametrize('value', [[{'Stop': VALID}], 'junk'])
def test_purge_legacy_skips_a_top_level_hooks_that_is_not_an_object(acct, value):
    _seed(acct, {'hooks': value, 'permissions': {'allow': ['keep']}})
    hooks._purge_legacy(cfgdir=acct)
    assert _json(acct) == {'hooks': value, 'permissions': {'allow': ['keep']}}


@pytest.mark.parametrize('value', ['oops', 5, {'a': 1}])
def test_purge_legacy_leaves_a_non_list_event_and_removes_the_broken_entry(acct, value):
    _seed(acct, {'hooks': {'Stop': value, 'PreToolUse': [BROKEN_ENTRY]},
                 'permissions': {'allow': ['keep']}})
    hooks._purge_legacy(cfgdir=acct)
    assert _json(acct) == {'hooks': {'Stop': value}, 'permissions': {'allow': ['keep']}}


def test_purge_legacy_skips_non_dict_entries_and_malformed_hooks_lists(acct):
    odd = ['junk', 7, None, {'hooks': 5}, {'hooks': 'junk'}]
    _seed(acct, {'hooks': {'Stop': odd + [BROKEN_ENTRY, VALID]},
                 'permissions': {'allow': ['keep']}})
    hooks._purge_legacy(cfgdir=acct)
    assert _json(acct) == {'hooks': {'Stop': odd + [VALID]},
                           'permissions': {'allow': ['keep']}}


@pytest.mark.parametrize('value', [[{'Stop': VALID}], 'junk'])
def test_api_hooks_purge_answers_cleanly_on_a_top_level_hooks_that_is_not_an_object(acct, value):
    from claude_sessions import gui_api
    _seed(acct, {'hooks': value})
    assert gui_api.api_hooks_purge(None, {'cfgdir': acct}) == {'ok': True, 'removed': 0}
    assert _json(acct) == {'hooks': value}


@pytest.mark.parametrize('value', ['oops', 5, {'a': 1}])
def test_api_hooks_purge_leaves_a_non_list_event_and_removes_the_broken_entry(acct, value):
    from claude_sessions import gui_api
    _seed(acct, {'hooks': {'Stop': value, 'PreToolUse': [BROKEN_ENTRY]},
                 'permissions': {'allow': ['keep']}})
    assert gui_api.api_hooks_purge(None, {'cfgdir': acct}) == {'ok': True, 'removed': 1}
    assert _json(acct) == {'hooks': {'Stop': value}, 'permissions': {'allow': ['keep']}}


class _Done:
    def __init__(self, rc=0, stderr=''):
        self.returncode = rc
        self.stderr = stderr


@pytest.fixture
def git(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    personal = tmp_path / 'roots' / 'acct' / 'skills'
    env = SimpleNamespace(home=home, personal=personal, bundle=None)
    monkeypatch.setattr(_c, 'config_dir', str(home))
    monkeypatch.setattr(harnesses, 'skill_roots', lambda: [('acct', str(personal))])
    monkeypatch.setattr(harnesses, 'project_skill_roots',
                        lambda p: [os.path.join(p, '.claude', 'skills')])

    import shutil

    def fake_run(args, **kw):
        shutil.copytree(str(env.bundle), args[-1], dirs_exist_ok=True)
        return _Done()

    monkeypatch.setattr(proc, 'run', fake_run)
    monkeypatch.setattr(skillscan, 'review_gate', lambda *a, **k: True)
    return env


def test_install_from_git_writes_the_agent_copy_through_write_atomic(git, tmp_path, monkeypatch):
    src = tmp_path / 'src' / 'bundle'
    (src / 'skills' / 'deck').mkdir(parents=True)
    (src / 'skills' / 'deck' / 'SKILL.md').write_text(
        '---\nname: deck\ndescription: Build decks for the team when asked to present\n---\n\nbody\n',
        encoding='utf-8')
    (src / 'agents').mkdir()
    (src / 'agents' / 'w.md').write_text('---\nname: w\nmodel: sonnet\n---\n\nbody\n', encoding='utf-8')
    git.bundle = src

    written = []
    real = _c.write_atomic

    def recording(path, text, mode=None):
        written.append(os.path.normpath(path))
        return real(path, text, mode=mode)

    monkeypatch.setattr(_c, 'write_atomic', recording)
    ok, msg = skills.install_from_git('https://example.com/o/r', '', 'haiku')

    assert (ok, msg) == (True, 'Installed 1 skill(s), 1 agent(s)')
    agent = os.path.normpath(os.path.join(str(git.home), 'agents', 'w.md'))
    assert agent in written
    assert 'model: haiku' in open(agent, encoding='utf-8').read()


def test_api_hooks_purge_keeps_a_broken_hook_the_user_wrote(acct):
    from claude_sessions import gui_api
    _seed(acct, {'hooks': {'Stop': [{'matcher': 'Bash', 'hooks': [
        {'type': 'command', 'command': 'prettier --write x'}]}]}})
    assert gui_api.api_hooks_purge(None, {'cfgdir': acct}) == {'ok': True, 'removed': 0}
    assert _json(acct) == {'hooks': {'Stop': [{'matcher': 'Bash', 'hooks': [
        {'type': 'command', 'command': 'prettier --write x'}]}]}}


def test_api_hooks_purge_removes_only_the_archeus_hook_beside_a_user_hook(acct):
    from claude_sessions import gui_api
    _seed(acct, {'hooks': {'Stop': [{'matcher': 'Bash', 'hooks': [
        {'type': 'command', 'command': 'prettier --write .'},
        {'type': 'command', 'command': 'echo my-own-hook'}]}]}})
    assert gui_api.api_hooks_purge(None, {'cfgdir': acct}) == {'ok': True, 'removed': 1}
    assert _json(acct) == {'hooks': {'Stop': [{'matcher': 'Bash', 'hooks': [
        {'type': 'command', 'command': 'echo my-own-hook'}]}]}}
