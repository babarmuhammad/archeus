"""Claude Code UserPromptSubmit hook — inject the task-relevant memory
subgraph as additionalContext. Pure local scoring, <1s; NEVER blocks the
prompt (exit 0 on every failure).

Installed by archeus (hooks.install_memory_hook) as:
    "<python.exe>" "<this file>"
Runs as a plain script; bootstraps sys.path so the package imports regardless
of install mode.
"""

import sys
import os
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


def _enabled_for(cwd, settings):
    """Global default `memory_prompt_hook`, overridable per project via
    project_defaults[<encoded>]['memory_hook']."""
    try:
        from claude_sessions.paths import encode_component
        enc = encode_component(os.path.abspath(cwd))
        proj = (settings.get('project_defaults') or {}).get(enc) or {}
        if 'memory_hook' in proj:
            return proj['memory_hook'] is True
    except Exception as e:
        # a failed gate falls through to the global default, which can switch the injection on
        # or off for this project: leave a trace (scrubbed, the log is shared by every account)
        try:
            from claude_sessions import events
            from archeus.core.homes import scrub_shape
            events.record('recall', 'gate failed: falling back to the global memory_prompt_hook',
                          detail=scrub_shape(str(e)))
        except Exception:
            pass
    return settings.get('memory_prompt_hook', False) is True


def _prompt_submit(cwd, prompt):
    # cheap gate BEFORE package imports: no graph → no-op. The literal is
    # deliberate — importing store to read store.WORKDIR would pull config and
    # cost the import this gate exists to avoid. Keep in step with it by hand.
    graph_p = os.path.join(cwd, '.archeus', 'memory', 'graph.json')
    if not os.path.isfile(graph_p) or not (prompt or '').strip():
        return 0
    from claude_sessions.config import load_settings
    settings = load_settings()
    if not _enabled_for(cwd, settings):
        return 0
    from claude_sessions import recall
    try:
        r = recall.retrieve(cwd, None, prompt, settings.get('memory_budget', 600))
    except Exception as e:
        # no memory for this prompt, but say so: a silent miss would switch recall off unseen
        try:
            from claude_sessions import events
            from archeus.core.homes import scrub_shape
            events.record('recall', 'retrieve failed: no memory injected for this prompt',
                          detail=scrub_shape(f'{type(e).__name__}: {e}'))
        except Exception:
            pass
        return 0
    if r['empty']:
        return 0
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": r['text']}}))
    return 0


def main():
    # An Archeus V1 execution runs on the same account, so this account-level
    # hook fires inside it too. V1 assembles that execution's context and
    # records its history itself; stand down (P0.5 hook guard).
    if os.environ.get('ARCHEUS_EXECUTION_ID'):
        return 0
    try:
        data = read_stdin_json(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict):
        return 0
    if data.get('hook_event_name') == 'UserPromptSubmit':
        cwd = data.get('cwd') or os.getcwd()
        prompt = data.get('prompt', '')
        if isinstance(cwd, str) and isinstance(prompt, str):
            return _prompt_submit(cwd, prompt)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)          # never block the user's prompt
