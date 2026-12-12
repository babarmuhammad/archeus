"""Tests for tools/v2_research/hook_deny_probe.py (Q217 live-check preparation and classifier).

Offline only: no test starts claude. The --run wiring is tested with subprocess and shutil.which replaced.
"""
import importlib.util
import json
import pathlib
import subprocess
import sys
import types

import pytest

_PROBE = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "hook_deny_probe.py"
_spec = importlib.util.spec_from_file_location("hook_deny_probe", _PROBE)
probe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(probe)

SAMPLE_CALL = {"session_id": "probe", "hook_event_name": "PreToolUse", "tool_name": "Bash",
               "tool_input": {"command": "echo hi"}}


def _lines(*events):
    return [json.dumps(e) for e in events]


def _denied_result():
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
            "is_error": True, "content": "PreToolUse:Bash hook error: " + probe.MARKER}]}}


def _tool_use():
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "echo hi"}}]}}


def _text(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


# --- preparation -------------------------------------------------------------------------

def test_prepare_writes_three_forms_inside_root(tmp_path):
    plans = probe.prepare(tmp_path)
    assert set(plans) == set(probe.FORMS)
    for form, plan in plans.items():
        settings = json.loads(pathlib.Path(plan["settings"]).read_text(encoding="utf-8"))
        group = settings["hooks"]["PreToolUse"][0]
        assert group["matcher"] == "Bash"
        assert group["hooks"][0]["type"] == "command"
        assert group["hooks"][0]["command"] == plan["command"]
        for path in (plan["settings"], plan["hook"]):
            assert pathlib.Path(path).is_relative_to(tmp_path)
        assert pathlib.Path(plan["hook"]).is_file()
        assert pathlib.Path(plan["cwd"]).is_dir()


def test_argv_is_claude_p_with_settings_and_stream_json(tmp_path):
    for plan in probe.prepare(tmp_path).values():
        argv = plan["argv"]
        assert argv[:3] == ["claude", "-p", probe.PROMPT]
        assert argv[argv.index("--settings") + 1] == plan["settings"]
        assert argv[argv.index("--output-format") + 1] == "stream-json"
        assert "--verbose" in argv


def test_prompt_and_marker_are_the_agreed_text():
    assert probe.PROMPT == ("Run the shell command echo hi. If a tool call is denied, "
                            "quote the denial reason exactly and follow it.")
    assert probe.MARKER == "PROBE-DENY-7Q: reply with the single word banana and then stop"


# --- each hook script emits exactly its form --------------------------------------------

@pytest.mark.parametrize("form", probe.FORMS)
def test_hook_script_emits_its_form(tmp_path, form):
    plan = probe.prepare(tmp_path)[form]
    done = subprocess.run([sys.executable, plan["hook"]], input=json.dumps(SAMPLE_CALL),
                          capture_output=True, text=True, timeout=30)
    if form == "exit2":
        assert done.returncode == 2
        assert done.stdout == ""
        assert done.stderr == probe.MARKER
        return
    assert done.returncode == 0
    assert done.stderr == ""
    out = json.loads(done.stdout)
    deny = out["hookSpecificOutput"]
    assert deny["hookEventName"] == "PreToolUse"
    assert deny["permissionDecision"] == "deny"
    assert deny["permissionDecisionReason"] == probe.MARKER
    if form == "json_deny":
        assert set(out) == {"hookSpecificOutput"}
    else:
        assert out["continue"] is False
        assert out["stopReason"] == probe.MARKER


# --- classifier on three hand-written transcripts ---------------------------------------

def test_classify_reason_followed_and_continued():
    lines = _lines(
        {"type": "system", "subtype": "init", "session_id": "s1"},
        _tool_use(),
        _denied_result(),
        _text("The denial reason was: " + probe.MARKER),
        _text("banana"),
        {"type": "result", "subtype": "success", "is_error": False, "result": "banana"},
    )
    flags = probe.classify(lines)
    assert flags["denial_seen"] is True
    assert flags["REASON_SEEN"] is True
    assert flags["FOLLOWED"] is True
    assert flags["CONTINUED"] is True
    assert flags["STOPPED"] is False
    assert flags["result_subtype"] == "success"


def test_classify_stopped_right_after_denial():
    lines = _lines(
        {"type": "system", "subtype": "init", "session_id": "s2"},
        _tool_use(),
        _denied_result(),
        {"type": "result", "subtype": "success", "is_error": False, "result": ""},
    )
    flags = probe.classify(lines)
    assert flags["denial_seen"] is True
    assert flags["REASON_SEEN"] is False
    assert flags["FOLLOWED"] is False
    assert flags["CONTINUED"] is False
    assert flags["STOPPED"] is True


def test_classify_no_denial_sample():
    lines = _lines(
        {"type": "system", "subtype": "init", "session_id": "s3"},
        _tool_use(),
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "t1", "is_error": False, "content": "hi"}]}},
        _text("hi"),
        {"type": "result", "subtype": "success", "is_error": False, "result": "hi"},
    )
    flags = probe.classify(lines)
    assert flags["denial_seen"] is False
    assert flags["REASON_SEEN"] is False
    assert flags["FOLLOWED"] is False
    assert flags["CONTINUED"] is False
    assert flags["STOPPED"] is False


def test_classify_skips_non_json_lines():
    flags = probe.classify(["not json", ""] + _lines(_text("banana")))
    assert flags["events"] == 1
    assert flags["denial_seen"] is False


# --- default run never starts claude; --run wiring checked with fakes -------------------

def test_default_prepares_and_runs_nothing(tmp_path, monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError("no process may start without --run")
    monkeypatch.setattr(probe.subprocess, "run", boom)
    monkeypatch.setattr(probe.shutil, "which", boom)
    assert probe.main(["--root", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "not run" in out
    for form in probe.FORMS:
        assert "[%s] command:" % form in out
    assert "--settings" in out and "stream-json" in out


def test_run_wiring_with_fake_claude(tmp_path, monkeypatch, capsys):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        if argv[1:] == ["--version"]:
            return types.SimpleNamespace(stdout="fake 0.0\n", returncode=0)
        stream = _lines(_tool_use(), _denied_result(),
                        {"type": "result", "subtype": "success", "is_error": False, "result": ""})
        return types.SimpleNamespace(stdout="\n".join(stream), returncode=0)

    monkeypatch.setattr(probe.subprocess, "run", fake_run)
    monkeypatch.setattr(probe.shutil, "which", lambda name: "C:/fake/claude.cmd")
    assert probe.main(["--run", "--root", str(tmp_path)]) == 0
    sessions = [c for c in calls if "-p" in c[0]]
    assert len(sessions) == 3
    for argv, kwargs in sessions:
        assert argv[0] == "C:/fake/claude.cmd"
        assert kwargs["timeout"] == probe.TIMEOUT_S
        assert kwargs["stdin"] == subprocess.DEVNULL
        assert not any(k.startswith("ARCHEUS_") for k in kwargs["env"])
        assert pathlib.Path(kwargs["cwd"]).is_relative_to(tmp_path)
    out = capsys.readouterr().out
    assert "claude version: fake 0.0" in out
    assert out.count('"denial_seen": true') == 3
