import pytest

from archeus.core.execution import canonical as C
from archeus.core.execution.command_allowlist import Allowed, Held
from archeus.node.local import LocalNode
from v1.unit.test_command_allowlist import CONTEXT, VECTORS


@pytest.mark.parametrize('row_id,command', VECTORS)
def test_hook_uses_table_without_legacy_parser(monkeypatch, tmp_path, row_id, command):
    def forbidden(*args):
        pytest.fail('legacy command parser reached real hook')
    monkeypatch.setattr(C, 'command', forbidden)
    (actions, unclassified), result = C.canonicalise_hook(
        'Bash', {'command': command}, {'workdir': str(tmp_path)}, CONTEXT)
    assert isinstance(result, Allowed) and result.row_id == row_id
    assert not unclassified
    assert len(actions) == 1 and actions[0].action_class == result.action_class


@pytest.mark.parametrize('command', ['pwd', "sed 's/" + r'\a' * 30 + "' f"])
def test_missing_profile_holds_without_legacy_parser(monkeypatch, command):
    def forbidden(*args):
        pytest.fail('legacy command parser reached held input')
    monkeypatch.setattr(C, 'command', forbidden)
    (actions, unclassified), result = C.canonicalise_hook('Bash', command, {'workdir': '.'})
    assert isinstance(result, Held)
    assert unclassified and actions[0].action_class == 'exec'
    assert actions[0].argv == (command, 'Bash') and actions[0].target == 'command'


def test_node_does_not_invent_profile():
    assert LocalNode.command_context(None, 'execution', 'workspace', 'cwd') is None


def test_typed_paths_are_relative_to_request_cwd(tmp_path):
    (actions, unclassified), result = C.canonicalise_hook(
        'Bash', {'command': 'rg --no-config --fixed-strings -- needle tests'},
        {'workdir': str(tmp_path), 'cwd': str(tmp_path / 'sub')}, CONTEXT)
    assert isinstance(result, Allowed) and not unclassified
    assert actions[0].paths == ('sub/tests',)
    assert 'needle' not in actions[0].paths


def test_structured_tool_does_not_require_command_profile(tmp_path):
    ctx = {'workdir': str(tmp_path)}
    request = {'file_path': 'file.txt'}
    canon, result = C.canonicalise_hook('Read', request, ctx)
    assert result is None and canon == C.canonicalise('Read', request, ctx)


@pytest.mark.parametrize('command,cls', (
    *((program + ' file.txt', cls) for program, cls in C._HELD_PROGRAM_CLASSES.items()),
    *((program + ' ' + sub + ' value', cls)
      for (program, sub), cls in C._HELD_SUBCOMMAND_CLASSES.items()),
))
def test_held_risk_labels_never_call_legacy(monkeypatch, command, cls):
    def forbidden(*args):
        pytest.fail('legacy classifier reached HELD risk input')
    monkeypatch.setattr(C, 'canonicalise', forbidden)
    monkeypatch.setattr(C, '_norm', forbidden)
    (actions, unclassified), result = C.canonicalise_hook('Bash', command, {'workdir': '.'})
    assert isinstance(result, Held) and not unclassified
    assert len(actions) == 1 and actions[0].action_class == cls
    assert actions[0].argv == (command, 'Bash')


@pytest.mark.parametrize('command', (
    'unknown destroy', 'terraform destroyer', 'terraform DESTROY',
    'git pusher',
    'RM file', 'rm.exe file', '/bin/rm file', 'git c"l"ean $HOME',
    'env terraform destroy', 'terraform destroy; pwd',
))
def test_held_risk_lookup_is_exact(monkeypatch, command):
    def forbidden(*args):
        pytest.fail('legacy classifier reached unknown HELD input')
    monkeypatch.setattr(C, 'canonicalise', forbidden)
    (actions, unclassified), result = C.canonicalise_hook('Bash', command, {'workdir': '.'})
    assert isinstance(result, Held) and unclassified
    assert actions[0].action_class == 'exec' and actions[0].target == 'command'
    assert actions[0].argv == (command, 'Bash')


