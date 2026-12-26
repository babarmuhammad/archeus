"""fyq666 OWNER item: strict xfail pin with one recommendation (owner-questions-r55 Q-09)."""

import pytest


@pytest.mark.xfail(strict=True, reason=(
    'OWNER Q-09: a rate-limit offer must not run for an account nobody latched. '
    'Recommendation: skip rotate.offer and record the skip when the transcript names no account.'))
def test_no_successor_is_offered_when_no_account_was_latched(monkeypatch, tmp_path):
    from claude_sessions import limit_hook, quota, rotate
    offered = []
    monkeypatch.setattr(quota, 'note_limit', lambda *a, **k: None)
    monkeypatch.setattr(rotate, 'offer', lambda *a, **k: offered.append(a))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    limit_hook.handle({'cwd': str(tmp_path), 'session_id': 's',
                       'transcript_path': 'relative/s.jsonl'})
    assert offered == []
