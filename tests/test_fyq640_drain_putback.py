"""FYQ-640: drain_dirty must never overwrite an edit hint recorded mid-drain.

The memdirty hook appends to the real dirty.log from another process. If the
taken copy cannot be read, the put-back must not replace a fresh log, and a
'<log>.<pid>.draining' left by a dead drain must be consumed by the next one.
"""
import builtins
import os

from claude_sessions import memory


def _project(tmp_path):
    d = tmp_path / 'proj'
    d.mkdir()
    return str(d)


def _env(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))


def _append(path, name, project):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:
        f.write(os.path.join(project, name) + '\n')


def test_fyq640_fresh_log_during_failed_read_keeps_both_edits(tmp_path, monkeypatch):
    _env(monkeypatch, tmp_path)
    project = _project(tmp_path)
    p = memory.dirty_log_path(project)
    _append(p, 'a.py', project)
    real_open = builtins.open
    fired = {'done': False}

    def unreadable_copy_once(path, *a, **k):
        # first read of the taken copy: the hook writes a fresh log, then the read fails
        if not fired['done'] and str(path).endswith('.draining'):
            fired['done'] = True
            _append(p, 'c.py', project)
            raise OSError('simulated read failure on the taken copy')
        return real_open(path, *a, **k)

    monkeypatch.setattr(builtins, 'open', unreadable_copy_once)
    first = memory.drain_dirty(project)
    monkeypatch.undo()
    second = memory.drain_dirty(project)
    owed = {os.path.join(project, 'a.py'), os.path.join(project, 'c.py')}
    assert first | second == owed, 'an edit hint was lost in the put-back'


def test_fyq640_orphan_draining_file_is_consumed_by_next_drain(tmp_path, monkeypatch):
    _env(monkeypatch, tmp_path)
    project = _project(tmp_path)
    p = memory.dirty_log_path(project)
    orphan = '%s.%d.draining' % (p, 99999)   # a drain that died mid-way
    _append(orphan, 'd.py', project)
    assert memory.drain_dirty(project) == {os.path.join(project, 'd.py')}
    assert not os.path.exists(orphan), 'orphan .draining left behind'
