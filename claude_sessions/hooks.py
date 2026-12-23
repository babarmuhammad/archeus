"""Hooks manager — template, toggle, and remove Claude Code hooks in
settings.json (user scope ~/.claude/settings.json).

Hooks fire shell commands / prompts on tool events (PreToolUse, PostToolUse,
Stop, ...). This edits the `hooks` block; disabled hooks are parked under
`hooks_disabled` so they round-trip without losing config.
"""

import json
import os
import re
import sys

# waiver: `settings_path` below stays the cfgdir=None answer on purpose —
# see settings_path_for. Nine tests monkeypatch that attribute, and every
# account-aware caller passes a cfgdir instead of relying on it.
from .config import W, config_dir
from .ui import menu, text_input, flash, pause, confirm, _cls
from . import config as _c
from . import jsonstore
from . import render

settings_path = os.path.join(config_dir, 'settings.json')

# Valid Claude Code hook events.
#: All 31 of them. The manager used to know 18, which meant the other 13 could
#: neither be placed nor even SEEN — a hook someone had configured by hand in
#: one of those events was invisible in a screen that claimed to list them.
#: The value is the matcher's meaning, or '' where the event takes none; the
#: manager uses it to prompt for the right thing instead of a generic string.
EVENT_MATCHERS = {
    'PreToolUse': 'tool name',
    'PostToolUse': 'tool name',
    'PostToolUseFailure': 'tool name',
    'PostToolBatch': '',
    'UserPromptSubmit': '',
    'UserPromptExpansion': 'command name',
    'Stop': '',
    'StopFailure': 'error type',
    'SubagentStart': 'agent type',
    'SubagentStop': 'agent type',
    'SessionStart': 'startup | resume | clear | compact | fork',
    'SessionEnd': 'end reason',
    'Setup': 'init | maintenance',
    'Notification': 'notification type',
    'MessageDisplay': '',
    'PreCompact': 'manual | auto',
    'PostCompact': 'manual | auto',
    'InstructionsLoaded': 'load reason',
    'PermissionRequest': 'tool name',
    'PermissionDenied': 'tool name',
    'ConfigChange': 'configuration source',
    'CwdChanged': '',
    'DirectoryAdded': '',
    'WorktreeCreate': '',
    'WorktreeRemove': '',
    'TaskCreated': '',
    'TaskCompleted': '',
    'TeammateIdle': '',
    'FileChanged': 'filenames to watch',
    'Elicitation': 'MCP server name',
    'ElicitationResult': 'MCP server name',
}

EVENTS = set(EVENT_MATCHERS)

#: When each event fires, said the way a person would say it.
#:
#: `PreToolUse` is Claude Code's vocabulary, not the reader's, and a hooks
#: screen that lists nothing but those names cannot be read by someone who has
#: not already memorised them. The raw name still shows — it is what the
#: documentation and settings.json use — but the phrase leads.
#:
#: A missing key degrades to the raw event name at every call site, so a new
#: Claude Code event never renders as a blank.
EVENT_WHEN = {
    'PreToolUse': 'before Claude runs a tool',
    'PostToolUse': 'after a tool has run',
    'PostToolUseFailure': 'after a tool failed',
    'PostToolBatch': 'after a batch of tools has run',
    'UserPromptSubmit': 'when you send a message',
    'UserPromptExpansion': 'when you type a slash command',
    'Stop': 'when Claude finishes a turn',
    'StopFailure': 'when a turn ends in an error',
    'SubagentStart': 'when a subagent starts',
    'SubagentStop': 'when a subagent finishes',
    'SessionStart': 'when a session starts',
    'SessionEnd': 'when a session ends',
    'Setup': 'on first setup, and on maintenance runs',
    'Notification': 'when Claude Code notifies you',
    'MessageDisplay': 'when a message is shown to you',
    'PreCompact': 'before the context is compacted',
    'PostCompact': 'after the context is compacted',
    'InstructionsLoaded': 'after CLAUDE.md and the rules are loaded',
    'PermissionRequest': 'when Claude asks you for permission',
    'PermissionDenied': 'when a permission is refused',
    'ConfigChange': 'when a settings file changes',
    'CwdChanged': 'when the working directory changes',
    'DirectoryAdded': 'when a directory joins the session',
    'WorktreeCreate': 'when a git worktree is created',
    'WorktreeRemove': 'when a git worktree is removed',
    'TaskCreated': 'when a task is created',
    'TaskCompleted': 'when a task completes',
    'TeammateIdle': 'when a teammate agent goes idle',
    'FileChanged': 'when a watched file changes',
    'Elicitation': 'when an MCP server asks you something',
    'ElicitationResult': 'after you answer an MCP server',
}


_OPEN_TAIL = ' || exit 0'


def _py_hook(script, args='', fail=0):
    """Absolute `"<python>" "<claude_sessions/script>" <args>` — runs regardless of
    the hook shell (bash/cmd/pwsh) and doesn't depend on $-expansion. `fail` adds
    `|| exit <fail>` for a missing interpreter or script (shell 127, python 2):
    2 for a guard, so the gate fails closed; 0 (the default) for every other hook,
    which must never block the prompt, the stop or a tool. PowerShell cannot parse
    `||`, so no command built here may run under PowerShell."""
    import sys
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), script)
    tail = f' {args}' if args else ''
    suffix = '' if fail is None else f' || exit {fail}'
    return f'"{sys.executable}" "{p}"{tail}{suffix}'


def _beep(times):
    """An audible ping, per platform. PowerShell's [console]::beep exists only
    on Windows; macOS has afplay/osascript, and a POSIX terminal takes a bare
    BEL, which `printf` emits without needing a subshell that supports \\a."""
    if os.name == 'nt':
        one = '[console]::beep(%d,%d)' % (800 if times == 1 else 1000,
                                          200 if times == 1 else 150)
        return 'powershell -c "%s"%s' % (';'.join([one] * times), _OPEN_TAIL)
    if sys.platform == 'darwin':
        return ';'.join(['osascript -e "beep"'] * times) + _OPEN_TAIL
    return "printf '%s'" % (r'\a' * times) + _OPEN_TAIL


def _guard(field, pattern, msg):
    """A PreToolUse guard: block (exit 2) when tool_input[field] matches pattern.
    Runs guard_hook.py via Python (shell-agnostic; no PowerShell/bash quirks).
    Fails closed: a guard that cannot run blocks the tool rather than letting it through."""
    return _py_hook('guard_hook.py', f'{field} "{pattern}" "{msg}"', fail=2)


def _fmt(bin_name, cmd):
    """Formatter guarded so a MISSING binary is a silent no-op, not an error
    (POSIX shell — the hook shell on this setup). Edit for cmd-only shells."""
    return f'command -v {bin_name} >/dev/null 2>&1 && {cmd} || true'


# Secret file names, shared by the file-path and the shell-write guards of protect-secret-write.
_SECRET_NAMES = '\\.env|credentials|id_rsa|id_ed25519|id_ecdsa|\\.pem|\\.pfx|\\.key\\b|\\.p12|\\.npmrc|\\.netrc|\\.jks|\\.keystore'

