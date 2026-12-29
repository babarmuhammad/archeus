"""T-1359 · claude_sessions/versions.py lines 450-529 (update_self): self-update worker argv and environment handoff.

Selected branches, highest risk first:
1. 480-483 checkout or non-installed mode refuses and never calls spawn_detached
2. 484-486 pipx runs `pipx upgrade`, pip runs `<py> -m pip install -U`, py is proc.python_exe()
3. 491-492 pid is 0 unless defer or restart; then os.getpid()
4. 493-496 environment copied, os.environ untouched, ARCHEUS_UPDATE_TO empty without cache, ARCHEUS_FREE holds console scripts
5. 497-504 restart with no argv tail adds --gui, an existing --gui is not duplicated, sys.argv not mutated
6. 508-509 ARCHEUS_RELAUNCH uses sys.executable, not python_exe()
7. 510-512 spawn failure returns (False, err) or the fixed 'could not start the update worker' text
9. 513-516 restart and defer return their own messages without waiting on the process
10. 525-527 success names the cached latest or not; no wait gives 'Installing in the background'

Card numbering is 42 lines behind this checkout: card 450-529 is claude_sessions/versions.py:492-571 here, and update_self() is the whole slice.

Every seam is faked: self_install_mode, proc.python_exe, proc.spawn_detached, console_scripts, jsonstore.load and the config dir. No pip, no pipx, no detached process, no real subprocess, no network, no sleep.
"""

import json
import os
import sys

import pytest

from claude_sessions import jsonstore
from claude_sessions import proc
from claude_sessions import versions as v

PY = 'C:/Py/python.exe'
SCRIPT = 'C:/Py/Scripts/archeus.exe'


class _Process:
    def __init__(self, rc=0, raises=None):
        self.rc = rc
        self.raises = raises
        self.waits = []

    def wait(self, timeout=None):
        self.waits.append(timeout)
        if self.raises is not None:
            raise self.raises
        return self.rc


class _Spawn:
    def __init__(self, process=None, err=''):
        self.process = process
        self.err = err
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append((list(argv), kw))
        return self.process, self.err

    @property
    def argv(self):
        return self.calls[-1][0]

    @property
    def env(self):
        return self.calls[-1][1]['env']


@pytest.fixture
def worker(monkeypatch, tmp_path):
    monkeypatch.setattr(v._c, 'config_dir', str(tmp_path))
    monkeypatch.setattr(v, 'self_install_mode', lambda: 'pip')
    monkeypatch.setattr(proc, 'python_exe', lambda: PY)
    monkeypatch.setattr(v, 'console_scripts', lambda: [SCRIPT])
    monkeypatch.setattr(jsonstore, 'load', lambda path, default=None: {})
    monkeypatch.delenv('ARCHEUS_UPDATE_TO', raising=False)
    monkeypatch.delenv('ARCHEUS_RELAUNCH', raising=False)
    spawn = _Spawn(_Process())
    monkeypatch.setattr(proc, 'spawn_detached', spawn)
    return spawn


@pytest.mark.parametrize('mode, text', [
    ('checkout', 'git pull'),
    ('', 'not an installed package'),
])
def test_a_checkout_or_uninstalled_copy_refuses_before_any_spawn(worker, monkeypatch, mode, text):
    monkeypatch.setattr(v, 'self_install_mode', lambda: mode)
    ok, msg = v.update_self(restart=True, defer=True)
    assert ok is False and text in msg
    assert worker.calls == []


def test_the_pip_worker_is_started_by_python_exe_and_never_pythonw(worker, monkeypatch):
    monkeypatch.setattr(sys, 'executable', 'C:/Py/pythonw.exe')
    assert v.update_self()[0]
    argv = worker.argv
    assert argv[0] == PY and argv[5] == PY
    assert argv[0] != sys.executable
    assert argv[6:] == ['-m', 'pip', 'install', '-U', v.SELF_PKG]


