"""fyq772: a busy lock in the TTL pass is recorded; add_entry returns the disk copy when the save is refused."""
from datetime import datetime, timezone

import pytest

from claude_sessions import events, term, worklog


@pytest.fixture
def project(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    p = tmp_path / 'project'
    p.mkdir()
    return str(p)


def _now():
    return datetime.now(timezone.utc).isoformat()


def test_a_busy_lock_in_the_ttl_pass_is_recorded(project, monkeypatch):
    worklog.save_worklog(project, [{'session_id': 'kept', 'ended_at': _now()}])
    recorded = []
    monkeypatch.setattr(events, 'record', lambda src, msg, **k: recorded.append((src, msg)))
    monkeypatch.setattr(term, 'lock_file', lambda f: False)
    assert worklog.apply_ttl(project) == 0
    assert any(src == 'worklog' and 'locked' in msg for src, msg in recorded), recorded


def test_add_entry_returns_the_disk_copy_when_the_save_is_refused(project, monkeypatch):
    worklog.save_worklog(project, [{'session_id': 'kept', 'ended_at': _now()}])
    monkeypatch.setattr(worklog, 'save_worklog', lambda p, e: False)
    out = worklog.add_entry(project, {'session_id': 'new', 'ended_at': _now()})
    assert [e['session_id'] for e in out] == ['kept'], 'returned an episode that was never saved'
