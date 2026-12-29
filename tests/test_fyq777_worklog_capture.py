import os

from claude_sessions import worklog_hook


def test_a_session_end_without_a_transcript_records_why(monkeypatch, tmp_path):
    seen = []
    from claude_sessions import events
    monkeypatch.setattr(events, 'record', lambda *a, **k: seen.append(a))
    assert worklog_hook._capture(str(tmp_path), {'transcript_path': str(tmp_path / 'gone.jsonl')}) == 0
    assert seen and seen[0][0] == 'worklog'


def test_the_inject_gate_reads_the_worklog_of_a_relative_cwd_absolutely(monkeypatch, tmp_path):
    proj = tmp_path / 'p'
    (proj / '.archeus' / 'memory').mkdir(parents=True)
    (proj / '.archeus' / 'memory' / 'worklog.json').write_text('[]')
    monkeypatch.chdir(tmp_path)
    calls = []
    monkeypatch.setattr(worklog_hook, '_enabled_for', lambda cwd: True)
    monkeypatch.setattr(worklog_hook, '_inject', lambda cwd: calls.append(cwd) or 0)
    monkeypatch.setattr(worklog_hook, 'read_stdin_json', lambda s: {'cwd': 'p', 'hook_event_name': 'SessionStart'})
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    worklog_hook.main()
    assert calls == [os.path.abspath(str(proj))]
