"""fyq660 (QWEN-REVIEW-T-2441 F2): worklog.add_entry must not raise on a bad project dir.

The directory setup (store.workdir, makedirs, open of the lock file) ran before the
lock and outside any try, so a filesystem fault escaped add_entry, capture_session and
the hook's last resort, dropping the episode with no event recorded.
"""
import os

import pytest


@pytest.fixture
def isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    return tmp_path


def test_add_entry_survives_archeus_dir_that_is_a_file(isolated_home):
    from claude_sessions import worklog
    project = str(isolated_home / 'proj')
    os.makedirs(project)
    with open(os.path.join(project, '.archeus'), 'w', encoding='utf-8') as f:
        f.write('not a directory')

    entries = worklog.add_entry(project, {'session_id': 's1', 'summary': 'x', 'files': []})

    assert isinstance(entries, list)
