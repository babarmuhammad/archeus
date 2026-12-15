"""T-3467 — option injection in `claude_sessions/pi.py::launch_argv` (F3 of
`.collab/QWEN-REVIEW-T-9569-qwen.md`).

`launch_argv` (pi.py:282-320) concatenates `choice`-derived and `opts`-derived
values straight after option flags — `--session` (:295), `--fork`, `--model`
(:303), `-n` (:310) — and the only validation on the way is
`isinstance(opts['model'], str)` at :301-302. A value that begins with `-`
therefore enters argv where pi (a Node.js CLI) reads it as another option. The
Claude-Code launcher already refuses exactly this: `launch.py:17-23`
(`_value()`) raises because "Claude Code reads a value that starts with '-' as
another option".

Tests 1-3 call `launch_argv` with a crafted value that starts with `-` and
assert it is refused (`RuntimeError`). Before the fix each call returned, with
the crafted value sitting right after its flag:

    ('new', {'model': '--no-tools', 'name': 'x'})
        -> ['pi.exe', '--model', '--no-tools', '-n', 'x']
    ('new', {'model': 'gpt', 'name': '--no-extensions'})
        -> ['pi.exe', '--model', 'gpt', '-n', '--no-extensions']
    ('resume:--dangerous', {})
        -> ['pi.exe', '--session', '--dangerous']

The fix routes every value through `launch._value`, which refuses a leading `-`.

Test 4 is the GREEN keeper for the values archeus really passes: pi session ids
are uuid/partial-uuid or path fragments and archeus's own session names are
plain labels, none of which start with `-`, so the guard must not fire on them.
The keeper asserts the contiguous argv the card names, split across the two
real call shapes: `-n` is emitted only for `choice == 'new'` (:309-310) and
`tests/test_pi.py:363-365` (`test_a_name_is_only_for_a_new_session`) pins that,
so `--session` comes from the `resume:` shape and `-n` from the `new` shape.
Two extra tests cover the sibling `choice` branches the card's three do
not name — `fork:` and `resume-named::` — because the fix wraps every
`choice`-derived value, and without them a guard that only covers `resume:`
would still pass the value through. Both returned before the fix:
`fork:--dangerous` -> `['pi.exe', '--fork', '--dangerous']` and
`resume-named::--dangerous::x` -> `['pi.exe', '--session', '--dangerous']`.

No subprocess, no network, no real filesystem, no thread: `launch_argv` is pure
and `exe` is a fake name.
"""

import pytest

from claude_sessions import pi

EXE = 'pi.exe'
CWD = '/tmp'


def _contains(argv, needle):
    """True when `needle` appears in `argv` as a contiguous run — the flag and
    its value must stay adjacent, which is what a guard that raises (rather than
    drops or reorders) leaves behind."""
    for i in range(len(argv) - len(needle) + 1):
        if argv[i:i + len(needle)] == list(needle):
            return True
    return False


def test_a_model_that_reads_as_an_option_is_refused():
    with pytest.raises((RuntimeError, ValueError)):
        pi.launch_argv(EXE, 'new', {'model': '--no-tools', 'name': 'x'}, CWD)


def test_a_session_name_that_reads_as_an_option_is_refused():
    with pytest.raises((RuntimeError, ValueError)):
        pi.launch_argv(EXE, 'new', {'model': 'gpt', 'name': '--no-extensions'}, CWD)


def test_a_choice_derived_session_id_that_reads_as_an_option_is_refused():
    with pytest.raises((RuntimeError, ValueError)):
        pi.launch_argv(EXE, 'resume:--dangerous', {}, CWD)


@pytest.mark.parametrize('choice', ['fork:--dangerous', 'resume-named::--dangerous::x'])
def test_the_other_choice_branches_refuse_a_dash_leading_session_id(choice):
    with pytest.raises((RuntimeError, ValueError)):
        pi.launch_argv(EXE, choice, {}, CWD)


def test_a_plain_session_id_model_and_name_still_build_the_argv():
    """The keeper: nothing valid is refused. None of these values starts with
    '-', so a leading-'-' guard cannot reject them."""
    argv = pi.launch_argv(EXE, 'resume:abc123',
                          {'model': 'gpt-4o', 'name': 'my-session'}, CWD)
    assert _contains(argv, ['--session', 'abc123', '--model', 'gpt-4o']), argv
    assert '-n' not in argv, '-n belongs to the new-session branch only: %r' % (argv,)

    argv = pi.launch_argv(EXE, 'new',
                          {'model': 'gpt-4o', 'name': 'my-session'}, CWD)
    assert _contains(argv, ['--model', 'gpt-4o', '-n', 'my-session']), argv
