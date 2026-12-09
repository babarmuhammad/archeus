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
    # runs inside Claude Code's Bash tool (Git Bash on Windows too)
    body, hash_, comment = command.partition(' #')
    if hash_ and (body.count('"') % 2 or body.count("'") % 2 or re.search(r'\\["\']', body)):
        return 0                                      # ' #' sits inside a quote (or after an escaped one), not a comment
    new_cmd = f'set -o pipefail; {body} 2>&1 | "{py}" "{fp}"{hash_}{comment}  # {MARKER}'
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
