import threading

from claude_sessions import usage


def test_refresh_now_skips_while_another_account_pass_is_in_flight(monkeypatch):
    started = threading.Event()
    gate = threading.Event()
    calls = []

    def fake_poll(name, d, active):
        calls.append(name)
        if len(calls) == 1:
            started.set()
            gate.wait(5)

    monkeypatch.setattr(usage, '_targets', lambda: [('acct', '/fake/cfg')])
    monkeypatch.setattr(usage, '_ensure_started', lambda: None)
    monkeypatch.setattr(usage, '_poll_account', fake_poll)

    first = threading.Thread(target=usage.refresh_now)
    first.start()
    assert started.wait(5)
    second = threading.Thread(target=usage.refresh_now)
    second.start()
    second.join(5)
    gate.set()
    first.join(5)

    assert not second.is_alive()
    assert len(calls) == 1
