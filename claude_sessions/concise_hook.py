"""Claude Code SessionStart hook — inject a concise-output rule as
additionalContext so the agent spends fewer OUTPUT tokens per turn (no
narration, no re-printed code). Tiny always-on input cost, net-negative on
tokens. Shell-agnostic; never errors.
"""

import sys
import json
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Claude Code captures stdout as a PIPE, so CPython picks the locale
# codepage (cp1252 on Windows) and any non-ASCII character in the payload
# either mojibakes or raises — silently losing the whole hook output.
# Guarded: `sys.stdout` is None in a windowed process (pythonw with no
# console). A hook must degrade to plain output, never die at import.
try:
    sys.stdout.reconfigure(encoding='utf-8')
except (AttributeError, ValueError, OSError):
    pass

def _warn(msg):
    # stdout is the hook's JSON channel: a diagnostic must never land there
    if sys.stderr is not None:
        print(msg, file=sys.stderr)


def main():
    # the text itself lives in hookrules so the audit can count it
    # without importing this entry point — see that module
    try:
        from claude_sessions.hookrules import CONCISE as _RULE
    except Exception as e:
        # exit stays 0 so the session is not failed, but the lost rule must leave a trace
        _warn(f"concise_hook: rule unavailable ({type(e).__name__}), no output")
        return 0
    try:
        json.load(sys.stdin)          # consume hook input (ignored)
    except Exception:
        pass
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": _RULE}}))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:
        # exit stays 0 so the session is not failed, but a lost rule must leave a trace;
        # stderr can itself be the broken thing, so the trace is best-effort
        try:
            _warn(f"concise_hook: failed ({type(e).__name__}), no output")
        except Exception:
            pass
        sys.exit(0)
