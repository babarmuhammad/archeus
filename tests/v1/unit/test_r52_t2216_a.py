"""T-2216 Qwen audit (F1-F4) of archeus/node/local.py: the four project-git reads of
end_state, the fast-import path line of _import_stream, base_checkout's order of drop
and refusal, and _stream's cleanup after a failed kill.

Real git runs only in temp repositories. The stream cleanup uses a fake child and no
process is started for it. Windows-only calls are not made here.
"""

import io
import os
import subprocess
import sys

import pytest

from archeus.core.domain import ids
from archeus.node import local as L
from archeus.node.local import LocalNode

IDENT = ['-c', 'user.name=probe', '-c', 'user.email=probe@example.invalid']


def _git(cwd, *args):
    r = subprocess.run(['git', *IDENT, *args], cwd=cwd, capture_output=True, text=True,
                       check=True)
    return r.stdout


def _repo(path):
    path.mkdir(parents=True)
    _git(path, 'init', '-q')
    (path / 'a.txt').write_text('a\n')
    _git(path, 'add', 'a.txt')
    _git(path, 'commit', '-q', '-m', 'one')
    return str(path)


class _Ample:
    def left(self):
        return 1e9


# F1 probe: local.py:1154-1176 (end_state runs git with no pins)
@pytest.mark.xfail(strict=True, reason="F1: end_state's git diff and hash-object run the "
                   "repository's own diff driver and clean filter (local.py:1166-1174)")
def test_end_state_runs_no_driver_the_repository_names(tmp_path):
    repo = _repo(tmp_path / 'repo')
    marker = (tmp_path / 'driver-ran.txt').as_posix()
    script = (tmp_path / 'driver.py').as_posix()
    with open(script, 'w') as f:
        f.write('open(%r, "w").write("ran")\n' % marker)
    command = '"%s" "%s"' % (sys.executable.replace('\\', '/'), script)
    _git(repo, 'config', 'diff.probe.command', command)
    _git(repo, 'config', 'filter.probe.clean', command)
    with open(os.path.join(repo, '.gitattributes'), 'w') as f:
        f.write('* diff=probe filter=probe\n')
    with open(os.path.join(repo, 'a.txt'), 'w') as f:
        f.write('changed\n')
    LocalNode.end_state(repo)
    assert not os.path.exists(marker), 'a driver named by the repository ran during end_state'


# F2 probe (not a defect): a space in a path is legal in fast-import's unquoted M line
# (local.py:2771, 2780); git 2.49 accepts it, so this pins the behaviour as passing.
def test_import_stream_accepts_a_space_in_a_path_unquoted(tmp_path):
    repo = _repo(tmp_path / 'repo')
    head = _git(repo, 'rev-parse', 'HEAD').strip()
    work = tmp_path / 'work'
    work.mkdir()
    name = 'todo list.md'
    (work / name).write_bytes(b'x\n')
    st = os.stat(work / name)
    eid = ids.new_id('execution')
    plan = [('100644', name, '', (st.st_dev, st.st_ino, st.st_size, str(work / name)))]
    stream = b''.join(L._import_stream(eid, head, plan, _Ample(), {}))
    r = subprocess.run(['git', 'fast-import', '--quiet'], cwd=repo, input=stream,
                       capture_output=True)
    assert r.returncode == 0, r.stderr
    listed = _git(repo, 'ls-tree', '-r', '--name-only', L._import_ref(eid))
    assert listed.splitlines() == [name]


# F3 probe: local.py:1226-1227 (base_checkout drops, then refuses the path)
@pytest.mark.xfail(strict=True, reason="F3: base_checkout drops the existing checkout "
                   "(local.py:1226) before check_worktree_path refuses it (local.py:1227)")
def test_base_checkout_refusal_keeps_the_checkout_it_would_replace(tmp_path, monkeypatch):
    repo = _repo(tmp_path / 'repo')
    wt = tmp_path / 'wt'
    _git(repo, 'worktree', 'add', '--detach', str(wt), 'HEAD')
    edit = wt / 'uncommitted.txt'
    edit.write_text('work not yet committed\n')
    monkeypatch.setattr(L, 'GIT_DIR_MAX', 10)
    with pytest.raises(L.PathTooLong):
        LocalNode.base_checkout(repo, str(wt), 'HEAD')
    assert edit.is_file(), 'the refused base checkout destroyed uncommitted work'


# F4 probe: local.py:2379-2383 (_stream's finally waits and joins with no bound)
class _Blocked(Exception):
    pass


class _StuckChild:
    """A child that survives its kill: an unbounded wait would block for ever, and
    a bounded one gives up with TimeoutExpired."""
    returncode = None

    def __init__(self, argv, **kw):
        self.argv = argv
        self.stdout = io.BytesIO(b'partial output')
        self.stderr = io.BytesIO(b'')

    def wait(self, timeout=None):
        if timeout is None:
            raise _Blocked('wait() without a timeout would block for ever')
        raise subprocess.TimeoutExpired(self.argv, timeout)


class _FailingSink:
    def feed(self, chunk):
        raise ValueError('sink broke')

    def abort(self):
        pass

    def end(self):
        pass


@pytest.mark.xfail(strict=True, reason="F4: _stream's finally calls p.wait() with no timeout "
                   "after the kill (local.py:2381), so a child that survives its kill blocks "
                   "the caller")
def test_stream_cleanup_gives_up_on_a_child_that_survives_its_kill(monkeypatch):
    monkeypatch.setattr(L.subprocess, 'Popen', _StuckChild)
    monkeypatch.setattr(L.proc, 'kill_tree', lambda p: None)
    with pytest.raises(ValueError, match='sink broke'):
        L._stream(['git', 'probe'], None, None, None, _FailingSink(), 30)