# Ready-made hooks the user can drop in. Blocks use a bundled Python guard
# (shell-agnostic); formatters are guarded so a missing tool won't error.
TEMPLATES = {
    # ── formatting / quality ──────────────────────────────────
    'prettier-on-edit': {
        'cat': 'Formatting',
        'event': 'PostToolUse',
        'entry': {'matcher': 'Edit|Write|MultiEdit',
                  'hooks': [{'type': 'command', 'command': _fmt('prettier', 'prettier --write .')}]},
        'desc': 'Prettier-format the project after every edit',
    },
    'ruff-format-python': {
        'cat': 'Formatting',
        'event': 'PostToolUse',
        'entry': {'matcher': 'Edit|Write|MultiEdit',
                  'hooks': [{'type': 'command',
                             'command': _fmt('ruff', 'ruff format . && ruff check --fix .')}]},
        'desc': 'Ruff format + autofix Python after edits',
    },
    'eslint-fix-on-edit': {
        'cat': 'Formatting',
        'event': 'PostToolUse',
        'entry': {'matcher': 'Edit|Write|MultiEdit',
                  'hooks': [{'type': 'command', 'command': _fmt('eslint', 'eslint --fix .')}]},
        'desc': 'ESLint --fix after every edit',
    },
    'gofmt-on-edit': {
        'cat': 'Formatting',
        'event': 'PostToolUse',
        'entry': {'matcher': 'Edit|Write|MultiEdit',
                  'hooks': [{'type': 'command', 'command': _fmt('gofmt', 'gofmt -w .')}]},
        'desc': 'gofmt the project after edits',
    },
    'run-tests-on-stop': {
        # not Formatting, though it sits under that heading: it runs the suite.
        # docs/hooks.md already calls it out as the one that fits no family.
        'cat': 'Tests',
        'event': 'Stop',
        'entry': {'hooks': [{'type': 'command', 'command': _fmt('pytest', 'pytest -q')}]},
        'desc': 'Run pytest when Claude finishes a turn',
    },
    # ── safety / guardrails (exit 2 blocks the tool) ──────────
    'block-rm-rf': {
        'cat': 'Safety guardrails',
        'event': 'PreToolUse',
        'entry': {'matcher': 'Bash|PowerShell',
                  'hooks': [{'type': 'command', 'command': _guard(
                      'command',
                      '\\b(?:rm(?=\\s)(?=[^;&|\\n]*(?:\\s-\\w*[rR]|\\s--recursive))(?=[^;&|\\n]*(?:\\s-\\w*[fF]|\\s--force))'
                      '|(?i:(?:remove-item|ri)(?=\\s)(?=[^;&|\\n]*\\s-(?:r|re|rec|recu|recur|recurs|recurse)\\b)'
                      '(?=[^;&|\\n]*\\s-(?:f|fo|for|forc|force)\\b))'
                      '|(?i:(?:rd|rmdir)(?=\\s)(?=[^;&|\\n]*\\s/s\\b))'
                      '|(?i:(?:powershell|pwsh)\\b[^;&|\\n]*\\s-(?:e|ec|en|enc|enco|encod|encode|encoded|encodedc'
                      '|encodedco|encodedcom|encodedcomm|encodedcomma|encodedcomman|encodedcommand)\\b))',
                      'rm -rf blocked')}]},
        'desc': 'Block rm -rf commands',
    },
    'block-git-reset-hard': {
        'cat': 'Safety guardrails',
        'event': 'PreToolUse',
        'entry': {'matcher': 'Bash|PowerShell',
                  'hooks': [{'type': 'command',
                             'command': _guard('command', 'git(?:\\s+(?:-[Cc]\\s*\\S+|--\\S+))*\\s+reset\\s+--hard',
                                               'git reset --hard blocked')}]},
        'desc': 'Block git reset --hard',
    },
    'block-force-push': {
        'cat': 'Safety guardrails',
        'event': 'PreToolUse',
        'entry': {'matcher': 'Bash|PowerShell',
                  'hooks': [{'type': 'command',
                             'command': _guard('command', 'push.*(--force|\\s-\\w*f|\\s\\+\\S)', 'force push blocked')}]},
        'desc': 'Block git push --force',
    },
    'block-sudo': {
        'cat': 'Safety guardrails',
        'event': 'PreToolUse',
        'entry': {'matcher': 'Bash|PowerShell',
                  'hooks': [{'type': 'command', 'command': _guard('command', '\\bsudo\\b', 'sudo blocked')}]},
        'desc': 'Block sudo commands',
    },
    'block-curl': {
        'cat': 'Safety guardrails',
        'event': 'PreToolUse',
        'entry': {'matcher': 'Bash|PowerShell',
                  'hooks': [{'type': 'command', 'command': _guard('command', '\\bcurl\\b', 'curl blocked')}]},
        'desc': 'Block bash curl commands',
    },
    'protect-env-read': {
        'cat': 'Safety guardrails',
        'event': 'PreToolUse',
        'entry': {'matcher': 'Read|Grep|Bash|PowerShell',
                  'hooks': [{'type': 'command', 'command': _guard('file_path', '(?i)\\.env', 'refusing to read .env')},
                            {'type': 'command', 'command': _guard('path', '(?i)\\.env', 'refusing to read .env')},
                            {'type': 'command', 'command': _guard('glob', '(?i)\\.env', 'refusing to read .env')},
                            {'type': 'command', 'command': _guard('command', '(?i)\\.env\\b|\\.e[*?\\[]|\\.en[*?\\[]|\\.[*?\\[]nv\\b', 'refusing to read .env')}]},
        'desc': 'Block reading .env files (secrets)',
    },
    'protect-secret-write': {
        'cat': 'Safety guardrails',
        'event': 'PreToolUse',
        'entry': {'matcher': 'Write|Edit|MultiEdit|Bash|PowerShell',
                  'hooks': [{'type': 'command',
                             'command': _guard('file_path', '(?i)' + _SECRET_NAMES,
                                               'refusing to write to a secret file')},
                            {'type': 'command',
                             'command': _guard('command', '(?i)(?:>|\\btee\\b|\\bset-content\\b|\\badd-content\\b|\\bout-file\\b)'
                                                          '[^;&|\\n]*(?:' + _SECRET_NAMES + ')',
                                               'refusing to write to a secret file')}]},
        'desc': 'Block writing to .env / credential files',
    },
    # ── audit / notifications / context ───────────────────────
    'log-bash-commands': {
        'cat': 'Audit & notifications',
        'event': 'PostToolUse',
        'entry': {'matcher': 'Bash',
                  'hooks': [{'type': 'command', 'command': _py_hook('logbash_hook.py')}]},
        'desc': 'Append every Bash command to .archeus/bash-log.txt',
    },
    'notify-on-stop': {
        'cat': 'Audit & notifications',
        'event': 'Stop',
        'entry': {'hooks': [{'type': 'command', 'command': _beep(1)}]},
        'desc': 'Beep when Claude finishes a turn',
    },
    'notify-on-input-needed': {
        'cat': 'Audit & notifications',
        'event': 'Notification',
        'entry': {'hooks': [{'type': 'command', 'command': _beep(2)}]},
        'desc': 'Double-beep when Claude needs your input',
    },
    'session-start-git-status': {
        'cat': 'Audit & notifications',
        'event': 'SessionStart',
        'entry': {'hooks': [{'type': 'command', 'command': 'git status -sb || exit 0'}]},
        'desc': 'Inject git branch + status at session start',
    },
    'minimal-code': {
        'cat': 'Audit & notifications',
        'event': 'SessionStart',
        'entry': {'hooks': [{'type': 'command', 'command': _py_hook('minimalcode_hook.py')}]},
        'desc': 'Inject a compact code-minimization rule each session (anti over-engineering)',
    },
    # ── token savers ──────────────────────────────────────────
    'concise-output': {
        'cat': 'Token savers',
        'event': 'SessionStart',
        'entry': {'hooks': [{'type': 'command', 'command': _py_hook('concise_hook.py')}]},
        'desc': 'Cut output tokens: no narration, no re-printed code (saves tokens)',
    },
    'suggest-subagent': {
        'cat': 'Token savers',
        'event': 'UserPromptSubmit',
        'entry': {'hooks': [{'type': 'command', 'command': _py_hook('agentnudge_hook.py')}]},
        'desc': 'Name the project subagent that fits your prompt (keyword match, no model call)',
    },
    'filter-test-output': {
        'cat': 'Token savers',
        'event': 'PreToolUse',
        'entry': {'matcher': 'Bash',
                  'hooks': [{'type': 'command', 'command': _py_hook('testfilter_hook.py')}]},
        'desc': 'Pipe pytest/npm test/go test output through a failures-only filter (saves tokens)',
    },
    # ── lifecycle events archeus has a specific reason to want ──────
    # Two of these replace approximations with the real signal.
    'reinject-after-compact': {
        'cat': 'Lifecycle',
        # THE one worth having. archeus already advertises "context-loss
        # insurance after /compact", but until PostCompact existed the only
        # available moment was SessionStart — i.e. before the loss, not after
        # it. This fires on the far side of a compaction, when the context has
        # actually been thrown away and re-injecting memory is the whole point.
        'event': 'PostCompact',
        'entry': {'hooks': [{'type': 'command', 'command': _py_hook('recall_hook.py')}]},
        'desc': 'Re-inject project memory right after /compact discards the context',
    },
    'memory-stale-on-change': {
        'cat': 'Lifecycle',
        # This preset had never worked. It was bound to `FileChanged`, whose
        # matcher is a list of literal FILENAMES to watch (built for `.env`-style
        # sentinels), not a glob over a codebase — and it invoked worklog_hook,
        # which does not touch memory at all. PostToolUse on the edit tools is
        # the signal that actually exists: it fires after every successful edit
        # and its payload carries the file path.
        'event': 'PostToolUse',
        'entry': {'matcher': 'Edit|Write|NotebookEdit',
                  'hooks': [{'type': 'command',
                             'command': _py_hook('memdirty_hook.py')}]},
        'desc': ('Record the files Claude edits, so auto-memory re-extracts just '
                 'those (edits made outside Claude Code are still caught by the '
                 'periodic scan)'),
    },
    'log-permission-denials': {
        'cat': 'Lifecycle',
        # feeds the permission-fatigue work: what actually gets denied, rather
        # than what someone guessed would be. --denied writes the STRUCTURED
        # sidecar (.archeus/denied.jsonl); without the flag this same script
        # is the plain bash log, where a denial was indistinguishable from a
        # success and every non-Bash denial was dropped on the floor.
        'event': 'PermissionDenied',
        'entry': {'hooks': [{'type': 'command',
                             'command': _py_hook('logbash_hook.py', '--denied')}]},
        'desc': 'Record every denied permission (tool, target, reason) so the '
                'allowlist and auto-mode proposals learn from real ones',
    },
    'notify-on-subagent-finish': {
        'cat': 'Lifecycle',
        'event': 'SubagentStop',
        'entry': {'hooks': [{'type': 'command',
                             'command': 'echo "subagent finished" || exit 0'}]},
        'desc': 'Print a line when a subagent finishes (swap the command for your notifier)',
    },
    'learn-on-session-end': {
        'cat': 'Lifecycle',
        # the natural trigger for the auto-memory cycle: a session that just
        # ended is a session worth mining
        'event': 'SessionEnd',
        'entry': {'hooks': [{'type': 'command', 'command': _py_hook('worklog_hook.py')}]},
        'desc': 'Record the session on exit so auto-memory has it to learn from',
    },
    'log-failed-tools': {
        'cat': 'Lifecycle',
        # a turn that failed is the one worth reading back later, and it is
        # exactly what PostToolUse cannot see
        'event': 'PostToolUseFailure',
        'entry': {'hooks': [{'type': 'command', 'command': _py_hook('logbash_hook.py')}]},
        'desc': 'Record every tool failure alongside the bash log',
    },
    'log-failed-turns': {
        'cat': 'Lifecycle',
        'event': 'StopFailure',
        'entry': {'hooks': [{'type': 'command', 'command': _py_hook('logbash_hook.py')}]},
        'desc': 'Record turns that ended in failure rather than completion',
    },
    'audit-loaded-context': {
        'cat': 'Lifecycle',
        # pairs with the Context Weight Audit: that screen ESTIMATES what will
        # load, this says what actually did
        'event': 'InstructionsLoaded',
        'entry': {'hooks': [{'type': 'command', 'command': _py_hook('logbash_hook.py')}]},
        'desc': 'Record what context actually loaded (pairs with the context audit)',
    },
    'notify-config-change': {
        'cat': 'Lifecycle',
        'event': 'ConfigChange',
        'entry': {'hooks': [{'type': 'command', 'command': _beep(1)}]},
        'desc': 'Beep when something changes settings.json under you',
    },
    'memory-stale-on-cwd-change': {
        'cat': 'Lifecycle',
        'event': 'CwdChanged',
        'entry': {'hooks': [{'type': 'command', 'command': _py_hook('worklog_hook.py')}]},
        'desc': 'Re-evaluate project memory when the session changes directory',
    },
    'notify-teammate-idle': {
        'cat': 'Lifecycle',
        'event': 'TeammateIdle',
        'entry': {'hooks': [{'type': 'command', 'command': _beep(2)}]},
        'desc': 'Double-beep when an agent teammate goes idle and needs work',
    },
}


