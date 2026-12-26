import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from harness import Sandbox
from claude_sessions import agents, proc


def _seed(sb, name):
    d = sb.agents_lib / '01-core'
    d.mkdir(parents=True, exist_ok=True)
    agents.write_agent(str(d / f'{name}.md'),
                       {'name': name, 'description': 'Use when x.'},
                       'Body %s.' % name)


def _proj(tmp_path):
    p = tmp_path / 'proj'
    p.mkdir()
    return p


def _dest(proj):
    return proj / '.claude' / 'agents'


def _link(target, link):
    """A directory link: a symlink on POSIX, a junction on Windows (needs no admin)."""
    if sys.platform.startswith('win'):
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                       check=True, capture_output=True)
    else:
        os.symlink(str(target), str(link), target_is_directory=True)


def test_managed_update_retries_a_replace_a_reader_holds(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'a')
    proj = _proj(tmp_path)
    assert agents.sync_project_agents(str(proj), ['01-core/a']) == 1

    real_replace = os.replace
    hits = []

    def held_once(src, dst):
        if os.path.basename(str(dst)) == 'a.md' and not hits:
            hits.append(dst)
            raise PermissionError('reader holds the target')
        return real_replace(src, dst)

    monkeypatch.setattr(os, 'replace', held_once)
    assert agents.sync_project_agents(str(proj), ['01-core/a']) == 1
    assert hits, 'the managed update never reached os.replace'


def test_managed_update_flushes_the_temp_before_replace(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'a')
    proj = _proj(tmp_path)
    assert agents.sync_project_agents(str(proj), ['01-core/a']) == 1

    events = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(os, 'fsync', lambda fd: (events.append('fsync'), real_fsync(fd)))

    def spy(src, dst):
        events.append(os.path.basename(str(dst)))
        return real_replace(src, dst)

    monkeypatch.setattr(os, 'replace', spy)
    assert agents.sync_project_agents(str(proj), ['01-core/a']) == 1
    i = events.index('a.md')
    assert events[i - 1] == 'fsync', events


@pytest.mark.skipif(sys.platform.startswith('win'),
                    reason='POSIX file mode bits do not exist on Windows')
def test_managed_update_keeps_the_file_mode(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'a')
    proj = _proj(tmp_path)
    assert agents.sync_project_agents(str(proj), ['01-core/a']) == 1
    target = _dest(proj) / 'a.md'
    os.chmod(target, 0o644)
    assert agents.sync_project_agents(str(proj), ['01-core/a']) == 1
    assert os.stat(target).st_mode & 0o777 == 0o644


def test_failed_managed_update_leaves_no_temp_file(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'a')
    proj = _proj(tmp_path)
    assert agents.sync_project_agents(str(proj), ['01-core/a']) == 1

    real_replace, real_remove = os.replace, os.remove

    def refuse(src, dst):
        if os.path.basename(str(dst)) == 'a.md':
            raise OSError('replace failed')
        return real_replace(src, dst)

    def locked(p, *a, **k):
        if str(p).endswith('.tmp'):
            raise PermissionError('locked')
        return real_remove(p, *a, **k)

    monkeypatch.setattr(os, 'replace', refuse)
    monkeypatch.setattr(os, 'remove', locked)
    assert agents.sync_project_agents(str(proj), ['01-core/a']) == 0
    leftovers = [f for f in os.listdir(_dest(proj)) if f.endswith('.tmp')]
    assert leftovers == []


def test_project_path_that_is_a_link_is_refused(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'a')
    real = tmp_path / 'real'
    real.mkdir()
    link = tmp_path / 'link'
    _link(real, link)
    assert agents.sync_project_agents(str(link), ['01-core/a']) == 0
    assert not (real / '.claude').exists()


def test_agent_index_and_routing_refuse_a_linked_claude_folder(monkeypatch, tmp_path):
    out = tmp_path / 'out'
    (out / 'agents').mkdir(parents=True)
    agents.write_agent(str(out / 'agents' / 'x.md'),
                       {'name': 'x', 'description': 'Use when x.'}, 'body')
    proj = _proj(tmp_path)
    _link(out, proj / '.claude')
    assert agents.write_agent_index(str(proj)) == 0
    assert not (out / '.archeus-agents.json').exists()
    assert agents.write_routing_block(str(proj)) == 0
    assert not (proj / 'CLAUDE.md').exists()


def test_link_check_fails_closed_when_the_path_cannot_be_read(monkeypatch, tmp_path):
    p = tmp_path / 'x'
    p.mkdir()
    real_lstat = os.lstat

    def denied(path, *a, **k):
        if os.path.normcase(str(path)) == os.path.normcase(str(p)):
            raise PermissionError('denied')
        return real_lstat(path, *a, **k)

    monkeypatch.setattr(os, 'lstat', denied)
    assert agents._linked(str(p)) is True


def test_agents_json_tempfile_is_unique_per_call(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'a')
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(sb.tmp))
    first = agents.write_agents_json_tempfile(['01-core/a'])
    second = agents.write_agents_json_tempfile(['01-core/a'])
    assert first and second and first != second


def test_token_write_prunes_a_dead_writers_leftover(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    from archeus.infra import discovery
    discovery.ensure_run_dir()
    stale = discovery.local_token_path() + '.4242.0.deadbeef.tmp'
    with open(stale, 'w') as f:
        f.write('old-token')
    old = time.time() - 7200
    os.utime(stale, (old, old))
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: False)
    discovery.write_local_token('tok')
    assert not os.path.exists(stale), 'a token temp left by a dead writer was never pruned'
    assert discovery.read_local_token() == 'tok'


def test_token_write_closes_the_fd_when_fdopen_fails(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    from archeus.infra import discovery
    discovery.ensure_run_dir()
    closed = []
    real_close = os.close
    monkeypatch.setattr(os, 'close', lambda fd: (closed.append(fd), real_close(fd)))

    def boom(fd, *a, **k):
        raise OSError('boom')

    monkeypatch.setattr(os, 'fdopen', boom)
    with pytest.raises(OSError, match='boom'):
        discovery.write_local_token('tok')
    assert closed, 'the temp token fd leaked when fdopen failed'
