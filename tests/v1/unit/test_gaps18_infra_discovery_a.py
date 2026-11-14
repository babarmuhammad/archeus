"""T-1588: branch gaps of archeus/infra/discovery.py lines 32-139 (core.lock acquire,
probe and core.json writer and reader).

Candidate branches, highest risk first (file: archeus/infra/discovery.py):
 1. :91-94    acquire maps ANY OSError from _try_lock to LockHeld, not only contention
 2. :98-107   lock_is_held: missing lock file, free lock taken and released, held lock
 3. :81-86    acquire with retry_s=0 refuses on the first failure and never sleeps
 4. :68-78    CoreLock.release closes the fd even when the Windows unlock raises
 5. :110-117  write_core_json retries a False write, then refuses at the deadline
 6. :120-130  read_core_json shape refusals; a JSON bool pid passes isinstance(int)
 7. :121-125  read_core_json returns None on OSError, ValueError and RecursionError
 8. :133-137  remove_core_json ignores a missing file only
 9. :36-51    lock_path, core_json_path, local_token_path live under run_dir()
10. :54-61    _try_lock: fcntl.flock LOCK_EX|LOCK_NB, or msvcrt.locking at offset 0

Every OS seam is faked: _try_lock, WINDOWS, time (through a stand-in module on
the discovery namespace), config.write_json_atomic and the fcntl / msvcrt modules
in sys.modules. The only files touched live under the archeus_home fixture's
tmp_path, so the file runs the same on Windows, Linux and macOS.
"""

import errno
import json
import os
import sys
from types import SimpleNamespace

import pytest

from archeus.infra import discovery
from claude_sessions import config


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(discovery, 'time', fake)
    return fake


@pytest.fixture
def posix(monkeypatch):
    monkeypatch.setattr(discovery, 'WINDOWS', False)


def _lock_file():
    discovery.ensure_run_dir()
    with open(discovery.lock_path(), 'wb'):
        pass


def _held_lock(monkeypatch, held):
    """`_try_lock` that refuses while held['on'] is set and otherwise does nothing."""
    calls = []

    def fake(fd):
        calls.append(fd)
        if held['on']:
            raise OSError(errno.EAGAIN, 'mock: held')
    monkeypatch.setattr(discovery, '_try_lock', fake)
    return calls


@pytest.mark.xfail(
    strict=True,
    reason='PREMISE: archeus/infra/discovery.py:91-94 acquire maps any OSError from _try_lock '
           'to LockHeld after retry_s, so EBADF is reported as a held lock; owner to decide')
def test_acquire_non_contention_error_is_not_reported_as_held(archeus_home, monkeypatch, clock,
                                                               posix):
    """A bad descriptor is not a second holder. The premise is that acquire surfaces it as
    the OSError it is; the source retries it and reports LockHeld."""
    def bad_fd(fd):
        raise OSError(errno.EBADF, 'mock: bad file descriptor')
    monkeypatch.setattr(discovery, '_try_lock', bad_fd)
    with pytest.raises(OSError) as excinfo:
        discovery.acquire(retry_s=0)
    assert excinfo.value.errno == errno.EBADF


def test_lock_is_held_three_states(archeus_home, monkeypatch, clock, posix):
    """No lock file: False, and none is created. A free lock: False, and it is taken and
    released at once so a second acquire succeeds. A held lock: True."""
    assert discovery.lock_is_held() is False
    assert not os.path.exists(discovery.lock_path())

    _lock_file()
    held = {'on': False}
    _held_lock(monkeypatch, held)
    assert discovery.lock_is_held() is False
    discovery.acquire(retry_s=0).release()

    held['on'] = True
    assert discovery.lock_is_held() is True


def test_acquire_zero_retry_never_sleeps(archeus_home, monkeypatch, clock, posix):
    """retry_s=0: the first refusal is final, so no pause is taken before LockHeld."""
    held = {'on': True}
    calls = _held_lock(monkeypatch, held)
    with pytest.raises(discovery.LockHeld):
        discovery.acquire(retry_s=0)
    assert len(calls) == 1
    assert clock.sleeps == []


def test_release_closes_fd_when_unlock_raises(archeus_home, monkeypatch, clock):
    """On Windows the unlock may fail; the descriptor is closed anyway and the error reaches
    the caller."""
    class Msvcrt:
        LK_NBLCK = 2
        LK_UNLCK = 0

        @staticmethod
        def locking(fd, mode, n):
            if mode == Msvcrt.LK_UNLCK:
                raise OSError(errno.EACCES, 'mock: unlock refused')

    monkeypatch.setitem(sys.modules, 'msvcrt', Msvcrt)
    monkeypatch.setattr(discovery, 'WINDOWS', True)
    _lock_file()
    fd = os.open(discovery.lock_path(), os.O_RDWR)
    lock = discovery.CoreLock(fd)
    with pytest.raises(OSError, match='unlock refused'):
        lock.release()
    with pytest.raises(OSError):
        os.fstat(fd)
    lock.release()


