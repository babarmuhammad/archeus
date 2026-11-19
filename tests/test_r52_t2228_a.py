"""T-2228 probes for the QWEN review findings F1, F7, F10 and F12.

Each test is a strict xfail that pins the behaviour the review says is missing.
Attack-shaped text is built from fragments so no literal pipe sits in the source.
"""

import os
import runpy
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox, run_flow, ENTER

from claude_sessions import cli, loops
from claude_sessions import main as main_mod

P = chr(124)   # the choice-file delimiter


def flat(*parts):
    out = []
    for p in parts:
        out.extend(p)
    return out


@pytest.mark.xfail(strict=True, reason="F1: a '|' typed into a resume-named session name "
                   "reaches the choice file unstripped and adds a field")
def test_pipe_in_resume_name_adds_no_field(monkeypatch):
    monkeypatch.setattr(main_mod, 'config_dir', 'cfgdir')
    name = 'My' + P + 'Name'
    opts = {'effort': 'high', 'model': 'sonnet', 'perm': 'p', 'name': '',
            'worktree': '', 'cfgdir': 'acct'}
    line = main_mod.build_choice_line('p', 'enc', 'resume-named::abc::' + name, opts)
    assert line.count(P) == 15, line
    _, _, _, got = main_mod.parse_choice_line(line)
    assert got['model'] == 'sonnet' and got['cfgdir'] == 'acct'


@pytest.mark.xfail(strict=True, reason="F10: the last-session store is written before "
                   "the action validator rejects the action and says nothing was changed")
def test_rejected_action_does_not_save_last_session(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    sb.add_project('alpha', n_sessions=0)
    saved = []
    exits = []
    monkeypatch.setattr(main_mod, 'save_last_session', lambda *a, **k: saved.append(a))
    monkeypatch.setattr(main_mod, 'sessions_menu',
                        lambda *a, **k: ('bogus:' + 'abc', None))
    monkeypatch.setattr(main_mod, 'launch_options_menu',
                        lambda *a, **k: {'effort': '', 'model': '', 'perm': '', 'name': '',
                                         'worktree': '', 'agent': ''})

    def fn():
        try:
            main_mod.run()
        except SystemExit as e:
            if str(e) == 'OUT_OF_KEYS':
                raise
            exits.append(e.code)

    run_flow(monkeypatch, flat(ENTER, ENTER), fn)
    assert exits == [1]
    assert saved == []


@pytest.mark.xfail(strict=True, reason="F7: _direct_launch replaces every RuntimeError "
                   "from build_launch_command with 'claude.exe not found'")
def test_launch_refusal_shows_its_own_reason(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)

    def refuse(*a, **k):
        raise RuntimeError('opening message contains a NUL byte')
    monkeypatch.setattr(main_mod, 'build_launch_command', refuse)
    exits = []

    def fn():
        try:
            main_mod._direct_launch(str(tmp_path), 'enc', 'new', {})
        except SystemExit as e:
            exits.append(e.code)

    _, cap, _ = run_flow(monkeypatch, flat(ENTER), fn)
    assert exits == [1]
    assert 'opening message contains a NUL byte' in cap.plain
    assert 'claude.exe not found' not in cap.plain


@pytest.mark.xfail(strict=True, reason="F12: __main__.py reads the --cfgdir value with an "
                   "unchecked index and raises IndexError when --cfgdir is the last argument")
def test_cfgdir_as_last_argument_is_refused_with_a_message(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['archeus', '--loop-run', 'C:\\proj', '--cfgdir'])
    with pytest.raises(SystemExit) as e:
        runpy.run_module('claude_sessions.__main__', run_name='__main__', alter_sys=True)
    assert isinstance(e.value.code, str) and '--cfgdir' in e.value.code


@pytest.mark.xfail(strict=True, reason="F12 (owner question): the console script cli.run "
                   "sends --loop-run to the interactive TUI instead of the headless loop")
def test_console_script_loop_run_does_not_open_the_tui(monkeypatch):
    opened = []
    headless = []
    monkeypatch.setattr(main_mod, 'run', lambda: opened.append(1))
    monkeypatch.setattr(loops, 'run_once', lambda *a, **k: headless.append(a) or 0)
    monkeypatch.setattr(sys, 'argv', ['archeus', '--loop-run', 'C:\\proj'])
    try:
        cli.run()
    except SystemExit:
        pass
    assert opened == []
    assert headless == [('C:\\proj', None)]
