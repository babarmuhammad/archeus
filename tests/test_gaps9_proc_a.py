"""T-1353 · highest-risk test gaps in claude_sessions/proc.py 672-722.

Slice: `_spawn_posix` (672-722, including the keep_open wrapper at 693-696 and
the darwin branch at 698-706) at tip 10d688c0, read again in the worktree at
pv20-fx87e. Selected branches, ranked (denial first, then boundaries, then
error paths):

 1. 716-722 — no terminal found: the command is detached with start_new_session
    and a failed spawn returns (None, str) instead of raising.
 2. 693-696 — keep_open with empty argv: no `exec` wrapper; the login shell is
    the inner command.
 3. 696 — keep_open quotes every argv word with _quote before `; exec <shell>`;
    words with spaces, quotes or $ stay one word.
 4. 708-710 — a TERMINAL that is empty or not on PATH is skipped.
 5. 711-715 — a candidate whose Popen raises moves on to the next candidate.
 6. 699-706 — darwin: the script is built with _quote for cwd and inner and
    passed through _applescript_str; an osascript failure returns (None, str).
 7. 698 — cwd None falls back to os.getcwd() in the darwin script.
 8. 712-713 — the terminal invocation always uses start_new_session=True and the
    given env, never shell=True.
 9. 708 — the TERMINAL flag is '-e' and candidate order is TERMINAL first, then
    _POSIX_TERMINALS.
10. 690-693 — argv None falls back to the SHELL env value, then /bin/sh, as the
    command.

Seams: proc.subprocess.Popen is a recorder, shutil.which is a set lookup,
proc.sys is replaced so the platform is chosen by the test, os.getcwd is fixed,
and TERMINAL and SHELL are set through monkeypatch. No real terminal, no real
process, no claude, codex or pi.

Round-12 additions (this worktree; the same function is claude_sessions/proc.py
762-794 here, the card's 690-722 numbering at tip 10d688c0). Five extra probes
for compositions none of the tests above pins, all inside the same slice:

 11. 767 (card 693-696) — the keep_open wrapper's own `SHELL or /bin/sh` fallback,
     a second branch beside the argv-None one at 765.
 12. 768 + 771 (card 696 + 699-706) — keep_open *and* darwin together: the `; exec
     <shell>` wrapper survives into the applescript as ONE quoted word.
 13. 792 (card 716-722) — the no-terminal detach runs the keep_open-wrapped inner
     command, not the bare argv.
 14. 781 (card 708-710) — an empty TERMINAL is refused BEFORE shutil.which is
     consulted (`not name` short-circuits).
 15. 770-778 (card 699-706) — darwin returns before the candidate loop, so a
     configured/present TERMINAL is never spawned there.
"""

import os
import shlex
import shutil
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import proc


@pytest.fixture
def rig(monkeypatch):
    r = SimpleNamespace(spawned=[], raise_for=set(), present=set(),
                        sys=SimpleNamespace(platform='linux'))

    def fake_popen(argv, **kw):
        r.spawned.append((list(argv), kw))
        if argv[0] in r.raise_for:
            raise RuntimeError('spawn refused')
        return 'child'

    monkeypatch.setattr(proc.subprocess, 'Popen', fake_popen)
    monkeypatch.setattr(shutil, 'which',
                        lambda name, *a, **k: name if name in r.present else None)
    monkeypatch.setattr(proc, 'sys', r.sys)
    monkeypatch.setattr(os, 'getcwd', lambda: '/synthetic/here')
    monkeypatch.delenv('TERMINAL', raising=False)
    monkeypatch.delenv('SHELL', raising=False)
    return r


def _spawn(argv, cwd='/synthetic/work', env=None, keep_open=False):
    return proc._spawn_posix(argv, cwd, env, 'title', keep_open)


def test_no_terminal_detaches_the_bare_command(rig):
    env = {'SYNTH': '1'}
    assert _spawn(['claude'], env=env) == ('child', '')
    assert rig.spawned == [(['claude'], {'cwd': '/synthetic/work', 'env': env,
                                         'start_new_session': True})]


def test_no_terminal_and_a_failed_spawn_returns_a_failure_not_a_raise(rig):
    rig.raise_for = {'claude'}
    assert _spawn(['claude']) == (None, 'spawn refused')
    assert len(rig.spawned) == 1


def test_keep_open_with_no_argv_runs_the_login_shell_without_exec(rig, monkeypatch):
    monkeypatch.setenv('SHELL', '/synthetic/sh')
    rig.present = {'xterm'}
    _spawn([], keep_open=True)
    assert rig.spawned[0][0] == ['xterm', '-e', '/synthetic/sh']


