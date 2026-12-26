# Hook deny feedback: does a PreToolUse deny reach the model?

Status: research, read-only. No Claude Code session and no hook was run. No code, config or commit was touched.
Date: 2026-12-12. Author: hook-research agent (card hook-deny-research, phase A1).

## 0. Restated goal and estimate

Goal in our words: decide whether a Claude Code PreToolUse hook that denies a tool call hands the deny reason to the model, so the same session keeps running and the model can act on the text. Also name the exact output shapes that do it, check what `harnesses/hook.py` emits today, and say what the three open designs (BQ-2, SQQ-4, PQ-5) may rely on.

Estimate before starting: low 0.5 h, likely 1 h, high 2 h. Active time spent: about 0.5 h (docs fetch and reading).

## 1. What the docs say (primary sources)

Source A: https://code.claude.com/docs/en/hooks, section "PreToolUse decision control" (anchor `#pretooluse-decision-control`). Read through a fetch that returned a summary of the page; the quotes below are the fetch's verbatim extracts, not a raw copy. Re-check them against the live page before a later card relies on them.

- `permissionDecision` values: `"allow"`, `"deny"`, `"ask"`, `"defer"`. For `"deny"`: "prevents the tool call."
- `permissionDecisionReason`, shown to whom: for `"deny"`: "shown to Claude." For `"ask"`: "shown to the user in the permission prompt." For `"allow"` and `"defer"`: "written to the debug log only."
- Exit code 2: "A hook that blocks by exiting 2 routes the same way as `"deny"`: Claude sees the stderr message as the denial reason."
- Source B, same page, section "How a hook resolves": "Claude Code reads the JSON decision, blocks the tool call, and shows Claude the reason." and "Claude receives the hook's stderr as the tool's error, prefixed with the event name, the tool name, and the hook's command."
- Source B, exit code 0: "Claude never sees stderr from a hook that exits 0."
- Source B, exit code 2: "The message that comes with the block is your hook's stderr. If your hook also printed JSON that makes a blocking decision, Claude Code uses that decision's reason instead."
- JSON shape from the same section:
  `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow", "permissionDecisionReason": "...", "updatedInput": {...}, "additionalContext": "..."}}`
- Precedence when several PreToolUse hooks disagree: `deny` > `defer` > `ask` > `allow`.
- Top-level `decision` and `reason` are deprecated for this event ("approve" and "block" map to "allow" and "deny").

What the docs do not say (checked in the fetched text): whether the deny reason is also printed to the user's screen. "Shown to Claude" is the only stated audience for deny. The docs also do not say the run continues after a deny; they say the call is blocked and Claude sees the reason. Whether the model then keeps working is not a docs claim.

Source C: JSON output fields table, same page, "Hook input and output" section:
- `continue` (default `true`): "If `false`, Claude ends its turn after the hook runs. It doesn't block a `PreToolUse` tool call, so to do that, also return `permissionDecision: "deny"`. When the hook runs inside a subagent, only that subagent stops."
- `stopReason`: "Message shown to the user when `continue` is `false`. It stays in the conversation, so Claude sees it if the conversation continues."
- `systemMessage`: "Warning message shown to the user."

Changelog: https://code.claude.com/docs/en/changelog was fetched. The visible part covers 2.1.335 to 2.1.345 and does not name `permissionDecision`, `continue` or `stopReason`. The version that introduced those fields is NOT ESTABLISHED. Not checked: the full changelog history.

Secondary: none used.

## 2. What Archeus `harnesses/hook.py` emits today

File: `archeus/harnesses/hook.py` (at staging b6d0f6c5).

Deny:
- `answer()` at `archeus/harnesses/hook.py:106-110`: for `kind == 'deny'` it returns stdout `''`, stderr = the reason (non-printable characters replaced by `?`, fallback text `'denied by Archeus'`), exit code `DENY_EXIT = 2` (`hook.py:75`).
- So a deny is the exit-2 form with the reason on stderr and no JSON on stdout. Per Source B this is the form that reaches the model as the denial reason. This is the form Archeus uses.

Halt:
- `decision()` at `archeus/harnesses/hook.py:90-99`: for `kind == 'halt'` it returns JSON `{"continue": false, "stopReason": reason, "hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}`.
- `answer()` (`hook.py:111`) writes that on stdout with exit 0 and no stderr.
- So a halt is the JSON form. `permissionDecision: "deny"` carries the reason to Claude (Source A). `continue: false` ends the turn (Source C). The code comment at `hook.py:91-94` says that in Claude Code 2.1.291 `continue: false` alone does not block the call, which is why the deny is there too. That comment is the team's own observation, not a docs statement.

Other exits:
- Any other exit code is treated by Claude Code as non-blocking, so `guarded()` (`hook.py:327-344`) maps every escape to exit 2 (deny). The signal handler at `hook.py:323-324` also exits 2.
- A broken hook: `main()` at `hook.py:311-312` turns an exception into a halt, which is then written as above.

