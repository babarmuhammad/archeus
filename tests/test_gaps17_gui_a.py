"""Gap tests for the project and session rows in gui.py: list_projects,
list_sessions, _harness_payload, theme_palettes and _public_profile.

Every store, harness, session, stats and config read is faked. Project folders
and CLAUDE.md / graph.json fixtures live under tmp_path. The primary-dir tie
probe (set order at gui.py list_projects) is not kept: the tie only shows up
across processes with different PYTHONHASHSEED values, and this file runs none.
"""
import json
import os

from claude_sessions import config, gui, harnesses, sessions, stats, store, themes

CANARY = 'sk-canary-synthetic-0000'


def _dir(tmp_path, *parts):
    path = os.path.join(str(tmp_path), *parts)
    os.makedirs(path, exist_ok=True)
    return path


def _patch_projects(monkeypatch, entries, homes=(), settings=None, hidden=()):
    monkeypatch.setattr(store, 'all_projects', lambda: list(entries))
    monkeypatch.setattr(harnesses, 'instances', lambda: list(homes))
    monkeypatch.setattr(gui, 'load_settings', lambda: dict(settings or {}))
    monkeypatch.setattr(config, 'hidden_projects', lambda s=None: set(hidden))
    monkeypatch.setattr(sessions, 'format_age', lambda m: f'{m}s  ')


def test_list_projects_flags(monkeypatch, tmp_path):
    with_md = _dir(tmp_path, 'with_md')
    open(os.path.join(with_md, 'CLAUDE.md'), 'w').close()
    with_graph = _dir(tmp_path, 'with_graph')
    graph = store.workfile(with_graph, 'memory', 'graph.json')
    os.makedirs(os.path.dirname(graph))
    open(graph, 'w').close()
    plain = _dir(tmp_path, 'plain')
    gone = os.path.join(str(tmp_path), 'gone')
    entries = [(100, with_md, 'E_md', 'D1'),
               (200, with_graph, 'E_graph', 'D1'),
               (300, plain, 'E_plain', 'D1'),
               (400, gone, 'E_hid', 'D1')]
    _patch_projects(monkeypatch, entries, homes=[('work', 'D1', 'claude')],
                    settings={'project_defaults': {'E_plain': {'auto_memory': True},
                                                   'E_md': None}},
                    hidden={'E_hid'})

    rows = {r['encoded']: r for r in gui.list_projects()}

    assert rows['E_md']['set_up'] is True
    assert rows['E_graph']['set_up'] is True
    assert rows['E_plain']['set_up'] is False
    assert rows['E_hid']['set_up'] is False
    assert [r['encoded'] for r in gui.list_projects() if r['hidden']] == ['E_hid']
    assert rows['E_plain']['auto_memory'] is True
    assert rows['E_md']['auto_memory'] is False
    assert rows['E_graph']['auto_memory'] is False


def test_list_projects_groups_and_sorts(monkeypatch, tmp_path):
    alpha = _dir(tmp_path, 'alpha')
    beta = _dir(tmp_path, 'beta')
    d1 = os.path.join(str(tmp_path), 'cfg', 'work')
    d2 = os.path.join(str(tmp_path), 'cfg', 'home')
    old = os.path.join(str(tmp_path), 'cfg', 'old')
    entries = [(100, alpha, 'E_a', d1),
               (300, alpha, 'E_a', d2),
               (200, beta, 'E_b', d1),
               (50, beta, 'E_b', old)]
    _patch_projects(monkeypatch, entries,
                    homes=[('work', d1, 'claude'), ('home', d2, 'claude')])

    rows = gui.list_projects()

    assert [r['encoded'] for r in rows] == ['E_a', 'E_b']
    assert rows[0]['mtime'] == 300
    assert rows[0]['path'] == alpha
    assert rows[0]['accounts'] == ['work', 'home']
    assert rows[0]['primary_cfgdir'] == d1
    assert rows[1]['mtime'] == 200
    assert rows[1]['accounts'] == ['work', 'old']
    assert rows[1]['primary_cfgdir'] == d1


def test_list_projects_name_and_age(monkeypatch, tmp_path):
    root = os.path.abspath(os.sep)
    alpha = _dir(tmp_path, 'alpha')
    _patch_projects(monkeypatch, [(10, root, 'E_root', 'D1'),
                                  (20, alpha, 'E_alpha', 'D1')])

    rows = {r['encoded']: r for r in gui.list_projects()}

    assert rows['E_root']['name'] == root
    assert rows['E_root']['last_active'] == '10s'
    assert rows['E_alpha']['name'] == 'alpha'
    assert rows['E_alpha']['last_active'] == '20s'


def _sessions_env(monkeypatch, tmp_path, rows, stats_fn=None, usage=None):
    folder = os.path.join(str(tmp_path), 'cfg', 'projects', 'E1')
    monkeypatch.setattr(sessions, 'account_folders_for', lambda enc: [('work', folder)])
    monkeypatch.setattr(sessions, 'load_session_providers', lambda f: {})
    monkeypatch.setattr(sessions, 'scan_sessions', lambda f: list(rows))
    monkeypatch.setattr(sessions, 'format_age', lambda m: f'{m}s  ')
    monkeypatch.setattr(sessions, 'resolve_provider', lambda rec, sid, st: False)
    monkeypatch.setattr(store, 'transcript_path', lambda f, sid: os.path.join(f, sid + '.jsonl'))
    monkeypatch.setattr(stats, 'get_session_stats_cached', stats_fn or (lambda p: {}))
    monkeypatch.setattr(stats, '_sum_usage', usage or (lambda st: {}))
    monkeypatch.setattr(stats, 'fmt_tok', lambda n: f'{n}k')
    return folder