#: the two blocks a hook can live in. A reader that walks only 'hooks' makes a
#: hook disabled in one surface VANISH from the other, which is worse than
#: showing it: the user disables it in the TUI and the GUI offers to install it
#: again.
HOOK_STATE_KEYS = ('hooks', 'hooks_disabled')


#: the shape every command below writes: quoted interpreter, quoted script
_OUR_CMD = re.compile(r'"[^"]+" "([^"]+)"(?: \|\| exit 0)?')


_PKG = os.path.dirname(os.path.abspath(__file__))


def former_script(path):
    """Is *path* a script a former installation of this package left behind (a
    moved checkout or venv): absolute, in a directory named like the package, and
    gone. A relative path resolves where the hook runs, never here, so its absence
    says nothing; `migrate._repoint` repairs by this rule too."""
    return (os.path.isabs(path) and not os.path.exists(path)
            and os.path.normcase(os.path.basename(os.path.dirname(path)))
            == os.path.normcase(os.path.basename(_PKG)))


def _is_ours(h, script):
    """Is hook *h* Archeus's *script*: the shape we write, naming this
    installation's copy or a former one's. `python /company/status_hook.py` is
    someone else's, and so is a script of the same name anywhere else."""
    m = _OUR_CMD.fullmatch(str(h.get('command', '')).strip()) if isinstance(h, dict) else None
    if not m:
        return False
    if os.path.exists(m.group(1)):
        try:
            return os.path.samefile(m.group(1), os.path.join(_PKG, script))
        except OSError:
            return False
    path = os.path.normcase(os.path.normpath(m.group(1)))
    return (path == os.path.normcase(os.path.join(_PKG, script))
            or (os.path.basename(path) == os.path.normcase(script) and former_script(m.group(1))))


def _memory_hook_command():
    return _py_hook('recall_hook.py')


@_c.edits_settings
def install_memory_hook(cfgdir=None):
    """Idempotently install (or repair) the UserPromptSubmit recall hook in
    user-scope settings.json. Returns True when present after the call."""
    s = _load(cfgdir)
    hooks = s.setdefault('hooks', {})
    if not isinstance(hooks, dict):
        return False
    entries = hooks.setdefault('UserPromptSubmit', [])
    if not isinstance(entries, list):
        return False
    cmd = _memory_hook_command()
    pairs = list(_ours_pairs(s, 'UserPromptSubmit', 'recall_hook.py'))
    if not pairs:
        entries.append({'hooks': [{'type': 'command', 'command': cmd, 'timeout': 5}]})
        return _save(s, cfgdir)
    changed = False
    for _e, h in pairs:
        if h.get('command') != cmd:      # stale python/repo path → repair every copy
            h['command'] = cmd
            h['timeout'] = 5
            changed = True
    return _save(s, cfgdir) if changed else True


def uninstall_memory_hook(cfgdir=None):
    """Remove the recall hook from user-scope settings.json."""
    return _remove_ours(cfgdir, 'recall_hook.py', ('UserPromptSubmit',), HOOK_STATE_KEYS)


def memory_hook_installed(cfgdir=None):
    return any(True for _ in _ours_pairs(_load(cfgdir), 'UserPromptSubmit', 'recall_hook.py'))


# ── recent-work (worklog) hook: SessionStart inject + SessionEnd capture ──

def _worklog_hook_command():
    return _py_hook('worklog_hook.py')


# one script serves both events; per-project opt-in is checked inside the script.
# SessionEnd, NOT Stop: Stop fires on EVERY turn and the capture re-streams the
# whole growing transcript each time. The capture is heuristic and only needs to
# run once, when the session is actually over.
_WORKLOG_EVENTS = ('SessionStart', 'SessionEnd')


