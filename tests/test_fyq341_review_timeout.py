"""A git diff that fails or times out is reported as failed, never as an empty diff."""

import claude_sessions.proc as proc
import claude_sessions.review as review


def test_run_review_reports_failed_not_empty_when_git_gives_no_output(monkeypatch, tmp_path):
    monkeypatch.setattr(proc, 'git', lambda args, cwd, timeout=15, max_bytes=None: None)
    result = review.run_review(str(tmp_path))
    assert result.get('failed') is True
    assert not result.get('empty')
