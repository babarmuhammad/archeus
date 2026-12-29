"""T-3163: memory.drain_dirty removes the whole dirty log after reading it.

The hook (memdirty_hook.py) appends from another process. A line appended
between the read and the os.remove is deleted unread.
"""
import os

from claude_sessions import memory


def _project(tmp_path):
    d = tmp_path / 'proj'
    d.mkdir()
    return str(d)


def _write_log(project, *names):
    p = memory.dirty_log_path(project)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        for n in names:
            f.write(os.path.join(project, n) + '\n')
    return p


def test_fyq633_t3163_edit_recorded_during_drain_is_still_owed(tmp_path, monkeypatch):
    project = _project(tmp_path)
    p = _write_log(project, 'a.py')
    real_remove = os.remove
    fired = {'done': False}

    def append_before_removal(path, *a, **k):
        if not fired['done'] and os.path.basename(str(path)).startswith(memory.DIRTY_LOG):
            fired['done'] = True
            with open(p, 'a', encoding='utf-8') as h:
                h.write(os.path.join(project, 'b.py') + '\n')
        return real_remove(path, *a, **k)

    monkeypatch.setattr(os, 'remove', append_before_removal)
    assert memory.drain_dirty(project) == {os.path.join(project, 'a.py')}
    assert memory.has_dirty(project) is True, 'the mid-drain edit was destroyed'
    assert memory.drain_dirty(project) == {os.path.join(project, 'b.py')}


def test_fyq633_t3163_unreadable_log_stays_owed(tmp_path, monkeypatch):
    # green pin: a failed read must not consume the work
    project = _project(tmp_path)
    _write_log(project, 'a.py')
    real_open = open

    def unreadable(path, *a, **k):
        if os.path.basename(str(path)).startswith(memory.DIRTY_LOG):
            raise OSError('simulated unreadable log')
        return real_open(path, *a, **k)

    monkeypatch.setattr(memory, 'open', unreadable, raising=False)
    assert memory.drain_dirty(project) == set()
    assert memory.has_dirty(project) is True
    monkeypatch.undo()
    assert memory.drain_dirty(project) == {os.path.join(project, 'a.py')}