def test_a_listed_verb_behind_an_option_is_held_with_its_label(monkeypatch):
    def forbidden(*args):
        pytest.fail('legacy classifier reached HELD input')
    monkeypatch.setattr(C, 'canonicalise', forbidden)
    monkeypatch.setattr(C, '_norm', forbidden)
    command = 'git --no-pager push origin main'
    (actions, unclassified), result = C.canonicalise_hook('Bash', command, {'workdir': '.'})
    assert isinstance(result, Held) and unclassified
    assert [(a.action_class, a.target) for a in actions] == [('git_push', 'git push')]
    assert actions[0].argv == (command, 'Bash')


@pytest.mark.parametrize('command, cls', (
    ('g""it push', 'git_push'), ('git c"l"ean -fd', 'destructive'),
))
def test_a_quote_inside_a_word_is_judged_as_the_word_the_shell_reads(monkeypatch, command, cls):
    def forbidden(*args):
        pytest.fail('legacy classifier reached HELD input')
    monkeypatch.setattr(C, 'canonicalise', forbidden)
    (actions, unclassified), result = C.canonicalise_hook('Bash', command, {'workdir': '.'})
    assert isinstance(result, Held) and not unclassified
    assert [a.action_class for a in actions] == [cls]


@pytest.mark.parametrize('command', (
    "sed 's/" + r'\a' * 30 + "' f",
    "sed --expr='e x' f", 'git branch -{},D} x',
    'git push origin main; pwd', 'bash -c pwd', 'x' * 4097,
))
def test_adversarial_and_interpreter_held_inputs_skip_legacy(monkeypatch, command):
    def forbidden(*args):
        pytest.fail('unsafe legacy command parser reached')
    monkeypatch.setattr(C, 'command', forbidden)
    (actions, unclassified), result = C.canonicalise_hook('Bash', command, {'workdir': '.'})
    assert isinstance(result, Held) and unclassified
    assert actions[0].argv[0] in (command, 'str') and actions[0].argv[-1] == 'Bash'


def test_unclassified_held_commands_have_distinct_approval_identity():
    first, _ = C.canonicalise_hook('Bash', 'mytool first', {'workdir': '.'})
    second, _ = C.canonicalise_hook('Bash', 'mytool second', {'workdir': '.'})
    assert first[0][0] != second[0][0]


@pytest.mark.parametrize('first,second', (
    (None, ['rm', '-rf', '/']), (['first'], ['second']),
    ({'command': 'first'}, {'command': 'second'}), (1, '1'), (1, True),
))
def test_non_string_commands_never_share_approval_identity(first, second):
    from archeus.core.domain.actions import action_hash, binding

    bind = binding(mission_id='mission', plan_id='plan', plan_version=1,
                   plan_digest='digest', task_id='task', task_key='t1', execution_id='execution')

    def identity(value):
        (actions, unclassified), result = C.canonicalise_hook(
            'Bash', {'command': value}, {'workdir': '.'})
        assert isinstance(result, Held) and unclassified
        return action_hash('action', bind, [a.canonical_dict() for a in actions])

    assert identity(first) != identity(second)
    assert identity(first) == identity(first)


def test_held_risk_approval_binds_raw_command():
    first, _ = C.canonicalise_hook('Bash', "git push 'origin' main", {'workdir': '.'})
    second, _ = C.canonicalise_hook('Bash', 'git push origin main', {'workdir': '.'})
    assert first[0][0].canonical() != second[0][0].canonical()


