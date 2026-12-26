import threading

from claude_sessions import models, usage, versions


class _TrackingLock:
    def __init__(self):
        self.held = False

    def __enter__(self):
        self.held = True
        return self

    def __exit__(self, *exc):
        self.held = False


def test_stop_background_sets_the_stop_event_under_the_lock(monkeypatch):
    lock = _TrackingLock()
    seen = []

    class _Stop:
        def set(self):
            seen.append(lock.held)

    monkeypatch.setattr(usage, '_lock', lock)
    monkeypatch.setattr(usage, '_stop', _Stop())
    monkeypatch.setattr(usage, '_started', True)

    usage.stop_background()

    assert seen == [True]
    assert usage._started is False


def test_versions_start_background_check_waits_for_the_latch_lock(monkeypatch):
    monkeypatch.setattr(versions, '_bg_started', False)
    monkeypatch.setattr(versions._c, 'load_settings', lambda: {'auto_update': 'notify'})
    monkeypatch.setattr(versions, 'self_released', lambda: None)
    t = threading.Thread(target=versions.start_background_check, daemon=True)
    with versions._bg_lock:
        t.start()
        t.join(0.3)
        blocked = t.is_alive()
    t.join(5)
    assert blocked
    assert not t.is_alive()
    assert versions._bg_started is True


def test_models_refresh_in_background_waits_for_the_latch_lock(monkeypatch):
    monkeypatch.setattr(models, '_bg_started', False)
    monkeypatch.setattr(models, 'fetch', lambda: None)
    t = threading.Thread(target=models.refresh_in_background, daemon=True)
    with models._bg_lock:
        t.start()
        t.join(0.3)
        blocked = t.is_alive()
    t.join(5)
    assert blocked
    assert not t.is_alive()
    assert models._bg_started is True
