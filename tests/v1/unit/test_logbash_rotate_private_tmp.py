"""T-3193 · `logbash_hook._rotate` is the one publisher in the write_json_atomic
family that hand-rolls its swap, and it built the temp name from the log path
alone (`tmp = path + '.tmp'`, :125 here). Every process rotating the same log
therefore names the same file: the same script is bound three times
(hooks.py:245/:354/:368) and Archeus runs executions side by side
in one checkout, so two hooks that both see a log past `_MAX_BYTES` race on one
temp. The second `open(tmp, 'wb')` truncates the first writer's tail mid-flight,
`os.replace` protects nothing because both writers rename the *same* file, the
loser's FileNotFoundError is swallowed by the outer `except Exception: pass`, and
a rotation that dies at the rename leaves `<path>.tmp` beside the log. That log
is the evidence `health.frequent_bash_commands` reads before the deny-rule
generator is handed a proposal, so a torn log is a wrong answer fed to a security
decision. The repository already states the correct shape one file away
(config.py:908, pid + thread id + `secrets.token_hex(4)`).

Seams: `_rotate` driven in process (the subprocess form is
tests/test_persisted_scrub.py's business), the log under `tmp_path`, `os.replace`
replaced by a spy or a raiser, and the full-disk case injected through the
module-global `open` the way tests/v1/unit/test_gaps27_cs_small_hooks_b.py:164-185
does — which is why the write must stay on `open`.

Everything faked except the log file: synthetic command lines only (`a0000000`,
`cmd 0`, …), never a real shell command, nothing executed, no subprocess, no
thread (the thread id is only a name component), no sleep, no network, no real
`store.workdir`, no lowered size policy.
"""

import os
import re
import threading

from claude_sessions import logbash_hook

_LINES = 9000         # 81_000 bytes: past _MAX_BYTES without touching the policy


def _bytes_of(tag, n):
    """Whole lines of one fixed width (tag + 7 digits + newline), so the tail a
    rotation must publish can be stated here independently of the seek."""
    return b''.join(('%s%07d\n' % (tag, i)).encode('ascii') for i in range(n))


def _oversize(tag, n=_LINES):
    data = _bytes_of(tag, n)
    assert len(data) > logbash_hook._MAX_BYTES, 'fixture log is not over the limit'
    assert b'\n' in data[-logbash_hook._KEEP_BYTES:]
    return data


def _published(data):
    """The contract: the last _KEEP_BYTES bytes, minus the partial line the seek
    lands inside."""
    tail = data[-logbash_hook._KEEP_BYTES:]
    return tail[tail.index(b'\n') + 1:]


def _spied_replace(seen):
    """A spy that records each src and its bytes and does NOT replace, so the
    temps stay exactly as each writer left them. The bytes are read here, at
    publish time, because a correct `_rotate` unlinks its own temp afterwards —
    reading them later would read a name the fix has already removed."""
    def spy(src, dst):
        with open(src, 'rb') as f:
            seen.append((src, f.read()))
    return spy


_NAME = r'\.\d+\.\d+\.[0-9a-f]{8}\.tmp\Z'


def test_two_rotations_do_not_share_one_temp_file(tmp_path, monkeypatch):
    """The damage, shown without threads: two rotations of the same path, one
    after the other. One shared name means one shared file, and the second
    writer's `open(tmp, 'wb')` erases the first writer's tail."""
    path = tmp_path / 'bash-log.txt'
    seen = []
    monkeypatch.setattr(os, 'replace', _spied_replace(seen))

    first = _oversize('a')
    path.write_bytes(first)
    assert logbash_hook._rotate(str(path)) is None
    second = _oversize('b')
    path.write_bytes(second)                        # same path, different content
    assert logbash_hook._rotate(str(path)) is None

    assert len(seen) == 2, 'both rotations must have reached the publish step'
    (name1, tail1), (name2, tail2) = seen
    # the damage itself, without threads: one shared name is one shared file, and
    # a temp that outlives its writer must still be that writer's own tail
    for name, tail in seen:
        if os.path.exists(name):
            with open(name, 'rb') as f:
                assert f.read() == tail, '%s was overwritten by another writer' % name
    assert name1 != name2, ('both writers named the same temp: the second open '
                            'truncated the first tail before either was published')
    assert os.path.dirname(name1) == str(tmp_path), 'temp must sit beside the log'
    assert os.path.dirname(name2) == str(tmp_path), 'temp must sit beside the log'
    assert tail1 == _published(first), 'the first rotation published the wrong bytes'
    assert tail2 == _published(second), 'the second rotation published the wrong bytes'
    for name in (name1, name2):                     # pid + thread id + per-call entropy
        assert re.match(re.escape(path.name) + _NAME, os.path.basename(name)), name
    assert str(os.getpid()) in name1, 'the temp name must carry the writer pid'
    assert str(threading.get_ident()) in name1, 'the temp name must carry the thread'


