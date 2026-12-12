"""pv20-fyq1494 (P24 fix, owner answer Q150): a GUI claim that proves neither a live nor a
gone holder is never evicted. An unreadable or unstatable claim and a malformed claim url
are refused with a message naming the claim file; a busy holder that misses two probes
is probed a third time with a longer timeout before it is judged gone. Fakes and temp
homes only: no window, no listener, no real home.
"""
import json
import logging
import os

import pytest

from claude_sessions import gui

LIVE_URL = 'http://127.0.0.1:5555/?k=first-instance'
NORMAL_TIMEOUT = 0.5


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': 'browser'})
    monkeypatch.setattr('claude_sessions.gui_api.start_auto_memory_scheduler', lambda: None)
    os.makedirs(os.path.dirname(gui._claim_path()), exist_ok=True)
    monkeypatch.setattr(gui, '_PROBE_GAP_S', 0.0)
    monkeypatch.setattr(gui, '_CLAIM_WAIT_S', 0.0)
    return gui._claim_path()


@pytest.fixture
def served(monkeypatch):
    seen = []
    monkeypatch.setattr(gui, '_serve_gui', lambda *a: seen.append(a) or 0)
    return seen


def _write_claim_text(path, text, age_s=0):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    if age_s:
        old = os.path.getmtime(path) - age_s
        os.utime(path, (old, old))


@pytest.mark.parametrize('age_s', [0, 3600], ids=['young', 'old'])
def test_unreadable_claim_refuses_to_start_and_is_kept(home, served, monkeypatch, caplog,
                                                       capsys, age_s):
    _write_claim_text(home, '{not json', age_s)

    with caplog.at_level(logging.WARNING):
        rc = gui.run_gui(open_browser=False)

    assert rc != 0
    assert served == []
    assert os.path.exists(home)
    assert home in capsys.readouterr().err
    assert any(home in r.getMessage() for r in caplog.records)


HINT = 'safe to delete'


def test_old_garbled_claim_prints_the_safe_to_delete_hint_and_is_kept(home, served, capsys):
    _write_claim_text(home, '{not json', age_s=7200)

    rc = gui.run_gui(open_browser=False)

    assert rc != 0
    assert served == []
    assert os.path.exists(home)
    err = capsys.readouterr().err
    assert HINT in err
    assert home in err


def test_young_garbled_claim_prints_no_hint(home, served, capsys):
    _write_claim_text(home, '{not json', age_s=600)

    rc = gui.run_gui(open_browser=False)

    assert rc != 0
    assert served == []
    assert os.path.exists(home)
    assert HINT not in capsys.readouterr().err


def test_old_malformed_claim_url_of_a_live_holder_prints_no_safe_to_delete_hint(
        home, served, monkeypatch, capsys):
    # fyq1554 row c: a live pid is never told its claim is safe to delete
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    _write_claim_text(home, json.dumps({'pid': 4242, 'url': 5555}), age_s=7200)

    rc = gui.run_gui(open_browser=False)

    assert rc != 0
    assert served == []
    assert os.path.exists(home)
    assert HINT not in capsys.readouterr().err


def test_claim_that_cannot_be_stat_refuses_to_start_and_is_kept(home, served, monkeypatch,
                                                                capsys):
    _write_claim_text(home, json.dumps({'pid': 4242}))
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: None)

    def no_stat(path):
        raise OSError('cannot stat')
    monkeypatch.setattr(gui.os.path, 'getmtime', no_stat)

    rc = gui.run_gui(open_browser=False)

    assert rc != 0
    assert served == []
    assert os.path.exists(home)
    assert home in capsys.readouterr().err


@pytest.mark.parametrize('url', [5555, None, ['http://127.0.0.1:5555/'],
                                 'http://127.0.0.1:99999/?k=a', 'http://127.0.0.1:abc/?k=a',
                                 'garbage', 'ftp://127.0.0.1:5555/', 'http://example.com:5555/',
                                 'http://127.0.0.1/?k=a'],
                         ids=['int', 'null', 'list', 'port-out-of-range', 'port-not-number',
                              'no-scheme', 'not-http', 'not-loopback', 'no-port'])
def test_malformed_claim_url_refuses_and_never_evicts_a_live_holder(home, served, monkeypatch,
                                                                    capsys, url):
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    _write_claim_text(home, json.dumps({'pid': 4242, 'url': url}))

    rc = gui.run_gui(open_browser=False)

    assert rc != 0
    assert served == []
    assert os.path.exists(home)
    assert home in capsys.readouterr().err


def test_busy_holder_that_misses_two_probes_is_probed_a_third_time(home, served, monkeypatch):
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    _write_claim_text(home, json.dumps({'pid': 4242, 'url': LIVE_URL}))
    timeouts = []

    def busy_then_answers(url, timeout=NORMAL_TIMEOUT):
        timeouts.append(timeout)
        return timeout > NORMAL_TIMEOUT
    monkeypatch.setattr(gui, '_answers', busy_then_answers)

    gui.run_gui(open_browser=False)

    assert max(timeouts) >= 3 * NORMAL_TIMEOUT
    assert served == []
    assert os.path.exists(home)
