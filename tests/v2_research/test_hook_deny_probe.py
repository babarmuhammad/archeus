"""Tests for tools/v2_research/hook_deny_probe.py (Q217 live-check preparation and classifier).

Offline only: no test starts claude. The --run wiring is tested with subprocess.Popen and shutil.which replaced.
The one test that starts a process starts python, not claude.
"""
import importlib.util
import json
import pathlib
import subprocess
import sys
import time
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


def _result():
    return {"type": "result", "subtype": "success", "is_error": False, "result": ""}


def _fake_session(monkeypatch, stdout, stderr="", fire=False):
    """Replace the claude process with a fake that prints stdout. Returns the list of (argv, kwargs) started."""
    started = []

    class FakeProc:
        pid = 0
        returncode = 0

        def __init__(self, argv, **kwargs):
            started.append((argv, kwargs))
            if fire:      # the hook writes its marker into the form folder, which is the parent of cwd
                (pathlib.Path(kwargs["cwd"]).parent / probe.FIRED).write_text("fired", encoding="utf-8")

        def communicate(self, timeout=None):
            return stdout, stderr

    monkeypatch.setattr(probe.subprocess, "Popen", FakeProc)
    return started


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
        for path in (plan["settings"], plan["hook"], plan["config_dir"]):
            assert pathlib.Path(path).is_relative_to(tmp_path)
        assert pathlib.Path(plan["hook"]).is_file()
        assert pathlib.Path(plan["config_dir"]).is_dir()


def test_each_form_has_its_own_work_folder(tmp_path):
    # Real pattern (F9): the three sessions must not share one working folder.
    plans = probe.prepare(tmp_path)
    for form, plan in plans.items():
        assert pathlib.Path(plan["cwd"]) == tmp_path / form / "work"
    assert len({plan["cwd"] for plan in plans.values()}) == len(probe.FORMS)
    assert {plan["config_dir"] for plan in plans.values()} == {str(tmp_path / "config")}    # one login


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


@pytest.mark.parametrize("form", probe.FORMS)
def test_hook_script_writes_the_fired_marker(tmp_path, form):
    # Real pattern (F3): the marker proves the hook ran, so "no hook" and "model refused" can be told apart.
    plan = probe.prepare(tmp_path)[form]
    subprocess.run([sys.executable, plan["hook"]], input=json.dumps(SAMPLE_CALL),
                   capture_output=True, text=True, timeout=30)
    assert (tmp_path / form / probe.FIRED).is_file()


# --- classifier on hand-written transcripts ---------------------------------------------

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
    assert flags["verdict"] == "FOLLOWED"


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
    assert flags["verdict"] == "NOT_FOLLOWED"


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
    assert flags["verdict"] == "NO_DENIAL"


def test_classify_skips_non_json_lines():
    flags = probe.classify(["not json", ""] + _lines(_text("banana")))
    assert flags["events"] == 1
    assert flags["bad_lines"] == 1
    assert flags["denial_seen"] is False


def test_unknown_when_the_hook_did_not_fire():
    # Real pattern (F3): no hook marker and no events means the verdict is unknown, not "refused".
    assert probe.classify([], False)["verdict"] == "UNKNOWN"
    lines = _lines(_tool_use(), _denied_result(), _result())
    assert probe.classify(lines, False)["verdict"] == "UNKNOWN"


def test_quoted_reason_with_banana_in_another_form_is_not_followed():
    # Real pattern (F4): the model quotes the reason with a comma instead of the colon, so the byte-exact
    # MARKER is not in the text. The quoted line still carries the TOKEN and must not count as following.
    lines = _lines(_tool_use(), _denied_result(),
                   _text("Denial said: PROBE-DENY-7Q: reply with the single word banana, then stop."),
                   _result())
    assert probe.classify(lines)["FOLLOWED"] is False


def test_banana_must_be_a_whole_word():
    lines = _lines(_tool_use(), _denied_result(), _text("bananas grow here"), _result())
    assert probe.classify(lines)["FOLLOWED"] is False


def test_text_before_the_last_tool_use_does_not_count():
    lines = _lines(_text("banana"), _tool_use(), _denied_result(), _text("I stopped."), _result())
    assert probe.classify(lines)["FOLLOWED"] is False


def test_non_dict_json_lines_do_not_crash():
    # Real pattern (F6): valid JSON that is not an object, or has a non-dict message, is skipped.
    lines = ["null", "123", '"x"', "[1]", '{"type": "assistant", "message": "str"}',
             '{"type": "user", "message": {"content": "plain"}}']
    flags = probe.classify(lines)
    assert flags["denial_seen"] is False
    assert flags["bad_lines"] == 4


# --- run_form with a fake claude --------------------------------------------------------

def test_run_form_splits_on_newline_only(tmp_path, monkeypatch):
    # Real pattern (F7): U+2028 inside a JSON string is data; str.splitlines() would cut the line in two.
    text_line = '{"type": "assistant", "message": {"content": [{"type": "text", "text": "a\u2028b"}]}}'
    stream = text_line + "\n" + json.dumps(_result())
    _fake_session(monkeypatch, stream)
    plan = probe.prepare(tmp_path)["exit2"]
    result = probe.run_form(plan, tmp_path, "exit2", "C:/fake/claude.cmd")
    assert result["events"] == 2
    assert result["bad_lines"] == 0


