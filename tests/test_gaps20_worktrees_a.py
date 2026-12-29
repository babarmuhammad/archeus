"""T-1640: claude_sessions/worktrees.py:284-333 multi-repo project_board at ff69adf0.

Selected candidates, not measured coverage. Closest existing assertions:
tests/test_plugins_worktrees.py:_multi stubs discovery, classify, state, board
and remember, and checks the parent-directory result, one-level submodule
nesting, the single-repo shape, the once-only scan and the overlap pass-through.
It never checks a submodule's detached branch, three-level nesting, sublabels,
the tops sort, an empty board, the main-flag choice or what remember receives.
"""

import os

from claude_sessions import connections, repos, worktrees


def _wt(path, branch='main', head='aaaaaaa', main=True, dirty=0, live=False):
    return {'path': path, 'name': os.path.basename(path), 'branch': branch,
            'head': head, 'main': main, 'dirty': dirty, 'ahead': 0, 'behind': 0,
            'session': {'live': True} if live else None}


def _board(path, **kw):
    return {'repo': True, 'worktrees': [_wt(path, **kw)]}


def _world(monkeypatch, found, kinds=None, states=None, boards=None, remembered=None):
    calls = []
    monkeypatch.setattr(connections, '_discover_repos', lambda root, folder: list(found))
    monkeypatch.setattr(repos, 'find_git_repos', lambda root, **k: [])
    monkeypatch.setattr(repos, 'classify', lambda p: (kinds or {}).get(p, 'repo'))
    monkeypatch.setattr(repos, 'state', lambda p, **k: (states or {})[p])
    monkeypatch.setattr(repos, 'remember',
                        lambda measured: (remembered if remembered is not None else []).append(measured))
    monkeypatch.setattr(worktrees, '_sessions_by_cwd', lambda root, folder: {})

    def board(path, folder=None, by_cwd=None):
        calls.append(path)
        return (boards or {}).get(path) or _board(path)

    monkeypatch.setattr(worktrees, 'board', board)
    return calls


def test_submodule_uses_state_not_worktree_list(monkeypatch, tmp_path):
    core = os.path.join(str(tmp_path), 'core')
    calls = _world(monkeypatch, [core], kinds={core: 'submodule'}, states={core: {
        'branch': '', 'dirty': 2, 'ahead': 0, 'behind': 0, 'head': 'abc1234', 'stale': False}})
    b = worktrees.project_board(str(tmp_path))
    entry = b['repos'][0]
    assert calls == []
    assert entry['kind'] == 'submodule'
    assert entry['branch'] == 'detached @ abc1234'
    assert entry['head'] == 'abc1234' and entry['dirty'] == 2


def test_nested_repo_attaches_to_longest_ancestor(monkeypatch, tmp_path):
    a = os.path.join(str(tmp_path), 'a')
    ab = os.path.join(a, 'b')
    abc = os.path.join(ab, 'c')
    _world(monkeypatch, [abc, a, ab])
    b = worktrees.project_board(str(tmp_path))
    top = b['repos']
    assert [t['name'] for t in top] == ['a']
    assert [c['name'] for c in top[0]['children']] == ['b']
    assert [c['name'] for c in top[0]['children'][0]['children']] == ['c']


def test_sublabel_follows_gitmodules_file(monkeypatch, tmp_path):
    ws = os.path.join(str(tmp_path), 'ws')
    plain = os.path.join(str(tmp_path), 'plain')
    os.makedirs(ws)
    os.makedirs(plain)
    with open(os.path.join(ws, '.gitmodules'), 'w', encoding='utf-8') as f:
        f.write('[submodule "core"]\n')
    _world(monkeypatch, [ws, plain])
    by_name = {e['name']: e for e in worktrees.project_board(str(tmp_path))['repos']}
    assert by_name['ws']['sublabel'] == 'submodules'
    assert by_name['plain']['sublabel'] == 'nested repos'


def test_tops_sort_live_then_dirty_then_name(monkeypatch, tmp_path):
    root = str(tmp_path)
    spec = {'Beta': (0, True), 'alpha': (5, False), 'Gamma': (5, False), 'Delta': (0, False)}
    found = [os.path.join(root, n) for n in spec]
    boards = {os.path.join(root, n): _board(os.path.join(root, n), dirty=d, live=lv)
              for n, (d, lv) in spec.items()}
    _world(monkeypatch, found, boards=boards)
    names = [e['name'] for e in worktrees.project_board(root)['repos']]
    assert names == ['Beta', 'alpha', 'Gamma', 'Delta']


def test_empty_board_is_skipped_and_main_is_flagged_one(monkeypatch, tmp_path):
    root = str(tmp_path)
    empty, full, nomain = (os.path.join(root, n) for n in ('empty', 'full', 'nomain'))
    boards = {
        empty: {'repo': True, 'worktrees': []},
        full: {'repo': True, 'worktrees': [
            _wt(full, branch='feat', head='h1', main=False),
            _wt(full, branch='main', head='h2', main=True)]},
        nomain: {'repo': True, 'worktrees': [_wt(nomain, branch='x', main=False)]},
    }
    _world(monkeypatch, [empty, full, nomain], boards=boards)
    b = worktrees.project_board(root)
    by_name = {e['name']: e for e in b['repos']}
    assert set(by_name) == {'full', 'nomain'}
    assert b['multi'] is True
    assert (by_name['full']['branch'], by_name['full']['head']) == ('main', 'h2')
    assert by_name['nomain']['branch'] == 'x'
    assert by_name['full']['overlaps'] == [] and by_name['full']['overlaps_skipped'] is False


def test_remember_gets_surviving_entries(monkeypatch, tmp_path):
    root = str(tmp_path)
    empty, full = os.path.join(root, 'empty'), os.path.join(root, 'full')
    remembered = []
    _world(monkeypatch, [empty, full], remembered=remembered,
           boards={empty: {'repo': True, 'worktrees': []}})
    worktrees.project_board(root)
    assert len(remembered) == 1
    assert set(remembered[0]) == {full}
    assert remembered[0][full]['name'] == 'full'
