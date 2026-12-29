import pytest

from claude_sessions import gui, sessions


class _Log:
    def __init__(self):
        self.errors = []

    def error(self, msg, *args):
        self.errors.append(msg % args)

    def exception(self, msg, *args):
        pass

    def warning(self, msg, *args):
        pass


def test_a_failed_ephemeral_bind_returns_nonzero_with_one_log_line(monkeypatch):
    binds = []

    def no_port(port=0):
        binds.append(port)
        raise OSError('no free port')

    def qt_shell_fails():
        gui.make_server()

    log = _Log()
    monkeypatch.setattr(gui, 'make_server', no_port)
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': 'auto'})
    monkeypatch.setattr(gui._c, 'log', log)
    monkeypatch.setattr('claude_sessions.gui_qt.run_desktop', qt_shell_fails)
    monkeypatch.setattr('claude_sessions.gui_api.start_auto_memory_scheduler',
                        lambda: None)

    assert gui.run_gui(open_browser=False) != 0
    assert len(binds) == 2
    assert len(log.errors) == 1


class _EvictedUnderfoot(dict):
    """Another GUI thread removes each key between this thread's scan and its del."""

    def __iter__(self):
        for k in dict.__iter__(self):
            dict.pop(self, k, None)
            yield k


def test_b_concurrent_eviction_of_the_same_key_does_not_raise(monkeypatch):
    cache = _EvictedUnderfoot()
    for i in range(sessions._INFO_CACHE_MAX + 1):
        dict.__setitem__(cache, f'old-{i}', (None, None))
    monkeypatch.setattr(sessions, '_info_cache', cache)

    sessions._remember('new', ('k',), {})

    assert 'new' in cache
    assert len(cache) <= sessions._INFO_CACHE_MAX
