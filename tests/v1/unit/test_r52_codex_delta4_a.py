"""R52 Codex delta4 findings: strict xfail probes, one per finding that holds in the code.

 1. canonical._clean_paths  git accepts an unambiguous prefix of --exclude ('--e', '--ex',
                            '--excl'); only the full spelling is recognised, so the kept
                            operand is read as a deletion target
 2. memory._write_lock_file the O_EXCL fallback ignores os.write's byte count; a short write
                            leaves a truncated, non-empty lock that the reader removes

Each probe fails for the stated reason until its guard lands.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

import pytest                                      # noqa: E402

from archeus.core.execution import canonical as C  # noqa: E402
from claude_sessions import memory                 # noqa: E402


@pytest.mark.xfail(strict=True, reason='git clean reads an abbreviated --exclude operand as a target')
@pytest.mark.parametrize('flag', ['--e', '--ex', '--excl'])
def test_git_clean_abbreviated_exclude_is_not_a_target(tmp_path, flag):
    command = 'git clean -fd ' + flag + ' keep'
    (acts, held), _ = C.canonicalise_hook('Bash', command,
                                          {'workdir': str(tmp_path), 'branch': None})
    assert acts[0].paths is None, 'keep read as a target: paths=%r' % (acts[0].paths,)


@pytest.mark.xfail(strict=True, reason='git clean reads an attached abbreviated --exclude value as a target')
def test_git_clean_attached_abbreviated_exclude_is_not_a_target(tmp_path):
    command = 'git clean -fd ' + '--ex' + '=keep sub'
    (acts, held), _ = C.canonicalise_hook('Bash', command,
                                          {'workdir': str(tmp_path), 'branch': None})
    assert acts[0].paths is None, 'keep read as a target: paths=%r' % (acts[0].paths,)


@pytest.mark.xfail(strict=True, reason='the O_EXCL fallback writes the lock with a short os.write')
def test_short_write_on_fallback_lock_is_completed(monkeypatch, tmp_path):
    proj = str(tmp_path / 'proj')
    os.makedirs(os.path.join(proj, memory.MEM_SUBDIR))
    monkeypatch.setattr(memory, '_scan_lock_roots', set())
    monkeypatch.setattr(memory, '_scan_lock_root', None)
    monkeypatch.setattr(memory, '_scan_lock_owner', {})

    def no_hardlinks(*a, **k):
        raise OSError('no hardlinks on this filesystem')
    monkeypatch.setattr(memory.os, 'link', no_hardlinks)

    real_write = memory.os.write
    calls = []

    def short_first(fd, buf):
        calls.append(len(buf))
        if len(calls) == 1:
            return real_write(fd, buf[:len(buf) // 2])
        return real_write(fd, buf)
    monkeypatch.setattr(memory.os, 'write', short_first)

    assert memory.acquire_scan_lock(proj) is True
    with open(memory._scan_lock_path(proj), encoding='utf-8') as f:
        data = json.load(f)
    memory.clear_scan_lock(proj)
    assert data['pid'] == os.getpid(), 'lock truncated by a short write: %r' % (data,)
