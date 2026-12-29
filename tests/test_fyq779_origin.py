"""T-9346 F2 and F5: the advisory origin counts and the automation denylist."""

from archeus.core.execution import origin


def test_a_hook_or_settings_file_in_a_subpackage_is_automation():
    assert origin.automation('pkg/.husky/pre-commit')
    assert origin.automation('pkg/.claude/settings.json')
    assert origin.automation('pkg/.claude/hooks/x.py')
    assert origin.automation('pkg/.vscode/tasks.json')
    assert not origin.automation('pkg/docs/readme.md')