def test_keep_open_quotes_each_word_and_keeps_it_one_word(rig, monkeypatch):
    monkeypatch.setenv('SHELL', '/synthetic/sh')
    rig.present = {'xterm'}
    argv = ['claude', 'a b', "it's", '$HOME']
    _spawn(argv, keep_open=True)
    cmd = rig.spawned[0][0]
    assert cmd[:3] == ['xterm', '-e', '/synthetic/sh']
    script = cmd[4]
    assert script.endswith('; exec /synthetic/sh')
    assert shlex.split(script[:-len('; exec /synthetic/sh')]) == argv


@pytest.mark.parametrize('terminal', ['', 'no-such-terminal'])
def test_unusable_terminal_name_is_skipped(rig, monkeypatch, terminal):
    monkeypatch.setenv('TERMINAL', terminal)
    rig.present = {'xterm'}
    _spawn(['claude'])
    assert rig.spawned[0][0] == ['xterm', '-e', 'claude']
    assert all(argv[0] != 'no-such-terminal' for argv, _ in rig.spawned)


def test_a_candidate_that_fails_to_spawn_hands_over_to_the_next(rig, monkeypatch):
    monkeypatch.setenv('TERMINAL', 'alpha-term')
    rig.present = {'alpha-term', 'xterm'}
    rig.raise_for = {'alpha-term'}
    assert _spawn(['claude']) == ('child', '')
    assert [argv[0] for argv, _ in rig.spawned] == ['alpha-term', 'xterm']


def test_every_candidate_failing_falls_back_to_the_detached_command(rig):
    rig.present = {'xterm'}
    rig.raise_for = {'xterm'}
    assert _spawn(['claude']) == ('child', '')
    assert rig.spawned[-1] == (['claude'], {'cwd': '/synthetic/work', 'env': None,
                                           'start_new_session': True})


def test_darwin_builds_the_terminal_script_with_quoted_cwd_and_argv(rig):
    rig.sys.platform = 'darwin'
    env = {'SYNTH': '1'}
    assert _spawn(['claude', 'a b'], cwd='/synthetic/my dir', env=env) == ('child', '')
    assert rig.spawned == [(
        ['osascript', '-e',
         'tell application "Terminal" to do script '
         '"cd \'/synthetic/my dir\' && claude \'a b\'"'],
        {'env': env})]


def test_darwin_osascript_failure_returns_a_failure(rig):
    rig.sys.platform = 'darwin'
    rig.raise_for = {'osascript'}
    assert _spawn(['claude'], cwd='/synthetic/work') == (None, 'spawn refused')


def test_darwin_with_no_cwd_uses_the_process_directory(rig):
    rig.sys.platform = 'darwin'
    _spawn(['claude'], cwd=None)
    assert rig.spawned[0][0][2].endswith('do script "cd /synthetic/here && claude"')


def test_terminal_spawn_is_detached_with_the_given_env_and_no_shell(rig, monkeypatch):
    monkeypatch.setenv('TERMINAL', 'alpha-term')
    rig.present = {'alpha-term'}
    env = {'SYNTH': '1'}
    _spawn(['claude'], env=env)
    argv, kw = rig.spawned[0]
    assert isinstance(argv, list)
    assert kw == {'cwd': '/synthetic/work', 'env': env, 'start_new_session': True}
    assert kw['env'] is env


def test_terminal_name_is_tried_first_with_the_dash_e_flag(rig, monkeypatch):
    monkeypatch.setenv('TERMINAL', 'mygem')
    rig.present = {'mygem', 'konsole', 'xterm'}
    _spawn(['claude'])
    assert rig.spawned[0][0] == ['mygem', '-e', 'claude']


def test_posix_candidates_are_tried_in_list_order(rig):
    rig.present = {'xterm', 'konsole', 'gnome-terminal'}
    _spawn(['claude'])
    assert rig.spawned[0][0] == ['gnome-terminal', '--', 'claude']


@pytest.mark.parametrize('shell, expected', [('/synthetic/sh', '/synthetic/sh'),
                                             ('', '/bin/sh')])
def test_no_argv_runs_the_shell_from_the_environment(rig, monkeypatch, shell, expected):
    monkeypatch.setenv('SHELL', shell)
    _spawn(None)
    assert rig.spawned[0][0] == [expected]


# ── round-12 additions: compositions the ten probes above do not pin ────

