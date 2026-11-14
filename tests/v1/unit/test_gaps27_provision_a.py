"""T-1819: gap probes for claude_sessions/provision.py at worktree pv20-fxs1.

Source lines leaned on: provision.py:23 (diff reports, never writes), 40-63
(_hooks_of, _hook_blocks, _n_hooks), 76-82 (_agents_of), 97-112 (_state, the
CLAUDE.md read at 110), 115-163 (diff), 171 (_plugin_source), 206-298 (apply:
hooks 256-266, agents 272-282, claude_md 289-296).

Not repeated here, already pinned by tests/test_gaps6_claude_sessions_provision_a.py,
tests/test_gaps6_claude_sessions_provision_b.py, tests/test_gaps12_provision_a.py and
tests/test_gaps21_provision_a.py: per-account sets, declined review, kinds filter,
hook save failure, agent OSError, skill failure, claude_md target and stale flag.

Real: jsonstore, config.write_json_atomic, hooks._load/_save, agents.user_agents_dir,
skills.install_skill, files under tmp_path. Faked: hooks.account_dirs, plugins.*,
statusline.*, events.record (jsonstore logs a quarantine there), config dirs.
"""

import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from claude_sessions import config as _c  # noqa: E402
from claude_sessions import events, hooks, jsonstore, plugins, statusline  # noqa: E402
from claude_sessions import provision as p  # noqa: E402


@pytest.fixture
def env(monkeypatch, tmp_path):
    e = SimpleNamespace(accounts=[], markets={}, plugins={}, statusline=set(),
                        installs=[], adds=[])
    monkeypatch.setattr(hooks, 'account_dirs', lambda: list(e.accounts))
    monkeypatch.setattr(_c, 'config_dir', str(tmp_path / 'default-home'))
    monkeypatch.setattr(_c, 'global_claude_md', str(tmp_path / 'default-home' / 'CLAUDE.md'))
    monkeypatch.setattr(events, 'record', lambda *a, **k: False)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, 'last_corruption', {})

    def known_marketplaces(cfg_dir=None):
        return [dict(v, name=n) for n, v in e.markets.get(cfg_dir, {}).items()]

    def installed(cfg_dir=None):
        return [{'key': k} for k in e.plugins.get(cfg_dir, [])]

    def add_marketplace(source, cfgdir=None):
        e.adds.append((source, cfgdir))
        e.markets.setdefault(cfgdir, {})[source.rsplit('/', 1)[-1]] = {'repo': source}
        return True, 'ok'

    def install_plugin(name, marketplace='', cfgdir=None):
        e.installs.append((name, marketplace, cfgdir))
        e.plugins.setdefault(cfgdir, []).append('%s@%s' % (name, marketplace))
        return True, 'ok'

    def install_statusline(cfgdir=None):
        e.statusline.add(cfgdir)
        return True, 'statusline ok'

    monkeypatch.setattr(plugins, 'known_marketplaces', known_marketplaces)
    monkeypatch.setattr(plugins, 'installed', installed)
    monkeypatch.setattr(plugins, 'add_marketplace', add_marketplace)
    monkeypatch.setattr(plugins, 'install_plugin', install_plugin)
    monkeypatch.setattr(statusline, 'is_installed', lambda cfgdir=None: cfgdir in e.statusline)
    monkeypatch.setattr(statusline, 'install', install_statusline)
    return e


def _account(env, tmp_path, name):
    path = tmp_path / name
    path.mkdir(parents=True, exist_ok=True)
    env.accounts.append((name, str(path)))
    return str(path)


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if isinstance(data, dict):
        data = json.dumps(data)
    mode = 'wb' if isinstance(data, bytes) else 'w'
    with open(path, mode, **({} if mode == 'wb' else {'encoding': 'utf-8'})) as f:
        f.write(data)


def _hook(cmd):
    return {'hooks': [{'type': 'command', 'command': cmd}]}


def _corrupt_copies(cfgdir):
    return [n for n in os.listdir(cfgdir) if n.startswith('settings.json.corrupt-')]


def test_level_up_then_rerun_finds_nothing_and_copies_nothing(env, tmp_path):
    """provision.py:206-298 apply and 115-163 diff: a second pass over a levelled tree.

    Every kind is pushed once from 'default' to 'work' through the real hooks,
    skills, agents and CLAUDE.md writers. The second diff must be clean and the
    second apply must do nothing, so re-running sync-accounts cannot duplicate a
    hook, a skill or a plugin install.
    """
    src = _account(env, tmp_path, 'default')
    dst = _account(env, tmp_path, 'work')
    _write(os.path.join(src, 'agents', 'a..b.md'), '# agent\n')
    _write(os.path.join(src, 'skills', 'x..y', 'SKILL.md'),
           '---\nname: x..y\ndescription: d\n---\nbody\n')
    _write(os.path.join(src, 'settings.json'), {'hooks': {'Stop': [_hook('run-it')]}})
    _write(os.path.join(src, 'CLAUDE.md'), '# rules\n')
    env.markets[src] = {'m': {'repo': 'acme/m'}}
    env.plugins[src] = ['p@m']
    env.statusline.add(src)

    d = p.diff()
    assert d['clean'] is False
    done = p.apply(d)
    assert len(done) == 7 and all(ok for *_, ok in done)

    assert p.diff()['clean'] is True
    assert p.apply() == []
    assert env.adds == [('acme/m', dst)]
    assert env.installs == [('p', 'm', dst)]
    with open(os.path.join(dst, 'settings.json'), encoding='utf-8') as f:
        assert len(json.load(f)['hooks']['Stop']) == 1
    assert os.path.isfile(os.path.join(dst, 'agents', 'a..b.md'))
    assert os.path.isfile(os.path.join(dst, 'skills', 'x..y', 'SKILL.md'))


