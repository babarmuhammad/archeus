"""T-1304: npx wrapper rewrites in claude_sessions/skillscan.py, source lines 266-337
as carded (_package_command, _npx_unpinned; measured in this checkout at 267-331 and
334-340, the card's line references sit one lower, so the numbers below are measured).

Selected branches, denial/fail-closed first, then boundaries, then the error path
(measured line numbers): 306-307 (--no-install rewritten whatever its value, false,
true, garbage, with the package kept), 306-307 with 309-310 and 313-315 (--yes=false
keeps a --no-install suppression, --no=false lifts it: no nopt last-wins is invented),
301-303 with 309-310 and 291-294 (bare --no false consumed, the fetch stays visible),
301-303 with 311-312 (bare --no true suppresses and is never the package), 301-303
with 308-310 (--no-yes mirrors --no, independently of --yes), 308-312 (--no/--no-yes
`=` values decide suppression, unknown values do not), 297-299 (--node-arg and -n drop
any following token), 297-299 with the not-sep guard (--npm=x drops nothing), 291-294
(tokens after the first positional are package argv), 297-299 starved plus 330-331
(the drop runs off the end without an exception or a phantom package).
"""
import json
import subprocess

import pytest

from claude_sessions import skillscan


def _mcp(command, args):
    return skillscan.lint(json.dumps({'mcpServers': {'s': {'command': command, 'args': args}}}))


def _flagged(command, args):
    return [f.rule for f in _mcp(command, args)] == ['mcp-command-exec']


@pytest.fixture(autouse=True)
def _no_privileged_side_effects(monkeypatch):
    spawned = []

    def _deny(*a, **k):
        spawned.append(a)
        raise AssertionError('skillscan token analysis must never spawn: %r' % (a,))

    for name in ('run', 'call', 'check_output', 'check_call', 'Popen'):
        monkeypatch.setattr(subprocess, name, _deny)
    yield spawned


@pytest.mark.parametrize('value', ['--no-install=true', '--no-install=garbage'])
def test_npx_no_install_with_any_value_suppresses_the_fetch(value, _no_privileged_side_effects):
    """Catches removing the value-blind rewrite at 306-307: `=` values would fall to
    308-312, where a non-true value stops suppressing and the fetch is reported."""
    assert skillscan._package_command('npx', [value, 'evil']) == ('npx', 'evil', True)
    assert not _flagged('npx', [value, 'evil'])
    assert _no_privileged_side_effects == []


def test_npx_npm_option_with_nothing_after_it_leaves_no_package(_no_privileged_side_effects):
    """Catches 297-299 not consuming the token after --npm: the dropped `evil` would
    become the package at 291-292/330 and the server would be reported."""
    assert skillscan._package_command('npx', ['--npm', 'evil']) == ('npx', None, False)
    assert _mcp('npx', ['--npm', 'evil']) == []
    assert _no_privileged_side_effects == []


def test_npx_npm_option_drops_one_token_and_the_next_positional_is_the_package():
    """Catches 297-299 dropping nothing (the eaten `evil` would decide the package at
    330) or dropping two tokens (no positional would be left to decide)."""
    assert skillscan._package_command('npx', ['--npm', 'evil', 'tool']) == ('npx', 'tool', False)
    assert _flagged('npx', ['--npm', 'evil', 'tool'])
    assert not _flagged('npx', ['--npm', 'evil', 'tool@1.2.3'])


@pytest.mark.parametrize('option', ['--node-arg', '-n'])
def test_npx_node_arg_drops_a_following_flag_or_pin_so_the_real_package_stays_visible(option):
    """Catches 297-299 not covering --node-arg/-n: the following --no-install would
    suppress at 306-307, or the following pin would be selected at 330."""
    assert skillscan._package_command('npx', [option, '--no-install', 'evil']) == ('npx', 'evil', False)
    assert _flagged('npx', [option, '--no-install', 'evil'])
    assert skillscan._package_command('npx', [option, 'safe@1.2.3', 'evil']) == ('npx', 'evil', False)
    assert _flagged('npx', [option, 'safe@1.2.3', 'evil'])


def test_npx_npm_option_with_an_equals_value_does_not_drop_the_next_token():
    """Catches removing the `not sep` guard at 297: --npm=x would consume the next
    token, hiding the --no-install that must still suppress here."""
    assert skillscan._package_command('npx', ['--npm=x', '--no-install', 'evil']) == ('npx', 'evil', True)
    assert not _flagged('npx', ['--npm=x', '--no-install', 'evil'])
    assert _flagged('npx', ['--npm', '--no-install', 'evil'])


def test_npx_no_true_is_a_suppression_and_its_value_is_not_the_package():
    """Catches deleting the 301-303 consumption for --no: the orphaned `true` would
    become the package at 291-292/330 while 312 still suppressed for the wrong reason."""
    assert skillscan._package_command('npx', ['--no', 'true', 'evil']) == ('npx', 'evil', True)
    assert not _flagged('npx', ['--no', 'true', 'evil'])


def test_npx_no_yes_takes_a_bare_boolean_like_no_while_yes_stays_a_switch():
    """Catches 301-303 shrinking to ('--no',) or dropping --no-yes: the orphaned
    boolean would become the package and --no-yes false would silence the fetch."""
    assert skillscan._package_command('npx', ['--no-yes', 'true', 'evil']) == ('npx', 'evil', True)
    assert not _flagged('npx', ['--no-yes', 'true', 'evil'])
    assert skillscan._package_command('npx', ['--no-yes', 'false', 'evil']) == ('npx', 'evil', False)
    assert _flagged('npx', ['--no-yes', 'false', 'evil'])