def test_list_sessions_title_chain_and_cfgdir(monkeypatch, tmp_path):
    rows = [(100, 's1', 'prev1', 3), (200, 's2', 'prev2', 1), (150, 's3', 'prev3', 0)]
    folder = _sessions_env(monkeypatch, tmp_path, rows)
    names = {'s2': 'Named'}
    titles = {'s1': 'From transcript'}
    monkeypatch.setattr(sessions, 'load_name', lambda f, sid: names.get(sid, ''))
    monkeypatch.setattr(sessions, 'get_session_title',
                        lambda p: titles.get(os.path.splitext(os.path.basename(p))[0], ''))

    out = gui.list_sessions('E1')

    assert [r['sid'] for r in out] == ['s2', 's3', 's1']
    by_sid = {r['sid']: r for r in out}
    assert by_sid['s2']['title'] == 'Named'
    assert by_sid['s1']['title'] == 'From transcript'
    assert by_sid['s3']['title'] == ''
    assert by_sid['s1']['count'] == 3
    assert by_sid['s2']['age'] == '200s'
    assert by_sid['s1']['account'] == 'work'
    assert by_sid['s1']['cfgdir'] == os.path.join(str(tmp_path), 'cfg')
    assert by_sid['s1']['cfgdir'] == os.path.dirname(os.path.dirname(folder))


def test_list_sessions_survives_stats_error(monkeypatch, tmp_path):
    rows = [(100, 's1', 'prev1', 1), (200, 's2', 'prev2', 1)]

    def boom(path):
        raise RuntimeError('corrupt stats cache')

    _sessions_env(monkeypatch, tmp_path, rows, stats_fn=boom)
    monkeypatch.setattr(sessions, 'load_name', lambda f, sid: 'n')
    monkeypatch.setattr(sessions, 'get_session_title', lambda p: '')

    out = gui.list_sessions('E1')

    assert [r['sid'] for r in out] == ['s2', 's1']
    assert all(r['tokens'] == '' and r['provider'] is False for r in out)


def test_list_sessions_zero_tokens_blank(monkeypatch, tmp_path):
    rows = [(100, 's1', 'p', 1)]
    monkeypatch.setattr(sessions, 'load_name', lambda f, sid: 'n')
    monkeypatch.setattr(sessions, 'get_session_title', lambda p: '')
    seen = []

    _sessions_env(monkeypatch, tmp_path, rows, usage=lambda st: {})
    assert gui.list_sessions('E1')[0]['tokens'] == ''

    _sessions_env(monkeypatch, tmp_path, rows, usage=lambda st: {'in': 0})
    assert gui.list_sessions('E1')[0]['tokens'] == ''

    def stats_fn(path):
        seen.append(path)
        return {'in': 1500}

    _sessions_env(monkeypatch, tmp_path, rows,
                  stats_fn=stats_fn, usage=lambda st: {'in': 1500})
    assert gui.list_sessions('E1')[0]['tokens'] == '1500k'
    assert seen and seen[0].endswith('s1.jsonl')


def test_harness_payload_headless_and_caps(monkeypatch):
    descs = {'claude': {'label': 'Claude'},
             'codex': {'label': 'Codex'},
             'pi': {'label': 'pi', 'headless_argv': ['pi', '-p']}}
    first_cap = next(iter(harnesses.CAPS))
    monkeypatch.setattr(harnesses, 'ids', lambda: ['claude', 'codex', 'pi'])
    monkeypatch.setattr(harnesses, 'descriptor', lambda hid: descs[hid])
    monkeypatch.setattr(harnesses, 'exe', lambda hid: '' if hid == 'codex' else 'bin')
    monkeypatch.setattr(harnesses, '_homes',
                        lambda: [('claude', '/h1'), ('codex', '/h2'), ('claude', '/h3')])
    monkeypatch.setattr(harnesses, 'cap',
                        lambda hid, k: (False, 'why') if hid == 'codex' and k == first_cap
                        else (True, ''))

    rows = {r['id']: r for r in gui._harness_payload()}

    assert rows['claude']['headless'] is True
    assert rows['codex']['headless'] is False
    assert rows['pi']['headless'] is True
    assert rows['claude']['available'] is True
    assert rows['codex']['available'] is False
    assert rows['claude']['label'] == 'Claude'
    assert rows['claude']['homes'] == ['/h1', '/h3']
    assert rows['codex']['homes'] == ['/h2']
    assert set(rows['codex']['caps']) == set(harnesses.CAPS)
    assert rows['codex']['caps'][first_cap] == [False, 'why']
    assert all(v == [True, ''] for k, v in rows['claude']['caps'].items())


def test_theme_palettes_are_copies(monkeypatch):
    base = {'a': {'bg': '#000000'}}
    monkeypatch.setattr(themes, 'PALETTES', base)

    out = gui.theme_palettes()
    out['a']['bg'] = '#ffffff'
    out['b'] = {}

    assert base == {'a': {'bg': '#000000'}}
    assert out['a'] is not base['a']


def test_public_profile_never_carries_a_secret():
    prof = {'id': 'p1', 'name': 'Gateway', 'base_url': 'https://gw.invalid',
            'api_key': CANARY, 'gateway_target_api_key': ''}

    out = gui._public_profile(prof)

    assert out == {'id': 'p1', 'name': 'Gateway', 'base_url': 'https://gw.invalid',
                   'api_key_set': True, 'gateway_target_api_key_set': False}
    assert CANARY not in json.dumps(out)


def test_public_profile_reports_unset_secrets():
    out = gui._public_profile({'id': 'p2'})

    assert out == {'id': 'p2', 'api_key_set': False, 'gateway_target_api_key_set': False}
