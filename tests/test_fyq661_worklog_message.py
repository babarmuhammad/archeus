"""add_entry names the real cause when the episode is not saved (T-2441 F6):
'unreadable' only when the file is in jsonstore.unreadable, else 'could not be written'."""
import os

from claude_sessions import config, jsonstore, term, worklog


def _capture(monkeypatch):
    msgs = []
    from claude_sessions import events
    monkeypatch.setattr(events, 'record', lambda src, msg, **k: msgs.append(msg))
    return msgs


def test_failed_write_is_reported_as_not_written(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    proj = str(tmp_path / 'proj')
    msgs = _capture(monkeypatch)
    monkeypatch.setattr(term, 'lock_file', lambda f: True)
    monkeypatch.setattr(config, 'write_json_atomic', lambda *a, **k: False)
    worklog.add_entry(proj, {'session_id': 's1', 'summary': 'x', 'files': []})
    assert msgs and 'could not be written' in msgs[-1]
    assert 'unreadable' not in msgs[-1]


def test_unreadable_file_is_still_reported_as_unreadable(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    proj = str(tmp_path / 'proj')
    msgs = _capture(monkeypatch)
    monkeypatch.setattr(term, 'lock_file', lambda f: True)
    unreadable = set()
    monkeypatch.setattr(jsonstore, 'unreadable', unreadable)

    def read_fails(project_path):
        # what jsonstore.load does on an OSError: it records the path as unreadable
        unreadable.add(os.path.abspath(worklog.worklog_path(project_path)))
        return []
    monkeypatch.setattr(worklog, 'load_worklog', read_fails)
    worklog.add_entry(proj, {'session_id': 's1', 'summary': 'x', 'files': []})
    assert msgs and 'is unreadable' in msgs[-1]