def test_the_temp_name_does_not_come_from_the_path_alone(tmp_path, monkeypatch):
    """The pid is not enough either: the comment on config.py's own temp name
    records two threads of ONE process sharing `<path>.<pid>.tmp`. Pin the pid
    and the thread (only the main thread exists here) and names must still differ."""
    path = tmp_path / 'bash-log.txt'
    seen = []
    monkeypatch.setattr(os, 'getpid', lambda: 424242)
    monkeypatch.setattr(os, 'replace', _spied_replace(seen))

    first = _oversize('a')
    path.write_bytes(first)
    assert logbash_hook._rotate(str(path)) is None
    second = _oversize('b')
    path.write_bytes(second)
    assert logbash_hook._rotate(str(path)) is None

    assert len(seen) == 2
    assert seen[0][0] != seen[1][0], 'same pid, same thread, same name: still shared'
    assert seen[0][0] != str(path) + '.tmp'
    assert seen[1][0] != str(path) + '.tmp'
    assert seen[0][1] == _published(first)
    assert seen[1][1] == _published(second)


def test_a_rotation_that_fails_at_the_rename_leaves_no_temp(tmp_path, monkeypatch):
    """The hook contract is `None` and no exception; the log contract is "still
    the whole log"; and a failed rotation must not leave a `.tmp` for the next
    one to trip over, nor for a roamed project directory to accumulate."""
    path = tmp_path / 'bash-log.txt'
    data = _oversize('c')
    path.write_bytes(data)

    def boom(src, dst):
        raise OSError(16, 'synthetic')

    monkeypatch.setattr(os, 'replace', boom)
    assert logbash_hook._rotate(str(path)) is None, 'a hook never raises'
    assert path.read_bytes() == data, 'a failed rotation must not touch the log'
    assert os.listdir(str(tmp_path)) == [path.name], 'a temp survived the failed rename'


def test_a_full_disk_write_keeps_the_log_and_leaves_no_temp(tmp_path, monkeypatch):
    """The seam tests/v1/unit/test_gaps27_cs_small_hooks_b.py:164-185 uses to
    inject ENOSPC is the module-global `open`, so `_rotate` must keep writing
    through it — an `os.open`/`tempfile.mkstemp` rewrite would silently
    un-patch that fault. Green today only because today the temp is never
    created; it must stay green, which is what pins the cleanup."""
    path = tmp_path / 'bash-log.txt'
    data = _oversize('d')
    path.write_bytes(data)
    real_open = open

    def fake_open(file, mode='r', *args, **kwargs):
        if 'w' in mode and str(file).endswith('.tmp'):
            raise OSError(28, 'synthetic')
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(logbash_hook, 'open', fake_open, raising=False)
    assert logbash_hook._rotate(str(path)) is None, 'a hook never raises'
    assert path.read_bytes() == data, 'a lost trim must keep the existing log'
    assert os.listdir(str(tmp_path)) == [path.name], 'no temp may remain'


def test_the_rotation_still_keeps_the_newest_end(tmp_path):
    """Restates tests/test_perf_safety.py:122-133 so the fix cannot be graded
    down from the behaviour already pinned there."""
    path = tmp_path / 'bash-log.txt'
    path.write_text('\n'.join('cmd %d' % i for i in range(30000)) + '\n', encoding='utf-8')
    assert path.stat().st_size > logbash_hook._MAX_BYTES
    assert logbash_hook._rotate(str(path)) is None
    assert path.stat().st_size <= logbash_hook._MAX_BYTES
    lines = path.read_text(encoding='utf-8').splitlines()
    assert lines[-1] == 'cmd 29999', 'rotation kept the wrong end'
    assert lines[0].startswith('cmd '), 'a half-line survived the seek'
    assert os.listdir(str(tmp_path)) == [path.name]


def test_a_log_under_the_limit_is_left_alone(tmp_path):
    """The common append does no extra I/O: no read, no temp, no rename, no
    change on disk."""
    path = tmp_path / 'bash-log.txt'
    data = _bytes_of('e', 200)
    assert len(data) <= logbash_hook._MAX_BYTES
    path.write_bytes(data)
    before = sorted(os.listdir(str(tmp_path)))
    assert before == [path.name]
    assert logbash_hook._rotate(str(path)) is None
    assert path.read_bytes() == data
    assert sorted(os.listdir(str(tmp_path))) == before
