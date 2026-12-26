import os
import subprocess
import sys
from pathlib import Path

import pytest

from claude_sessions import mcp, proc

ROOT = Path(__file__).resolve().parent.parent
APP_JS = ROOT / 'claude_sessions' / 'web' / 'app.js'


def _child(code):
    """Run *code* in a fresh interpreter: import-time threads and spawns show up there
    and nowhere else. Popen and Thread.start are recorded, Popen fails, nothing runs."""
    head = (
        'import subprocess, threading\n'
        'spawned = []\n'
        'def _no_popen(*a, **k):\n'
        '    spawned.append(("popen", a)); raise OSError("fake")\n'
        'subprocess.Popen = _no_popen\n'
        'threading.Thread.start = lambda self, *a, **k: spawned.append(("thread", self.name))\n'
        'import sys; sys.path.insert(0, %r)\n' % str(ROOT))
    out = subprocess.run([sys.executable, '-I', '-c', head + code], capture_output=True,
                         text=True, timeout=120, cwd=str(ROOT))
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_importing_mcp_starts_no_thread_and_spawns_nothing():
    assert _child('import claude_sessions.mcp\nprint(len(spawned))') == '0'


def test_first_status_read_starts_one_background_probe():
    code = ('import claude_sessions.mcp as m\n'
            'm.mcp_status_line(); m.mcp_status_line()\n'
            'print(len([s for s in spawned if s[0] == "thread"]))')
    assert _child(code) == '1'


def test_status_probe_runs_with_an_explicit_cwd(monkeypatch):
    seen = {}

    class Done:
        stdout = 'alpha: stdio - ✔ Connected\n'
        stderr = ''

    def fake_run(args, **kw):
        seen.update(kw)
        return Done()

    monkeypatch.setattr(mcp, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(proc, 'run', fake_run)
    assert mcp.get_mcp_status(refresh=True) == [('alpha', 'ok')]
    assert seen.get('cwd') == os.getcwd(), 'the probe must run where mcp_cli adds run'


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: redact joins a wrapped sk- token with a following plain word on the next line, '
    'so the `Environment:` header word is masked. Any fix that keeps that word would also leave '
    'a wrapped key tail (a plain word) unmasked. Recommendation: keep the over-mask and close '
    'as won\'t-fix; display only.'))
def test_header_after_an_sk_token_line_survives():
    from archeus.core.redact import redact
    out = redact('key sk-abcdefghij1234\nEnvironment: prod\nNext: ok')
    assert 'Environment: prod' in out


def test_mcp_pick_race_guard_compares_the_whole_name():
    src = APP_JS.read_text(encoding='utf-8')
    assert 'startsWith(x.name)' not in src
    assert "firstChild.textContent.trim()===x.name" in src