def test_defer_hands_over_our_pid_without_asking_for_a_relaunch(worker):
    ok, _msg = v.update_self(defer=True)
    assert ok
    assert worker.argv[4] == str(os.getpid())
    assert 'ARCHEUS_RELAUNCH' not in worker.env


def test_the_worker_environment_is_a_copy_with_empty_target_and_the_free_list(worker, monkeypatch):
    monkeypatch.setenv('ARCHEUS_CALLER_MARK', 'kept')
    before = dict(os.environ)
    assert v.update_self()[0]
    env = worker.env
    assert env is not os.environ
    assert env['ARCHEUS_UPDATE_TO'] == ''
    assert env['ARCHEUS_CALLER_MARK'] == 'kept'
    assert json.loads(env['ARCHEUS_FREE']) == [SCRIPT]
    assert 'ARCHEUS_UPDATE_TO' not in os.environ
    assert dict(os.environ) == before


def test_restart_keeps_the_arguments_adds_gui_once_and_leaves_argv_alone(worker, monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['archeus', '--tui', 'x'])
    assert v.update_self(restart=True)[0]
    relaunch = json.loads(worker.env['ARCHEUS_RELAUNCH'])
    assert relaunch[3:] == ['--tui', 'x', '--gui']
    assert sys.argv == ['archeus', '--tui', 'x']

    monkeypatch.setattr(sys, 'argv', ['archeus', '--gui'])
    assert v.update_self(restart=True)[0]
    relaunch = json.loads(worker.env['ARCHEUS_RELAUNCH'])
    assert relaunch[3:] == ['--gui']

    monkeypatch.setattr(sys, 'argv', ['archeus'])
    assert v.update_self(restart=True)[0]
    relaunch = json.loads(worker.env['ARCHEUS_RELAUNCH'])
    assert relaunch[3:] == ['--gui']


def test_the_relaunch_runs_sys_executable_not_the_python_exe_worker(worker, monkeypatch):
    monkeypatch.setattr(sys, 'executable', 'C:/Py/pythonw.exe')
    assert v.update_self(restart=True)[0]
    relaunch = json.loads(worker.env['ARCHEUS_RELAUNCH'])
    assert relaunch[0] == 'C:/Py/pythonw.exe'
    assert relaunch[0] != PY


def test_a_spawn_failure_without_a_reason_gets_the_fixed_text(worker):
    worker.process, worker.err = None, ''
    ok, msg = v.update_self()
    assert ok is False and msg == 'could not start the update worker'


def test_restart_and_defer_return_their_own_text_without_waiting(worker):
    process = _Process()
    worker.process = process
    ok, msg = v.update_self(restart=True)
    assert ok and msg == 'Installing — archeus will close and come back'
    ok, msg = v.update_self(defer=True)
    assert ok and msg == 'Update staged — it installs when you close archeus'
    assert process.waits == []


def test_a_pipx_install_is_upgraded_by_pipx_and_never_by_our_pip(worker, monkeypatch):
    """526-528: `pipx upgrade archeus`, not `<py> -m pip install -U`.

    Catches the mode ternary at 527-528 being dropped (a pipx install then gets
    upgraded by pip into the venv pipx does not own) and argv[0] coming from
    sys.executable instead of proc.python_exe() (526).
    """
    monkeypatch.setattr(v, 'self_install_mode', lambda: 'pipx')
    monkeypatch.setattr(sys, 'executable', 'C:/Py/pythonw.exe')
    calls = []

    def spy():
        calls.append(1)
        return PY

    monkeypatch.setattr(proc, 'python_exe', spy)
    assert v.update_self()[0]
    argv = worker.argv
    assert argv[5:] == ['pipx', 'upgrade', v.SELF_PKG]
    assert argv[0] == PY and calls == [1]
    assert PY not in argv[5:], 'pipx mode installed with pip inside the pipx venv'
    assert '-m' not in argv[5:] and 'pip' not in argv[5:]
    assert sys.executable not in argv, 'the worker was started on pythonw'


