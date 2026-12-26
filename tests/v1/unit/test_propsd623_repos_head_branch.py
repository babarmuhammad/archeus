"""T-3496: what `claude_sessions/repos.py:head_branch` is willing to call a branch name.

`.git/HEAD` is repo content, not program state — a hand-restored, backup-synced or
archive-extracted `.git` can carry bytes `git` itself would never write. The read is
already `utf-8-sig`/`errors='ignore'`/`readline(4096)`; what it lacked was a word about
the alphabet: `str.strip()` removes whitespace only, so ESC, BEL, DEL and the other
control bytes survive into a *displayed* string (`workspace.py` interpolates
`repo['branch']` raw into the CLI/TUI headline, while `statusline.py` cleans it).

The clamp refuses such a name; it is not a ref grammar (an allowlist regex would refuse
`BugFix (#123)` and turn a repo that has a branch into a false `detached @ <sha>` claim),
it is not a length bound (the read is bounded by `readline(4096)`) and it never calls
`git` — `repos._git` is booby-trapped for the whole file as proof.
"""

import pytest

from claude_sessions import repos


@pytest.fixture(autouse=True)
def no_git_subprocess(monkeypatch):
    """The branch must stay a file read (the seam tests/test_repos.py:126-127 uses)."""
    monkeypatch.setattr(repos, '_git', lambda *a, **k: (_ for _ in ()).throw(
        AssertionError('the branch must not cost a subprocess')))


def make_repo(tmp_path, head):
    """Plain bytes into its own tmp_path: the planted bytes ARE the bytes on disk."""
    (tmp_path / '.git').mkdir(parents=True)
    (tmp_path / '.git' / 'HEAD').write_bytes(head)
    return str(tmp_path)


# ── red: control bytes are not a branch name ─────────────────

def test_a_head_carrying_an_osc_is_not_a_branch_name(tmp_path):
    repo = make_repo(tmp_path / 'osc', b'ref: refs/heads/main\x1b]0;pwned\x07\n')
    assert repos.head_branch(repo) == ''


def test_an_interior_control_byte_is_not_part_of_a_branch_name(tmp_path):
    repo = make_repo(tmp_path / 'interior', b'ref: refs/heads/ma\x01in\n')
    assert repos.head_branch(repo) == ''


def test_a_del_is_not_part_of_a_branch_name(tmp_path):
    repo = make_repo(tmp_path / 'del', b'ref: refs/heads/mai\x7fn\n')
    assert repos.head_branch(repo) == ''


# ── green keepers: real names, whole ─────────────────────────

@pytest.mark.parametrize('raw,expected', [
    (b'ref: refs/heads/main\n', 'main'),
    (b'ref: refs/heads/feature/nested/name\n', 'feature/nested/name'),
    (b'ref: refs/heads/feature/x\r\n', 'feature/x'),          # CRLF, test_gaps23 pin
    (b'ref: refs/heads/develop\n', 'develop'),
    (b'ref: refs/heads/dev\n', 'dev'),
    (b'ref: refs/heads/next\n', 'next'),
    (b'ref: refs/heads/x\n', 'x'),
    (b'ref: refs/heads/BugFix (#123)_v2-rc1\n', 'BugFix (#123)_v2-rc1'),
    (b'ref: refs/heads/release/2.0\n', 'release/2.0'),
    (b'ref: refs/heads/\xc3\xbcn\xc3\xafcode-branch\n', 'ünïcode-branch'),
])
def test_every_branch_name_the_house_fixtures_use_comes_back_byte_for_byte(tmp_path,
                                                                           raw, expected):
    repo = make_repo(tmp_path / 'named', raw)
    assert repos.head_branch(repo) == expected


def test_a_long_branch_name_still_comes_back_whole(tmp_path):
    """Mirrors the green pin of test_gaps27_cs_search_repos_a.py:201-205: a length
    clamp (255, PATH_MAX, any of them) is the intuitive companion to a charset clamp
    and it breaks THIS. The read is already bounded by `readline(4096)`."""
    name = 'feature/' * 70 + 'x'
    assert len(name) == 561
    repo = make_repo(tmp_path / 'long', f'ref: refs/heads/{name}\n'.encode('utf-8'))
    assert repos.head_branch(repo) == name


@pytest.mark.parametrize('raw', [
    b'9f1c0de0e0f2ab112233445566778899aabbccdd\n',            # detached sha
    b'\xff\xfe\x00\x01junk',                                   # binary HEAD pin
    b'',                                                      # empty HEAD file
])
def test_the_states_that_were_already_empty_stay_empty(tmp_path, raw):
    repo = make_repo(tmp_path / 'empty', raw)
    assert repos.head_branch(repo) == ''

    bare = tmp_path / 'bare'                                   # no HEAD at all
    (bare / '.git').mkdir(parents=True)
    assert repos.head_branch(str(bare)) == ''

    dirs = tmp_path / 'dirs'                                   # HEAD is a directory
    (dirs / '.git' / 'HEAD').mkdir(parents=True)
    assert repos.head_branch(str(dirs)) == ''                   # the except OSError arm

    ok = make_repo(tmp_path / 'ok', b'ref: refs/heads/main\n')
    assert repos.head_branch(ok + '\x00') == ''                 # NUL in the PATH
    assert repos.head_branch(ok) == 'main'                      # the clamp is on the
    # branch that comes back, never on the path that went in


def test_a_utf8_bom_head_still_resolves_and_the_clamp_runs_after_the_decode(tmp_path):
    """test_r52_t2229_b.py:125-130: `utf-8-sig` strips the mark, so the clamp screens
    text, not bytes — a non-ASCII name is measured and screened as characters."""
    repo = make_repo(tmp_path / 'bom', b'\xef\xbb\xbfref: refs/heads/\xc3\xbcn\xc3\xafcode\n')
    assert repos.head_branch(repo) == 'ünïcode'