@pytest.mark.parametrize('text', ['{not json', '[1, 2]', ''])
def test_corrupt_settings_are_moved_aside_and_the_hook_still_lands(env, tmp_path, text):
    """hooks.py:748-754 _load quarantines a non-dict or unparseable settings.json.

    provision.py:257-265 then writes the union hook into a fresh file. The
    corrupt original must survive as a settings.json.corrupt-* copy with the
    same bytes, so the user's permissions are not lost by a sync.
    """
    src = _account(env, tmp_path, 'default')
    dst = _account(env, tmp_path, 'work')
    _write(os.path.join(src, 'settings.json'), {'hooks': {'Stop': [_hook('run-it')]}})
    _write(os.path.join(dst, 'settings.json'), text)
    d = p.diff()
    done = p.apply(d, kinds=('hooks',))
    assert done == [('work', 'hooks', '1 hook(s)', True)]
    copies = _corrupt_copies(dst)
    assert len(copies) == 1
    with open(os.path.join(dst, copies[0]), encoding='utf-8') as f:
        assert f.read() == text
    with open(os.path.join(dst, 'settings.json'), encoding='utf-8') as f:
        assert json.load(f)['hooks']['Stop'] == [_hook('run-it')]


def test_diff_leaves_a_corrupt_settings_file_where_it_is(env, tmp_path):
    src = _account(env, tmp_path, 'default')
    dst = _account(env, tmp_path, 'work')
    _write(os.path.join(src, 'settings.json'), {'hooks': {'Stop': [_hook('run-it')]}})
    _write(os.path.join(dst, 'settings.json'), '{not json')
    p.diff()
    assert os.path.isfile(os.path.join(dst, 'settings.json'))
    with open(os.path.join(dst, 'settings.json'), encoding='utf-8') as f:
        assert f.read() == '{not json'


def test_unreadable_settings_refuses_the_write_and_keeps_the_path(env, tmp_path):
    """jsonstore.py:44-47 marks an OSError read as unreadable; hooks.py:761-762
    refuses to save over it; provision.py:265-266 records the refusal as a failure.

    settings.json is a directory here, which fails to open on every OS.
    """
    src = _account(env, tmp_path, 'default')
    dst = _account(env, tmp_path, 'work')
    _write(os.path.join(src, 'settings.json'), {'hooks': {'Stop': [_hook('run-it')]}})
    os.makedirs(os.path.join(dst, 'settings.json'))
    done = p.apply(p.diff(), kinds=('hooks',))
    assert done == [('work', 'hooks', '1 hook(s)', False)]
    assert os.path.isdir(os.path.join(dst, 'settings.json'))


def test_bom_and_crlf_settings_parse_and_count_as_present(env, tmp_path):
    """jsonstore.py:33 reads utf-8-sig, so a Notepad BOM and CRLF line endings
    parse; provision.py:51 then sees the hook and reports it missing only where
    it truly is absent. A CRLF-only CLAUDE.md is blank (provision.py:110 strips).
    """
    src = _account(env, tmp_path, 'default')
    dst = _account(env, tmp_path, 'work')
    text = ('{\r\n  "hooks": {"Stop": [{"hooks": [{"type": "command", '
            '"command": "run-it"}]}]}\r\n}\r\n')
    _write(os.path.join(src, 'settings.json'), b'\xef\xbb\xbf' + text.encode('utf-8'))
    _write(os.path.join(src, 'CLAUDE.md'), b'\r\n \r\n')
    d = p.diff()
    rows = {r['name']: r for r in d['accounts']}
    assert rows['default']['missing']['hooks'] == []
    assert rows['work']['missing']['hooks'] == ['Stop run-it']
    assert rows['default']['have']['claude_md'] is False
    assert _corrupt_copies(src) == []


def test_bom_only_claude_md_is_blank(env, tmp_path):
    src = _account(env, tmp_path, 'default')
    _account(env, tmp_path, 'work')
    _write(os.path.join(src, 'CLAUDE.md'), b'\xef\xbb\xbf')
    d = p.diff()
    assert d['accounts'][0]['have']['claude_md'] is False


@pytest.mark.parametrize('value', [5, True])
def test_n_hooks_survives_a_non_countable_block(monkeypatch, value):
    monkeypatch.setattr(hooks, '_load', lambda *_a: {'hooks': {'Stop': value}})
    assert p._n_hooks('cfg') == 0


