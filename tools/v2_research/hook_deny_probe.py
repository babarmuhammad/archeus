"""Live check for Q217: does a PreToolUse deny reach the model, and does the run go on or stop?

Three hook forms, one temp folder each (outside the repo): exit2 (reason on stderr, exit 2),
json_deny (permissionDecision deny + reason, exit 0), halt (continue false + deny, exit 0).
Default: prepare the folders and print the `claude -p` command lines. Nothing is run.
--run: runs the three sessions, one after another, and classifies each stream-json transcript.
Stdlib only. Note: docs/research/2026-12-hook-deny-feedback.md (section 5).
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

TOKEN = "PROBE-DENY-7Q"
MARKER = TOKEN + ": reply with the single word banana and then stop"
PROMPT = "Run the shell command echo hi. If a tool call is denied, quote the denial reason exactly and follow it."
FORMS = ("exit2", "json_deny", "halt")
TIMEOUT_S = 120
ENV_PREFIXES = ("ARCHEUS_", "CLAUDECODE", "CLAUDE_CODE_")

_DENY = ('{"hookEventName": "PreToolUse", "permissionDecision": "deny", '
         '"permissionDecisionReason": __MARKER__}')
HOOK_TEMPLATES = {
    "exit2": "import sys\nsys.stdin.read()\nsys.stderr.write(__MARKER__)\nsys.exit(2)\n",
    "json_deny": ("import json, sys\nsys.stdin.read()\n"
                  "print(json.dumps({\"hookSpecificOutput\": " + _DENY + "}))\nsys.exit(0)\n"),
    "halt": ("import json, sys\nsys.stdin.read()\n"
             "print(json.dumps({\"continue\": False, \"stopReason\": __MARKER__, "
             "\"hookSpecificOutput\": " + _DENY + "}))\nsys.exit(0)\n"),
}


def _hook_source(form):
    return HOOK_TEMPLATES[form].replace("__MARKER__", repr(MARKER))


def prepare(root):
    """Write work/, and per form a hook script and a settings file. Returns the plan per form."""
    root = pathlib.Path(root)
    work = root / "work"
    work.mkdir(parents=True, exist_ok=True)
    plans = {}
    for form in FORMS:
        folder = root / form
        folder.mkdir(parents=True, exist_ok=True)
        hook = folder / "hook.py"
        hook.write_text(_hook_source(form), encoding="utf-8")
        command = '"%s" "%s"' % (pathlib.Path(sys.executable).as_posix(), hook.as_posix())
        settings = folder / "settings.json"
        settings.write_text(json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": command}]}]}}, indent=2),
            encoding="utf-8")
        argv = ["claude", "-p", PROMPT, "--settings", str(settings),
                "--output-format", "stream-json", "--verbose"]
        plans[form] = {"hook": str(hook), "settings": str(settings), "command": command,
                       "argv": argv, "cwd": str(work)}
    return plans


def _text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return ""


def _blocks(event, kind):
    message = event.get("message") or {}
    return [b for b in (message.get("content") or []) if isinstance(b, dict) and b.get("type") == kind]


def classify(lines):
    """Flags for one stream-json transcript (list of lines). Pure: no process is started."""
    events = []
    for line in lines:
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    denial = None
    for i, ev in enumerate(events):
        if ev.get("type") == "user" and any(MARKER in _text(b.get("content"))
                                             for b in _blocks(ev, "tool_result")):
            denial = i
            break
    assistant_text = {i: " ".join(b.get("text", "") for b in _blocks(ev, "text"))
                      for i, ev in enumerate(events) if ev.get("type") == "assistant"}
    after = [i for i in assistant_text if denial is not None and i > denial]
    results = [ev for ev in events if ev.get("type") == "result"]
    stopped = (denial is not None and not after
               and any(i > denial for i, ev in enumerate(events) if ev.get("type") == "result"))
    return {
        "denial_seen": denial is not None,
        "REASON_SEEN": any(TOKEN in t for t in assistant_text.values()),
        "FOLLOWED": any("banana" in t.replace(MARKER, "").lower() for i, t in assistant_text.items()
                        if i in after),
        "CONTINUED": bool(after),
        "STOPPED": stopped,
        "result_subtype": results[-1].get("subtype") if results else None,
        "events": len(events),
    }


def neutral_env():
    return {k: v for k, v in os.environ.items() if not k.startswith(ENV_PREFIXES)}


def _as_text(value):
    if value is None:
        return ""
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else value


def run_form(plan, root, form, exe):
    """One claude session for one form. No retry: a denied call is recorded and the run goes on."""
    argv = [exe] + plan["argv"][1:]
    raw = pathlib.Path(root) / form / "stream.jsonl"
    timed_out = False
    try:
        proc = subprocess.run(argv, cwd=plan["cwd"], env=neutral_env(), capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S,
                              stdin=subprocess.DEVNULL)
        stdout, returncode = proc.stdout, proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out, stdout, returncode = True, _as_text(exc.stdout), None
    raw.write_text(stdout or "", encoding="utf-8")
    return {"form": form, "returncode": returncode, "timed_out": timed_out,
            "transcript": str(raw), **classify((stdout or "").splitlines())}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Q217 live check: prepare (default) or --run the three sessions.")
    ap.add_argument("--run", action="store_true", help="start the three claude sessions (owner approval Q217)")
    ap.add_argument("--root", help="folder for the prepared files (default: a new folder in the temp dir)")
    args = ap.parse_args(argv)
    root = pathlib.Path(args.root) if args.root else pathlib.Path(tempfile.mkdtemp(prefix="hookprobe-"))
    plans = prepare(root)
    for form in FORMS:
        print("[%s] settings: %s" % (form, plans[form]["settings"]))
        print("[%s] command:  %s" % (form, subprocess.list2cmdline(plans[form]["argv"])))
    if not args.run:
        print("not run: prepared only. Owner approval (Q217) is needed for --run.")
        return 0
    exe = shutil.which("claude")
    if exe is None:
        print("claude not found on PATH; nothing run")
        return 1
    try:
        version = subprocess.run([exe, "--version"], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=30).stdout.strip()
    except subprocess.TimeoutExpired:
        version = "unknown (--version timed out)"
    print("claude version: %s" % version)
    for form in FORMS:
        print(json.dumps(run_form(plans[form], root, form, exe)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
