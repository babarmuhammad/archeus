"""T-3497 · claude_sessions/notify.py `_ps_toast` must never name a program the
working directory can resolve.

notify.py:77-78 built argv[0] with `os.environ.get('SystemRoot', 'C:\\\\Windows')`,
and `.get(k, default)` answers only for a MISSING key: a SystemRoot that is
present but empty, blank, relative or drive-less yields a RELATIVE argv[0], and
`subprocess.Popen` resolves a relative program against the working directory —
where a checkout, a hook or a harness could have planted
`System32\\WindowsPowerShell\\v1.0\\powershell.exe`. With stdout/stderr devnulled
and the window hidden (notify.py:112-113) the substitution is invisible: `send()`
reports True as if the real PowerShell had run.

The guard is the one the house already settled on twice:
`archeus/infra/paths.py:31-38` (`is_absolute`: absolute AND on Windows with a
drive or UNC share) and `claude_sessions/ui.py:1064-1067` (`_fully_qualified`).
It decides with `ntpath`, imported at module level like
`archeus/node/appcontainer_spec.py:6`, because the answer must not depend on the
host: `ntpath.isabs('\\\\x')` is True on 3.10 and False on 3.13 (pinned in
tests/v1/unit/test_fix_p_sessions_cwd.py:39-45), and plain `os.path.isabs` on a
Linux runner would refuse even the healthy default `C:\\\\Windows\\\\...`. The
drive requirement is what catches the bare-`\\\\` form; `isabs` alone does not.

Refusing is the right outcome, not repairing the default: `command()`'s docstring
at notify.py:84 says "or None when there is nothing to run", and `send()` already
turns that into False at its `if not argv:` (notify.py:110-111). Silently
substituting `C:\\\\Windows` for a value the operator DID set would toast from the
wrong drive on a machine that installed Windows elsewhere.

Every probe sets `SystemRoot` explicitly or deletes it — none reads the ambient
value — and every bad value is a literal, never a tmp_path value: `os.path.join`
and `ntpath.splitdrive` are host grammar, and this card's whole point is a
host-independent answer. The rig is the `spawned` fixture of
tests/v1/unit/test_gaps27_cs_notify_a.py:30-38 plus `monkeypatch.chdir(tmp_path)`
so a relative program really would resolve somewhere. No real Popen runs anywhere.
"""

import ntpath
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

from claude_sessions import config, notify, proc


@pytest.fixture
def spawned(monkeypatch, tmp_path):
    """Capture what would have been spawned, with the switches left ON.

    Same shape as tests/v1/unit/test_gaps27_cs_notify_a.py:30-38: the suite
    switch deleted, the settings file pointed at a non-existent file under
    tmp_path so `enabled()` stays True through the defaults of the never-raises
    loader, `proc.WINDOWS` forced, `notify.subprocess.Popen` recorded into a
    list. The chdir is this card's addition: a relative argv[0] must be proven
    to resolve against somewhere real, not against a directory nobody controls.
    """
    monkeypatch.delenv('ARCHEUS_NO_NOTIFY', raising=False)
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.chdir(tmp_path)
    calls = []
    monkeypatch.setattr(notify.subprocess, 'Popen',
                        lambda argv, **kw: calls.append((argv, kw)))
    return calls


# the _script/_body/_texts helpers of tests/v1/unit/test_gaps27_cs_notify_a.py:41-52

def _script(title, message=''):
    return notify.command(title, message)[-1]


def _body(script):
    """The XML between the here-string markers, exactly as PowerShell reads it."""
    return script.split("@'\n", 1)[1].rsplit("\n'@", 1)[0]


def _texts(script):
    root = ET.fromstring(_body(script))
    return [t.text for t in root.iter('text')]


# ── the defect: a SystemRoot that is set but cannot name a program ──

def test_a_present_but_empty_systemroot_does_not_name_a_relative_program(spawned, monkeypatch):
    """notify.py:77 with SystemRoot='': the join yields
    'System32/WindowsPowerShell/v1.0/powershell.exe', a RELATIVE argv[0] that
    Popen resolves against the working directory. After the guard the toast is
    simply absent — command() returns None (notify.py:84), send() reports False
    through the existing `if not argv:` (notify.py:110-111), and nothing spawns."""
    monkeypatch.setenv('SystemRoot', '')
    assert notify.command('build done', 'green') is None
    assert notify.send('build done', 'green') is False
    assert spawned == []


@pytest.mark.parametrize('bad', ['build\\Windows', '   ', '.'])
def test_a_relative_or_whitespace_systemroot_is_the_same_bug_one_step_on(
        spawned, monkeypatch, bad):
    """'build\\\\Windows' is a relative SystemRoot; '   ' is truthy, which is exactly
    why the `or`-style idiom cannot catch it and the ntpath guard does; '.' makes
    the join './System32/...' — on this runtime ntpath.isabs('./System32/x') is
    False, so the absolute half refuses it (and it names no drive either). The
    observable is the same for all three: no argv, so no spawn."""
    monkeypatch.setenv('SystemRoot', bad)
    assert notify.command('t', 'm') is None
    assert notify.send('t', 'm') is False
    assert spawned == []


