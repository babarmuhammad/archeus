"""An account that left the roster must not keep its last quota row in the
plan-usage banner: nothing else deletes an entry from _acct_state."""

from claude_sessions import usage


def test_departed_account_rows_are_dropped_and_live_ones_kept(monkeypatch):
    monkeypatch.setattr(usage, '_acct_state', {
        'live-home': {'status': 'ok', 'data': {'five_hour': 10}},
        'removed-home': {'status': 'ok', 'data': {'five_hour': 95}},
    })
    usage._forget_departed({'live-home'})
    assert set(usage._acct_state) == {'live-home'}