@_c.edits_settings
def install_worklog_hook(cfgdir=None):
    """Idempotently install (or repair) the recent-work hook on SessionStart +
    SessionEnd in user-scope settings.json. Returns True when present after."""
    if not isinstance(_load(cfgdir).get('hooks', {}), dict):
        return False
    stale = [e for e in _worklog_events(_load(cfgdir)) if e not in _WORKLOG_EVENTS]
    if stale:
        _remove_ours(cfgdir, 'worklog_hook.py', stale, HOOK_STATE_KEYS)
    s = _load(cfgdir)
    hooks = s.setdefault('hooks', {})
    if not isinstance(hooks, dict):
        return False
    cmd = _worklog_hook_command()
    changed = False
    for event in _WORKLOG_EVENTS:
        ours = [h for _e, h in _ours_pairs(s, event, 'worklog_hook.py')]
        for h in ours:
            if h.get('command') != cmd:
                h['command'] = cmd
                h['timeout'] = 10
                changed = True
        if not ours:
            entries = hooks.setdefault(event, [])
            if not isinstance(entries, list):
                return False
            entries.append({'hooks': [{'type': 'command', 'command': cmd, 'timeout': 10}]})
            changed = True
    return _save(s, cfgdir) if changed else True


def _worklog_events(s):
    """Every event holding our worklog hook, enabled or disabled. A Stop entry an
    older build left behind is still ours, so the sweep and the installed check
    cannot stop at the events the installer writes today."""
    events = {e for k in HOOK_STATE_KEYS if isinstance(s.get(k), dict) for e in s[k]}
    return sorted(e for e in events if any(True for _ in _ours_pairs(s, e, 'worklog_hook.py')))


@_c.edits_settings
def uninstall_worklog_hook(cfgdir=None):
    return _remove_ours(cfgdir, 'worklog_hook.py', _worklog_events(_load(cfgdir)), HOOK_STATE_KEYS)


def worklog_hook_installed(cfgdir=None):
    return bool(_worklog_events(_load(cfgdir)))


# ── session status: working / needs input / idle ─────────────
#
# Opt-in from the hooks menu, never installed on its own. It writes to the same
# user-level settings.json the other hooks here do and nowhere else; the hook
# script touches no credentials, only a per-session state file.
_STATUS_EVENTS = ('UserPromptSubmit', 'Notification', 'Stop', 'SessionEnd')


def _status_hook_command():
    # a moved or deleted checkout makes python exit 2, which blocks the prompt or the stop
    return _py_hook('status_hook.py', fail=0)


def _ours_pairs(s, event, script):
    """(entry, hook) for our *script* under *event*, enabled or disabled, skipping foreign junk."""
    for key in HOOK_STATE_KEYS:
        block = s.get(key)
        entries = block.get(event) if isinstance(block, dict) else None
        for e in entries if isinstance(entries, list) else []:
            hs = e.get('hooks') if isinstance(e, dict) else None
            for h in hs if isinstance(hs, list) else []:
                if isinstance(h, dict) and _is_ours(h, script):
                    yield e, h


def _status_hooks(s, event):
    return (h for _, h in _ours_pairs(s, event, 'status_hook.py'))


@_c.edits_settings
def install_status_hook(cfgdir=None):
    """Idempotently install (or repair) the status hook on its events. A disabled
    copy counts as installed. False when settings.json has a shape it cannot add to."""
    s = _load(cfgdir)
    hooks = s.setdefault('hooks', {})
    if not isinstance(hooks, dict):
        return False
    cmd = _status_hook_command()
    changed = False
    for event in _STATUS_EVENTS:
        ours = list(_status_hooks(s, event))
        for h in ours:
            # both fields of the shape this installer writes: a hand-edited or deleted
            # timeout would otherwise never be repaired once the command matches
            if h.get('command') != cmd or h.get('timeout') != 5:
                h['command'] = cmd
                h['timeout'] = 5
                changed = True
        if not ours:
            entries = hooks.setdefault(event, [])
            if not isinstance(entries, list):
                return False
            entries.append({'hooks': [{'type': 'command', 'command': cmd, 'timeout': 5}]})
            changed = True
    return _save(s, cfgdir) if changed else True


def uninstall_status_hook(cfgdir=None):
    """Remove only our entries, enabled or disabled; a foreign hook sharing an entry stays."""
    return _remove_ours(cfgdir, 'status_hook.py', _STATUS_EVENTS, HOOK_STATE_KEYS)


def status_hook_installed(cfgdir=None):
    s = _load(cfgdir)
    return all(any(True for _ in _status_hooks(s, event)) for event in _STATUS_EVENTS)


# ── account rotation: StopFailure on a rate limit ────────────
#
# The one archeus hook that is not about memory. Every other place rotation
# reaches is a process archeus spawns; a Claude Code session you are SITTING IN
# is not one of those, and Claude Code is the only thing that knows its turn
# just died on a limit. `StopFailure` with the `rate_limit` matcher IS that
# event, and it had no hook on it — which is the whole reason a full account in
# a terminal produced silence.
_LIMIT_MATCHER = 'rate_limit'


def _limit_hook_command():
    return _py_hook('limit_hook.py')


@_c.edits_settings
def install_limit_hook(cfgdir=None):
    """Idempotently install (or repair) the rotation hook. True when present."""
    s = _load(cfgdir)
    hooks = s.setdefault('hooks', {})
    if not isinstance(hooks, dict):
        return False
    entries = hooks.setdefault('StopFailure', [])
    if not isinstance(entries, list):
        return False
    cmd = _limit_hook_command()
    pairs = list(_ours_pairs(s, 'StopFailure', 'limit_hook.py'))
    changed = False
    for entry, h in pairs:
        # a stale interpreter or checkout path is a repair, not a second entry.
        # The matcher is repaired only when our hook is alone in its entry: a
        # foreign hook sharing the entry keeps the matcher it was written with.
        sole = len(entry.get('hooks') or []) == 1
        if h.get('command') != cmd or (sole and entry.get('matcher') != _LIMIT_MATCHER):
            h['command'] = cmd
            h['timeout'] = 20
            if sole:
                entry['matcher'] = _LIMIT_MATCHER
            changed = True
    if pairs:
        return _save(s, cfgdir) if changed else True
    entries.append({'matcher': _LIMIT_MATCHER,
                    # 20s, not the 5 the recall hook takes: in `auto` this spawns
                    # a terminal, and a hook killed half way through that is a
                    # window that never opens.
                    'hooks': [{'type': 'command', 'command': cmd, 'timeout': 20}]})
    return _save(s, cfgdir)


def uninstall_limit_hook(cfgdir=None):
    return _remove_ours(cfgdir, 'limit_hook.py', ('StopFailure',), HOOK_STATE_KEYS)


def limit_hook_installed(cfgdir=None):
    return any(True for _ in _ours_pairs(_load(cfgdir), 'StopFailure', 'limit_hook.py'))


def settings_path_for(cfgdir=None):
    """The settings.json of ONE account — the active one when cfgdir is None.

    `settings_path` deliberately stays the cfgdir=None answer instead of being
    recomputed from `_c.config_dir` here. It is bound at import, which is the
    bug this parameter exists to fix, but it is also the attribute nine tests
    monkeypatch to redirect writes into a tmp dir. Keeping it as the default
    means every one of those still works and the diff stays confined to the
    accessors, rather than becoming a nine-file test rewrite for no behaviour.
    """
    return os.path.join(cfgdir, 'settings.json') if cfgdir else settings_path


def account_dirs():
    """[(name, dir)] for every account, default first. The fan-out target for
    anything that installs into settings.json: a hook or a statusline the user
    asked for is a property of THEM, not of whichever account happened to be
    active when the module was imported."""
    return _c.all_config_dirs()


def across_accounts(fn, *args, **kw):
    """Run an account-scoped accessor against EVERY account -> {name: result}.

    Every `install_*`/`uninstall_*`/`*_installed` below takes `cfgdir`, so one
    helper covers all of them and there is no per-feature `_all` variant to
    forget to add. Returning a dict per account rather than a single bool is
    deliberate: the interesting state is PARTIAL installation, which is what a
    machine looks like after the pre-fix single-account behaviour, and a
    collapsed bool cannot express it.
    """
    return {name: fn(*args, cfgdir=d, **kw) for name, d in account_dirs()}


