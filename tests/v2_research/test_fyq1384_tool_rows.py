"""Triage pins for the r67 REAL rows on tools/v2_research/a0b_bench.py and cite_check.py (card fyq1384)."""
import importlib.util
import json
import pathlib
import subprocess
import threading

import pytest

_TOOLS = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, _TOOLS / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bench = _load("a0b_bench")
cite_check = _load("cite_check")


def _sent(**over):
    row = {"id": "s1", "text": "open the mission board", "language": "en", "voice": "v1"}
    row.update(over)
    return row


def _pcm(sr, n):
    return sr, b"\x00" * (2 * n)


# ---- a0b_bench: F1 (S2) stop-loss keys on a hung thread, not on the error string; F2 contract; F4 stop notice

def test_adapter_raised_timeout_does_not_end_the_sweep(tmp_path, monkeypatch):
    def fake(text, voice):
        if text == "slow":
            raise TimeoutError("adapter's own socket timeout")
        return _pcm(16000, 16000)
    monkeypatch.setitem(bench.ENGINES, "fake", fake)
    manifest = tmp_path / "m.jsonl"
    manifest.write_text("\n".join(json.dumps(_sent(id=i, text=t)) for i, t in
                                 [("s1", "slow"), ("s2", "ok")]) + "\n", encoding="utf-8")
    out = tmp_path / "out.jsonl"
    assert bench.main(["--manifest", str(manifest), "--engine", "fake", "--out", str(out)]) == 1
    lines = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in lines] == ["s1", "s2"]
    assert lines[0]["error"].startswith("TimeoutError")
    assert lines[1]["error"] is None


def test_hung_thread_stop_says_so_on_stderr(tmp_path, monkeypatch, capsys):
    release = threading.Event()

    def fake(text, voice):
        if text == "hang":
            release.wait(5)
        return _pcm(16000, 16000)
    monkeypatch.setitem(bench.ENGINES, "fake", fake)
    monkeypatch.setattr(bench, "RUN_TIMEOUT_S", 0.2)
    manifest = tmp_path / "m.jsonl"
    manifest.write_text("\n".join(json.dumps(_sent(id=i, text=t)) for i, t in
                                 [("s1", "hang"), ("s2", "ok"), ("s3", "ok")]) + "\n", encoding="utf-8")
    try:
        bench.main(["--manifest", str(manifest), "--engine", "fake", "--out", str(tmp_path / "out.jsonl")])
    finally:
        release.set()
    err = capsys.readouterr().err
    assert "stopped" in err and "2 sentence(s) not run" in err


@pytest.mark.xfail(strict=True, reason="OWNER: a stopped sweep writes a marker row, but the existing pin "
                   "test_run_over_time_limit_is_recorded_and_ends_the_sweep asserts len(lines) == 1; "
                   "recommendation: owner decides whether the marker row may break that pin")
