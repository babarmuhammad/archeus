"""fyq1554 (P24 fix, Qwen T-2751 / T-2752 triage): the GUI single-instance claim in
claude_sessions/gui.py. One red test per row a to i. Fakes and temp folders only: no
window, no listener, no real home, no network.
"""
import json
import os
import types

import pytest

from claude_sessions import gui

LIVE_URL = 'http://127.0.0.1:5555/?k=first-instance'


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = str(tmp_path / 'gui.claim')
    monkeypatch.setattr(gui, '_claim_path', lambda: path)
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': 'browser'})
    monkeypatch.setattr(gui, '_PROBE_GAP_S', 0.0)
    monkeypatch.setattr(gui, '_CLAIM_WAIT_S', 0.0)
    return path


@pytest.fixture
def served(monkeypatch):
    seen = []
    monkeypatch.setattr(gui, '_serve_gui', lambda *a: seen.append(a) or 0)
    return seen


def _write(path, text, age_s=0):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    if age_s:
        old = os.path.getmtime(path) - age_s
        os.utime(path, (old, old))


# row a: a young empty claim is a holder still writing it, waited on; an old one is refused
def test_a_young_empty_claim_is_taken_as_a_claim_in_progress(home):
    _write(home, '')

    assert gui._take_claim(home) == {}
    assert os.path.exists(home)


def test_a_double_launch_loser_reading_a_young_empty_claim_exits_0(home, served, capsys):
    _write(home, '')

    assert gui.run_gui(open_browser=False) == 0
    assert served == []
    assert 'already running' in capsys.readouterr().out


def test_an_old_empty_claim_is_still_refused_and_kept(home, served, capsys):
    _write(home, '', age_s=3600)    # Q156: refused, never removed here

    assert gui.run_gui(open_browser=False) == 1
    assert served == []
    assert os.path.exists(home)
    assert home in capsys.readouterr().err


# row b: an OSError creating or writing the claim is one refusal, and no 0-byte file is left
def test_a_create_oserror_returns_1_with_one_message(home, served, monkeypatch, capsys):
    def denied(*a, **k):
        raise PermissionError(13, 'Permission denied')
    monkeypatch.setattr(gui.os, 'open', denied)

    assert gui.run_gui(open_browser=False) == 1
    assert served == []
    assert 'cannot create claim' in capsys.readouterr().err


def test_a_write_oserror_returns_1_and_removes_the_file_it_created(home, served, monkeypatch,
                                                                    capsys):
    def full_disk(fd, *a, **k):
        os.close(fd)
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(gui.os, 'fdopen', full_disk)

    assert gui.run_gui(open_browser=False) == 1
    assert served == []
    assert not os.path.exists(home)
    assert 'No space left on device' in capsys.readouterr().err


# row c: the 'safe to delete' sentence is never given to a claim whose pid is alive
def test_a_live_holder_with_a_malformed_url_never_gets_the_safe_to_delete_sentence(
        home, served, monkeypatch, capsys):
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    _write(home, json.dumps({'pid': 4242, 'url': 5555}), age_s=7200)

    assert gui.run_gui(open_browser=False) == 1
    err = capsys.readouterr().err
    assert home in err
    assert 'safe to delete' not in err


# row d: the third probe waits a gap after the second; a holder with no pid and no url
# and no stat is not gone and does not raise
def test_the_third_probe_comes_after_a_gap_following_the_second(monkeypatch):
    events = []
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui.time, 'sleep', lambda s: events.append('sleep'))

    def refuses(url, *a):
        events.append('probe')
        return False
    monkeypatch.setattr(gui, '_answers', refuses)

    gui._holder_gone({'pid': 4242, 'url': LIVE_URL})

    assert events == ['probe', 'sleep', 'probe', 'sleep', 'probe']


def test_a_holder_with_no_pid_and_unknown_liveness_is_not_gone_and_does_not_raise(monkeypatch):
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: None)

    assert gui._holder_gone({'pid': None}) is False


# row e: a pid-less claim is not judged gone at any age; a young one is kept
def test_a_young_pid_less_claim_is_kept_not_unlinked(home):
    _write(home, '{}')

    assert gui._take_claim(home) == {}
    with open(home, encoding='utf-8') as f:
        assert json.load(f) == {}


# row f: the probe timeout is read at call time, not bound at definition time
def test_answers_reads_the_probe_timeout_at_call_time(monkeypatch):
    seen = []

    class FakeConn:
        def __init__(self, host, port, timeout=None):
            seen.append(timeout)
            raise OSError('refused')
    monkeypatch.setattr('http.client.HTTPConnection', FakeConn)
    monkeypatch.setattr(gui, '_PROBE_TIMEOUT_S', 0.123)

    assert gui._answers(LIVE_URL) is False
    assert seen == [0.123]


# row g: the second take after an eviction says what happened, not 'nothing evicted'
def test_the_second_take_after_an_eviction_does_not_say_nothing_was_evicted(
        home, served, monkeypatch, capsys):
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_answers', lambda url, *a: False)
    _write(home, json.dumps({'pid': 4242, 'url': LIVE_URL}))
    monkeypatch.setattr(gui, '_holder_gone', lambda holder: True)

    def evict_and_another_claim_takes_its_place(path, holder):
        _write(path, '{not json', age_s=3600)
    monkeypatch.setattr(gui, '_evict', evict_and_another_claim_takes_its_place)

    assert gui.run_gui(open_browser=False) == 1
    err = capsys.readouterr().err
    assert 'nothing evicted' not in err
    assert 'evicted' in err


# row h: _answers accepts the same hosts as _url_ok: 127.0.0.1 only
def test_answers_refuses_localhost_as_url_ok_does(monkeypatch):
    class Archeus403:
        def __init__(self, *a, **k):
            pass

        def request(self, *a):
            pass

        def getresponse(self):
            return types.SimpleNamespace(
                status=403, read=lambda n: b'{"error": "missing or bad token"}')

        def close(self):
            pass
    monkeypatch.setattr('http.client.HTTPConnection', Archeus403)
    url = 'http://localhost:5555/?k=first-instance'

    assert gui._url_ok(url) is False
    assert gui._answers(url) is False


# row i: the wait loop checks _url_ok before it opens the url a holder published
def test_the_wait_loop_does_not_open_a_url_that_fails_url_ok(home, served, monkeypatch, capsys):
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_answers', lambda url, *a: True)
    monkeypatch.setattr(gui, '_CLAIM_WAIT_S', 2.0)
    opened = []
    monkeypatch.setattr(gui.webbrowser, 'open', lambda u, *a, **k: opened.append(u) or True)
    _write(home, json.dumps({'pid': 4242}))

    def holder_publishes_a_url_without_a_port(_seconds):
        _write(home, json.dumps({'pid': 4242, 'url': 'http://127.0.0.1/?k=first-instance'}))
    monkeypatch.setattr(gui.time, 'sleep', holder_publishes_a_url_without_a_port)

    assert gui.run_gui(open_browser=True) == 0
    assert opened == []