def _load(cfgdir=None):
    """Claude Code's own settings.json. Read without quarantine: Claude rewrites
    it while archeus runs, so an unparseable read is most likely a live write in
    flight, and moving the user's file aside would drop its permissions and
    outputStyle from the live copy. The path is marked unreadable instead, and
    _save refuses to write over it."""
    from . import jsonstore
    return jsonstore.load(settings_path_for(cfgdir), expect=dict, quarantine=False)


def _unreadable(cfgdir=None):
    return jsonstore.refused(settings_path_for(cfgdir))


def _save(d, cfgdir=None):
    # *d* was built from a read that failed, so it lacks the user's keys
    if _unreadable(cfgdir):
        return False
    return _c.write_json_atomic(settings_path_for(cfgdir), d)


@_c.edits_settings
def _remove_ours(cfgdir, script, events, keys=('hooks',)):
    """Drop our *script* hooks under *events*. An entry or block of a shape this
    code does not own is skipped, never written over, so a foreign item beside
    ours survives and a list-shaped block is left as it is."""
    s = _load(cfgdir)
    if _unreadable(cfgdir):
        return False
    changed = False
    for key in keys:
        block = s.get(key)
        if not isinstance(block, dict):
            continue
        for event in events:
            entries = block.get(event)
            if not isinstance(entries, list):
                continue
            touched = False
            for entry in list(entries):
                hs = entry.get('hooks') if isinstance(entry, dict) else None
                if not isinstance(hs, list):
                    continue
                kept = [h for h in hs if not _is_ours(h, script)]
                if len(kept) != len(hs):
                    touched = True
                    if kept:
                        entry['hooks'] = kept
                    else:
                        entries.remove(entry)
            if touched:
                changed = True
                if not entries:
                    block.pop(event)
    return _save(s, cfgdir) if changed else True


def _count(block):
    return sum(len(v) if isinstance(v, list) else 0 for v in (block or {}).values())


def _obj(s, key):
    """settings[key] when it is an object, else {}: a hand-edited list or string."""
    v = s.get(key)
    return v if isinstance(v, dict) else {}


def _holds(s, event, *keys):
    """Every block in *keys* is an object whose *event* value is a list or absent."""
    for k in keys:
        if k is None:
            continue
        block = s.get(k, {})
        if not isinstance(block, dict) or not isinstance(block.get(event, []), list):
            return False
    return True


def _entry_commands(entry):
    """All hook command strings inside one settings entry."""
    hs = entry.get('hooks') if isinstance(entry, dict) else None
    if not isinstance(hs, list):
        return []
    return [str(h.get('command', '')) for h in hs if isinstance(h, dict)]


# bundled hook scripts → friendly name (matcher/event alone can't tell them apart)
_SCRIPT_LABELS = {
    'recall_hook.py': 'recall (project memory)',
    'worklog_hook.py': 'recent-work memory',
    'minimalcode_hook.py': 'minimal-code',
    'concise_hook.py': 'concise-output',
    'testfilter_hook.py': 'filter-test-output',
    'guard_hook.py': 'guard/block',
    'logbash_hook.py': 'log-bash-commands',
    'agentnudge_hook.py': 'suggest-subagent',
    'memdirty_hook.py': 'memory stale-on-edit',
    'limit_hook.py': 'account rotation on limit',
    'status_hook.py': 'session status',
}


#: `_py_hook` bakes `sys.executable` into the command, and that is
#: `pythonw.exe` when archeus runs as a GUI but `python.exe` from a console.
#: The same template installed from the two shells therefore produced two
#: strings that were not equal — two entries in settings.json, and a row that
#: never went "installed" because the running process had generated the other
#: spelling. What identifies a hook is the script and its arguments, not which
#: interpreter happens to launch it.
_PY_CORE = r'pythonw?3?(?:\.\d+)?(?:_?[td])?'
_INTERP = r'(?:' + _PY_CORE + r'|pyw?)(?:\.exe)?'
_PYEXE = re.compile(
    r'^(?:"(?:[^"]*[\\/])?' + _INTERP + r'"'
    r'|[a-z]:[\\/][^"]*?[\\/]' + _PY_CORE + r'\.exe'
    r'|(?:[^\s"]*[\\/])?' + _INTERP + r')(?:\s+-3(?:\.\d+)?)?\s+', re.I)


def _cmd_keys(entry):
    """A hook's commands reduced to their identity, interpreter-independent."""
    return [_PYEXE.sub('', (c or '').strip()) for c in _entry_commands(entry)]


# A guard is named by its block message, not its pattern: the pattern changes between
# versions, the message is what the rule is called. Group 1 is that message.
_GUARD_RULE = re.compile(r'"[^"]*guard_hook\.py" (?:command|file_path|path|glob) "[^"]*" "([^"]*)"')


#: a whole guard command: the interpreter, the rule, the exit suffix
_OUR_GUARD = re.compile(r'(?:"[^"]*" )?%s(?: \|\| exit \d+)?' % _GUARD_RULE.pattern)


def _rule_of(entry):
    return frozenset(m for c in _entry_commands(entry) for m in _GUARD_RULE.findall(c))


def _same_rule(entry, other):
    """Is *entry* the same block rule as *other*, whatever pattern each carries."""
    rule = _rule_of(entry)
    return bool(rule) and rule == _rule_of(other)


def place_template(s, event, entry):
    """Put template *entry* under *event* in settings dict *s*. An older copy of the
    same rule is replaced where it stands, so an upgrade never leaves two guards.
    False when the identical entry is already present, enabled or disabled."""
    want = _cmd_keys(entry)
    if any(_cmd_keys(e) == want for k in HOOK_STATE_KEYS for e in (_obj(s, k).get(event) or [])):
        return False
    for k in HOOK_STATE_KEYS:
        held = _obj(s, k).get(event) or []
        for i, e in enumerate(held):
            if _same_rule(e, entry):
                held[i] = entry
                return True
    s.setdefault('hooks', {}).setdefault(event, []).append(entry)
    return True


def _hook_label(entry, event=None):
    """Identify what a configured hook actually is: its template name if the
    command matches a known template/bundled script, else a short command
    snippet — so several hooks on the same event/matcher are distinguishable.

    ORDER MATTERS, and it used to be wrong. The per-script table was consulted
    first, so every template built on a shared bundled script answered with the
    script's name instead of its own key: all seven block-*/protect-* hooks came
    back as 'guard/block', reinject-after-compact as 'recall (project memory)',
    learn-on-session-end as 'recent-work memory'. The manager decides whether a
    template is installed by looking for its key among these labels, so eleven
    templates could never show as installed no matter how many times you
    installed them. The template match is strictly more specific and now runs
    first; the script table is the fallback for hooks the user wrote by hand.

    `event` disambiguates the case the command alone cannot: two templates that
    run the same script at different moments. Without it a match is only
    accepted when exactly one template owns that command.
    """
    # A name the USER gave it wins over everything derived. Read here rather
    # than at the call sites because all four of them — the two TUI rows, the
    # GUI payload and the installed check — already funnel through this one
    # function, so one lookup renames a hook everywhere it appears.
    own = (label_of(event, _cmd_keys(entry)) or {}).get('name')
    return own or derived_label(entry, event)


def derived_label(entry, event=None):
    """What a hook IS, ignoring any name the user gave it.

    Kept reachable on its own because a renamed hook still has to be
    recognisable as the template or script it runs — and because
    `_template_installed` asks "is THIS template present", which a user's name
    must not be able to answer yes or no to.
    """
    cmds = _cmd_keys(entry)
    if cmds:
        same = [k for k, t in TEMPLATES.items()
                if _cmd_keys(t['entry']) == cmds]
        if event is not None:
            same = [k for k in same if TEMPLATES[k]['event'] == event] or same
        if len(same) == 1:
            return same[0]
    raw = _entry_commands(entry)
    joined = ' '.join(raw)
    for script, name in _SCRIPT_LABELS.items():
        if script in joined:
            return name
    snippet = (raw[0] if raw else '').strip()
    return (snippet[:44] + '…') if len(snippet) > 45 else (snippet or '(empty)')


