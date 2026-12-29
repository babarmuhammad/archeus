"""T-3073 probes for claude_sessions/memory.py:_write_lock_file.

The scan-lock publisher hand-rolls its swap instead of calling the shared
writer: tempfile.mkstemp -> json.dump -> os.link(tmp, p) (exclusive) or
os.replace(tmp, p), with no flush/fsync on the temp fd and none on the
O_EXCL fallback's fd2. os.link/os.replace publish the NAME atomically while
the CONTENT may still sit in the OS cache, so after a machine loss the lock
can reappear as a 0-byte (or torn) file: _read_scan_lock fails to parse it,
_claim_in_progress answers False because too much time has passed, and the
lock is removed while its holder still believes it owns it — the exact
interleaving the function's own docstring rules out.

Each probe fails for the stated reason until its guard lands. Paths under
tmp_path only, synthetic lock payload, _pid_alive faked, no subprocess, no
thread, no sleep, no network.
"""

import errno
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

import pytest                                      # noqa: E402

from claude_sessions import memory                 # noqa: E402


def _payload():
    return {'pid': 1, 'updated': 0.0, 'progress': ''}


def _spy_fsyncs(monkeypatch):
    """Record what each os.fsync of the module is being told to keep."""
    seen = []
    real_fsync = os.fsync

    def spy(fd):
        os.lseek(fd, 0, os.SEEK_SET)
        seen.append(os.read(fd, 65536))            # what the device is being told to keep
        return real_fsync(fd)

    monkeypatch.setattr(memory.os, 'fsync', spy)
    return seen


def _read_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


# probes 1-3: the missing fsync. All three fail today: seen == [].

def test_the_temp_file_holds_the_whole_json_before_it_is_linked(monkeypatch, tmp_path):
    p = str(tmp_path / 'scan.lock')
    seen = _spy_fsyncs(monkeypatch)
    memory._write_lock_file(p, _payload(), exclusive=True)
    assert len(seen) == 1, 'the linked temp was never fsynced: os.link can publish a 0-byte lock'
    assert json.loads(seen[0])['pid'] == 1, 'fsynced before the flush: the device was told to keep partial bytes'
    assert _read_json(p)['pid'] == 1


def test_the_swap_fscores_before_the_rename(monkeypatch, tmp_path):
    p = str(tmp_path / 'scan.lock')
    seen = _spy_fsyncs(monkeypatch)
    memory._write_lock_file(p, _payload(), exclusive=False)
    assert len(seen) == 1, 'the renamed temp was never fsynced: os.replace can publish a 0-byte lock'
    assert json.loads(seen[0])['pid'] == 1, 'fsynced before the flush: the device was told to keep partial bytes'
    assert _read_json(p)['pid'] == 1


def test_the_no_hardlink_claim_is_durable_before_it_is_closed(monkeypatch, tmp_path):
    p = str(tmp_path / 'scan.lock')

    def no_hardlinks(*a, **k):
        raise OSError(errno.EPERM, 'no hardlinks on this filesystem')

    monkeypatch.setattr(memory.os, 'link', no_hardlinks)
    events = []
    real_fsync, real_close = os.fsync, os.close

    def spy(fd):
        # fd2 is O_WRONLY, so read the bytes back from the path they belong to
        events.append(('fsync', fd, open(p, 'rb').read()))
        return real_fsync(fd)

    def close_spy(fd):
        events.append(('close', fd, None))
        return real_close(fd)

    monkeypatch.setattr(memory.os, 'fsync', spy)
    monkeypatch.setattr(memory.os, 'close', close_spy)
    memory._write_lock_file(p, _payload(), exclusive=True)
    assert len(events) == 2, 'the O_EXCL claim is closed with no fsync: the JSON may never reach the share'
    (how_fd, fd, buf) = events[0]
    assert (how_fd, fd, json.loads(buf)['pid']) == ('fsync', fd, 1)
    assert events[1] == ('close', fd, None), 'a different fd was closed: the claim itself was not fsynced'
    assert _read_json(p)['pid'] == 1


# probe 4: the swallow is part of the fix — a hook that dies on FlushFileBuffers
# would refuse the lock and let the other worker run, which is the bug here.

def test_a_share_that_refuses_fsync_still_takes_the_lock(monkeypatch, tmp_path):
    def refusing_fsync(fd):
        raise OSError(22, 'synthetic')

    monkeypatch.setattr(memory.os, 'fsync', refusing_fsync)
    p1 = str(tmp_path / 'lock-linked.lock')
    memory._write_lock_file(p1, _payload(), exclusive=True)
    assert _read_json(p1)['pid'] == 1
    p2 = str(tmp_path / 'lock-replaced.lock')
    memory._write_lock_file(p2, _payload(), exclusive=False)
    assert _read_json(p2)['pid'] == 1
    with pytest.raises(FileExistsError):
        memory._write_lock_file(p1, _payload(), exclusive=True)      # os.link still re-raises

    def no_hardlinks(*a, **k):
        raise OSError(errno.EPERM, 'no hardlinks on this filesystem')

    monkeypatch.setattr(memory.os, 'link', no_hardlinks)
    p3 = str(tmp_path / 'lock-oexcl.lock')
    memory._write_lock_file(p3, _payload(), exclusive=True)
    assert _read_json(p3)['pid'] == 1


# probe 5: the guard sits where every writer passes, not beside one of them.

def test_every_lock_writer_goes_through_the_one_guard(monkeypatch, tmp_path):
    proj_path = tmp_path / 'proj'
    proj_path.mkdir()
    proj = str(proj_path)
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: False)     # stale holder, as gaps15 does
    monkeypatch.setattr(memory, '_scan_lock_roots', set())
    monkeypatch.setattr(memory, '_scan_lock_root', None)
    monkeypatch.setattr(memory, '_scan_lock_owner', {})
    seen = _spy_fsyncs(monkeypatch)

    assert memory.acquire_scan_lock(proj) is True
    assert len(seen) == 1, 'acquire_scan_lock produced %d fsyncs, expected exactly one' % len(seen)
    data = json.loads(seen[0])
    assert data['pid'] == os.getpid() and data['progress'] == ''

    memory._report_progress('2/5', proj)
    assert len(seen) == 2, '_report_progress took %d fsyncs, expected exactly one' % (len(seen) - 1)
    data = json.loads(seen[1])
    assert data['progress'] == '2/5' and data['pid'] == os.getpid()
    memory.clear_scan_lock(proj)
