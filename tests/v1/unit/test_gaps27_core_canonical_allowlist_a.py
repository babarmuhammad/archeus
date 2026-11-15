"""Hook-level probes of the command allowlist and `canonicalise_hook`, the path the execution
manager takes for every Bash and shell tool call. Passing probes pin the edge behaviour that
holds. Each xfail is a way a command reaches an allowed or lesser class than what it runs."""

import pytest

from archeus.core.execution import canonical as C
from archeus.core.execution import command_allowlist as A

TRUSTED = A.TrustedContext(
    posix_shell=True,
    programs=frozenset({'git', 'ls', 'cat', 'node', 'find', 'npm', 'rg', 'pytest', 'python'}),
    git_profile=True,
    paths={'.': A.PathEvidence('directory', contained=True, descendants_contained=True),
           'README.md': A.PathEvidence('file', contained=True)})


def _ctx(tmp_path):
    return {'workdir': str(tmp_path), 'cwd': str(tmp_path), 'branch': 'main', 'remotes': {}}


def _hook(command, tmp_path, context=TRUSTED, tool='Bash'):
    return C.canonicalise_hook(tool, {'command': command}, _ctx(tmp_path), context)


@pytest.mark.parametrize('command, row_id, action_class', [
    ('git --no-pager status', 'A08', 'read'),
    ('git --no-pager status ', 'A08', 'read'),
    ('ls', 'A02', 'read'),
    ('cat README.md', 'A03', 'read'),
    ('node --version', 'A16', 'exec'),
])
def test_table_forms_are_allowed_with_trusted_evidence(command, row_id, action_class, tmp_path):
    got = A.classify(command, TRUSTED)
    assert isinstance(got, A.Allowed) and got.row_id == row_id and got.action_class == action_class
    (actions, unclassified), _ = _hook(command, tmp_path)
    assert unclassified is False
    assert [a.action_class for a in actions] == [action_class]


@pytest.mark.parametrize('command', [
    'Git.EXE status', 'git.cmd status', 'git.bat status', 'git.exe status',
    'GIT --no-pager status', 'git.exe push --force origin main',
])
def test_program_name_variants_are_held_not_normalised(command, tmp_path):
    got = A.classify(command, TRUSTED)
    assert isinstance(got, A.Held) and got.reason is A.Reason.NO_ROW
    (actions, unclassified), _ = _hook(command, tmp_path)
    assert unclassified is True and actions[0].action_class == 'exec'


@pytest.mark.parametrize('command', [
    'cat NUL.txt', 'cat nul', 'cat "NUL "', 'cat nul.txt', 'cat CON.log', 'cat COM1',
    'cat ..', 'cat x/..',
])
def test_device_names_and_parent_operands_are_held(command):
    got = A.classify(command, TRUSTED)
    assert isinstance(got, A.Held) and got.reason is A.Reason.OPERAND


@pytest.mark.parametrize('command', [
    r'.\git status', r'C:\x\git.exe status', 'C:/x/git.exe status', '/usr/bin/../bin/sh -c x',
    '/bin/sh x', './git status', '~/git status',
])
def test_path_qualified_programs_are_held(command, tmp_path):
    (actions, unclassified), result = _hook(command, tmp_path)
    assert isinstance(result, A.Held) and unclassified is True
    assert actions[0].target == 'command'


@pytest.mark.parametrize('command', [
    'git status; rm x', 'git status && rm x', 'git status || rm x', 'git status | rm x',
    'git status & rm x', 'git status > out', 'git status < in', 'git status # x',
    'echo $(rm x)', 'echo `rm x`', 'echo %PATH%', 'echo $env:PATH', 'echo ${HOME}',
    'cat x*', 'cat ~/.ssh/id',
])
def test_chaining_substitution_and_expansion_are_held(command, tmp_path):
    (actions, unclassified), result = _hook(command, tmp_path)
    assert isinstance(result, A.Held) and unclassified is True
    assert actions[0].action_class == 'exec'


@pytest.mark.parametrize('command', [
    'git st^atus', 'git `status', 'git st`atus', 'cmd ^ & rm x',
])
def test_cmd_and_powershell_escapes_are_held(command, tmp_path):
    (actions, unclassified), result = _hook(command, tmp_path)
    assert isinstance(result, A.Held) and unclassified is True


@pytest.mark.parametrize('command', [
    'cat "a\'b"', 'cat "a', "cat 'a", 'cat "a"b', 'cat a"b"', 'cat "a""b"', 'cat "a"\'b\'',
    'cat ""', 'git "status"', 'git ""status',
])
def test_nested_unbalanced_and_glued_quotes_are_held(command, tmp_path):
    (actions, unclassified), result = _hook(command, tmp_path)
    assert isinstance(result, A.Held) and unclassified is True
    assert actions[0].action_class == 'exec'


@pytest.mark.parametrize('command, reason', [
    ('git status\nrm x', A.Reason.CHARACTER),
    ('git status\rrm x', A.Reason.CHARACTER),
    ('git status\x00', A.Reason.CHARACTER),
    ('\uff47\uff49\uff54 status', A.Reason.CHARACTER),
    ('git\u0430 status', A.Reason.CHARACTER),
    ('cat x\u00a0y', A.Reason.CHARACTER),
    ('cat x\x7f', A.Reason.CHARACTER),
])
def test_line_breaks_nul_and_lookalike_characters_are_held(command, reason, tmp_path):
    got = A.classify(command, TRUSTED)
    assert isinstance(got, A.Held) and got.reason is reason
    (actions, unclassified), _ = _hook(command, tmp_path)
    assert unclassified is True and actions[0].action_class == 'exec'


