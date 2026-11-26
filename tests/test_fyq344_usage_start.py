from claude_sessions import usage


class _TrackingLock:
    def __init__(self):
        self.held = False

    def __enter__(self):
        self.held = True
        return self

    def __exit__(self, *exc):
        self.held = False


def test_ensure_started_clears_stop_and_starts_poller_under_the_lock(monkeypatch):
    lock = _TrackingLock()
    seen = {'clear': None, 'start': []}

    class _Stop:
        def clear(self):
            seen['clear'] = lock.held

    class _Thread:
        def __init__(self, target=None, daemon=None):
            pass

        def start(self):
            seen['start'].append(lock.held)

    monkeypatch.setattr(usage, '_lock', lock)
    monkeypatch.setattr(usage, '_started', False)
    monkeypatch.setattr(usage, '_stop', _Stop())
    monkeypatch.setattr(usage.threading, 'Thread', _Thread)

    usage._ensure_started()

    assert seen['clear'] is True
    assert seen['start'] == [True]
