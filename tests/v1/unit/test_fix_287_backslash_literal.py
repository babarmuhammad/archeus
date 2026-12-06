"""T-3210: the unconditional ``replace('\\\\', '/')`` must keep a POSIX backslash literal.

Two sites are pinned here — the one classification line in ``repos.classify`` and the
one split in ``recall._path_segments`` — in this Linux container, where a backslash is
an ordinary filename character. A directory named ``.git\\modules\\nat`` is ONE name
holding two literal backslashes, not a submodule store ``.git/modules/at``, and a
source file ``my\\module.py`` is ONE file, not the two unrelated words ``my`` and
``module``.

Windows behaviour (``os.sep == '\\\\'``) is byte-for-byte unchanged, so every test here
is POSIX-only and skips on Windows, where those backslashes ARE separators by design.
Filesystem-only, all writes under tmp_path, and the autouse guard below fails any test
that tries to start a process (classification never shells out; the fake mirrors the
``repos._git`` fakes in tests/v1/unit/test_gaps27_cs_search_repos_a.py).
"""
import os

import pytest

from claude_sessions import proc, recall, repos

POSIX_ONLY = pytest.mark.skipif(
    os.sep == '\\',
    reason="Windows-only behaviour is pinned by the existing suite; here backslash is an ordinary character")

@pytest.fixture(autouse=True)
def _no_process(monkeypatch):
    def no_process(*a, **k):
        raise AssertionError('a test tried to start a process')

    monkeypatch.setattr(proc, 'run', no_process)


@POSIX_ONLY
def test_classify_backslash_inside_gitdir_target_is_not_a_submodule(tmp_path):
    """Same defect, same fixed line, fixture the containment guard accepts: the store
    sits INSIDE the working tree, so `_gitdir` returns it and `classify`'s replace is
    the only thing left between the name `.git\\modules\\nat` and a wrong 'submodule'.
    """
    sub = tmp_path / 'sub'
    store = sub / '.git\\modules\\nat'
    store.mkdir(parents=True)
    (sub / '.git').write_text('gitdir: %s\n' % store, encoding='utf-8')
    assert repos.classify(str(sub)) == 'repo'


@POSIX_ONLY
def test_path_segments_keeps_a_posix_backslash_literal():
    """One file `my\\module.py` must stay one segment; today the replace splits it
    into the two fabricated tokens `my` and `module`, which an unrelated query then
    scores as a match that does not exist."""
    segs = recall._path_segments({'source_files': ['srv/app/my\\module.py']})
    assert 'my\\module.py' in segs      # the literal lowered segment
    assert 'my\\module' in segs         # and its splitext stem
    assert 'my' not in segs             # not the two fabricated tokens...
    assert 'module' not in segs         # ...a query for either word must not match
    assert {'srv', 'app'} <= segs       # the ordinary '/' split still works
