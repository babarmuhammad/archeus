"""T-2216 Qwen audit (F1, F2, F4) of archeus/node/local.py: the unpinned project-git
reads, the fast-import path line of _import_stream, and _stream's cleanup after a
failed kill.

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

IDENT = ['-c', 'user.name=probe', '-c', 'user.email=probe@example.invalid',
         '-c', 'commit.gpgsign=false']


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


# F1 probe: the four unpinned project-git reads, each in a repository whose own config
# names a diff driver and a clean filter. end_state (local.py:1169, 1174) and diff_stat
# (local.py:1150) run the driver; git_branch and git_remotes do not and pass.
_NAMED_DRIVER = pytest.mark.xfail(
    strict=True, reason="F1: end_state's git diff and hash-object (local.py:1169, 1174) and "
    "diff_stat's git diff --stat (local.py:1150) run the repository's own diff driver")


@pytest.mark.parametrize('read', [
    pytest.param(LocalNode.end_state, id='end_state', marks=_NAMED_DRIVER),
    pytest.param(LocalNode.diff_stat, id='diff_stat', marks=_NAMED_DRIVER),
    pytest.param(LocalNode.git_branch, id='git_branch'),
    pytest.param(LocalNode.git_remotes, id='git_remotes'),
])
def test_project_git_read_runs_no_driver_the_repository_names(read, tmp_path):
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
    read(repo)
    assert not os.path.exists(marker), 'a driver named by the repository ran during the read'


# F2 probe (not a defect): a space in a path is legal in fast-import's unquoted M line
# (local.py:2768, 2777); git 2.49 accepts it, so this pins the behaviour as passing.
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
