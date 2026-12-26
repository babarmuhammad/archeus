"""OWNER pin: capture_session returns the entry even when add_entry could not
save it. Strict xfail until the owner rules on the return contract."""

import pytest

from claude_sessions import worklog


@pytest.mark.xfail(strict=True, reason=(
    "OWNER: capture_session returns the entry when add_entry's save failed "
    "(worklog.py:309-310). Only worklog_hook.py:63 calls it and ignores the "
    "return; the failure is already in events. A None return changes the "
    "add_entry contract that test_fyq660 and test_fyq772 pin."))
def test_capture_session_returns_none_when_the_save_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(worklog, 'summarize_transcript',
                        lambda tp, pp: ('did a thing', ['a.py'], {}))
    monkeypatch.setattr(worklog, 'save_worklog', lambda p, e: False)
    assert worklog.capture_session(str(tmp_path), 's1', str(tmp_path / 't.jsonl')) is None