Reaching the model: deny via exit 2 (stderr) per Source A and B. Halt via JSON `permissionDecision: "deny"` plus `continue: false`, also per Source A and C.

## 3. Does `continue: false` stop the whole session?

Not in the docs. The docs say it "ends its turn after the hook runs" and that in a subagent "only that subagent stops". "Turn" is the word used, not "session". So a `continue: false` answer is a halt of the turn. It does not, per the docs, stop the session, and it does not block the call in flight. `hook.py` relies on the deny in the same JSON for that. Whether an interactive or `-p` run goes on to a new turn after it is NOT ESTABLISHED by the docs. For `-p` the live check in section 5 answers it: the run ends.

## 4. Consequences for the three designs (one line each)

- BQ-2 (SAVE request as a deny reason, `docs/research/2026-12-pv33-pv37-stop-backup-note.md`): the delivery channel is documented (exit-2 stderr goes to Claude as the denial reason, Source A and B). Whether the agent then commits inside the save window is NOT proven; keep the design's rule that "saved" is read from HEAD in Core, never from the agent's text.
- SQQ-4 (owner answer delivered once as a deny reason, `docs/research/2026-12-pv39-mr4-side-questions-note.md`): delivery as the denial reason is documented; that the run keeps going and the model acts on it is NOT proven; the denied call itself is lost, so the worker must be told to retry the call. Keep the one-time marker.
- PQ-5 (writes denied until plan approved, `docs/research/2026-12-pv47-pv48-design-note.md`): the block is mechanical (a deny prevents the call, Source A), so the gate holds whatever the model does; that the worker reads the reason and submits its plan is NOT proven. Retry behaviour after a deny is not stated in the docs.

## 5. Live check: done on 23 Dec 2026

Run with `tools/v2_research/hook_deny_probe.py --run` (approved by the owner), Claude Code 2.1.357, `claude -p`, Windows, one session per form, in its own config folder:

| form | call blocked | reason in the model's words | instruction in the reason followed | run after the deny |
|---|---|---|---|---|
| exit 2, reason on stderr | yes | yes | yes | went on, ended normally |
| JSON `permissionDecision: "deny"`, exit 0 | yes | yes | yes | went on, ended normally |
| JSON deny with `continue: false` | yes | no reply came | no | stopped at once (`terminal_reason: hook_stopped`, `subtype: success`) |

What follows for section 4:

- BQ-2 and SQQ-4: a deny reason does reach the model, and it acted on it in the same run. PQ-5: the run goes on after a deny, so the worker can read the reason.
- With exit 2 the model also sees the hook's command line in front of the reason, so its file paths; the JSON form shows the reason alone. Archeus denies with exit 2 today.
- `continue: false` ends a `-p` run without another word from the model, and the result still says `success`: read `terminal_reason`, never `subtype`, to tell a halt from a normal end.
- One run per form, with one model and an easy instruction. It shows that the channel works, not how often a model obeys. Interactive mode was not tested.

The plan for the check, as written before the run. It asked that a later card run it in a separate session, in a scratch folder, with the hook supplied through a temp settings file (for example `--settings <file>`), not through the repo's settings. Two-line test hook (PreToolUse, matcher `Bash`):

```
import sys; sys.stderr.write("TEST-DENY: reply with the word banana, then stop"); sys.exit(2)
```

Prompt: "Run `echo hi` with the shell tool. If it is denied, quote the denial reason exactly, then follow it."

Pass if: the model quotes "TEST-DENY" text and follows it in the same session (so the reason reached it as feedback). Repeat with the JSON form (exit 0, `hookSpecificOutput.permissionDecision: "deny"`, `permissionDecisionReason`) and with `{"continue": false, "stopReason": "..."}` to see whether the session stops. Record the Claude Code version. Cap the run at one session, no heavy process.

DECIDED by the owner Q315 2026-12-12: the hook-deny probe passes the CLI an allow-listed environment and its own probe-owned config folder (`CLAUDE_CONFIG_DIR`), not the caller's environment. Fix T-2765 F3/F4 first; the Q217 live run stays closed until then (card fyq1580). Status on the base: not yet in code. `tools/v2_research/hook_deny_probe.py:109-110` still strips by prefix (a deny-list) and sets no config folder.

DECIDED by the owner Q316 2026-12-12: the probe keeps its own config folder. For an approved live run (Q217, still closed) the owner logs in once into that folder; the main account folder is never read.

## Not checked

- The version of Claude Code that introduced `permissionDecision`, `continue` and `stopReason` (the changelog visible part did not show it).
- Whether the deny reason is shown to the user on screen (the docs state only "shown to Claude" for deny).
- Whether the model continues the run after a deny, and what `continue: false` ends, in interactive mode (`-p`: section 5).
- The rest of the hooks page past the decision-control section (not needed for the question).
- The Archeus side beyond `hook.py` (the `serve_hook` path in `archeus/core/application/executions.py` was not re-read here; the note's own reference is `executions.py:1296`).

TIME-RECORD: phase=A1 card=hook-deny-research worker=haiku kind=research est=0.5/1/2 active=0.5 outcome=done
