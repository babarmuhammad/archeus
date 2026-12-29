r'''T-9460 F2: the `.git`-file containment guard splits the path with an
unconditional ``replace('\\', '/')``, so on POSIX one directory named
``a\.git\modules\nat`` walks through the guard that exists to refuse it.

The source under test is the exact slice repos.py:84-98:

    def _git_dir_contained(path, gd):
        """A `.git` file may name a directory inside the working tree (a submodule's
        or worktree's own store under the tree) or a git store under a `.git/modules/`
        or `.git/worktrees/` of some repository. Anything else is refused: a planted
        `.git` file must not point archeus at an arbitrary directory's HEAD and refs."""
        real = os.path.normcase(os.path.realpath(gd))
        root = os.path.normcase(os.path.realpath(path))
        try:
            if os.path.commonpath([root, real]) == root:
                return True
        except ValueError:
            pass
        parts = real.replace('\\', '/').split('/')          # <-- line :96, the defect
        return any(parts[i] == '.git' and parts[i + 1] in ('modules', 'worktrees')
                   for i in range(len(parts) - 1)) and _linked_back(path, real)

On POSIX a backslash is an ordinary filename character: a directory named
``a\.git\modules\nat`` is ONE name holding two literal backslashes, not a
submodule store under ``.git/modules/``. Line :96 turns every backslash into a
separator BEFORE splitting, so the planted name becomes the components ``a``,
``.git``, ``modules``, ``nat`` and the ``('modules', 'worktrees')`` disjunct is
satisfied by a path that never had a `.git` directory in it; the
``and _linked_back(path, real)`` that follows is no rescue — `_linked_back`
trusts ``<gd>/gitdir``, a file inside the planted directory itself. This is the
third site of the T-3210 family — the other two are pinned in
tests/v1/unit/test_fix_287_backslash_literal.py, which this file copies rather
than imports.

The fix is the one T-3210 already landed twice in this same file: gate the
replace on the platform separator, the same shape as the fixed sibling in
``classify`` (``p = gd.replace('\\', '/') if os.sep == '\\' else gd``):

    parts = (real.replace('\\', '/') if os.sep == '\\' else real).split('/')

RED pair before the fix: probe 1
``test_a_planted_store_outside_the_tree_is_refused`` and probe 5
``test_a_backslash_inside_the_name_is_not_a_separator`` — `_gitdir` answers the
planted path instead of ``''`` because line :96 invented the `.git/modules`
pair. Probes 2, 3 and 4 are green controls (the foreign store without a back
link is refused; the real submodule store and the in-tree store still resolve)
and must be green before and after, unweakened.

Filesystem-only, no git process: the autouse `_no_process` fixture below fails
any test that tries to start one. Every fixture is built on
``Path(os.path.realpath(str(tmp_path)))`` because the guard compares
`os.path.realpath` values and a symlinked tmp dir would otherwise decide the
answer. Windows behaviour (`os.sep == '\\'`) is byte-for-byte unchanged, so the
POSIX-only probes skip there, as in the copied sibling file.
'''
import os
from pathlib import Path

import pytest

from claude_sessions import proc, repos

POSIX_ONLY = pytest.mark.skipif(
    os.sep == '\\',
    reason="Windows-only behaviour is pinned by the existing suite; here backslash is an ordinary character")


@pytest.fixture(autouse=True)
def _no_process(monkeypatch):
    def no_process(*a, **k):
        raise AssertionError('a test tried to start a process')

    monkeypatch.setattr(proc, 'run', no_process)


def _base(tmp_path):
    """The tmp dir already realpath-ed: the guard under test compares
    `os.path.realpath` values, so every path in every fixture derives from here."""
    return Path(os.path.realpath(str(tmp_path)))


