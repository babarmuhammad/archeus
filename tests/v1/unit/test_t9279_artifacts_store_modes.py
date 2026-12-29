"""T-9279 (card T-3205): POSIX file and directory modes of store.put().

put() creates the staging file 0600, so the published blob is private too. The shard
directories still take the umask's defaults (0755): that xfail stays until
`os.makedirs(mode=0o700)` is decided. POSIX-only: Windows reports only the read-only bit.
"""

import os

import pytest

from archeus.infra.artifacts import store

POSIX = os.name == 'posix'
DATA = b'checkpoint body\n'

posix_only = pytest.mark.skipif(not POSIX, reason='POSIX mode bits')


@posix_only
def test_the_blob_is_not_readable_by_other_users(tmp_path):
    home = str(tmp_path / 'h')
    sha = store.put(DATA, home=home)
    assert os.stat(store.path_for(sha, home=home)).st_mode & 0o077 == 0


@posix_only
def test_the_staging_file_is_private_while_the_bytes_land(tmp_path, monkeypatch):
    home = str(tmp_path / 'h')
    real_replace = os.replace
    seen = []

    def spy(src, dst):
        if str(src).startswith(home) and str(src).endswith('.tmp'):
            seen.append(os.stat(src).st_mode & 0o077)
        return real_replace(src, dst)

    monkeypatch.setattr(os, 'replace', spy)
    store.put(DATA, home=home)
    assert seen == [0]


@posix_only
@pytest.mark.xfail(strict=True, reason='defect: the leaf shard directory is created with umask defaults')
def test_the_shard_directory_is_not_reachable_by_other_users(tmp_path):
    home = str(tmp_path / 'h')
    sha = store.put(DATA, home=home)
    shard = os.path.dirname(store.path_for(sha, home=home))
    assert os.stat(shard).st_mode & 0o077 == 0
