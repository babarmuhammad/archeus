"""T-3490 (MEDIUM-HIGH): `POST /api/rename` is the one `cfgdir`-consuming route on
this surface that never asks `gui_api._cfgdir_ok` — and here the parameter WRITES.

`_api_rename` (claude_sessions/gui.py:1022-1030) hands `body.get('cfgdir','')` to
`rename_session` (gui.py:539-545), which does `store.project_folder(cfgdir, enc)`;
`project_folder` (store.py:71-79) validates only `enc` (`is_encoded`, store.py:60-64:
`[A-Za-z0-9-]` only) and then `os.path.join(cfgdir, 'projects', enc)` with `cfgdir`
joined exactly as the caller gave it. If that directory exists, `sessions.save_name`
(sessions.py:381-390) writes the caller's text into `<sid>.name` inside it.

The two sibling POST routes in the same file both carry the two lines this one lacks
— the transcript route (gui.py:891-893) and the launch route (gui.py:1004-1006), the
launch route with exactly `if opts['cfgdir'] and not _cfgdir_ok(opts['cfgdir']): raise
BadRequest('not a known home folder')` — and every GET reaches `cfgdir` only through
`gui_api._folder` (:944) → `_known_cfgdir` (:930-938) → `_cfgdir_ok` (:972), whose
docstring calls the unvalidated parameter "a filesystem read primitive … on about
forty endpoints". This route is the write version of that primitive: any caller with
the token can stamp a name file into any directory laid out as `<dir>/projects/<enc>`,
including a real account's.

`_api_rename(q, body)` is a plain dispatch function — no token, no socket, no thread
— so it is called directly, as the review quotes it. No HTTP rig: the guard belongs to
the handler, and tests/v1/unit/test_gaps27_cs_gui_http_b.py (real loopback server) is
deliberately unused here. `harnesses._homes` is patched (the rig of
tests/test_gaps17_gui_a.py:177-186) so `_cfgdir_ok`, which compares
`os.path.normcase(os.path.realpath(v))`, never enumerates the real `~/.claude`; every
path below is realpathed and lives under this test's own `tmp_path`.

Red before the fix (the three probes):
  * test_a_rename_for_an_account_archeus_does_not_know_writes_no_file
    — no exception at all, `{'ok': True}` back, and `<folder>/<sid>.name` on disk
      holding the caller's text
  * test_the_same_call_for_a_home_archeus_does_know_still_works
    — nothing proves today that the sanctioned rename works
  * test_an_empty_cfgdir_is_the_active_account_and_is_not_refused
    — same: nothing pins the empty `cfgdir` (active account) arm
Green both sides (the keepers):
  * test_a_malformed_encoded_name_is_still_the_old_valueerror
  * test_a_folder_that_does_not_exist_is_still_refused_as_before
"""

import os

import pytest

from claude_sessions import gui, gui_api, harnesses, store

ENC = '-home-tmp-victim'          # legal under is_encoded: alnum and '-' only
SID = '7c1fabc7'                  # legal under save_name's [A-Za-z0-9][A-Za-z0-9_-]*
NAME = 'renamed by whoever holds the token'


def _root(p):
    """realpath(str(p)), created. Everything is realpathed because `_cfgdir_ok`
    compares `os.path.normcase(os.path.realpath(v))` and tmp_path may sit behind
    a symlink (`/tmp` -> `/private/tmp`)."""
    root = os.path.realpath(str(p))
    os.makedirs(root, exist_ok=True)
    return root


def _dir_with_project(p):
    """`_root(p)` plus the `<p>/projects/<ENC>` directory `rename_session` demands."""
    root = _root(p)
    folder = os.path.join(root, 'projects', ENC)
    os.makedirs(folder, exist_ok=True)
    return root, folder


def _only_fake_homes(monkeypatch, tmp_path):
    """The one home archeus knows is this test's own; the real ~/.claude stays blind."""
    monkeypatch.setattr(harnesses, '_homes',
                        lambda: [('claude', os.path.realpath(str(tmp_path / 'home')))])


def _body(cfgdir):
    return {'enc': ENC, 'cfgdir': cfgdir, 'sid': SID, 'name': NAME}


# ── red: the route writes wherever the caller points it ──────────────────────