def test_write_core_json_retries_then_refuses(archeus_home, monkeypatch, clock):
    """A write that never lands is retried every 0.05 s until the deadline, then refused with
    the exact message. Three attempts, two sleeps."""
    writes = []

    def never(path, info, indent=None):
        writes.append(path)
        return False
    monkeypatch.setattr(config, 'write_json_atomic', never)
    with pytest.raises(OSError) as excinfo:
        discovery.write_core_json({'pid': 1}, retry_s=0.1)
    assert str(excinfo.value) == 'could not write %s' % discovery.core_json_path()
    assert len(writes) == 3
    assert clock.sleeps == [0.05, 0.05]


@pytest.mark.parametrize('payload', [
    b'[]',
    b'{"port": 1, "create_time": 1.0}',
    b'{"pid": 1, "create_time": 1.0}',
    b'{"pid": "1", "port": 1, "create_time": 1.0}',
    b'{"pid": 1, "port": 1}',
], ids=['not-a-dict', 'no-pid', 'no-port', 'str-pid', 'no-create-time'])
def test_read_core_json_refuses_a_malformed_shape(archeus_home, payload):
    discovery.ensure_run_dir()
    with open(discovery.core_json_path(), 'wb') as f:
        f.write(payload)
    assert discovery.read_core_json() is None


def test_read_core_json_shape_and_bool_pid(archeus_home):
    """A JSON bool passes isinstance(..., int). Recorded as current behaviour, not as a defect:
    whether a bool pid should be refused is for the owner."""
    discovery.ensure_run_dir()
    with open(discovery.core_json_path(), 'wb') as f:
        f.write(b'{"pid": true, "port": 1, "create_time": null}')
    info = discovery.read_core_json()
    assert info is not None and info['pid'] is True


def test_read_core_json_recursion_is_none(archeus_home):
    discovery.ensure_run_dir()
    with open(discovery.core_json_path(), 'w', encoding='utf-8') as f:
        f.write('[' * 100000 + ']' * 100000)
    assert discovery.read_core_json() is None


def test_read_core_json_oserror_and_valueerror_are_none(archeus_home):
    assert discovery.read_core_json() is None
    discovery.ensure_run_dir()
    with open(discovery.core_json_path(), 'wb') as f:
        f.write(b'{not json')
    assert discovery.read_core_json() is None


def test_remove_core_json_missing_is_quiet_and_locked_file_raises(archeus_home, monkeypatch):
    discovery.remove_core_json()
    discovery.ensure_run_dir()
    with open(discovery.core_json_path(), 'wb') as f:
        f.write(json.dumps({'pid': 1}).encode())

    def refused(path):
        raise PermissionError(errno.EACCES, 'mock: the file is locked', path)
    monkeypatch.setattr(os, 'remove', refused)
    with pytest.raises(PermissionError):
        discovery.remove_core_json()


def test_run_dir_files_live_under_run_dir(archeus_home):
    run = discovery.ensure_run_dir()
    assert run == discovery.paths.run_dir() == os.path.join(str(archeus_home), 'run')
    assert discovery.ensure_run_dir() == run
    assert os.path.dirname(discovery.lock_path()) == run
    assert os.path.dirname(discovery.core_json_path()) == run
    assert os.path.dirname(discovery.local_token_path()) == run
    assert os.path.basename(discovery.lock_path()) == 'core.lock'
    assert os.path.basename(discovery.core_json_path()) == 'core.json'
    assert os.path.basename(discovery.local_token_path()) == 'local-token'


def test_try_lock_uses_the_platform_call(monkeypatch, tmp_path):
    flock_calls = []
    fake_fcntl = SimpleNamespace(LOCK_EX=2, LOCK_NB=4,
                                 flock=lambda fd, op: flock_calls.append((fd, op)))
    monkeypatch.setitem(sys.modules, 'fcntl', fake_fcntl)
    monkeypatch.setattr(discovery, 'WINDOWS', False)
    discovery._try_lock(7)
    assert flock_calls == [(7, 2 | 4)]

    locking_calls, seeks = [], []
    fake_msvcrt = SimpleNamespace(LK_NBLCK=2, LK_UNLCK=0,
                                  locking=lambda fd, mode, n: locking_calls.append((fd, mode, n)))
    monkeypatch.setitem(sys.modules, 'msvcrt', fake_msvcrt)
    monkeypatch.setattr(discovery, 'WINDOWS', True)
    real_lseek = os.lseek

    def spy_lseek(fd, pos, how):
        seeks.append((pos, how))
        return real_lseek(fd, pos, how)
    monkeypatch.setattr(os, 'lseek', spy_lseek)
    path = tmp_path / 'lockprobe'
    path.write_bytes(b'')
    fd = os.open(str(path), os.O_RDWR)
    try:
        discovery._try_lock(fd)
    finally:
        os.close(fd)
    assert seeks == [(0, os.SEEK_SET)]
    assert locking_calls == [(fd, fake_msvcrt.LK_NBLCK, 1)]