# ── the name and category a user gave a hook ─────────────────
#
# In archeus's OWN settings, never in Claude Code's `settings.json`. That file
# belongs to another program: archeus already read-modify-writes it for hooks,
# permissions and outputStyle, and adding a key Claude Code did not define risks
# its schema refusing the lot. Finding that out in production costs the user
# every hook they have.
#
# The key is `(event, commands)` — the same one `provision.py` already builds to
# decide whether two accounts hold the same hook, and the same one `_move_across`
# matches on. It survives the interpreter changing (`_PYEXE` strips it) and the
# matcher being edited, and `event` is load-bearing: `_cmd_keys` alone collides
# four times across the templates, because one script backs four of them.

#: a word, not an empty string, because it is a heading the reader sees —
#: the same rule `agents.NO_CATEGORY` states.
UNFILED = 'Your own'


def _label_key(event, cmds):
    return '%s\x00%s' % (event or '', '\x00'.join(cmds or ()))


def _label_map(s):
    """hook_labels from settings as a dict; a hand-edited list or string is no map."""
    raw = s.get('hook_labels')
    return dict(raw) if isinstance(raw, dict) else {}


def _labels():
    return _label_map(_c.load_settings())


def label_of(event, cmds):
    """{'name', 'cat'} for one hook, or {}."""
    got = _labels().get(_label_key(event, cmds))
    return dict(got) if isinstance(got, dict) else {}


@_c.edits_settings
def set_label(event, cmds, name=None, cat=None):
    """Name and/or file one hook. Either field empty clears it; a row with
    nothing left in it is dropped rather than kept as an empty dict."""
    s = _c.load_settings()
    labels = _label_map(s)
    k = _label_key(event, cmds)
    row = dict(labels.get(k) or {})
    if name is not None:
        row['name'] = name.strip()
    if cat is not None:
        row['cat'] = cat.strip()
    row = {kk: vv for kk, vv in row.items() if vv}
    if row:
        labels[k] = row
    else:
        labels.pop(k, None)
    s['hook_labels'] = labels
    return _c.save_settings(s)


@_c.edits_settings
def rekey_label(event, old_cmds, new_cmds):
    """Follow a hook whose command was rewritten.

    `migrate.repair_commands` runs on EVERY start and re-points a dead script
    path at this installation, which changes `_cmd_keys` and would otherwise
    orphan the name the user gave it — silently, and exactly when a user has
    just reinstalled and is least able to tell what happened.
    """
    if old_cmds == new_cmds:
        return False
    row = label_of(event, old_cmds)
    if not row:
        return False
    s = _c.load_settings()
    labels = _label_map(s)
    labels.pop(_label_key(event, old_cmds), None)
    labels[_label_key(event, new_cmds)] = row
    s['hook_labels'] = labels
    return _c.save_settings(s)


def category_of(entry, event=None):
    """Which family a hook belongs to: the user's, else its template's."""
    cmds = _cmd_keys(entry)
    own = (label_of(event, cmds) or {}).get('cat')
    if own:
        return own
    for k, t in TEMPLATES.items():
        if _cmd_keys(t['entry']) == cmds and (event is None or t['event'] == event):
            return t.get('cat') or UNFILED
    return UNFILED


def _pick_targets(prompt):
    """Which accounts an install acts on. All of them unless the user says
    otherwise — what you provision is a property of YOU, not of whichever
    account happened to be active. One account configured: no question to ask."""
    accts = account_dirs()
    if len(accts) < 2:
        return accts
    pick = menu([(f"All {len(accts)} accounts", '*'),
                 *[(n, d) for n, d in accts]], prompt)
    if pick is None:
        return []
    return accts if pick == '*' else [(n, d) for n, d in accts if d == pick]


def hooks_menu(scope=None, cfgdir=None):
    """List configured hooks; insert templates; toggle/remove."""
    if reinstall_notice_due(cfgdir):
        flash("Old hook commands found: Remove broken/legacy hooks, then re-add them "
              "from Add from template", ok=False, secs=6)
    while True:
        s = _load(cfgdir)
        hooks = _obj(s, 'hooks')
        disabled = _obj(s, 'hooks_disabled')
        items = []
        for event, entries in hooks.items():
            for i, e in enumerate(entries if isinstance(entries, list) else []):
                if not isinstance(e, dict):
                    continue
                m = e.get('matcher', '(any)')
                label = _hook_label(e, event)
                items.append((f"{_c.C_OK}●{_c.C_RESET} {event}  {_c.C_DIM}{m}{_c.C_RESET}"
                              f"  {_c.C_NAME}{label}{_c.C_RESET}",
                              f'on:{event}:{i}'))
        for event, entries in disabled.items():
            for i, e in enumerate(entries if isinstance(entries, list) else []):
                if not isinstance(e, dict):
                    continue
                m = e.get('matcher', '(any)')
                label = _hook_label(e, event)
                items.append((f"{_c.C_DIM}○ {event}  {m}  {label} (disabled){_c.C_RESET}",
                              f'off:{event}:{i}'))
        if not items:
            items.append((f"{_c.C_DIM}(no hooks configured){_c.C_RESET}", None))
        items += [(f"{'─' * W}", None),
                  ('＋  Add from template', '__tpl__'),
                  ('✍  Write one yourself', '__new__'),
                  ('✨  AI-generate a hook (Claude)', '__ai__'),
                  ('🧹  Remove broken/legacy hooks', '__purge__'),
                  ('📝  Edit settings.json', '__edit__'),
                  (f"{'■' if status_hook_installed(cfgdir) else '□'}  Session status in the list "
                   f"(working / needs input / idle)", '__status__')]
        if len(account_dirs()) > 1:
            items.append(('👤  Show another account', '__acct__'))

        path = settings_path_for(cfgdir)
        sel = menu(items, f"HOOKS  /  {os.path.basename(os.path.dirname(path))}")
        if not sel:
            return
        if sel == '__edit__':
            from .config import open_in_editor
            if not os.path.exists(path):
                with _c.SETTINGS_EDIT:
                    _save(_load(cfgdir), cfgdir)
            open_in_editor(path)
        elif sel == '__acct__':
            pick = menu([(n, d) for n, d in account_dirs()], "SHOW ACCOUNT")
            if pick:
                cfgdir = pick
        elif sel == '__status__':
            on = status_hook_installed(cfgdir)
            ok = (uninstall_status_hook if on else install_status_hook)(cfgdir)
            flash(f"Session status {'removed' if on else 'installed'}" if ok else "Write failed",
                  ok=ok, secs=1.4)
        elif sel == '__tpl__':
            _add_template(cfgdir)
        elif sel == '__new__':
            _new_hook(cfgdir)
        elif sel == '__ai__':
            _ai_hook(cfgdir)
        elif sel == '__purge__':
            _purge_legacy(cfgdir)
        elif sel.startswith(('on:', 'off:')):
            _toggle_or_remove(sel, cfgdir)


def _add_template(cfgdir=None):
    pick = menu([(f"{k}  —  {v['desc']}", k) for k, v in TEMPLATES.items()],
                "HOOK TEMPLATES")
    if not pick:
        return
    tpl = TEMPLATES[pick]
    targets = [(None, cfgdir)] if cfgdir else _pick_targets(f"INSTALL {pick} INTO")
    done, failed = [], []
    with _c.SETTINGS_EDIT:
        for name, d in targets:
            s = _load(d)
            if not _holds(s, tpl['event'], *HOOK_STATE_KEYS):
                continue
            # the disabled block counts: re-adding a hook the user turned OFF, as a
            # second enabled copy beside it, is the duplicate the GUI guard exists for
            if not place_template(s, tpl['event'], tpl['entry']):
                continue
            if _save(s, d):
                done.append(name or 'this account')
            else:
                failed.append(name or 'this account')
    if not targets:
        return
    if failed:
        flash(_partial(done, failed), ok=False, secs=4)
        return
    flash(f"Added {pick} to {', '.join(done)}" if done
          else f"{pick} was already installed", ok=bool(done), secs=1.6)


_SCRIPT_FLAGS = re.compile(r'"[^"]+" "([^"]+)"(?: --[\w-]+)*')


