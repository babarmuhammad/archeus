"""The relay beside the CLI, built on this PC from the source Archeus ships (P20-18, Q501).

`relay_program()` answers the program to run, checked: the source against its constant,
the compiler from the Windows folder the system reports, and the built program against the
SHA-256 written down when it was built (the compiler gives other bytes every time, so that
one is per PC). It is built under `<ARCHEUS_HOME>/runtime/` in a new folder and renamed into
place whole. There is no other program to fall back to: every failure is
`IsolationUnavailable`."""

import ctypes
import hashlib
import os
import shutil
import subprocess
import sys

from . import staging
from .isolation import IsolationUnavailable

SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'relay', 'relay.cs')
SOURCE_SHA256 = '56c136500a89437f2196d18200907d06d28d50f8a95c40d57e20b6553811720c'
PROGRAM = 'relay.exe'
RECORD = PROGRAM + '.sha256'
BUILD_S = 120


def _windows_dir():
    if not sys.platform.startswith('win'):
        return ''
    buffer = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetSystemWindowsDirectoryW(buffer, len(buffer))
    return buffer.value if 0 < n < len(buffer) else ''


def compiler():
    """The C# compiler that is part of Windows. Never looked for on PATH or in the environment."""
    windows = _windows_dir()
    path = os.path.join(windows, 'Microsoft.NET', 'Framework64', 'v4.0.30319', 'csc.exe')
    if not (windows and os.path.isfile(path)):
        raise IsolationUnavailable('relay_compiler', 'this PC has no C# compiler of its Windows: '
                                   'the .NET Framework 4 (64-bit) is needed')
    return path


def _source():
    try:
        with open(SOURCE, 'rb') as f:
            data = f.read()
    except OSError as err:
        raise IsolationUnavailable('relay_source', 'the relay source cannot be read') from err
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise IsolationUnavailable('relay_source', 'the relay source is not the one this '
                                   'version of Archeus ships')
    return data


def _compile(csc, source, program):
    """*source* to *program*, both in the new folder the compiler runs in, with an environment
    of its own: `LIB` and the profiler variables would otherwise reach it."""
    folder = os.path.dirname(program)
    env = {'SystemRoot': _windows_dir(), 'TEMP': folder, 'TMP': folder}
    try:
        done = subprocess.run(
            [csc, '-nologo', '-noconfig', '-optimize+', '-r:System.dll', '-out:' + program,
             source], cwd=folder, env=env, capture_output=True, timeout=BUILD_S,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired) as err:
        raise IsolationUnavailable('relay_build', 'the compiler could not be run: %s'
                                   % type(err).__name__) from err
    if done.returncode or not os.path.isfile(program):
        raise IsolationUnavailable('relay_build', 'the compiler failed: %s'
                                   % done.stdout[-500:].decode('utf-8', 'replace').strip())


def _checked(folder):
    program = os.path.join(folder, PROGRAM)
    try:
        staging._plain(folder)
        staging._entry(program, False)
        if sorted(os.listdir(folder)) != sorted((PROGRAM, RECORD)):
            # a relay.exe.config beside it would change how the program runs
            raise staging.StageError('it holds something besides the program and its record')
        with open(os.path.join(folder, RECORD), encoding='ascii') as f:
            written = f.read()
        if staging._sha(program) != written:
            raise staging.StageError('its hash differs from the one written down at the build')
    except (OSError, ValueError) as err:
        raise IsolationUnavailable('relay_program', 'the built relay in %s cannot be trusted '
                                   '(%s); remove that folder if it is there and restart Archeus to '
                                   'build it again'
                                   % (folder, err)) from err
    return program


def _build(csc, data, final):
    tmp = os.path.join(os.path.dirname(final), '.tmp-relay-%s' % os.urandom(8).hex())
    os.mkdir(tmp)
    try:
        source, program = os.path.join(tmp, 'relay.cs'), os.path.join(tmp, PROGRAM)
        staging._write(source, [data])
        _compile(csc, source, program)
        staging._write(os.path.join(tmp, RECORD), [staging._sha(program).encode('ascii')])
        os.remove(source)
        try:
            os.rename(tmp, final)           # never over an existing one
        except OSError:
            if not staging._present(final):
                raise                       # not another build that got there first
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def relay_program():
    """The relay, built if this PC has none for this source; asked before every use."""
    data = _source()
    csc = compiler()
    try:
        final = os.path.join(staging._runtime(), 'relay-' + SOURCE_SHA256)
        staging._plain()
        if not staging._present(final):
            _build(csc, data, final)
    except OSError as err:
        raise IsolationUnavailable('relay_build', 'the relay cannot be built: %s' % err) from err
    return _checked(final)
