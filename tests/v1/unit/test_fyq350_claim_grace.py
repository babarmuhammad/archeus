from types import SimpleNamespace

from claude_sessions import proxy_base


def _clock(monkeypatch, now):
    clock = {'t': now}
    monkeypatch.setattr(proxy_base, 'time', SimpleNamespace(time=lambda: clock['t']))
    return clock


def test_claim_started_days_in_the_future_is_released_at_once(monkeypatch):
    now = 1_000_000.0
    _clock(monkeypatch, now)
    assert proxy_base._pid_reused({'claim': True, 'started': now + 2 * 86400, 'pid': 4242}) is True


def test_claim_started_a_little_ahead_is_released_a_day_after_its_start(monkeypatch):
    now = 1_000_000.0
    clock = _clock(monkeypatch, now)
    data = {'claim': True, 'started': now + 3600, 'pid': 4242}
    assert proxy_base._pid_reused(data) is False
    clock['t'] = now + 3600 + 86401
    assert proxy_base._pid_reused(data) is True