def _planted_store(base):
    r"""The attacker's fixture: a working tree whose `.git` FILE names a store that
    is outside the tree and is NOT under any real `.git/modules`, and whose only
    path to the guard's pass is the backslash split — ONE directory named
    ``a\.git\modules\nat`` (two literal backslashes, zero separators). No `gitdir`
    back-link is written here: probe 1 adds it, probe 2 leaves it out."""
    root = base / 'proj'
    root.mkdir()
    store = base / 'evil' / 'a\\.git\\modules\\nat'
    store.mkdir(parents=True)
    (root / '.git').write_text('gitdir: %s\n' % store, encoding='utf-8')
    return root, store


def _legit_submodule(base):
    """A real submodule: tree `<base>/super/sub`, store
    `<base>/super/.git/modules/nat` — real directories with real separators —
    linked back at `<store>/gitdir` exactly as git writes it."""
    super_ = base / 'super'
    root = super_ / 'sub'
    root.mkdir(parents=True)
    store = super_ / '.git' / 'modules' / 'nat'
    store.mkdir(parents=True)
    (store / 'gitdir').write_text(str(root / '.git') + '\n', encoding='utf-8')
    (root / '.git').write_text('gitdir: %s\n' % store, encoding='utf-8')
    return root, store


@POSIX_ONLY
def test_a_planted_store_outside_the_tree_is_refused(tmp_path):
    r"""THE defect probe: with the back-link satisfied by the planter (a file
    inside the planted directory, so `_linked_back` cannot be blamed for the
    answer), the guard must still refuse — `_gitdir:81` answers '' when it does.
    RED today: line :96 turns the literal name `a\.git\modules\nat` into a fake
    `.git`/`modules` component pair and the guard says yes."""
    base = _base(tmp_path)
    root, store = _planted_store(base)
    (store / 'gitdir').write_text(str(root / '.git') + '\n', encoding='utf-8')
    assert repos._gitdir(str(root)) == ''


@POSIX_ONLY
def test_the_same_planted_store_without_a_back_link_is_also_refused(tmp_path):
    """GREEN control (before and after): the same planted store minus the
    `gitdir` file — the case `_linked_back` refuses today. The fix must not
    weaken it, and it shows probe 1's answer came from the split, not from
    `_linked_back`."""
    base = _base(tmp_path)
    root, store = _planted_store(base)
    assert repos._gitdir(str(root)) == ''


def test_a_real_submodule_store_under_a_parents_git_modules_still_resolves(tmp_path):
    """GREEN control on every platform (the must-not-regress case): `root` is a
    sibling of the parent's `.git`, so `commonpath` fails and the
    `('modules', 'worktrees')` disjunct at :97-99 is doing its legitimate job —
    with real directories and real separators, where the split (gated or not)
    sees the same components before and after the fix."""
    base = _base(tmp_path)
    root, store = _legit_submodule(base)
    assert repos._gitdir(str(root)) == os.path.realpath(str(store))


@POSIX_ONLY
def test_a_store_inside_the_working_tree_is_still_contained(tmp_path):
    """GREEN control: a store under `.git/modules` INSIDE the working tree is the
    `commonpath` arm at :91-92 and must not move."""
    base = _base(tmp_path)
    root = base / 'proj'
    store = root / 'vendor' / '.git' / 'modules' / 'nat'
    store.mkdir(parents=True)
    (root / '.git').write_text('gitdir: %s\n' % store, encoding='utf-8')
    assert repos._gitdir(str(root)) == os.path.realpath(str(store))


@POSIX_ONLY
def test_a_backslash_inside_the_name_is_not_a_separator(tmp_path):
    """Direct probe of the guard's decision itself — the boolean, not the string,
    so a later widening of `_linked_back` cannot hide the split again: the
    backslash-named store must NOT satisfy the `.git/modules` disjunct, and the
    legitimate submodule store must still satisfy it."""
    base = _base(tmp_path)
    root, store = _planted_store(base)
    (store / 'gitdir').write_text(str(root / '.git') + '\n', encoding='utf-8')
    assert repos._git_dir_contained(str(root), str(store)) is False
    root2, store2 = _legit_submodule(base)
    assert repos._git_dir_contained(str(root2), str(store2)) is True