def _applescript_payload(arg):
    """Reverse proc._applescript_str (claude_sessions/proc.py:802-803) for one
    recorded `do script` argument, so the test asserts on the shell text."""
    prefix = 'tell application "Terminal" to do script '
    assert arg.startswith(prefix), arg
    body = arg[len(prefix):]
    assert body.startswith('"') and body.endswith('"') and len(body) >= 2, body
    body = body[1:-1]
    out, i = [], 0
    while i < len(body):
        if body[i] == '\\' and i + 1 < len(body) and body[i + 1] in '\\"':
            out.append(body[i + 1])
            i += 2
        else:
            out.append(body[i])
            i += 1
    return ''.join(out)


@pytest.mark.parametrize('shell', [None, ''])
def test_keep_open_with_a_command_falls_back_to_bin_sh_when_the_shell_env_is_gone(
        rig, monkeypatch, shell):
    """proc.py:767 (card 693-696): the keep_open wrapper resolves its own
    `SHELL or /bin/sh`, a separate branch from the argv-None fallback at :765.
    Catches an inverted `or` / a get with a default, which would hand Popen an
    empty program word instead of /bin/sh."""
    if shell is None:
        monkeypatch.delenv('SHELL', raising=False)
    else:
        monkeypatch.setenv('SHELL', shell)
    rig.present = {'xterm'}
    assert _spawn(['claude'], keep_open=True) == ('child', '')
    argv, kw = rig.spawned[0]
    assert argv == ['xterm', '-e', '/bin/sh', '-c', 'claude; exec /bin/sh']
    assert kw == {'cwd': '/synthetic/work', 'env': None, 'start_new_session': True}


def test_keep_open_on_darwin_keeps_the_exec_wrapper_inside_one_quoted_word(rig, monkeypatch):
    """proc.py:768 + :771 (card 696 with 699-706): on darwin the keep_open inner
    command is _quote'd again for the applescript, so the whole
    `claude 'a b'; exec /synthetic/sh` stays one word and cwd stays one word.
    Catches dropping _quote at either site (word splitting -> command injection
    into the user's Terminal)."""
    rig.sys.platform = 'darwin'
    monkeypatch.setenv('SHELL', '/synthetic/sh')
    assert _spawn(['claude', 'a b'], cwd='/synthetic/my dir', keep_open=True) == ('child', '')
    argv, kw = rig.spawned[0]
    assert argv[0] == 'osascript' and argv[1] == '-e'
    assert len(rig.spawned) == 1
    assert kw == {'env': None}
    assert shlex.split(_applescript_payload(argv[2])) == [
        'cd', '/synthetic/my dir', '&&', '/synthetic/sh', '-c',
        "claude 'a b'; exec /synthetic/sh"]


def test_no_terminal_and_keep_open_still_detaches_the_exec_wrapped_command(rig, monkeypatch):
    """proc.py:792 (card 716-722): the headless fallback detaches `inner`, which on
    keep_open is the wrapper built at :768, not the bare argv the caller passed.
    Catches a fallback that re-spawns list(argv) and silently loses keep_open."""
    monkeypatch.setenv('SHELL', '/synthetic/sh')
    rig.present = set()
    assert _spawn(['claude'], keep_open=True) == ('child', '')
    assert rig.spawned == [(['/synthetic/sh', '-c', 'claude; exec /synthetic/sh'],
                            {'cwd': '/synthetic/work', 'env': None,
                             'start_new_session': True})]


def test_an_empty_terminal_name_is_refused_before_path_is_searched(rig, monkeypatch):
    """proc.py:781 (card 708-710): `if not name or not shutil.which(name)`
    short-circuits, so an empty TERMINAL never reaches PATH resolution at all.
    Catches dropping the `not name` guard, which would ask PATH for '' (and on
    some systems resolve it to a relative './' program)."""
    monkeypatch.setenv('TERMINAL', '')
    asked = []

    def recording_which(name, *a, **k):
        asked.append(name)
        return name if name in rig.present else None
    monkeypatch.setattr(shutil, 'which', recording_which)
    rig.present = {'xterm'}
    assert _spawn(['claude']) == ('child', '')
    assert '' not in asked
    assert rig.spawned[0][0] == ['xterm', '-e', 'claude']


def test_darwin_never_spawns_a_configured_or_listed_terminal(rig, monkeypatch):
    """proc.py:770-778 (card 699-706): the darwin branch returns from the osascript
    spawn before the candidate loop at :780, so $TERMINAL and every
    _POSIX_TERMINALS entry stay untouched there. Catches the darwin block being
    moved after the loop (a GUI app would then be launched through a terminal)."""
    rig.sys.platform = 'darwin'
    monkeypatch.setenv('TERMINAL', 'alpha-term')
    rig.present = {'alpha-term', 'xterm', 'konsole', 'osascript'}
    assert _spawn(['claude']) == ('child', '')
    assert [argv[0] for argv, _ in rig.spawned] == ['osascript']