def _is_stale(cmd):
    """A non-gate hook archeus wrote before the `|| exit 0` suffix: a script hook
    (its flags, such as --denied, may follow) or a beep, without the tail. Such a
    hook exits 2 when its script is gone."""
    c = str(cmd or '').strip()
    if c.endswith(_OPEN_TAIL):
        return False
    m = _SCRIPT_FLAGS.fullmatch(c)
    if m:
        name = os.path.basename(m.group(1))
        return name != 'guard_hook.py' and os.path.isfile(os.path.join(_PKG, name))
    return c in {_beep(n)[:-len(_OPEN_TAIL)] for n in (1, 2)}


def _is_broken(cmd):
    """A hook command that errors under a bash hook shell: the old PowerShell
    $-parsing blocks, an unguarded formatter that fails when the tool is absent,
    or a non-gate hook written before the fail-open suffix."""
    c = str(cmd or '')
    if 'ConvertFrom-Json' in c:                      # legacy powershell block/log
        return True
    bins = ('prettier', 'eslint', 'gofmt', 'ruff', 'pytest')
    stripped = c.strip()
    if any(stripped.startswith(b) for b in bins) and 'command -v' not in c:
        return True                                  # unguarded formatter
    return _is_stale(c)


def _archeus_wrote(h):
    """Is hook *h* one archeus wrote: a command in its own template set (bare, the
    way older versions wrote it, or guarded), or one of its script hooks. A broken
    hook the user wrote is not archeus's to remove."""
    cmd = str(h.get('command', '')).strip() if isinstance(h, dict) else ''
    if cmd in _WRITTEN or _OUR_CMD.fullmatch(cmd) or _OUR_GUARD.fullmatch(cmd) or 'ConvertFrom-Json' in cmd:
        return True
    return False


def _written_commands():
    out = set()
    for t in TEMPLATES.values():
        for h in t['entry']['hooks']:
            c = h.get('command', '')
            out.add(c)
            if ' && ' in c and c.endswith(' || true'):
                out.add(c.split(' && ', 1)[1][:-len(' || true')])
            if c.endswith(' || exit 2'):            # guards written before the fail-closed suffix
                out.add(c[:-len(' || exit 2')])
            if c.endswith(_OPEN_TAIL):              # non-gate hooks written before the fail-open suffix
                out.add(c[:-len(_OPEN_TAIL)])
    return out


_WRITTEN = _written_commands()


@_c.edits_settings
def _purge_legacy(cfgdir=None):
    """Remove hook entries whose commands are known to error (old PowerShell
    blocks / unguarded formatters). Re-add the fixed templates afterwards."""
    s = _load(cfgdir)
    removed = 0
    for key in HOOK_STATE_KEYS:
        block = _obj(s, key)
        for event in list(block):
            if not _holds(s, event, key):
                continue
            kept = []
            for entry in block[event]:
                hs_all = entry.get('hooks') if isinstance(entry, dict) else None
                if not isinstance(hs_all, list):
                    kept.append(entry)
                    continue
                hs = [h for h in hs_all
                      if not (isinstance(h, dict) and _is_broken(h.get('command'))
                              and _archeus_wrote(h))]
                if not hs:
                    removed += 1
                    continue
                if len(hs) != len(hs_all):
                    removed += 1
                    entry['hooks'] = hs
                kept.append(entry)
            if kept:
                block[event] = kept
            else:
                block.pop(event, None)
    if not removed:
        flash("No broken hooks found", secs=1.4)
        return
    if not confirm(f"Remove {removed} broken/legacy hook(s)?", danger=True):
        return
    flash(f"Removed {removed} broken hook(s) — re-add from templates" if _save(s, cfgdir)
          else "Write failed", ok=bool(removed), secs=2)


def _every_command(cfgdir=None):
    s = _load(cfgdir)
    for key in HOOK_STATE_KEYS:
        for entries in _obj(s, key).values():
            for e in entries if isinstance(entries, list) else []:
                hs = e.get('hooks') if isinstance(e, dict) else None
                for h in hs if isinstance(hs, list) else []:
                    if isinstance(h, dict):
                        yield h.get('command')


def reinstall_notice_due(cfgdir=None):
    """True once per install: the first time this account's hooks hold a non-gate
    command from before the fail-open suffix. The flag lives in archeus.json, so a
    later open of the manager says nothing."""
    s = _c.load_settings()
    if s.get('hooks_reinstall_noticed'):
        return False
    if not any(_is_stale(c) for c in _every_command(cfgdir)):
        return False
    s['hooks_reinstall_noticed'] = True
    _c.save_settings(s)
    return True


def _ai_hook(cfgdir=None):
    """Describe a hook in plain language; Claude returns a validated hook spec
    (event + matcher + command) which you preview and confirm before it's saved."""
    desc = text_input("Describe the hook (when it fires + what it does):")
    if not desc:
        return
    from . import memory
    prompt = (
        "You configure Claude Code hooks. Given the REQUEST, output ONLY valid "
        "JSON for one hook, no prose, no code fences:\n"
        '{"event":"PreToolUse|PostToolUse|UserPromptSubmit|Stop|SubagentStop|'
        'SessionStart|SessionEnd|Notification|PreCompact",'
        '"matcher":"tool matcher or empty (e.g. Edit|Write, Bash, Bash(git:*))",'
        '"command":"a single shell command; Windows/PowerShell friendly",'
        '"desc":"short description"}\n'
        "Rules: to BLOCK a tool in PreToolUse, the command must write a reason to "
        "stderr and `exit 2`. Hook input arrives as JSON on stdin (fields "
        "tool_name, tool_input). Keep it a one-liner.\n\n"
        f"REQUEST:\n{desc}"
    )
    # the enum comes from EVENTS rather than being retyped — the prompt above
    # already lists a SUBSET, and the two drifting apart is how a hook for a
    # newer event (DirectoryAdded, Setup) gets rejected as invalid
    schema = {'type': 'object',
              'properties': {'event': {'type': 'string', 'enum': sorted(EVENTS)},
                             'matcher': {'type': 'string'},
                             'command': {'type': 'string'},
                             'desc': {'type': 'string'}},
              'required': ['event', 'command']}
    data = memory._claude_json(
        prompt, os.getcwd(), schema, crumbs=('ARCHEUS', 'HOOK'),
        label='Generating hook with Claude...')
    if not isinstance(data, dict):
        flash("Claude returned no valid hook", ok=False, secs=1.8)
        return
    event = str(data.get('event', '')).strip()
    command = str(data.get('command', '')).strip()
    if event not in EVENTS or not command:
        flash(f"Invalid hook (event={event or '?'})", ok=False, secs=2)
        return
    matcher = str(data.get('matcher', '')).strip()
    # `_pager_confirm`, not `print` + `confirm`: this function is also the GUI's
    # `hook_ai` job, and there the four prints went to a stdout nobody was
    # reading while `confirm` blocked in wait_event() forever — the job parked
    # at 'running' until the six-hour reaper. `_pager_confirm` is one of the
    # primitives `gui_api._install_bridge` patches, so it is a pager in the
    # terminal and a real approve/reject gate in the browser, showing the same
    # text either way.
    from .claude_md import _pager_confirm
    preview = '\n'.join([
        f"Event   : {event}",
        f"Matcher : {matcher or '(any)'}",
        f"Command : {command}",
        '',
        str(data.get('desc', '')),
    ])
    if not _pager_confirm('AI-GENERATED HOOK  — approve to add', preview):
        flash('Rejected — not added', ok=False, secs=1.4)
        return
    entry = {'hooks': [{'type': 'command', 'command': command}]}
    if matcher:
        entry['matcher'] = matcher
    # only the read-modify-write holds the lock: the approve pager above must not
    with _c.SETTINGS_EDIT:
        s = _load(cfgdir)
        if not _holds(s, event, 'hooks'):
            flash(f"settings.json has a {event} block that is not a list; nothing was written",
                  ok=False, secs=2.4)
            return
        s.setdefault('hooks', {}).setdefault(event, []).append(entry)
        ok = _save(s, cfgdir)
    flash("Hook added" if ok else "Write failed", ok=ok, secs=1.4)


