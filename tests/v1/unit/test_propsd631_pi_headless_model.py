"""T-3498 — option injection in `claude_sessions/pi.py::headless_argv`.

`headless_argv` (pi.py:321-332) builds the argv for archeus's OWN calls (print
mode, prompt on stdin, read-only tools). Its last line appended the caller's
`model` raw:

    return args + (['--model', model] if model else [])

so a model string that begins with `-` lands in argv right after `--model`,
where pi (a Node.js CLI) reads it as another option — `model='--tools'` overrode
the tool fence the function itself puts up. The interactive launcher already
refuses this: `launch_argv` (pi.py:292) imports `launch._value` and routes every
value through it, and `launch._value` (launch.py:17-23) raises `RuntimeError`
for a non-string, a control character, or a leading `-`. Tests 1-2 of
`tests/v1/unit/test_propsd575_pi_launch_dash.py` pin that sibling.

Tests 1-2 here call `headless_argv` with a crafted `model` and assert it is
refused. Before the fix both returned, with the crafted value sitting right
after `--model`:

    headless_argv('pi.exe', model='--tools')
        -> ['pi.exe', '-p', '--no-session', '--tools', 'read,grep,find,ls', '--model', '--tools']
    headless_argv('pi.exe', model=5)      -> [... '--model', 5]
    headless_argv('pi.exe', model='a\nb') -> [... '--model', 'a\nb']

Test 3 is the GREEN keeper for the values archeus really passes: a plain model
id still ends the argv with `['--model', 'gpt-5']`, and the empty model (the
default, meaning "let pi choose") still adds no `--model` at all.

No subprocess, no network, no real filesystem, no thread: `headless_argv` is
pure and `exe` is a fake name.
"""

import pytest

from claude_sessions import pi

EXE = 'pi.exe'


def test_a_dash_leading_model_is_refused():
    with pytest.raises(RuntimeError):
        pi.headless_argv(EXE, model='--tools')


def test_a_non_string_or_control_model_is_refused():
    with pytest.raises(RuntimeError):
        pi.headless_argv(EXE, model=5)
    with pytest.raises(RuntimeError):
        pi.headless_argv(EXE, model='a\nb')


def test_a_normal_model_and_an_empty_model_are_unchanged():
    """The keeper: nothing valid is refused and nothing valid changes shape."""
    argv = pi.headless_argv(EXE, model='gpt-5')
    assert argv[-2:] == ['--model', 'gpt-5'], argv
    assert argv[:4] == [EXE, '-p', '--no-session', '--tools'], argv
    assert argv[4] == 'read,grep,find,ls', argv

    argv = pi.headless_argv(EXE, model='')
    assert '--model' not in argv, argv
    assert argv == [EXE, '-p', '--no-session', '--tools', 'read,grep,find,ls'], argv


def test_a_dash_leading_pi_model_setting_refuses_the_call_without_raising(monkeypatch):
    """memory._claude_stdin, pi branch: the model comes from the user's setting
    `headless_harness_model`. A value that `launch._value` refuses must end the call
    as '' with last_call_error set (the exe-not-found shape), never raise out of
    the background callers, and no subprocess may start."""
    from claude_sessions import config, gui_api, harnesses, memory

    ran = []
    monkeypatch.setattr(memory, 'headless_harness', lambda: 'pi')
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: 'pi.exe')
    monkeypatch.setattr(harnesses, 'home_dir', lambda hid=None: '')
    monkeypatch.setattr(config, 'load_settings', lambda: {'headless_harness_model': '-x'})
    monkeypatch.setattr(config, 'account_env', lambda home: {})
    monkeypatch.setattr(gui_api, '_run_cancellable', lambda *a, **k: ran.append(a) or 'x')
    memory._tls.silent = True
    try:
        out = memory._claude_stdin('hello', cwd='.')
    finally:
        memory._tls.silent = False
    assert out == ''
    assert memory.last_call_error and '-x' in memory.last_call_error
    assert ran == []
