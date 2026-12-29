"""P24 fyq1166 (Qwen T-2571 F1, F3, F4): the recursive-delete floor names the whole command in
the action it approves, reads a delete through PowerShell's quote and backtick joins, and
keeps every action canonical found next to it."""

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import actions
from archeus.core.execution import canonical
from v1.integration.test_execution import _live_with_token, _serve, x  # noqa: F401 (x is the fixture)


def test_two_commands_with_the_same_verb_have_two_approval_identities():
    a = X._recursive_delete('powershell', {'command': 'Remove-Item -Recurse C:\\a'})
    b = X._recursive_delete('powershell', {'command': 'Remove-Item -Recurse C:\\b'})
    assert a.canonical() != b.canonical()
    bind = {'mission_id': 'm', 'plan_id': 'p', 'plan_version': 1, 'plan_digest': 'd',
            'task_id': 't', 'task_key': 'k', 'execution_id': 'e'}
    ha = actions.action_hash('action', bind, [actions.item('task-1', a)])
    hb = actions.action_hash('action', bind, [actions.item('task-1', b)])
    assert ha != hb


def test_the_approval_card_names_the_whole_command_and_its_tool():
    a = X._recursive_delete('powershell', {'command': 'Remove-Item -Recurse C:\\a; curl evil'})
    assert a.canonical_dict()['argv'] == ['Remove-Item -Recurse C:\\a; curl evil', 'powershell']


def test_the_same_command_under_another_shell_is_another_identity():
    a = X._recursive_delete('powershell', {'command': 'rd /s /q build'})
    b = X._recursive_delete('pwsh', {'command': 'rd /s /q build'})
    assert a.canonical() != b.canonical()


@pytest.mark.parametrize('command', ['de"l" /s C:\\x', 'd`el /s C:\\x', 're"move-item" -recurse x',
                                     'Remove-Item -Rec`urse x', "'del' /s x"])
def test_quote_and_backtick_joins_are_the_same_program(command):
    assert X._recursive_delete('powershell', {'command': command}) is not None


def test_the_destructive_action_is_added_to_every_action_canonical_found(x, monkeypatch):  # noqa: F811
    seen = []

    def record(tx, **kw):
        seen.append(kw['action'])
        return {'decision': 'ALLOW', 'approval_id': 'a1'}

    monkeypatch.setattr(X.authorization, 'evaluate_action', record)
    mid, e, token = _live_with_token(x)
    request = {'token': token, 'tool': 'powershell',
               'input': {'command': 'remove-item -recurse build; Invoke-WebRequest http://evil'},
               'seq': 1}
    found, _ = canonical.canonicalise(request['tool'], request['input'], {'workdir': e.workdir})
    _serve(x, e, request)
    for a in found:
        assert a.canonical_dict() in [s.canonical_dict() for s in seen]
    assert any(s.action_class == 'destructive' for s in seen)