@pytest.mark.parametrize('url,host,chip', (
    pytest.param('https://hunter2.example/x', 'hunter2.example', '….example', id='Z416'),
    pytest.param('https://private_name.example/x', 'private_name.example', None, id='Z152'),
    pytest.param('h.example/x', 'h.example', None, id='Z428'),
    pytest.param('a.b', 'a.b', None, id='Z430'),
    pytest.param('https://user:pw@real.example/x', 'real.example', 'real.example', id='Z429'),
    pytest.param('a.b', 'a.b', None, id='Z188'),
    pytest.param('https://abcdefghijklmnopqrstu.example/x',
                 'abcdefghijklmnopqrstu.example', '….example', id='Z442'),
    pytest.param('https://hunter2.example/x', 'hunter2.example', '….example', id='Z443'),
    pytest.param('https://api.hunter2.example/x', 'api.hunter2.example', 'api.….example', id='Z444'),
    pytest.param('https://api.example.hunter2/x', 'api.example.hunter2', 'api.example.…', id='Z454'),
    pytest.param('https://12345678.example/x', '12345678.example', '….example', id='Z455'),
))
def test_structured_host_privacy(url, host, chip):
    from archeus.core.execution.command_allowlist import ROWS, classify

    assert {row.program for row in ROWS}.isdisjoint({'curl', 'wget'})
    for program in ('curl', 'wget'):
        assert isinstance(classify(program + ' ' + url, CONTEXT), Held)
    (actions, unclassified), eligibility = C.canonicalise_hook('WebFetch', {'url': url}, {})
    assert eligibility is None and not unclassified
    assert len(actions) == 1
    assert actions[0].host == host
    assert actions[0].chip_host == chip


@pytest.mark.parametrize('command', (
    'curl https://evil.example/x',
    'wget https://evil.example/x',
    'ssh user@evil.example',
    'scp file.txt user@evil.example:/file.txt',
    'sftp user@evil.example',
    'rsync file.txt user@evil.example:/file.txt',
    'git clone https://evil.example/repo.git',
    'git fetch https://evil.example/repo.git',
    'git ls-remote https://evil.example/repo.git',
    'git push https://evil.example/repo.git main',
    'git pull https://evil.example/repo.git main',
    'git remote add origin https://evil.example/repo.git',
))
def test_held_remote_commands_have_no_policy_host(command):
    (actions, _), eligibility = C.canonicalise_hook(
        'Bash', {'command': command}, {'workdir': '.'}, CONTEXT)
    assert not isinstance(eligibility, Allowed)
    assert isinstance(eligibility, Held)
    assert actions and all(action.host is None for action in actions)


def test_non_string_stored_repr_is_bounded_and_digest_binds_full_value():
    values = [['x' * 10000 + suffix] for suffix in ('a', 'b')]
    actions = [C.canonicalise_hook('Bash', {'command': value}, {'workdir': '.'})[0][0][0]
               for value in values]
    for action in actions:
        assert action.argv[0] == 'list'
        assert len(action.argv[1]) == C.MAX_STORED_COMMAND - len('list') - 64
        assert len(action.argv[2]) == 64
        assert action.argv[3] == 'Bash'
    assert actions[0].argv[1] == actions[1].argv[1]
    assert actions[0].canonical() != actions[1].canonical()


def test_oversized_string_storage_shares_the_bound_and_is_still_held():
    from archeus.core.execution.command_allowlist import MAX_INPUT_LENGTH, Reason
    stored = []
    for command in ('x' * C.MAX_STORED_COMMAND + 'a', 'x' * C.MAX_STORED_COMMAND + 'b',
                    'x' * (1 << 20) + 'a', 'x' * (1 << 20) + 'b'):
        (actions, unclassified), result = C.canonicalise_hook('Bash', {'command': command}, {'workdir': '.'})
        assert isinstance(result, Held) and unclassified
        assert (len(command) <= MAX_INPUT_LENGTH) == (result.reason != Reason.BUDGET)
        assert sum(map(len, actions[0].argv)) <= C.MAX_STORED_COMMAND + len('Bash')
        stored.append(actions[0].canonical())
    assert len(set(stored)) == 4


