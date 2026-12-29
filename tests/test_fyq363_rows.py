"""fyq363 audit rows: each test fails on the defect its row names. The tools are loaded
from their files; nothing reaches a socket, a real config dir or a real CLI."""

import importlib.util
import io
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TOOLS))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gen_ui = _load('gen_ui')
gen_tour = _load('gen_tour')
indexnow = _load('indexnow')
drift = _load('claude_tool_drift')
mutate_p18 = _load('mutate_p18')

from archeus.cli.tui import app as tui_app  # noqa: E402


# tools/gen_ui.py: unique staging names, cleanup on every failure path (2306-1, -2, -4, -5)

def test_gen_ui_keeps_a_foreign_file_at_the_old_tmp_name(monkeypatch, tmp_path):
    monkeypatch.setattr(gen_ui, 'ROOT', str(tmp_path))
    target = tmp_path / 'out' / 'a.css'
    target.parent.mkdir()
    foreign = tmp_path / 'out' / 'a.css.tmp'
    foreign.write_text('another run', encoding='utf-8')
    monkeypatch.setattr(gen_ui, 'outputs', lambda: ({str(target): 'body\n'}, []))
    assert gen_ui.main([]) == 0
    assert target.read_text(encoding='utf-8') == 'body\n'
    assert foreign.read_text(encoding='utf-8') == 'another run'


def test_gen_ui_a_failed_replace_stops_and_discards_the_rest(monkeypatch, tmp_path):
    monkeypatch.setattr(gen_ui, 'ROOT', str(tmp_path))
    first, second = tmp_path / 'a.txt', tmp_path / 'b.txt'
    monkeypatch.setattr(gen_ui, 'outputs', lambda: ({str(first): 'x', str(second): 'y'}, []))
    real_replace, calls = os.replace, []

    def flaky(src, dst):
        calls.append(dst)
        if len(calls) == 2:
            raise OSError('locked')
        return real_replace(src, dst)
    monkeypatch.setattr(gen_ui.os, 'replace', flaky)
    assert gen_ui.main([]) == 1
    assert list(tmp_path.glob('*.tmp')) == []


def test_gen_ui_an_encode_error_leaves_no_staged_file(monkeypatch, tmp_path):
    monkeypatch.setattr(gen_ui, 'ROOT', str(tmp_path))
    good, bad = tmp_path / 'a.txt', tmp_path / 'b.txt'
    monkeypatch.setattr(gen_ui, 'outputs', lambda: ({str(good): 'ok', str(bad): '\ud800'}, []))
    assert gen_ui.main([]) == 1
    assert list(tmp_path.iterdir()) == []


def test_gen_ui_a_failed_remove_during_cleanup_still_returns_1(monkeypatch, tmp_path):
    monkeypatch.setattr(gen_ui, 'ROOT', str(tmp_path))
    good, bad = tmp_path / 'a.txt', tmp_path / 'b.txt'
    monkeypatch.setattr(gen_ui, 'outputs', lambda: ({str(good): 'ok', str(bad): '\ud800'}, []))

    def refuse(path):
        raise OSError('busy')
    monkeypatch.setattr(gen_ui.os, 'remove', refuse)
    assert gen_ui.main([]) == 1


# tools/gen_tour.py: unique staging name, cleanup on an interrupt (2308-F4)

def test_gen_tour_keeps_a_foreign_file_at_the_old_tmp_name(monkeypatch, tmp_path):
    out, foreign = tmp_path / 'tour.ts', tmp_path / 'tour.ts.tmp'
    foreign.write_text('other run', encoding='utf-8')
    monkeypatch.setattr(gen_tour, 'OUT', str(out))
    monkeypatch.setattr(gen_tour, 'render', lambda: 'body\n')
    assert gen_tour.main([]) == 0
    assert out.read_text(encoding='utf-8') == 'body\n'
    assert foreign.read_text(encoding='utf-8') == 'other run'


def test_gen_tour_a_keyboard_interrupt_leaves_no_staged_file(monkeypatch, tmp_path):
    monkeypatch.setattr(gen_tour, 'OUT', str(tmp_path / 'tour.ts'))
    monkeypatch.setattr(gen_tour, 'render', lambda: 'body\n')

    def interrupted(src, dst):
        raise KeyboardInterrupt
    monkeypatch.setattr(gen_tour.os, 'replace', interrupted)
    with pytest.raises(KeyboardInterrupt):
        gen_tour.main([])
    assert list(tmp_path.iterdir()) == []


