"""T-3162: worklog.add_entry read-modify-write.

Base already runs the whole read-modify-write under term.lock_file
(claude_sessions/worklog.py:66-79). These pins show the guard is there.
"""
import os

import pytest

from claude_sessions import term, worklog


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))


def test_fyq633_t3162_lock_is_taken_before_the_worklog_is_read(tmp_path, monkeypatch):
    proj = str(tmp_path / 'proj')
    seen = {}

    def lock(f):
        seen['locked'] = True
        return True

    real_load = worklog.load_worklog

    def load(p):
        seen['read_under_lock'] = seen.get('locked', False)
        return real_load(p)

    monkeypatch.setattr(term, 'lock_file', lock)
    monkeypatch.setattr(worklog, 'load_worklog', load)
    worklog.add_entry(proj, {'session_id': 's1'})
    assert seen.get('read_under_lock') is True


def test_fyq633_t3162_busy_lock_skips_the_save(tmp_path, monkeypatch):
    proj = str(tmp_path / 'proj')
    monkeypatch.setattr(term, 'lock_file', lambda f: False)
    worklog.add_entry(proj, {'session_id': 's1'})
    assert not os.path.isfile(worklog.worklog_path(proj))