def test_a_rootless_systemroot_is_refused_on_every_python(spawned, monkeypatch):
    """ntpath.isabs('\\Windows') is True on 3.10 and False on 3.13 — the drift
    pinned in tests/v1/unit/test_fix_p_sessions_cwd.py:39-45 and reasoned in
    archeus/infra/paths.py:33-35 — so isabs alone is not the guard: the drive
    half (ntpath.splitdrive(...)[0] non-empty) is what refuses a bare-backslash
    root on every version, never isabs by itself."""
    monkeypatch.setenv('SystemRoot', '\\Windows')
    assert notify.command('t', 'm') is None
    assert notify.send('t', 'm') is False
    assert spawned == []


# ── keepers: the healthy paths the guard must not touch ──────

def test_an_absent_systemroot_still_toasts_from_the_default_drive(spawned, monkeypatch):
    """The default at notify.py:77 is for a MISSING variable, and a missing
    variable must keep working: C:\\Windows, drive-qualified, spawns with the
    hidden-window DEVNULL kwargs of notify.py:112-113. Asserted with ntpath,
    never host os.path.isabs — tests/test_notify.py:94-104 is a Windows-host
    pin and stays one."""
    monkeypatch.delenv('SystemRoot', raising=False)
    argv = notify.command('build done', 'all tests passed')
    assert argv is not None
    assert ntpath.isabs(argv[0])
    assert ntpath.splitdrive(argv[0])[0]
    assert 'system32' in argv[0].lower()
    assert argv[0].lower().endswith('powershell.exe')
    assert notify.send('build done', 'all tests passed') is True
    assert len(spawned) == 1
    spawned_argv, kwargs = spawned[0]
    assert spawned_argv == argv
    assert kwargs['stdout'] is subprocess.DEVNULL
    assert kwargs['stderr'] is subprocess.DEVNULL
    assert kwargs['creationflags'] == proc.no_window_flags


def test_a_set_systemroot_is_honoured_in_windows_spelling_and_a_drive_less_one_is_not(
        spawned, monkeypatch):
    """A genuine Windows SystemRoot is used exactly as given (notify.py:77).
    '/usr/local/wine' is the claude_sessions/ui.py:1065-1066 case: ntpath calls
    it absolute but it names no drive, so Popen would bind it to whatever the
    current drive happens to be — neither 'D:x' nor '\\x' names one directory.
    Literal values, not str(tmp_path / ...): a tmp_path value is drive-qualified
    on a Windows runner and would make the probe flip with the host."""
    monkeypatch.setenv('SystemRoot', 'D:\\Win')
    argv = notify.command('t', 'm')
    assert argv is not None
    assert argv[0].lower().startswith('d:\\win')
    assert argv[0].lower().endswith('powershell.exe')

    monkeypatch.setenv('SystemRoot', '/usr/local/wine')
    assert notify.command('t', 'm') is None
    assert spawned == []


def test_the_payload_survives_the_guard(spawned, monkeypatch):
    """The guard adds one early return to _ps_toast; nothing else moves. The
    argv tail (notify.py:79-80), the here-string XML with its two <text> nodes,
    the &apos; map (notify.py:61) and PowerShell's registered AUMID, which is
    the reason a toast is shown at all (notify.py:74-75, pinned by
    tests/test_notify.py:102-104), all survive verbatim on the default-drive
    path."""
    monkeypatch.delenv('SystemRoot', raising=False)
    argv = notify.command('build done', 'all tests passed')
    assert argv[1:6] == ['-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden',
                         '-Command']
    script = argv[-1]
    assert _texts(script) == ['build done', 'all tests passed']
    assert 'ToastNotificationManager' in script
    assert r'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe' in script
    # a title containing ' comes back literally through the &apos; map: parsed
    # by a real XML parser, the here-string round-trips it
    assert _texts(_script("it's done", "ok's")) == ["it's done", "ok's"]


def test_the_other_platforms_are_untouched(spawned, monkeypatch):
    """command()'s darwin and Linux arms (notify.py:91-100) do not consult
    SystemRoot and gained no path check of their own — the Windows path is
    built in one place, _ps_toast. Shapes as tests/test_notify.py:107-111 and
    :115-120 pin them; enabled() and send() keep working on those branches."""
    import shutil
    monkeypatch.setattr(proc, 'WINDOWS', False)

    monkeypatch.setenv('SystemRoot', '')          # must be irrelevant off-Windows
    monkeypatch.setattr(sys, 'platform', 'darwin')
    argv = notify.command('Memory updated', 'done')
    assert argv[0] == 'osascript'
    assert argv[1] == '-e'
    assert argv[2] == 'display notification "done" with title "Memory updated"'
    assert notify.send('Memory updated', 'done') is True
    assert len(spawned) == 1

    monkeypatch.setattr(sys, 'platform', 'linux')
    monkeypatch.setattr(shutil, 'which', lambda n: '/usr/bin/notify-send')
    argv = notify.command('a', 'b')
    assert argv[0] == '/usr/bin/notify-send'
    assert argv[1:3] == ['-a', 'archeus']          # APP_NAME at notify.py:36
    assert notify.send('a', 'b') is True
    assert len(spawned) == 2
