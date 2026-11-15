"""T-2181 (P20): probes of archeus/infra/artifacts/store.py that the existing store suites
(test_gaps_infra_artifacts_store.py, test_gaps27_infra_discovery_paths_artifacts_a.py) do not reach.

Every sha the store sees comes from a DB row or from hashing bytes in process (checkpoint,
ingest, evidence, world worker, routes via the graph callback), never from raw user or agent
text, so the path-escape categories (`..`, drive letters, ADS colon, device names, trailing
dot or space) cannot reach the filesystem: `_SHA` fullmatch refuses them first. The probes
below only pin that fact for valid addresses and cover the publish path's untested branches.

- test_put_over_a_directory_at_the_address_never_claims_it_stored: store.py:35 xfail, put returns a sha get cannot read
- test_a_rename_lost_to_a_same_bytes_writer_still_succeeds: store.py:42-49 pin, replace-fallback branch when dest appears
- test_concurrent_writers_of_the_same_bytes_converge: store.py:31-50 pin, eight threads, one blob, no tmp debris
- test_a_stray_tmp_sibling_never_reads_as_the_blob: store.py:56-59 pin, get ignores a leftover .tmp
- test_a_home_with_spaces_and_non_ascii_round_trips: store.py:22,28,36 pin, real profile-style home names
- test_every_valid_address_is_a_plain_hex_leaf: store.py:25-28 pin, no colon, dot or space can reach a leaf name

Everything lives under tmp_path. No process, no socket, no real ARCHEUS_HOME.
"""

import hashlib
import os
import shutil
import threading

import pytest

from archeus.infra.artifacts import store

DATA = b'checkpoint body\nsecond line\n'
SHA_DATA = hashlib.sha256(DATA).hexdigest()


def _shard_dir(sha, home):
    return os.path.join(str(home), 'artifacts', sha[:2], sha[2:4])


class _RenameLostToAWriter:
    """A `store.os` seam: the first replace behaves as if a concurrent writer published the
    same bytes an instant earlier, then fails the way a Windows rename does when the
    destination is held open. Everything else delegates to the real os module."""

    def __init__(self):
        self._real = os

    def __getattr__(self, name):
        return getattr(self._real, name)

    def replace(self, src, dest):
        shutil.copyfile(src, dest)
        raise OSError('rename blocked: destination in use')


@pytest.mark.xfail(strict=True, reason=(
    'archeus/infra/artifacts/store.py:35 os.path.exists accepts a directory at the address, '
    'so put returns a sha for a blob that get (store.py:56) cannot read'))
def test_put_over_a_directory_at_the_address_never_claims_it_stored(tmp_path):
    home = str(tmp_path / 'h-dir')
    os.makedirs(store.path_for(SHA_DATA, home=home))
    try:
        sha = store.put(DATA, home=home)
    except OSError:
        return
    try:
        readable = store.get(sha, home=home) == DATA
    except OSError:
        readable = False
    assert readable, 'put returned %s but no blob is readable at that address' % sha


def test_a_rename_lost_to_a_same_bytes_writer_still_succeeds(tmp_path, monkeypatch):
    home = str(tmp_path / 'h-fallback')
    monkeypatch.setattr(store, 'os', _RenameLostToAWriter())
    assert store.put(DATA, home=home) == SHA_DATA
    assert os.listdir(_shard_dir(SHA_DATA, home)) == [SHA_DATA]
    assert store.get(SHA_DATA, home=home) == DATA


def test_concurrent_writers_of_the_same_bytes_converge(tmp_path):
    home = str(tmp_path / 'h-race')
    barrier = threading.Barrier(8)
    results, errors = [], []

    def writer():
        try:
            barrier.wait()
            results.append(store.put(DATA, home=home))
        except BaseException as e:  # reported below, never swallowed
            errors.append(e)

    threads = [threading.Thread(target=writer) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert results == [SHA_DATA] * 8
    assert os.listdir(_shard_dir(SHA_DATA, home)) == [SHA_DATA]
    assert store.get(SHA_DATA, home=home) == DATA


def test_a_stray_tmp_sibling_never_reads_as_the_blob(tmp_path):
    home = str(tmp_path / 'h-stray')
    store.put(DATA, home=home)
    dest = store.path_for(SHA_DATA, home=home)
    with open(dest + '.4242.7.tmp', 'wb') as f:
        f.write(b'half written')
    assert store.get(SHA_DATA, home=home) == DATA


def test_a_home_with_spaces_and_non_ascii_round_trips(tmp_path):
    home = str(tmp_path / 'profile ñ x' / 'Archeus Home')
    sha = store.put(DATA, home=home)
    assert sha == SHA_DATA
    assert store.get(sha, home=home) == DATA


@pytest.mark.parametrize('sha', ['0' * 64, 'f' * 64, '9' * 63 + 'a', SHA_DATA],
                         ids=['zeros', 'fs', 'nines', 'data'])
def test_every_valid_address_is_a_plain_hex_leaf(sha, tmp_path):
    got = store.path_for(sha, home=str(tmp_path))
    leaf = os.path.basename(got)
    assert leaf == sha
    assert not any(ch in leaf for ch in ':. ')
    assert os.path.dirname(got) == os.path.join(str(tmp_path), 'artifacts', sha[:2], sha[2:4])