def test_a_rename_for_an_account_archeus_does_not_know_writes_no_file(monkeypatch, tmp_path):
    """An unlisted `cfgdir` is refused, and NOTHING is written under it.

    The folder is a real `<cfgdir>/projects/<enc>` directory — exactly the shape
    `rename_session` accepts today — belonging to an account archeus never enumerated.
    """
    _only_fake_homes(monkeypatch, tmp_path)
    cfgdir, folder = _dir_with_project(tmp_path / 'unlisted')
    leaf = os.path.join(folder, SID + '.name')

    with pytest.raises(gui_api.BadRequest):
        gui._api_rename({}, _body(cfgdir))

    assert not os.path.exists(leaf), (
        'the route wrote %r containing %r for an account archeus does not know'
        % (leaf, open(leaf, encoding='utf-8').read()))


# ── red today only in that nothing proves it; must stay green after the guard ─

def test_the_same_call_for_a_home_archeus_does_know_still_works(monkeypatch, tmp_path):
    """The sanctioned rename: a home in `_homes()` still renames after the guard."""
    home, folder = _dir_with_project(tmp_path / 'home')
    monkeypatch.setattr(harnesses, '_homes', lambda: [('claude', home)])
    leaf = os.path.join(folder, SID + '.name')

    assert gui._api_rename({}, _body(home)) == {'ok': True}

    assert os.path.isfile(leaf)
    assert open(leaf, encoding='utf-8').read() == NAME


def test_an_empty_cfgdir_is_the_active_account_and_is_not_refused(monkeypatch, tmp_path):
    """`cfgdir: ''` means the active account (store.projects_root(None) → config_dir).

    The keeper that pins the fix to the sibling's TRUTHINESS test
    (`if body.get('cfgdir') and not _cfgdir_ok(...)`): an unconditional
    `_cfgdir_ok('')` is False and would 400 every ordinary rename in the app, while
    the active account is not in `_homes()` at all.
    """
    active, folder = _dir_with_project(tmp_path / 'active')
    _only_fake_homes(monkeypatch, tmp_path)        # 'active' is NOT one of the homes
    monkeypatch.setattr(store._c, 'config_dir', active)
    leaf = os.path.join(folder, SID + '.name')

    assert gui._api_rename({}, _body('')) == {'ok': True}

    assert os.path.isfile(leaf)
    assert open(leaf, encoding='utf-8').read() == NAME


# ── green both sides: the dispatcher already handled these, keep them intact ─

def test_a_malformed_encoded_name_is_still_the_old_valueerror(monkeypatch, tmp_path):
    """`enc` is still `store.project_folder`'s ValueError, not swallowed by the guard.

    A KNOWN cfgdir is used on purpose: `BadRequest` is itself a `ValueError`, so with
    an unlisted cfgdir this probe would pass for the wrong reason. The message, and
    the fact that it is not a `BadRequest`, pin it to store.py:77.
    """
    home, _folder = _dir_with_project(tmp_path / 'home')
    monkeypatch.setattr(harnesses, '_homes', lambda: [('claude', home)])

    with pytest.raises(ValueError) as ei:
        gui._api_rename({}, {**_body(home), 'enc': '../escape'})

    assert 'not a project folder name' in str(ei.value)
    assert not isinstance(ei.value, gui_api.BadRequest)


@pytest.mark.parametrize('known', [True, False])
def test_a_folder_that_does_not_exist_is_still_refused_as_before(monkeypatch, tmp_path, known):
    """`rename_session`'s False path keeps its wording, for a known and an empty cfgdir."""
    home = _root(tmp_path / 'home')
    monkeypatch.setattr(harnesses, '_homes', lambda: [('claude', home)])
    active = _root(tmp_path / 'active')
    monkeypatch.setattr(store._c, 'config_dir', active)

    cfgdir = home if known else ''
    missing = home if known else active
    assert not os.path.isdir(os.path.join(missing, 'projects', ENC))

    with pytest.raises(gui_api.BadRequest) as ei:
        gui._api_rename({}, _body(cfgdir))

    assert str(ei.value) == 'could not rename that session'
    assert not os.path.exists(os.path.join(missing, 'projects', ENC, SID + '.name'))
