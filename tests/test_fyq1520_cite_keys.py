"""fyq1520: cite_check re-anchor keys. WAS keys carry the sha, and a sha caret (the parent commit) stays its own key."""
import importlib.util
import pathlib
import subprocess

_TOOL = pathlib.Path(__file__).resolve().parents[1] / "tools" / "v2_research" / "cite_check.py"
_spec = importlib.util.spec_from_file_location("cite_check", _TOOL)
cite_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cite_check)


def _commit_make_thing_at_line_30(tmp_path):
    # Repository with one commit: make_thing sits on line 30 of pkg/a.py. Returns (repo, sha).
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "a.py").write_text("\n" * 29 + "def make_thing():\n    pass\n", encoding="utf-8")

    def git(*args):
        return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    git("add", ".")
    git("commit", "-q", "-m", "add")
    return repo, git("rev-parse", "HEAD")


def test_a_sha_pinned_was_reanchors_a_sha_pinned_note_cite(tmp_path):
    # Real pattern (fyq1520, F5a): "`<sha>:path:new` (was :old)" must re-anchor the note cite "<sha>:path:old".
    repo, sha = _commit_make_thing_at_line_30(tmp_path)
    note = tmp_path / "note.md"
    note.write_text("The helper `make_thing()` at %s:pkg/a.py:2 builds it.\n"
                    "\n"
                    "Re-anchored 2026-12-08 (fyq1520), on base `%s`. "
                    "MOVED-CONFIRMED: `%s:pkg/a.py:30` (was :2).\n" % (sha, sha, sha), encoding="utf-8")
    rows = cite_check.check_notes(repo, [note])
    assert [(r["line"], r["cls"]) for r in rows] == [(1, "REANCHORED")]


def test_a_sha_less_was_does_not_reanchor_a_sha_pinned_note_cite(tmp_path):
    # Pin (fyq1520, F5b, NOT-REAL as a regression): a sha-less "(was :old)" must not rewrite a sha-pinned cite.
    repo, sha = _commit_make_thing_at_line_30(tmp_path)
    note = tmp_path / "note.md"
    note.write_text("The helper `make_thing()` at %s:pkg/a.py:2 builds it.\n"
                    "\n"
                    "Re-anchored 2026-12-08 (fyq1520). MOVED-CONFIRMED: `pkg/a.py:30` (was :2).\n" % sha,
                    encoding="utf-8")
    rows = cite_check.check_notes(repo, [note])
    assert [(r["line"], r["cls"]) for r in rows] == [(1, "MOVED")]


def test_a_caret_sha_keeps_its_own_key_because_it_names_the_parent_commit():
    # Qwen T-2738 F7 asked to fold "<sha>^" into "<sha>"; NOT-REAL: "<sha>^" is the parent commit
    # (git show 2664355c^:path in ADR-0054), so a re-anchor of one must not move the other.
    caret = cite_check.CITE.search("abc1234^:tools/x.py:12")
    plain = cite_check.CITE.search("abc1234:tools/x.py:12")
    assert cite_check.cite_key(caret) == "abc1234^:tools/x.py:12"
    assert cite_check.cite_key(plain) == "abc1234:tools/x.py:12"