def _move(s, event, idx, src_key, dst_key):
    """Pop entry `idx` of `event` out of `src_key`; append it to `dst_key` when
    one is given. Returns the entry, or None when the index does not exist."""
    src = s.get(src_key, {})
    entries = src.get(event, [])
    if not isinstance(entries, list) or idx >= len(entries):
        return None
    entry = entries.pop(idx)
    if not entries:
        src.pop(event, None)
    if dst_key:
        s.setdefault(dst_key, {}).setdefault(event, []).append(entry)
    return entry


def _partial(worked, failed):
    return 'settings.json save failed for %s; saved for %s' % (
        ', '.join(failed), ', '.join(worked) or 'no account')


@_c.edits_settings
def _move_across(event, index, src_key, dst_key, cfgdir=None, problems=None):
    """Move one hook out of `src_key` in every account that has it.

    Installing already fans out (`_hook_targets`, and the GUI says so on the
    Templates card), and turning one OFF did not — so `notify-on-input-needed`,
    installed once, sat enabled in all five accounts on this machine and kept
    firing from the other four after the user disabled it. "The reader narrows,
    the writer does not" was already the stated rule; the writers here were the
    two that broke it.

    The index cannot be reused across accounts — the same event holds a
    different number of entries in each — so `index` only resolves the hook in
    the account the caller is looking at, and every other account is matched by
    what the hook actually IS (`_cmd_keys`, interpreter-independent). Passing an
    explicit `cfgdir` still means that account alone, which is what the GUI's
    account picker sends.

    True when any account moved; a fan-out with a refused save also appends the
    sentence naming the accounts to *problems*.
    """
    if type(index) is not int:
        return False
    ref = _load(cfgdir)
    entries = _obj(ref, src_key).get(event) or []
    idx = index
    if not isinstance(entries, list) or not 0 <= idx < len(entries):
        return False
    if cfgdir:
        if not _holds(ref, event, src_key, dst_key) or _move(ref, event, idx, src_key, dst_key) is None:
            return False
        return _save(ref, cfgdir)
    keys = _cmd_keys(entries[idx])
    worked, failed = [], []
    for name, d in account_dirs():
        s = _load(d)
        # an unreadable file loads as {}: the hook may well still be in it
        if _unreadable(d):
            failed.append(name)
            continue
        if not _holds(s, event, src_key, dst_key):
            continue
        for i, e in enumerate(_obj(s, src_key).get(event) or []):
            if _cmd_keys(e) == keys and (keys or e == entries[idx]):
                _move(s, event, i, src_key, dst_key)
                (worked if _save(s, d) else failed).append(name)
                break
    if failed and problems is not None:
        problems.append(_partial(worked, failed))
    return bool(worked)


def set_hook_enabled(event, index, enabled, cfgdir=None, problems=None):
    """Move one hook between `hooks` and `hooks_disabled`. Returns True when it
    moved. The pure half of the TUI's toggle, so the GUI does not need a second
    implementation of the move."""
    src, dst = ('hooks_disabled', 'hooks') if enabled else ('hooks', 'hooks_disabled')
    return _move_across(event, index, src, dst, cfgdir, problems)


@_c.edits_settings
def add_hook(event, command, matcher='', cfgdir=None, name='', cat=''):
    """Write one hand-authored hook. Returns (ok, error).

    The third way to get a hook, and the one that did not exist: you could
    install a ready-made template, ask Claude to generate one, or hand-edit
    Claude Code's settings.json. Writing your own through the UI was not an
    option, which also meant there was nothing to rename or file.

    Non-interactive on purpose — no menu, no confirm — so a GUI job thread can
    call it. The interactive wrapper is `_new_hook`; the split is the one
    `skills.py` already demonstrates and that `tests/test_job_thread_reach.py`
    exists to enforce.
    """
    if not all(v is None or isinstance(v, str) for v in (event, command, matcher, name, cat)):
        return False, 'event, command, matcher, name and category must be text'
    event, command = (event or '').strip(), (command or '').strip()
    if event not in EVENTS:
        return False, 'unknown event: %s' % (event or '(blank)')
    if not command:
        return False, 'a hook needs a command'
    entry = {'hooks': [{'type': 'command', 'command': command}]}
    if (matcher or '').strip():
        entry['matcher'] = matcher.strip()
    want = _cmd_keys(entry)
    targets = [(None, cfgdir)] if cfgdir else account_dirs()
    worked, failed = [], []
    malformed = False
    for account, d in targets:
        s = _load(d)
        if not _holds(s, event, *HOOK_STATE_KEYS):
            malformed = True
            continue
        # the disabled block counts too: adding a second enabled copy beside one
        # the user turned off is the duplicate the template guard already refuses
        if any(_cmd_keys(e) == want for k in HOOK_STATE_KEYS
               for e in (_obj(s, k).get(event) or [])):
            continue
        s.setdefault('hooks', {}).setdefault(event, []).append(dict(entry))
        (worked if _save(s, d) else failed).append(account or 'this account')
    if not worked:
        if any(_unreadable(d) for _n, d in targets):
            return False, 'settings.json could not be read; nothing was written'
        if failed:
            return False, 'settings.json could not be written; nothing was written'
        if malformed:
            return False, 'settings.json has a %s block that is not a list; nothing was written' % event
        return False, 'that hook is already installed'
    if name or cat:
        set_label(event, want, name=name or None, cat=cat or None)
    if failed:
        return False, _partial(worked, failed)
    return True, ''


def remove_hook(event, index, enabled=True, cfgdir=None, problems=None):
    """Delete one hook outright, from either state block."""
    return _move_across(event, index, 'hooks' if enabled else 'hooks_disabled',
                        None, cfgdir, problems)


def _new_hook(cfgdir=None):
    """The interactive half of `add_hook` — menus and prompts here, the write
    over there, so a GUI job thread can reach the writer without a TUI
    primitive it cannot answer."""
    evs = sorted(EVENTS)
    event = menu([(f"{EVENT_WHEN.get(e, e)}   {_c.C_DIM}{e}{_c.C_RESET}", e)
                  for e in evs], "WHEN SHOULD IT FIRE")
    if not event:
        return
    command = text_input("Command to run:")
    if not command:
        return
    want = EVENT_MATCHERS.get(event, '')
    matcher = text_input(f"Only for ({want}) — blank for always:") if want else ''
    name = text_input("Name it (optional):")
    ok, err = add_hook(event, command, matcher or '', cfgdir, name=name or '')
    flash("Hook added" if ok else (err or "Write failed"), ok=ok, secs=1.8)


def _toggle_or_remove(sel, cfgdir=None):
    state, event, idx = sel.split(':')
    idx = int(idx)
    act = menu([('Toggle enabled/disabled', 'toggle'),
                ('Rename / file it', 'label'),
                ('Remove', 'remove'), ('Cancel', 'cancel')], "HOOK")
    if act not in ('toggle', 'label', 'remove'):
        return
    problems = []
    if act == 'toggle':
        ok = set_hook_enabled(event, idx, state == 'off', cfgdir, problems)
        if problems:
            flash(problems[0], ok=False, secs=4)
        else:
            flash("Toggled" if ok else "Write failed", ok=ok)
        return
    if act == 'label':
        d = _load(cfgdir)
        block = (d.get('hooks' if state == 'on' else 'hooks_disabled')
                 or {}).get(event) or []
        if idx >= len(block):
            return
        entry = block[idx]
        cmds = _cmd_keys(entry)
        cur = label_of(event, cmds)
        name = text_input("Name:", default=cur.get('name')
                          or _hook_label(entry, event))
        if name is None:
            return
        cat = text_input("Category:", default=cur.get('cat')
                         or category_of(entry, event))
        if cat is None:
            return
        set_label(event, cmds, name=name, cat=cat)
        flash("Saved", secs=1.2)
        return
    if not confirm("Remove this hook?", danger=True):
        return
    ok = remove_hook(event, idx, state == 'on', cfgdir, problems)
    if problems:
        flash(problems[0], ok=False, secs=4)
    else:
        flash("Hook removed" if ok else "Write failed", ok=ok)