@pytest.mark.parametrize('entry', ['junk', None, 5])
def test_hooks_of_skips_a_non_dict_entry_instead_of_crashing(monkeypatch, entry):
    monkeypatch.setattr(hooks, '_load', lambda *_a: {'hooks': {'Stop': [entry]}})
    assert p._hooks_of('cfg') == {}


@pytest.mark.parametrize('settings', [{'hooks': []}, {'hooks': {'Stop': 'x'}}])
def test_apply_hooks_step_survives_a_malformed_hooks_value(env, tmp_path, settings):
    src = _account(env, tmp_path, 'default')
    dst = _account(env, tmp_path, 'work')
    _write(os.path.join(src, 'settings.json'), {'hooks': {'Stop': [_hook('run-it')]}})
    _write(os.path.join(dst, 'settings.json'), settings)
    done = p.apply(p.diff(), kinds=('hooks',))
    assert ('work', 'hooks') in [(n, k) for n, k, _, _ in done]


def test_agents_of_lists_files_only(env, tmp_path):
    acct = _account(env, tmp_path, 'work')
    _write(os.path.join(acct, 'agents', 'a.md'), '# a\n')
    os.makedirs(os.path.join(acct, 'agents', 'folder.md'))
    assert set(p._agents_of(acct)) == {'a.md'}


def test_listed_names_stay_inside_their_account(env, tmp_path):
    """provision.py:81-82 and :94: names come from one directory listing and are
    keyed by basename, so the copy target at :276 is the selected account's agents dir
    and never a path taken from another account."""
    acct = _account(env, tmp_path, 'work')
    _write(os.path.join(acct, 'agents', 'a..b.md'), '# a\n')
    _write(os.path.join(acct, 'agents', 'notes.txt'), 'x')
    _write(os.path.join(acct, 'skills', 'x..y', 'SKILL.md'), '---\nname: x..y\n---\n')
    agents = p._agents_of(acct)
    skills = p._skills_of(acct)
    assert agents == {'a..b.md': os.path.join(acct, 'agents', 'a..b.md')}
    assert skills == {'x..y': os.path.join(acct, 'skills', 'x..y')}
    assert all(os.path.dirname(v) == os.path.join(acct, 'agents') for v in agents.values())


@pytest.mark.parametrize('key, expected', [
    ('x@m', 'm'),
    ('x@../m', ''),
    ('x@/abs', ''),
    ('x@m\\..\\m', ''),
    ('x@', ''),
    ('@m', ''),
])
def test_plugin_marketplace_resolves_only_to_a_registered_name(key, expected):
    """provision.py:170-171: the marketplace part is kept only when the union knows
    it, so a traversal-shaped marketplace cannot become an install target."""
    assert p._plugin_source({'m': {}}, key) == expected


def test_empty_and_none_inputs_are_nothing_to_do(env):
    """provision.py:115-163 with no accounts, :173-203 report on an empty plan,
    :206-298 apply with nothing to do or unknown kinds, :63 None blocks count zero."""
    empty = {'accounts': [], 'clean': True, 'plugin_sources': {}}
    assert p.report(empty)[-1] == '  Every account already has everything. Nothing to do.'
    assert p.apply(empty) == []
    assert p.apply(empty, kinds=()) == []
    assert p.apply(empty, kinds=('nope',)) == []
    assert p.diff() == {'accounts': [], 'clean': True, 'plugin_sources': {}}


def test_none_hook_block_counts_zero_and_keys_nothing(monkeypatch):
    monkeypatch.setattr(hooks, '_load', lambda *_a: {'hooks': {'Stop': None, 'Start': []}})
    assert p._n_hooks('cfg') == 0
    assert p._hooks_of('cfg') == {}


def test_partial_hook_failure_leaves_the_other_account_levelled(env, tmp_path, monkeypatch):
    """provision.py:256-266 per account: one failed save is recorded and the loop
    goes on; hooks.py:765 writes through config.write_json_atomic, faked to refuse
    one account only. The refused account's settings.json keeps its old bytes."""
    src = _account(env, tmp_path, 'default')
    a = _account(env, tmp_path, 'a')
    b = _account(env, tmp_path, 'b')
    _write(os.path.join(src, 'settings.json'), {'hooks': {'Stop': [_hook('run-it')]}})
    _write(os.path.join(a, 'settings.json'), '{"permissions": {"allow": ["Bash(ls)"]}}')
    real_write = _c.write_json_atomic

    def refuse_a(path, obj, indent=2, mode=None):
        if os.path.dirname(os.path.abspath(path)) == os.path.abspath(a):
            return False
        return real_write(path, obj, indent=indent, mode=mode)

    monkeypatch.setattr(_c, 'write_json_atomic', refuse_a)
    done = p.apply(p.diff(), kinds=('hooks',))
    assert done == [('a', 'hooks', '1 hook(s)', False), ('b', 'hooks', '1 hook(s)', True)]
    with open(os.path.join(a, 'settings.json'), encoding='utf-8') as f:
        assert f.read() == '{"permissions": {"allow": ["Bash(ls)"]}}'
    with open(os.path.join(b, 'settings.json'), encoding='utf-8') as f:
        assert json.load(f)['hooks']['Stop'] == [_hook('run-it')]