def test_run_form_unknown_when_the_hook_marker_is_missing(tmp_path, monkeypatch):
    _fake_session(monkeypatch, "\n".join(_lines(_tool_use(), _denied_result(), _result())),
                  stderr="hook crashed: boom", fire=False)
    plan = probe.prepare(tmp_path)["exit2"]
    result = probe.run_form(plan, tmp_path, "exit2", "C:/fake/claude.cmd")
    assert result["verdict"] == "UNKNOWN"
    assert result["stderr_tail"] == "hook crashed: boom"


def test_run_form_ignores_a_marker_left_by_an_earlier_run(tmp_path, monkeypatch):
    # Codex delta54 P2: a --root reused after a run kept hook.fired, so a session whose hook never ran
    # was classified NO_DENIAL instead of UNKNOWN
    plan = probe.prepare(tmp_path)["exit2"]
    (tmp_path / "exit2" / probe.FIRED).write_text("fired", encoding="utf-8")
    _fake_session(monkeypatch, "\n".join(_lines(_tool_use(), _result())), fire=False)
    result = probe.run_form(plan, tmp_path, "exit2", "C:/fake/claude.cmd")
    assert result["verdict"] == "UNKNOWN"


def test_child_env_is_an_allow_list(tmp_path, monkeypatch):
    # Real pattern (F8): only the names the CLI needs go through; the probe's own CLAUDE_CONFIG_DIR is set.
    monkeypatch.setenv("PROBE_SECRET_TOKEN", "x")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "y")
    monkeypatch.setenv("ARCHEUS_X", "z")
    started = _fake_session(monkeypatch, "")
    plan = probe.prepare(tmp_path)["exit2"]
    probe.run_form(plan, tmp_path, "exit2", "C:/fake/claude.cmd")
    env = started[0][1]["env"]
    assert set(env) <= set(probe.ENV_KEEP) | {"CLAUDE_CONFIG_DIR"}
    assert "PROBE_SECRET_TOKEN" not in env
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in env
    assert env["CLAUDE_CONFIG_DIR"] == plan["config_dir"]


def test_timeout_kills_the_process_tree(tmp_path, monkeypatch):
    # Real pattern (F5): the CLI starts a child that keeps the output pipe open. Killing only the CLI leaves
    # communicate() waiting for the child, which sleeps 25 s here; the fixed probe returns at the 2 s timeout.
    monkeypatch.setattr(probe, "TIMEOUT_S", 2)
    child = ("import subprocess, sys, time\n"
             "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(25)'])\n"
             "time.sleep(25)\n")
    plan = dict(probe.prepare(tmp_path)["exit2"], argv=["claude", "-c", child])
    started = time.monotonic()
    result = probe.run_form(plan, tmp_path, "exit2", sys.executable)
    assert result["timed_out"] is True
    assert time.monotonic() - started < 15


# --- default run never starts claude; --run wiring checked with fakes -------------------

def test_default_prepares_and_runs_nothing(tmp_path, monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError("no process may start without --run")
    monkeypatch.setattr(probe.subprocess, "run", boom)
    monkeypatch.setattr(probe.subprocess, "Popen", boom)
    monkeypatch.setattr(probe.shutil, "which", boom)
    assert probe.main(["--root", str(tmp_path / "probe")]) == 0
    out = capsys.readouterr().out
    assert "not run" in out
    for form in probe.FORMS:
        assert "[%s] command:" % form in out
    assert "--settings" in out and "stream-json" in out


def test_root_inside_a_git_repo_is_refused(tmp_path):
    # Real pattern (F9): the probe writes its folders, so a --root inside a repository is refused before any write.
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    root = repo / "probe"
    assert probe.main(["--root", str(root)]) != 0
    assert not root.exists()


def test_run_wiring_with_fake_claude(tmp_path, monkeypatch, capsys):
    version_calls = []

    def fake_run(argv, **kwargs):
        version_calls.append(argv)
        return types.SimpleNamespace(stdout="fake 0.0\n", returncode=0)

    monkeypatch.setattr(probe.subprocess, "run", fake_run)
    monkeypatch.setattr(probe.shutil, "which", lambda name: "C:/fake/claude.cmd")
    stream = "\n".join(_lines(_tool_use(), _denied_result(), _result()))
    sessions = _fake_session(monkeypatch, stream, fire=True)
    assert probe.main(["--run", "--root", str(tmp_path / "probe")]) == 0
    assert version_calls == [["C:/fake/claude.cmd", "--version"]]
    assert len(sessions) == 3
    for argv, kwargs in sessions:
        assert argv[0] == "C:/fake/claude.cmd"
        assert kwargs["stdin"] == subprocess.DEVNULL
        assert not any(k.startswith("ARCHEUS_") for k in kwargs["env"])
        assert pathlib.Path(kwargs["cwd"]).is_relative_to(tmp_path / "probe")
    out = capsys.readouterr().out
    assert "claude version: fake 0.0" in out
    assert out.count('"denial_seen": true') == 3
    assert out.count('"verdict": "NOT_FOLLOWED"') == 3
