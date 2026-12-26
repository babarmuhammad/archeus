"""PROPOSED-183-6 (verdict DROPPED): a second usage refresh does not start a second pass.

usage.refresh_now takes a non-blocking _refresh_lock and returns at once when a
pass is running, so repeated ?refresh=1 requests only add short-lived threads and
never a concurrent network pass. This pins the real function, not the mock used
by the strict xfail in test_r52_t2223_b.py.
"""
import threading

from claude_sessions import usage as usage_mod


def test_a_refresh_while_one_pass_runs_polls_no_account_again(monkeypatch, tmp_path):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path))
    monkeypatch.setattr(usage_mod, '_ensure_started', lambda: None)
    monkeypatch.setattr(usage_mod, '_targets', lambda: [('acct', str(tmp_path))])
    entered, release, polls = threading.Event(), threading.Event(), []

    def slow_poll(name, d, active):
        polls.append(name)
        entered.set()
        release.wait(5)
        return True
    monkeypatch.setattr(usage_mod, '_poll_account', slow_poll)

    first = threading.Thread(target=usage_mod.refresh_now)
    first.start()
    try:
        assert entered.wait(5)
        second = threading.Thread(target=usage_mod.refresh_now)
        second.start()
        second.join(2)
        assert not second.is_alive()        # returned at once, did not wait for the pass
        assert polls == ['acct']            # and polled no account
    finally:
        release.set()
        first.join(5)
