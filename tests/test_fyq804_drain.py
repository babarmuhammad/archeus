"""The dirty-log sweep takes only the drains this code mints, and a crashed drain's
copy still counts as owed work for the no-drain probes.

Qwen T-2492 F7: the orphan sweep removed any file named dirty.log.*.draining,
including a user's own backup. F4: has_dirty and dirty_count ignored orphans, so
a SIGKILLed drain hid its queued edits from the staleness check.
"""
import os

from claude_sessions import memory


def _project(tmp_path):
    project = tmp_path / 'proj'
    (project / memory.MEM_SUBDIR).mkdir(parents=True)
    return str(project)


def test_a_foreign_draining_file_is_neither_read_nor_removed(tmp_path):
    project = _project(tmp_path)
    p = memory.dirty_log_path(project)
    backup = p + '.2024-06-01-restore.draining'
    with open(backup, 'w', encoding='utf-8') as f:
        f.write('keep.py\n')
    assert memory.drain_dirty(project) == set()
    assert os.path.exists(backup), 'a file that is not a drain copy was deleted'


def test_a_crashed_drain_copy_counts_as_queued_work(tmp_path):
    project = _project(tmp_path)
    p = memory.dirty_log_path(project)
    with open('%s.%d.draining' % (p, 99999), 'w', encoding='utf-8') as f:
        f.write('d.py\n')
    assert memory.has_dirty(project) is True
    assert memory.dirty_count(project) == 1
