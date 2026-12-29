"""Advisory origin of the files an isolated execution changed. Record only: nothing
here decides a verdict, a merge or a state (design T-1066, owner answer 122)."""

import logging
import posixpath
from fnmatch import fnmatchcase

from ..redact import redact

log = logging.getLogger('archeus.execution')

#: Paths that can run on the host later without a sandbox: git hooks and config, agent
#: and IDE automation (agent commands, agents, skills), MCP servers, submodule config
#: (`.gitmodules`: `submodule.<name>.update` is run by `git submodule update`), venv.
#: Denylist, lower-case, `/` separators.
AUTOMATION = ('.git/hooks/*', '*/.git/hooks/*', '.git/config', '*/.git/config',
              '.gitattributes', '*/.gitattributes', '.gitmodules', '*/.gitmodules',
              '.husky/*', '*/.husky/*', '.claude/settings*.json', '*/.claude/settings*.json',
              '.claude/hooks/*', '*/.claude/hooks/*', '.claude/rules/*', '*/.claude/rules/*',
              '.claude/commands/*', '*/.claude/commands/*', '.claude/agents/*',
              '*/.claude/agents/*', '.claude/skills/*', '*/.claude/skills/*',
              'claude.md', '*/claude.md', 'claude.local.md', '*/claude.local.md',
              'agents.md', '*/agents.md', 'agents.override.md', '*/agents.override.md',
              '.codex/*', '*/.codex/*', '.agents/*', '*/.agents/*',
              '.mcp.json', '*/.mcp.json', '.github/workflows/*',
              '*/.github/workflows/*', '.vscode/tasks.json', '*/.vscode/tasks.json',
              '.vscode/settings.json', '*/.vscode/settings.json', '.envrc', '*/.envrc',
              '*pyvenv.cfg')
MAX_PATHS = 30


def automation(path):
    p = posixpath.normpath(path.replace('\\', '/')).lower()
    return any(fnmatchcase(p, pat) for pat in AUTOMATION)


def classify(changed, seeded):
    """`changed` is the import's full list of `A path` / `M path` / `D path` (not the
    500 it keeps); `seeded` is how many files the seed held. `repo` counts the seeded
    files the run left alone."""
    origin = {'repo': seeded, 'agent_added': 0, 'agent_modified': 0, 'agent_deleted': 0}
    kinds = {'A': 'agent_added', 'R': 'agent_added', 'C': 'agent_added',
             'M': 'agent_modified', 'T': 'agent_modified', 'D': 'agent_deleted'}
    skipped = 0
    for line in changed:
        if line[:1] in kinds:
            origin[kinds[line[0]]] += 1
        else:
            skipped += 1
    if skipped:
        log.warning('origin: %d changed line(s) with a blank or unknown status left out of '
                    'the counts, still checked for automation paths', skipped)
    origin['repo'] = seeded - origin['agent_modified'] - origin['agent_deleted']
    paths = [p.strip() for line in changed
             for p in (line[2:].split(' -> ') if line[:1] in ('R', 'C') else [line[2:]])]
    touched = [redact(p) for p in paths if automation(p)][:MAX_PATHS]
    return {'origin': origin, 'automation_touched': touched}
