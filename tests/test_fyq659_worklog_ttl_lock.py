"""apply_ttl must rewrite worklog.json under the same lock as add_entry (T-2441 F1)."""

import json

from claude_sessions import term, worklog

OLD = '2000-01-01T00:00:00Z'


def _seed(project):
    worklog.save_worklog(str(project), [{'session_id': 'old', 'ended_at': OLD}])
    return worklog.worklog_path(str(project))


def test_apply_ttl_skips_the_rewrite_when_the_log_is_locked(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    project = tmp_path / 'project'
    project.mkdir()
    path = _seed(project)
    monkeypatch.setattr(term, 'lock_file', lambda f: False)

    assert worklog.apply_ttl(str(project)) == 0
    # a busy lock means another writer is mid-save: the stale read must not overwrite it
    assert [e['session_id'] for e in json.load(open(path, encoding='utf-8'))] == ['old']


def test_apply_ttl_drops_expired_episodes_under_the_lock(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    project = tmp_path / 'project'
    project.mkdir()
    path = _seed(project)
    taken = []

    def lock(f):
        taken.append(f.name)
        return True

    monkeypatch.setattr(term, 'lock_file', lock)

    assert worklog.apply_ttl(str(project)) == 1
    assert taken and taken[0].endswith('worklog.json.lock')
    assert json.load(open(path, encoding='utf-8')) == []