def test_hung_thread_stop_writes_a_marker_row(tmp_path, monkeypatch):
    release = threading.Event()

    def fake(text, voice):
        if text == "hang":
            release.wait(5)
        return _pcm(16000, 16000)
    monkeypatch.setitem(bench.ENGINES, "fake", fake)
    monkeypatch.setattr(bench, "RUN_TIMEOUT_S", 0.2)
    manifest = tmp_path / "m.jsonl"
    manifest.write_text("\n".join(json.dumps(_sent(id=i, text=t)) for i, t in
                                 [("s1", "hang"), ("s2", "ok")]) + "\n", encoding="utf-8")
    try:
        bench.main(["--manifest", str(manifest), "--engine", "fake", "--out", str(tmp_path / "out.jsonl")])
    finally:
        release.set()
    lines = [json.loads(x) for x in (tmp_path / "out.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any("stopped" in row for row in lines[1:])


# ---- cite_check: F3 unreadable file; F5 one read per file; F6 git ls-files failure; F7 ambiguous reason;
# ---- F8 resolved file named; F9 `..` escape; F11 non-ASCII names; F10/F12 pinned limitations

def _repo(tmp_path, files):
    root = tmp_path / "repo"
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    return root


def _note(tmp_path, text):
    note = tmp_path / "note.md"
    note.write_text(text, encoding="utf-8")
    return note


def test_unreadable_cited_file_is_unresolved_and_the_run_goes_on(tmp_path, monkeypatch):
    root = _repo(tmp_path, {"pkg/bad.py": "def make_thing():\n    pass\n", "pkg/ok.py": "def other_thing():\n    pass\n"})
    original = pathlib.Path.open

    def flaky(self, *a, **k):      # fyq1582: the target is read through open (bounded), not read_bytes
        if self.name == "bad.py":
            raise PermissionError("locked")
        return original(self, *a, **k)
    monkeypatch.setattr(pathlib.Path, "open", flaky)
    note = _note(tmp_path, "The helper `make_thing()` at pkg/bad.py:1 builds it.\n"
                           "The helper `other_thing()` at pkg/ok.py:1 builds it.\n")
    rows = cite_check.check_notes(root, [note])
    assert [r["cls"] for r in rows] == ["UNRESOLVED", "OK"]
    assert "unreadable" in rows[0]["detail"]


def test_same_file_cited_two_ways_is_read_once(tmp_path, monkeypatch):
    root = _repo(tmp_path, {"pkg/a.py": "def make_thing():\n    pass\n"})
    reads = []
    original = pathlib.Path.open

    def counting(self, *a, **k):   # fyq1582: the target is read through open (bounded), not read_bytes
        reads.append(self.name)
        return original(self, *a, **k)
    monkeypatch.setattr(pathlib.Path, "open", counting)
    note = _note(tmp_path, "The helper `make_thing()` at pkg/a.py:1 builds it.\n"
                           "The helper `make_thing()` at pkg/../pkg/a.py:1 builds it.\n")
    rows = cite_check.check_notes(root, [note])
    assert [r["cls"] for r in rows] == ["OK", "OK"]
    assert reads.count("a.py") == 1


def test_git_ls_files_failure_is_not_cached_and_does_not_raise(tmp_path, monkeypatch):
    root = _repo(tmp_path, {"pkg/util.py": "def make_thing():\n    pass\n"})
    real_run = subprocess.run
    calls = []

    def flaky_run(args, *a, **kw):
        if args[-1:] == ["-z"] or "ls-files" in args:
            calls.append(kw.get("timeout"))
            if len(calls) == 1:
                raise OSError("spawn failed")
        return real_run(args, *a, **kw)
    monkeypatch.setattr(cite_check.subprocess, "run", flaky_run)
    note = _note(tmp_path, "The helper `make_thing()` at util.py:1 builds it.\n"
                           "The helper `make_thing()` at util.py:1 builds it.\n")
    rows = cite_check.check_notes(root, [note])
    assert [r["cls"] for r in rows] == ["UNRESOLVED", "OK"]
    assert all(t is not None for t in calls)


def test_ambiguous_partial_path_says_ambiguous(tmp_path):
    root = _repo(tmp_path, {"x/util.py": "y = 1\n", "z/util.py": "y = 2\n"})
    note = _note(tmp_path, "The helper `thing()` at util.py:1 is shared.\n")
    rows = cite_check.check_notes(root, [note])
    assert rows[0]["cls"] == "UNRESOLVED"
    assert "ambiguous" in rows[0]["detail"]
    assert "not in repository" not in rows[0]["detail"]


def test_partial_path_resolution_names_the_file_it_bound_to(tmp_path):
    root = _repo(tmp_path, {"archeus/core/application/resources.py": "def make_thing():\n    pass\n"})
    note = _note(tmp_path, "The helper `make_thing()` at application/resources.py:1 builds it.\n")
    rows = cite_check.check_notes(root, [note])
    assert rows[0]["cls"] == "OK"
    assert "archeus/core/application/resources.py" in rows[0]["detail"]


def test_dotdot_cite_cannot_reach_a_file_outside_the_repository(tmp_path):
    (tmp_path / "outside.py").write_text("def make_thing():\n    pass\n", encoding="utf-8")
    root = _repo(tmp_path, {"pkg/a.py": "x = 1\n"})
    note = _note(tmp_path, "The helper `make_thing()` at ../outside.py:1 builds it.\n")
    rows = cite_check.check_notes(root, [note])
    assert rows[0]["cls"] == "UNRESOLVED"


def test_non_ascii_tracked_name_resolves_as_a_partial_path(tmp_path):
    root = _repo(tmp_path, {"naïve/util.py": "def make_thing():\n    pass\n"})
    note = _note(tmp_path, "The helper `make_thing()` at util.py:1 builds it.\n")
    rows = cite_check.check_notes(root, [note])
    assert rows[0]["cls"] == "OK"


def test_sha_cite_does_not_resolve_a_partial_path(tmp_path):
    # Pinned limitation (F10): a sha cite needs the exact repository path at that commit.
    root = _repo(tmp_path, {"pkg/a.py": "def make_thing():\n    pass\n"})
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    subprocess.run(git + ["commit", "-q", "-m", "add"], check=True)
    sha = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
                         check=True, capture_output=True, text=True).stdout.strip()
    note = _note(tmp_path, "Was `make_thing()` at %s:a.py:1 before.\n" % sha)
    rows = cite_check.check_notes(root, [note])
    assert rows[0]["cls"] == "UNRESOLVED"


def test_crlf_line_endings_match_the_cited_line(tmp_path):
    # Pinned (F12): a trailing CR on each line is dropped, so CRLF sources cite the same line numbers.
    root = tmp_path / "repo"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "a.py").write_bytes(b"x = 1\r\ndef make_thing():\r\n    pass\r\n")
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    note = _note(tmp_path, "The helper `make_thing()` at pkg/a.py:2 builds it.\n")
    rows = cite_check.check_notes(root, [note])
    assert rows[0]["cls"] == "OK"


def test_a_partial_path_that_resolves_outside_the_repository_is_not_read(tmp_path, monkeypatch):
    # Codex delta34: a tracked symlink can bind a partial cite to a file outside the root
    (tmp_path / "outside.py").write_text("def make_thing():\n    pass\n", encoding="utf-8")
    root = _repo(tmp_path, {"pkg/a.py": "x = 1\n"})
    monkeypatch.setattr(cite_check, "resolve_partial", lambda root, path, cache: ("../outside.py", None))
    note = _note(tmp_path, "The helper `make_thing()` at link.py:1 builds it.\n")
    rows = cite_check.check_notes(root, [note])
    assert rows[0]["cls"] == "UNRESOLVED"
