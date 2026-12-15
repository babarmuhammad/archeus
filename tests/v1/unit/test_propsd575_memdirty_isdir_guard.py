"""T-3466 · probes for the missing `os.path.isdir(cwd)` guard in memdirty_hook (P20).

Source slice: claude_sessions/memdirty_hook.py lines 55-101 (`record` at :55-79,
`main` at :82-101); sibling reference claude_sessions/logbash_hook.py:80 and :92,
which both refuse a payload cwd that is not a directory before touching it.

The defect: memdirty_hook.py:97 takes `cwd` straight out of hook stdin
(`cwd = data.get('cwd') or os.getcwd()`) and hands it to `record(cwd, path)` at
:98/:101. `record` derives the log path from that same cwd (`dirty_log_path(cwd)`
at :60) and then calls `os.makedirs(os.path.dirname(p), exist_ok=True)` at :73,
so a forged stdin payload creates `<cwd>/.archeus/memory/` at an attacker-chosen
location. The containment test at :65-68 cannot save it: root and target are both
derived from the same attacker-supplied cwd, so it always passes. There is no
`os.path.isdir(cwd)` check anywhere in this file.

Probes, each docstring names the lines it leans on:
 1. memdirty_hook.py:97-98, :73      a nonexistent cwd from stdin creates nothing (red before the fix)
 2. memdirty_hook.py:97, :73-76      a real cwd still records one dirty-log line (keeper, green)
 3. memdirty_hook.py:100             a non-string cwd returns 0 and creates nothing (keeper, green)
 4. memdirty_hook.py:97              `"cwd": null` falls back to os.getcwd(); it never reaches :100

Seams: `sys.stdin` is a UTF-8 TextIOWrapper over BytesIO and `memdirty_hook.main()`
runs in process. HOME, USERPROFILE, CLAUDE_CONFIG_DIR, ARCHEUS_HOME and
config.settings_file point under tmp_path, and ARCHEUS_EXECUTION_ID is cleared so
the P0.5 guard at :86 does not short-circuit the probe. Every path the hook can
write is under tmp_path. No subprocess, no thread, no socket, no real home, no
network, no dependency beyond pytest.

— Qwen
"""

import io
import json
import os
import sys

import pytest

from claude_sessions import config, memdirty_hook, memory


@pytest.fixture(autouse=True)
def _isolated_roots(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg' / '.claude'))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'archeus' / 'settings.json'))


def _feed(monkeypatch, payload):
    """Hook stdin: `read_stdin_json` (hookrules.py:50-54) reads stream.buffer."""
    raw = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8'))


def _payload(cwd, file_path='main.py'):
    return {'hook_event_name': 'PostToolUse', 'cwd': cwd,
            'tool_input': {'file_path': file_path}}


def _tree(root):
    """Every path under root, for a 'nothing was created here' assertion."""
    if not os.path.isdir(root):
        return set()
    found = set()
    for dirpath, dirnames, filenames in os.walk(root):
        for name in list(dirnames) + list(filenames):
            found.add(os.path.join(dirpath, name))
    return found


# ── 1. the probe: a forged cwd is never created on disk ─────────────

def test_a_nonexistent_cwd_from_stdin_creates_no_project_directory(tmp_path, monkeypatch):
    """memdirty_hook.py:97 takes cwd from stdin; :73 makedirs(dirname(p)) builds it.

    `fake_cwd` does not exist before the call. The containment test at :65-68
    passes because both root and target are derived from that same cwd, so the
    payload reaches `os.makedirs` at :73 and `<fake_cwd>/.archeus/memory/` is
    materialised by the hook.
    """
    fake_cwd = str(tmp_path / 'nonexistent-project')
    assert not os.path.isdir(fake_cwd)                      # the payload is forged
    assert memory.dirty_log_path(fake_cwd) == os.path.join(
        fake_cwd, '.archeus', 'memory', 'dirty.log')        # what :73 would create
    _feed(monkeypatch, _payload(fake_cwd))
    assert memdirty_hook.main() == 0                        # a hook never blocks
    assert not os.path.isdir(os.path.join(fake_cwd, '.archeus', 'memory'))
    assert not os.path.isdir(fake_cwd)


# ── 2. keeper: a real cwd still records ─────────────────────────────────

def test_a_real_cwd_still_records_one_dirty_log_line(tmp_path, monkeypatch):
    """memdirty_hook.py:97, :65-68 containment, :73-76 append — the harness works."""
    real_cwd = tmp_path / 'realproject'
    real_cwd.mkdir()
    (real_cwd / 'main.py').write_text('print("hi")\n', encoding='utf-8')
    log = real_cwd / '.archeus' / 'memory' / 'dirty.log'
    assert not log.exists()
    _feed(monkeypatch, _payload(str(real_cwd), 'main.py'))
    assert memdirty_hook.main() == 0
    assert log.is_file()
    assert log.read_text(encoding='utf-8').splitlines() == [
        os.path.join(str(real_cwd), 'main.py')]


def test_a_real_cwd_refuses_a_path_that_escapes_it(tmp_path, monkeypatch):
    """memdirty_hook.py:65-68: the containment test does its job for a real cwd."""
    real_cwd = tmp_path / 'realproject'
    real_cwd.mkdir()
    log = real_cwd / '.archeus' / 'memory' / 'dirty.log'
    _feed(monkeypatch, _payload(str(real_cwd), '../outside.py'))
    assert memdirty_hook.main() == 0
    assert not log.exists()


# ── 3. keeper: a non-string cwd is refused by the isinstance guard ──────

@pytest.mark.parametrize('cwd', [42, 3.5, True, ['proj'], {'p': 'proj'}, {'a': 1}])
def test_a_cwd_that_is_not_a_string_records_nothing(tmp_path, monkeypatch, cwd):
    """memdirty_hook.py:100 — `not isinstance(cwd, str)` returns 0 before record()."""
    before = _tree(str(tmp_path))
    _feed(monkeypatch, _payload(cwd))
    assert memdirty_hook.main() == 0
    assert _tree(str(tmp_path)) == before


def test_a_null_cwd_falls_back_to_getcwd_and_never_reaches_the_guard(tmp_path, monkeypatch):
    """memdirty_hook.py:97: `data.get('cwd') or os.getcwd()` — `None` is replaced first.

    Pinning this separately because the `isinstance(cwd, str)` check at :100 does
    NOT see a null cwd: :97 has already substituted the process working directory.
    The fallback is a real directory, so the entry is recorded inside it. Nothing
    here writes outside tmp_path — the process cwd is moved under tmp_path first.
    """
    real_cwd = tmp_path / 'fallback-project'
    real_cwd.mkdir()
    monkeypatch.chdir(real_cwd)
    _feed(monkeypatch, _payload(None))
    assert memdirty_hook.main() == 0
    log = real_cwd / '.archeus' / 'memory' / 'dirty.log'
    assert log.is_file()                     # recorded under the fallback cwd, not tmp_path
    assert log.read_text(encoding='utf-8').splitlines() == [
        os.path.join(str(real_cwd), 'main.py')]