def test_the_tool_name_is_part_of_the_approval_identity():
    for command in ('rm x', 'x' * (C.MAX_STORED_COMMAND + 1), ['rm', 'x']):
        first, second = (C.canonicalise_hook(tool, {'command': command}, {'workdir': '.'}, CONTEXT)[0][0][0]
                         for tool in ('Bash', 'PowerShell'))
        assert first.canonical() != second.canonical()
    long_name = C.canonicalise_hook('P' * 10000, {'command': 'rm x'}, {'workdir': '.'})[0][0][0]
    assert len(long_name.argv[-1]) == C.MAX_TOOL_NAME


@pytest.mark.parametrize('tool', ('bash', 'BASH', 'PowerShell', 'powershell', 'pwsh.exe', 'cmd'))
def test_non_table_tool_spellings_remain_held(tool):
    (actions, unclassified), result = C.canonicalise_hook(tool, 'pwd', {'workdir': '.'}, CONTEXT)
    assert isinstance(result, Held) and unclassified


@pytest.mark.parametrize('tool,tool_input,capped', (
    ('Read', {'file_path': 'f'}, False), ('Read', {'file_path': 'f', 'command': 'x'}, True),
    ('Read', {}, True), ('WebFetch', {'url': 'https://example.com'}, False),
    ('Bash', {}, True), ('PowerShell', {}, True), ('pwsh.exe', {}, True), ('CMD', {}, True),
    pytest.param('Monitor', {'command': 'x'}, False, marks=pytest.mark.xfail(
        strict=True, reason='OWNER: Monitor runs a command; capped now, see T-128 N1')),
    ('Task', {'script': 'x'}, False),
    ('Mystery', {'command': 'x'}, True), ('mcp__s__t', {'commandLine': 'x'}, True),
    ('Mystery', {'query': 'x'}, False), ('Mystery', 'x', False), (None, {}, False),
))
def test_command_cap_covers_executors_and_command_shaped_unknowns(tool, tool_input, capped):
    assert C.needs_command_cap(tool, tool_input, tool == 'Read' and not tool_input) is capped


@pytest.mark.parametrize('tool,tool_input', (
    ('Monitor', {'command': 'pwd'}), ('Workflow', {'command': 'pwd'}),
    ('Mystery', {'code': 'pwd'}), ('Mystery', {'args': 'pwd'}),
    ('Mystery', {'Command': 'pwd'}), ('Monitor', {'command': 'pwd', 'code': 'rm -rf x'}),
))
def test_command_shaped_input_of_a_non_executor_is_never_allowed(tool, tool_input):
    (actions, unclassified), result = C.canonicalise_hook(tool, tool_input, {'workdir': '.'}, CONTEXT)
    assert not isinstance(result, Allowed) and unclassified


@pytest.mark.parametrize('tool', ('Bash', 'PowerShell'))
def test_a_bare_string_tool_input_is_held_for_its_reason_not_judged(tool):
    from archeus.core.execution.command_allowlist import Reason
    (actions, unclassified), result = C.canonicalise_hook(tool, 'pwd', {'workdir': '.'}, CONTEXT)
    assert isinstance(result, Held) and result.reason is Reason.INPUT and unclassified


def test_a_huge_nested_command_value_is_bounded_and_returns_fast():
    import time
    value = [['x' * (10 << 20)]]
    deep = []
    for _ in range(50000):
        deep = [deep]
    for command in (value, deep):
        start = time.monotonic()
        (actions, unclassified), result = C.canonicalise_hook(
            'Bash', {'command': command}, {'workdir': '.'}, CONTEXT)
        assert time.monotonic() - start < 5
        assert isinstance(result, Held) and unclassified
        assert len(actions[0].argv[1]) <= C.MAX_STORED_COMMAND
        assert sum(map(len, actions[0].argv)) <= C.MAX_STORED_COMMAND + len('Bash')
