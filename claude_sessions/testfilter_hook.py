"""Claude Code PreToolUse hook (matcher: Bash) — rewrite test-runner commands
to pipe through a failures-only filter (testfilter_filter.py) BEFORE the output
enters Claude's context. A green 2000-line test run collapses to a few summary
lines; failures pass through untouched. Saves thousands of context tokens per
test run. Stdlib-only; never errors; silently passes through anything it does
not recognize.
"""

import os
import re
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions.hookrules import read_stdin_json

# Claude Code captures stdout as a PIPE, so CPython picks the locale
# codepage (cp1252 on Windows) and any non-ASCII character in the payload
# either mojibakes or raises — silently losing the whole hook output.
# Guarded: `sys.stdout` is None in a windowed process (pythonw with no
# console). A hook must degrade to plain output, never die at import.
try:
    sys.stdout.reconfigure(encoding='utf-8')
except (AttributeError, ValueError, OSError):
    pass

MARKER = 'archeus-testfilter'

_RUNNERS = re.compile(
    r'^\s*(?:'
    r'python\s+-m\s+pytest|pytest|'
    r'npm\s+test|npx\s+(?:jest|vitest)|yarn\s+test|pnpm\s+test|'
    r'go\s+test|cargo\s+test'
    r')\b')


def _comment_start(command):
    """Index of the first `#` that starts a word outside every quote (bash rules:
    no escapes inside single quotes). -1 when there is none; None when the quoting
    cannot be proven (open quote at the end, `$'`, trailing backslash)."""
    quote = None
    word_start = True
    i, n = 0, len(command)
    while i < n:
        c = command[i]
        ws = c in ' \t' and quote is None
        if quote == "'":
            if c == "'":
                quote = None
        elif c == '\\':
            if i + 1 == n:
                return None
            i += 1                                    # the escaped char is literal
        elif quote == '"':
            if c == '"':
                quote = None
        elif c == '$' and command[i + 1:i + 2] == "'":
            return None
        elif c in '"\'':
            quote = c
        elif c == '#' and word_start:
            return i
        word_start = ws
        i += 1
    return None if quote else -1


def main():
    try:
        data = read_stdin_json(sys.stdin)
        command = (data.get('tool_input') or {}).get('command', '')
    except Exception:
        return 0
    if (not isinstance(command, str) or not command or MARKER in command
            or '|' in command or '>' in command or '<' in command   # already plumbed — hands off
            or any(c in command for c in ';&\n\r`') or '$(' in command   # chained — hands off
            or not _RUNNERS.search(command)):
        return 0                                      # no output → tool runs as-is
    filt = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        'testfilter_filter.py')
    py = sys.executable.replace('\\', '/')
    fp = filt.replace('\\', '/')
    if not py or not os.path.isfile(filt) or not os.path.isfile(sys.executable):
        return 0                                      # no pipe target: run as-is
    if any(c in py + fp for c in '$`"'):              # double-quoted in the rewrite: the shell would expand them
        return 0
    # runs inside Claude Code's Bash tool (Git Bash on Windows too)
    idx = _comment_start(command)
    if idx is None:                                   # quoting unprovable
        return 0
    body, tail = (command, '') if idx < 0 else (command[:idx].rstrip(' \t'), ' ' + command[idx:])
    new_cmd = f'set -o pipefail; {body} 2>&1 | "{py}" "{fp}"{tail}  # {MARKER}'
    # Only the rewrite, no permissionDecision: a rewrite is not consent, and
    # `go test -exec <prog>` runs <prog>. The normal rules decide (T-9021.F1).
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "updatedInput": {"command": new_cmd}}}))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
