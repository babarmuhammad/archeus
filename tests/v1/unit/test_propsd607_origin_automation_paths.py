"""T-3479: the `AUTOMATION` denylist names "agent and IDE automation" in its own
header (origin.py:10-12) but carries no agent-automation or submodule shapes —
`.claude/commands/*`, `.claude/agents/*`, `.claude/skills/*`, `.gitmodules` — so a
run that plants them is never flagged for the human review this record exists to
trigger (review 9605 finding 10).

Pure string classification: `automation()` and `classify()` are pure
(`redact`/`fnmatchcase` only), and the repo's own tests call them directly
(`tests/test_fyq429_rows.py:48-49`, `tests/test_fyq361_codex16.py:59`).
"""

import pytest

from archeus.core.execution import origin

# The six shapes the tuple is missing, in both spellings (bare and depth-prefixed,
# which `fnmatchcase`'s `*` crosses separators for), plus the case-insensitive
# spelling `automation()` reaches by lowercasing before `fnmatchcase`.
MISSING = [
    '.claude/commands/deploy.md',
    'sub/.claude/commands/deploy.md',
    '.claude/agents/reviewer.md',
    'pkg/.claude/skills/build/SKILL.md',
    '.gitmodules',
    'nested/.gitmodules',
    '.Claude/Commands/X.MD',
]


@pytest.mark.parametrize('path', MISSING)
def test_agent_automation_and_submodule_paths_are_flagged(path):
    assert origin.automation(path) is True


@pytest.mark.parametrize('path', MISSING)
def test_classify_reports_them_as_automation_touched(path):
    assert origin.classify(['A ' + path], 0)['automation_touched'] == [path]


# Controls, green on both sides of the fix: what the tuple already caught stays
# caught, what it never should catch stays uncaught — the last two guard the new
# patterns against swallowing near-miss ordinary files (a `gitmodules.md` is not
# `.gitmodules`, a directory *named* `pyvenv` is not `*pyvenv.cfg`).
@pytest.mark.parametrize('path', [
    '.claude/settings.local.json',
    'x/.git/hooks/pre-commit',
    '.gitattributes',
])
def test_existing_automation_paths_still_flagged(path):
    assert origin.automation(path) is True


@pytest.mark.parametrize('path', [
    'src/app.py',
    'README.md',
    '.claude/notes.md',
    'docs/gitmodules.md',
    'src/pyvenv/notes.txt',
])
def test_ordinary_paths_still_not_flagged(path):
    assert origin.automation(path) is False


@pytest.mark.parametrize('path', [
    'src/app.py',
    '.claude/notes.md',
    'docs/gitmodules.md',
])
def test_classify_reports_nothing_for_ordinary_paths(path):
    assert origin.classify(['A ' + path], 0)['automation_touched'] == []
