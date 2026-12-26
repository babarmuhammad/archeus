"""T-3173: worklog_hook trusts a stdin-supplied cwd (OWNER: pinned by existing tests).

Red on base: a payload whose cwd names another project captures into that
project. The fix (ignore a payload cwd that differs from the hook's own cwd)
breaks tests/test_gaps19_worklog_hook_a.py, which pins the payload cwd, so
the decision belongs to the owner.
"""
import io
import json
import sys

import pytest

from claude_sessions import worklog, worklog_hook


@pytest.mark.xfail(strict=True, reason="hook trusts payload cwd; OWNER decision, see module doc")
def test_forged_cwd_cannot_capture_into_another_project(tmp_path, monkeypatch):
    proj_a = tmp_path / 'projA'
    proj_b = tmp_path / 'projB'
    proj_a.mkdir()
    proj_b.mkdir()
    tp = tmp_path / 'session.jsonl'
    tp.write_text('{}\n', encoding='utf-8')
    monkeypatch.chdir(proj_a)
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    monkeypatch.setattr(worklog_hook, '_enabled_for', lambda cwd: True)
    captured = []
    monkeypatch.setattr(worklog, 'capture_session', lambda cwd, sid, path: captured.append(cwd))
    payload = {'hook_event_name': 'SessionEnd', 'cwd': str(proj_b),
               'session_id': 's', 'transcript_path': str(tp)}
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))
    worklog_hook.main()
    assert captured == [str(proj_a)]
