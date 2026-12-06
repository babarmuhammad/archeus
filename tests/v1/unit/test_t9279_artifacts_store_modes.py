"""T-9279 (card T-3205): strict xfail pins for store.put() file and directory modes.

The defect: `archeus/infra/artifacts/store.py` put() creates the staging file with
`open(tmp, 'wb')` and the shard tree with `os.makedirs(..., exist_ok=True)`, so the
blob lands with the umask's defaults (0644 inside 0755). The fix (os.open 0600,
makedirs mode=0o700) is an OWNER decision: it breaks the pinned `_FakeOs` in
tests/v1/unit/test_gaps_infra_artifacts_store.py (no `open`/`makedirs(mode=)`), and
editing that fake is a pin change. POSIX-only: Windows reports only the read-only bit.
"""

import os

import pytest

from archeus.infra.artifacts import store

POSIX = os.name == 'posix'
DATA = b'checkpoint body\n'

posix_only = pytest.mark.skipif(not POSIX, reason='POSIX mode bits')


@posix_only
@pytest.mark.xfail(strict=True, reason='defect: put() publishes the blob with umask defaults (0644)')
def test_the_blob_is_not_readable_by_other_users(tmp_path):
    home = str(tmp_path / 'h')
    sha = store.put(DATA, home=home)
    assert os.stat(store.path_for(sha, home=home)).st_mode & 0o077 == 0


@posix_only
@pytest.mark.xfail(strict=True, reason='defect: the staging .tmp is created with umask defaults')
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
