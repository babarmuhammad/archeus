"""T-1870: edges of `claude_sessions/search.py` (session search) and
`claude_sessions/repos.py` (repo discovery, cached git state).

Seams: `repos._git` (the one git call site) is replaced by a fake that records argv
and returns canned porcelain, and `proc.run` raises if anything reaches it, so no
process starts. The interactive search loop runs with `ui.wait_event` and the
`render` helpers replaced. Transcripts, `.name` files, HEAD files and the caches are
real files under tmp_path; `config.config_dir` and `stats.cache_file` point there and
`harnesses.of_path` is pinned to Claude Code so no real account home is read.
"""

import builtins
import json
import os
import time
from pathlib import Path

import pytest

from claude_sessions import config, harnesses, proc, render, repos, search, stats, store, ui


class FakeGit:
    def __init__(self):
        self.calls = []
        self.out = ''

    def __call__(self, args, cwd, timeout=15):
        self.calls.append((list(args), cwd, timeout))
        return self.out


@pytest.fixture
def git(monkeypatch):
    fake = FakeGit()
    monkeypatch.setattr(repos, '_git', fake)

    def no_process(*a, **k):
        raise AssertionError('a test tried to start a process')
    monkeypatch.setattr(proc, 'run', no_process)
    return fake


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    root = tmp_path / 'cfg'
    root.mkdir()
    monkeypatch.setattr(config, 'config_dir', str(root))
    monkeypatch.setattr(stats, 'cache_file', str(root / 'archeus-stats-cache.json'))
    monkeypatch.setattr(stats, '_disk_cache', None)
    monkeypatch.setattr(stats, '_cache_dirty', False)
    monkeypatch.setattr(harnesses, 'of_path', lambda p: {'id': 'claude'})
    return root


def make_repo(path, head='ref: refs/heads/main\n'):
    (path / '.git').mkdir(parents=True)
    (path / '.git' / 'HEAD').write_text(head, encoding='utf-8')
    return path


# ── repos: classification and paths ──────────────────────────

def test_classify_repo_worktree_submodule_and_non_repos(tmp_path):
    main = make_repo(tmp_path / 'main')
    wt = tmp_path / 'wt'
    wt.mkdir()
    (wt / '.git').write_text(f'gitdir: {main / ".git" / "worktrees" / "wt"}\n', encoding='utf-8')
    parent = tmp_path / 'parent'
    sub = parent / 'vendor' / 'sub'
    sub.mkdir(parents=True)
    (sub / '.git').write_text('gitdir: ../../.git/modules/sub\n', encoding='utf-8')
    garbage = tmp_path / 'garbage'
    garbage.mkdir()
    (garbage / '.git').write_text('not a gitfile\n', encoding='utf-8')
    bare = tmp_path / 'bare'
    bare.mkdir()

    assert repos.classify(str(main)) == 'repo'
    assert repos.classify(str(wt)) == 'worktree'
    assert repos.classify(str(sub)) == 'submodule'
    assert repos.classify(str(garbage)) is None
    assert repos.classify(str(bare)) is None


def test_gitfile_with_crlf_is_read(tmp_path):
    real = tmp_path / 'real'
    (real / '.git' / 'modules' / 'x').mkdir(parents=True)
    link = tmp_path / 'link'
    link.mkdir()
    (link / '.git').write_bytes(b'gitdir: ../real/.git/modules/x\r\n')

    assert repos.classify(str(link)) == 'submodule'


def test_paths_with_spaces_and_dotdot_resolve_to_the_repo(tmp_path):
    app = make_repo(tmp_path / 'my projects' / 'app x')
    inside = str(tmp_path / 'my projects' / 'app x' / 'src' / '..' / 'deep' / 'er')

    assert repos.owner_of(inside) == str(app)


def test_owner_of_a_path_outside_any_repo_is_empty(tmp_path):
    lone = tmp_path / 'nogit' / 'a'
    lone.mkdir(parents=True)

    found = repos.owner_of(str(lone))
    assert not found.startswith(str(tmp_path / 'nogit'))


