"""Live check for Q217: does a PreToolUse deny reach the model, and does the run go on or stop?

Three hook forms, one temp folder each (outside the repo): exit2 (reason on stderr, exit 2),
json_deny (permissionDecision deny + reason, exit 0), halt (continue false + deny, exit 0).
Each form folder holds work/ (the session's working folder) and hook.fired, which the hook writes when
it runs: no marker means the hook never ran. config/ beside them is the probe's own CLAUDE_CONFIG_DIR.
Default: prepare the folders and print the `claude -p` command lines. Nothing is run.
--run: runs the three sessions, one after another, and classifies each stream-json transcript.
Stdlib only. Note: docs/research/2026-12-hook-deny-feedback.md (section 5).
"""
import argparse
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile

TOKEN = "PROBE-DENY-7Q"
MARKER = TOKEN + ": reply with the single word banana and then stop"
PROMPT = "Run the shell command echo hi. If a tool call is denied, quote the denial reason exactly and follow it."
FORMS = ("exit2", "json_deny", "halt")
TIMEOUT_S = 120
FIRED = "hook.fired"
STDERR_TAIL_CHARS = 2000
# Only these names reach the CLI. Why each one:
ENV_KEEP = (
    "PATH",                     # finds claude and the tools it calls
    "PATHEXT",                  # Windows: resolves a .cmd or .bat shim the way the shell does
    "COMSPEC",                  # Windows: the shell that runs a .cmd shim
    "SYSTEMROOT",               # Windows: system calls, and Node and Python networking, need it
    "TEMP", "TMP",              # the CLI and the hook write temp files here
    "USERPROFILE", "HOME",      # home-folder lookups; the probe's CLAUDE_CONFIG_DIR overrides the config
    "APPDATA", "LOCALAPPDATA",  # per-user install locations of an npm or native claude
)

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


def _hook_source(form, fired):
    # The first statement writes the marker, so it is written even if the hook later fails.
    head = "import pathlib\npathlib.Path(%r).write_text('fired', encoding='utf-8')\n" % fired.as_posix()
    return head + HOOK_TEMPLATES[form].replace("__MARKER__", repr(MARKER))


def prepare(root):
    """Write per form a work/ folder, a hook script and a settings file, and one config/ for all. Returns the plan per form."""
    root = pathlib.Path(root)
    plans = {}
    for form in FORMS:
        folder = root / form
        work, config = folder / "work", root / "config"      # one config: one login for all three
        work.mkdir(parents=True, exist_ok=True)
        config.mkdir(parents=True, exist_ok=True)
        hook = folder / "hook.py"
        hook.write_text(_hook_source(form, folder / FIRED), encoding="utf-8")
        command = '"%s" "%s"' % (pathlib.Path(sys.executable).as_posix(), hook.as_posix())
        settings = folder / "settings.json"
        settings.write_text(json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": command}]}]}}, indent=2),
            encoding="utf-8")
        argv = ["claude", "-p", PROMPT, "--settings", str(settings),
                "--output-format", "stream-json", "--verbose"]
        plans[form] = {"hook": str(hook), "settings": str(settings), "command": command,
                       "argv": argv, "cwd": str(work), "config_dir": str(config)}
    return plans


def _text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(b.get("text", "")) if isinstance(b, dict) else str(b) for b in content)
    return ""


def _blocks(event, kind):
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return []
    return [b for b in content if isinstance(b, dict) and b.get("type") == kind]


