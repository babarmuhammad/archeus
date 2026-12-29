"""apply_ttl counts only the episodes it actually dropped, and an unopenable lock is not an error."""

from claude_sessions import events, worklog

OLD = '2000-01-01T00:00:00Z'


def _seed(project):
    worklog.save_worklog(str(project), [{'session_id': 'old', 'ended_at': OLD}])


def test_apply_ttl_reports_zero_when_the_rewrite_is_refused(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    project = tmp_path / 'project'
    project.mkdir()
    _seed(project)
    recorded = []
    monkeypatch.setattr(events, 'record', lambda *a, **k: recorded.append(a))
    monkeypatch.setattr(worklog, 'save_worklog', lambda p, entries: False)

    assert worklog.apply_ttl(str(project)) == 0
    assert recorded, 'a refused TTL rewrite must be recorded'


def test_apply_ttl_does_not_raise_when_the_lock_cannot_be_opened(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    project = tmp_path / 'project'
    project.mkdir()
    _seed(project)
    lock_path = worklog.worklog_path(str(project)) + '.lock'
    (tmp_path / 'lockdir').mkdir()
    import os
    os.makedirs(lock_path, exist_ok=True)     # a directory where the lock file should be

    assert worklog.apply_ttl(str(project)) == 0