def test_the_cached_target_and_the_free_list_travel_in_a_copy_of_the_env(worker, monkeypatch):
    """535-538: the hand-off is written into a COPY, with the cached latest in it.

    The existing assertion for ARCHEUS_UPDATE_TO only reads the env dict; this
    one also proves os.environ itself is not polluted (an `env = os.environ`
    slip would leak ARCHEUS_UPDATE_TO/ARCHEUS_FREE/ARCHEUS_RELAUNCH into every
    child archeus later spawns) and that the cached latest is what is handed over.
    """
    monkeypatch.setattr(jsonstore, 'load',
                        lambda path, default=None: {'latest': '1.7.0'})
    monkeypatch.setattr(sys, 'argv', ['archeus'])
    before = dict(os.environ)
    assert v.update_self(restart=True)[0]
    env = worker.env
    assert env is not os.environ
    assert env['ARCHEUS_UPDATE_TO'] == '1.7.0'
    assert json.loads(env['ARCHEUS_FREE']) == [SCRIPT]
    assert json.loads(env['ARCHEUS_RELAUNCH'])[0] == sys.executable
    for key in ('ARCHEUS_UPDATE_TO', 'ARCHEUS_FREE', 'ARCHEUS_RELAUNCH'):
        assert key not in os.environ
    assert dict(os.environ) == before


@pytest.mark.parametrize('kw', [{'restart': True}, {'defer': True}])
def test_a_worker_that_never_started_is_never_reported_as_scheduled(worker, kw):
    """553-554: `if not p` must be checked before any success text is returned.

    The existing failure test only covers the plain install-now call. Catches
    the guard being moved below the restart/defer returns, which would tell the
    user an update is staged (or that archeus is about to restart) when no
    worker exists at all.
    """
    worker.process, worker.err = None, 'pip refused'
    ok, msg = v.update_self(**kw)
    assert ok is False and msg == 'pip refused'
    assert 'Installing' not in msg and 'staged' not in msg


def test_a_gui_flag_already_on_the_command_line_is_not_added_twice(worker, monkeypatch):
    """544-546: the tail keeps the user's arguments and gains exactly one --gui.

    The existing test covers a bare argv and an argv that is only --gui; with
    other flags present an unconditional append would give the relaunch two
    --gui flags. Also pins that sys.argv itself is read, never mutated.
    """
    monkeypatch.setattr(sys, 'argv', ['archeus', '--gui', '--theme', 'dark'])
    assert v.update_self(restart=True)[0]
    tail = json.loads(worker.env['ARCHEUS_RELAUNCH'])[3:]
    assert tail.count('--gui') == 1
    assert tail == ['--gui', '--theme', 'dark']
    assert sys.argv == ['archeus', '--gui', '--theme', 'dark']


def test_a_refusal_touches_no_installer_seam_at_all(worker, monkeypatch):
    """521-525: the checkout/not-installed refusal returns before any hand-off.

    The existing refusal test only counts spawn calls. Here the interpreter
    lookup, the cache read and the environment copy are watched too, so a
    reordering that put the spawn guard after the argv/env build (or ran pip
    before the mode check) is caught as a side effect, not just a missing call.
    """
    seen = {'py': 0, 'load': 0}

    def py():
        seen['py'] += 1
        return PY

    def load(path, default=None):
        seen['load'] += 1
        return {}

    monkeypatch.setattr(proc, 'python_exe', py)
    monkeypatch.setattr(jsonstore, 'load', load)
    monkeypatch.setattr(v, 'self_install_mode', lambda: 'checkout')
    assert v.update_self(restart=True, defer=True) == (
        False, 'running from a checkout — update it with `git pull`')
    monkeypatch.setattr(v, 'self_install_mode', lambda: '')
    assert v.update_self() == (
        False, 'archeus is not an installed package — nothing to update')
    assert worker.calls == []
    assert seen == {'py': 0, 'load': 0}
    assert 'ARCHEUS_FREE' not in os.environ