def test_find_git_repos_keeps_submodules_and_drops_worktrees_and_skipped_dirs(tmp_path):
    root = tmp_path / 'root'
    a = make_repo(root / 'a')
    sub = root / 'a' / 'vendor' / 'sub'
    sub.mkdir(parents=True)
    (sub / '.git').write_text('gitdir: ../../.git/modules/sub\n', encoding='utf-8')
    wt = root / 'wt'
    wt.mkdir()
    (wt / '.git').write_text(f'gitdir: {a / ".git" / "worktrees" / "wt"}\n', encoding='utf-8')
    make_repo(root / 'node_modules' / 'x')
    make_repo(root / '.hidden' / 'y')
    deep = make_repo(root / 'd1' / 'd2' / 'd3' / 'd4')
    make_repo(root / 'd1' / 'd2' / 'd3' / 'd4' / 'x' / 'd5')

    found = {os.path.normcase(p) for p in repos.find_git_repos(str(root))}

    assert found == {os.path.normcase(str(a)), os.path.normcase(str(sub)),
                     os.path.normcase(str(deep))}


def test_find_git_repos_stops_at_the_directory_budget(tmp_path, monkeypatch):
    root = tmp_path / 'root'
    for i in range(10):
        make_repo(root / f'r{i}')
    monkeypatch.setattr(repos, 'MAX_DIRS', 3)

    assert len(repos.find_git_repos(str(root))) <= 3


def test_find_subprojects_returns_manifest_dirs_but_never_the_root(tmp_path):
    root = tmp_path / 'root'
    (root / 'web' / 'deep').mkdir(parents=True)
    (root / 'web' / 'package.json').write_text('{}', encoding='utf-8')
    (root / 'web' / 'deep' / 'go.mod').write_text('module x\n', encoding='utf-8')
    (root / 'package.json').write_text('{}', encoding='utf-8')
    (root / 'lib').mkdir()

    found = {os.path.basename(p) for p in repos.find_subprojects(str(root))}

    assert found == {'web', 'deep'}


def test_index_stamp_reads_the_index_inside_a_real_git_dir(tmp_path):
    repo = make_repo(tmp_path / 'repo')
    index = repo / '.git' / 'index'
    index.write_bytes(b'DIRC')
    os.utime(index, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))

    assert repos._index_stamp(str(repo)) == 1_700_000_000_000_000_000


@pytest.mark.xfail(strict=True, reason='claude_sessions/repos.py:239 _index_stamp joins an empty gitdir, so the stat hits "index" in the process cwd instead of returning 0')
def test_index_stamp_without_a_git_dir_is_zero_xfail(tmp_path, monkeypatch):
    cwd = tmp_path / 'cwd'
    cwd.mkdir()
    (cwd / 'index').write_bytes(b'not git')
    plain = tmp_path / 'plain'
    plain.mkdir()
    monkeypatch.chdir(cwd)

    assert repos._index_stamp(str(plain)) == 0


# ── repos: HEAD and porcelain ────────────────────────────────

def test_head_branch_handles_detached_crlf_and_binary(tmp_path):
    detached = make_repo(tmp_path / 'detached', head='3f2a9c1d0e4b5a6f7e8d9c0b1a2f3e4d5c6b7a89\n')
    crlf = make_repo(tmp_path / 'crlf', head='ref: refs/heads/dev\r\n')
    binary = tmp_path / 'binary'
    (binary / '.git').mkdir(parents=True)
    (binary / '.git' / 'HEAD').write_bytes(b'\xff\xfe\x00\x01junk')

    assert repos.head_branch(str(detached)) == ''
    assert repos.head_branch(str(crlf)) == 'dev'
    assert repos.head_branch(str(binary)) == ''


@pytest.mark.xfail(strict=True, reason='claude_sessions/repos.py:192 head_branch reads only 512 characters of HEAD, so a long branch name comes back truncated')
def test_head_branch_keeps_a_long_branch_name_whole_xfail(tmp_path):
    name = 'feature/' * 70 + 'x'
    repo = make_repo(tmp_path / 'long', head=f'ref: refs/heads/{name}\n')

    assert repos.head_branch(str(repo)) == name


