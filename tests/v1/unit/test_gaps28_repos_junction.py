"""T-3215: both repository walks must not enter a Windows junction.

`_is_junction` (claude_sessions/repos.py) is the guard on both walks. Its Windows
branch reads FILE_ATTRIBUTE_REPARSE_POINT, which a fake entry cannot carry, so the
autouse `_junction_seam` answers it from the fake's `junction` flag instead. The
real-tree behaviour was checked by hand on Windows with a `New-Item -ItemType
Junction`: is_dir(follow_symlinks=False) is True, is_symlink() is False, and the
attribute bit is set.

  P1 a junction to a repo outside the root is not returned or classified (find_git_repos)
  P2 a junction to a manifest outside the root is not returned (find_subprojects)
  P3 an ordinary entry with no stat or junction support is still walked
  P4 a symlinked directory is still refused by is_dir(follow_symlinks=False)
  P5 real directories are walked; .hidden and SKIP_DIRS names are still skipped
"""

import os

import pytest

from claude_sessions import repos


def _n(path):
    """The comparison form of a path: what the walks actually return."""
    return os.path.normcase(os.path.abspath(str(path)))


def _repo(path):
    """A real repo on disk: a `.git` DIRECTORY is enough for `classify`."""
    os.makedirs(os.path.join(str(path), '.git'), exist_ok=True)
    return str(path)


def _entry(name, path, *, is_dir, is_symlink, junction=False):
    """A stand-in for `os.DirEntry` holding exactly what the two walks read.

    `junction` is answered by the `_is_junction` seam below, not by the entry.
    """
    ns = {
        'name': name,
        'path': str(path),
        'is_dir': lambda self, follow_symlinks=True: is_dir,
        'is_symlink': lambda self: is_symlink,
        'junction': junction,
    }
    return type('FakeEntry', (), ns)()


@pytest.fixture(autouse=True)
def _junction_seam(monkeypatch):
    """Windows answers junctions through st_file_attributes, which a fake entry
    cannot carry; the seam answers from the fake's `junction` flag instead."""
    monkeypatch.setattr(repos, '_is_junction', lambda e: bool(getattr(e, 'junction', False)))


def _fake_listing(monkeypatch, directory, injected=(), hidden=()):
    """Wrap the entries `os.scandir` yields for ONE directory.

    Every other directory delegates to the real `os.scandir`, and `monkeypatch`
    restores `os.scandir` at teardown — nothing is un-patched by hand.
    """
    real = os.scandir
    target = _n(directory)

    def scandir(path, *args, **kwargs):
        entries = list(real(path, *args, **kwargs))
        if _n(path) != target:
            return iter(entries)
        kept = [e for e in entries if e.name not in hidden]
        return iter(kept + list(injected))

    monkeypatch.setattr(repos.os, 'scandir', scandir)


def _spy_classify(monkeypatch):
    """Record every path `find_git_repos`/`find_subprojects` asked `classify` about."""
    seen = []
    real = repos.classify

    def spy(path):
        seen.append(_n(path))
        return real(path)

    monkeypatch.setattr(repos, 'classify', spy)
    return seen


# ── P1: the junction branch of find_git_repos ────────────────────

def test_a_junction_is_not_walked_as_a_directory(tmp_path, monkeypatch):
    """A junction entry (is_dir(follow_symlinks=False)=True, is_symlink()=False,
    is_junction()=True) whose target is a real repo OUTSIDE the root: the walk must
    not enter it, must not return it, and must not even classify its target.

    RED today: `find_git_repos` returns the outside repo and classifies it.
    """
    root = tmp_path / 'proj'
    root.mkdir()
    outside = _repo(tmp_path / 'elsewhere' / 'repo')
    seen = _spy_classify(monkeypatch)
    _fake_listing(monkeypatch, root, injected=[
        _entry('link', outside, is_dir=True, is_symlink=False, junction=True)])

    assert repos.find_git_repos(str(root)) == []
    assert _n(outside) not in seen


# ── P2: the same branch inside find_subprojects ─────────────────

def test_a_junction_is_not_walked_when_looking_for_subprojects(tmp_path, monkeypatch):
    """Same fake entry, and a REAL `pyproject.toml` inside the junction target:
    `find_subprojects` must not report a manifest that lives outside the root.

    RED today: it returns the target through the junction path.
    """
    root = tmp_path / 'proj'
    root.mkdir()
    target = tmp_path / 'elsewhere' / 'svc'
    target.mkdir(parents=True)
    (target / 'pyproject.toml').write_text('[project]\nname = "svc"\n', encoding='utf-8')
    _fake_listing(monkeypatch, root, injected=[
        _entry('link', target, is_dir=True, is_symlink=False, junction=True)])

    assert repos.find_subprojects(str(root)) == []


# ── P3: an ordinary entry is still walked ────────────────────────

def test_an_ordinary_entry_is_still_walked(tmp_path, monkeypatch):
    """A non-junction entry in front of a real directory holding a real `.git`:
    it is still walked. Guards against the junction check swallowing ordinary dirs."""
    root = tmp_path / 'proj'
    plain = root / 'plain'
    repo = _repo(plain)
    seen = _spy_classify(monkeypatch)
    _fake_listing(monkeypatch, root, injected=[
        _entry('plain', plain, is_dir=True, is_symlink=False)], hidden=('plain',))

    assert _n(repo) in [_n(p) for p in repos.find_git_repos(str(root))]
    assert _n(plain) in seen


# ── P4: the symlink refusal stays ───────────────────────────────

def test_a_symlinked_directory_is_still_not_walked(tmp_path, monkeypatch):
    """A symlinked directory (is_dir(follow_symlinks=False)=False, is_symlink()=True,
    is_junction()=False) aimed at a real repo outside the root: never returned, by
    the branch that already worked.

    GREEN today and after: the guard adds to the refusal, it does not replace it.
    """
    root = tmp_path / 'proj'
    root.mkdir()
    outside = _repo(tmp_path / 'elsewhere' / 'repo')
    _fake_listing(monkeypatch, root, injected=[
        _entry('link', outside, is_dir=False, is_symlink=True, junction=False)])

    assert repos.find_git_repos(str(root)) == []


# ── P5: the walk is not narrowed ────────────────────────────────

def test_a_plain_directory_tree_is_walked_normally(tmp_path):
    """Real directories only: the guard must not lose a repo, and the two existing
    refusals (a `.`-prefixed name, a name in SKIP_DIRS) still hold.

    GREEN today and after.
    """
    from claude_sessions.connections import SKIP_DIRS

    root = tmp_path / 'proj'
    assert 'node_modules' in SKIP_DIRS        # a NON-dot member: the refusal under test
    alpha = _repo(root / 'pkgs' / 'alpha')
    hidden = _repo(root / '.hidden' / 'sneaky')
    skipped = _repo(root / 'node_modules' / 'dep')
    (root / 'pkgs' / 'notarepo').mkdir(parents=True)

    found = [_n(p) for p in repos.find_git_repos(str(root))]

    assert _n(alpha) in found
    assert _n(hidden) not in found
    assert _n(skipped) not in found
