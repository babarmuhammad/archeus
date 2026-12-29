"""T-3212 — the DELETE guard must resolve symlinks before the containment test.

QWEN-REVIEW-T-9281 finding F4 (medium): `_managed_path_ok` compared
`os.path.normcase(os.path.abspath(v))` values, where the read guard
(`_cfgdir_ok`) already compared realpath values. On POSIX a symlink inside a
harness home pointing at an outside tree therefore read as inside it: deleting
`<home>/sub` where `sub` links to `<tmp>/outside/` takes the whole `outside/`
tree with it, so the guard has to resolve links before the equality/prefix
checks, on both the candidate and each home root.

Container reality (this file's first run, Linux, 2026-12-06): the card
predicted the symlink probe RED against this checkout, but the shipped body of
`_managed_path_ok` (gui_api.py:1003-1004) already reads
`p = os.path.normcase(os.path.realpath(v))` with realpath'd roots — the probe
is green with no edit, so this card adds no code change. The abspath-era
answer is pinned instead by
`test_the_pin_bites_when_the_guard_stops_resolving_links`, which patches
`os.path.realpath` back to `os.path.abspath` and asserts the guard then
answers True for the very path the pin below refuses: that is the card's red
test, kept as a counterfactual so it cannot rot.

Hard rules kept (card notes): only the guard is called, never its deletion
caller; the guard is a pure predicate and deletes nothing (asserted); every
path created lives under tmp_path; no subprocess, no threads, no sleeps, no
network, no deletion of anything.

Seam reused from tests/test_gaps8_gui_api_a.py: `harnesses._homes` answers one
synthetic tmp_path home and `harnesses.managed_dir_names` answers nothing, so
only the home prefix can accept a path. Existing coverage deliberately not
repeated: the non-str refusal (tests/v1/unit/test_gaps27_cs_gui_http_b.py:371)
and the managed-name symlink-out-of-project case
(tests/test_gaps8_gui_api_a.py, test_managed_path_refuses_symlink_out_of_known_project).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest

from claude_sessions import gui_api
from claude_sessions import harnesses as _harnesses


@pytest.fixture()
def home(monkeypatch, tmp_path):
    """One synthetic harness home; no managed dir names at all, so the
    managed-name fallback can never rescue a path in these tests."""
    root = tmp_path / 'home'
    root.mkdir()
    monkeypatch.setattr(_harnesses, '_homes', lambda: [('synth', str(root))])
    monkeypatch.setattr(_harnesses, 'managed_dir_names', lambda: set())
    return root


def _link_to_outside(home, tmp_path):
    """`home/'sub'` as a symlink to a real sibling tree `outside/` under no
    home. Returns (link_path, outside_dir). Skips where minting symlinks
    needs privilege the runner does not have (the unprivileged-Windows case;
    the junction twin is reviewed on a real Windows host)."""
    outside = tmp_path / 'outside'
    (outside / 'payload').mkdir(parents=True)
    link = home / 'sub'
    try:
        os.symlink(str(outside), str(link), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks need privilege on this platform')
    return link, outside


# the card's red probe — deleting the link entry takes outside/ with it, so the
# guard must refuse it; with abspath-only comparison (the card era) it answers True
def test_symlink_inside_home_to_outside_tree_is_not_deletable(home, tmp_path):
    link, outside = _link_to_outside(home, tmp_path)
    assert gui_api._managed_path_ok(str(link)) is False
    # the guard is a predicate: it refused, and neither tree moved
    assert outside.is_dir() and (outside / 'payload').is_dir() and link.is_symlink()


def test_the_pin_bites_when_the_guard_stops_resolving_links(home, tmp_path, monkeypatch):
    """Counterfactual for the card's 'red test first': the shipped guard reads
    realpath, so the pre-fix behaviour can no longer be observed against it.
    Swap the resolver for the card-era `abspath` and the same call accepts the
    escape — which is exactly why the test above refuses it. Restored at
    teardown by monkeypatch."""
    link, _outside = _link_to_outside(home, tmp_path)
    assert gui_api._managed_path_ok(str(link)) is False
    monkeypatch.setattr(os.path, 'realpath', os.path.abspath)
    assert gui_api._managed_path_ok(str(link)) is True


def test_real_directory_inside_the_home_stays_deletable(home):
    (home / 'real').mkdir()
    assert gui_api._managed_path_ok(str(home / 'real')) is True


def test_the_home_itself_is_refused(home):
    assert gui_api._managed_path_ok(str(home)) is False


def test_path_outside_every_home_with_no_managed_name_is_refused(home, tmp_path):
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    assert gui_api._managed_path_ok(str(elsewhere)) is False


def test_dotdot_spelling_of_an_escape_is_refused(home, tmp_path):
    # same shape as the pin at tests/test_gaps8_gui_api_a.py test_managed_path_normalises_...
    escape = os.path.join(str(home), 'sub', '..', '..', 'elsewhere')
    assert gui_api._managed_path_ok(escape) is False


def test_symlink_whose_target_is_still_inside_the_home_is_deletable(home):
    inside = home / 'real'
    inside.mkdir()
    link = home / 'link'
    try:
        os.symlink(str(inside), str(link), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks need privilege on this platform')
    assert gui_api._managed_path_ok(str(link)) is True
    assert gui_api._managed_path_ok(str(link / 'deeper')) is True


def test_nonexistent_paths_answer_by_prefix_as_before(home, tmp_path):
    # realpath must normalize non-existent paths the way abspath did
    assert gui_api._managed_path_ok(str(home / 'gone' / 'deep')) is True
    assert gui_api._managed_path_ok(str(tmp_path / 'nowhere')) is False