def test_fields_parses_porcelain_v2_with_crlf(git):
    git.out = ('# branch.oid 0123456789abcdef\r\n# branch.head dev\r\n'
               '# branch.ab +2 -3\r\n1 .M N... 100644 a.py\r\n? new.txt\r\n')

    fields = repos._fields('/r')

    assert fields == {'dirty': 2, 'ahead': 2, 'behind': 3, 'head': '01234567'}


def test_fields_ignores_a_malformed_ahead_behind_line(git):
    git.out = '# branch.oid abcdef12\n# branch.ab +x -y\n'

    assert repos._fields('/r') == {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': 'abcdef12'}


def test_fields_returns_none_when_git_fails(git):
    git.out = None

    assert repos._fields('/r') is None


def test_option_shaped_repo_name_reaches_git_only_as_cwd(tmp_path, cfg, git):
    dash = make_repo(tmp_path / '-rf')
    git.out = '# branch.oid abcdef12\n'

    assert str(dash) in repos.find_git_repos(str(tmp_path))
    repos.state(str(dash), refresh=True)

    args, cwd, _ = git.calls[0]
    assert args == ['status', '--porcelain=v2', '--branch']
    assert cwd == str(dash)


# ── repos: cached state ──────────────────────────────────────

def test_state_without_refresh_serves_the_cache_and_never_calls_git(tmp_path, cfg, git):
    repo = make_repo(tmp_path / 'repo', head='ref: refs/heads/main\n')
    repos.remember({str(repo): {'dirty': 4, 'ahead': 1, 'behind': 0, 'head': 'abc'}})

    st = repos.state(str(repo), refresh=False)

    assert (st['branch'], st['dirty'], st['ahead'], st['stale']) == ('main', 4, 1, False)
    assert git.calls == []


def test_state_refresh_caches_within_the_ttl_and_refetches_when_index_moves(tmp_path, cfg, git):
    repo = make_repo(tmp_path / 'repo')
    git.out = '# branch.oid abcdef12\n? a\n'

    repos.state(str(repo))
    repos.state(str(repo))
    assert len(git.calls) == 1

    index = repo / '.git' / 'index'
    index.write_bytes(b'DIRC')
    os.utime(index, ns=(2_000_000_000_000_000_000, 2_000_000_000_000_000_000))
    repos.state(str(repo))
    assert len(git.calls) == 2


def test_state_is_stale_when_git_fails_and_nothing_is_cached(tmp_path, cfg, git):
    repo = make_repo(tmp_path / 'repo')
    git.out = None

    st = repos.state(str(repo))

    assert (st['dirty'], st['stale']) == (0, True)


def test_corrupt_cache_file_is_replaced_by_a_valid_one(tmp_path, cfg):
    (cfg / 'archeus-repostate.json').write_bytes(b'{"repos": {"torn')
    repo = make_repo(tmp_path / 'repo')

    repos.remember({str(repo): {'dirty': 1, 'ahead': 0, 'behind': 0, 'head': 'x'}})

    saved = json.loads((cfg / 'archeus-repostate.json').read_text(encoding='utf-8'))
    assert saved['repos'][os.path.normcase(os.path.abspath(str(repo)))]['dirty'] == 1


def test_hand_edited_cache_entries_are_treated_as_misses(tmp_path, cfg, git):
    repo = make_repo(tmp_path / 'repo')
    key = os.path.normcase(os.path.abspath(str(repo)))
    (cfg / 'archeus-repostate.json').write_text(json.dumps({
        'repos': {key: {'at': 'soon', 'dirty': 3}},
        'roots': {key: {'at': 1, 'list': [1, 'x']}},
    }), encoding='utf-8')

    st = repos.state(str(repo), refresh=False)

    assert (st['dirty'], st['stale']) == (0, True)


@pytest.mark.xfail(strict=True, reason='claude_sessions/repos.py:213-218 and 227-234 an unreadable cache reads as empty and _save_cache overwrites it; jsonstore.load records OSError and the savers refuse to write, this module does not')
def test_unreadable_cache_is_not_overwritten_xfail(tmp_path, cfg, monkeypatch):
    cache = cfg / 'archeus-repostate.json'
    keep = '/keep/me'
    cache.write_text(json.dumps({'repos': {keep: {
        'dirty': 2, 'ahead': 0, 'behind': 0, 'head': 'abc', 'at': time.time(), 'idx': 0}}}),
        encoding='utf-8')
    real_open = builtins.open

    def locked_cache(path, *a, **k):
        if str(path) == str(cache):
            raise PermissionError(13, 'sharing violation', str(path))
        return real_open(path, *a, **k)
    monkeypatch.setattr(repos, 'open', locked_cache, raising=False)

    repos.remember({str(tmp_path / 'other'): {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': ''}})

    assert keep in json.loads(cache.read_text(encoding='utf-8'))['repos']


def test_summary_counts_dirty_and_stale_repos_without_git(tmp_path, cfg, git):
    root = tmp_path / 'root'
    a = make_repo(root / 'a')
    make_repo(root / 'b')
    repos.remember({str(a): {'dirty': 1, 'ahead': 0, 'behind': 0, 'head': 'x'}})

    assert repos.summary(str(root)) == {'repos': 2, 'dirty': 1, 'stale': 1}
    assert git.calls == []


# ── search: the interactive query loop ───────────────────────

def row(name, haystack):
    return {'project': name, 'age': 'now', 'display': name, 'haystack': haystack,
            'path': f'/p/{name}', 'enc': 'E', 'sid': name, 'cfgdir': 'c', 'mtime': 0}


@pytest.fixture
def tui(monkeypatch):
    keys = []
    frames = []
    monkeypatch.setattr(ui, 'wait_event', lambda: keys.pop(0))
    monkeypatch.setattr(render, 'frame_height', lambda: 40)
    monkeypatch.setattr(render, 'header', lambda *a, **k: '')
    monkeypatch.setattr(render, 'hint_keys', lambda *a, **k: '')
    monkeypatch.setattr(render, 'cols', lambda parts, widths, aligns=None: parts[0])
    monkeypatch.setattr(render, 'row', lambda label, selected=False: label)
    monkeypatch.setattr(render, 'render_frame', lambda frame: frames.append(list(frame)))
    return keys


def run_search(monkeypatch, keys, rows, events):
    keys.extend(events)
    monkeypatch.setattr(search, 'build_search_index', lambda entries, silent=True: (rows, False))
    return search.global_search([])


def typed(text):
    return [('char', c) for c in text]


@pytest.mark.parametrize('query', ['.*', '[a', '(?', '\\d', '^x$'])
def test_regex_metacharacters_match_literally(monkeypatch, tui, query):
    rows = [row('other', 'zzz'), row('lit', 'pre ' + query + ' post')]

    result = run_search(monkeypatch, tui, rows, typed(query) + [('enter',)])

    assert result == ('resume', '/p/lit', 'E', 'lit', 'c')


def test_literal_dot_star_does_not_match_as_a_regex(monkeypatch, tui):
    rows = [row('axxb', 'axxb'), row('lit', 'a.*b')]

    result = run_search(monkeypatch, tui, rows, typed('a.*') + [('enter',)])

    assert result == ('resume', '/p/lit', 'E', 'lit', 'c')


@pytest.mark.parametrize('query', ['', '   ', '\t'])
def test_empty_or_blank_query_shows_everything_and_enter_takes_the_first(monkeypatch, tui, query):
    rows = [row('first', 'one'), row('second', 'two')]

    result = run_search(monkeypatch, tui, rows, typed(query) + [('enter',)])

    assert result == ('resume', '/p/first', 'E', 'first', 'c')


def test_space_separated_terms_are_and_ed(monkeypatch, tui):
    rows = [row('both', 'foo x bar'), row('one', 'foo only')]

    result = run_search(monkeypatch, tui, rows, typed('foo  bar') + [('enter',)])

    assert result == ('resume', '/p/both', 'E', 'both', 'c')


def test_enter_with_no_matches_keeps_the_loop_running(monkeypatch, tui):
    rows = [row('one', 'alpha')]

    result = run_search(monkeypatch, tui, rows,
                        typed('zz') + [('enter',), ('esc',), ('esc',)])

    assert result is None


def test_escape_clears_the_query_then_leaves(monkeypatch, tui):
    rows = [row('one', 'alpha')]

    result = run_search(monkeypatch, tui, rows, typed('z') + [('esc',), ('esc',)])

    assert result is None


def test_backspace_on_an_empty_query_is_harmless(monkeypatch, tui):
    rows = [row('one', 'alpha')]

    result = run_search(monkeypatch, tui, rows, [('back',), ('back',), ('esc',)])

    assert result is None


# ── search: the index built from transcripts ─────────────────

def build_index(cfg, lines, name_bytes=None, ppath='C:/Work/Billing App'):
    enc = 'C--Work-Billing-App'
    folder = Path(store.project_folder(str(cfg), enc))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'sess-1.jsonl').write_bytes(b''.join(lines))
    if name_bytes is not None:
        (folder / 'sess-1.name').write_bytes(name_bytes)
    index, _partial = search.build_search_index([(0.0, ppath, enc, str(cfg))])
    return index


TITLE = b'\xef\xbb\xbf{"type":"ai-title","title":"Refactor the parser"}\r\n'
HOSTILE = [
    TITLE,
    b'[1,2]\n',
    b'"just a string"\n',
    b'42\n',
    b'null\n',
    b'\xff\xfe not utf8 \xc3\n',
    b'\x00\x01\x02\n',
    b'\n',
    b'   \r\n',
    b'{"type":"user","message":{"role":"user","content":"please fix the crash in search"}}\r\n',
]


def test_index_survives_bom_crlf_invalid_utf8_and_non_dict_lines(cfg):
    index = build_index(cfg, HOSTILE)

    assert len(index) == 1
    assert index[0]['display'] == 'Refactor the parser'
    assert index[0]['sid'] == 'sess-1'
    assert 'refactor the parser' in index[0]['haystack']


def test_index_haystack_holds_the_project_basename_lowercased(cfg):
    index = build_index(cfg, HOSTILE)

    assert 'billing app' in index[0]['haystack']
    assert index[0]['project'] == 'Billing App'


def test_index_finds_the_title_after_a_three_megabyte_line(cfg):
    big = json.dumps({'type': 'user', 'pad': 'x' * 3_000_000}).encode() + b'\n'

    index = build_index(cfg, [big, b'{"type":"ai-title","title":"Huge session"}\n'])

    assert index[0]['display'] == 'Huge session'


def test_binary_transcript_falls_back_to_the_session_id(cfg):
    index = build_index(cfg, [b'\x89PNG\r\n\x1a\n' + bytes(range(256))])

    assert index[0]['display'] == 'sess-1'


def test_non_string_ai_title_is_ignored_for_the_next_one(cfg):
    index = build_index(cfg, [b'{"type":"ai-title","title":5}\n',
                              b'{"type":"ai-title","content":"Fallback title"}\n'])

    assert index[0]['display'] == 'Fallback title'


def test_name_file_wins_with_crlf_and_is_ignored_when_not_utf8(cfg):
    assert build_index(cfg, [TITLE], name_bytes=b'Renamed\r\n')[0]['display'] == 'Renamed'
    assert build_index(cfg, [TITLE], name_bytes=b'\xff\xfe\xfd')[0]['display'] == 'Refactor the parser'


@pytest.mark.xfail(strict=True, reason='claude_sessions/search.py:25-28 a non-str title from the disk stats cache (sessions.py:138-143 checks keys only) makes the join raise TypeError and the whole index fails')
def test_non_string_stats_field_does_not_crash_the_index_xfail(tmp_path, monkeypatch):
    item = (1.0, 'C:/w/app', 'E', 'sess-1', {'title': None, 'preview': 'hello there'}, str(tmp_path))
    monkeypatch.setattr(search, 'iter_all_sessions', lambda entries, title='', silent=True: iter([item]))
    monkeypatch.setattr(search, 'save_disk_cache', lambda: None)

    index, _partial = search.build_search_index([(0.0, 'C:/w/app', 'E', str(tmp_path))])

    assert 'hello there' in index[0]['haystack']
