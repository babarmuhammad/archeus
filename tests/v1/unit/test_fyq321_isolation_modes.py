"""fyq321 (triage r53 T-9012.5): the isolation state folder is created private (0700).

Its records hold who runs where, and the umask used to decide who could read them. The
folders made in `Isolation.release` and its siblings now get mode 0700, as fresh_call_dir
already does. POSIX only: Windows modes are ACLs, checked elsewhere.
"""

import os
import sys

import pytest

from archeus.node import isolation as iso

POSIX = pytest.mark.skipif(sys.platform == 'win32', reason='POSIX modes only')


@POSIX
def test_release_creates_the_isolation_folder_private(tmp_path, monkeypatch):
    run = tmp_path / 'run'
    folder = run / 'isolation'
    monkeypatch.setattr(iso, 'isolation_dir', lambda: str(folder))
    monkeypatch.setattr(iso, 'quarantine_log', lambda: str(folder / 'quarantine.log'))
    iso.Isolation.release(iso.Isolation.__new__(iso.Isolation), 'exe_test')
    assert os.stat(folder).st_mode & 0o077 == 0
