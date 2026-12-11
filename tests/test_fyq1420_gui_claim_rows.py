"""pv20-fyq1420 (P24 fix, triage-qwen-r67-1372 F7-F11, triage-qwen-r67-1374 F3):
one verdict for a GUI claim record, an identity probe before the token url is
reused, no wait for a holder that is plainly gone, and the qt bind path kept as
an OWNER item. Fakes only: no listener, browser, Qt window or real home is used.
"""
import http.client
import json
import os

import pytest

from claude_sessions import gui

LIVE_URL = 'http://127.0.0.1:5555/?k=first-instance'
FOREIGN_URL = 'http://10.1.2.3:5555/?k=first-instance'


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': 'browser'})
    monkeypatch.setattr('claude_sessions.gui_api.start_auto_memory_scheduler', lambda: None)
    os.makedirs(os.path.dirname(gui._claim_path()), exist_ok=True)
    monkeypatch.setattr(gui, '_PROBE_GAP_S', 0.0)
    return gui._claim_path()


def _write_claim(path, rec):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(json.dumps(rec))


class _Resp:
    def __init__(self, status, body):
        self.status, self._body = status, body

    def read(self, n=-1):
        return self._body if n is None or n < 0 else self._body[:n]


def _fake_listener(monkeypatch, status, body, calls):
    """Answers any loopback probe with (status, body) and records what was sent."""
    class Conn:
        def __init__(self, host, port=None, timeout=None):
            calls.append(('connect', host, port))

        def request(self, method, path, *a, **k):
            calls.append(('get', path))

        def getresponse(self):
            return _Resp(status, body)

        def close(self):
            pass

    monkeypatch.setattr(http.client, 'HTTPConnection', Conn)


def _tcp_open(monkeypatch):
    """A bare TCP connect succeeds: what the old probe trusted as identity."""
    class Sock:
        def close(self):
            pass
    monkeypatch.setattr(gui.socket, 'create_connection', lambda *a, **k: Sock())


def test_foreign_page_on_a_loopback_port_is_not_reused(monkeypatch):
    calls = []
    _tcp_open(monkeypatch)
    _fake_listener(monkeypatch, 200, b'<html>not archeus</html>', calls)

    assert gui._answers(LIVE_URL) is False


def test_non_loopback_claim_url_is_never_probed(monkeypatch):
    calls = []
    _tcp_open(monkeypatch)
    _fake_listener(monkeypatch, 403, b'{"error": "missing or bad token"}', calls)

    assert gui._answers(FOREIGN_URL) is False
    assert calls == []


def test_archeus_own_refusal_marks_a_live_page_and_sends_no_token(monkeypatch):
    calls = []
    _fake_listener(monkeypatch, 403, b'{"error": "missing or bad token"}', calls)

    assert gui._answers(LIVE_URL) is True
    assert ('get', '/') in calls
    assert all('first-instance' not in str(c) for c in calls)


def test_token_url_is_not_handed_to_a_foreign_listener(home, monkeypatch):
    _write_claim(home, {'pid': 4242, 'url': LIVE_URL})
    opened, served = [], []
    calls = []
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    _tcp_open(monkeypatch)
    _fake_listener(monkeypatch, 200, b'<html>not archeus</html>', calls)
    monkeypatch.setattr(gui.webbrowser, 'open', lambda u, *a, **k: opened.append(u) or True)
    monkeypatch.setattr(gui, '_serve_gui', lambda *a: served.append(a) or 0)

    assert gui.run_gui(open_browser=False) == 0

    assert opened == []
    assert len(served) == 1


def test_both_holder_checks_read_one_verdict(home, monkeypatch):
    seen = []
    real = gui._holder_verdict
    monkeypatch.setattr(gui, '_holder_verdict',
                        lambda rec, path: seen.append(rec) or real(rec, path))
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: None)
    monkeypatch.setattr(gui, '_answers', lambda url, *a: False)
    rec = {'pid': 4242, 'url': LIVE_URL}

    assert gui._holder_verdict(rec, home) != 'gone'
    assert gui._holder_gone(rec) is True
    assert len(seen) >= 2


@pytest.mark.parametrize('pid_alive, url, answers, gone, may_be_live', [
    (False, LIVE_URL, True, True, False),
    (True, LIVE_URL, True, False, True),
    (True, None, None, False, True),
    (False, None, None, True, False),
])
def test_decisive_records_get_the_same_answer_from_both_checks(
        home, monkeypatch, pid_alive, url, answers, gone, may_be_live):
    rec = {'pid': 4242}
    if url:
        rec['url'] = url
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: pid_alive)
    monkeypatch.setattr(gui, '_answers', lambda u, *a: bool(answers))

    assert (gui._holder_verdict(rec, home) != 'gone') is may_be_live
    if url:
        assert gui._holder_gone(rec) is gone


def test_dead_holder_is_taken_over_without_the_gap(home, monkeypatch):
    _write_claim(home, {'pid': 4242, 'url': LIVE_URL})
    served = []
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: False)
    monkeypatch.setattr(gui, '_answers', lambda url, *a: False)
    monkeypatch.setattr(gui, '_serve_gui', lambda *a: served.append(a) or 0)
    slept = []
    monkeypatch.setattr(gui.time, 'sleep', lambda s: slept.append(s))

    assert gui.run_gui(open_browser=False) == 0

    assert slept == []
    assert len(served) == 1


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: the qt branch treats every OSError from run_desktop as a bind failure; '
    'test_fyq1325 pins a plain OSError from a stubbed make_server as the bind path. '
    'Recommend make_server raise a typed bind error and that pin move to it.'))
def test_owner_qt_shell_non_bind_oserror_propagates(home, monkeypatch):
    from claude_sessions import gui_qt
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': 'qt'})

    def disk_full():
        raise OSError('disk full')
    monkeypatch.setattr(gui_qt, 'run_desktop', disk_full)

    with pytest.raises(OSError, match='disk full'):
        gui.run_gui(open_browser=False)
