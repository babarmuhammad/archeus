"""Strict probes for the r52 defect hunt over the process primitives.

Each probe is a strict xfail: it fails today for the reason in its name and flips
to a plain pass when the one-guard fix lands in its own commit.
"""

import subprocess
import sys

import pytest

from claude_sessions import llmcall, proc, term


def _write(path, text):
    path.write_text(text, encoding='ascii')
    return str(path)


@pytest.mark.skipif(not proc.WINDOWS, reason="cmd.exe shims exist on Windows only")
@pytest.mark.xfail(strict=True, reason="proc.run passes cmd metacharacters in an argument to a .cmd shim, "
                                       "so cmd.exe runs the text after the & as a second command")
def test_run_refuses_cmd_metacharacters_for_a_cmd_shim(tmp_path):
    # no space in the attack word: list2cmdline quotes a word with a space, and
    # inside quotes cmd does not split on the &
    marker = 'ran-by-shim.txt'
    shim = _write(tmp_path / 'fakecli.cmd', '@echo off\r\nexit /b 0\r\n')
    evil = 'x' + '&' + 'ver>' + marker
    proc.run([shim, 'mcp', 'get', evil], cwd=str(tmp_path), timeout=20)
    assert not (tmp_path / marker).exists(), 'cmd.exe ran the second command from the argument'


@pytest.mark.skipif(not proc.WINDOWS, reason="taskkill tree semantics are Windows-only")
@pytest.mark.xfail(strict=True, reason="run_capped stops only the direct child when the output is cut, "
                                       "so a grandchild keeps running")
def test_cut_output_stops_the_grandchild_as_well(tmp_path):
    pidfile = tmp_path / 'grandchild.pid'
    script = (
        "import subprocess, sys, time\n"
        "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "with open(%r, 'w') as f:\n"
        "    f.write(str(g.pid))\n"
        "sys.stdout.write('x' * 100000)\n"
        "sys.stdout.flush()\n"
        "time.sleep(60)\n"
    ) % str(pidfile)
    try:
        r = proc.run_capped([sys.executable, '-c', script], timeout=30, max_bytes=1000)
        assert r.cut is True
        grandchild = int(pidfile.read_text())
        assert not proc.pid_alive(grandchild), 'the grandchild is still running after the cut'
    finally:
        if pidfile.exists():
            subprocess.run(['taskkill', '/F', '/T', '/PID', pidfile.read_text()],
                           capture_output=True)


@pytest.mark.xfail(strict=True, reason="run_headless leaves the child's pipes open and its Popen unreaped "
                                       "after a timeout")
def test_timeout_reaps_the_headless_child_and_closes_its_pipes(monkeypatch):
    from claude_sessions import events
    seen = []
    real_popen = subprocess.Popen

    def spy(*a, **k):
        p = real_popen(*a, **k)
        seen.append(p)
        return p

    monkeypatch.setattr(llmcall.subprocess, 'Popen', spy)
    monkeypatch.setattr(events, 'record', lambda *a, **k: None)
    r = llmcall.run_headless([sys.executable, '-c', 'import time; time.sleep(30)'], timeout=1)
    assert r.timed_out is True
    p = seen[0]
    assert p.stdout.closed and p.returncode is not None, \
        'the pipes are still open and the child is not reaped after the timeout'


@pytest.mark.xfail(strict=True, reason="term drops the byte that follows a bare Escape, so Esc then a letter "
                                       "loses the letter")
def test_a_letter_after_a_bare_escape_is_not_lost(monkeypatch):
    stream = [b'\x1b', b'q']
    monkeypatch.setattr(term, 'BACKEND', 'posix')
    monkeypatch.setattr(term, 'getch', lambda: stream.pop(0) if stream else b'')
    monkeypatch.setattr(term, '_getch_timeout', lambda seconds: stream.pop(0) if stream else b'')
    assert term.key_event() == ('esc',)
    assert term.key_event() == ('char', 'q'), 'the letter typed after Esc was consumed and never reported'
