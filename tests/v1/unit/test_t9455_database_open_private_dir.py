"""PROPOSED-455-3: the folder `Database.open()` creates is private.

`Database.open` makes the directory that will hold `archeus.db` before connecting
(archeus/infra/db/__init__.py:42). With no `mode` that folder is `0777 & ~umask`
— **0755** under the ordinary `umask(0o022)` — so on a multi-user host any other
account can read the whole local world (missions, approvals, threads, token
hashes, the event log) out of `<ARCHEUS_HOME>/archeus.db` from the first run on,
and can traverse into the home to read whatever lands there later. Every other
private artifact this subsystem makes decides its own mode: the backup snapshot
and **its folder** (test_fyq321_db_guards.py, `test_backup_folder_and_file_are_private`)
and claude_sessions' call dirs are `0700`/`0600`; the database's own home was the
gap. The fix is the one keyword `mode=0o700` on that `os.makedirs` — no `chmod`
afterwards (it would widen the window and would overwrite a folder the user made).
The umask is pinned by the autouse fixture below so the probe is red for the right
reason and not because of the container it happens to run in.
"""

import os
import stat
import sys

import pytest

POSIX = pytest.mark.skipif(sys.platform == 'win32', reason='POSIX modes only')


@pytest.fixture(autouse=True)
def _umask_022():
    # the mode is 0700 & ~umask; pin the umask so this is red for the right reason
    saved = os.umask(0o022)
    yield
    os.umask(saved)


@pytest.fixture
def db(monkeypatch, tmp_path):
    from archeus.infra.db import Database
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    d = Database.open()
    yield d
    d.close()


def _mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


@POSIX
def test_the_home_a_first_run_creates_is_private(tmp_path, db):
    # The production shape: no path, so `connection.db_path()` decides, and the
    # home itself is created by `Database.open`. DEFECT probe: 0o755 today.
    assert _mode(tmp_path / 'archeus-home') == 0o700


@POSIX
def test_an_explicitly_named_database_folder_is_private(tmp_path, monkeypatch):
    from archeus.infra.db import Database
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    d = Database.open(path=str(tmp_path / 'fresh' / 'archeus.db'))
    try:
        # ONE missing level on purpose: `os.makedirs` applies `mode` to the leaf it
        # creates and not to intermediates, so probing a deeper chain would test
        # nothing. Do not "fix" this probe by adding a level.
        assert _mode(tmp_path / 'fresh') == 0o700
    finally:
        d.close()


@POSIX
def test_a_folder_the_user_already_made_keeps_its_own_mode(tmp_path, monkeypatch):
    from archeus.infra.db import Database
    (tmp_path / 'ours').mkdir(mode=0o755)
    if _mode(tmp_path / 'ours') != (0o755 & ~0o022):
        pytest.skip('platform refused the requested bits')
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    d = Database.open(path=str(tmp_path / 'ours' / 'archeus.db'))
    try:
        # `exist_ok=True` means an existing folder is used as it is; `mode` is only
        # what mkdir asks for a folder it creates itself. This is why the fix is a
        # makedirs(mode=...) and never a follow-up chmod.
        assert _mode(tmp_path / 'ours') == 0o755
    finally:
        d.close()


@POSIX
def test_reopening_an_existing_home_raises_nothing(tmp_path, monkeypatch):
    from archeus.infra.db import Database
    home = tmp_path / 'archeus-home'
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    # The home already exists and is already private: GREEN control, so the probe is
    # about reopening it, not about who created it.
    home.mkdir(mode=0o700)
    if _mode(home) != (0o700 & ~0o022):
        pytest.skip('platform refused the requested bits')
    d = Database.open()
    d.close()
    d2 = Database.open()        # the `exist_ok=True` behaviour survives the new keyword
    d2.close()
    assert _mode(home) == 0o700


@POSIX
def test_open_creates_no_sibling_the_fix_did_not_ask_for(tmp_path, monkeypatch):
    from archeus.infra.db import Database
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    d = Database.open(path=str(tmp_path / 'fresh' / 'archeus.db'))
    try:
        names = os.listdir(tmp_path / 'fresh')
        # `backup.backups_dir` at :43 only NAMES the backups folder (backup.py is a
        # plain join); nobody created or chmod'd a sibling next to the database.
        assert names
        assert all(n.startswith('archeus.db') for n in names), names
    finally:
        d.close()
