"""fyq913: an empty account roster (failed settings read) must not wipe the cached quota rows."""
from claude_sessions import usage


def test_empty_roster_keeps_cached_rows(monkeypatch):
    state = {'/cfg/a': {'status': 'ok'}}
    monkeypatch.setattr(usage, '_acct_state', state)
    usage._forget_departed(set())
    assert state == {'/cfg/a': {'status': 'ok'}}
