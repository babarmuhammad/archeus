"""What each old file is (P22-H survey §2), decided from its path before any read.

Category (ADR-0045 §9): A knowledge, B kept record, C secret (listed, never
opened), D path, size and hash only. None: nothing here knows the file, so it
is `unsupported` and not opened either: it could be a secret."""

import re

_SECRET = (r'(.*/)?(\.?credentials?(\.[^/]*)?|auth\.json[^/]*|[^/]*\.(pem|key|p12|pfx))'
           r'|(.*/)?archeus-account-creds/.*')

#: inside a `.archeus` workdir: a project's, or its mirror in a harness folder
_WORKDIR = (
    (r'memory/graph\.json', 'memory-graph', 'A'),
    (r'memory/hits\.log', 'recall-hits', 'B'),
    (r'memory/dirty\.log', 'dirty-log', 'B'),
    (r'memory/worklog\.json', 'worklog', 'B'),
    (r'snapshots/.*', 'snapshots', 'B'),
    (r'plan-latest\.md', 'plan', 'A'),
    (r'session-log\.md', 'session-log', 'B'),
    (r'(plan|context)-system-prompt\.txt', 'generated-prompt', 'B'),
    (r'injected-context[^/]*\.md', 'injected-context', 'D'),
    (r'bash-log\.txt', 'bash-log', 'D'),
    (r'denied\.jsonl', 'denials', 'D'),
    (r'connections-(cache\.json|graph\.html)', 'connections', 'D'),
    (r'workspace-manifest\.json', 'workspace', 'A'),
    (r'\.gitignore', 'workdir-marker', 'D'),
)


def _under(prefix, rules):
    return tuple((prefix + p, s, c) for p, s, c in rules)


_PF = r'projects/[^/]+/'
_TRANSCRIPT = (r'(archived_)?sessions/.*\.jsonl', 'transcript', 'D')

_RULES = {
    'home': (),
    'claude': (
        (r'(archeus|claudectl)\.json', 'settings', 'A'),
        (r'last_plan\.json', 'plan', 'A'),
        (r'archeus-(agents|skills)/.*', 'library', 'A'),
        (r'archeus-loops\.json', 'loops', 'A'),
        (r'archeus-(limits|stats-cache|repostate|models|versions|self|activity)\.json'
         r'|omniroute-dead\.json|archeus-automem\.stamp|projects/last-session\.json', 'cache', 'D'),
        (r'archeus-events\.jsonl|failover\.log|archeus-update\.log', 'log', 'D'),
        (r'CLAUDE\.md', 'global-instructions', 'D'),
        (r'settings\.json', 'harness-settings', 'D'),
        (r'loop\.md', 'loop-prompt', 'D'),
        *_under(_PF + r'\.archeus/', _WORKDIR),
        (_PF + r'(tags\.json|session-[^/]*\.json|[^/]+\.name)', 'session-meta', 'A'),
        (_PF + r'system-prompt\.txt', 'system-prompt', 'A'),
        (_PF + r'(add-dirs|extra-paths)\.txt', 'extra-paths', 'A'),
        (_PF + r'memory/.*', 'harness-memory', 'D'),
        (_PF + r'.*\.jsonl', 'transcript', 'D'),
    ),
    'codex': (
        (r'config\.toml', 'harness-settings', 'D'),
        (r'state_[^/]*\.sqlite(-wal|-shm)?', 'codex-state', 'D'),
        _TRANSCRIPT,
    ),
    'pi': (
        (r'settings\.json', 'harness-settings', 'D'),
        _TRANSCRIPT,
    ),
    'project': (
        *_under(r'\.archeus/', _WORKDIR),
        (r'(CLAUDE|AGENTS)\.md', 'managed-blocks', 'A'),
        (r'\.claude/rules/archeus-mem-[^/]*\.md', 'memory-rules', 'B'),
        (r'\.claude/((agents|skills)/.*|\.archeus-(managed|agents)\.json)', 'installed-agents', 'D'),
        (r'\.claude/settings(\.local)?\.json', 'project-settings', 'D'),
        (r'\.claude/loop\.md', 'loop-prompt', 'D'),
        (r'notes/.*\.md|[^/]*handoff[^/]*\.md', 'notes', 'B'),
        (r'docs/.*\.md', 'project-docs', 'D'),
    ),
}
#: names that hold keys although their name does not say so
_HOLDS_KEYS = {'home': r'\.claude\.json.*', 'claude': r'\.claude\.json.*', 'pi': r'models\.json.*'}

#: the harness's own stores, and V1's and the harness's working copies inside a
#: project: said to exist, never read, a folder among them not entered
_EXISTS = {
    'claude': (r'history\.jsonl|file-history|plugins|teams|agents|skills|output-styles',
               'harness-state'),
    'codex': (r'history\.jsonl', 'harness-state'),
    'project': (r'\.claude/worktrees|\.archeus/(sessions|worktrees)', 'other-copies'),
}


def _matches(pattern, rel):
    return re.fullmatch(pattern, rel, re.I) is not None


def exists_only(kind, rel):
    """The store of an entry that is listed and neither read nor entered, or None."""
    pattern, store = _EXISTS.get(kind, ('(?!)', None))
    return store if _matches(pattern, rel) else None


def classify(kind, rel):
    """(store, category, read it) of the file at *rel*, a `/` path under a *kind* root."""
    if _matches(_SECRET, rel) or _matches(_HOLDS_KEYS.get(kind, '(?!)'), rel):
        return 'credentials', 'C', False
    store = exists_only(kind, rel)
    if store:
        return store, 'D', False
    if _matches(r'.*\.corrupt-[^/]*', rel):
        return 'quarantined', 'D', True
    for pattern, store, category in _RULES[kind]:
        if _matches(pattern, rel):
            return store, category, True
    return 'unsupported', None, False