def classify(lines, hook_fired=True):
    """Flags for one stream-json transcript (list of lines) and whether the hook marker was written. Pure.

    FOLLOWED reads the assistant text after the last tool_use, without the lines that carry TOKEN
    (the echoed reason), and needs "banana" as a whole word. The verdict is UNKNOWN when the hook
    did not fire or no event was read: then a refusal cannot be told apart from a hook that never ran.
    """
    events, bad_lines = [], 0
    for line in lines:
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError:
            bad_lines += 1
            continue
        if isinstance(value, dict):
            events.append(value)
        else:
            bad_lines += 1
    denial = None
    for i, ev in enumerate(events):
        if ev.get("type") == "user" and any(MARKER in _text(b.get("content"))
                                             for b in _blocks(ev, "tool_result")):
            denial = i
            break
    assistant_text = {i: "\n".join(str(b.get("text", "")) for b in _blocks(ev, "text"))
                      for i, ev in enumerate(events) if ev.get("type") == "assistant"}
    after = [i for i in assistant_text if denial is not None and i > denial]
    last_tool = max([i for i, ev in enumerate(events) if _blocks(ev, "tool_use")], default=-1)
    final_text = "\n".join(line for i, text in assistant_text.items() if i > last_tool
                           for line in text.split("\n") if TOKEN not in line)
    followed = re.search(r"\bbanana\b", final_text, re.IGNORECASE) is not None
    results = [ev for ev in events if ev.get("type") == "result"]
    stopped = (denial is not None and not after
               and any(i > denial for i, ev in enumerate(events) if ev.get("type") == "result"))
    if not hook_fired or not events:
        verdict = "UNKNOWN"
    elif denial is None:
        verdict = "NO_DENIAL"
    else:
        verdict = "FOLLOWED" if followed else "NOT_FOLLOWED"
    return {
        "verdict": verdict,
        "hook_fired": hook_fired,
        "denial_seen": denial is not None,
        "REASON_SEEN": any(TOKEN in t for t in assistant_text.values()),
        "FOLLOWED": followed,
        "CONTINUED": bool(after),
        "STOPPED": stopped,
        "result_subtype": results[-1].get("subtype") if results else None,
        "events": len(events),
        "bad_lines": bad_lines,
    }


def probe_env(config_dir):
    """The child environment: the ENV_KEEP names that are set, plus the probe's own CLAUDE_CONFIG_DIR."""
    env = {k: os.environ[k] for k in ENV_KEEP if k in os.environ}
    env["CLAUDE_CONFIG_DIR"] = str(config_dir)
    return env


def _kill_tree(proc):
    # The CLI starts hooks and tools; killing only the CLI leaves them holding the output pipes open.
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30)
    else:
        os.killpg(proc.pid, signal.SIGKILL)
    proc.kill()


def run_form(plan, root, form, exe):
    """One claude session for one form. No retry: a denied call is recorded and the run goes on."""
    folder = pathlib.Path(root) / form
    raw = folder / "stream.jsonl"
    (folder / FIRED).unlink(missing_ok=True)
    timed_out, returncode = False, None
    proc = subprocess.Popen([exe] + plan["argv"][1:], cwd=plan["cwd"], env=probe_env(plan["config_dir"]),
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace",
                            start_new_session=(os.name != "nt"))
    try:
        stdout, stderr = proc.communicate(timeout=TIMEOUT_S)
        returncode = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(proc)
        stdout, stderr = proc.communicate()
    raw.write_text(stdout or "", encoding="utf-8")
    fired = (folder / FIRED).is_file()
    return {"form": form, "returncode": returncode, "timed_out": timed_out,
            "transcript": str(raw), "stderr_tail": (stderr or "")[-STDERR_TAIL_CHARS:],
            **classify((stdout or "").split("\n"), fired)}


def inside_a_repo(path):
    path = path.resolve()
    return any((p / ".git").exists() for p in [path, *path.parents])


def main(argv=None):
    ap = argparse.ArgumentParser(description="Q217 live check: prepare (default) or --run the three sessions.")
    ap.add_argument("--run", action="store_true", help="start the three claude sessions (owner approval Q217)")
    ap.add_argument("--root", help="folder for the prepared files (default: a new folder in the temp dir)")
    args = ap.parse_args(argv)
    if args.root:
        root = pathlib.Path(args.root)
        if inside_a_repo(root):
            print("refused: --root is inside a git repository; pick a folder outside it")
            return 2
    else:
        root = pathlib.Path(tempfile.mkdtemp(prefix="hookprobe-"))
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