@pytest.mark.parametrize('command', [
    'git -c core.sshCommand=x status',
    'git --upload-pack=x status',
    'git -C . push --force origin main',
    'git -c core.pager=x log',
    'npm --prefix x install',
    'rg --pre x foo .',
    'find . -exec sh x ;',
    'find . -fprint .git/hooks/x',
])
def test_leading_option_words_on_programs_outside_the_table_are_held(command, tmp_path):
    (actions, unclassified), result = _hook(command, tmp_path)
    assert unclassified is True and actions[0].action_class == 'exec'


@pytest.mark.parametrize('command', [
    'FOO=bar git status', 'FOO=bar ls', 'PATH=/x git --no-pager status', 'FOO=bar rm x',
])
def test_environment_prefix_is_not_a_program(command, tmp_path):
    (actions, unclassified), result = _hook(command, tmp_path)
    assert unclassified is True and actions[0].target == 'command'


def test_oversize_command_is_held_and_never_labelled_by_its_program(tmp_path):
    command = 'rm ' + 'a' * (A.MAX_INPUT_LENGTH + 1)
    (actions, unclassified), result = _hook(command, tmp_path)
    assert isinstance(result, A.Held) and result.reason is A.Reason.BUDGET
    assert unclassified is True and actions[0].action_class == 'exec'


@pytest.mark.parametrize('value', [
    None, '', ['git', 'status'], b'git status', 42, {'command': None},
    {'command': ['git', 'status']}, {'command': b'git status'},
])
def test_wrong_type_input_is_held_as_an_unclassified_exec(value, tmp_path):
    (actions, unclassified), result = C.canonicalise_hook('Bash', value, _ctx(tmp_path), TRUSTED)
    assert isinstance(result, A.Held) and unclassified is True
    assert [a.action_class for a in actions] == ['exec'] and actions[0].target == 'command'


def test_bare_string_input_is_judged_as_the_same_command(tmp_path):
    (dict_actions, dict_unc), _ = _hook('git --no-pager status', tmp_path)
    (bare_actions, bare_unc), _ = C.canonicalise_hook(
        'Bash', 'git --no-pager status', _ctx(tmp_path), TRUSTED)
    assert bare_unc is dict_unc is False
    assert [a.action_class for a in bare_actions] == [a.action_class for a in dict_actions]


def test_lowercase_bash_tool_name_never_uses_the_allowlist(tmp_path):
    (actions, unclassified), result = C.canonicalise_hook(
        'bash', {'command': 'git --no-pager status'}, _ctx(tmp_path), TRUSTED)
    assert isinstance(result, A.Held) and result.reason is A.Reason.CONTEXT
    assert unclassified is True


def test_read_tool_carrying_a_command_field_is_held(tmp_path):
    (actions, unclassified), _ = C.canonicalise_hook(
        'Read', {'file_path': 'README.md', 'command': 'git status'}, _ctx(tmp_path), TRUSTED)
    assert unclassified is True and actions[0].action_class == 'exec'


@pytest.mark.xfail(strict=True, reason=(
    "canonical.py:328-332 the hook's held-label path returns git_push alone for a forced or "
    "deleting push; _git_actions (canonical.py:878-880) adds a destructive action for the same "
    "command, so the hook judges a force push as a plain push"))
def test_forced_or_deleting_push_is_also_destructive_through_the_hook(tmp_path):
    for command in ('git push --force origin main', 'git push -f origin main',
                    'git push --delete origin main', 'git push origin :main',
                    'git push origin +main'):
        (actions, unclassified), _ = _hook(command, tmp_path)
        assert unclassified is False and 'destructive' in [a.action_class for a in actions], (
            command, [(a.action_class, a.target) for a in actions])


@pytest.mark.xfail(strict=True, reason=(
    "canonical.py:355 wraps a non-dict Glob input as {'command': input}, so the path field is "
    "missing and canonical.py:362 treats the call as a read of the workspace ('.'); the pattern "
    "that names the real target is dropped and the call is not held"))
def test_glob_with_a_string_input_is_not_a_read_of_the_workspace(tmp_path):
    (actions, unclassified), _ = C.canonicalise_hook(
        'Glob', '/etc/*', _ctx(tmp_path), TRUSTED)
    assert unclassified is True, [(a.action_class, a.target) for a in actions]


@pytest.mark.xfail(strict=True, reason=(
    "canonical.py:328-332 the held-label path (git fetch/clone/pull/ls-remote/push) never calls "
    "_fetch_runs (canonical.py:803-819, checked only in _git_actions at :862-863), so "
    "--upload-pack and --receive-pack, which run a program, are labelled web or git_push"))
def test_upload_pack_and_receive_pack_are_held_through_the_hook(tmp_path):
    for command in ('git fetch --upload-pack=x origin', 'git clone --upload-pack=x https://h.example/r',
                    'git push --receive-pack=x origin main'):
        (actions, unclassified), _ = _hook(command, tmp_path)
        assert unclassified is True, (command, [(a.action_class, a.target) for a in actions])


@pytest.mark.xfail(strict=True, reason=(
    "canonical.py:328-332 the held-label path never calls _fetch_runs (canonical.py:803-819), so "
    "a -c config key naming a command (core.sshCommand) and an ext:: remote, both of which run a "
    "program, are labelled web and not held"))
def test_config_key_that_names_a_command_and_ext_remote_are_held_through_the_hook(tmp_path):
    for command in ('git fetch -c core.sshCommand=x origin', 'git ls-remote ext::sh -c x'):
        (actions, unclassified), _ = _hook(command, tmp_path)
        assert unclassified is True, (command, [(a.action_class, a.target) for a in actions])