# tools/indexnow.py: a sitemap loc left out is counted and reported (2306-7)

def test_indexnow_reports_each_loc_it_leaves_out(monkeypatch, capsys):
    xml = ('<loc>https://h.example/a</loc><loc>http://h.example/b</loc>'
           '<loc>//h.example/c</loc>')
    monkeypatch.setattr(indexnow, '_get', lambda url: xml)
    assert indexnow.urls_for('h.example') == ['https://h.example/a']
    assert '2 <loc> left out' in capsys.readouterr().err


# tools/claude_tool_drift.py (2308-F5, -F6, -F7, -F8)

def test_child_env_does_not_inherit_a_lowercase_or_drive_home(monkeypatch):
    monkeypatch.setattr(drift.os, 'environ', {
        'PATH': '/bin', 'TMP': '/tmp', 'home': '/real/home', 'USERPROFILE': '/real/home',
        'HOMEDRIVE': 'C:', 'HOMEPATH': '\\real\\home'})
    env = drift._env('/sandbox', 1234)
    assert env['HOME'] == '/sandbox' and env['USERPROFILE'] == '/sandbox'
    assert 'home' not in env
    assert 'HOMEDRIVE' not in env and 'HOMEPATH' not in env
    assert env['PATH'] == '/bin' and env['TMP'] == '/sandbox'


def test_a_stderr_that_never_closes_refuses_the_run(monkeypatch):
    release = threading.Event()

    class Stderr:
        def __iter__(self):
            release.wait(10)
            return iter(())

        def close(self):
            pass

    class Stdout(list):
        def close(self):
            pass

    init = b'{"type":"system","subtype":"init","tools":[]}\n'
    fake = SimpleNamespace(pid=4321, stdin=io.BytesIO(), stdout=Stdout([init]), stderr=Stderr())
    monkeypatch.setattr(drift.subprocess, 'Popen', lambda *a, **kw: fake)
    monkeypatch.setattr(drift.proc, 'kill_tree', lambda p: None)
    monkeypatch.setattr(drift.proc, 'terminate_tree', lambda p, group=None: None)
    try:
        assert drift._init('claude', 'home', [], 1) is None
    finally:
        release.set()


def test_a_relative_home_reaches_the_child_as_an_absolute_path(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    seen = []
    monkeypatch.setattr(drift.subprocess, 'run',
                        lambda *a, **kw: SimpleNamespace(stdout='2.0.1 (Claude Code)\n'))
    monkeypatch.setattr(drift, '_init', lambda exe, home, extra, port, refusals=None: seen.append(home))
    drift.check('cfg', exe='claude')
    assert seen and set(seen) == {os.path.abspath(str(tmp_path / 'cfg'))}


# archeus/cli/tui/app.py: a SIGTERM during teardown does not cut the restore short

class _Signals:
    SIGTERM, SIG_DFL, SIG_IGN = 15, 0, 1

    def __init__(self):
        self.handler = self.SIG_DFL

    def signal(self, num, handler):
        previous, self.handler = self.handler, handler
        return previous

    def deliver(self):
        if callable(self.handler):
            self.handler(self.SIGTERM, None)


@pytest.fixture
def posix(monkeypatch):
    monkeypatch.setattr(tui_app.sys, 'platform', 'linux')


def test_a_sigterm_in_the_loop_quits_and_the_handler_is_given_back(posix):
    sig = _Signals()
    with pytest.raises(SystemExit):
        with tui_app._sigterm_quits(sig=sig):
            sig.deliver()
    assert sig.handler == sig.SIG_DFL


def test_a_sigterm_during_teardown_does_not_cut_it_short(posix):
    sig = _Signals()
    with tui_app._sigterm_quits(sig=sig) as quiet:
        quiet()
        sig.deliver()
    assert sig.handler == sig.SIG_DFL


# tools/mutate_p18.py: only a test failure (exit 1) counts as a kill (2312-F11)

@pytest.mark.parametrize('code, killed', [(1, True), (2, False), (5, False)])
def test_a_mutant_is_killed_only_by_a_test_failure(monkeypatch, code, killed):
    monkeypatch.setattr(mutate_p18, 'MUTATIONS', [('X1', 'a mutant', [], ['t.py::a'])])
    results = iter([(0, ''), (code, 'collection error')])
    monkeypatch.setattr(mutate_p18, '_run', lambda tests, fail_fast=True: next(results))
    monkeypatch.setattr(mutate_p18, '_needs_build', lambda tests: False)
    assert mutate_p18._suite([]) == (0 if killed else 1)
