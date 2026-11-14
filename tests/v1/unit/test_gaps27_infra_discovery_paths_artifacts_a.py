"""T-1903 (P20): edge probes for archeus/infra/discovery.py, paths.py and artifacts/store.py
that the existing gaps tests do not reach.

Passing probes pin edge behaviour the existing suites leave open: a BOM, a truncated
record, NaN and float fields in core.json, a whitespace LOCALAPPDATA, and the store's
handling of a text input, a zero-byte or directory-shaped blob at an address.

Strict xfails are source defects: a port no Core could listen on is accepted
(discovery.py:127-128), a failed token write leaves a partial token readable
(discovery.py:223-230), a relative LOCALAPPDATA is bound to the working directory
(paths.py:71-72), and a linked mission directory is returned as a worktree (paths.py:133).

Everything lives under tmp_path or a monkeypatched environment: no real home, no
process, no socket. The symlink probe skips where a directory link needs privilege.
"""

import hashlib
import json
import os

import pytest

from archeus.core.domain import ids
from archeus.infra import discovery, paths
from archeus.infra.artifacts import store

DATA = b'checkpoint body\nsecond line\n'
SHA = hashlib.sha256(DATA).hexdigest()


def _write_core_json(data):
    discovery.ensure_run_dir()
    with open(discovery.core_json_path(), 'wb') as f:
        f.write(data)


@pytest.mark.parametrize('data', [
    b'\xef\xbb\xbf{"pid": 4242, "create_time": 1, "port": 8123}',
    b'{"pid": 4242, "create_time": 1, "port": 81',
    b'{"pid": 4242, "create_time": 1, "port": NaN}',
    b'{"pid": NaN, "create_time": 1, "port": 8123}',
    b'{"pid": 4242.0, "create_time": 1, "port": 8123}',
    b'{"pid": 4242, "create_time": 1, "port": Infinity}',
], ids=['bom', 'truncated', 'port-nan', 'pid-nan', 'pid-float', 'port-infinity'])
def test_read_core_json_fails_closed_on_unparseable_or_non_integer_fields(archeus_home, data):
    _write_core_json(data)
    assert discovery.read_core_json() is None


@pytest.mark.xfail(strict=True, reason=(
    "archeus/infra/discovery.py:127-128 read_core_json accepts any int port, so a port "
    "outside 1-65535 is returned as a record and discover() calls that Core running"))
@pytest.mark.parametrize('port', [0, -1, 65536, 70000], ids=['zero', 'negative', 'max-plus-one', 'large'])
def test_read_core_json_refuses_a_port_no_core_could_listen_on(archeus_home, port):
    _write_core_json(json.dumps({'pid': 4242, 'create_time': 1, 'port': port}).encode())
    assert discovery.read_core_json() is None


class _HalfWriteFile:
    def __init__(self, f):
        self._f = f

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._f.close()
        return False

    def write(self, text):
        self._f.write(text[:len(text) // 2])
        self._f.flush()
        raise OSError('disk full')


class _OsWithHalfWrite:
    def __init__(self):
        self._real = os

    def __getattr__(self, name):
        return getattr(self._real, name)

    def fdopen(self, fd, *args, **kwargs):
        return _HalfWriteFile(os.fdopen(fd, *args, **kwargs))


@pytest.mark.xfail(strict=True, reason=(
    "archeus/infra/discovery.py:223-230 write_local_token removes the token and then writes it "
    "in place; a write that fails midway leaves a partial token that read_local_token "
    "(:211-216) returns as the valid token"))
def test_a_failed_token_write_never_leaves_a_partial_token_readable(archeus_home, monkeypatch):
    discovery.write_local_token('tok-old-value')
    monkeypatch.setattr(discovery, 'os', _OsWithHalfWrite())
    with pytest.raises(OSError):
        discovery.write_local_token('tok-new-value-long')
    monkeypatch.setattr(discovery, 'os', os)
    assert discovery.read_local_token() in (None, 'tok-old-value')


def test_a_whitespace_localappdata_is_absent_and_takes_the_windows_default(tmp_path):
    home = str(tmp_path / 'profile')
    got = paths.archeus_home({'LOCALAPPDATA': '   ', 'USERPROFILE': home}, 'win32')
    assert got == os.path.abspath(os.path.join(home, 'AppData', 'Local', 'Archeus'))


@pytest.mark.xfail(strict=True, reason=(
    "archeus/infra/paths.py:71-72 a relative LOCALAPPDATA is joined and then bound to the "
    "working directory by abspath (:79), where a relative ARCHEUS_HOME is refused (:65-69)"))
def test_a_relative_localappdata_is_refused_like_a_relative_archeus_home():
    with pytest.raises(ValueError):
        paths.archeus_home({'LOCALAPPDATA': 'relative-local', 'USERPROFILE': 'C:\\Users\\x'}, 'win32')


@pytest.mark.xfail(strict=True, reason=(
    "archeus/infra/paths.py:133 _worktree returns the mission-ULID layout without the "
    "_plain_dir check that guards the earlier layout at :129, so a link planted at "
    "worktrees/<ULID> is returned as the mission worktree"))
def test_a_linked_mission_directory_is_not_returned_as_a_worktree(archeus_home, tmp_path):
    prj, msn = ids.new_id('project'), ids.new_id('mission')
    outside = tmp_path / 'outside'
    outside.mkdir()
    parent = archeus_home / 'worktrees'
    parent.mkdir(parents=True)
    try:
        os.symlink(str(outside), str(parent / msn[len('msn_'):]), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('this platform cannot create a directory link without privilege')
    try:
        got = paths.mission_worktree_path(prj, msn)
    except OSError:
        return
    assert not os.path.realpath(got).startswith(os.path.realpath(str(outside)))


def test_put_stores_a_bytearray_or_memoryview_as_the_same_blob(tmp_path):
    home = str(tmp_path / 'h')
    assert store.put(bytearray(DATA), home=home) == SHA
    assert store.put(memoryview(DATA), home=home) == SHA
    assert store.get(SHA, home=home) == DATA


def test_put_refuses_text_before_any_directory_is_created(tmp_path):
    with pytest.raises(TypeError):
        store.put('checkpoint body', home=str(tmp_path))
    assert not (tmp_path / 'artifacts').exists()


def test_a_zero_byte_file_at_an_address_is_reported_corrupt_never_returned_empty(tmp_path):
    home = str(tmp_path / 'h')
    sha = store.put(DATA, home=home)
    with open(store.path_for(sha, home=home), 'wb'):
        pass
    with pytest.raises(ValueError, match='corrupt'):
        store.get(sha, home=home)


def test_a_directory_at_an_address_is_an_os_error_never_empty_bytes(tmp_path):
    home = str(tmp_path / 'h')
    os.makedirs(store.path_for(SHA, home=home))
    with pytest.raises(OSError):
        store.get(SHA, home=home)