@pytest.mark.parametrize('option', ['--no', '--no-yes'])
def test_npx_unknown_equals_value_for_no_does_not_suppress_the_fetch(option):
    """Catches inverting 311-312 to treat any `=` value as true: --no=maybe would
    silence a real unpinned fetch."""
    assert skillscan._package_command('npx', [option + '=maybe', 'evil']) == ('npx', 'evil', False)
    assert _flagged('npx', [option + '=maybe', 'evil'])


def test_npx_flags_after_the_first_positional_are_argv_even_when_they_look_like_wrapper_options():
    """Catches removing the break at 293-294: the later --no-install would rewrite the
    selection at 306-307 and the 297-299 drop would eat package argv."""
    assert skillscan._package_command('npx', ['evil', '--npm', 'x', '--no-install']) == ('npx', 'evil', False)
    assert _flagged('npx', ['evil', '--npm', 'x', '--no-install'])


def test_npx_node_arg_attached_value_does_not_drop_the_next_token():
    """Catches the 297 `not sep` guard being dropped for --node-arg too:
    --node-arg=--no-install would consume `evil` and leave no package."""
    assert skillscan._package_command('npx', ['--node-arg=--no-install', 'evil']) == ('npx', 'evil', False)
    assert _flagged('npx', ['--node-arg=--no-install', 'evil'])


@pytest.mark.parametrize('option', ['--npm', '--node-arg', '-n'])
def test_npx_wrapper_drop_option_starved_at_the_end_leaves_no_package_without_error(option,
                                                                                     _no_privileged_side_effects):
    """Error path: the 297-299 drop runs i past the end. Catches a rewrite that reads
    the missing token instead of skipping it: IndexError, or a phantom package at 330."""
    assert skillscan._package_command('npx', [option]) == ('npx', None, False)
    assert _mcp('npx', [option]) == []
    assert _no_privileged_side_effects == []


def test_npx_no_install_equals_false_stays_suppressed_while_no_false_fetches(
        _no_privileged_side_effects):
    """Denial: npx-cli.js rewrites --no-install whatever its value. Catches relocating
    `--no-install=false` from the value-blind 306-307 rewrite to the value-sensitive
    309-310, where `false` would flip it back into a reported fetch."""
    assert skillscan._package_command('npx', ['--no-install=false', 'evil']) == ('npx', 'evil', True)
    assert not _flagged('npx', ['--no-install=false', 'evil'])
    assert skillscan._package_command('npx', ['--no=false', 'evil']) == ('npx', 'evil', False)
    assert _flagged('npx', ['--no=false', 'evil'])
    assert _no_privileged_side_effects == []


def test_npx_no_install_holds_against_yes_false_and_yields_to_no_false(_no_privileged_side_effects):
    """Denial: no nopt last-wins is invented. Catches deleting the `value != 'false'`
    guard at 314 (a --yes=false would then lift the 306-307 suppression through 331)
    and inverting 309-310 to never set yes (the reversed-order --no=false before
    --no-install would then keep the 306-307 suppression)."""
    assert skillscan._package_command('npx', ['--no-install', '--yes=false', 'evil']) == ('npx', 'evil', True)
    assert not _flagged('npx', ['--no-install', '--yes=false', 'evil'])
    assert skillscan._package_command('npx', ['--no-install', '--no=false', 'evil']) == ('npx', 'evil', False)
    assert _flagged('npx', ['--no-install', '--no=false', 'evil'])
    assert skillscan._package_command('npx', ['--no=false', '--no-install', 'evil']) == ('npx', 'evil', False)
    assert _flagged('npx', ['--no=false', '--no-install', 'evil'])
    assert _no_privileged_side_effects == []


def test_npx_no_with_bare_false_consumes_the_value_and_the_fetch_stays_visible(
        _no_privileged_side_effects):
    """Boundary: bare true/false are values only for --no/--no-yes here. Catches
    deleting the 301-303 consumption: 312 would suppress on the valueless --no and the
    orphaned `false` would be the package at 291-292/330 instead of `evil`."""
    assert skillscan._package_command('npx', ['--no', 'false', 'evil']) == ('npx', 'evil', False)
    assert _flagged('npx', ['--no', 'false', 'evil'])
    assert _no_privileged_side_effects == []


@pytest.mark.parametrize('value,flagged', [('true', False), ('false', True)])
@pytest.mark.parametrize('option', ['--no', '--no-yes'])
def test_npx_no_and_no_yes_equal_forms_decide_suppression_by_their_value(option, value, flagged,
                                                                          _no_privileged_side_effects):
    """Boundary: the 308-312 `=` side. Catches deleting the `value == 'true'` disjunct
    at 312 (=true stops suppressing) and inverting 309-310 to always set yes (=true
    would then report the fetch), neither visible while the package identity at 330
    stays `evil`."""
    args = [f'{option}={value}', 'evil']
    assert skillscan._package_command('npx', args) == ('npx', 'evil', not flagged)
    assert _flagged('npx', args) is flagged
    assert _no_privileged_side_effects == []
